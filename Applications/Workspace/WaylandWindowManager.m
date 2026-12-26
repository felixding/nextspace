/* Native Workspace policy; compositor state arrives through a private capability.
   SPDX-License-Identifier: GPL-2.0-or-later */
#import <AppKit/AppKit.h>
#import <GNUstepGUI/GSDisplayServer.h>
#import <GNUstepGUI/GSTheme.h>
#import "WindowManager.h"
#import "WSShellConnection.h"
#import "WSScreenshotPanel.h"
#import "WSNativeMenuConnection.h"
#import "nextspace-shell-v1-client-protocol.h"
#import "Session.h"
#import "Recycler.h"
#import "RecyclerIconView.h"
#import "WSIconTileView.h"
#import "WSDockSettings.h"
#import "WSDesktopApplications.h"
#import "WSDesktopPictures.h"
#import <SystemKit/OSESessionSettings.h>
#import <SystemKit/OSEScreen.h>
#import <SystemKit/OSEDisplayModel.h>
#import <SystemKit/OSEKeyboard.h>
#import <SystemKit/OSEMouse.h>
#import <SystemKit/OSEDefaults.h>
#include <glib.h>
#import "Processes/ProcessManager+WindowManager.h"
#include <unistd.h>
#include <stdlib.h>
#include <math.h>

static NSArray *windowManagerRunLoopModes(void)
{
  return @[NSDefaultRunLoopMode, NSConnectionReplyMode,
    NSModalPanelRunLoopMode, NSEventTrackingRunLoopMode];
}

@interface GSTheme (WorkspaceAppearance)
- (BOOL)appearanceThemeAvailable:(NSString *)identifier;
- (BOOL)setAppearanceTheme:(NSString *)identifier;
@end

@interface GSDisplayServer (WorkspaceDisplay)
- (NSInteger)keyboardLayoutIndex;
- (NSRect)logicalDesktopBounds;
@end

@interface WSNativeIconWindow : NSWindow
@end
@implementation WSNativeIconWindow
- (BOOL)canBecomeKeyWindow { return NO; }
- (BOOL)canBecomeMainWindow { return NO; }
- (BOOL)worksWhenModal { return YES; }
@end

@interface WSWaylandWindowManager : NSObject <WSWindowManager, OSESessionSettings>
{
  WSShellConnection *_connection;
  WSDesktopPictures *_pictures;
  WSNativeMenuConnection *_nativeMenus;
  NSNotificationCenter *_center;
  ProcessManager *_processManager;
  NSWindow *_recyclerIcon;
  Recycler *_recycler;
  WSDockSettings *_dockSettings;
  NSArray *_dockEntries;
  NSMutableDictionary *_dockIcons;
  NSMutableDictionary *_minimizedDockIcons;
  NSDictionary *_dockApplications, *_dockApplicationNames;
  NSInteger _dockHeight, _dockSettingsHeight;
  NSDictionary *_dockTileSizes;
  NSSet *_dockWindowIDs;
  NSNumber *_movingIcon;
  BOOL _dockHovering, _dockAutoRaised;
  NSMutableDictionary *_launchIcons;
  NSMutableDictionary *_launchedCommands;
  NSMutableDictionary *_foreignApplications;
  NSMutableDictionary *_pendingShades;
  BOOL _dockVisible, _dockCollapsed, _focusEventsEnabled;
  BOOL _updating, _startupFinished, _stopping;
  NSString *_selectedTheme;
}
- (void)windowsChanged:(NSNotification *)notification;
- (void)mouseOptionsChanged:(NSNotification *)notification;
- (void)appearanceChanged:(NSNotification *)notification;
- (void)layoutIcons;
- (void)layoutMenus;
- (NSRect)primaryScreenFrame;
- (NSDictionary *)pinForName:(NSString *)name;
- (NSString *)dockNameForWindow:(NSDictionary *)window amongPins:(NSArray *)pins;
- (void)activateDockApplication:(NSString *)name onOutput:(NSNumber *)output;
- (void)restoreDockWindow:(NSNumber *)identifier onOutput:(NSNumber *)output;
- (void)updateWorkspaceDockBadges;
- (void)launchDockEntry:(NSDictionary *)entry;
- (NSDictionary *)desktopSettings:(NSDictionary *)changes;
@end

static NSDictionary *registeredApplication(ProcessManager *manager, NSNumber *pid)
{
  for (NSDictionary *info in [manager applications])
    if ([[info objectForKey:@"NSApplicationProcessIdentifier"] containsObject:pid]) return info;
  return nil;
}

static NSDictionary *desktopShortcuts(void)
{
  NSMutableDictionary *settings = [[WSDefaultDesktopShortcuts() mutableCopy] autorelease];
  NSDictionary *legacy = [NSDictionary dictionaryWithContentsOfFile:
    [[WSDockSettings legacyDirectory] stringByAppendingPathComponent:@"WM.plist"]];
  NSDictionary *saved = [[NSUserDefaults standardUserDefaults] dictionaryForKey:@"WaylandShortcuts"];
  for (NSString *key in WSDesktopShortcutNames()) {
    id value = [saved objectForKey:key] ?: [legacy objectForKey:key];
    if (!value && [key hasPrefix:@"Desktop"])
      value = [legacy objectForKey:[key stringByReplacingOccurrencesOfString:@"Desktop" withString:@"Workspace"]];
    if ([value isKindOfClass:[NSString class]]) [settings setObject:value forKey:key];
  }
  return settings;
}

static NSArray *shortcutValues(NSDictionary *settings, BOOL captureShortcuts)
{
  NSMutableArray *values = [NSMutableArray array];
  for (NSString *name in WSDesktopShortcutNames()) [values addObject:[settings objectForKey:name]];
  if (!captureShortcuts)
    return [values subarrayWithRange:NSMakeRange(0, NEXTSPACE_SHELL_V1_SHORTCUT_ACTION_CAPTURE_SCREEN)];
  return values;
}

static NSDictionary *enabledDesktopShortcuts(NSDictionary *bindings, NSArray *disabled)
{
  NSMutableDictionary *settings = [[bindings mutableCopy] autorelease];
  for (NSString *key in disabled)
    if ([settings objectForKey:key]) [settings setObject:@"None" forKey:key];
  return settings;
}

/* The application owns the policy object. */
@interface WSNativeDockIconView : WSIconTileView
{
  WSWaylandWindowManager *_manager;
  NSString *_name;
  NSNumber *_preview, *_output;
  NXTIconBadge *_workspaceBadges[2];
  BOOL _clickedPreview;
}
- (id)initWithName:(NSString *)name preview:(NSNumber *)preview manager:(WSWaylandWindowManager *)manager;
- (void)setOutput:(NSNumber *)output;
- (void)updateWorkspaceBadges;
@end
@implementation WSNativeDockIconView
- (id)initWithName:(NSString *)name preview:(NSNumber *)preview manager:(WSWaylandWindowManager *)manager
{
  if ((self = [super initWithFrame:NSMakeRect(0, 0, 64, 64)])) {
    _name = [name copy]; _preview = [preview retain]; _manager = manager;
  }
  return self;
}
- (void)dealloc { [_name release]; [_preview release]; [_output release]; [super dealloc]; }
- (void)setOutput:(NSNumber *)output
{
  if ([_output isEqual:output]) return;
  [_output release]; _output = [output retain];
}
- (void)updateWorkspaceBadges
{
  if (![_name isEqual:@"Workspace.GNUstep"]) return;
  NSArray *subviews = [[[NSApp iconWindow] contentView] subviews];
  NXTIconBadge *originals[2] = {nil, nil};
  for (NSView *view in subviews)
    if ([view isKindOfClass:[NXTIconBadge class]]) originals[NSMinY([view frame]) > 20 ? 0 : 1] = (NXTIconBadge *)view;
  for (NSUInteger i = 0; i < 2; i++) {
    NXTIconBadge *badge = _workspaceBadges[i], *original = originals[i];
    if (!original) {
      [badge removeFromSuperview]; _workspaceBadges[i] = nil;
    } else if (!badge) {
      badge = [[[NXTIconBadge alloc] initWithPoint:[original frame].origin text:[original stringValue]
        font:[NSFont systemFontOfSize:9] textColor:i ? [NSColor colorWithCalibratedRed:100.0/255.0 green:0 blue:0 alpha:1] : [NSColor blackColor]
        shadowColor:i ? [NSColor lightGrayColor] : [NSColor whiteColor]] autorelease];
      [self addSubview:badge]; _workspaceBadges[i] = badge;
    } else if (![[badge stringValue] isEqual:[original stringValue]]) [badge setStringValue:[original stringValue]];
  }
}
- (BOOL)acceptsFirstMouse:(NSEvent *)event { return YES; }
- (void)mouseDown:(NSEvent *)event
{
  if (_preview) _clickedPreview = [event clickCount] == 1;
  else if ([event clickCount] == 2) [_manager activateDockApplication:_name onOutput:_output];
  else [GSServerForWindow([self window]) dragIconWindow:[[self window] windowNumber] event:event];
}
- (void)mouseUp:(NSEvent *)event
{
  if (_clickedPreview && NSPointInRect([self convertPoint:[event locationInWindow] fromView:nil], [self bounds]))
    [_manager restoreDockWindow:_preview onOutput:_output];
  _clickedPreview = NO;
}
@end

static NSArray *commandArguments(NSString *command)
{
  if (![command isKindOfClass:[NSString class]] || ![command length]) return [NSArray array];
  gchar **tokens = NULL;
  gint count = 0;
  GError *error = NULL;
  if (!g_shell_parse_argv([command UTF8String], &count, &tokens, &error)) {
    if (error) g_error_free(error);
    return [NSArray array];
  }
  NSMutableArray *arguments = [NSMutableArray array];
  for (int index = 0; index < count; index++) {
    NSString *value = [NSString stringWithUTF8String:tokens[index]];
    if (!value) { [arguments removeAllObjects]; break; }
    [arguments addObject:value];
  }
  g_strfreev(tokens);
  return arguments;
}

static NSString *windowApplicationName(NSDictionary *window)
{
  NSString *identifier = [window objectForKey:@"app_id"];
  if ([identifier hasPrefix:@"org.nextspace."]) return [identifier substringFromIndex:14];
  return [identifier length] ? identifier : [window objectForKey:@"title"];
}

static NSString *nativeWindowExecutable(NSDictionary *window)
{
  pid_t pid = [[window objectForKey:@"pid"] intValue];
  if (pid <= 1 || ([[window objectForKey:@"flags"] unsignedIntValue] & 2)) return nil;
  return [[NSFileManager defaultManager] pathContentOfSymbolicLinkAtPath:
    [NSString stringWithFormat:@"/proc/%d/exe", pid]];
}

static WSDesktopApplication *desktopApplicationForWindow(NSDictionary *window)
{
  WSDesktopApplication *registered = WSDesktopApplicationForID([window objectForKey:@"identity"]);
  if (registered) return registered;
  NSString *identifier = [window objectForKey:@"app_id"];
  WSDesktopApplication *app = WSDesktopApplicationForWindowID(identifier);
  if (app) return app;
  if ([identifier hasPrefix:@"org.nextspace."]) {
    /* A foreign executable can create a GNUstep panel, even after the panel
     * orders out and releases its transient parent. Resolve the same desktop
     * entry as the process's main window. Keep native app bundles distinct. */
    NSString *name = windowApplicationName(window);
    app = WSDesktopApplicationForWindowID(name);
    if (!app) return nil;
    NSString *executable = nativeWindowExecutable(window);
    if (![name isEqual:[executable lastPathComponent]] ||
        [executable rangeOfString:@".app/"].location != NSNotFound) return nil;
    return app;
  }
  return WSDesktopApplicationForWindowID([nativeWindowExecutable(window) lastPathComponent]);
}

static NSString *shellQuote(NSString *argument)
{
  return [NSString stringWithFormat:@"'%@'",
    [argument stringByReplacingOccurrencesOfString:@"'" withString:@"'\\''"]];
}

static NSString *commandForPID(pid_t pid)
{
  if (pid <= 1) return nil;
  NSData *data = [NSData dataWithContentsOfFile:[NSString stringWithFormat:@"/proc/%d/cmdline", pid]];
  if (![data length] || [data length] > 1024 * 1024) return nil;
  NSMutableArray *arguments = [NSMutableArray array];
  const char *bytes = [data bytes];
  NSUInteger start = 0;
  for (NSUInteger index = 0; index < [data length]; index++) {
    if (bytes[index]) continue;
    NSString *argument = [[[NSString alloc] initWithBytes:bytes + start length:index - start
      encoding:NSUTF8StringEncoding] autorelease];
    if (!argument) return nil;
    [arguments addObject:shellQuote(argument)]; start = index + 1;
  }
  return [arguments count] ? [arguments componentsJoinedByString:@" "] : nil;
}

@implementation WSWaylandWindowManager
- (NSRect)primaryScreenFrame
{
  CGFloat bottom = MAX(0, NSMaxY([GSCurrentServer() logicalDesktopBounds]));
  for (NSDictionary *head in [_connection outputs])
    if ([[head objectForKey:@"enabled"] boolValue] && [[head objectForKey:@"primary"] boolValue])
      return NSMakeRect([[head objectForKey:@"x"] doubleValue],
        bottom - [[head objectForKey:@"y"] doubleValue] - [[head objectForKey:@"logical_height"] doubleValue],
        [[head objectForKey:@"logical_width"] doubleValue], [[head objectForKey:@"logical_height"] doubleValue]);
  NSArray *screens = [NSScreen screens];
  return [screens count] ? [[screens objectAtIndex:0] frame] : NSZeroRect;
}
- (NSInteger)dockSettingsHeight
{
  if (!_dockSettingsHeight) {
    _dockSettingsHeight = (NSInteger)[self primaryScreenFrame].size.height;
    if (_dockSettingsHeight > 0) [_dockSettings migrateApplicationsForHeight:_dockSettingsHeight];
  }
  return _dockSettingsHeight;
}
- (id)init
{
  if (!(self = [super init])) return nil;
  _selectedTheme = [@"nextstep" copy];
  int descriptor = ws_shell_descriptor;
  ws_shell_descriptor = -1;
  _connection = [[WSShellConnection alloc] initWithFileDescriptor:descriptor];
  if (!_connection) {
    [self release];
    [NSException raise:NSInternalInconsistencyException format:@"Cannot connect to the session compositor shell interface"];
    return nil;
  }
  [_connection setScreenshotPresentation:[[[WSScreenshotPanel alloc] initWithConnection:_connection] autorelease]];
  int menuDescriptor = ws_native_menu_descriptor;
  ws_native_menu_descriptor = -1;
  if (menuDescriptor >= 0)
    _nativeMenus = [[WSNativeMenuConnection alloc] initWithShell:_connection fileDescriptor:menuDescriptor];
  OSERegisterSessionSettings(self);
  _pictures = [[WSDesktopPictures alloc] initWithConnection:_connection];
  _center = [[[NSWorkspace sharedWorkspace] notificationCenter] retain];
  _foreignApplications = [NSMutableDictionary new];
  _pendingShades = [NSMutableDictionary new];
  _launchIcons = [NSMutableDictionary new];
  _launchedCommands = [NSMutableDictionary new];
  _dockVisible = _focusEventsEnabled = YES;
  _dockSettings = [[WSDockSettings alloc] initWithDefaults:[NSUserDefaults standardUserDefaults]
    domain:@"Workspace" legacyDirectory:[WSDockSettings legacyDirectory]];
  [_connection setMaximizedDragMode:[_dockSettings maximizedDragMode]];
  _dockIcons = [NSMutableDictionary new];
  _minimizedDockIcons = [NSMutableDictionary new];
  _dockCollapsed = [[[_dockSettings dock] objectForKey:@"Collapsed"] boolValue];
  NSNotificationCenter *local = [NSNotificationCenter defaultCenter];
  [local addObserver:self selector:@selector(windowsChanged:)
    name:WSNativeMenuSelectionDidChangeNotification object:_nativeMenus];
  [local addObserver:self selector:@selector(commandDidExit:)
    name:NSTaskDidTerminateNotification object:nil];
  [local addObserver:self selector:@selector(windowsChanged:)
    name:WSShellWindowsDidChangeNotification object:_connection];
  [local addObserver:self selector:@selector(outputsChanged:)
    name:WSShellOutputsDidChangeNotification object:_connection];
  [local addObserver:self selector:@selector(outputResultChanged:)
    name:WSShellOutputResultNotification object:_connection];
  [local addObserver:self selector:@selector(desktopChanged:)
    name:WSShellDesktopsDidChangeNotification object:_connection];
  [local addObserver:self selector:@selector(iconMoved:)
    name:WSShellInteractiveMoveNotification object:_connection];
  [local addObserver:self selector:@selector(connectionClosed:)
    name:WSShellConnectionDidCloseNotification object:_connection];
  [local addObserver:self selector:@selector(keyboardChanged:)
    name:@"GSKeyboardLayoutDidChangeNotification" object:nil];
  [local addObserver:self selector:@selector(desktopApplicationsChanged:)
    name:WSDesktopApplicationsDidChange object:nil];
  [[NSDistributedNotificationCenter defaultCenter] addObserver:self selector:@selector(mouseOptionsChanged:)
    name:@"GSMouseOptionsDidChangeNotification" object:nil];
  [[NSDistributedNotificationCenter defaultCenter] addObserver:self selector:@selector(appearanceChanged:)
    name:@"WMDidChangeAppearanceSettingsNotification" object:nil];
  [self mouseOptionsChanged:nil];
  [self appearanceChanged:nil];
  return self;
}
- (void)mouseOptionsChanged:(NSNotification *)notification
{
  [[NSUserDefaults standardUserDefaults] synchronize];
  [_connection setDoubleClickTime:(NSUInteger)lround([OSEMouse doubleClickInterval] * 1000)];
  OSEMouse *mouse = [[OSEMouse new] autorelease];
  [_connection setMouseWheelSpeed:MAX(1, MIN(1000, [mouse wheelScrollLines]))
            primaryButtonOnRight:[mouse primaryButtonOnRight]];
}
- (void)appearanceChanged:(NSNotification *)notification
{ [_connection setTitleAppearance:[_dockSettings titleAppearance]]; }
- (void)dealloc
{
  _stopping = YES;
  [NSObject cancelPreviousPerformRequestsWithTarget:self];
  [[NSNotificationCenter defaultCenter] removeObserver:self];
  [[NSDistributedNotificationCenter defaultCenter] removeObserver:self];
  [_pictures invalidate]; [_pictures release];
  [_nativeMenus release];
  [_connection release]; [_center release]; [_recyclerIcon release]; [_dockSettings release];
  [_dockEntries release]; [_dockIcons release]; [_dockWindowIDs release]; [_dockTileSizes release];
  [_minimizedDockIcons release];
  [_dockApplications release]; [_dockApplicationNames release];
  [_foreignApplications release]; [_pendingShades release]; [_launchIcons release];
  [_launchedCommands release];
  [_selectedTheme release];
  [_movingIcon release];
  [super dealloc];
}
- (void)prepareForTermination
{
  _stopping = YES;
  [_pictures invalidate];
  [_nativeMenus invalidate];
  [NSObject cancelPreviousPerformRequestsWithTarget:self];
  [[NSNotificationCenter defaultCenter] removeObserver:self];
  [[NSDistributedNotificationCenter defaultCenter] removeObserver:self];
  _processManager = nil;
}
- (void)outputsChanged:(NSNotification *)notification
{
  if (_stopping) return;
  if (_startupFinished) [_pictures updateOutputs];
  /* The private inventory and AppKit's wl_output notifications may arrive in
     either order. Always lay out against the complete authoritative batch. */
  [NSObject cancelPreviousPerformRequestsWithTarget:self selector:@selector(layoutIcons) object:nil];
  [self performSelector:@selector(layoutIcons) withObject:nil afterDelay:0
    inModes:windowManagerRunLoopModes()];
  [[NSDistributedNotificationCenter defaultCenter] postNotificationName:OSEScreenDidChangeNotification
    object:WSSessionServiceName(@"OSEScreen") userInfo:nil deliverImmediately:YES];
}
- (void)desktopChanged:(NSNotification *)notification
{
  [_center postNotificationName:[self desktopChangeNotification] object:self userInfo:
    [NSDictionary dictionaryWithObject:[NSNumber numberWithUnsignedInteger:[_connection desktopIndex]] forKey:@"workspace"]];
  [self updateWorkspaceDockBadges];
}
- (void)outputResultChanged:(NSNotification *)notification
{
  [self outputsChanged:notification];
}
- (void)postThemeChange
{
  [[NSDistributedNotificationCenter defaultCenter] postNotificationName:@"NXTThemeDidChange"
    object:WSSessionServiceName(@"Workspace") userInfo:nil deliverImmediately:YES];
}

- (NSDictionary *)themeSettings:(NSDictionary *)request
{
  GSTheme *theme = [GSTheme theme];
  BOOL tigerAvailable = [theme respondsToSelector:@selector(appearanceThemeAvailable:)] &&
                        [theme respondsToSelector:@selector(setAppearanceTheme:)] &&
                        [theme appearanceThemeAvailable:@"tiger"];
  NSArray *available = tigerAvailable ? @[@"nextstep", @"tiger"] : @[@"nextstep"];
  id choice = [request objectForKey:@"theme"];
  NSString *error = nil;
  if (choice) {
    if (![choice isEqual:@"nextstep"] && ![choice isEqual:@"tiger"]) error = @"Invalid theme selection.";
    else if (![available containsObject:choice]) error = @"The Tiger theme is unavailable.";
    else if (![choice isEqual:_selectedTheme]) {
      if ([theme setAppearanceTheme:choice]) {
        [_selectedTheme release];
        _selectedTheme = [choice copy];
        [self performSelector:@selector(postThemeChange) withObject:nil afterDelay:0];
      } else error = @"The appearance could not be applied.";
    }
  }
  NSMutableDictionary *result = [NSMutableDictionary dictionaryWithDictionary:@{
    @"theme": _selectedTheme,
    @"available": available
  }];
  if (error) [result setObject:error forKey:@"error"];
  return result;
}
- (bycopy NSData *)nextspaceSettingsRequest:(bycopy NSData *)bytes
{
  NSDictionary *request = OSESessionSettingsDecode(bytes);
  if ([[request objectForKey:@"schema"] integerValue] != 1) return nil;
  NSString *action = [request objectForKey:@"action"];
  if ([action isEqual:@"theme"]) return OSESessionSettingsEncode([self themeSettings:request]);
  if ([action isEqual:@"wallpaper-library"]) {
    NSString *path = [[NSBundle mainBundle] pathForResource:@"DesktopPictures" ofType:nil];
    return path ? OSESessionSettingsEncode(@{@"directory":path}) : nil;
  }
  if ([action isEqual:@"wallpaper"]) {
    NSDictionary *settings = [_pictures preferences:request];
    return settings ? OSESessionSettingsEncode(settings) : nil;
  }
  if ([action isEqual:@"dock-displays"]) {
    NSArray *heads = [_connection outputs];
    NSString *name = [request objectForKey:@"output"];
    id value = [request objectForKey:@"visible"];
    if (name || value) {
      if (![name isKindOfClass:[NSString class]] || ![value isKindOfClass:[NSNumber class]]) return nil;
      NSDictionary *selected = nil;
      for (NSDictionary *head in heads) if ([[head objectForKey:@"name"] isEqual:name]) { selected = head; break; }
      if (!selected || ![_dockSettings setShowsDock:[value boolValue] onDisplay:displayPreferenceKey(selected, heads)]) return nil;
      [self layoutIcons];
    }
    NSMutableDictionary *visibility = [NSMutableDictionary dictionary];
    for (NSDictionary *head in heads)
      [visibility setObject:@([_dockSettings showsDockOnDisplay:displayPreferenceKey(head, heads)]) forKey:[head objectForKey:@"name"]];
    return OSESessionSettingsEncode(visibility);
  }
  if ([action isEqual:@"desktop-state"]) return OSESessionSettingsEncode(
    [NSDictionary dictionaryWithObjectsAndKeys:[NSNumber numberWithUnsignedInteger:[_connection desktopIndex]], @"current",
      [NSNumber numberWithUnsignedInteger:[_connection desktopCount]], @"count", nil]);
  if ([action isEqual:@"desktop-settings"]) return OSESessionSettingsEncode([self desktopSettings:request]);
  return [_connection nextspaceSettingsRequest:bytes];
}
- (void)connectionClosed:(NSNotification *)notification
{
  /* The supervisor can restart Workspace on a new capability. */
  ws_quit_code = (WorkspaceExitCode)1;
  [NSApp stop:self];
  [NSApp postEvent:[NSEvent otherEventWithType:NSApplicationDefined location:NSZeroPoint
    modifierFlags:0 timestamp:0 windowNumber:0 context:nil subtype:0 data1:0 data2:0] atStart:YES];
}
- (NSString *)serverVersion { return @"NEXTSPACE Wayland compositor (shell v11)"; }
- (BOOL)canLockScreen
{
  return [_connection canLockScreen] &&
    [[[NSProcessInfo processInfo] arguments] containsObject:@"--nextspace-lock-available"];
}
- (void)lockScreen
{
  if ([self canLockScreen]) [_connection lockScreen];
}
- (NSDictionary *)metadataForWindow:(NSWindow *)window
{
  for (NSDictionary *entry in [_connection windows]) {
    if ([[entry objectForKey:@"pid"] intValue] == getpid() &&
        !([[entry objectForKey:@"flags"] unsignedIntValue] & 2) &&
        [[entry objectForKey:@"client_id"] integerValue] == [window windowNumber]) return entry;
  }
  return nil;
}
- (NSString *)stateForWindow:(NSWindow *)window
{
  NSDictionary *entry = [self metadataForWindow:window];
  if (!entry) return nil;
  unsigned flags = [[entry objectForKey:@"flags"] unsignedIntValue];
  return flags & 8 ? @"Miniaturized" : flags & 16 ? @"Shaded" : flags & 32 ? @"Hidden" : @"Normal";
}
- (void)setWindow:(NSWindow *)window shaded:(BOOL)shaded
{
  NSDictionary *entry = [self metadataForWindow:window];
  if (entry) [_connection setWindow:[entry objectForKey:@"id"] shaded:shaded];
  else if (window) [_pendingShades setObject:@(shaded) forKey:@([window windowNumber])];
}
- (NSArray *)undockedApplications
{
  NSMutableArray *applications = [NSMutableArray array];
  NSMutableSet *pids = [NSMutableSet set];
  NSMutableArray *candidates = [NSMutableArray arrayWithArray:[_connection runningApplications]];
  for (NSDictionary *window in [_connection windows])
    if (![_connection runningApplicationForWindow:window]) [candidates addObject:window];
  for (NSDictionary *window in candidates) {
    NSNumber *pid = [window objectForKey:@"pid"];
    if ([pid intValue] <= 1 || [pid intValue] == getpid() || [pid intValue] == [_nativeMenus hostPID] ||
        [pids containsObject:pid] ||
        ([[window objectForKey:@"flags"] unsignedIntValue] & 2)) continue;
    [pids addObject:pid];
    if ([self pinForName:[self dockNameForWindow:window amongPins:_dockEntries]]) continue;
    NSString *command = commandForPID([pid intValue]);
    if (command) [applications addObject:@{@"Name": [windowApplicationName(window) stringByAppendingString:@".GNUstep"],
                                         @"Command": command}];
  }
  return applications;
}
- (BOOL)isApplicationRunning:(NSString *)name
{
  if ([name hasSuffix:@".GNUstep"]) name = [name substringToIndex:[name length] - 8];
  for (NSDictionary *application in [_connection runningApplications])
    if ([windowApplicationName(application) isEqualToString:name] ||
        [[application objectForKey:@"identity"] isEqualToString:name]) return YES;
  for (NSDictionary *window in [_connection windows])
    if ([windowApplicationName(window) isEqualToString:name]) return YES;
  return NO;
}
- (pid_t)executeCommand:(NSString *)command
{
  if (![command length]) return 0;
  @try {
    NSArray *arguments = commandArguments(command);
    if (![arguments count]) return 0;
    NSTask *task = [NSTask launchedTaskWithLaunchPath:[arguments objectAtIndex:0]
      arguments:[arguments subarrayWithRange:NSMakeRange(1, [arguments count] - 1)]];
    [_launchedCommands setObject:[task launchPath] forKey:@([task processIdentifier])];
    return [task processIdentifier];
  } @catch (NSException *exception) { NSLog(@"Cannot launch %@: %@", command, [exception reason]); return 0; }
}
- (void)commandDidExit:(NSNotification *)notification
{
  NSTask *task = [notification object];
  NSNumber *pid = @([task processIdentifier]);
  NSString *path = [_launchedCommands objectForKey:pid];
  if (!path) return;
  /* Keep metadata only; observing a launch must not change child lifetime. */
  int status = [task terminationStatus];
  if (status || getenv("NEXTSPACE_WAYLAND_CAPTURE_DIR"))
    NSLog(@"Dock process %@ (%@) exited: status=%d reason=%ld", pid,
      [path lastPathComponent], status, (long)[task terminationReason]);
  [_launchedCommands removeObjectForKey:pid];
}
- (void)unhideWorkspace
{
  [NSApp unhide:self];
  for (NSDictionary *entry in [_connection windows])
    if ([[entry objectForKey:@"pid"] intValue] == getpid())
      [_connection setWindow:[entry objectForKey:@"id"] presented:YES];
  [self layoutIcons];
}
- (void)hideOtherApplications
{
  NSMutableSet *native = [NSMutableSet set];
  for (NSDictionary *application in [[NSWorkspace sharedWorkspace] launchedApplications]) {
    if ([[application objectForKey:@"NSApplicationProcessIdentifier"] intValue] == getpid()) continue;
    @try {
      NSConnection *connection = [NSConnection connectionWithRegisteredName:
        WSSessionServiceName([application objectForKey:@"NSApplicationName"]) host:@""];
      [connection setRequestTimeout:1]; [connection setReplyTimeout:1];
      id proxy = [connection rootProxy];
      if (proxy) {
        [proxy hide:NSApp];
        [native addObject:[NSNumber numberWithInt:[[application objectForKey:@"NSApplicationProcessIdentifier"] intValue]]];
      }
    } @catch (NSException *exception) { NSLog(@"Cannot hide application: %@", [exception reason]); }
  }
  for (NSDictionary *window in [_connection windows]) {
    if ([[window objectForKey:@"pid"] intValue] != getpid() &&
        ![native containsObject:[window objectForKey:@"pid"]] &&
        !([[window objectForKey:@"style"] unsignedIntValue] & (NSIconWindowMask | NSMiniWindowMask)))
      [_connection setWindow:[window objectForKey:@"id"] presented:NO];
  }
}
- (void)beginApplicationLaunch:(NSDictionary *)info fromPoint:(NSPoint)point
{
  NSString *path = [info objectForKey:@"LaunchPath"];
  if (!path || [_launchIcons objectForKey:path]) return;
  NSWindow *window = [[WSNativeIconWindow alloc] initWithContentRect:NSMakeRect(point.x, point.y, 64, 64)
    styleMask:NSIconWindowMask backing:NSBackingStoreBuffered defer:NO];
  WSIconTileView *icon = [[WSIconTileView alloc] initWithFrame:NSMakeRect(0, 0, 64, 64)];
  [icon setImage:[[[NSImage alloc] initWithContentsOfFile:[info objectForKey:@"IconPath"]] autorelease]];
  [window setContentView:icon]; [icon release];
  [window setLevel:NSDockWindowLevel]; [window setReleasedWhenClosed:NO];
  [_launchIcons setObject:window forKey:path]; [window release];
  [window orderFrontRegardless];
}
- (void)endApplicationLaunch:(NSString *)command
{
  NSWindow *window = [_launchIcons objectForKey:command];
  [window orderOut:self]; [_launchIcons removeObjectForKey:command];
}
- (void)observeApplicationEventsFor:(ProcessManager *)manager
{
  _processManager = manager;
  [self windowsChanged:nil];
}
- (BOOL)terminateApplication:(NSDictionary *)info
{
  NSSet *pids = [info objectForKey:@"NSApplicationProcessIdentifier"];
  for (NSDictionary *window in [_connection windows])
    if ([pids containsObject:[window objectForKey:@"pid"]]) [_connection closeWindow:[window objectForKey:@"id"]];
  NSDate *deadline = [NSDate dateWithTimeIntervalSinceNow:2];
  while ([deadline timeIntervalSinceNow] > 0) {
    BOOL running = NO;
    for (NSDictionary *window in [_connection windows])
      if ([pids containsObject:[window objectForKey:@"pid"]]) { running = YES; break; }
    if (!running) return YES;
    [[NSRunLoop currentRunLoop] runMode:NSDefaultRunLoopMode
      beforeDate:[NSDate dateWithTimeIntervalSinceNow:0.02]];
  }
  return NO;
}
- (NSString *)keyboardLayoutBadgeForNotification:(NSNotification *)notification
{
  GSDisplayServer *server = GSCurrentServer();
  [_connection refreshInputSettings];
  NSArray *names = [[[_connection inputSettings] objectForKey:@"layout"] componentsSeparatedByString:@","];
  NSInteger index = [server keyboardLayoutIndex];
  return [names count] > 1 && index >= 0 && index < [names count] ? [names objectAtIndex:index] : @"";
}
- (void)keyboardChanged:(NSNotification *)notification
{
  [_center postNotificationName:[self keyboardLayoutChangeNotification] object:self];
  [self updateWorkspaceDockBadges];
}
- (BOOL)isDockVisible { return _dockVisible; }
- (void)setDockVisible:(BOOL)visible { _dockVisible = visible; [self layoutIcons]; }
- (BOOL)isDockCollapsed { return _dockCollapsed; }
- (void)setDockCollapsed:(BOOL)collapsed
{
  if ([_dockSettings setDockValue:collapsed ? @"Yes" : @"No" forKey:@"Collapsed"]) {
    _dockCollapsed = collapsed; [self layoutIcons];
  }
}
- (NSInteger)desktopIndex { return [_connection desktopIndex]; }
- (NSDictionary *)desktopSettings:(NSDictionary *)changes
{
  NSUserDefaults *defaults = [NSUserDefaults standardUserDefaults];
  NSArray *names = [changes objectForKey:@"names"];
  id requested = [changes objectForKey:@"shortcuts"];
  id requestedDisabled = [changes objectForKey:@"disabled"];
  BOOL captureShortcuts = [_connection supportsCaptureShortcuts];
  if (names) {
    if (![names isKindOfClass:[NSArray class]] || ![names count] || [names count] > 32) return nil;
    for (id name in names)
      if (![name isKindOfClass:[NSString class]] || ![name length] || [name length] > 128) return nil;
  }
  NSMutableDictionary *shortcuts = [[desktopShortcuts() mutableCopy] autorelease];
  NSMutableSet *disabled = [NSMutableSet setWithArray:[defaults arrayForKey:@"WaylandDisabledShortcuts"] ?: @[]];
  if (requested) {
    if (![requested isKindOfClass:[NSDictionary class]]) return nil;
    for (id key in requested) {
      id value = [requested objectForKey:key];
      if (![WSDesktopShortcutNames() containsObject:key] || ![value isKindOfClass:[NSString class]] || [value length] > 128) return nil;
      if (!captureShortcuts &&
          [WSDesktopShortcutNames() indexOfObject:key] >= NEXTSPACE_SHELL_V1_SHORTCUT_ACTION_CAPTURE_SCREEN) {
        if ([value isEqual:[shortcuts objectForKey:key]] ||
            ([disabled containsObject:key] && [value caseInsensitiveCompare:@"None"] == NSOrderedSame)) continue;
        return nil;
      }
      // Older clients send the effective bindings, including "None".
      // Preserve a disabled shortcut's remembered value on such round trips.
      if (!requestedDisabled && [disabled containsObject:key] &&
          [value caseInsensitiveCompare:@"None"] == NSOrderedSame) continue;
      [shortcuts setObject:value forKey:key];
      [disabled removeObject:key];
    }
  }
  if (requestedDisabled) {
    if (![requestedDisabled isKindOfClass:[NSArray class]]) return nil;
    for (id name in requestedDisabled) {
      if (![WSDesktopShortcutNames() containsObject:name]) return nil;
    }
    if (!captureShortcuts) {
      NSArray *all = WSDesktopShortcutNames();
      for (NSUInteger i = NEXTSPACE_SHELL_V1_SHORTCUT_ACTION_CAPTURE_SCREEN; i < [all count]; i++)
        if ([disabled containsObject:all[i]] != [requestedDisabled containsObject:all[i]]) return nil;
    }
    disabled = [NSMutableSet setWithArray:requestedDisabled];
  }
  NSArray *disabledNames = [disabled allObjects];
  NSDictionary *active = enabledDesktopShortcuts(shortcuts, disabledNames);
  if ((requested || requestedDisabled) &&
      ![[[_connection setShortcuts:shortcutValues(active, captureShortcuts)] objectForKey:@"success"] boolValue]) return nil;
  if (names && ![_connection configureDesktops:[names count]]) return nil;
  if (requested) [defaults setObject:shortcuts forKey:@"WaylandShortcuts"];
  if (requested || requestedDisabled)
    [defaults setObject:disabledNames forKey:@"WaylandDisabledShortcuts"];
  if (names) [defaults setObject:names forKey:@"WaylandDesktops"];
  if (names || requested || requestedDisabled) [defaults synchronize];
  return [NSDictionary dictionaryWithObjectsAndKeys:[defaults arrayForKey:@"WaylandDesktops"] ?: [NSArray array], @"names",
    active, @"shortcuts", shortcuts, @"bindings", disabledNames, @"disabled",
    WSDefaultDesktopShortcuts(), @"defaults", @(captureShortcuts), @"captureShortcuts",
    [NSNumber numberWithUnsignedInteger:[_connection desktopIndex]], @"current", nil];
}
- (BOOL)shouldRestoreWorkspaceWindows
{
  NSInteger height = (NSInteger)[self primaryScreenFrame].size.height;
  for (id entry in [_dockSettings applicationsForHeight:height])
    if ([entry isKindOfClass:[NSDictionary class]] && [[entry objectForKey:@"Name"] isEqualToString:@"Workspace.GNUstep"])
      return [[entry objectForKey:@"AutoLaunch"] boolValue];
  return YES;
}
- (NSWindow *)newRecyclerIconForRecycler:(Recycler *)recycler
{
  NSWindow *window = [[WSNativeIconWindow alloc] initWithContentRect:NSMakeRect(0, 0, 64, 64)
    styleMask:NSIconWindowMask backing:NSBackingStoreBuffered defer:NO];
  [window setTitle:@"Recycler"]; [window setReleasedWhenClosed:NO];
  [window setLevel:NSDockWindowLevel]; [window setExcludedFromWindowsMenu:YES];
  _recycler = recycler;
  _recyclerIcon = [window retain];
  return window;
}
- (void)desktopApplicationsChanged:(NSNotification *)notification
{
  _dockHeight = 0;
  [self layoutIcons];
}

- (void)finishStartup
{
  NSUserDefaults *preferences = [NSUserDefaults standardUserDefaults];
  NSArray *names = [preferences arrayForKey:@"WaylandDesktops"];
  if (![names count]) {
    NSString *stateFile = [@"~/Library/Preferences/.NextSpace/WMState.plist" stringByExpandingTildeInPath];
    NSDictionary *state = [NSDictionary dictionaryWithContentsOfFile:stateFile];
    if (!state) state = [NSDictionary dictionaryWithContentsOfFile:[[NSBundle mainBundle] pathForResource:@"WMState" ofType:@"plist"]];
    NSMutableArray *imported = [NSMutableArray array];
    for (id entry in ([state objectForKey:@"Desktops"] ?: [state objectForKey:@"Workspaces"])) {
      id name = [entry isKindOfClass:[NSDictionary class]] ? [entry objectForKey:@"Name"] : entry;
      if ([name isKindOfClass:[NSString class]] && [name length] && [imported count] < 32) [imported addObject:name];
    }
    if (![imported count]) for (NSUInteger index = 1; index <= 4; index++)
      [imported addObject:[NSString stringWithFormat:@"Workspace %lu", (unsigned long)index]];
    [preferences setObject:imported forKey:@"WaylandDesktops"]; [preferences synchronize]; names = imported;
  }
  [_connection configureDesktops:MIN(32, [names count])];
  NSDictionary *active = enabledDesktopShortcuts(desktopShortcuts(), [preferences arrayForKey:@"WaylandDisabledShortcuts"]);
  if (![[[_connection setShortcuts:shortcutValues(active, [_connection supportsCaptureShortcuts])] objectForKey:@"success"] boolValue])
    NSLog(@"Saved desktop shortcuts were rejected; keeping the compositor bindings.");
  /* Only the supervisor's first shell restores durable settings. Restarting
     Workspace must preserve the live compositor and unrelated clients. */
  if ([[[NSProcessInfo processInfo] arguments] containsObject:@"--nextspace-restore-settings"]) {
    OSEScreen *screen = [OSEScreen sharedScreen];
    // A Mac review starts with the host display's preferred virtual GPU mode.
    NSString *reviewMode = [[[NSProcessInfo processInfo] environment] objectForKey:@"NEXTSPACE_PREVIEW_DISPLAY_MODE"];
    if (![reviewMode length] && [screen savedDisplayLayout] && ![screen applySavedDisplayLayout])
      NSLog(@"Saved Wayland display layout was rejected; keeping the usable startup layout.");
    OSEDefaults *defaults = [OSEDefaults globalUserDefaults];
    [OSEKeyboard configureWithDefaults:defaults];
    [OSEMouse configureWithDefaults:defaults];
    CGFloat red, green, blue;
    if ([screen savedBackgroundColorRed:&red green:&green blue:&blue])
      [screen setBackgroundColorRed:red green:green blue:blue];
  }
  [_pictures updateOutputs];
  if ([[[NSProcessInfo processInfo] arguments] containsObject:@"--nextspace-restore-settings"]) [_pictures advanceOnLogin];
  _startupFinished = YES;
  for (id entry in [_dockSettings applicationsForHeight:[self dockSettingsHeight]])
    if ([entry isKindOfClass:[NSDictionary class]] && [[entry objectForKey:@"AutoLaunch"] boolValue] &&
        ![[entry objectForKey:@"Name"] isEqualToString:@"Workspace.GNUstep"] &&
        ![[entry objectForKey:@"Name"] isEqualToString:@"Recycler.GNUstep"])
      [self launchDockEntry:entry];
  [self layoutIcons];
}
- (void)setFocusEventsEnabled:(BOOL)enabled { _focusEventsEnabled = enabled; }
- (void)updateScreenParameters { [self layoutIcons]; }
- (void)updateUsableArea { [self layoutIcons]; }
- (NSNotificationCenter *)notificationCenter { return _center; }
- (NSString *)desktopChangeNotification { return @"WSWaylandDesktopDidChange"; }
- (NSString *)keyboardLayoutChangeNotification { return @"WSWaylandKeyboardLayoutDidChange"; }
- (NSInteger)dockLevel
{
  NSDictionary *dock = [_dockSettings dock];
  return [[dock objectForKey:@"Lowered"] boolValue] ?
    ([[dock objectForKey:@"AutoRaiseLower"] boolValue] ? -1000 : 0) : 5;
}
- (NSArray *)supportedDockLevels { return @[@0, @5, @(-1000)]; }
- (void)setDockLevel:(NSInteger)level
{
  if ([[self supportedDockLevels] containsObject:@(level)] && [_dockSettings setDockLevel:level]) {
    [NSObject cancelPreviousPerformRequestsWithTarget:self selector:@selector(raiseDock) object:nil];
    [NSObject cancelPreviousPerformRequestsWithTarget:self selector:@selector(lowerDock) object:nil];
    _dockHovering = _dockAutoRaised = NO;
    [self layoutIcons];
    [self applyDockOrder];
  }
}
- (NSInteger)dockSlotCount
{ return [_dockEntries count] + 2; }
- (NSDictionary *)dockApplicationAtSlot:(NSInteger)slot
{
  if (slot < 0 || slot >= [self dockSlotCount]) return nil;
  if (slot == [self dockSlotCount] - 1)
    return @{ @"Name": @"Recycler.GNUstep", @"Command": @"", @"Lock": @"Yes" };
  if (slot > 0) return [_dockEntries objectAtIndex:slot - 1];
  for (id entry in [_dockSettings applicationsForHeight:[self dockSettingsHeight]])
    if ([entry isKindOfClass:[NSDictionary class]] &&
        [[entry objectForKey:@"Name"] isEqual:@"Workspace.GNUstep"]) return entry;
  return @{ @"Name": @"Workspace.GNUstep", @"Command": @"", @"Lock": @"Yes" };
}
- (NSImage *)imageForDockApplication:(NSDictionary *)entry
{
  NSString *name = [entry objectForKey:@"Name"];
  if ([name isEqualToString:@"Workspace.GNUstep"]) return [NSApp applicationIconImage];
  if ([name isEqualToString:@"Recycler.GNUstep"]) return [NSImage imageNamed:@"RecyclerEmpty"];
  NSString *path = [_dockSettings iconPathForApplication:name];
  NSImage *image = path ? [[[NSImage alloc] initWithContentsOfFile:path] autorelease] : nil;
  if (!image && path) image = [NSImage imageNamed:path];
  if (!image) {
    WSDesktopApplication *desktop = WSDesktopApplicationForID(name) ?:
      WSDesktopApplicationForWindowID([name stringByDeletingPathExtension]);
    image = [desktop image];
  }
  if (!image) {
    NSString *application = [[NSApp delegate] fullPathForApplication:[name stringByDeletingPathExtension]];
    if (!application) {
      NSArray *arguments = commandArguments([entry objectForKey:@"Command"]);
      if ([arguments count]) {
        application = [arguments objectAtIndex:0];
        NSString *parent = [application stringByDeletingLastPathComponent];
        if ([[parent pathExtension] isEqualToString:@"app"]) application = parent;
      }
    }
    if (application) image = [[NSApp delegate] iconForFile:application];
  }
  return image ?: [NSImage imageNamed:@"NXUnknownApplication"];
}
- (NSImage *)dockImageAtSlot:(NSInteger)slot
{
  NSDictionary *entry = [self dockApplicationAtSlot:slot];
  return entry ? [self imageForDockApplication:entry] : nil;
}
- (NSString *)dockChangeNotification { return @"WSWaylandDockDidChange"; }
- (void)dockSettingsChanged
{
  _dockHeight = 0;
  [self layoutIcons];
  [_center postNotificationName:[self dockChangeNotification] object:self];
}
- (void)setDockValue:(NSString *)value forKey:(NSString *)key atSlot:(NSInteger)slot
{
  NSString *name = [[self dockApplicationAtSlot:slot] objectForKey:@"Name"];
  if (name && [_dockSettings setValue:value forKey:key application:name
      height:[self dockSettingsHeight]]) [self dockSettingsChanged];
}
- (void)setDockImageAtPath:(NSString *)path atSlot:(NSInteger)slot
{
  NSString *name = [[self dockApplicationAtSlot:slot] objectForKey:@"Name"];
  if (name && [_dockSettings setIconPath:path forApplication:name]) [self dockSettingsChanged];
}
- (NSString *)dockNameForWindow:(NSDictionary *)window amongPins:(NSArray *)pins
{
  window = [_connection runningApplicationForWindow:window] ?: window;
  NSString *identifier = windowApplicationName(window);
  WSDesktopApplication *desktop = desktopApplicationForWindow(window);
  NSString *executable = nil;
  for (NSDictionary *entry in pins) {
    NSString *name = [entry objectForKey:@"Name"];
    NSString *instance = [name stringByDeletingPathExtension];
    if ([identifier isEqualToString:instance] || [identifier isEqualToString:[name pathExtension]] ||
        (desktop && [desktop isEqual:WSDesktopApplicationForWindowID(instance)])) return name;
    /* Match a pinned command when a toolkit reports a different application ID. */
    NSString *path = [commandArguments([entry objectForKey:@"Command"]) firstObject];
    if ([path isAbsolutePath]) {
      if (!executable) executable = nativeWindowExecutable(window) ?: @"";
      if ([[path stringByResolvingSymlinksInPath] isEqualToString:executable]) return name;
    }
  }
  if (desktop) return [desktop identifier];
  NSString *name = [[window objectForKey:@"app_id"] length] ? identifier :
    [(executable ?: nativeWindowExecutable(window)) lastPathComponent];
  if (![name length]) name = identifier;
  return [name length] ? [name stringByAppendingString:@".GNUstep"] : nil;
}
- (void)launchDockEntry:(NSDictionary *)entry
{
  NSString *command = [entry objectForKey:@"Command"];
  if ([command length]) {
    [self executeCommand:command];
    return;
  }
  WSDesktopApplication *desktop = WSDesktopApplicationForID([entry objectForKey:@"Name"]);
  NSString *error = nil;
  if (desktop && ![desktop launchWithError:&error])
    NSLog(@"Cannot open %@: %@", [desktop name], error);
}
- (BOOL)activateApplicationMatching:(BOOL (^)(NSDictionary *))matches onOutput:(NSNumber *)output
{
  BOOL found = NO;
  NSDictionary *candidate = nil;
  unsigned candidateFlags = 0;
  for (NSDictionary *window in [_connection windows]) {
    unsigned style = [[window objectForKey:@"style"] unsignedIntValue];
    if ((style & (NSIconWindowMask | NSMiniWindowMask)) || !matches(window)) continue;
    found = YES;
    [_connection setWindow:[window objectForKey:@"id"] presented:YES];
    unsigned flags = [[window objectForKey:@"flags"] unsignedIntValue];
    if (!(flags & NEXTSPACE_SHELL_V1_FLAGS_ACCEPTS_FOCUS) ||
        (flags & NEXTSPACE_SHELL_V1_FLAGS_CLIENT_HIDDEN)) continue;
    if (!candidate || ((candidateFlags & NEXTSPACE_SHELL_V1_FLAGS_MINIMIZED) &&
                       !(flags & NEXTSPACE_SHELL_V1_FLAGS_MINIMIZED))) {
      candidate = window;
      candidateFlags = flags;
    }
  }
  if (candidate) {
    NSNumber *identifier = [candidate objectForKey:@"id"];
    [_connection activateDockWindow:identifier onOutput:output];
    if ((candidateFlags & (NEXTSPACE_SHELL_V1_FLAGS_SHADED | NEXTSPACE_SHELL_V1_FLAGS_MINIMIZED)) ==
        NEXTSPACE_SHELL_V1_FLAGS_SHADED)
      [_connection setWindow:identifier shaded:YES];
  }
  return found;
}
- (BOOL)activateRunningApplicationAtPath:(NSString *)executablePath
{
  if (![executablePath isAbsolutePath]) return NO;
  NSString *path = [executablePath stringByResolvingSymlinksInPath];
  return [self activateApplicationMatching:^BOOL(NSDictionary *window) {
    return [path isEqualToString:nativeWindowExecutable(window)];
  } onOutput:nil];
}
- (void)activateDockApplication:(NSString *)name onOutput:(NSNumber *)output
{
  NSDictionary *pin = [self pinForName:name];
  NSArray *pins = pin ? @[pin] : _dockEntries;
  if ([self activateApplicationMatching:^BOOL(NSDictionary *window) {
    if ([name isEqual:@"Workspace.GNUstep"]) return [[window objectForKey:@"pid"] intValue] == getpid();
    return [name isEqualToString:[self dockNameForWindow:window amongPins:pins]];
  } onOutput:output]) return;
  if (pin) [self launchDockEntry:pin];
  else if ([name isEqual:@"Workspace.GNUstep"]) [NSApp activateIgnoringOtherApps:YES];
  else if (WSDesktopApplicationForID(name)) [self launchDockEntry:@{@"Name": name}];
}
- (void)restoreDockWindow:(NSNumber *)identifier onOutput:(NSNumber *)output
{
  NSDictionary *window = [_connection windowForID:identifier];
  if ([[window objectForKey:@"flags"] unsignedIntValue] & NEXTSPACE_SHELL_V1_FLAGS_MINIMIZED)
    [_connection activateDockWindow:identifier onOutput:output];
}
- (NSWindow *)dockTileWithName:(NSString *)name preview:(NSNumber *)identifier
{
  NSWindow *window = [[[WSNativeIconWindow alloc] initWithContentRect:NSMakeRect(0, 0, 64, 64)
    styleMask:identifier ? NSMiniWindowMask : NSIconWindowMask backing:NSBackingStoreBuffered defer:NO] autorelease];
  WSNativeDockIconView *icon = [[WSNativeDockIconView alloc] initWithName:name preview:identifier manager:self];
  [window setContentView:icon]; [icon release];
  [window setReleasedWhenClosed:NO]; [window setLevel:NSDockWindowLevel];
  [window setExcludedFromWindowsMenu:YES];
  return window;
}
- (void)removeIcons:(NSMutableDictionary *)icons except:(NSSet *)keys
{
  for (id key in [icons allKeys])
    if (![keys containsObject:key]) {
      NSWindow *tile = [icons objectForKey:key];
      NSNumber *identifier = [[self metadataForWindow:tile] objectForKey:@"id"];
      if (identifier) [_connection setWindow:identifier presented:NO];
      [tile orderOut:self];
      [icons removeObjectForKey:key];
    }
}
- (void)setUpApplicationIcon:(NSWindow *)window entry:(NSDictionary *)entry
{
  NSString *name = [[entry objectForKey:@"Name"] stringByDeletingPathExtension];
  NSString *title = [WSDesktopApplicationForWindowID(name) name] ?: name;
  if (![[[window contentView] toolTip] isEqualToString:title]) {
    [window setTitle:title];
    [[window contentView] setToolTip:title];
  }
  [(WSIconTileView *)[window contentView] setImage:[self imageForDockApplication:entry]];
}
- (void)refreshDockForHeight:(NSInteger)height
{
  if (!_startupFinished || _dockHeight == height) return;
  _dockHeight = height;
  NSMutableArray *entries = [NSMutableArray array];
  NSMutableSet *names = [NSMutableSet set], *slots = [NSMutableSet set];
  for (id entry in [_dockSettings applicationsForHeight:[self dockSettingsHeight]]) {
    if (![entry isKindOfClass:[NSDictionary class]]) continue;
    NSString *name = [entry objectForKey:@"Name"];
    NSInteger slot = WSDockSlot(entry);
    if (![name isKindOfClass:[NSString class]] || ![name length] || slot <= 0 ||
        [name isEqualToString:@"Recycler.GNUstep"] || [name isEqualToString:@"Workspace.GNUstep"] ||
        [names containsObject:name] || [slots containsObject:@(slot)]) continue;
    [names addObject:name]; [slots addObject:@(slot)]; [entries addObject:entry];
    for (id key in _dockIcons) {
      id tileName = [key isKindOfClass:[NSArray class]] ? [key lastObject] : key;
      if ([tileName isEqual:name]) [self setUpApplicationIcon:[_dockIcons objectForKey:key] entry:entry];
    }
  }
  [entries sortUsingComparator:^NSComparisonResult(NSDictionary *a, NSDictionary *b) {
    return [@(WSDockSlot(a)) compare:@(WSDockSlot(b))];
  }];
  [_dockEntries release];
  _dockEntries = [entries copy];
}
- (NSWindow *)applicationDockTile:(NSDictionary *)entry key:(id)key output:(NSNumber *)output
{
  NSString *name = [entry objectForKey:@"Name"];
  NSWindow *tile = [_dockIcons objectForKey:key];
  if (!tile) {
    tile = [self dockTileWithName:name preview:nil];
    [self setUpApplicationIcon:tile entry:entry];
    [_dockIcons setObject:tile forKey:key];
    [tile orderFrontRegardless];
  }
  WSNativeDockIconView *icon = (WSNativeDockIconView *)[tile contentView];
  [icon setOutput:output];
  [icon updateWorkspaceBadges];
  return tile;
}
- (void)updateWorkspaceDockBadges
{
  for (id key in _dockIcons) {
    if ([key isKindOfClass:[NSArray class]] && [[key lastObject] isEqual:@"Workspace.GNUstep"])
      [(WSNativeDockIconView *)[[_dockIcons objectForKey:key] contentView] updateWorkspaceBadges];
  }
}
- (NSWindow *)recyclerDockTileForKey:(id)key
{
  if (!_recycler) return nil;
  NSWindow *tile = [_dockIcons objectForKey:key];
  if (!tile) {
    tile = [[[WSNativeIconWindow alloc] initWithContentRect:NSMakeRect(0, 0, 64, 64)
      styleMask:NSIconWindowMask backing:NSBackingStoreBuffered defer:NO] autorelease];
    RecyclerIconView *icon = [[[RecyclerIconView alloc] initWithFrame:NSMakeRect(0, 0, 64, 64) recycler:_recycler] autorelease];
    [icon mirrorRecyclerIcon];
    [tile setContentView:icon];
    [tile setTitle:@"Recycler"]; [tile setReleasedWhenClosed:NO];
    [tile setLevel:NSDockWindowLevel]; [tile setExcludedFromWindowsMenu:YES];
    [_dockIcons setObject:tile forKey:key];
    [tile orderFrontRegardless];
  }
  return tile;
}
- (NSWindow *)minimizedDockTile:(NSDictionary *)source key:(id)key output:(NSNumber *)output
{
  NSNumber *identifier = [source objectForKey:@"id"];
  NSWindow *tile = [_minimizedDockIcons objectForKey:key];
  NSString *title = [source objectForKey:@"title"];
  if (!tile) {
    NSString *name = [self dockNameForWindow:source amongPins:_dockEntries];
    tile = [self dockTileWithName:nil preview:identifier];
    [self setUpApplicationIcon:tile entry:@{@"Name": name ?: @"Unknown.GNUstep"}];
    [_minimizedDockIcons setObject:tile forKey:key];
    if ([_connection supportsDockPreviews]) [(WSIconTileView *)[tile contentView] setLivePreview:YES];
    else [_connection requestThumbnailForWindow:identifier];
    [tile orderFrontRegardless];
  }
  if ([title length] && ![title isEqualToString:[[tile contentView] toolTip]]) {
    [tile setTitle:title];
    [[tile contentView] setToolTip:title];
  }
  WSNativeDockIconView *icon = (WSNativeDockIconView *)[tile contentView];
  [icon setOutput:output];
  [icon setThumbnailData:[source objectForKey:@"thumbnail"]];
  return tile;
}
- (void)applyDockOrder
{
  if ([self dockLevel] == 5) return;
  for (NSNumber *identifier in _dockWindowIDs) [_connection orderWindow:identifier above:_dockAutoRaised];
}
- (void)raiseDock
{
  if ([self dockLevel] == -1000 && _dockVisible && _dockHovering) {
    _dockAutoRaised = YES; [self applyDockOrder];
  }
}
- (void)lowerDock
{
  if ([self dockLevel] == -1000 && !_dockHovering) {
    _dockAutoRaised = NO; [self applyDockOrder];
  }
}
- (void)updateDockHover
{
  BOOL hovering = [self dockLevel] == -1000 && _dockVisible &&
    [_dockWindowIDs containsObject:[_connection pointerWindow]];
  if (hovering == _dockHovering) return;
  _dockHovering = hovering;
  [NSObject cancelPreviousPerformRequestsWithTarget:self selector:@selector(raiseDock) object:nil];
  [NSObject cancelPreviousPerformRequestsWithTarget:self selector:@selector(lowerDock) object:nil];
  [self performSelector:hovering ? @selector(raiseDock) : @selector(lowerDock) withObject:nil
    afterDelay:[_dockSettings delayForRaising:hovering] inModes:windowManagerRunLoopModes()];
}
- (NSDictionary *)pinForName:(NSString *)name
{
  for (NSDictionary *entry in _dockEntries)
    if ([name isEqual:[entry objectForKey:@"Name"]]) return entry;
  return nil;
}
- (void)iconMoved:(NSNotification *)notification
{
  NSDictionary *event = [notification userInfo];
  NSNumber *identifier = [event objectForKey:@"id"];
  NSDictionary *window = [_connection windowForID:identifier];
  NSString *name = [_dockApplicationNames objectForKey:identifier];
  NSDictionary *pin = [self pinForName:name];
  NSUInteger phase = [[event objectForKey:@"phase"] unsignedIntegerValue];
  if (phase == NEXTSPACE_SHELL_V1_MOVE_PHASE_BEGIN) {
    [_movingIcon release]; _movingIcon = [identifier retain];
    /* A replacement Workspace can receive a surviving app's grab before its first Dock layout. */
    BOOL own = [[window objectForKey:@"pid"] intValue] == getpid();
    if ((!name && (own || _dockApplicationNames)) || [[pin objectForKey:@"Lock"] boolValue])
      [_connection cancelMove:identifier];
    return;
  }
  if ([_movingIcon isEqual:identifier]) { [_movingIcon release]; _movingIcon = nil; }
  NSInteger height = [[event objectForKey:@"screen_height"] integerValue];
  NSInteger tileSize = 0;
  for (NSDictionary *head in [_connection outputs]) {
    if ([[head objectForKey:@"x"] isEqual:[event objectForKey:@"screen_x"]] &&
        [[head objectForKey:@"y"] isEqual:[event objectForKey:@"screen_y"]] &&
        [[head objectForKey:@"logical_height"] integerValue] == height)
      tileSize = [[_dockTileSizes objectForKey:[head objectForKey:@"id"]] integerValue];
  }
  if (phase != NEXTSPACE_SHELL_V1_MOVE_PHASE_END || !window || !name) {
    [self layoutIcons];
    return;
  }

  CGFloat size = [[window objectForKey:@"width"] doubleValue];
  CGFloat right = [[event objectForKey:@"screen_x"] doubleValue] + [[event objectForKey:@"screen_width"] doubleValue];
  CGFloat x = [[event objectForKey:@"x"] doubleValue] + size / 2;
  CGFloat y = [[event objectForKey:@"y"] doubleValue] + size / 2 - [[event objectForKey:@"screen_y"] doubleValue];
  BOOL changed = NO;
  if (tileSize <= 0 || x < right - tileSize || x >= right || y < 0 || y >= height) {
    if (pin) changed = [_dockSettings removeApplication:name height:[self dockSettingsHeight]];
  } else {
    NSInteger row = y / tileSize;
    NSInteger pinCount = [_dockEntries count];
    if (row > 0 && row <= pinCount + 1) {
      NSInteger slot = row <= pinCount ? WSDockSlot([_dockEntries objectAtIndex:row - 1]) :
        MAX(1, WSDockSlot([_dockEntries lastObject]) + 1);
      if (pin) {
        if (slot != WSDockSlot(pin)) changed = [_dockSettings moveApplication:name toSlot:slot height:[self dockSettingsHeight]];
      } else {
        NSDictionary *application = [_dockApplications objectForKey:name];
        NSString *command = desktopApplicationForWindow(application) ? @"" :
          commandForPID([[application objectForKey:@"pid"] intValue]);
        if (command && !([[application objectForKey:@"flags"] unsignedIntValue] & NEXTSPACE_SHELL_V1_FLAGS_LEGACY))
          changed = [_dockSettings addApplication:@{@"Name": name, @"Command": command, @"Lock": @"No", @"AutoLaunch": @"No"}
            atSlot:slot height:[self dockSettingsHeight]];
      }
    }
  }
  if (changed) [self dockSettingsChanged];
  else [self layoutIcons];
}
- (void)layoutIcons
{
  if (_stopping || !_startupFinished) return;
  NSRect screen = [self primaryScreenFrame];
  if (NSIsEmptyRect(screen)) return;
  NSInteger height = (NSInteger)screen.size.height;
  [self refreshDockForHeight:height];

  NSArray *windows = [_connection windows];
  NSMutableDictionary *ownIcons = [NSMutableDictionary dictionary];
  NSMutableDictionary *nativeIcons = [NSMutableDictionary dictionary];
  NSMutableDictionary *applications = [NSMutableDictionary dictionary];
  NSMutableOrderedSet *applicationOrder = [NSMutableOrderedSet orderedSet];
  NSMutableDictionary *registeredNames = [NSMutableDictionary dictionary];
  NSMutableSet *applicationsWithMinimizedWindows = [NSMutableSet set];
  NSMutableArray *minimized = [NSMutableArray array];
  pid_t menuHost = [_nativeMenus hostPID];
  for (NSDictionary *application in [_connection runningApplications]) {
    pid_t pid = [[application objectForKey:@"pid"] intValue];
    if (pid == getpid() || pid == menuHost) continue;
    NSString *name = [self dockNameForWindow:application amongPins:_dockEntries];
    if (!name) continue;
    [registeredNames setObject:name forKey:[application objectForKey:@"id"]];
    if ([applications objectForKey:name]) continue;
    [applications setObject:application forKey:name];
    [applicationOrder addObject:name];
  }
  NSString *(^nameForWindow)(NSDictionary *) = ^NSString *(NSDictionary *window) {
    NSNumber *application = [window objectForKey:@"application_id"] ?: @0;
    return [registeredNames objectForKey:application] ?:
      [self dockNameForWindow:window amongPins:_dockEntries];
  };
  for (NSDictionary *window in windows) {
    NSNumber *identifier = [window objectForKey:@"id"];
    pid_t pid = [[window objectForKey:@"pid"] intValue];
    BOOL own = pid == getpid();
    unsigned style = [[window objectForKey:@"style"] unsignedIntValue];
    unsigned flags = [[window objectForKey:@"flags"] unsignedIntValue];
    if (own && [[window objectForKey:@"level"] integerValue] == NSMainMenuWindowLevel &&
        ![[window objectForKey:@"sticky"] boolValue])
      [_connection setWindow:identifier desktop:[_connection desktopIndex] sticky:YES];
    if (style & (NSIconWindowMask | NSMiniWindowMask)) {
      if (own) [ownIcons setObject:window forKey:[window objectForKey:@"client_id"]];
      else if (pid != menuHost && (style & NSIconWindowMask) && !(flags & NEXTSPACE_SHELL_V1_FLAGS_CLIENT_HIDDEN)) {
        NSString *name = nameForWindow(window);
        if (name && ![nativeIcons objectForKey:name]) [nativeIcons setObject:window forKey:name];
      }
      continue;
    }
    if (pid == menuHost || !(flags & NEXTSPACE_SHELL_V1_FLAGS_ACCEPTS_FOCUS)) continue;
    if (flags & NEXTSPACE_SHELL_V1_FLAGS_MINIMIZED) [minimized addObject:window];
    /* A parented panel belongs to the application of its parent. */
    if (own || [[window objectForKey:@"parent_id"] unsignedIntValue]) continue;
    NSString *name = nameForWindow(window);
    if (!name) continue;
    if (![applications objectForKey:name]) [applications setObject:window forKey:name];
    if ((flags & (NEXTSPACE_SHELL_V1_FLAGS_MINIMIZED | NEXTSPACE_SHELL_V1_FLAGS_CLIENT_HIDDEN)) ==
        NEXTSPACE_SHELL_V1_FLAGS_MINIMIZED)
      [applicationsWithMinimizedWindows addObject:name];
  }
  for (NSString *name in nativeIcons)
    if (![applications objectForKey:name]) [applications setObject:[nativeIcons objectForKey:name] forKey:name];

  NSMutableArray *entries = [NSMutableArray arrayWithArray:_dockEntries];
  NSSet *pinned = [NSSet setWithArray:[_dockEntries valueForKey:@"Name"]];
  for (NSString *name in [[applications allKeys] sortedArrayUsingSelector:@selector(compare:)])
    [applicationOrder addObject:name];
  for (NSString *name in applicationOrder)
    if (![pinned containsObject:name]) [entries addObject:@{@"Name": name}];

  NSArray *heads = [_connection outputs];
  NSMutableArray *dockHeads = [NSMutableArray array];
  for (NSDictionary *head in heads) {
    if (![[head objectForKey:@"enabled"] boolValue] ||
        ![_dockSettings showsDockOnDisplay:displayPreferenceKey(head, heads)]) continue;
    if ([[head objectForKey:@"primary"] boolValue]) [dockHeads insertObject:head atIndex:0];
    else [dockHeads addObject:head];
  }

  NSMutableDictionary *placements = [NSMutableDictionary dictionary];
  NSMutableDictionary *previews = [NSMutableDictionary dictionary];
  NSMutableDictionary *applicationNames = [NSMutableDictionary dictionary];
  NSMutableSet *applicationTiles = [NSMutableSet set], *previewTiles = [NSMutableSet set];
  NSMutableDictionary *tileSizes = [NSMutableDictionary dictionary];
  NSInteger count = _dockCollapsed ? 1 : 2 + [entries count] + [minimized count];
  NSInteger dockLevel = [self dockLevel] == 5 ? NSDockWindowLevel : NSNormalWindowLevel;
  for (NSDictionary *head in dockHeads) {
    NSNumber *output = [head objectForKey:@"id"];
    /* Keep the native icon windows assigned to the primary output even if
       its Dock is hidden. Other displays keep their existing copies. */
    BOOL secondary = ![[head objectForKey:@"primary"] boolValue];
    NSInteger width = [[head objectForKey:@"logical_width"] integerValue];
    NSInteger height = [[head objectForKey:@"logical_height"] integerValue];
    NSInteger gap = MIN(16, MAX(1, height - count));
    NSInteger size = MAX(1, MIN(64, MIN(width, (height - gap) / count)));
    [tileSizes setObject:@(size) forKey:output];
    CGFloat right = [[head objectForKey:@"x"] doubleValue] + width;
    CGFloat top = [[head objectForKey:@"y"] doubleValue];
    void (^place)(NSNumber *, NSInteger) = ^(NSNumber *identifier, NSInteger row) {
      if (!identifier || !_dockVisible || (_dockCollapsed && row != 0)) return;
      NSPoint point = NSMakePoint(right - size, top + (row < 0 ? height - size : row * size));
      [placements setObject:@{ @"point": [NSValue valueWithPoint:point], @"size": @(size) } forKey:identifier];
    };

    NSWindow *workspace = [NSApp iconWindow], *recycler = _recyclerIcon;
    if (secondary) {
      NSArray *workspaceKey = @[output, @"Workspace.GNUstep"];
      NSArray *recyclerKey = @[output, @"Recycler.GNUstep"];
      [applicationTiles addObject:workspaceKey]; [applicationTiles addObject:recyclerKey];
      workspace = [self applicationDockTile:@{@"Name": @"Workspace.GNUstep"} key:workspaceKey output:output];
      recycler = [self recyclerDockTileForKey:recyclerKey];
    }
    place([[ownIcons objectForKey:@([workspace windowNumber])] objectForKey:@"id"], 0);
    place([[ownIcons objectForKey:@([recycler windowNumber])] objectForKey:@"id"], -1);

    NSInteger row = 1;
    for (NSDictionary *entry in entries) {
      NSString *name = [entry objectForKey:@"Name"];
      NSDictionary *icon = secondary ? nil : [nativeIcons objectForKey:name];
      if (!icon || [pinned containsObject:name] || [applicationsWithMinimizedWindows containsObject:name]) {
        id key = secondary ? (id)@[output, name] : name;
        [applicationTiles addObject:key];
        NSWindow *tile = [self applicationDockTile:entry key:key output:output];
        /* A minimized application uses the shell's output-specific restore. */
        if (!icon || [applicationsWithMinimizedWindows containsObject:name])
          icon = [ownIcons objectForKey:@([tile windowNumber])] ?: icon;
      }
      NSNumber *identifier = [icon objectForKey:@"id"];
      if (identifier) {
        place(identifier, row);
        [applicationNames setObject:name forKey:identifier];
      }
      row++;
    }
    for (NSDictionary *source in minimized) {
      NSNumber *sourceID = [source objectForKey:@"id"];
      id key = secondary ? (id)@[output, sourceID] : sourceID;
      [previewTiles addObject:key];
      NSWindow *tile = [self minimizedDockTile:source key:key output:output];
      NSNumber *identifier = [[ownIcons objectForKey:@([tile windowNumber])] objectForKey:@"id"];
      if (identifier) {
        place(identifier, row);
        [previews setObject:sourceID forKey:identifier];
      }
      row++;
    }
  }
  [self removeIcons:_dockIcons except:applicationTiles];
  [self removeIcons:_minimizedDockIcons except:previewTiles];
  [_dockApplications release]; _dockApplications = [applications copy];
  [_dockApplicationNames release]; _dockApplicationNames = [applicationNames copy];
  [_dockTileSizes release]; _dockTileSizes = [tileSizes copy];

  for (NSDictionary *head in heads) {
    NSNumber *output = [head objectForKey:@"id"];
    NSInteger width = _dockVisible ? [[tileSizes objectForKey:output] integerValue] : 0;
    [_connection setOutput:output insets:[_dockSettings windowInsetsForDockWidth:width]];
  }
  NSArray *launchIcons = [[_launchIcons allValues] valueForKey:@"windowNumber"];
  NSMutableSet *dockIDs = [NSMutableSet set];
  NSMutableDictionary *presentation = [NSMutableDictionary dictionary];
  for (NSDictionary *window in windows) {
    if (!([[window objectForKey:@"style"] unsignedIntValue] & (NSIconWindowMask | NSMiniWindowMask))) continue;
    if ([[window objectForKey:@"pid"] intValue] == getpid() &&
        [launchIcons containsObject:[window objectForKey:@"client_id"]]) continue;
    NSNumber *identifier = [window objectForKey:@"id"];
    NSDictionary *placement = [placements objectForKey:identifier];
    BOOL visible = placement != nil;
    if (visible) {
      [dockIDs addObject:identifier];
      if (dockLevel != [[window objectForKey:@"level"] integerValue])
        [_connection setWindow:identifier level:dockLevel];
      NSPoint point = [[placement objectForKey:@"point"] pointValue];
      NSInteger size = [[placement objectForKey:@"size"] integerValue];
      if ([identifier isEqual:_movingIcon] || [identifier isEqual:[_connection movingWindow]] ||
          (point.x == [[window objectForKey:@"x"] intValue] && point.y == [[window objectForKey:@"y"] intValue] &&
           size == [[window objectForKey:@"width"] integerValue] && size == [[window objectForKey:@"height"] integerValue]))
        [placements removeObjectForKey:identifier];
    }
    BOOL presented = !([[window objectForKey:@"flags"] unsignedIntValue] & NEXTSPACE_SHELL_V1_FLAGS_NOT_PRESENTED);
    if (presented != visible) [presentation setObject:@(visible) forKey:identifier];
  }
  [_connection updateDockTiles:placements previews:previews];
  for (NSNumber *identifier in presentation)
    [_connection setWindow:identifier presented:[[presentation objectForKey:identifier] boolValue]];
  if (![_dockWindowIDs isEqual:dockIDs]) {
    [_dockWindowIDs release]; _dockWindowIDs = [dockIDs copy];
    [self applyDockOrder];
  }
  [self updateDockHover];
}
- (void)layoutMenus
{
  NSArray *windows = [_connection windows];
  pid_t active = 0, host = [_nativeMenus selectedHostPID];
  for (NSDictionary *window in windows)
    if ([[window objectForKey:@"flags"] unsignedIntValue] & 1) {
      active = [[window objectForKey:@"pid"] intValue]; break;
    }
  for (NSDictionary *window in windows) {
    NSInteger level = [[window objectForKey:@"level"] integerValue];
    unsigned flags = [[window objectForKey:@"flags"] unsignedIntValue];
    pid_t pid = [[window objectForKey:@"pid"] intValue];
    if ((flags & 2) || pid <= 1 ||
        (level != NSMainMenuWindowLevel && level != NSSubmenuWindowLevel)) continue;
    /* Native apps own their NSMenu objects. The acknowledged session host
       supplies the selected foreign app's NSMenu; it never becomes that app's
       keyboard-focus owner. Preserve client visibility while hiding peers. */
    BOOL visible = pid == active || pid == host;
    if ((!(flags & 32)) != visible)
      [_connection setWindow:[window objectForKey:@"id"] presented:visible];
  }
}
- (void)windowsChanged:(NSNotification *)notification
{
  if (_updating || _stopping) return;
  if (_movingIcon && ![_connection windowForID:_movingIcon]) { [_movingIcon release]; _movingIcon = nil; }
  _updating = YES;
  @try {
  for (NSDictionary *window in [_connection windows]) {
    if ([[window objectForKey:@"pid"] intValue] != getpid()) continue;
    NSNumber *clientID = [window objectForKey:@"client_id"];
    NSNumber *shade = [_pendingShades objectForKey:clientID];
    if (shade) {
      [_connection setWindow:[window objectForKey:@"id"] shaded:[shade boolValue]];
      [_pendingShades removeObjectForKey:clientID];
    }
  }
  [self layoutIcons];
  [self layoutMenus];
  if (_processManager && ![_processManager workspaceIsQuitting]) {
    NSMutableDictionary *present = [NSMutableDictionary dictionary];
    NSDictionary *active = nil;
    pid_t menuHost = [_nativeMenus hostPID];
    for (NSDictionary *window in [_connection windows]) {
      NSNumber *pid = [window objectForKey:@"pid"];
      /* Xwayland's client-supplied PID is not a native peer credential. */
      if ([pid intValue] <= 1 || [pid intValue] == menuHost ||
          ([[window objectForKey:@"flags"] unsignedIntValue] & 2)) continue;
      if ([pid intValue] != getpid() && [_launchIcons count]) {
        NSString *executable = [[NSFileManager defaultManager] pathContentOfSymbolicLinkAtPath:
          [NSString stringWithFormat:@"/proc/%d/exe", [pid intValue]]];
        for (NSString *path in [_launchIcons allKeys])
          if ([[path stringByResolvingSymlinksInPath] isEqualToString:executable]) [self endApplicationLaunch:path];
      }
      NSDictionary *info = registeredApplication(_processManager, pid);
      if (!info || [[info objectForKey:@"NSApplicationUsesDistributedObjects"] isEqual:@NO]) {
        info = [_foreignApplications objectForKey:pid];
        if (!info) {
          NSString *path = [[NSFileManager defaultManager] pathContentOfSymbolicLinkAtPath:
            [NSString stringWithFormat:@"/proc/%d/exe", [pid intValue]]];
          info = @{@"NSApplicationName": windowApplicationName(window),
            @"NSApplicationPath": path ?: @"--", @"NSApplicationProcessIdentifier": pid,
            @"IsXWindowApplication": @"NO", @"NSApplicationUsesDistributedObjects": @NO};
          [_processManager applicationDidLaunch:[NSNotification
            notificationWithName:NSWorkspaceDidLaunchApplicationNotification object:self userInfo:info]];
        }
        [present setObject:info forKey:pid];
      }
      if (_focusEventsEnabled && ([[window objectForKey:@"flags"] unsignedIntValue] & 1)) active = info;
    }
    for (NSNumber *pid in _foreignApplications) {
      NSDictionary *info = registeredApplication(_processManager, pid);
      BOOL native = info && ![[info objectForKey:@"NSApplicationUsesDistributedObjects"] isEqual:@NO];
      if (![present objectForKey:pid] && !native) [_processManager applicationDidTerminate:[NSNotification
        notificationWithName:NSWorkspaceDidTerminateApplicationNotification object:self
        userInfo:[_foreignApplications objectForKey:pid]]];
    }
    [_foreignApplications setDictionary:present];
    if (_focusEventsEnabled) [_processManager setActiveApplicationInfo:active];
  }
  } @finally { _updating = NO; }
}
@end
