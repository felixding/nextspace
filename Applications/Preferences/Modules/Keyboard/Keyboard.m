/* -*- mode: objc -*- */
//
// Project: Preferences
//
// Copyright (C) 2014-2019 Sergii Stoian
//
// This application is free software; you can redistribute it and/or
// modify it under the terms of the GNU General Public
// License as published by the Free Software Foundation; either
// version 2 of the License, or (at your option) any later version.
//
// This application is distributed in the hope that it will be useful,
// but WITHOUT ANY WARRANTY; without even the implied warranty of
// MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU
// Library General Public License for more details.
//
// You should have received a copy of the GNU General Public
// License along with this library; if not, write to the Free
// Software Foundation, Inc., 59 Temple Place, Suite 330, Boston, MA 02111 USA.
//

#import "PrefsControls.h"
#import <Foundation/Foundation.h>

#import <AppKit/NSApplication.h>
#import <AppKit/NSNibLoading.h>
#import <AppKit/NSView.h>
#import <AppKit/NSBox.h>
#import <AppKit/NSImage.h>
#import <AppKit/NSButton.h>
#import <AppKit/NSBrowser.h>
#import <AppKit/NSMatrix.h>
#import <AppKit/NSWindow.h>

#import <SystemKit/OSEDefaults.h>
#import <SystemKit/OSEKeyboard.h>

#import "Keyboard.h"
#import <SystemKit/OSESessionSettings.h>
#import <GNUstepGUI/GSDisplayServer.h>
#import <GNUstepGUI/GSServicesManager.h>
#include <stdlib.h>

@interface GSDisplayServer (KeyboardPreferences)
- (BOOL)setKeyboardShortcutsInhibited:(BOOL)value forWindow:(NSInteger)window;
- (NSString *)shortcutKeyNameForKeyCode:(NSUInteger)key;
@end
@interface GSServicesManager (KeyboardPreferences)
- (NSDictionary *)registeredServices;
@end
@interface NSApplication (KeyboardPreferences)
- (BOOL)isFullKeyboardAccessEnabled;
- (void)setFullKeyboardAccessEnabled:(BOOL)value;
@end

@interface Keyboard ()
- (NSArray *)currentShortcutKeys;
- (BOOL)shortcutEnabled:(NSString *)key;
- (void)refreshRepeat;
- (void)refreshShortcuts;
- (void)refreshApplicationShortcuts;
- (NSInteger)applicationShortcutCategory;
- (NSInteger)serviceShortcutCategory;
- (void)refreshServiceShortcuts;
@end

// These are the seven levels in Snow Leopard's PreferencePanes global.defaults
// (converted from 1/60-second units to milliseconds). Wayland uses integral Hz.
static const NSInteger repeatIntervals[] = {2000, 1500, 1000, 500, 200, 100, 33};
static const NSInteger repeatDelays[] = {0, 2000, 1567, 1133, 583, 417, 250};

static NSInteger NearestLevel(const NSInteger *levels, NSInteger value, NSInteger first)
{
  NSInteger nearest = first;
  for (NSInteger i = first + 1; i < 7; i++)
    if (labs(levels[i] - value) < labs(levels[nearest] - value)) nearest = i;
  return nearest;
}

static NSPopUpButton *KeyboardPopup(NSView *parent, NSRect frame, NSArray *titles)
{
  NSPopUpButton *popup = [[[NSPopUpButton alloc] initWithFrame:frame pullsDown:NO] autorelease];
  [popup addItemsWithTitles:titles];
  [parent addSubview:popup];
  return popup;
}

// Reuse the session's symbolic shortcuts. The first two groups correspond to
// window/application switching and Spaces in the original preference pane.
static NSArray *ShortcutGroups(void)
{
  return @[@[@"RaiseKey", @"LowerKey", @"GroupNextKey", @"GroupPrevKey", @"FocusNextKey", @"FocusPrevKey"],
           @[@"NextWorkspaceKey", @"PrevWorkspaceKey", @"Desktop1Key", @"Desktop2Key",
             @"Desktop3Key", @"Desktop4Key", @"Desktop5Key", @"Desktop6Key",
             @"Desktop7Key", @"Desktop8Key", @"Desktop9Key", @"Desktop10Key"],
           @[@"CaptureScreenKey", @"CopyScreenKey", @"CaptureAreaKey", @"CopyAreaKey", @"CaptureToolbarKey"]];
}
static NSString *ShortcutName(NSString *key)
{
  NSDictionary *names = @{@"RaiseKey":@"Raise the active window", @"LowerKey":@"Lower the active window",
    @"GroupNextKey":@"Move to the next application", @"GroupPrevKey":@"Move to the previous application",
    @"FocusNextKey":@"Move to the next window", @"FocusPrevKey":@"Move to the previous window",
    @"NextWorkspaceKey":@"Move right a workspace", @"PrevWorkspaceKey":@"Move left a workspace",
    @"CaptureScreenKey":@"Save a picture of the screen", @"CopyScreenKey":@"Copy screen to the clipboard",
    @"CaptureAreaKey":@"Save a picture of a selected area", @"CopyAreaKey":@"Copy selected area to clipboard",
    @"CaptureToolbarKey":@"Show screen capture controls"};
  NSString *name = [names objectForKey:key];
  if (name) return name;
  return [NSString stringWithFormat:@"Switch to Workspace %@", [key substringWithRange:NSMakeRange(7, [key length] - 10)]];
}

static NSUInteger ShortcutFlags(NSArray *parts)
{
  NSDictionary *modifiers = @{@"command":@(NSCommandKeyMask), @"alt":@(NSCommandKeyMask), @"mod1":@(NSCommandKeyMask),
    @"alternate":@(NSAlternateKeyMask), @"super":@(NSAlternateKeyMask), @"mod4":@(NSAlternateKeyMask),
    @"control":@(NSControlKeyMask), @"ctrl":@(NSControlKeyMask), @"shift":@(NSShiftKeyMask)};
  NSUInteger mask = 0;
  for (NSUInteger i = 0; i + 1 < [parts count]; i++)
    mask |= [[modifiers objectForKey:[[parts objectAtIndex:i] lowercaseString]] unsignedIntegerValue];
  return mask;
}

static NSString *ShortcutTitle(NSString *binding)
{
  if (!binding || [binding caseInsensitiveCompare:@"None"] == NSOrderedSame) return @"";
  NSArray *parts = [binding componentsSeparatedByString:@"+"];
  NSUInteger flags = ShortcutFlags(parts);
  NSDictionary *symbols = @{@"up":@"↑", @"down":@"↓", @"left":@"←", @"right":@"→", @"tab":@"⇥",
    @"space":@"Space", @"grave":@"`", @"return":@"↩", @"backspace":@"⌫", @"delete":@"⌦"};
  NSString *name = [parts lastObject];
  return [NSString stringWithFormat:@"%@%@%@%@%@",
    flags & NSControlKeyMask ? @"⌃" : @"", flags & NSAlternateKeyMask ? @"⌥" : @"",
    flags & NSShiftKeyMask ? @"⇧" : @"", flags & NSCommandKeyMask ? @"⌘" : @"",
    [symbols objectForKey:[name lowercaseString]] ?: [name uppercaseString]];
}

static BOOL ReservedShortcut(NSString *symbol, NSUInteger flags, BOOL application)
{
  BOOL shell = (flags == NSCommandKeyMask &&
    ([symbol isEqual:@"m"] || (!application && [symbol isEqual:@"q"]))) ||
    (flags == (NSCommandKeyMask | NSControlKeyMask) && [@[@"q", @"Escape"] containsObject:symbol]) ||
    (flags == NSControlKeyMask && [symbol isEqual:@"F7"]);
  return shell;
}

static BOOL MatchesSymbolicShortcut(NSString *binding, NSString *symbol, NSUInteger flags)
{
  NSArray *parts = [binding componentsSeparatedByString:@"+"];
  if (![[parts lastObject] length] || [[parts lastObject] caseInsensitiveCompare:symbol] != NSOrderedSame) return NO;
  return ShortcutFlags(parts) == flags;
}

static NSString *MenuShortcut(NSEvent *event)
{
  NSString *key = [event charactersIgnoringModifiers];
  NSUInteger flags = [event modifierFlags] &
    (NSControlKeyMask | NSAlternateKeyMask | NSShiftKeyMask | NSCommandKeyMask);
  if ([key length] != 1) return nil;
  unichar character = [key characterAtIndex:0];
  if (!(flags & (NSCommandKeyMask | NSControlKeyMask | NSAlternateKeyMask)) &&
      !(character >= NSF1FunctionKey && character <= NSF35FunctionKey)) return nil;
  GSDisplayServer *server = GSCurrentServer();
  if ([server respondsToSelector:@selector(shortcutKeyNameForKeyCode:)]) {
    NSString *symbol = [server shortcutKeyNameForKeyCode:[event keyCode]];
    if (!symbol || ReservedShortcut(symbol, flags, YES)) return nil;
    NSDictionary *desktop = [OSERequestSessionSettings(@{@"action":@"desktop-settings"}) objectForKey:@"shortcuts"];
    for (NSString *binding in [desktop allValues])
      if (MatchesSymbolicShortcut(binding, symbol, flags)) return nil;
  }
  return [NSString stringWithFormat:@"%@%@%@%@%@",
    flags & NSControlKeyMask ? @"^" : @"", flags & NSAlternateKeyMask ? @"~" : @"",
    flags & NSShiftKeyMask ? @"$" : @"", flags & NSCommandKeyMask ? @"@" : @"", key];
}

static NSString *MenuShortcutTitle(NSString *binding)
{
  if (![binding length]) return @"";
  NSMutableString *title = [NSMutableString string];
  NSDictionary *modifiers = @{@"^":@"⌃", @"~":@"⌥", @"$":@"⇧", @"@":@"⌘"};
  while ([binding length] > 1) {
    NSString *symbol = [modifiers objectForKey:[binding substringToIndex:1]];
    if (!symbol) break;
    [title appendString:symbol];
    binding = [binding substringFromIndex:1];
  }
  unichar character = [binding characterAtIndex:0];
  if (character >= NSF1FunctionKey && character <= NSF35FunctionKey)
    [title appendFormat:@"F%ld", (long)(character - NSF1FunctionKey + 1)];
  else {
    NSDictionary *symbols = @{@(NSUpArrowFunctionKey):@"↑", @(NSDownArrowFunctionKey):@"↓",
      @(NSLeftArrowFunctionKey):@"←", @(NSRightArrowFunctionKey):@"→", @(NSTabCharacter):@"⇥", @(NSCarriageReturnCharacter):@"↩"};
    [title appendString:[symbols objectForKey:@(character)] ?: [binding uppercaseString]];
  }
  return title;
}

static BOOL SetShortcutPreference(NSString *domain, NSString *preference, NSString *title, NSString *binding)
{
  NSUserDefaults *settings = [NSUserDefaults standardUserDefaults];
  [settings synchronize];
  NSMutableDictionary *values = [NSMutableDictionary dictionaryWithDictionary:
    [settings persistentDomainForName:domain] ?: @{}];
  if (!title) {
    [values removeObjectForKey:preference];
    [settings setPersistentDomain:values forName:domain];
    return [settings synchronize];
  }
  id savedKeys = [values objectForKey:preference];
  NSMutableDictionary *keys = [NSMutableDictionary dictionaryWithDictionary:
    [savedKeys isKindOfClass:[NSDictionary class]] ? savedKeys : @{}];
  if (binding) {
    for (NSString *otherTitle in keys)
      if (![otherTitle isEqual:title] && [[keys objectForKey:otherTitle] isEqual:binding]) return NO;
    [keys setObject:binding forKey:title];
  }
  else [keys removeObjectForKey:title];
  if ([keys count]) [values setObject:keys forKey:preference];
  else [values removeObjectForKey:preference];
  [settings setPersistentDomain:values forName:domain];
  return [settings synchronize];
}

static BOOL SetMenuShortcut(NSString *domain, NSString *title, NSString *binding)
{
  return SetShortcutPreference(domain, @"NSUserKeyEquivalents", title, binding);
}

static BOOL SetServiceShortcut(NSString *title, NSString *binding)
{
  return SetShortcutPreference(NSGlobalDomain, @"NSUserServiceKeyEquivalents", title, binding);
}

static NSString *AppShortcutDomainTitle(NSString *domain)
{
  return [domain isEqual:NSGlobalDomain] ? @"All Applications" : domain;
}

static NSArray *ApplicationShortcutDomains(void)
{
  NSMutableSet *domains = [NSMutableSet set];
  NSFileManager *manager = [NSFileManager defaultManager];
  for (NSString *directory in NSSearchPathForDirectoriesInDomains(NSApplicationDirectory, NSAllDomainsMask, YES)) {
    NSDirectoryEnumerator *files = [manager enumeratorAtPath:directory];
    NSString *path;
    while ((path = [files nextObject])) {
      if (![[path pathExtension] isEqual:@"app"]) continue;
      [files skipDescendents];
      NSBundle *application = [NSBundle bundleWithPath:[directory stringByAppendingPathComponent:path]];
      NSString *name = [[application executablePath] lastPathComponent];
      if ([name length]) [domains addObject:name];
    }
  }
  return [@[NSGlobalDomain] arrayByAddingObjectsFromArray:[[domains allObjects] sortedArrayUsingSelector:@selector(caseInsensitiveCompare:)]];
}

// The same focused surface can record either a symbolic shortcut or a native
// application's menu equivalent using the standard compositor inhibitor.
static void InhibitShortcuts(NSView *view, BOOL value)
{
  GSDisplayServer *server = GSCurrentServer();
  if ([server respondsToSelector:@selector(setKeyboardShortcutsInhibited:forWindow:)])
    [server setKeyboardShortcutsInhibited:value forWindow:[[view window] windowNumber]];
}

@interface KeyboardShortcutButton : NSButton
{
  NSString *binding;
  BOOL recording;
}
- (NSString *)binding;
@end

@implementation KeyboardShortcutButton
- (NSString *)binding { return binding; }
- (void)dealloc { [binding release]; [super dealloc]; }
- (BOOL)acceptsFirstResponder { return YES; }
- (void)mouseDown:(NSEvent *)event
{
  [[self window] makeFirstResponder:self];
  recording = YES;
  InhibitShortcuts(self, YES);
  [self setTitle:@"Press keys…"];
}
- (void)stopRecording
{
  recording = NO;
  InhibitShortcuts(self, NO);
  [self setTitle:binding ? MenuShortcutTitle(binding) : @"Record Shortcut"];
}
- (BOOL)resignFirstResponder
{
  if (recording) [self stopRecording];
  return [super resignFirstResponder];
}
- (BOOL)performKeyEquivalent:(NSEvent *)event
{
  if (!recording) return [super performKeyEquivalent:event];
  [self keyDown:event];
  return YES;
}
- (void)keyDown:(NSEvent *)event
{
  if (!recording) { [super keyDown:event]; return; }
  if ([[event charactersIgnoringModifiers] isEqual:@"\e"] &&
      !([event modifierFlags] & (NSControlKeyMask | NSAlternateKeyMask | NSShiftKeyMask | NSCommandKeyMask))) {
    [self stopRecording];
    return;
  }
  NSString *value = MenuShortcut(event);
  if (!value) { [self setTitle:@"Choose another shortcut"]; NSBeep(); return; }
  [binding release];
  binding = [value copy];
  [self stopRecording];
}
@end

// A table stays the first responder during shortcut capture. This also overrides
// its ordinary key equivalents while recording (Escape cancels).
@interface KeyboardShortcutTable : NSTableView
{
  BOOL recording;
}
- (void)setRecording:(BOOL)value;
- (BOOL)isRecording;
@end

@implementation KeyboardShortcutTable
- (void)setRecording:(BOOL)value
{
  if (recording == value) return;
  InhibitShortcuts(self, value);
  recording = value;
  [self setNeedsDisplay:YES];
}
- (BOOL)isRecording { return recording; }
- (void)mouseDown:(NSEvent *)event
{
  if (recording) {
    [self setRecording:NO];
    [self reloadData];
  }
  [super mouseDown:event];
}
- (BOOL)resignFirstResponder
{
  if (recording) { [self setRecording:NO]; [self reloadData]; }
  return [super resignFirstResponder];
}
- (BOOL)performKeyEquivalent:(NSEvent *)event
{
  if (!recording) return [super performKeyEquivalent:event];
  [(Keyboard *)[self target] recordShortcut:event];
  return YES;
}
- (void)keyDown:(NSEvent *)event
{
  if (recording) [(Keyboard *)[self target] recordShortcut:event];
  else [super keyDown:event];
}
@end

static NSTableView *KeyboardTable(NSView *parent, NSRect frame, Class tableClass)
{
  NSScrollView *scroll = [[[NSScrollView alloc] initWithFrame:frame] autorelease];
  [scroll setBorderType:NSBezelBorder];
  [scroll setHasVerticalScroller:tableClass == [KeyboardShortcutTable class]];
  NSTableView *table = [[[tableClass alloc] initWithFrame:[[scroll contentView] bounds]] autorelease];
  [table setHeaderView:nil];
  [table setRowHeight:22];
  [table setAllowsEmptySelection:NO];
  [scroll setDocumentView:table];
  [parent addSubview:scroll];
  return table;
}

static NSTableColumn *KeyboardColumn(NSTableView *table, NSString *identifier, CGFloat width)
{
  NSTableColumn *column = [[[NSTableColumn alloc] initWithIdentifier:identifier] autorelease];
  [column setWidth:width];
  [column setEditable:NO];
  [table addTableColumn:column];
  return column;
}

@implementation Keyboard

static NSBundle    *bundle = nil;
static OSEDefaults *defaults = nil;

- (id)init
{
  self = [super init];
  
  defaults = [OSEDefaults globalUserDefaults];

  bundle = [NSBundle bundleForClass:[self class]];
  NSString *imagePath = [bundle pathForResource:@"Keyboard" ofType:@"tiff"];
  image = [[NSImage alloc] initWithContentsOfFile:imagePath];

  keyboard = [[OSEKeyboard alloc] init];
      
  return self;
}

- (void)dealloc
{
  NSLog(@"KeyboardPrefs -dealloc");
  
  [image release];
  [keyboard release];
  [[NSNotificationCenter defaultCenter] removeObserver:self];
  [advancedPanel release];
  [shortcutEnabledColumn release];
  [shortcutSettings release];
  [applicationShortcuts release];
  [registeredServices release];
  [serviceTitles release];
  [options release];
  [layouts release];
  [variants release];
  [layoutSwitchKeys release];
  [layoutAddPanel release];
  [legacyView release];
  if (view) {
    [view release];
    [modelBox release];
    [layoutsBox release];
    [repeatBox release];
    [shortcutsBox release];
    [keypadBox release];
    [modifiersBox release];
  }

  [super dealloc];
}

- (void)awakeFromNib
{
  [view retain];
  [window release];

  [sectionsBtn setRefusesFirstResponder:YES];

  // Model
  [modelBox retain];
  [modelBox removeFromSuperview];
  [modelDescription setStringValue:@""];

  // Key Repeat
  [repeatBox retain];
  [repeatBox removeFromSuperview];
  for (id c in [initialRepeatMtrx cells])
    [c setRefusesFirstResponder:YES];
  for (id c in [repeatRateMtrx cells])
    [c setRefusesFirstResponder:YES];

  // Layouts
  [layoutsBox retain];
  [layoutsBox removeFromSuperview];
  // [layoutList setHeaderView:nil];
  [layoutList setDelegate:self];
  [layoutList setDataSource:self];
  [layoutList deselectAll:self];
  [layoutList setTarget:self];
  [layoutList setAction:@selector(layoutClicked:)];
  [layoutShortcutBtn setRefusesFirstResponder:YES];

  // Shortcuts
  [shortcutsBox retain];
  [shortcutsBox removeFromSuperview];

  // Numeric Keypad
  [keypadBox retain];
  for (id c in [deleteKeyMtrx cells])
    [c setRefusesFirstResponder:YES];
  for (id c in [numpadMtrx cells])
    [c setRefusesFirstResponder:YES];
  for (id c in [numLockStateMtrx cells])
    [c setRefusesFirstResponder:YES];

  // Modifiers
  [modifiersBox retain];
  [composeKeyBtn setRefusesFirstResponder:YES];
  /* Reuse the modifier pane's radio group and its existing layout. */
  id modifierBox = [swapCAMtrx superview];
  while (modifierBox && ![modifierBox isKindOfClass:[NSBox class]])
    modifierBox = [modifierBox superview];
  [modifierBox setTitle:@"Main Modifier"];
  [[swapCAMtrx cellWithTag:0] setTitle:@"Alt"];
  [[swapCAMtrx cellWithTag:1] setTitle:@"Control"];
  [[swapCAMtrx cellWithTag:2] setTitle:@"Cmd / Win / Super"];
  for (id c in [swapCAMtrx cells])
    [c setRefusesFirstResponder:YES];
  [capsLockBtn setRefusesFirstResponder:YES];
  for (id c in [capsLockMtrx cells])
    [c setRefusesFirstResponder:YES];
  
  [options release];
  options = [[keyboard options] copy];
}

- (NSView *)view
{
  if (view) return view;
  if (![NSBundle loadNibNamed:@"Keyboard" owner:self]) return nil;
  legacyView = view; // Retained by awakeFromNib; owns the existing advanced controls.
  view = [[NSView alloc] initWithFrame:NSMakeRect(0, 0, PrefsPaneWidth, 543)];
  tabs = PrefsTabs(view, 46);

  NSView *page = PrefsTab(tabs, @"Keyboard");
  rateSlider = PrefsSpeedSlider(page, 114, 360, 153, @"Key Repeat Rate", 7, nil, self, @selector(changeRepeat:));
  delaySlider = PrefsSpeedSlider(page, 354, 360, 153, @"Delay Until Repeat", 7,
    @[@"Off", @"Long", @"Short"], self, @selector(changeRepeat:));

  // Keep device-specific XKB controls available using their existing panels.
  typeButton = PrefsButton(page, NSMakeRect(213, 286, 204, 28), @"Change Keyboard Type…", self, @selector(openAdvanced:));
  layoutButton = PrefsButton(page, NSMakeRect(213, 250, 204, 28), @"Keyboard Layouts…", self, @selector(openAdvanced:));
  keypadButton = PrefsButton(page, NSMakeRect(213, 214, 204, 28), @"Numeric Keypad…", self, @selector(openAdvanced:));
  PrefsButton(page, NSMakeRect(213, 178, 204, 28), @"Input Sources…", nil, @selector(openInputSources:));
  [typeButton setTag:0]; [layoutButton setTag:2]; [keypadButton setTag:4];
  modifierButton = PrefsButton(page, NSMakeRect(454, 14, 158, 28), @"Modifier Keys…", self, @selector(editModifiers:));
  PrefsButton(view, NSMakeRect(405, 12, 222, 28), @"Set Up Bluetooth Keyboard…", nil, @selector(openBluetoothSetup:));

  NSView *shortcutPage = PrefsTab(tabs, @"Keyboard Shortcuts");
  PrefsLabel(shortcutPage, NSMakeRect(17, 394, 588, 21),
    @"To change a shortcut, double-click it and press the new keys.", NSLeftTextAlignment);
  categoryTable = KeyboardTable(shortcutPage, NSMakeRect(20, 158, 192, 230), [NSTableView class]);
  KeyboardColumn(categoryTable, @"category", 186);
  shortcutTable = KeyboardTable(shortcutPage, NSMakeRect(220, 158, 385, 230), [KeyboardShortcutTable class]);
  shortcutEnabledColumn = [KeyboardColumn(shortcutTable, @"enabled", 27) retain];
  NSButtonCell *check = [[[NSButtonCell alloc] initTextCell:@""] autorelease];
  [check setButtonType:NSSwitchButton];
  [check setControlSize:NSSmallControlSize];
  [shortcutEnabledColumn setDataCell:check];
  [shortcutEnabledColumn setEditable:YES];
  KeyboardColumn(shortcutTable, @"name", 246);
  KeyboardColumn(shortcutTable, @"binding", 95);
  [shortcutTable setColumnAutoresizingStyle:NSTableViewLastColumnOnlyAutoresizingStyle];
  [categoryTable setDataSource:self]; [categoryTable setDelegate:self];
  [shortcutTable setDataSource:self]; [shortcutTable setDelegate:self];
  [shortcutTable setTarget:self]; [shortcutTable setDoubleAction:@selector(editShortcut:)];
  restoreShortcutsButton = PrefsButton(shortcutPage, NSMakeRect(451, 119, 154, 28),
    @"Restore Defaults", self, @selector(restoreShortcuts:));
  addAppShortcut = PrefsButton(shortcutPage, NSMakeRect(220, 122, 26, 24), @"+", self, @selector(addApplicationShortcut:));
  removeAppShortcut = PrefsButton(shortcutPage, NSMakeRect(246, 122, 26, 24), @"−", self, @selector(removeApplicationShortcut:));
  [addAppShortcut setHidden:YES]; [removeAppShortcut setHidden:YES];
  shortcutNotice = PrefsLabel(shortcutPage, NSMakeRect(20, 117, 420, 33), @"", NSLeftTextAlignment);
  [shortcutNotice setFont:[NSFont systemFontOfSize:11]];
  [[shortcutNotice cell] setWraps:YES];
  NSTextField *accessTitle = PrefsLabel(shortcutPage, NSMakeRect(17, 83, 588, 32),
    @"Full Keyboard Access: In windows and dialogs, press Tab to move keyboard focus between:", NSLeftTextAlignment);
  [[accessTitle cell] setWraps:YES];
  NSButtonCell *radio = [[[NSButtonCell alloc] initTextCell:@""] autorelease];
  [radio setButtonType:NSRadioButton];
  fullAccessMatrix = [[[NSMatrix alloc] initWithFrame:NSMakeRect(32, 40, 455, 40)
    mode:NSRadioModeMatrix prototype:radio numberOfRows:2 numberOfColumns:1] autorelease];
  [fullAccessMatrix setCellSize:NSMakeSize(455, 20)];
  [fullAccessMatrix setIntercellSpacing:NSZeroSize];
  [[fullAccessMatrix cellAtRow:0 column:0] setTitle:@"Text boxes and lists only"];
  [[fullAccessMatrix cellAtRow:1 column:0] setTitle:@"All controls"];
  [fullAccessMatrix setTarget:self];
  [fullAccessMatrix setAction:@selector(changeFullAccess:)];
  [shortcutPage addSubview:fullAccessMatrix];
  NSTextField *accessNote = PrefsLabel(shortcutPage, NSMakeRect(17, 18, 410, 17),
    @"Press Control+F7 to change this setting in native applications.", NSLeftTextAlignment);
  [accessNote setFont:[NSFont systemFontOfSize:11]];
  [[NSNotificationCenter defaultCenter] addObserver:self selector:@selector(refreshFullAccess:)
    name:@"GSFullKeyboardAccessDidChangeNotification" object:nil];

  [categoryTable selectRow:0 byExtendingSelection:NO];
  [tabs setDelegate:self];
  return view;
}

- (void)setPaneWindow:(NSWindow *)paneWindow
{
  [[NSNotificationCenter defaultCenter] removeObserver:self name:NSWindowDidResignKeyNotification object:nil];
  if (paneWindow) {
    [[NSNotificationCenter defaultCenter] addObserver:self selector:@selector(cancelShortcutCapture:)
      name:NSWindowDidResignKeyNotification object:paneWindow];
    [defaults synchronize];
    [defaults reload];
    [self refreshRepeat];
    [self refreshShortcuts];
    [self refreshFullAccess:nil];
  } else {
    [advancedPanel orderOut:nil];
    [[layoutAddPanel panel] orderOut:nil];
    [(KeyboardShortcutTable *)shortcutTable setRecording:NO];
  }
}

- (void)cancelShortcutCapture:(NSNotification *)notification
{
  [(KeyboardShortcutTable *)shortcutTable setRecording:NO];
  [shortcutTable reloadData];
  [shortcutNotice setStringValue:@""];
}

- (void)tabView:(NSTabView *)tabView didSelectTabViewItem:(NSTabViewItem *)item
{
  [(KeyboardShortcutTable *)shortcutTable setRecording:NO];
  [shortcutTable reloadData];
  if ([[item identifier] isEqual:@"Keyboard Shortcuts"]) [self refreshShortcuts];
  [self refreshFullAccess:nil];
}

- (NSArray *)searchTargets
{
  return @[@{@"id":@"rate", @"title":@"Key Repeat Rate", @"aliases":@[@"typing", @"repeat speed"]},
           @{@"id":@"delay", @"title":@"Delay Until Repeat", @"aliases":@[@"key repeat", @"repeat delay"]},
           @{@"id":@"modifiers", @"title":@"Modifier Keys", @"aliases":@[@"command", @"option", @"control", @"caps lock", @"compose"]},
           @{@"id":@"shortcuts", @"title":@"Keyboard Shortcuts", @"aliases":@[@"hotkeys", @"workspaces"]},
           @{@"id":@"services", @"title":@"Services", @"aliases":@[@"service shortcuts"]},
           @{@"id":@"screenshots", @"title":@"Screen Shot Shortcuts", @"aliases":@[@"capture screen", @"screenshot"]},
           @{@"id":@"applicationShortcuts", @"title":@"Application Shortcuts", @"aliases":@[@"menu shortcuts", @"key equivalents"]},
           @{@"id":@"access", @"title":@"Full Keyboard Access", @"aliases":@[@"tab", @"keyboard focus"]},
           @{@"id":@"layouts", @"title":@"Keyboard Layouts", @"aliases":@[@"keyboard language"]},
           @{@"id":@"type", @"title":@"Change Keyboard Type"},
           @{@"id":@"keypad", @"title":@"Numeric Keypad"}];
}

- (NSView *)revealSearchTarget:(NSString *)identifier
{
  BOOL applications = [identifier isEqual:@"applicationShortcuts"];
  BOOL screenshots = [identifier isEqual:@"screenshots"];
  BOOL services = [identifier isEqual:@"services"];
  BOOL shortcuts = applications || screenshots || services || [identifier isEqual:@"shortcuts"] || [identifier isEqual:@"access"];
  [tabs selectTabViewItemWithIdentifier:shortcuts ? @"Keyboard Shortcuts" : @"Keyboard"];
  if (applications) [categoryTable selectRow:[self applicationShortcutCategory] byExtendingSelection:NO];
  if (screenshots && [self serviceShortcutCategory] == 3) [categoryTable selectRow:2 byExtendingSelection:NO];
  if (services) [categoryTable selectRow:[self serviceShortcutCategory] byExtendingSelection:NO];
  if (shortcuts) return [identifier isEqual:@"access"] ? fullAccessMatrix : shortcutTable;
  if ([identifier isEqual:@"rate"]) return rateSlider;
  if ([identifier isEqual:@"delay"]) return delaySlider;
  if ([identifier isEqual:@"modifiers"]) return modifierButton;
  if ([identifier isEqual:@"layouts"]) return layoutButton;
  if ([identifier isEqual:@"type"]) return typeButton;
  return keypadButton;
}

- (void)refreshFullAccess:(NSNotification *)notification
{
  BOOL supported = [NSApp respondsToSelector:@selector(isFullKeyboardAccessEnabled)];
  [fullAccessMatrix setEnabled:supported];
  if (supported) {
    [[NSUserDefaults standardUserDefaults] synchronize];
    [fullAccessMatrix selectCellAtRow:[NSApp isFullKeyboardAccessEnabled] ? 1 : 0 column:0];
  }
}

- (void)changeFullAccess:(NSMatrix *)sender
{
  [NSApp setFullKeyboardAccessEnabled:[sender selectedRow] == 1];
}

- (void)openAdvanced:(NSButton *)sender
{
  if ([advancedPanel isVisible] && [[advancedPanel title] isEqual:[sender title]]) {
    [advancedPanel makeKeyAndOrderFront:nil];
    return;
  }
  [advancedPanel orderOut:nil];
  [[layoutAddPanel panel] orderOut:nil];
  [options release];
  options = [[keyboard options] copy];
  [sectionsBtn selectItemWithTag:[sender tag]];
  [self sectionButtonClicked:sectionsBtn];
  NSView *content = [sectionBox contentView];
  NSSize size = [content bounds].size;
  if (!advancedPanel) {
    advancedPanel = [[NSPanel alloc] initWithContentRect:[content bounds]
      styleMask:NSTitledWindowMask | NSClosableWindowMask backing:NSBackingStoreBuffered defer:NO];
    [advancedPanel setReleasedWhenClosed:NO];
  }
  [advancedPanel setTitle:[sender title]];
  [advancedPanel setContentView:content];
  [advancedPanel setContentSize:size];
  [advancedPanel center];
  [advancedPanel makeKeyAndOrderFront:nil];
}

- (void)refreshRepeat
{
  NSInteger delay = [keyboard initialRepeat], interval = [keyboard repeatRate];
  BOOL repeatEnabled = interval > 0;
  NSInteger saved = [defaults integerForKey:OSEKeyboardRepeatRate];
  if (saved > 0 && (!interval || MAX(1, lround(1000.0 / saved)) == lround(1000.0 / interval)))
    interval = saved;
  [delaySlider setIntegerValue:!repeatEnabled ? 0 : NearestLevel(repeatDelays, delay, 1)];
  [rateSlider setIntegerValue:NearestLevel(repeatIntervals, interval ?: 200, 0)];
}

- (void)changeRepeat:(NSSlider *)sender
{
  NSInteger delay = sender == delaySlider ? repeatDelays[[delaySlider integerValue]] :
    ([delaySlider integerValue] ? [keyboard initialRepeat] : 0);
  NSInteger interval = repeatIntervals[[rateSlider integerValue]];
  // An unrelated slider change must preserve an older, differently calibrated setting.
  if (sender == delaySlider && [keyboard repeatRate] > 0 &&
      [rateSlider integerValue] == NearestLevel(repeatIntervals, [keyboard repeatRate], 0))
    interval = [keyboard repeatRate];
  if (![keyboard applyRepeatDelay:delay interval:interval]) {
    [self refreshRepeat];
    NSBeep();
  }
}

- (NSInteger)serviceShortcutCategory
{
  return [[shortcutSettings objectForKey:@"captureShortcuts"] boolValue] ? 3 : 2;
}

- (NSInteger)applicationShortcutCategory
{
  return [self serviceShortcutCategory] + 1;
}

- (NSArray *)currentShortcutKeys
{
  NSInteger category = MAX(0, [categoryTable selectedRow]);
  if (category == [self serviceShortcutCategory]) return serviceTitles ?: @[];
  return category < [self serviceShortcutCategory] ? [ShortcutGroups() objectAtIndex:category] : @[];
}

- (BOOL)shortcutEnabled:(NSString *)key
{
  NSString *value = [[shortcutSettings objectForKey:@"shortcuts"] objectForKey:key];
  return [value length] && [value caseInsensitiveCompare:@"None"] != NSOrderedSame;
}

- (void)refreshServiceShortcuts
{
  GSServicesManager *manager = [GSServicesManager manager];
  NSDictionary *current = [manager respondsToSelector:@selector(registeredServices)] ? [manager registeredServices] : nil;
  [registeredServices release];
  registeredServices = [current copy];
  [serviceTitles release];
  serviceTitles = [[[current allKeys] sortedArrayUsingSelector:@selector(caseInsensitiveCompare:)] copy];
  [shortcutTable reloadData];
  [restoreShortcutsButton setEnabled:[serviceTitles count] > 0];
}

- (NSString *)serviceShortcutTitle:(NSString *)title
{
  NSUserDefaults *settings = [NSUserDefaults standardUserDefaults];
  NSDictionary *custom = [settings dictionaryForKey:@"NSUserServiceKeyEquivalents"];
  NSString *binding = [custom objectForKey:title];
  if (!binding) {
    NSString *key = [[registeredServices objectForKey:title] valueForKeyPath:@"NSKeyEquivalent.default"];
    if ([key length]) binding = [@"@" stringByAppendingString:key];
  }
  return MenuShortcutTitle(binding);
}

- (void)refreshApplicationShortcuts
{
  NSUserDefaults *settings = [NSUserDefaults standardUserDefaults];
  [settings synchronize];
  NSMutableArray *rows = [NSMutableArray array];
  NSMutableOrderedSet *domains = [NSMutableOrderedSet orderedSetWithObject:NSGlobalDomain];
  [domains addObjectsFromArray:[[settings persistentDomainNames] sortedArrayUsingSelector:@selector(caseInsensitiveCompare:)]];
  for (NSString *domain in domains) {
    NSDictionary *keys = [[settings persistentDomainForName:domain] objectForKey:@"NSUserKeyEquivalents"];
    if (![keys isKindOfClass:[NSDictionary class]]) continue;
    for (NSString *title in [[keys allKeys] sortedArrayUsingSelector:@selector(caseInsensitiveCompare:)]) {
      NSString *binding = [keys objectForKey:title];
      if ([binding isKindOfClass:[NSString class]])
        [rows addObject:@{@"domain":domain, @"title":title, @"binding":binding}];
    }
  }
  [applicationShortcuts release];
  applicationShortcuts = [rows copy];
  [shortcutTable reloadData];
  [removeAppShortcut setEnabled:[shortcutTable selectedRow] >= 0];
}

- (void)endApplicationShortcutPanel:(NSButton *)sender
{
  [NSApp stopModalWithCode:[sender tag]];
}

- (void)addApplicationShortcut:(id)sender
{
  NSPanel *panel = [[[NSPanel alloc] initWithContentRect:NSMakeRect(0, 0, 420, 202)
    styleMask:NSTitledWindowMask backing:NSBackingStoreBuffered defer:NO] autorelease];
  [panel setTitle:@"Application Shortcut"];
  NSView *content = [panel contentView];
  PrefsLabel(content, NSMakeRect(17, 159, 126, 22), @"Application:", NSRightTextAlignment);
  NSPopUpButton *apps = KeyboardPopup(content, NSMakeRect(148, 156, 252, 28), @[]);
  for (NSString *domain in ApplicationShortcutDomains()) {
    [apps addItemWithTitle:AppShortcutDomainTitle(domain)];
    [[apps lastItem] setRepresentedObject:domain];
  }
  PrefsLabel(content, NSMakeRect(17, 124, 126, 22), @"Menu Title:", NSRightTextAlignment);
  NSTextField *title = [[[NSTextField alloc] initWithFrame:NSMakeRect(148, 124, 252, 23)] autorelease];
  [content addSubview:title];
  NSTextField *hint = PrefsLabel(content, NSMakeRect(148, 91, 252, 30),
    @"Enter the exact name of the menu command.", NSLeftTextAlignment);
  [[hint cell] setWraps:YES]; [hint setFont:[NSFont systemFontOfSize:11]];
  PrefsLabel(content, NSMakeRect(8, 66, 136, 22), @"Keyboard Shortcut:", NSRightTextAlignment);
  KeyboardShortcutButton *recorder = [[[KeyboardShortcutButton alloc] initWithFrame:NSMakeRect(148, 63, 252, 28)] autorelease];
  [recorder setTitle:@"Record Shortcut"]; [content addSubview:recorder];
  NSButton *cancel = PrefsButton(content, NSMakeRect(236, 13, 78, 28), @"Cancel", self, @selector(endApplicationShortcutPanel:));
  NSButton *add = PrefsButton(content, NSMakeRect(322, 13, 78, 28), @"Add", self, @selector(endApplicationShortcutPanel:));
  [cancel setTag:NSModalResponseCancel]; [cancel setKeyEquivalent:@"\e"];
  [add setTag:NSModalResponseOK]; [add setKeyEquivalent:@"\r"];
  [panel setDefaultButtonCell:[add cell]];
  [panel center];
  [panel makeFirstResponder:title];
  while ([NSApp runModalForWindow:panel] == NSModalResponseOK) {
    NSString *name = [[title stringValue] stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]];
    if ([name length] && [[recorder binding] length]) {
      if (SetMenuShortcut([[apps selectedItem] representedObject], name, [recorder binding])) break;
      NSRunAlertPanel(@"Application Shortcut", @"This shortcut is already assigned or could not be saved.", @"OK", nil, nil);
    } else
      NSRunAlertPanel(@"Application Shortcut", @"Enter a menu title and record a valid shortcut.", @"OK", nil, nil);
  }
  [panel orderOut:nil];
  [self refreshApplicationShortcuts];
}

- (void)removeApplicationShortcut:(id)sender
{
  NSInteger row = [shortcutTable selectedRow];
  if (row < 0 || row >= [applicationShortcuts count]) return;
  NSDictionary *entry = [applicationShortcuts objectAtIndex:row];
  SetMenuShortcut([entry objectForKey:@"domain"], [entry objectForKey:@"title"], nil);
  [self refreshApplicationShortcuts];
}

- (void)refreshShortcuts
{
  NSDictionary *settings = OSERequestSessionSettings(@{@"action":@"desktop-settings"});
  [shortcutSettings release];
  shortcutSettings = [settings copy];
  [categoryTable reloadData];
  [shortcutTable reloadData];
  [restoreShortcutsButton setEnabled:settings != nil];
  [shortcutNotice setStringValue:settings ? @"" : @"Keyboard shortcuts are unavailable."];
  if ([categoryTable selectedRow] == [self applicationShortcutCategory]) {
    [self refreshApplicationShortcuts];
    [shortcutNotice setStringValue:@"Shortcuts for native applications."];
  } else if ([categoryTable selectedRow] == [self serviceShortcutCategory]) [self refreshServiceShortcuts];
}

- (BOOL)applyShortcuts:(NSDictionary *)changes disabled:(NSArray *)disabled
{
  NSMutableDictionary *request = [NSMutableDictionary dictionaryWithDictionary:
    @{@"action":@"desktop-settings", @"disabled":disabled}];
  if (changes) [request setObject:changes forKey:@"shortcuts"];
  NSDictionary *result = OSERequestSessionSettings(request);
  if (result) {
    [shortcutSettings release];
    shortcutSettings = [result copy];
    [shortcutNotice setStringValue:@""];
  } else {
    [shortcutNotice setStringValue:@"This shortcut conflicts with another action or could not be assigned."];
    NSBeep();
  }
  [shortcutTable reloadData];
  return result != nil;
}

- (void)tableView:(NSTableView *)table setObjectValue:(id)value
   forTableColumn:(NSTableColumn *)column row:(NSInteger)row
{
  if (table != shortcutTable || ![[column identifier] isEqual:@"enabled"] ||
      row < 0 || row >= [[self currentShortcutKeys] count]) return;
  NSString *key = [[self currentShortcutKeys] objectAtIndex:row];
  if ([categoryTable selectedRow] == [self serviceShortcutCategory]) {
    GSServicesManager *manager = [GSServicesManager manager];
    BOOL preceding = [manager showsServicesMenuItem:key];
    if ([manager setShowsServicesMenuItem:key to:[value boolValue]] != 0) {
      [manager setShowsServicesMenuItem:key to:preceding];
      [shortcutNotice setStringValue:@"The service setting could not be saved."];
      NSBeep();
    } else [shortcutNotice setStringValue:@""];
    [manager rebuildServices];
    [shortcutTable reloadData];
    return;
  }
  if (!shortcutSettings) return;
  NSMutableArray *disabled = [NSMutableArray arrayWithArray:[shortcutSettings objectForKey:@"disabled"] ?: @[]];
  NSString *binding = [[shortcutSettings objectForKey:@"bindings"] objectForKey:key];
  NSDictionary *changes = nil;
  if ([value boolValue]) {
    [disabled removeObject:key];
    if (![binding length] || [binding caseInsensitiveCompare:@"None"] == NSOrderedSame)
      changes = @{key:[[shortcutSettings objectForKey:@"defaults"] objectForKey:key]};
  } else if (![disabled containsObject:key]) [disabled addObject:key];
  [self applyShortcuts:changes disabled:disabled];
}

- (BOOL)tableView:(NSTableView *)table shouldEditTableColumn:(NSTableColumn *)column row:(NSInteger)row
{
  return (shortcutSettings || [categoryTable selectedRow] == [self serviceShortcutCategory]) &&
    table == shortcutTable && [[column identifier] isEqual:@"enabled"];
}

- (void)editShortcut:(id)sender
{
  NSInteger row = [shortcutTable clickedRow];
  NSInteger column = [shortcutTable clickedColumn];
  if (row < 0 || column < 0 ||
      (!shortcutSettings && [categoryTable selectedRow] < [self serviceShortcutCategory]) ||
      ![[[[shortcutTable tableColumns] objectAtIndex:column] identifier] isEqual:@"binding"]) return;
  [shortcutTable selectRow:row byExtendingSelection:NO];
  [[shortcutTable window] makeFirstResponder:shortcutTable];
  [(KeyboardShortcutTable *)shortcutTable setRecording:YES];
  [shortcutNotice setStringValue:@"Press the new shortcut, or press Escape to cancel."];
  [shortcutTable reloadData];
}

- (void)recordShortcut:(NSEvent *)event
{
  NSInteger row = [shortcutTable selectedRow];
  BOOL application = [categoryTable selectedRow] == [self applicationShortcutCategory];
  BOOL service = [categoryTable selectedRow] == [self serviceShortcutCategory];
  if (row < 0 || row >= (application ? [applicationShortcuts count] : [[self currentShortcutKeys] count]) || [event isARepeat]) return;
  NSString *characters = [event charactersIgnoringModifiers];
  NSUInteger flags = [event modifierFlags] &
    (NSControlKeyMask | NSAlternateKeyMask | NSShiftKeyMask | NSCommandKeyMask);
  NSString *symbol = nil;
  GSDisplayServer *server = GSCurrentServer();
  if ([server respondsToSelector:@selector(shortcutKeyNameForKeyCode:)])
    symbol = [server shortcutKeyNameForKeyCode:[event keyCode]];
  if (!symbol && [characters length] == 1) symbol = [characters lowercaseString];
  if (!flags && ([symbol isEqual:@"Escape"] || [characters isEqual:@"\e"])) {
    [(KeyboardShortcutTable *)shortcutTable setRecording:NO];
    [shortcutNotice setStringValue:@""];
    [shortcutTable reloadData];
    return;
  }
  if (application || service) {
    NSString *binding = MenuShortcut(event);
    if (!binding) {
      [shortcutNotice setStringValue:@"Choose a shortcut that is available to this application."];
      NSBeep(); return;
    }
    [(KeyboardShortcutTable *)shortcutTable setRecording:NO];
    BOOL success;
    if (service) {
      NSString *title = [[self currentShortcutKeys] objectAtIndex:row];
      success = YES;
      for (NSString *other in serviceTitles)
        if (![other isEqual:title] && [[self serviceShortcutTitle:other] isEqual:MenuShortcutTitle(binding)])
          { success = NO; break; }
      if (success) success = SetServiceShortcut(title, binding);
    } else {
      NSDictionary *entry = [applicationShortcuts objectAtIndex:row];
      success = SetMenuShortcut([entry objectForKey:@"domain"], [entry objectForKey:@"title"], binding);
    }
    [shortcutNotice setStringValue:success ? @"" : @"This shortcut is already assigned or could not be saved."];
    if (!success) NSBeep();
    if (service) [self refreshServiceShortcuts];
    else [self refreshApplicationShortcuts];
    return;
  }
  if (![symbol length] || (!flags && ![symbol hasPrefix:@"F"])) {
    NSBeep();
    return;
  }
  if (ReservedShortcut(symbol, flags, NO)) {
    [(KeyboardShortcutTable *)shortcutTable setRecording:NO];
    [shortcutNotice setStringValue:@"This shortcut is already used by a system action."];
    [shortcutTable reloadData];
    NSBeep();
    return;
  }
  NSMutableArray *parts = [NSMutableArray array];
  if (flags & NSControlKeyMask) [parts addObject:@"Control"];
  if (flags & NSAlternateKeyMask) [parts addObject:@"Alternate"];
  if (flags & NSShiftKeyMask) [parts addObject:@"Shift"];
  if (flags & NSCommandKeyMask) [parts addObject:@"Command"];
  [parts addObject:symbol];
  NSString *binding = [parts componentsJoinedByString:@"+"];
  NSString *key = [[self currentShortcutKeys] objectAtIndex:row];
  NSMutableArray *disabled = [NSMutableArray arrayWithArray:[shortcutSettings objectForKey:@"disabled"] ?: @[]];
  [disabled removeObject:key];
  [(KeyboardShortcutTable *)shortcutTable setRecording:NO];
  [self applyShortcuts:@{key:binding} disabled:disabled];
}

- (void)restoreShortcuts:(id)sender
{
  NSArray *keys = [self currentShortcutKeys];
  if ([categoryTable selectedRow] == [self serviceShortcutCategory]) {
    GSServicesManager *manager = [GSServicesManager manager];
    for (NSString *key in keys)
      if (![manager showsServicesMenuItem:key]) [manager setShowsServicesMenuItem:key to:YES];
    SetServiceShortcut(nil, nil);
    [manager rebuildServices];
    [self refreshServiceShortcuts];
    return;
  }
  NSMutableDictionary *changes = [NSMutableDictionary dictionary];
  NSMutableArray *disabled = [NSMutableArray arrayWithArray:[shortcutSettings objectForKey:@"disabled"] ?: @[]];
  for (NSString *key in keys) {
    NSString *binding = [[shortcutSettings objectForKey:@"defaults"] objectForKey:key];
    if (binding) [changes setObject:binding forKey:key];
    [disabled removeObject:key];
  }
  [self applyShortcuts:changes disabled:disabled];
}

- (NSString *)buttonCaption
{
  return @"Keyboard Preferences";
}

- (NSImage *)buttonImage
{
  return image;
}

//
// Action methods
//
- (void)sectionButtonClicked:(id)sender
{
  switch ([[sender selectedItem] tag])
    {
    case 0: // Model
      [sectionBox setContentView:modelBox];
      [self initModel];
      break;
    case 1: // Key Repeat
      [sectionBox setContentView:repeatBox];
      break;
    case 2: // Layouts
      [sectionBox setContentView:layoutsBox];
      [self updateLayouts];
      if (!options)
        options = [[keyboard options] copy];
      [self initSwitchLayoutShortcuts];
      break;
    case 3: // Shortcuts
      [sectionBox setContentView:shortcutsBox];
      break;
    case 4: // Numeric Keypad
      if (!options)
        options = [[keyboard options] copy];
      [self initNumpad];
      [sectionBox setContentView:keypadBox];
      break;
    case 5: // Compose, Caps Lock, Main Modifier
      if (!options)
        options = [[keyboard options] copy];
      [self initModifiers];
      [sectionBox setContentView:modifiersBox];
      break;
    default:
      NSLog(@"Keyboard.preferences: Unknow section button was clicked!");
    }
}

//
// Table delegate methods
//
- (NSInteger)numberOfRowsInTableView:(NSTableView *)tv
{
  if (tv == categoryTable) return [self applicationShortcutCategory] + 1;
  if (tv == shortcutTable) return [categoryTable selectedRow] == [self applicationShortcutCategory]
    ? [applicationShortcuts count] : [[self currentShortcutKeys] count];
  if (tv == layoutList)
    {
      [layoutAddBtn setEnabled:([layouts count] < 4) ? YES : NO];
      return [layouts count];
    }
  else if (tv == layoutShortcutList)
    {
    }
  return 0;
}

- (id)           tableView:(NSTableView *)tv
 objectValueForTableColumn:(NSTableColumn *)tc
                       row:(NSInteger)row
{
  if (tv == categoryTable) {
    NSArray *categories = [self serviceShortcutCategory] == 3
      ? @[@"Keyboard & Windows", @"Workspaces", @"Screen Shots", @"Services", @"Application Shortcuts"]
      : @[@"Keyboard & Windows", @"Workspaces", @"Services", @"Application Shortcuts"];
    return [categories objectAtIndex:row];
  }
  if (tv == shortcutTable && [categoryTable selectedRow] == [self applicationShortcutCategory]) {
    NSDictionary *entry = [applicationShortcuts objectAtIndex:row];
    NSString *identifier = [tc identifier];
    if ([identifier isEqual:@"name"])
      return [NSString stringWithFormat:@"%@ — %@", AppShortcutDomainTitle([entry objectForKey:@"domain"]), [entry objectForKey:@"title"]];
    if ([(KeyboardShortcutTable *)shortcutTable isRecording] && [tv selectedRow] == row) return @"Press keys";
    return MenuShortcutTitle([entry objectForKey:@"binding"]);
  }
  if (tv == shortcutTable) {
    NSString *key = [[self currentShortcutKeys] objectAtIndex:row];
    NSString *identifier = [tc identifier];
    BOOL service = [categoryTable selectedRow] == [self serviceShortcutCategory];
    if ([identifier isEqual:@"enabled"]) return service ?
      @([[GSServicesManager manager] showsServicesMenuItem:key]) : @([self shortcutEnabled:key]);
    if ([identifier isEqual:@"name"]) return service ? key : ShortcutName(key);
    if ([(KeyboardShortcutTable *)shortcutTable isRecording] && [tv selectedRow] == row) return @"Press keys";
    return service ? [self serviceShortcutTitle:key] : ShortcutTitle([[shortcutSettings objectForKey:@"bindings"] objectForKey:key]);
  }
  if (tv == layoutList)
    {
      NSString *title, *variant;
      
      title = [keyboard nameForLayout:[layouts objectAtIndex:row]];
      variant = [variants objectAtIndex:row];
      if (![variant isEqualToString:@""])
        {
          title = [NSString stringWithFormat:@"%@, %@",
                            title, [keyboard nameForVariant:variant]];
        }
        
      return title;
    }
  else if (tv == layoutShortcutList)
    {
    }

  return nil;
}

- (void)tableViewSelectionDidChange:(NSNotification *)aNotification
{
  NSTableView *tv = [aNotification object];

  if (tv == categoryTable) {
    [(KeyboardShortcutTable *)shortcutTable setRecording:NO];
    BOOL applications = [categoryTable selectedRow] == [self applicationShortcutCategory];
    // GNUstep cell-based tables do not consistently honor NSTableColumn.hidden.
    if (applications && [shortcutTable tableColumnWithIdentifier:@"enabled"])
      [shortcutTable removeTableColumn:shortcutEnabledColumn];
    else if (!applications && ![shortcutTable tableColumnWithIdentifier:@"enabled"]) {
      [shortcutTable addTableColumn:shortcutEnabledColumn];
      [shortcutTable moveColumn:[shortcutTable numberOfColumns] - 1 toColumn:0];
    }
    [[shortcutTable tableColumnWithIdentifier:@"name"] setWidth:applications ? 273 : 246];
    [addAppShortcut setHidden:!applications];
    [removeAppShortcut setHidden:!applications];
    [restoreShortcutsButton setHidden:applications];
    [shortcutNotice setFrame:applications ? NSMakeRect(280, 117, 325, 33) : NSMakeRect(20, 117, 420, 33)];
    [shortcutNotice setStringValue:applications ? @"Shortcuts for native applications." : @""];
    if (applications) [self refreshApplicationShortcuts];
    else if ([categoryTable selectedRow] == [self serviceShortcutCategory]) [self refreshServiceShortcuts];
    else {
      [restoreShortcutsButton setEnabled:shortcutSettings != nil];
      [shortcutTable reloadData];
    }
    return;
  }
  if (tv == shortcutTable) {
    [(KeyboardShortcutTable *)shortcutTable setRecording:NO];
    [removeAppShortcut setEnabled:[tv selectedRow] >= 0];
    return;
  }
  
  if (tv == layoutList)
    {
      NSInteger selRow = [tv selectedRow];
  
      [layoutRemoveBtn setEnabled:selRow >= 0 && [tv numberOfRows] > 1];
      [layoutUpBtn setEnabled:selRow > 0];
      [layoutDownBtn setEnabled:selRow >= 0 && selRow < [tv numberOfRows]-1];
    }
}

//
// Options utility methods
// 
- (NSString *)_optionWithType:(NSString *)type
{
  NSString *optType;
  NSString *opt = nil;
  
  for (NSString *o in options)
    {
      optType = [[o componentsSeparatedByString:@":"] objectAtIndex:0];
      if ([optType isEqualToString:type])
        {
          opt = [o copy];
          break;
        }
    }

  return opt;
}

- (BOOL)_setOption:(NSString *)option
{
  OSEDefaults		*defs = [OSEDefaults globalUserDefaults];
  NSMutableArray	*mOptions = [options mutableCopy];
  NSArray		*optComponents;
  NSString		*savedOption;
  BOOL			SUCCESS = NO;

  optComponents = [option componentsSeparatedByString:@":"];
  savedOption = [self _optionWithType:optComponents[0]];
  
  if ([[optComponents lastObject] isEqualToString:@""] == NO)
    {
      if (savedOption)
        [mOptions replaceObjectAtIndex:[mOptions indexOfObject:savedOption]
                            withObject:option];
      else
        [mOptions addObject:option];
    }
  else if (savedOption)
    {
      [mOptions removeObject:savedOption];
    }

 SUCCESS = [keyboard setLayouts:nil variants:nil options:mOptions];
  if (SUCCESS == YES)
    {
      [defs setObject:mOptions forKey:OSEKeyboardOptions];
      [options release];
      options = [[keyboard options] copy];
    }
  
  [mOptions release];
  [savedOption release];

  return SUCCESS;
}

@end

@implementation Keyboard (KeyRepeat)

- (void)repeatAction:(id)sender
{
  OSEDefaults	*defs = [OSEDefaults globalUserDefaults];
  
  if (sender == initialRepeatMtrx)
    { // NXKeyboard-InitialKeyRepeat - delay in milliseconds before repeat
      [defs setInteger:[[sender selectedCell] tag] forKey:OSEKeyboardInitialRepeat];
      [keyboard setInitialRepeat:[defs integerForKey:OSEKeyboardInitialRepeat]];
    }
  else if (sender == repeatRateMtrx)
    { // NXKeyboard - RepeatRate - interval between repeats in milliseconds
      [defs setInteger:[[sender selectedCell] tag] forKey:OSEKeyboardRepeatRate];
      [keyboard setRepeatRate:[defs integerForKey:OSEKeyboardRepeatRate]];
    }

  [[sender window] makeFirstResponder:repeatTestField];
}

@end

@implementation Keyboard (Layouts)

- (void)updateLayouts
{
  OSEDefaults *defs = [OSEDefaults globalUserDefaults];

  if (layouts) {
    [layouts release];
  }
  layouts = [[keyboard layouts] copy];

  if (variants) {
    [variants release];
  }
  variants = [[keyboard variants] copy];

  [defs setObject:layouts forKey:OSEKeyboardLayouts];
  [defs setObject:variants forKey:OSEKeyboardVariants];

  [layoutList reloadData];
  if ([layouts count] && [layoutList selectedRow] < 0)
    [layoutList selectRow:0 byExtendingSelection:NO];
}

// "Add.." button action
- (void)showAddLayoutPanel:sender
{
  if (!layoutAddPanel)
    {
      layoutAddPanel = [[AddLayoutPanel alloc]
                         initWithKeyboard:[OSEKeyboard new]];
    }
  // [NSApp runModalForWindow:[layoutAddPanel panel]] stops clock in appicon.
  [layoutAddPanel orderFront:self];
}
- (void)addLayout:(NSString *)layout variant:(NSString *)variant
{
  [keyboard addLayout:layout variant:variant];
  [self updateLayouts];
  
  [[layoutAddPanel panel] close];
  
  [layoutList selectRow:[layoutList numberOfRows]-1
              byExtendingSelection:NO];
}
- (void)layoutRemove:(id)sender
{
  NSInteger selRow = [layoutList selectedRow];
  if (selRow < 0 || [layouts count] <= 1) return;
  [keyboard removeLayout:[layouts objectAtIndex:selRow]
                 variant:[variants objectAtIndex:selRow]];
  
  [self updateLayouts];
  [layoutList selectRow:(selRow > 0) ? selRow-1 : 0
              byExtendingSelection:NO];
}
- (void)layoutMove:(id)sender
{
  NSInteger selRow = [layoutList selectedRow];
  if (selRow < 0 || (sender == layoutUpBtn && selRow == 0) ||
      (sender == layoutDownBtn && selRow >= [layouts count] - 1)) return;
  NSMutableArray *mLayouts = [layouts mutableCopy];
  NSMutableArray *mVariants = [variants mutableCopy];
  NSString	 *sl, *sv;
  
  sl = [layouts objectAtIndex:selRow];
  sv = [variants objectAtIndex:selRow];
  [mLayouts removeObjectAtIndex:selRow];
  [mVariants removeObjectAtIndex:selRow];
  
  if (sender == layoutUpBtn)
    selRow--;
  else if (sender == layoutDownBtn)
    selRow++;
  
  [mLayouts insertObject:sl atIndex:selRow];
  [mVariants insertObject:sv atIndex:selRow];
  
  [keyboard setLayouts:mLayouts variants:mVariants options:nil];
  [self updateLayouts];
    
  [layoutList selectRow:selRow byExtendingSelection:NO];
}

- (void)initSwitchLayoutShortcuts
{
  NSString	*lSwitchFile;
  id 		value;
  id		item;
  NSString	*shortcut = nil;
    
  lSwitchFile = [bundle pathForResource:@"LayoutSwitchKeys" ofType:@"plist"];
  [layoutSwitchKeys release];
  layoutSwitchKeys = [[NSDictionary alloc] initWithContentsOfFile:lSwitchFile];
  
  [layoutShortcutBtn setAutoenablesItems:NO];
  [layoutShortcutBtn removeAllItems];
  [layoutShortcutBtn addItemWithTitle:@"None"];
  [[layoutShortcutBtn itemWithTitle:@"None"] setRepresentedObject:@""];

  for (NSString *k in [layoutSwitchKeys allKeys])
    {
      [layoutShortcutBtn addItemWithTitle:k];
      item = [layoutShortcutBtn itemWithTitle:k];
      
      value = [layoutSwitchKeys objectForKey:k];
      [item setRepresentedObject:value];
      
      if (([value isKindOfClass:[NSDictionary class]] &&
           [options containsObject:[value objectForKey:@"Option"]])
          || [options containsObject:value])
        shortcut = [k copy];
    }
  [layoutSwitchKeys release];
  [self updateSwitchLayoutShortcuts];
  
  if (shortcut)
    {
      [layoutShortcutBtn selectItemWithTitle:shortcut];
      [shortcut release];
    }
  else
    [layoutShortcutBtn selectItemWithTitle:@"None"];

  // Refresh defaults with actual X11 settings
  [[OSEDefaults globalUserDefaults] setObject:options forKey:OSEKeyboardOptions];
}

- (void)updateSwitchLayoutShortcuts
{
  id	repObject;

  for (NSMenuItem *item in [layoutShortcutBtn itemArray])
    {
      [item setEnabled:YES];
      repObject = [item representedObject];
      if ([repObject isKindOfClass:[NSDictionary class]])
        {
          for (NSString *o in [repObject objectForKey:@"ConflictsWithOptions"])
            {
              if ([options containsObject:o])
                [item setEnabled:NO]; 
            }
        }
    }
}

// Replaces "NXKeyboardOptions" array item that contains "grp:" substring.
- (void)setLayoutShortcut:(id)sender
{
  OSEDefaults		*defs = [OSEDefaults globalUserDefaults];
  NSMutableArray	*mOptions = [options mutableCopy];
  id			selectedOption;
  BOOL			isOptionReplaced = NO;

  selectedOption = [[layoutShortcutBtn selectedItem] representedObject];
  if ([selectedOption isKindOfClass:[NSDictionary class]])
    selectedOption = [selectedOption objectForKey:@"Option"];
  
  for (NSString *opt in mOptions)
    {
      if ([opt rangeOfString:@"grp:"].location != NSNotFound)
        {
          if ([selectedOption isEqualToString:@""] == NO)
            {
              [mOptions replaceObjectAtIndex:[mOptions indexOfObject:opt]
                                  withObject:selectedOption];
            }
          else
            {
              [mOptions removeObject:opt];
            }
          isOptionReplaced = YES;
          break;
        }
    }

  if (isOptionReplaced == NO)
    {
      [mOptions addObject:selectedOption];
    }
  
  if ([keyboard setLayouts:nil variants:nil options:mOptions] == YES)
    {
      [defs setObject:mOptions forKey:OSEKeyboardOptions];
      [options release];
      options = [[keyboard options] copy];
    }
  
  [mOptions release];
}

@end

@implementation Keyboard (NumPad)

- (void)initNumpad
{
  if ([options containsObject:@"kpdl:comma"])
    [deleteKeyMtrx selectCellWithTag:1];
  else
    {
      [deleteKeyMtrx selectCellWithTag:0];
    }

  if ([options containsObject:@"numpad:mac"])
    {
      [numpadMtrx selectCellWithTag:2];  // Always enter digits
      [numLockStateMtrx setEnabled:NO];
    }
  else if ([options containsObject:@"numpad:microsoft"])
    {
      [numpadMtrx selectCellWithTag:1];  // Default+
    }
  else
    {
      [numpadMtrx selectCellWithTag:0]; // Default "numpad:pc"
    }

  NSInteger numLockState;
  
  numLockState = [[OSEDefaults globalUserDefaults] integerForKey:OSEKeyboardNumLockState];
  [numLockStateMtrx selectCellWithTag:numLockState];

}

- (void)deleteKeyMtrxClicked:(id)sender
{
  switch([[sender selectedCell] tag])
    {
    case 0:
      [self _setOption:@"kpdl:dot"];
      break;
    case 1:
      [self _setOption:@"kpdl:comma"];
      break;
    }
}

- (void)numpadMtrxClicked:(id)sender
{
  [numLockStateMtrx setEnabled:YES];
  switch([[sender selectedCell] tag])
    {
    case 0:
      [self _setOption:@"numpad:pc"];
      [keyboard setNumLockState:[[numLockStateMtrx selectedCell] tag]];
      break;
    case 1:
      [self _setOption:@"numpad:microsoft"];
      [keyboard setNumLockState:[[numLockStateMtrx selectedCell] tag]];
      break;
    case 2:
      [self _setOption:@"numpad:mac"];
      [numLockStateMtrx setEnabled:NO];
      [keyboard setNumLockState:0];
      break;
    }
}

- (void)numLockMtrxClicked:(id)sender
{
  [[OSEDefaults globalUserDefaults] setInteger:[[sender selectedCell] tag]
                                       forKey:OSEKeyboardNumLockState];
  [keyboard setNumLockState:[[sender selectedCell] tag]];
}

@end

@implementation Keyboard (Modifiers)

static NSString * const leftControlAsCommand = @"ctrl:swap_lalt_lctl";
static NSString * const rightControlAsCommand = @"ctrl:rctrl_ralt";
static NSString * const leftSuperAsCommand = @"altwin:swap_lalt_lwin";
static NSString * const bothSuperAsCommand = @"altwin:swap_alt_win";
static NSString * const superAsAlt = @"altwin:alt_win";

static NSInteger mainModifierTag(NSArray *keyboardOptions)
{
  if ([keyboardOptions containsObject:leftControlAsCommand]) return 1;
  if ([keyboardOptions containsObject:leftSuperAsCommand] ||
      [keyboardOptions containsObject:bothSuperAsCommand]) return 2;
  return 0;
}

static NSMutableArray *ModifierOptions(NSArray *current, NSInteger selected)
{
  NSMutableArray *updated = [[current mutableCopy] autorelease];
  if ([current containsObject:leftControlAsCommand]) [updated removeObject:rightControlAsCommand];
  if ([current containsObject:leftSuperAsCommand]) [updated removeObject:superAsAlt];
  [updated removeObjectsInArray:@[leftControlAsCommand, leftSuperAsCommand, bothSuperAsCommand]];
  if (selected == 1) {
    [updated removeObject:rightControlAsCommand];
    [updated addObjectsFromArray:@[leftControlAsCommand, rightControlAsCommand]];
  } else if (selected == 2) {
    [updated removeObject:superAsAlt];
    [updated addObjectsFromArray:@[superAsAlt, leftSuperAsCommand]];
  }
  return updated;
}

static void ReplaceKeyboardOption(NSMutableArray *options, NSString *prefix, NSString *option)
{
  for (NSString *current in [[options copy] autorelease])
    if ([current hasPrefix:prefix]) [options removeObject:current];
  if ([option length] && ![option hasSuffix:@":"]) [options addObject:option];
}

static void SelectKeyboardOption(NSPopUpButton *popup, NSArray *current, NSString *prefix)
{
  for (NSString *option in current) {
    if (![option hasPrefix:prefix]) continue;
    if ([option isEqual:@"caps:capslock"]) return;
    for (NSMenuItem *item in [popup itemArray])
      if ([[item representedObject] isEqual:option]) {
        [popup selectItem:item];
        return;
      }
    [popup addItemWithTitle:option];
    [[popup lastItem] setRepresentedObject:option];
    [popup selectItem:[popup lastItem]];
    return;
  }
}

- (void)endModifierPanel:(NSButton *)sender
{
  [NSApp stopModalWithCode:[sender tag]];
}

- (void)restoreModifiers:(id)sender
{
  [mainModifierPopup selectItemAtIndex:2];
  [capsPopup selectItemWithTitle:@"Caps Lock"];
  [composePopup selectItemWithTitle:@"None"];
}

- (void)editModifiers:(id)sender
{
  NSArray *current = [keyboard options];
  NSPanel *panel = [[[NSPanel alloc] initWithContentRect:NSMakeRect(0, 0, 430, 230)
    styleMask:NSTitledWindowMask backing:NSBackingStoreBuffered defer:NO] autorelease];
  [panel setTitle:@"Modifier Keys"];
  NSView *content = [panel contentView];
  NSTextField *instructions = PrefsLabel(content, NSMakeRect(20, 174, 390, 44),
    @"Choose the action to perform for each modifier setting.", NSLeftTextAlignment);
  [[instructions cell] setWraps:YES];

  PrefsLabel(content, NSMakeRect(20, 139, 167, 22), @"Main Modifier (⌘):", NSRightTextAlignment);
  mainModifierPopup = KeyboardPopup(content, NSMakeRect(190, 136, 214, 28), @[@"Alt", @"Control", @"Cmd / Win / Super"]);
  [mainModifierPopup selectItemAtIndex:mainModifierTag(current)];

  PrefsLabel(content, NSMakeRect(20, 103, 167, 22), @"Caps Lock (⇪) Key:", NSRightTextAlignment);
  NSDictionary *caps = [NSDictionary dictionaryWithContentsOfFile:[bundle pathForResource:@"CapsLockKey" ofType:@"plist"]];
  NSMutableDictionary *capsActions = [NSMutableDictionary dictionaryWithDictionary:caps];
  [capsActions setObject:@"caps:" forKey:@"Caps Lock"];
  [capsActions setObject:@"caps:none" forKey:@"No Action"];
  NSArray *capsTitles = [[capsActions allKeys] sortedArrayUsingSelector:@selector(caseInsensitiveCompare:)];
  capsPopup = KeyboardPopup(content, NSMakeRect(190, 100, 214, 28), capsTitles);
  [capsPopup selectItemWithTitle:@"Caps Lock"];
  for (NSMenuItem *item in [capsPopup itemArray]) {
    NSString *option = [capsActions objectForKey:[item title]];
    [item setRepresentedObject:option];
  }
  SelectKeyboardOption(capsPopup, current, @"caps:");
  PrefsLabel(content, NSMakeRect(20, 67, 167, 22), @"Compose Key:", NSRightTextAlignment);
  NSDictionary *compose = [NSDictionary dictionaryWithContentsOfFile:[bundle pathForResource:@"ComposeCharacterKey" ofType:@"plist"]];
  NSArray *composeTitles = [@[@"None"] arrayByAddingObjectsFromArray:[[compose allKeys] sortedArrayUsingSelector:@selector(caseInsensitiveCompare:)]];
  composePopup = KeyboardPopup(content, NSMakeRect(190, 64, 214, 28), composeTitles);
  for (NSMenuItem *item in [composePopup itemArray]) {
    NSString *option = [compose objectForKey:[item title]] ?: @"compose:";
    [item setRepresentedObject:option];
  }
  SelectKeyboardOption(composePopup, current, @"compose:");
  NSInteger initialMain = [mainModifierPopup indexOfSelectedItem];
  NSString *initialCaps = [[capsPopup selectedItem] representedObject];
  NSString *initialCompose = [[composePopup selectedItem] representedObject];

  PrefsButton(content, NSMakeRect(16, 12, 148, 28), @"Restore Defaults", self, @selector(restoreModifiers:));
  NSButton *cancel = PrefsButton(content, NSMakeRect(250, 12, 78, 28), @"Cancel", self, @selector(endModifierPanel:));
  NSButton *ok = PrefsButton(content, NSMakeRect(334, 12, 80, 28), @"OK", self, @selector(endModifierPanel:));
  [cancel setTag:NSModalResponseCancel]; [cancel setKeyEquivalent:@"\e"];
  [ok setTag:NSModalResponseOK]; [ok setKeyEquivalent:@"\r"];
  [panel setDefaultButtonCell:[ok cell]];
  [panel center];
  if ([NSApp runModalForWindow:panel] == NSModalResponseOK) {
    // Merge with live options so edits to layouts and keypad options survive.
    NSArray *live = [keyboard options];
    NSInteger main = [mainModifierPopup indexOfSelectedItem];
    NSMutableArray *updated = main == initialMain ? [[live mutableCopy] autorelease] : ModifierOptions(live, main);
    NSString *capsSetting = [[capsPopup selectedItem] representedObject];
    NSString *composeSetting = [[composePopup selectedItem] representedObject];
    if (![capsSetting isEqual:initialCaps]) ReplaceKeyboardOption(updated, @"caps:", capsSetting);
    if (![composeSetting isEqual:initialCompose]) ReplaceKeyboardOption(updated, @"compose:", composeSetting);
    if (![updated isEqualToArray:live]) {
      if ([keyboard setLayouts:nil variants:nil options:updated]) {
        [defaults setObject:updated forKey:OSEKeyboardOptions];
        [defaults synchronize];
        [options release];
        options = [[keyboard options] copy];
      } else {
        NSRunAlertPanel(@"Modifier Keys", @"The keyboard could not apply these settings.", @"OK", nil, nil);
      }
    }
  }
  [panel orderOut:nil];
  mainModifierPopup = capsPopup = composePopup = nil;
}

- (void)initModifiers
{
  NSString     *aFile;
  NSDictionary *aDict;
  id 		value;
  id		item;
  NSString	*opt;

  // Compose Character Key
  aFile = [bundle pathForResource:@"ComposeCharacterKey" ofType:@"plist"];
  aDict = [[NSDictionary alloc] initWithContentsOfFile:aFile];
  
  [composeKeyBtn removeAllItems];
  [composeKeyBtn addItemWithTitle:@"None"];
  [[composeKeyBtn itemWithTitle:@"None"] setRepresentedObject:@"compose:"];
  for (NSString *k in [aDict allKeys])
    {
      [composeKeyBtn addItemWithTitle:k];
      item = [composeKeyBtn itemWithTitle:k];
      value = [aDict objectForKey:k];
      [item setRepresentedObject:value];
    }
  opt = [self _optionWithType:@"compose"];
  if (opt)
    {
      [composeKeyBtn
        selectItemWithTitle:[[aDict allKeysForObject:opt] lastObject]];
    }
  else
    {
      [composeKeyBtn selectItemWithTitle:@"None"];
    }
  [opt release];
  [aDict release];
  
  [swapCAMtrx selectCellWithTag:mainModifierTag([keyboard options])];
  
  // Caps Lock Key
  aFile = [bundle pathForResource:@"CapsLockKey" ofType:@"plist"];
  aDict = [[NSDictionary alloc] initWithContentsOfFile:aFile];
  
  [capsLockBtn removeAllItems];
  for (NSString *k in [aDict allKeys])
    {
      [capsLockBtn addItemWithTitle:k];
      item = [capsLockBtn itemWithTitle:k];
      value = [aDict objectForKey:k];
      [item setRepresentedObject:value];
    }
  opt = [self _optionWithType:@"caps"];
  if (opt == nil)
    {
      [capsLockMtrx selectCellWithTag:0];
      [capsLockBtn selectItemWithTitle:@"Caps Lock"];
    }
  else if ([opt isEqualToString:@"caps:none"])
    {
      [capsLockMtrx selectCellWithTag:1];
      [capsLockBtn setEnabled:NO];
    }
  else
    {
      [capsLockMtrx selectCellWithTag:0];
      [capsLockBtn
        selectItemWithTitle:[[aDict allKeysForObject:opt] lastObject]];
    }
  [opt release];
  [aDict release];
}
- (void)composeBtnClicked:(id)sender
{
  [self _setOption:[[sender selectedItem] representedObject]];
}
- (void)swapCAMtrxClicked:(id)sender
{
  NSArray *current = [keyboard options];
  NSInteger selected = [[sender selectedCell] tag];

  NSMutableArray *updated = ModifierOptions(current, selected);
  if ([updated isEqualToArray:current]) return;
  if ([keyboard setLayouts:nil variants:nil options:updated]) {
    [defaults setObject:updated forKey:OSEKeyboardOptions];
    [options release];
    options = [[keyboard options] copy];
  } else {
    [sender selectCellWithTag:mainModifierTag(current)];
    NSBeep();
  }
}
- (void)capsLockBtnClicked:(id)sender
{
  [self _setOption:[[sender selectedItem] representedObject]];
}
- (void)capsLockMtrxClicked:(id)sender
{
  switch([[sender selectedCell] tag])
    {
    case 0:
      [capsLockBtn setEnabled:YES];
      [self _setOption:[[capsLockBtn selectedItem] representedObject]];
      break;
    case 1:
      [capsLockBtn setEnabled:NO];
      [self _setOption:@"caps:none"];
      break;
    }
}

@end

@implementation Keyboard (Model)

- (NSDictionary *)_modelsList
{
  NSString     *filePath = nil;
  NSDictionary *fileContents = nil;

  filePath = [bundle pathForResource:@"Model" ofType:@"plist"];
  if (filePath) {
    fileContents = [[NSDictionary alloc] initWithContentsOfFile:filePath];
  }
  else {
    NSLog(@"Keyboard ERROR: Model.plist file resource was not found!");
  }

  return [fileContents autorelease];
}

- (void)initModel
{
  NSDictionary *modelsList = nil;
  NSString     *theModel = nil;
  NSString     *theVendor = nil;
  NSString     *currentModel = nil;
  NSString     *modelType = nil;
  
  if ([[[modelBrowser matrixInColumn:0] cells] count] == 0) {
    [modelBrowser loadColumnZero];
  }
  
  modelsList = [self _modelsList];
  if (modelsList == nil) {
    return;
  }

  currentModel = [keyboard model];
  NSLog(@"Current keyboard model is: %@", currentModel);

  for (NSString *vendor in modelsList) {
    for (NSString *model in modelsList[vendor]) {
      modelType = [modelsList[vendor][model] allKeys][0];
      if ([modelType isEqualToString:currentModel]) {
        theModel = [NSString stringWithString:model];
        [modelDescription setStringValue:modelsList[vendor][model][modelType]];
        break;
      }
    }
    if (theModel) {
      theVendor = [NSString stringWithString:vendor];
      break;
    }
  }
  NSLog(@"Model browser: vendor: %@ model:%@", theVendor, theModel);
  
  [modelBrowser setPath:[NSString stringWithFormat:@"/%@/%@", theVendor, theModel]];
}

- (NSString *)browser:(NSBrowser *)sender
        titleOfColumn:(NSInteger)column
{
  if (column == 0) {
    return @"Vendor";
  }

  return [[sender pathToColumn:column] lastPathComponent];
}

- (void)     browser:(NSBrowser *)sender
 createRowsForColumn:(NSInteger)column
            inMatrix:(NSMatrix *)matrix
{
  NSDictionary  *modelsList = nil;
  NSArray       *items = nil;
  NSBrowserCell *cell = nil;
  
  if (sender != modelBrowser) {
    return;
  }
  
  modelsList = [self _modelsList];
  
  if (column == 0) {
    items = [[modelsList allKeys] sortedArrayUsingSelector:@selector(compare:)];
  }
  else {
    NSString     *vendor = [[sender path] lastPathComponent];
    NSDictionary *models = [modelsList objectForKey:vendor];
    items = [[models allKeys] sortedArrayUsingSelector:@selector(compare:)];
  }

  for (NSString *entry in items) {
    [matrix addRow];
    cell = [matrix cellAtRow:[matrix numberOfRows] - 1 column:0];
    [cell setLeaf:(column == 0) ? NO : YES];
    [cell setTitle:entry];
    [cell setRefusesFirstResponder:YES];
  }
}

- (void)modelBrowserClicked:(id)sender
{
  NSDictionary  *modelsList = nil;
  NSDictionary  *vendor = nil, *model = nil;
  NSString      *modelKey = nil;
  NSArray       *pathArray = nil;
  
  if (sender != modelBrowser) {
    return;
  }
  
  modelsList = [self _modelsList];
  
  pathArray = [[sender path] pathComponents];
  vendor = modelsList[pathArray[1]];
  model = vendor[pathArray[2]];
  modelKey = [model allKeys][0];
  // NSLog(@"Model Browser clicked! %@ - %@ - %@ (%@)",
  //       pathArray[1], pathArray[2], modelKey, model[modelKey]);
  if (modelKey) {
    // Display description
    [modelDescription setStringValue:model[modelKey]];
    // Save setting to NXGlobalDomain
    [keyboard setModel:modelKey];
    [[OSEDefaults globalUserDefaults] setObject:modelKey
                                         forKey:OSEKeyboardModel];
  }
  else {
    [modelDescription setStringValue:@""];
  }
}

- (BOOL)browser:(NSBrowser *)sender
      selectRow:(NSInteger)row
       inColumn:(NSInteger)column
{
  NSLog(@"Selected item: %@",
        [[[sender matrixInColumn:column] selectedCell] title]);
  return YES;
}

@end
