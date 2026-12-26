#import "PrefsControls.h"
#import <AppKit/AppKit.h>
#import "Preferences.h"
#include <string.h>

enum { PaneWidth = 666, PaneHeight = 400, DeviceAreaWidth = PaneWidth - 40, DeviceListWidth = 223 };
enum { SetupDiscovering, SetupPairing, SetupComplete };

static NSScrollView *Table(NSView *view, NSRect frame, NSTableView **table, id owner)
{
  NSScrollView *scroll = [[[NSScrollView alloc] initWithFrame:frame] autorelease];
  [scroll setBorderType:NSBezelBorder];
  [scroll setHasVerticalScroller:YES];
  [scroll setAutohidesScrollers:YES];
  *table = [[[NSTableView alloc] initWithFrame:[[scroll contentView] bounds]] autorelease];
  NSTableColumn *column = [[[NSTableColumn alloc] initWithIdentifier:@"device"] autorelease];
  [column setEditable:NO];
  [column setWidth:frame.size.width - 4];
  [*table addTableColumn:column];
  [*table setHeaderView:nil];
  [*table setCornerView:nil];
  [*table setRowHeight:42];
  [*table setAllowsEmptySelection:NO];
  [*table setAllowsMultipleSelection:NO];
  [*table setDelegate:owner];
  [*table setDataSource:owner];
  [*table setAutoresizingMask:NSViewWidthSizable];
  [*table setColumnAutoresizingStyle:NSTableViewLastColumnOnlyAutoresizingStyle];
  [scroll setDocumentView:*table];
  [*table sizeLastColumnToFit];
  [view addSubview:scroll];
  return scroll;
}

static NSString *DeviceType(NSDictionary *device)
{
  NSString *type = [device objectForKey:@"type"];
  NSDictionary *names = @{@"input-keyboard":@"Keyboard", @"input-mouse":@"Mouse",
    @"input-tablet":@"Tablet", @"input-gaming":@"Game Controller", @"audio-headset":@"Headset",
    @"audio-headphones":@"Headphones", @"audio-card":@"Audio Device", @"phone":@"Phone",
    @"computer":@"Computer", @"printer":@"Printer", @"camera-photo":@"Camera"};
  return [names objectForKey:type] ?: @"Bluetooth Device";
}

static BOOL Flag(NSDictionary *dictionary, NSString *key)
{
  return [[dictionary objectForKey:key] boolValue];
}

@interface BluetoothPrefs : NSObject <PrefsModule, NSTableViewDataSource, NSTableViewDelegate>
{
  NSView *pane;
  NSImage *icon;
  NSTextField *status, *message, *deviceName, *empty;
  NSTextView *details;
  NSScrollView *detailScroll;
  NSButton *power, *discoverable, *add, *remove, *setupNew, *advanced;
  NSPopUpButton *actions;
  NSTableView *devicesTable, *discoveryTable;
  NSScrollView *deviceList;
  NSDictionary *state;
  NSArray *devices, *discovered;
  NSMutableSet *favorites;
  NSString *selectedPath, *discoveredPath, *busy, *removingFavorite;
  BOOL updating, moreInfo, setupRequested;

  NSTask *task;
  NSFileHandle *input, *output;
  NSMutableData *buffer;

  NSPanel *setupPanel;
  NSTextField *setupStatus, *passcode, *passcodeField;
  NSButton *setupContinue, *setupCancel;
  NSScrollView *discoveryList;
  NSProgressIndicator *setupProgress;
  NSTextField *setupProgressText;
  NSInteger setupStage;
  NSString *prompt, *setupDeviceName;
}
@end

@implementation BluetoothPrefs

- (NSString *)buttonCaption { return @"Bluetooth"; }

- (NSImage *)buttonImage
{
  if (!icon) {
    NSString *path = [[NSBundle mainBundle] pathForResource:@"Bluetooth" ofType:@"tiff" inDirectory:@"PaneIcons"];
    if (path) icon = [[NSImage alloc] initWithContentsOfFile:path];
  }
  return icon;
}

- (NSArray *)searchTargets
{
  return @[@{@"id":@"power", @"title":@"Power", @"aliases":@[@"Turn Bluetooth on or off", @"Bluetooth power"]},
           @{@"id":@"discoverable", @"title":@"Discoverable", @"aliases":@[@"Bluetooth visibility"]},
           @{@"id":@"setup", @"title":@"Pair Device", @"aliases":@[@"Set Up New Device", @"pair Bluetooth device", @"headphones", @"keyboard", @"mouse"]},
           @{@"id":@"advanced", @"title":@"Advanced", @"aliases":@[@"Bluetooth Advanced Options", @"wake computer"]}];
}

- (NSView *)revealSearchTarget:(NSString *)identifier
{
  // Explicit setup buttons start discovery. Search only reveals the control.
  if ([identifier isEqual:@"pair"]) {
    if (state) [self setupDevice:nil];
    else setupRequested = task != nil;
    return nil;
  }
  if ([identifier isEqual:@"power"]) return power;
  if ([identifier isEqual:@"discoverable"]) return discoverable;
  if ([identifier isEqual:@"setup"]) return [setupNew isHidden] ? add : setupNew;
  return advanced;
}

- (NSString *)favoriteKey:(NSDictionary *)device
{
  return [NSString stringWithFormat:@"%@/%@", [state objectForKey:@"address"], [device objectForKey:@"address"]];
}

- (BOOL)isFavorite:(NSDictionary *)device
{
  return [favorites containsObject:[self favoriteKey:device]];
}

- (void)saveFavorites
{
  [[NSUserDefaults standardUserDefaults] setObject:[favorites allObjects] forKey:@"BluetoothFavorites"];
}

- (NSDictionary *)deviceWithPath:(NSString *)path inArray:(NSArray *)array
{
  for (NSDictionary *device in array)
    if ([[device objectForKey:@"path"] isEqual:path]) return device;
  return nil;
}

- (NSDictionary *)selectedDevice { return [self deviceWithPath:selectedPath inArray:devices]; }

- (void)selectPath:(NSString *)path discovery:(BOOL)discovery
{
  NSString **selection = discovery ? &discoveredPath : &selectedPath;
  NSArray *rows = discovery ? discovered : devices;
  NSTableView *table = discovery ? discoveryTable : devicesTable;
  NSDictionary *device = [self deviceWithPath:path inArray:rows] ?: [rows firstObject];
  NSString *newPath = [device objectForKey:@"path"];
  if (![*selection isEqual:newPath]) {
    [*selection release];
    *selection = [newPath copy];
  }
  [table reloadData];
  if (device) [table selectRowIndexes:[NSIndexSet indexSetWithIndex:[rows indexOfObject:device]]
                       byExtendingSelection:NO];
  else [table deselectAll:nil];
}

- (void)rebuildLists
{
  NSMutableArray *known = [NSMutableArray array], *found = [NSMutableArray array];
  for (NSDictionary *device in [state objectForKey:@"devices"]) {
    if (Flag(device, @"paired") || Flag(device, @"connected") || Flag(device, @"trusted") || [self isFavorite:device])
      [known addObject:device];
    if (!Flag(device, @"paired") && (Flag(device, @"visible") || [self isFavorite:device]))
      [found addObject:device];
  }
  NSArray *sort = @[[NSSortDescriptor sortDescriptorWithKey:@"name" ascending:YES selector:@selector(localizedCaseInsensitiveCompare:)],
                    [NSSortDescriptor sortDescriptorWithKey:@"address" ascending:YES]];
  [known sortUsingDescriptors:sort];
  [found sortUsingDescriptors:sort];
  updating = YES;
  if (![devices isEqual:known]) {
    [devices release];
    devices = [known copy];
    [self selectPath:selectedPath discovery:NO];
  }
  if (![discovered isEqual:found]) {
    [discovered release];
    discovered = [found copy];
    [self selectPath:discoveredPath discovery:YES];
  }
  updating = NO;
}

- (NSInteger)numberOfRowsInTableView:(NSTableView *)table
{
  return [(table == devicesTable ? devices : discovered) count];
}

- (id)tableView:(NSTableView *)table objectValueForTableColumn:(NSTableColumn *)column row:(NSInteger)row
{
  NSDictionary *device = [(table == devicesTable ? devices : discovered) objectAtIndex:row];
  BOOL connected = Flag(device, @"connected");
  NSString *name = [device objectForKey:@"name"];
  NSString *subtitle = table == devicesTable ? (connected ? @"Connected" : @"Not Connected") : DeviceType(device);
  NSString *prefix = table == devicesTable ? @"●  " : @"";
  NSMutableAttributedString *text = [[[NSMutableAttributedString alloc] initWithString:
    [NSString stringWithFormat:@"%@%@\n    %@", prefix, name, subtitle]] autorelease];
  NSMutableParagraphStyle *style = [[[NSMutableParagraphStyle alloc] init] autorelease];
  [style setLineBreakMode:NSLineBreakByTruncatingTail];
  [text addAttribute:NSParagraphStyleAttributeName value:style range:NSMakeRange(0, [text length])];
  [text addAttribute:NSFontAttributeName value:[NSFont systemFontOfSize:11]
               range:NSMakeRange([prefix length] + [name length] + 1, [subtitle length] + 4)];
  if ([prefix length]) {
    NSColor *color = connected ? [NSColor colorWithCalibratedRed:0.12 green:0.55 blue:0.16 alpha:1]
                               : [NSColor grayColor];
    [text addAttribute:NSForegroundColorAttributeName value:color range:NSMakeRange(0, 1)];
  }
  return text;
}

- (void)tableViewSelectionDidChange:(NSNotification *)note
{
  if (updating) return;
  NSTableView *table = [note object];
  BOOL discovery = table == discoveryTable;
  NSArray *rows = discovery ? discovered : devices;
  NSInteger row = [table selectedRow];
  if (row < 0 || row >= (NSInteger)[rows count]) return;
  NSString **selection = discovery ? &discoveredPath : &selectedPath;
  [*selection release];
  *selection = [[[rows objectAtIndex:row] objectForKey:@"path"] copy];
  if (discovery) {
    if (setupStage == SetupDiscovering) [setupContinue setEnabled:Flag(state, @"scanning")];
  } else {
    [message setStringValue:@""];
    [self render];
  }
}

- (void)addAction:(NSString *)title selector:(SEL)selector
{
  NSMenuItem *item = [[[NSMenuItem alloc] initWithTitle:title action:selector keyEquivalent:@""] autorelease];
  [item setTarget:self];
  [[actions menu] addItem:item];
}

- (void)updateActionMenu:(NSNotification *)notification
{
  NSDictionary *device = [self selectedDevice];
  [actions removeAllItems];
  [actions addItemWithTitle:@"⚙"];
  if (!device) return;
  BOOL connected = Flag(device, @"connected");
  BOOL paired = Flag(device, @"paired");
  BOOL favorite = [self isFavorite:device];
  if (connected || paired) [self addAction:connected ? @"Disconnect" : @"Connect" selector:@selector(connectDevice:)];
  else [self addAction:@"Set Up This Device…" selector:@selector(setupSelectedDevice:)];
  [self addAction:@"Rename" selector:@selector(renameDevice:)];
  [self addAction:favorite ? @"Remove from Favorites" : @"Add to Favorites" selector:@selector(toggleFavorite:)];
  [[actions menu] addItem:[NSMenuItem separatorItem]];
  [self addAction:@"Remove This Device" selector:@selector(removeDevice:)];
  [self addAction:moreInfo ? @"Hide More Info" : @"Show More Info" selector:@selector(toggleInfo:)];
}

- (void)render
{
  BOOL available = Flag(state, @"available");
  BOOL on = available && Flag(state, @"power");
  BOOL ready = on && !busy;
  [power setEnabled:available && !busy];
  [power setState:on ? NSOnState : NSOffState];
  [discoverable setEnabled:ready];
  [discoverable setState:on && Flag(state, @"discoverable") ? NSOnState : NSOffState];
  NSString *caption = !state ? @"Checking Bluetooth…" : !available ? @"No Bluetooth device present." :
    !on ? @"Bluetooth is turned off." :
    [NSString stringWithFormat:@"“%@” is the name Bluetooth devices use to connect to this computer.", [state objectForKey:@"name"]];
  [status setStringValue:caption];
  NSDictionary *device = [self selectedDevice];
  BOOL hasDevices = [devices count] > 0;
  [deviceList setHidden:!hasDevices];
  [actions setHidden:!hasDevices];
  [add setHidden:!hasDevices];
  [remove setHidden:!hasDevices];
  [deviceName setHidden:!hasDevices];
  [detailScroll setHidden:!hasDevices];
  [empty setHidden:hasDevices];
  [setupNew setHidden:hasDevices];
  [empty setStringValue:on ? @"There are no Bluetooth devices set up on this computer." :
    available ? @"Turn Bluetooth on to use Bluetooth devices." : @"No Devices"];
  [setupNew setEnabled:ready];
  [add setEnabled:ready];
  [remove setEnabled:ready && device != nil];
  [actions setEnabled:ready && device != nil];
  [advanced setEnabled:ready];
  [deviceName setStringValue:[device objectForKey:@"name"] ?: @""];
  [deviceName setToolTip:[device objectForKey:@"name"]];
  if (!device) return;
  BOOL connected = Flag(device, @"connected");
  BOOL paired = Flag(device, @"paired");
  BOOL favorite = [self isFavorite:device];
  NSMutableString *info = [NSMutableString stringWithFormat:
    @"Type:  %@\n\nPaired:  %@\n\nConnected:  %@\n\nFavorite:  %@",
    DeviceType(device), paired ? @"Yes" : @"No", connected ? @"Yes" : @"No", favorite ? @"Yes" : @"No"];
  if (moreInfo) {
    [info appendFormat:@"\n\nAddress:  %@", [device objectForKey:@"address"]];
    NSArray *uuids = [device objectForKey:@"uuids"];
    if ([uuids count]) [info appendFormat:@"\n\nServices:\n%@", [uuids componentsJoinedByString:@"\n"]];
  }
  if (![[details string] isEqual:info]) [details setString:info];
}

- (NSView *)view
{
  if (pane) return pane;
  pane = [[NSView alloc] initWithFrame:NSMakeRect(0, 0, PaneWidth, PaneHeight)];
  favorites = [[NSMutableSet alloc] initWithArray:[[NSUserDefaults standardUserDefaults] arrayForKey:@"BluetoothFavorites"] ?: @[]];
  NSImageView *logo = [[[NSImageView alloc] initWithFrame:NSMakeRect(17, 327, 64, 64)] autorelease];
  [logo setImage:[self buttonImage]];
  [logo setImageScaling:NSImageScaleProportionallyUpOrDown];
  [pane addSubview:logo];
  status = PrefsLabel(pane, NSMakeRect(84, 354, PaneWidth - 104, 39), @"Checking Bluetooth…", NSLeftTextAlignment);
  [[status cell] setWraps:YES];
  power = PrefsCheckbox(pane, NSMakeRect(83, 329, 73, 20), @"On", self, @selector(togglePower:));
  discoverable = PrefsCheckbox(pane, NSMakeRect(174, 329, 130, 20), @"Discoverable", self, @selector(toggleDiscoverable:));
  [discoverable setToolTip:@"Allow other Bluetooth devices to find this computer. Paired devices can still connect when this is off."];
  NSBox *box = [[[NSBox alloc] initWithFrame:NSMakeRect(20, 51, DeviceAreaWidth, 266)] autorelease];
  [box setTitlePosition:NSNoTitle];
  [box setBorderType:NSBezelBorder];
  [box setContentViewMargins:NSMakeSize(0, 0)];
  [pane addSubview:box];
  NSView *body = [box contentView];
  deviceList = Table(body, NSMakeRect(0, 23, DeviceListWidth, 239), &devicesTable, self);
  add = PrefsButton(body, NSMakeRect(0, 0, 26, 24), @"+", self, @selector(setupDevice:));
  remove = PrefsButton(body, NSMakeRect(25, 0, 26, 24), @"−", self, @selector(removeDevice:));
  [add setToolTip:@"Set up a new Bluetooth device"];
  [remove setToolTip:@"Remove the selected Bluetooth device"];
  actions = [[[NSPopUpButton alloc] initWithFrame:NSMakeRect(50, 0, 42, 24) pullsDown:YES] autorelease];
  [actions addItemWithTitle:@"⚙"];
  [actions setToolTip:@"Perform tasks with the selected device"];
  [[NSNotificationCenter defaultCenter] addObserver:self selector:@selector(updateActionMenu:)
    name:NSPopUpButtonWillPopUpNotification object:actions];
  [body addSubview:actions];
  deviceName = PrefsLabel(body, NSMakeRect(DeviceListWidth + 18, 230, DeviceAreaWidth - DeviceListWidth - 36, 22), @"", NSLeftTextAlignment);
  [deviceName setFont:[NSFont boldSystemFontOfSize:15]];
  [[deviceName cell] setLineBreakMode:NSLineBreakByTruncatingTail];
  detailScroll = [[[NSScrollView alloc] initWithFrame:NSMakeRect(DeviceListWidth + 13, 8, DeviceAreaWidth - DeviceListWidth - 20, 216)] autorelease];
  [detailScroll setHasVerticalScroller:YES];
  [detailScroll setAutohidesScrollers:YES];
  details = [[[NSTextView alloc] initWithFrame:[[detailScroll contentView] bounds]] autorelease];
  [details setEditable:NO];
  [details setDrawsBackground:NO];
  [details setFont:[NSFont systemFontOfSize:12]];
  [details setTextColor:[NSColor textColor]];
  [details setVerticallyResizable:YES];
  [details setAutoresizingMask:NSViewWidthSizable];
  [[details textContainer] setWidthTracksTextView:YES];
  [detailScroll setDocumentView:details];
  [body addSubview:detailScroll];
  empty = PrefsLabel(body, NSMakeRect(20, 142, DeviceAreaWidth - 40, 22), @"", NSCenterTextAlignment);
  setupNew = PrefsButton(body, NSMakeRect((DeviceAreaWidth - 180) / 2, 85, 180, 30), @"Set Up New Device…", self, @selector(setupDevice:));
  message = PrefsLabel(pane, NSMakeRect(20, 36, DeviceAreaWidth, 15), @"", NSLeftTextAlignment);
  [message setFont:[NSFont systemFontOfSize:11]];
  [[message cell] setLineBreakMode:NSLineBreakByTruncatingTail];
  NSButton *menuStatus = PrefsCheckbox(pane, NSMakeRect(18, 12, 272, 21), @"Show Bluetooth status in the menu bar", nil, NULL);
  [menuStatus setEnabled:NO];
  [menuStatus setToolTip:@"The current desktop does not provide Bluetooth menu status items."];
  NSButton *sharing = PrefsButton(pane, NSMakeRect(336, 9, 164, 27), @"File Sharing Setup…", nil, NULL);
  [sharing setEnabled:NO];
  [sharing setToolTip:@"Bluetooth file sharing is not available in this desktop session."];
  advanced = PrefsButton(pane, NSMakeRect(508, 9, 115, 27), @"Advanced…", self, @selector(showAdvanced:));
  [self render];
  return pane;
}

- (void)setMessage:(NSString *)text
{
  [message setStringValue:text ?: @""];
  [message setToolTip:text];
}

- (BOOL)send:(NSDictionary *)request
{
  if (!input) return NO;
  NSMutableData *data = [NSMutableData dataWithData:[NSJSONSerialization dataWithJSONObject:request options:0 error:NULL]];
  [data appendBytes:"\n" length:1];
  @try { [input writeData:data]; }
  @catch (NSException *exception) { [self setMessage:@"Bluetooth service disconnected."]; return NO; }
  return YES;
}

- (BOOL)request:(NSString *)action device:(NSString *)path values:(NSDictionary *)values
{
  NSMutableDictionary *request = [NSMutableDictionary dictionaryWithDictionary:values ?: @{}];
  [request setObject:action forKey:@"action"];
  [request setObject:[state objectForKey:@"adapter"] ?: @"" forKey:@"adapter"];
  if (path) [request setObject:path forKey:@"device"];
  return [self send:request];
}

- (void)change:(NSString *)action device:(NSString *)path values:(NSDictionary *)values
{
  if (busy) return;
  if ([self request:action device:path values:values]) {
    busy = [action copy];
    [self setMessage:@"Updating Bluetooth…"];
    [self render];
  }
}

- (void)readMore
{
  [output readInBackgroundAndNotifyForModes:@[NSDefaultRunLoopMode, NSModalPanelRunLoopMode, NSEventTrackingRunLoopMode]];
}

- (void)receive:(NSNotification *)note
{
  if ([note object] != output) return;
  NSData *data = [[note userInfo] objectForKey:NSFileHandleNotificationDataItem];
  if (![data length]) {
    [self stopHelper];
    state = [@{@"available":@NO} retain];
    [self render];
    [self setMessage:@"Bluetooth service is unavailable."];
    [setupStatus setStringValue:@"Bluetooth service is unavailable."];
    [setupContinue setEnabled:NO];
    [setupProgress stopAnimation:nil];
    [setupProgressText setStringValue:@""];
    return;
  }
  [buffer appendData:data];
  while ([buffer length]) {
    const void *start = [buffer bytes];
    const void *newline = memchr(start, '\n', [buffer length]);
    if (!newline) break;
    NSUInteger length = (const char *)newline - (const char *)start;
    NSDictionary *reply = [NSJSONSerialization JSONObjectWithData:[buffer subdataWithRange:NSMakeRange(0, length)] options:0 error:NULL];
    [buffer replaceBytesInRange:NSMakeRange(0, length + 1) withBytes:NULL length:0];
    if ([reply isKindOfClass:[NSDictionary class]]) [self handleReply:reply];
  }
  if (output) [self readMore];
  // Arm the next read before entering the assistant's modal run loop.
  if (setupRequested && state) {
    setupRequested = NO;
    [self setupDevice:nil];
  }
}

- (void)stopHelper
{
  setupRequested = NO;
  if (output) [[NSNotificationCenter defaultCenter] removeObserver:self name:NSFileHandleReadCompletionNotification object:output];
  @try { [input closeFile]; } @catch (NSException *exception) {}
  [input release]; input = nil;
  [output release]; output = nil;
  [task release]; task = nil;
  [buffer release]; buffer = nil;
  [state release]; state = nil;
  [busy release]; busy = nil;
  [removingFavorite release]; removingFavorite = nil;
  [self rebuildLists];
  [self render];
}

- (void)setPaneWindow:(NSWindow *)window
{
  if (!window) { [self stopHelper]; return; }
  if (task) return;
  NSString *helper = [[NSBundle bundleForClass:[self class]] pathForResource:@"bluetooth" ofType:@"py"];
  if (!helper) { [self setMessage:@"Bluetooth service is unavailable."]; return; }
  task = [[NSTask alloc] init];
  NSPipe *inPipe = [NSPipe pipe], *outPipe = [NSPipe pipe];
  [task setLaunchPath:@"/usr/bin/python3"];
  [task setArguments:@[@"-I", helper]];
  [task setStandardInput:inPipe];
  [task setStandardOutput:outPipe];
  input = [[inPipe fileHandleForWriting] retain];
  output = [[outPipe fileHandleForReading] retain];
  buffer = [[NSMutableData alloc] init];
  [[NSNotificationCenter defaultCenter] addObserver:self selector:@selector(receive:)
    name:NSFileHandleReadCompletionNotification object:output];
  @try { [task launch]; [self setMessage:@""]; [self readMore]; }
  @catch (NSException *exception) { [self stopHelper]; [self setMessage:@"Bluetooth service is unavailable."]; }
}

- (void)togglePower:(id)sender
{
  [self change:@"power" device:nil values:@{@"enabled":@([power state] == NSOnState)}];
}

- (void)toggleDiscoverable:(id)sender
{
  [self change:@"discoverable" device:nil values:@{@"enabled":@([discoverable state] == NSOnState)}];
}

- (void)connectDevice:(id)sender
{
  [self change:Flag([self selectedDevice], @"connected") ? @"disconnect" : @"connect" device:selectedPath values:nil];
}

- (void)removeDevice:(id)sender
{
  NSDictionary *device = [[[self selectedDevice] retain] autorelease];
  if (!device || busy) return;
  NSString *name = [device objectForKey:@"name"];
  if ([name length] > 32) {
    NSRange prefix = [name rangeOfComposedCharacterSequencesForRange:NSMakeRange(0, 32)];
    name = [[name substringWithRange:prefix] stringByAppendingString:@"…"];
  }
  NSString *warning = Flag(device, @"connected") &&
    [[device objectForKey:@"type"] hasPrefix:@"input-"] ?
    @"Disconnecting this device may leave you\nwithout a keyboard or mouse. Make sure\nanother input device is available." :
    @"This will disconnect the device and remove its pairing.";
  if (NSRunAlertPanel(@"Remove Bluetooth Device", @"Remove %@?\n\n%@", @"Cancel", @"Remove", nil, name, warning) != NSAlertAlternateReturn) return;
  [removingFavorite release];
  removingFavorite = [[self favoriteKey:device] copy];
  [self change:@"remove" device:[device objectForKey:@"path"] values:nil];
}

- (void)endModal:(NSButton *)sender { [NSApp stopModalWithCode:[sender tag]]; }

- (void)renameDevice:(id)sender
{
  NSDictionary *device = [[[self selectedDevice] retain] autorelease];
  if (!device || busy) return;
  NSPanel *panel = [[[NSPanel alloc] initWithContentRect:NSMakeRect(0, 0, 361, 115)
    styleMask:NSTitledWindowMask backing:NSBackingStoreBuffered defer:NO] autorelease];
  [panel setTitle:@"Rename Device"];
  NSView *content = [panel contentView];
  PrefsLabel(content, NSMakeRect(20, 81, 321, 20), @"Enter a new name for your device:", NSLeftTextAlignment);
  NSTextField *name = [[[NSTextField alloc] initWithFrame:NSMakeRect(20, 49, 321, 24)] autorelease];
  [name setStringValue:[device objectForKey:@"name"]];
  [content addSubview:name];
  NSButton *cancel = PrefsButton(content, NSMakeRect(173, 12, 84, 28), @"Cancel", self, @selector(endModal:));
  [cancel setTag:NSCancelButton]; [cancel setKeyEquivalent:@"\033"];
  NSButton *ok = PrefsButton(content, NSMakeRect(257, 12, 84, 28), @"OK", self, @selector(endModal:));
  [ok setTag:NSOKButton]; [ok setKeyEquivalent:@"\r"];
  [panel setInitialFirstResponder:name];
  [panel center];
  NSInteger result = [NSApp runModalForWindow:panel];
  [panel orderOut:nil];
  NSString *value = [[name stringValue] stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]];
  if (result == NSOKButton && [value length])
    [self change:@"rename" device:[device objectForKey:@"path"] values:@{@"name":value}];
}

- (void)toggleFavorite:(id)sender
{
  NSDictionary *device = [self selectedDevice];
  if (!device) return;
  NSString *key = [self favoriteKey:device];
  if ([favorites containsObject:key]) {
    if (!Flag(device, @"paired") && !Flag(device, @"connected") &&
        NSRunAlertPanel(@"Remove from Favorites", @"Remove this device from Favorites?", @"Cancel", @"Remove", nil) != NSAlertAlternateReturn) return;
    [favorites removeObject:key];
  } else [favorites addObject:key];
  [self saveFavorites];
  [self rebuildLists];
  [self render];
}

- (void)toggleInfo:(id)sender { moreInfo = !moreInfo; [self render]; }

- (void)showAdvanced:(id)sender
{
  NSPanel *panel = [[[NSPanel alloc] initWithContentRect:NSMakeRect(0, 0, 552, 278)
    styleMask:NSTitledWindowMask backing:NSBackingStoreBuffered defer:NO] autorelease];
  [panel setTitle:@"Bluetooth Advanced Options"];
  NSView *body = [panel contentView];
  NSButton *assistant = PrefsCheckbox(body, NSMakeRect(20, 238, 512, 21),
    @"Open Bluetooth Setup Assistant at startup when no input device is present", nil, NULL);
  [assistant setEnabled:NO];
  NSButton *wake = PrefsCheckbox(body, NSMakeRect(20, 199, 512, 21),
    @"Allow Bluetooth devices to wake this computer", nil, NULL);
  BOOL supported = NO, someAllowed = NO, allAllowed = YES;
  for (NSDictionary *device in devices) {
    id value = [device objectForKey:@"wake"];
    if (Flag(device, @"paired") && [value isKindOfClass:[NSNumber class]]) {
      supported = YES;
      someAllowed |= [value boolValue];
      allAllowed &= [value boolValue];
    }
  }
  [wake setEnabled:supported];
  NSInteger initialWake = supported && allAllowed ? NSOnState : someAllowed ? NSMixedState : NSOffState;
  [wake setState:initialWake];
  NSButton *audio = PrefsCheckbox(body, NSMakeRect(20, 160, 512, 21), @"Prompt for all incoming audio requests", nil, NULL);
  [audio setEnabled:NO];
  NSButton *pan = PrefsCheckbox(body, NSMakeRect(20, 121, 512, 21),
    @"Share my Internet connection with other Bluetooth devices", nil, NULL);
  [pan setEnabled:NO];
  NSTextField *note = PrefsLabel(body, NSMakeRect(20, 46, 512, 60),
    @"Wake control is available for supported paired devices. The other options require additional desktop or Bluetooth service support.", NSLeftTextAlignment);
  [[note cell] setWraps:YES];
  NSButton *cancel = PrefsButton(body, NSMakeRect(354, 12, 84, 28), @"Cancel", self, @selector(endModal:));
  [cancel setTag:NSCancelButton]; [cancel setKeyEquivalent:@"\033"];
  NSButton *ok = PrefsButton(body, NSMakeRect(448, 12, 84, 28), @"OK", self, @selector(endModal:));
  [ok setTag:NSOKButton]; [ok setKeyEquivalent:@"\r"];
  [panel center];
  NSInteger result = [NSApp runModalForWindow:panel];
  [panel orderOut:nil];
  if (result == NSOKButton && supported && [wake state] != initialWake)
    [self change:@"wake" device:nil values:@{@"enabled":@([wake state] == NSOnState)}];
}

- (void)setupSelectedDevice:(id)sender
{
  [discoveredPath release];
  discoveredPath = [selectedPath copy];
  [self setupDevice:sender];
}

- (void)setupDevice:(id)sender
{
  if (setupPanel || busy || !Flag(state, @"power")) return;
  setupStage = SetupDiscovering;
  setupPanel = [[NSPanel alloc] initWithContentRect:NSMakeRect(0, 0, 526, 401)
    styleMask:NSTitledWindowMask backing:NSBackingStoreBuffered defer:NO];
  [setupPanel setTitle:@"Bluetooth Setup Assistant"];
  NSView *body = [setupPanel contentView];
  NSTextField *heading = PrefsLabel(body, NSMakeRect(20, 357, 486, 25), @"Bluetooth Device Setup", NSLeftTextAlignment);
  [heading setFont:[NSFont boldSystemFontOfSize:16]];
  setupStatus = PrefsLabel(body, NSMakeRect(20, 277, 486, 70),
    @"Select the Bluetooth device you want to set up. Make sure the device is turned on and discoverable.", NSLeftTextAlignment);
  [[setupStatus cell] setWraps:YES];
  discoveryList = Table(body, NSMakeRect(20, 87, 486, 186), &discoveryTable, self);
  passcode = PrefsLabel(body, NSMakeRect(20, 161, 486, 70), @"", NSCenterTextAlignment);
  [passcode setFont:[NSFont boldSystemFontOfSize:30]];
  passcodeField = [[[NSTextField alloc] initWithFrame:NSMakeRect(183, 118, 160, 26)] autorelease];
  [body addSubview:passcodeField];
  [passcode setHidden:YES];
  [passcodeField setHidden:YES];
  setupCancel = PrefsButton(body, NSMakeRect(316, 20, 90, 30), @"Cancel", self, @selector(cancelSetup:));
  [setupCancel setKeyEquivalent:@"\033"];
  setupContinue = PrefsButton(body, NSMakeRect(416, 20, 90, 30), @"Continue", self, @selector(continueSetup:));
  [setupContinue setKeyEquivalent:@"\r"];
  [setupContinue setEnabled:NO];
  setupProgress = [[[NSProgressIndicator alloc] initWithFrame:NSMakeRect(20, 26, 18, 18)] autorelease];
  [setupProgress setStyle:NSProgressIndicatorSpinningStyle];
  [setupProgress setDisplayedWhenStopped:NO];
  [body addSubview:setupProgress];
  setupProgressText = PrefsLabel(body, NSMakeRect(45, 25, 255, 20), @"Searching for devices…", NSLeftTextAlignment);
  [setupProgress startAnimation:nil];
  updating = YES;
  [self selectPath:discoveredPath discovery:YES];
  updating = NO;
  [setupPanel center];
  if (![self request:@"scan" device:nil values:nil]) {
    [setupStatus setStringValue:@"Bluetooth discovery could not start."];
    [setupContinue setEnabled:NO];
    [setupProgress stopAnimation:nil];
    [setupProgressText setStringValue:@""];
  }
  [NSApp runModalForWindow:setupPanel];
  [setupProgress stopAnimation:nil];
  [setupPanel orderOut:nil];
  [setupPanel release]; setupPanel = nil;
  discoveryTable = nil; discoveryList = nil;
  setupStatus = nil; passcode = nil; passcodeField = nil;
  setupContinue = nil; setupCancel = nil;
  setupProgress = nil; setupProgressText = nil;
  [prompt release]; prompt = nil;
  [setupDeviceName release]; setupDeviceName = nil;
  [self request:@"stop" device:nil values:nil];
}

- (void)cancelSetup:(id)sender
{
  if (setupStage == SetupPairing) {
    [self request:@"cancel" device:nil values:nil];
    if (!busy) busy = [@"pair" copy];
    [self setMessage:@"Canceling pairing…"];
    [self render];
  }
  [NSApp stopModal];
}

- (void)continueSetup:(id)sender
{
  if (setupStage == SetupComplete) { [NSApp stopModal]; return; }
  if (setupStage == SetupDiscovering) {
    if (!discoveredPath) return;
    if (![self request:@"pair" device:discoveredPath values:nil]) return;
    setupStage = SetupPairing;
    [setupProgressText setStringValue:@"Pairing…"];
    [setupDeviceName release];
    setupDeviceName = [[[self deviceWithPath:discoveredPath inArray:discovered] objectForKey:@"name"] copy];
    [discoveryList setHidden:YES];
    [setupStatus setStringValue:[NSString stringWithFormat:@"Pairing with %@…", setupDeviceName]];
    [setupContinue setEnabled:NO];
    return;
  }
  if (!prompt) return;
  NSString *value = [passcodeField stringValue];
  if ([prompt isEqual:@"pin"] && (![value length] || [value length] > 16)) {
    [setupStatus setStringValue:@"Enter the device’s passcode (1–16 characters)."];
    return;
  }
  if ([prompt isEqual:@"passkey"] && (![value length] || [value length] > 6 ||
      [value rangeOfCharacterFromSet:[[NSCharacterSet characterSetWithCharactersInString:@"0123456789"] invertedSet]].location != NSNotFound)) {
    [setupStatus setStringValue:@"Enter the device’s numeric passkey (up to six digits)."];
    return;
  }
  if ([self send:@{@"action":@"answer", @"accept":@YES, @"value":value}]) {
    [passcodeField setStringValue:@""];
    [passcodeField setHidden:YES];
    [passcode setHidden:YES];
    [setupContinue setEnabled:NO];
    [setupStatus setStringValue:@"Completing pairing…"];
  }
}

- (void)showPrompt:(NSDictionary *)reply
{
  [prompt release]; prompt = [[reply objectForKey:@"prompt"] copy];
  BOOL entry = [prompt isEqual:@"pin"] || [prompt isEqual:@"passkey"];
  BOOL confirm = [prompt isEqual:@"confirm"];
  BOOL display = [prompt isEqual:@"display"];
  BOOL authorize = [prompt isEqual:@"authorize"];
  [passcode setStringValue:[reply objectForKey:@"code"] ?: @""];
  [passcode setHidden:!confirm && !display];
  [passcodeField setHidden:!entry];
  [setupContinue setTitle:confirm || authorize ? @"Pair" : @"Continue"];
  [setupContinue setEnabled:entry || confirm || authorize];
  [setupStatus setStringValue:entry ? @"Enter the passcode for your Bluetooth device." :
    confirm ? @"Make sure this passcode matches the one shown on your device, then click Pair." :
    display ? @"Enter this passcode on your Bluetooth device, then press Return on that device." :
    authorize ? @"Allow this Bluetooth device to pair with your computer?" : @"Pairing with your Bluetooth device…"];
  if (display && [reply objectForKey:@"entered"])
    [setupStatus setStringValue:[NSString stringWithFormat:@"Enter this passcode on your Bluetooth device, then press Return. (%@ of 6 digits entered)",
      [reply objectForKey:@"entered"]]];
  if (entry) [setupPanel makeFirstResponder:passcodeField];
}

- (void)handleReply:(NSDictionary *)reply
{
  NSDictionary *nextState = [reply objectForKey:@"state"];
  if (nextState) {
    [state release]; state = [nextState copy];
    [self rebuildLists];
    if ([state objectForKey:@"error"]) [self setMessage:[state objectForKey:@"error"]];
    [self render];
    if (setupPanel && setupStage == SetupDiscovering) {
      [setupContinue setEnabled:discoveredPath != nil && Flag(state, @"scanning")];
      if (!Flag(state, @"power")) {
        [setupStatus setStringValue:@"Bluetooth is no longer available. Turn it on before setting up a device."];
        [setupProgress stopAnimation:nil];
        [setupProgressText setStringValue:@""];
      }
    }
  }
  if ([reply objectForKey:@"prompt"] && setupPanel && setupStage == SetupPairing) [self showPrompt:reply];
  NSString *result = [reply objectForKey:@"result"], *error = [reply objectForKey:@"error"];
  if (!result) return;
  if ([result isEqual:busy]) {
    if ([result isEqual:@"remove"] && ![error length] && removingFavorite) {
      [favorites removeObject:removingFavorite];
      [self saveFavorites];
      [self rebuildLists];
    }
    [removingFavorite release]; removingFavorite = nil;
    BOOL canceledPair = [busy isEqual:@"pair"];
    [busy release]; busy = nil;
    [self setMessage:canceledPair ? @"" : error];
    [self render];
  }
  if (!setupPanel) return;
  if ([result isEqual:@"scan"]) {
    if ([error length]) {
      [setupStatus setStringValue:error];
      [setupProgress stopAnimation:nil];
      [setupProgressText setStringValue:@""];
    }
    [setupContinue setEnabled:![error length] && discoveredPath != nil];
  } else if ([result isEqual:@"pair"]) {
    [passcode setHidden:YES]; [passcodeField setHidden:YES];
    if ([error length]) {
      setupStage = SetupDiscovering;
      [setupProgress startAnimation:nil];
      [setupProgressText setStringValue:@"Searching for devices…"];
      [setupStatus setStringValue:error];
      [discoveryList setHidden:NO];
      [setupContinue setTitle:@"Continue"];
      [setupContinue setEnabled:NO];
      [self request:@"scan" device:nil values:nil];
    } else {
      setupStage = SetupComplete;
      [setupProgress stopAnimation:nil];
      [setupProgressText setStringValue:@""];
      [setupStatus setStringValue:[NSString stringWithFormat:@"%@ has been set up successfully.", setupDeviceName ?: @"Your Bluetooth device"]];
      [setupContinue setTitle:@"Done"];
      [setupContinue setEnabled:YES];
      [setupCancel setEnabled:NO];
    }
  }
}

- (void)dealloc
{
  [self stopHelper];
  [[NSNotificationCenter defaultCenter] removeObserver:self];
  [devicesTable setDataSource:nil]; [devicesTable setDelegate:nil];
  [devices release]; [discovered release]; [favorites release];
  [selectedPath release]; [discoveredPath release]; [icon release]; [pane release];
  [super dealloc];
}

@end
