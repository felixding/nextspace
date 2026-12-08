#import <AppKit/AppKit.h>
#import "Preferences.h"

enum { ScreenSharing, FileSharing, RemoteLogin, ServiceCount };
enum { PaneWidth = 566, PaneHeight = 316, DetailX = 200, DetailWidth = 350 };

static NSString *const ServiceNames[] = {@"Screen Sharing", @"File Sharing", @"Remote Login"};
static NSString *const ServiceIDs[] = {@"screen-sharing", @"file-sharing", @"remote-login"};

@class SharingPrefs;

@interface SharingServiceList : NSTableView
{
  SharingPrefs *owner;
}
- (void)setOwner:(SharingPrefs *)value;
@end

@interface SharingIndicator : NSView
{
  BOOL active;
}
- (void)setActive:(BOOL)value;
@end

@interface SharingPasswordPanel : NSPanel
@end

@interface SharingPrefs : NSObject <PrefsModule, NSTableViewDataSource, NSTableViewDelegate>
{
  NSView *pane, *folderDetails;
  SharingServiceList *serviceList;
  NSTableView *folderList;
  NSTextField *computer, *network, *status, *summary, *connection, *account, *message;
  SharingIndicator *indicator;
  NSButton *options, *add, *remove;
  NSPopUpButton *access;
  NSWindow *paneWindow;
  NSTimer *timer;
  NSDictionary *snapshot;
  NSString *requestError;
  NSUInteger requestID;
  NSInteger operationService, errorService;
  BOOL updating, reading, rendering;
}
- (void)toggleServiceAtRow:(NSInteger)row;
@end

@implementation SharingServiceList
- (void)setOwner:(SharingPrefs *)value { owner = value; }

- (void)mouseDown:(NSEvent *)event
{
  NSPoint point = [self convertPoint:[event locationInWindow] fromView:nil];
  NSInteger row = [self rowAtPoint:point];
  if (row >= 0 && [self columnAtPoint:point] == 0) {
    [[self window] makeFirstResponder:self];
    [self selectRowIndexes:[NSIndexSet indexSetWithIndex:row] byExtendingSelection:NO];
    if ([event clickCount] == 1) [owner toggleServiceAtRow:row];
    return;
  }
  [super mouseDown:event];
}

- (void)keyDown:(NSEvent *)event
{
  if ([[event characters] isEqualToString:@" "] && [self selectedRow] >= 0) {
    [owner toggleServiceAtRow:[self selectedRow]];
    return;
  }
  [super keyDown:event];
}
@end

@implementation SharingIndicator
- (void)setActive:(BOOL)value
{
  active = value;
  [self setNeedsDisplay:YES];
}

- (void)drawRect:(NSRect)dirtyRect
{
  NSBezierPath *dot = [NSBezierPath bezierPathWithOvalInRect:NSInsetRect([self bounds], 0.75, 0.75)];
  NSColor *color = active ? [NSColor colorWithCalibratedRed:0.36 green:0.66 blue:0.22 alpha:1] :
    [NSColor colorWithCalibratedWhite:0.65 alpha:1];
  [color setFill];
  [dot fill];
  [[color blendedColorWithFraction:0.35 ofColor:[NSColor blackColor]] setStroke];
  [dot stroke];
}
@end

@implementation SharingPasswordPanel
- (void)cancelOperation:(id)sender { [NSApp stopModalWithCode:NSCancelButton]; }
- (void)accept:(id)sender { [NSApp stopModalWithCode:NSOKButton]; }
- (void)cancel:(id)sender { [self cancelOperation:sender]; }
@end

static NSTextField *Label(NSView *parent, NSRect frame, NSString *title, BOOL bold)
{
  NSTextField *field = [[[NSTextField alloc] initWithFrame:frame] autorelease];
  [field setBezeled:NO];
  [field setDrawsBackground:NO];
  [field setEditable:NO];
  [field setSelectable:NO];
  [field setFont:bold ? [NSFont boldSystemFontOfSize:12] : [NSFont systemFontOfSize:12]];
  [field setStringValue:title];
  [parent addSubview:field];
  return field;
}

static NSButton *Button(NSView *parent, NSRect frame, NSString *title, id target, SEL action)
{
  NSButton *button = [[[NSButton alloc] initWithFrame:frame] autorelease];
  [button setTitle:title];
  [button setFont:[NSFont systemFontOfSize:12]];
  [button setTarget:target];
  [button setAction:action];
  [parent addSubview:button];
  return button;
}

static NSScrollView *ListFrame(NSView *parent, NSRect frame, BOOL scrolls)
{
  NSScrollView *scroll = [[[NSScrollView alloc] initWithFrame:frame] autorelease];
  [scroll setBorderType:NSBezelBorder];
  [scroll setHasVerticalScroller:scrolls];
  [scroll setAutohidesScrollers:YES];
  [parent addSubview:scroll];
  return scroll;
}

static NSTableColumn *Column(NSString *identifier, NSString *title, CGFloat width)
{
  NSTableColumn *column = [[[NSTableColumn alloc] initWithIdentifier:identifier] autorelease];
  [[column headerCell] setStringValue:title];
  [[column headerCell] setFont:[NSFont systemFontOfSize:11]];
  [[column dataCell] setFont:[NSFont systemFontOfSize:12]];
  [column setEditable:NO];
  [column setWidth:width];
  return column;
}

static void Divider(NSView *parent, CGFloat y)
{
  NSBox *line = [[[NSBox alloc] initWithFrame:NSMakeRect(16, y, PaneWidth - 32, 2)] autorelease];
  [line setBoxType:NSBoxSeparator];
  [parent addSubview:line];
}

@implementation SharingPrefs

- (NSString *)buttonCaption { return @"Sharing"; }
- (NSImage *)buttonImage
{
  NSString *path = [[NSBundle mainBundle] pathForResource:@"Sharing" ofType:@"png" inDirectory:@"PaneIcons"];
  return path ? [[[NSImage alloc] initWithContentsOfFile:path] autorelease] : nil;
}

- (NSArray *)searchTargets
{
  return @[
    @{@"id": ServiceIDs[ScreenSharing], @"title": ServiceNames[ScreenSharing], @"aliases": @[@"VNC", @"remote desktop"]},
    @{@"id": ServiceIDs[FileSharing], @"title": ServiceNames[FileSharing], @"aliases": @[@"SMB", @"Samba", @"shared folders"]},
    @{@"id": ServiceIDs[RemoteLogin], @"title": ServiceNames[RemoteLogin], @"aliases": @[@"SSH", @"OpenSSH"]},
  ];
}

- (NSView *)revealSearchTarget:(NSString *)identifier
{
  for (NSInteger row = 0; row < ServiceCount; row++) {
    if ([identifier isEqualToString:ServiceIDs[row]]) {
      [serviceList selectRowIndexes:[NSIndexSet indexSetWithIndex:row] byExtendingSelection:NO];
      return serviceList;
    }
  }
  return nil;
}

- (NSView *)view
{
  if (pane) return pane;
  pane = [[NSView alloc] initWithFrame:NSMakeRect(0, 0, PaneWidth, PaneHeight)];
  [Label(pane, NSMakeRect(16, 280, 112, 20), @"Computer Name:", NO) setAlignment:NSRightTextAlignment];
  computer = Label(pane, NSMakeRect(134, 280, 416, 20), @"", YES);
  [computer setSelectable:YES];
  network = Label(pane, NSMakeRect(134, 259, 416, 18), @"", NO);
  [network setSelectable:YES];
  Divider(pane, 250);

  NSScrollView *services = ListFrame(pane, NSMakeRect(16, 50, 168, 190), NO);
  serviceList = [[[SharingServiceList alloc] initWithFrame:[[services contentView] bounds]] autorelease];
  [serviceList setOwner:self];
  NSTableColumn *enabledColumn = Column(@"on", @"On", 28);
  NSButtonCell *checkbox = [[[NSButtonCell alloc] initTextCell:@""] autorelease];
  [checkbox setButtonType:NSSwitchButton];
  [checkbox setImagePosition:NSImageOnly];
  [enabledColumn setDataCell:checkbox];
  [serviceList addTableColumn:enabledColumn];
  [serviceList addTableColumn:Column(@"service", @"Service", 136)];
  [serviceList setAllowsEmptySelection:NO];
  [serviceList setAllowsColumnReordering:NO];
  [serviceList setAllowsColumnResizing:NO];
  [serviceList setRowHeight:20];
  [serviceList setDataSource:self];
  [serviceList setDelegate:self];
  [services setDocumentView:serviceList];
  [serviceList sizeLastColumnToFit];
  [serviceList selectRowIndexes:[NSIndexSet indexSetWithIndex:ScreenSharing] byExtendingSelection:NO];

  indicator = [[[SharingIndicator alloc] initWithFrame:NSMakeRect(DetailX, 225, 11, 11)] autorelease];
  [pane addSubview:indicator];
  status = Label(pane, NSMakeRect(DetailX + 16, 220, DetailWidth - 104, 20), @"", YES);
  options = Button(pane, NSMakeRect(462, 217, 88, 25), @"Options…", self, @selector(setSMBPassword:));
  summary = Label(pane, NSMakeRect(DetailX, 176, DetailWidth, 40), @"", NO);
  [[summary cell] setWraps:YES];
  connection = Label(pane, NSMakeRect(DetailX, 154, DetailWidth, 19), @"", NO);
  [connection setSelectable:YES];
  [[connection cell] setLineBreakMode:NSLineBreakByTruncatingTail];

  folderDetails = [[[NSView alloc] initWithFrame:NSMakeRect(DetailX, 49, DetailWidth, 101)] autorelease];
  [pane addSubview:folderDetails];
  Label(folderDetails, NSMakeRect(0, 82, 160, 17), @"Shared Folders:", NO);
  Label(folderDetails, NSMakeRect(174, 82, 176, 17), @"Users:", NO);
  NSScrollView *folders = ListFrame(folderDetails, NSMakeRect(0, 25, 160, 56), YES);
  folderList = [[[NSTableView alloc] initWithFrame:[[folders contentView] bounds]] autorelease];
  [folderList addTableColumn:Column(@"folder", @"", 156)];
  [folderList setHeaderView:nil];
  [folderList setRowHeight:19];
  [folderList setDataSource:self];
  [folderList setDelegate:self];
  [folders setDocumentView:folderList];
  [folderList sizeLastColumnToFit];
  add = Button(folderDetails, NSMakeRect(0, 1, 28, 23), @"+", self, @selector(addFolder:));
  [add setToolTip:@"Add a shared folder"];
  remove = Button(folderDetails, NSMakeRect(28, 1, 28, 23), @"−", self, @selector(removeFolder:));
  [remove setToolTip:@"Remove the selected share"];

  NSScrollView *users = ListFrame(folderDetails, NSMakeRect(174, 25, 176, 56), NO);
  NSView *userRow = [[[NSView alloc] initWithFrame:[[users contentView] bounds]] autorelease];
  [users setDocumentView:userRow];
  account = Label(userRow, NSMakeRect(3, 31, 64, 18), @"", NO);
  [[account cell] setLineBreakMode:NSLineBreakByTruncatingTail];
  access = [[[NSPopUpButton alloc] initWithFrame:NSMakeRect(68, 28, 102, 24) pullsDown:NO] autorelease];
  [access setFont:[NSFont systemFontOfSize:11]];
  [access addItemsWithTitles:@[@"Read Only", @"Read & Write"]];
  [access setTarget:self];
  [access setAction:@selector(changeAccess:)];
  [userRow addSubview:access];

  Divider(pane, 42);
  message = Label(pane, NSMakeRect(16, 5, PaneWidth - 32, 34), @"", NO);
  [[message cell] setWraps:YES];
  [message setSelectable:YES];
  [self render];
  return pane;
}

- (NSDictionary *)serviceAtRow:(NSInteger)row
{
  NSArray *services = [snapshot objectForKey:@"services"];
  return row >= 0 && row < (NSInteger)[services count] ? [services objectAtIndex:row] : nil;
}

- (NSArray *)folders { return [[self serviceAtRow:FileSharing] objectForKey:@"shares"]; }

- (NSDictionary *)selectedFolder
{
  NSArray *folders = [self folders];
  NSInteger row = [folderList selectedRow];
  return row >= 0 && row < (NSInteger)[folders count] ? [folders objectAtIndex:row] : nil;
}

- (NSInteger)numberOfRowsInTableView:(NSTableView *)table
{
  return table == serviceList ? ServiceCount : [[self folders] count];
}

- (id)tableView:(NSTableView *)table objectValueForTableColumn:(NSTableColumn *)column row:(NSInteger)row
{
  if (table != serviceList) return [[[self folders] objectAtIndex:row] objectForKey:@"name"];
  if ([[column identifier] isEqualToString:@"on"])
    return @([[[self serviceAtRow:row] objectForKey:@"state"] isEqual:@"on"]);
  return ServiceNames[row];
}

- (void)tableView:(NSTableView *)table willDisplayCell:(id)cell forTableColumn:(NSTableColumn *)column row:(NSInteger)row
{
  if (table == serviceList && [[column identifier] isEqualToString:@"on"])
    [cell setEnabled:!updating && [[[self serviceAtRow:row] objectForKey:@"canChange"] boolValue]];
}

- (void)tableViewSelectionDidChange:(NSNotification *)notification
{
  if (!rendering) [self render];
}

- (void)renderFolder
{
  NSDictionary *folder = [self selectedFolder];
  BOOL editable = !updating && [[[self serviceAtRow:FileSharing] objectForKey:@"canChange"] boolValue];
  [account setStringValue:folder ? [snapshot objectForKey:@"user"] : @""];
  [account setToolTip:folder ? [snapshot objectForKey:@"user"] : nil];
  [access setHidden:folder == nil];
  [access setEnabled:editable && folder != nil];
  [access selectItemAtIndex:[[folder objectForKey:@"writable"] boolValue] ? 1 : 0];
  [add setEnabled:editable];
  [remove setEnabled:editable && folder != nil];
}

- (void)render
{
  if (!pane || rendering) return;
  rendering = YES;
  NSInteger row = MAX(0, [serviceList selectedRow]);
  NSDictionary *service = [self serviceAtRow:row];
  NSString *state = [service objectForKey:@"state"];
  BOOL on = [state isEqual:@"on"];
  NSDictionary *stateLabels = @{@"on": @"On", @"off": @"Off", @"starting": @"Starting…",
                                @"stopping": @"Stopping…", @"unavailable": @"Unavailable"};
  NSString *label = updating && operationService == row ? @"Updating…" :
    (state ? [stateLabels objectForKey:state] : @"Reading…");
  [status setStringValue:[NSString stringWithFormat:@"%@: %@", ServiceNames[row], label]];
  [indicator setActive:on];
  [computer setStringValue:[snapshot objectForKey:@"host"] ?: @""];
  NSString *address = [snapshot objectForKey:@"address"];
  NSString *user = [snapshot objectForKey:@"user"];
  NSString *host = [address containsString:@":"] ? [NSString stringWithFormat:@"[%@]", address] : address;
  [network setStringValue:[address length] ? [NSString stringWithFormat:@"Network address: %@", address] : @""];
  [options setHidden:row != FileSharing];
  [options setEnabled:!updating && [[service objectForKey:@"canChange"] boolValue]];
  [folderDetails setHidden:row != FileSharing];

  NSString *description = @"", *endpoint = @"";
  switch (row) {
    case ScreenSharing:
      description = on ? [NSString stringWithFormat:@"Connect with an RSA-AES VNC viewer as %@ using the screen sharing password.", user] :
        @"Share control of the current desktop while it’s unlocked.";
      if (on && [host length]) endpoint = [NSString stringWithFormat:@"vnc://%@:5900", host];
      break;
    case FileSharing: {
      description = on ? @"Connect over SMB using your login name and the password set in Options." :
        @"Share selected folders over SMB. Set your SMB password in Options.";
      NSDictionary *folder = [self selectedFolder];
      NSString *share = [[folder objectForKey:@"name"]
        stringByAddingPercentEncodingWithAllowedCharacters:[NSCharacterSet URLPathAllowedCharacterSet]];
      if (on && [host length]) endpoint = [NSString stringWithFormat:@"smb://%@%@", host,
        share ? [@"/" stringByAppendingString:share] : @""];
      break;
    }
    case RemoteLogin:
      description = on ? @"Connect from a terminal using an authorized SSH key for your account." :
        @"Allow remote shell access with an authorized SSH key.";
      if (on && [address length]) endpoint = [NSString stringWithFormat:@"ssh -p 2222 %@@%@", user, address];
      break;
  }
  [summary setStringValue:description];
  if (![[connection stringValue] isEqualToString:endpoint]) [connection setStringValue:endpoint];
  [connection setToolTip:[endpoint length] ? endpoint : nil];
  NSString *notice = errorService == row && [requestError length] ? requestError : [service objectForKey:@"error"];
  if (![notice length] && on && ![address length]) notice = @"No network address is available.";
  if (![notice length] && [[service objectForKey:@"external"] boolValue])
    notice = row == RemoteLogin ? @"The system OpenSSH service is also running." : @"The system Samba service is also running.";
  [message setStringValue:notice ?: @""];
  [message setToolTip:notice];
  [self renderFolder];
  [serviceList setNeedsDisplay:YES];
  rendering = NO;
}

- (void)performRequest:(NSString *)action values:(NSDictionary *)values
{
  BOOL statusOnly = [action isEqualToString:@"status"];
  if (updating || (statusOnly && reading)) return;
  if (statusOnly) reading = YES;
  else {
    updating = YES;
    reading = NO;
    operationService = [serviceList selectedRow];
    [self render];
  }
  NSDictionary *work = @{@"action": action, @"data": values ?: @{}, @"id": @(++requestID)};
  [NSThread detachNewThreadSelector:@selector(runRequest:) toTarget:self withObject:work];
}

- (void)runRequest:(NSDictionary *)work
{
  NSAutoreleasePool *pool = [NSAutoreleasePool new];
  NSString *resultError = @"Couldn’t read Sharing settings.";
  NSDictionary *result = nil;
  @try {
    NSTask *task = [[[NSTask alloc] init] autorelease];
    NSPipe *input = [NSPipe pipe], *output = [NSPipe pipe];
    NSString *helper = [[NSBundle bundleForClass:[self class]] pathForResource:@"sharing" ofType:@"py"];
    [task setLaunchPath:@"/usr/bin/python3"];
    [task setArguments:@[@"-I", helper, [work objectForKey:@"action"]]];
    [task setStandardInput:input];
    [task setStandardOutput:output];
    [task setStandardError:[NSFileHandle fileHandleWithNullDevice]];
    [task launch];
    [[input fileHandleForWriting] writeData:[NSJSONSerialization dataWithJSONObject:[work objectForKey:@"data"]
                                                                          options:0 error:NULL]];
    [[input fileHandleForWriting] closeFile];
    NSData *data = [[output fileHandleForReading] readDataToEndOfFile];
    [task waitUntilExit];
    if ([task terminationStatus] == 0) {
      id value = [NSJSONSerialization JSONObjectWithData:data options:0 error:NULL];
      if ([value isKindOfClass:[NSDictionary class]]) {
        result = value;
        resultError = [result objectForKey:@"error"] ?: @"";
      }
    }
  } @catch (NSException *exception) {
    NSLog(@"Sharing helper failed: %@", [exception name]);
  }
  NSDictionary *reply = @{@"id": [work objectForKey:@"id"], @"result": result ?: @{}, @"error": resultError};
  [self performSelectorOnMainThread:@selector(finishRequest:) withObject:reply waitUntilDone:NO];
  [pool drain];
}

- (void)finishRequest:(NSDictionary *)reply
{
  if ([[reply objectForKey:@"id"] unsignedIntegerValue] != requestID) return;
  if (updating || [[reply objectForKey:@"error"] length]) {
    [requestError release];
    requestError = [[reply objectForKey:@"error"] copy];
    errorService = updating ? operationService : [serviceList selectedRow];
  }
  updating = reading = NO;
  NSDictionary *result = [reply objectForKey:@"result"];
  if ([result count]) {
    NSString *name = [[[self selectedFolder] objectForKey:@"name"] retain];
    NSArray *oldFolders = [[self folders] retain];
    [snapshot release];
    snapshot = [result retain];
    NSArray *folders = [self folders];
    if (![oldFolders isEqual:folders]) {
      rendering = YES;
      [folderList reloadData];
      NSInteger selected = -1;
      for (NSInteger i = 0; i < (NSInteger)[folders count]; i++) {
        if ([[[folders objectAtIndex:i] objectForKey:@"name"] isEqual:name]) selected = i;
      }
      if (selected < 0 && [folders count]) selected = 0;
      if (selected >= 0) [folderList selectRowIndexes:[NSIndexSet indexSetWithIndex:selected] byExtendingSelection:NO];
      rendering = NO;
    }
    [oldFolders release];
    [name release];
  }
  [self render];
}

- (void)refresh:(NSTimer *)sender { [self performRequest:@"status" values:nil]; }

- (void)windowBecameKey:(NSNotification *)notification
{
  if (timer) return;
  [self refresh:nil];
  timer = [NSTimer scheduledTimerWithTimeInterval:6 target:self selector:@selector(refresh:) userInfo:nil repeats:YES];
}

- (void)windowWillClose:(NSNotification *)notification
{
  [timer invalidate];
  timer = nil;
}

- (void)setPaneWindow:(NSWindow *)window
{
  if (window == paneWindow) return;
  if (paneWindow) [[NSNotificationCenter defaultCenter] removeObserver:self name:nil object:paneWindow];
  [self windowWillClose:nil];
  paneWindow = window;
  if (window) {
    NSNotificationCenter *notifications = [NSNotificationCenter defaultCenter];
    [notifications addObserver:self selector:@selector(windowBecameKey:) name:NSWindowDidBecomeKeyNotification object:window];
    [notifications addObserver:self selector:@selector(windowWillClose:) name:NSWindowWillCloseNotification object:window];
    [self windowBecameKey:nil];
  }
}

- (NSString *)askForPassword:(NSString *)title instruction:(NSString *)instruction
{
  SharingPasswordPanel *panel = [[[SharingPasswordPanel alloc] initWithContentRect:NSMakeRect(0, 0, 352, 136)
    styleMask:NSTitledWindowMask backing:NSBackingStoreBuffered defer:NO] autorelease];
  [panel setReleasedWhenClosed:NO];
  [panel setTitle:title];
  NSView *content = [panel contentView];
  NSTextField *prompt = Label(content, NSMakeRect(16, 87, 320, 33), instruction, NO);
  [[prompt cell] setWraps:YES];
  NSSecureTextField *field = [[[NSSecureTextField alloc] initWithFrame:NSMakeRect(16, 57, 320, 24)] autorelease];
  [field setTarget:panel];
  [field setAction:@selector(accept:)];
  [content addSubview:field];
  NSButton *cancel = Button(content, NSMakeRect(158, 14, 84, 26), @"Cancel", panel, @selector(cancel:));
  [cancel setKeyEquivalent:@"\e"];
  NSButton *ok = Button(content, NSMakeRect(252, 14, 84, 26), @"OK", panel, @selector(accept:));
  [ok setKeyEquivalent:@"\r"];
  [panel setDefaultButtonCell:[ok cell]];
  [panel setInitialFirstResponder:field];
  [panel center];
  [panel setLevel:NSModalPanelWindowLevel];
  NSWindow *parent = paneWindow;
  [parent addChildWindow:panel ordered:NSWindowAbove];
  NSInteger result = [NSApp runModalForWindow:panel];
  [panel makeFirstResponder:nil];
  [parent removeChildWindow:panel];
  [panel orderOut:nil];
  [parent makeKeyWindow];
  return result == NSOKButton ? [[[field stringValue] copy] autorelease] : nil;
}

- (void)toggleServiceAtRow:(NSInteger)row
{
  NSDictionary *service = [self serviceAtRow:row];
  if (updating || ![[service objectForKey:@"canChange"] boolValue]) return;
  NSString *state = [service objectForKey:@"state"];
  if (![state isEqual:@"on"] && ![state isEqual:@"off"]) return;
  BOOL on = [state isEqual:@"on"];
  if (row == ScreenSharing && !on) {
    NSString *password = [self askForPassword:@"Screen Sharing"
      instruction:@"Choose a VNC password with 8–64 characters and no spaces."];
    if (password) [self performRequest:@"screen-on" values:@{@"password": password}];
    return;
  }
  NSString *prefix = row == ScreenSharing ? @"screen" : row == FileSharing ? @"files" : @"login";
  [self performRequest:[prefix stringByAppendingString:on ? @"-off" : @"-on"] values:nil];
}

- (void)setSMBPassword:(id)sender
{
  NSString *password = [self askForPassword:@"File Sharing"
    instruction:@"Set the SMB password for your account (8–128 characters)."];
  if (password) [self performRequest:@"smb-password" values:@{@"password": password}];
}

- (void)addFolder:(id)sender
{
  NSOpenPanel *panel = [NSOpenPanel openPanel];
  [panel setTitle:@"Choose a Folder to Share"];
  [panel setPrompt:@"Add"];
  [panel setCanChooseDirectories:YES];
  [panel setCanChooseFiles:NO];
  [panel setAllowsMultipleSelection:NO];
  NSInteger level = [panel level];
  NSWindow *parent = paneWindow;
  [panel setLevel:NSModalPanelWindowLevel];
  [parent addChildWindow:panel ordered:NSWindowAbove];
  NSInteger result = [panel runModal];
  [parent removeChildWindow:panel];
  [panel setLevel:level];
  if (result == NSOKButton && [[panel filenames] count])
    [self performRequest:@"add-folder" values:@{@"path": [[panel filenames] firstObject]}];
}

- (void)removeFolder:(id)sender
{
  NSString *name = [[self selectedFolder] objectForKey:@"name"];
  if (name) [self performRequest:@"remove-folder" values:@{@"name": name}];
}

- (void)changeAccess:(id)sender
{
  NSString *name = [[self selectedFolder] objectForKey:@"name"];
  if (name) [self performRequest:@"folder-access" values:@{@"name": name, @"writable": @([access indexOfSelectedItem] == 1)}];
}

- (void)dealloc
{
  [self setPaneWindow:nil];
  [snapshot release];
  [requestError release];
  [pane release];
  [super dealloc];
}
@end
