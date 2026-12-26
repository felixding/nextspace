#import "PrefsControls.h"
#import <AppKit/AppKit.h>
#import "Preferences.h"

enum { PaneWidth = 667, PaneHeight = 420 };
enum { NoDialog, AddDialog, OptionsDialog, QueueDialog, PoolDialog };

static NSTextField *Field(NSView *view, NSRect frame, NSString *title, BOOL editable)
{
  NSTextField *field = [[[NSTextField alloc] initWithFrame:frame] autorelease];
  [field setStringValue:title ?: @""];
  [field setEditable:editable];
  [field setSelectable:editable];
  [field setBezeled:editable];
  [field setBordered:editable];
  [field setDrawsBackground:editable];
  [field setFont:[NSFont systemFontOfSize:12]];
  [view addSubview:field];
  return field;
}

static void Label(NSView *view, NSRect frame, NSString *title)
{
  [Field(view, frame, title, NO) setAlignment:NSRightTextAlignment];
}

static NSButton *Button(NSView *view, NSRect frame, NSString *title, id owner, SEL action)
{
  NSButton *button = PrefsButton(view, frame, title, owner, action);
  [button setFont:[NSFont systemFontOfSize:12]];
  return button;
}

static NSPopUpButton *Popup(NSView *view, NSRect frame, id owner, SEL action)
{
  NSPopUpButton *popup = [[[NSPopUpButton alloc] initWithFrame:frame pullsDown:NO] autorelease];
  [popup setFont:[NSFont systemFontOfSize:12]];
  [popup setTarget:owner];
  [popup setAction:action];
  [view addSubview:popup];
  return popup;
}

static void Item(NSPopUpButton *popup, NSString *title, id value)
{
  NSMenuItem *item = [[[NSMenuItem alloc] initWithTitle:title action:NULL keyEquivalent:@""] autorelease];
  [item setRepresentedObject:value];
  [[popup menu] addItem:item];
}

static void SelectItem(NSPopUpButton *popup, id value)
{
  for (NSMenuItem *item in [popup itemArray])
    if ([[item representedObject] isEqual:value]) {
      [popup selectItem:item];
      return;
    }
}

static id Choice(NSPopUpButton *popup) { return [[popup selectedItem] representedObject]; }

static NSView *ScrollingContent(NSView *view, NSRect frame)
{
  NSScrollView *scroll = [[[NSScrollView alloc] initWithFrame:frame] autorelease];
  [scroll setBorderType:NSBezelBorder];
  [scroll setHasVerticalScroller:NO];
  [scroll setHasHorizontalScroller:NO];
  [scroll setAutohidesScrollers:NO];
  [scroll setDrawsBackground:YES];
  [scroll setBackgroundColor:[NSColor textBackgroundColor]];
  NSView *content = [[[NSView alloc] initWithFrame:[[scroll contentView] bounds]] autorelease];
  [scroll setDocumentView:content];
  [view addSubview:scroll];
  return content;
}

static CGFloat LayoutScrollingContent(NSView *view, CGFloat height)
{
  NSScrollView *scroll = [view enclosingScrollView];
  [scroll setHasVerticalScroller:height > NSHeight([[scroll contentView] bounds])];
  height = MAX(height, NSHeight([[scroll contentView] bounds]));
  [view setFrameSize:NSMakeSize(NSWidth([[scroll contentView] bounds]), height)];
  [view scrollPoint:NSMakePoint(0, height - NSHeight([[scroll contentView] bounds]))];
  return height;
}

static NSString *const LastPrinterPreference = @"NEXTSPACEUseLastPrinter";

static BOOL UseLastPrinter(void)
{
  NSUserDefaults *defaults = [NSUserDefaults standardUserDefaults];
  [defaults synchronize];
  return [[[defaults persistentDomainForName:NSGlobalDomain] objectForKey:LastPrinterPreference] boolValue];
}

static void SetUseLastPrinter(BOOL value)
{
  NSUserDefaults *defaults = [NSUserDefaults standardUserDefaults];
  [defaults synchronize];
  NSMutableDictionary *domain = [NSMutableDictionary dictionaryWithDictionary:
    [defaults persistentDomainForName:NSGlobalDomain] ?: @{}];
  domain[LastPrinterPreference] = @(value);
  [defaults setPersistentDomain:domain forName:NSGlobalDomain];
  [defaults synchronize];
}

@interface PrinterTable : NSTableView
@end

@implementation PrinterTable
- (void)highlightSelectionInClipRect:(NSRect)rect
{
  NSColor *color = [NSColor selectedTextBackgroundColor];
  if ([color isEqual:[NSColor textBackgroundColor]])
    color = [[NSColor textBackgroundColor] blendedColorWithFraction:0.35 ofColor:[NSColor controlColor]];
  [color setFill];
  NSIndexSet *rows = [self selectedRowIndexes];
  for (NSUInteger row = [rows firstIndex]; row != NSNotFound; row = [rows indexGreaterThanIndex:row])
    NSRectFill(NSIntersectionRect(rect, [self rectOfRow:row]));
}
@end

@interface PrinterList : PrinterTable
@end

@implementation PrinterList
- (NSMenu *)menuForEvent:(NSEvent *)event
{
  NSInteger row = [self rowAtPoint:[self convertPoint:[event locationInWindow] fromView:nil]];
  if (row >= 0 && ![[self selectedRowIndexes] containsIndex:row])
    [self selectRowIndexes:[NSIndexSet indexSetWithIndex:row] byExtendingSelection:NO];
  return [super menuForEvent:event];
}

- (void)keyDown:(NSEvent *)event
{
  NSString *key = [event charactersIgnoringModifiers];
  if ([key length] && [self numberOfSelectedRows] &&
      ([key characterAtIndex:0] == NSDeleteCharacter || [key characterAtIndex:0] == NSDeleteFunctionKey)) {
    [NSApp sendAction:@selector(removePrinter:) to:[self target] from:self];
    return;
  }
  [super keyDown:event];
}
@end

@interface PrinterRowCell : NSTextFieldCell
@end

@implementation PrinterRowCell
- (void)drawInteriorWithFrame:(NSRect)frame inView:(NSView *)view
{
  NSString *value = [self stringValue];
  NSRange separator = [value rangeOfString:@"\n" options:NSBackwardsSearch];
  if (separator.location == NSNotFound) {
    [super drawInteriorWithFrame:frame inView:view];
    return;
  }
  NSMutableParagraphStyle *style = [[[NSMutableParagraphStyle alloc] init] autorelease];
  [style setLineBreakMode:NSLineBreakByTruncatingTail];
  NSColor *color = [self textColor] ?: [NSColor controlTextColor];
  CGFloat y = [view isFlipped] ? NSMinY(frame) + 2 : NSMaxY(frame) - 17;
  NSRect line = NSMakeRect(NSMinX(frame) + 4, y, NSWidth(frame) - 8, 15);
  NSDictionary *titleAttributes = @{NSFontAttributeName:[NSFont systemFontOfSize:12],
    NSForegroundColorAttributeName:color, NSParagraphStyleAttributeName:style};
  NSString *title = [value substringToIndex:separator.location];
  if ([title sizeWithAttributes:titleAttributes].width > NSWidth(line)) {
    for (NSUInteger length = [title length]; length > 0;) {
      length = [title rangeOfComposedCharacterSequenceAtIndex:length - 1].location;
      NSString *shortTitle = [[title substringToIndex:length] stringByAppendingString:@"…"];
      if ([shortTitle sizeWithAttributes:titleAttributes].width <= NSWidth(line)) {
        title = shortTitle;
        break;
      }
    }
  }
  [NSGraphicsContext saveGraphicsState];
  NSRectClip(frame);
  [title drawInRect:line withAttributes:titleAttributes];
  line.origin.y += [view isFlipped] ? 15 : -15;
  [[value substringFromIndex:NSMaxRange(separator)] drawInRect:line withAttributes:
    @{NSFontAttributeName:[NSFont systemFontOfSize:11], NSForegroundColorAttributeName:color,
      NSParagraphStyleAttributeName:style}];
  [NSGraphicsContext restoreGraphicsState];
}
@end

static NSTableView *Table(NSView *view, NSRect frame, id owner, NSArray *columns, NSArray *widths, BOOL header)
{
  NSScrollView *scroll = [[[NSScrollView alloc] initWithFrame:frame] autorelease];
  [scroll setBorderType:NSBezelBorder];
  [scroll setDrawsBackground:YES];
  [scroll setBackgroundColor:[NSColor textBackgroundColor]];
  [scroll setHasVerticalScroller:YES];
  [scroll setAutohidesScrollers:YES];
  NSTableView *table = [[[(header ? [PrinterTable class] : [PrinterList class]) alloc]
                         initWithFrame:[[scroll contentView] bounds]] autorelease];
  [table setBackgroundColor:[NSColor textBackgroundColor]];
  for (NSUInteger i = 0; i < [columns count]; i++) {
    NSString *name = [columns objectAtIndex:i];
    NSTableColumn *column = [[[NSTableColumn alloc] initWithIdentifier:name] autorelease];
    if (!header) [column setDataCell:[[[PrinterRowCell alloc] initTextCell:@""] autorelease]];
    [column setEditable:NO];
    [column setWidth:[[widths objectAtIndex:i] doubleValue]];
    [[column headerCell] setStringValue:name];
    [[column dataCell] setFont:[NSFont systemFontOfSize:12]];
    [[column dataCell] setLineBreakMode:NSLineBreakByTruncatingTail];
    [table addTableColumn:column];
  }
  if (!header) [table setHeaderView:nil];
  [table setCornerView:nil];
  [table setDelegate:owner];
  [table setDataSource:owner];
  [table setRowHeight:22];
  [table setColumnAutoresizingStyle:NSTableViewLastColumnOnlyAutoresizingStyle];
  [scroll setDocumentView:table];
  [table sizeLastColumnToFit];
  [view addSubview:scroll];
  return table;
}

@interface PrintersPrefs : NSObject <PrefsModule, NSTableViewDelegate, NSTableViewDataSource, NSTextFieldDelegate>
{
  NSView *pane, *details;
  NSWindow *paneWindow;
  NSImage *icon;
  NSTableView *list, *dialogTable;
  NSTextField *name, *location, *model, *status, *empty, *message, *sharingStatus;
  NSButton *add, *remove, *queue, *options, *share, *pool;
  NSPopUpButton *defaultPrinter, *defaultPaper;
  NSArray *printers, *devices, *jobs;
  NSDictionary *snapshot;
  NSTimer *timer;
  BOOL rendering, running, changing, printerPaused, statusFailed;
  NSDictionary *pending;

  NSPanel *dialog;
  NSInteger dialogKind;
  NSDictionary *dialogPrinter;
  NSTextField *dialogMessage, *editName, *editLocation, *address, *queuePath;
  NSPopUpButton *protocol, *driver;
  NSTabView *addTabs;
  NSButton *dialogAccept, *pause, *cancelJob, *holdJob;
  NSMutableDictionary *optionControls;
  NSArray *originalOptions;
  NSView *optionContent, *supplyContent;
}
@end

@implementation PrintersPrefs

- (NSString *)buttonCaption { return @"Printers"; }

- (NSImage *)buttonImage
{
  if (!icon) {
    NSString *path = [[NSBundle mainBundle] pathForResource:@"Printers" ofType:@"tiff" inDirectory:@"PaneIcons"];
    icon = [[NSImage alloc] initWithContentsOfFile:path];
  }
  return icon;
}

- (NSArray *)searchTargets
{
  return @[
    @{@"id":@"add", @"title":@"Add Printer", @"aliases":@[@"install printer", @"network printer", @"USB printer"]},
    @{@"id":@"default", @"title":@"Default Printer", @"aliases":@[@"default print queue"]},
    @{@"id":@"paper", @"title":@"Default Paper Size", @"aliases":@[@"A4", @"Letter"]},
    @{@"id":@"queue", @"title":@"Print Queue", @"aliases":@[@"print jobs", @"pause printing"]},
    @{@"id":@"share", @"title":@"Share Printer", @"aliases":@[@"printer sharing"]},
    @{@"id":@"options", @"title":@"Printer Options & Supplies", @"aliases":@[@"printer driver", @"ink", @"toner"]}
  ];
}

- (NSView *)revealSearchTarget:(NSString *)identifier
{
  if ([identifier isEqual:@"add"]) return add;
  if ([identifier isEqual:@"default"]) return defaultPrinter;
  if ([identifier isEqual:@"paper"]) return defaultPaper;
  if ([identifier isEqual:@"queue"]) return queue;
  if ([identifier isEqual:@"share"]) return share;
  return options;
}

- (NSDictionary *)printerAtRow:(NSInteger)row
{
  return row >= 0 && row < (NSInteger)[printers count] ? [printers objectAtIndex:row] : nil;
}

- (NSDictionary *)selectedPrinter
{
  return [list numberOfSelectedRows] == 1 ? [self printerAtRow:[list selectedRow]] : nil;
}

- (NSArray *)selectedIDs
{
  NSMutableArray *items = [NSMutableArray array];
  NSIndexSet *rows = [list selectedRowIndexes];
  for (NSUInteger row = [rows firstIndex]; row != NSNotFound; row = [rows indexGreaterThanIndex:row]) {
    NSDictionary *printer = [self printerAtRow:row];
    if (printer) [items addObject:printer[@"id"]];
  }
  return items;
}

- (NSView *)view
{
  if (pane) return pane;
  pane = [[NSView alloc] initWithFrame:NSMakeRect(0, 0, PaneWidth, PaneHeight)];
  Field(pane, NSMakeRect(20, 387, 198, 19), @"Printers", NO);
  list = Table(pane, NSMakeRect(20, 101, 198, 283), self, @[@"Printer"], @[@190], NO);
  [list setRowHeight:32];
  [list setAllowsMultipleSelection:YES];
  [list setTarget:self];
  [list setDoubleAction:@selector(openQueue:)];
  NSMenu *menu = [[[NSMenu alloc] initWithTitle:@"Printers"] autorelease];
  for (NSArray *item in @[@[@"Set Default Printer", NSStringFromSelector(@selector(makeDefault:))],
                           @[@"Create Printer Pool…", NSStringFromSelector(@selector(createPool:))],
                           @[@"Reset Printing System…", NSStringFromSelector(@selector(reset:))]]) {
    id<NSMenuItem> entry = [menu addItemWithTitle:item[0] action:NSSelectorFromString(item[1]) keyEquivalent:@""];
    [entry setTarget:self];
  }
  [list setMenu:menu];
  add = Button(pane, NSMakeRect(20, 77, 26, 24), @"+", self, @selector(addPrinter:));
  remove = Button(pane, NSMakeRect(46, 77, 26, 24), @"−", self, @selector(removePrinter:));
  [add setToolTip:@"Add a printer"];
  [remove setToolTip:@"Remove selected printers"];

  details = [[[NSView alloc] initWithFrame:NSMakeRect(236, 101, 411, 283)] autorelease];
  [pane addSubview:details];
  NSImageView *image = [[[NSImageView alloc] initWithFrame:NSMakeRect(12, 177, 96, 96)] autorelease];
  [image setImage:[self buttonImage]];
  [image setImageScaling:NSImageScaleProportionallyUpOrDown];
  [details addSubview:image];
  name = Field(details, NSMakeRect(130, 249, 275, 24), @"", NO);
  [name setFont:[NSFont boldSystemFontOfSize:14]];
  queue = Button(details, NSMakeRect(130, 214, 184, 27), @"Open Print Queue…", self, @selector(openQueue:));
  options = Button(details, NSMakeRect(130, 182, 184, 27), @"Options & Supplies…", self, @selector(openOptions:));
  Label(details, NSMakeRect(8, 150, 114, 20), @"Location:");
  location = Field(details, NSMakeRect(130, 150, 275, 20), @"", NO);
  Label(details, NSMakeRect(8, 128, 114, 20), @"Kind:");
  model = Field(details, NSMakeRect(130, 110, 275, 38), @"", NO);
  [[model cell] setWraps:YES];
  Label(details, NSMakeRect(8, 88, 114, 20), @"Status:");
  status = Field(details, NSMakeRect(130, 88, 275, 20), @"", NO);
  share = Button(details, NSMakeRect(8, 37, 364, 22), @"Share this printer on the network", self, @selector(changeShare:));
  [share setButtonType:NSSwitchButton];
  sharingStatus = Field(details, NSMakeRect(12, 12, 360, 20), @"", NO);
  [sharingStatus setFont:[NSFont systemFontOfSize:11]];

  empty = Field(pane, NSMakeRect(236, 240, 411, 42), @"No printer selected", NO);
  [empty setAlignment:NSCenterTextAlignment];
  [[empty cell] setWraps:YES];
  pool = Button(pane, NSMakeRect(352, 196, 178, 27), @"Create Printer Pool…", self, @selector(createPool:));
  message = Field(pane, NSMakeRect(236, 77, 411, 25), @"", NO);
  [[message cell] setWraps:YES];
  [message setSelectable:YES];

  Label(pane, NSMakeRect(181, 48, 116, 21), @"Default printer:");
  defaultPrinter = Popup(pane, NSMakeRect(305, 46, 273, 25), self, @selector(changeDefault:));
  Label(pane, NSMakeRect(181, 18, 116, 21), @"Default paper size:");
  defaultPaper = Popup(pane, NSMakeRect(305, 16, 273, 25), self, @selector(changePaper:));
  [self render];
  return pane;
}

- (NSInteger)numberOfRowsInTableView:(NSTableView *)table
{
  if (table == list) return [printers count];
  return dialogKind == QueueDialog ? [jobs count] : [devices count];
}

- (id)tableView:(NSTableView *)table objectValueForTableColumn:(NSTableColumn *)column row:(NSInteger)row
{
  if (table == list) {
    NSDictionary *printer = [self printerAtRow:row];
    NSString *state = printer[@"status"];
    if ([printer[@"default"] boolValue]) state = [state stringByAppendingString:@" • Default"];
    return [NSString stringWithFormat:@"%@\n%@", printer[@"name"], state];
  }
  if (dialogKind == QueueDialog) {
    NSDictionary *job = [jobs objectAtIndex:row];
    if ([[column identifier] isEqual:@"Document"]) return job[@"name"];
    if ([[column identifier] isEqual:@"User"]) return job[@"user"];
    return job[@"status"];
  }
  NSDictionary *device = [devices objectAtIndex:row];
  return [[column identifier] isEqual:@"Name"] ? device[@"name"] : device[@"model"];
}

- (void)tableView:(NSTableView *)table willDisplayCell:(id)cell forTableColumn:(NSTableColumn *)column row:(NSInteger)row
{
  BOOL selected = [table isRowSelected:row];
  NSColor *background = [NSColor selectedTextBackgroundColor];
  [cell setTextColor:selected && ![background isEqual:[NSColor textBackgroundColor]] ?
    [NSColor selectedTextColor] : [NSColor textColor]];
  if (table == list) {
    [cell setWraps:YES];
    [cell setScrollable:NO];
  }
}

- (void)tableViewSelectionDidChange:(NSNotification *)notification
{
  if (rendering) return;
  if ([notification object] == list) [self render];
  else if (dialogKind == AddDialog) [self selectDevice];
  else if (dialogKind == QueueDialog) [self renderJobs];
}

- (void)render
{
  if (!pane || rendering) return;
  rendering = YES;
  NSDictionary *printer = [self selectedPrinter];
  BOOL available = snapshot != nil && !changing;
  NSInteger count = [list numberOfSelectedRows];
  [details setHidden:printer == nil];
  [empty setHidden:printer != nil];
  [empty setStringValue:count > 1 ? @"Multiple printers selected" :
    ([printers count] ? @"No printer selected" : @"No printers are installed.\nClick + to add a printer.")];
  BOOL canPool = count > 1;
  for (NSUInteger row = [[list selectedRowIndexes] firstIndex]; row != NSNotFound;
       row = [[list selectedRowIndexes] indexGreaterThanIndex:row])
    if ([[self printerAtRow:row][@"class"] boolValue]) canPool = NO;
  [pool setHidden:!canPool];
  [pool setEnabled:available];
  [name setStringValue:printer[@"name"] ?: @""];
  [name setToolTip:printer[@"name"]];
  [model setStringValue:printer[@"model"] ?: @""];
  [model setToolTip:printer[@"model"]];
  [location setStringValue:printer[@"location"] ?: @""];
  [status setStringValue:printer[@"status"] ?: @""];
  BOOL shareOn = [snapshot[@"sharing"] boolValue];
  [share setState:shareOn && [printer[@"shared"] boolValue] ? NSOnState : NSOffState];
  [share setToolTip:shareOn ? nil : @"Network printer sharing is turned off."];
  [sharingStatus setStringValue:shareOn ? @"" : @"Printer sharing is turned off."];
  [share setEnabled:available && printer != nil];
  [queue setEnabled:available && printer != nil];
  [options setEnabled:available && printer != nil];
  [add setEnabled:available];
  [remove setEnabled:available && count > 0];
  [defaultPrinter setEnabled:available && [printers count] > 0];
  [defaultPaper setEnabled:available && [snapshot[@"papers"] count] > 0];
  rendering = NO;
}

- (void)renderSnapshot:(NSDictionary *)value selected:(NSString *)selected
{
  if ([snapshot isEqual:value] && !selected) {
    SelectItem(defaultPrinter, UseLastPrinter() ? @"#last" : snapshot[@"default"]);
    SelectItem(defaultPaper, snapshot[@"paper"]);
    return;
  }
  NSArray *previous = [[self selectedIDs] retain];
  [snapshot release];
  snapshot = [value copy];
  [printers release];
  printers = [snapshot[@"printers"] copy];
  rendering = YES;
  [list reloadData];
  NSMutableIndexSet *rows = [NSMutableIndexSet indexSet];
  for (NSUInteger i = 0; i < [printers count]; i++) {
    NSString *ident = printers[i][@"id"];
    if (selected ? [ident isEqual:selected] : [previous containsObject:ident]) [rows addIndex:i];
  }
  if (![rows count] && [printers count]) [rows addIndex:0];
  [list selectRowIndexes:rows byExtendingSelection:NO];
  if (selected && [rows count]) [list scrollRowToVisible:[rows firstIndex]];
  [previous release];
  [defaultPrinter removeAllItems];
  Item(defaultPrinter, @"Last Printer Used", @"#last");
  for (NSDictionary *printer in printers) Item(defaultPrinter, printer[@"name"], printer[@"id"]);
  if (![printers count] || ![snapshot[@"default"] length])
    Item(defaultPrinter, @"No default printer", @"");
  SelectItem(defaultPrinter, UseLastPrinter() ? @"#last" : snapshot[@"default"]);
  [defaultPaper removeAllItems];
  for (NSDictionary *paper in snapshot[@"papers"]) Item(defaultPaper, paper[@"title"], paper[@"id"]);
  if (![snapshot[@"papers"] count]) Item(defaultPaper, @"—", @"");
  SelectItem(defaultPaper, snapshot[@"paper"]);
  rendering = NO;
}

- (void)request:(NSString *)action values:(NSDictionary *)values change:(BOOL)change
{
  // There is only one CUPS request at a time. A user's click can queue behind
  // a passive refresh, so a poll never swallows the first click.
  NSDictionary *work = @{@"action":action, @"values":values ?: @{}, @"change":@(change)};
  if (running) {
    if (![action isEqual:@"status"] && (![action isEqual:@"queue"] || (!pending && !jobs))) {
      [pending release];
      pending = [work retain];
      if (change) changing = YES;
      [self render];
      [self renderJobs];
      if (change) [dialogAccept setEnabled:NO];
    }
    return;
  }
  running = YES;
  if (change) {
    changing = YES;
    [message setStringValue:@"Updating…"];
    if (dialog) [dialogMessage setStringValue:@"Updating…"];
  }
  [self render];
  [self renderJobs];
  [dialogAccept setEnabled:!changing && (dialogKind != OptionsDialog || originalOptions != nil)];
  [NSThread detachNewThreadSelector:@selector(runRequest:) toTarget:self withObject:work];
}

- (void)runRequest:(NSDictionary *)work
{
  NSAutoreleasePool *autorelease = [NSAutoreleasePool new];
  NSDictionary *result = nil;
  @try {
    NSString *script = [[NSBundle bundleForClass:[self class]] pathForResource:@"printers" ofType:@"py"];
    NSTask *task = [[[NSTask alloc] init] autorelease];
    NSPipe *input = [NSPipe pipe], *output = [NSPipe pipe];
    [task setLaunchPath:@"/usr/bin/python3"];
    [task setArguments:@[@"-I", script, work[@"action"]]];
    [task setStandardInput:input];
    [task setStandardOutput:output];
    [task setStandardError:[NSFileHandle fileHandleWithNullDevice]];
    [task launch];
    [[input fileHandleForWriting] writeData:[NSJSONSerialization dataWithJSONObject:work[@"values"] options:0 error:NULL]];
    [[input fileHandleForWriting] closeFile];
    NSData *data = [[output fileHandleForReading] readDataToEndOfFile];
    [task waitUntilExit];
    if ([task terminationStatus] == 0) {
      id value = [NSJSONSerialization JSONObjectWithData:data options:0 error:NULL];
      if ([value isKindOfClass:[NSDictionary class]]) result = value;
    }
  } @catch (NSException *ex) {
    NSLog(@"Printers helper: %@", ex);
  }
  NSDictionary *reply = @{@"work":work, @"result":result ?: @{@"error":@"Printing service is unavailable."}};
  [self performSelectorOnMainThread:@selector(finishRequest:) withObject:reply waitUntilDone:NO
                              modes:@[NSDefaultRunLoopMode, NSModalPanelRunLoopMode, NSEventTrackingRunLoopMode]];
  [autorelease drain];
}

- (void)finishRequest:(NSDictionary *)reply
{
  NSDictionary *work = reply[@"work"], *result = reply[@"result"];
  NSString *action = work[@"action"], *error = result[@"error"];
  BOOL changed = [work[@"change"] boolValue];
  running = changing = NO;
  if ([action isEqual:@"status"]) {
    if (!error) {
      [self renderSnapshot:result selected:work[@"values"][@"selected"]];
      if (statusFailed || [[message stringValue] isEqual:@"Reading printers…"])
        [message setStringValue:@""];
      statusFailed = NO;
    } else {
      [snapshot release]; snapshot = nil;
      statusFailed = YES;
      [message setStringValue:error];
    }
  } else if ([action isEqual:@"discover"] && dialogKind == AddDialog) {
    if (error) [dialogMessage setStringValue:error];
    else [self loadDiscovery:result];
  } else if ([action isEqual:@"details"] && dialogKind == OptionsDialog &&
             [work[@"values"][@"id"] isEqual:dialogPrinter[@"id"]]) {
    if (error) [dialogMessage setStringValue:error];
    else [self loadOptions:result];
  } else if ([action isEqual:@"queue"] && dialogKind == QueueDialog &&
             [work[@"values"][@"id"] isEqual:dialogPrinter[@"id"]]) {
    if (error) [dialogMessage setStringValue:error];
    else [self loadJobs:result];
  } else if (changed) {
    [message setStringValue:error ?: @""];
    [message setToolTip:error];
    if (dialog) [dialogMessage setStringValue:error ?: @""];
    if ([result[@"needsSharing"] boolValue] && paneWindow) {
      if (NSRunAlertPanel(@"Printer sharing is off",
          @"Turn on printer sharing to make shared printers available on the local network.",
          @"Turn On", @"Cancel", nil) == NSAlertDefaultReturn) {
        NSMutableDictionary *values = [NSMutableDictionary dictionaryWithDictionary:work[@"values"]];
        values[@"enableSharing"] = @YES;
        [self request:@"share" values:values change:YES];
        return;
      }
    }
    if (!error && [action isEqual:@"default"]) SetUseLastPrinter(NO);
    if (!error && [action isEqual:@"last"]) SetUseLastPrinter(YES);
    if (!error && ([action isEqual:@"add"] || [action isEqual:@"pool"] || [action isEqual:@"options"]))
      [self closeDialog:nil];
  }
  [self render];
  [self renderJobs];
  [dialogAccept setEnabled:!changing && (dialogKind != OptionsDialog || originalOptions != nil)];
  NSDictionary *next = [pending autorelease];
  pending = nil;
  if (next) [self request:next[@"action"] values:next[@"values"] change:[next[@"change"] boolValue]];
  else if (changed) {
    if (dialogKind == QueueDialog) [self refresh:nil];
    else [self request:@"status" values:result[@"selected"] ? @{@"selected":result[@"selected"]} : nil change:NO];
  }
}

- (void)refresh:(NSTimer *)sender
{
  if (dialogKind == QueueDialog && dialogPrinter)
    [self request:@"queue" values:@{@"id":dialogPrinter[@"id"]} change:NO];
  else if (!dialog)
    [self request:@"status" values:nil change:NO];
}

- (void)setPaneWindow:(NSWindow *)window
{
  if (window == paneWindow) return;
  [timer invalidate];
  timer = nil;
  paneWindow = window;
  if (window) {
    [message setStringValue:@"Reading printers…"];
    [self refresh:nil];
    timer = [NSTimer scheduledTimerWithTimeInterval:3 target:self selector:@selector(refresh:) userInfo:nil repeats:YES];
    [[NSRunLoop mainRunLoop] addTimer:timer forMode:NSModalPanelRunLoopMode];
  }
}

- (BOOL)shouldUnselect { return !dialog && !changing; }

- (BOOL)validateMenuItem:(NSMenuItem *)item
{
  if (changing || !snapshot) return NO;
  if ([item action] == @selector(createPool:)) return ![pool isHidden];
  if ([item action] == @selector(makeDefault:)) return [self selectedPrinter] != nil;
  return [printers count] > 0;
}

- (void)makeDefault:(id)sender
{
  NSDictionary *printer = [self selectedPrinter];
  if (printer) [self request:@"default" values:@{@"id":printer[@"id"]} change:YES];
}

- (void)changeDefault:(id)sender
{
  NSString *value = Choice(defaultPrinter);
  if ([value isEqual:@"#last"]) {
    if (!UseLastPrinter()) [self request:@"last" values:nil change:YES];
    return;
  }
  if ([value length] && (UseLastPrinter() || ![value isEqual:snapshot[@"default"]]))
    [self request:@"default" values:@{@"id":value} change:YES];
}

- (void)changePaper:(id)sender
{
  NSString *value = Choice(defaultPaper), *ident = snapshot[@"default"];
  if ([ident length] && [value length] && ![value isEqual:snapshot[@"paper"]])
    [self request:@"paper" values:@{@"id":ident, @"value":value, @"option":snapshot[@"paperOption"]} change:YES];
}

- (void)changeShare:(id)sender
{
  NSDictionary *printer = [self selectedPrinter];
  if (printer) [self request:@"share" values:@{@"id":printer[@"id"], @"value":@([share state] == NSOnState)} change:YES];
}

- (void)removePrinter:(id)sender
{
  if (changing || !snapshot) return;
  NSArray *selected = [self selectedIDs];
  if (![selected count]) return;
  NSString *title = [selected count] == 1 ? [NSString stringWithFormat:@"Remove “%@”?", [self selectedPrinter][@"name"]] : @"Remove selected printers?";
  if (NSRunAlertPanel(title, @"Pending print jobs for these printers will also be removed.",
                     @"Remove", @"Cancel", nil) == NSAlertDefaultReturn)
    [self request:@"remove" values:@{@"names":selected} change:YES];
}

- (void)reset:(id)sender
{
  if (changing || !snapshot) return;
  if (NSRunAlertPanel(@"Reset printing system?", @"All installed print queues and their pending jobs will be deleted.",
                     @"Reset", @"Cancel", nil) == NSAlertDefaultReturn)
    [self request:@"reset" values:nil change:YES];
}

- (NSView *)newDialog:(NSInteger)kind title:(NSString *)title size:(NSSize)size
{
  dialogKind = kind;
  dialog = [[NSPanel alloc] initWithContentRect:NSMakeRect(0, 0, size.width, size.height)
                                    styleMask:NSTitledWindowMask backing:NSBackingStoreBuffered defer:NO];
  [dialog setReleasedWhenClosed:NO];
  [dialog setTitle:title];
  [dialog setFloatingPanel:YES];
  [dialog setWorksWhenModal:YES];
  NSView *view = [dialog contentView];
  dialogMessage = Field(view, NSMakeRect(16, 40, size.width - 32, 31), @"", NO);
  [[dialogMessage cell] setWraps:YES];
  [dialogMessage setSelectable:YES];
  NSButton *dismiss = Button(view, NSMakeRect(size.width - 208, 9, 90, 27),
                           kind == QueueDialog ? @"Close" : @"Cancel", self, @selector(closeDialog:));
  [dismiss setKeyEquivalent:@"\033"];
  if (kind != QueueDialog) {
    dialogAccept = Button(view, NSMakeRect(size.width - 110, 9, 94, 27),
                         kind == OptionsDialog ? @"OK" : (kind == PoolDialog ? @"Create" : @"Add"),
                         self, @selector(acceptDialog:));
    [dialogAccept setKeyEquivalent:@"\r"];
    [dialog setDefaultButtonCell:[dialogAccept cell]];
  }
  return view;
}

- (void)showDialog
{
  [dialog center];
  [dialog makeKeyAndOrderFront:nil];
  [NSApp runModalForWindow:dialog];
  [dialog orderOut:nil];
  [dialog release];
  dialog = nil;
  dialogKind = NoDialog;
  dialogMessage = editName = editLocation = address = queuePath = nil;
  protocol = driver = nil;
  addTabs = nil;
  dialogAccept = pause = holdJob = cancelJob = nil;
  dialogTable = nil;
  optionContent = supplyContent = nil;
  [dialogPrinter release]; dialogPrinter = nil;
  [originalOptions release]; originalOptions = nil;
  [optionControls release]; optionControls = nil;
  [devices release]; devices = nil;
  [jobs release]; jobs = nil;
  [self refresh:nil];
}

- (void)closeDialog:(id)sender
{
  if (changing) return;
  [NSApp stopModalWithCode:NSCancelButton];
  // An asynchronous CUPS reply can finish while GNUstep is waiting for input.
  // Wake the modal event loop so the completed panel disappears immediately.
  [NSApp postEvent:[NSEvent otherEventWithType:NSApplicationDefined location:NSZeroPoint
    modifierFlags:0 timestamp:0 windowNumber:0 context:nil subtype:0 data1:0 data2:0] atStart:YES];
}

- (void)addPrinter:(id)sender
{
  if (dialog || changing) return;
  NSView *view = [self newDialog:AddDialog title:@"Add Printer" size:NSMakeSize(540, 390)];
  addTabs = [[[NSTabView alloc] initWithFrame:NSMakeRect(16, 176, 508, 198)] autorelease];
  [view addSubview:addTabs];
  NSView *browser = PrefsTab(addTabs, @"Discovered Printers");
  dialogTable = Table(browser, NSInsetRect([browser bounds], 4, 4), self, @[@"Name", @"Kind"], @[@245, @235], YES);

  NSView *network = PrefsTab(addTabs, @"Network Address");
  CGFloat width = NSWidth([network bounds]) - 116;
  Label(network, NSMakeRect(4, 123, 92, 20), @"Protocol:");
  protocol = Popup(network, NSMakeRect(104, 120, width, 25), self, @selector(protocolChanged:));
  Item(protocol, @"Internet Printing Protocol (IPP)", @"ipp");
  Item(protocol, @"Secure IPP", @"ipps");
  Item(protocol, @"HP Jetdirect – Socket", @"socket");
  Item(protocol, @"Line Printer Daemon (LPD)", @"lpd");
  Item(protocol, @"Windows (SMB)", @"smb");
  Item(protocol, @"Device URI", @"");
  SelectItem(protocol, @"ipp");
  Label(network, NSMakeRect(4, 89, 92, 20), @"Address:");
  address = Field(network, NSMakeRect(104, 86, width, 25), @"", YES);
  [address setDelegate:self];
  Label(network, NSMakeRect(4, 55, 92, 20), @"Queue:");
  queuePath = Field(network, NSMakeRect(104, 52, width, 25), @"", YES);
  [queuePath setToolTip:@"Optional queue name or path"];
  Label(view, NSMakeRect(16, 137, 96, 20), @"Name:");
  editName = Field(view, NSMakeRect(120, 135, 404, 25), @"", YES);
  Label(view, NSMakeRect(16, 108, 96, 20), @"Location:");
  editLocation = Field(view, NSMakeRect(120, 106, 404, 25), @"", YES);
  Label(view, NSMakeRect(16, 79, 96, 20), @"Print using:");
  driver = Popup(view, NSMakeRect(120, 76, 404, 25), nil, NULL);
  Item(driver, @"AirPrint / IPP Everywhere", @"everywhere");
  SelectItem(driver, @"everywhere");
  [addTabs setDelegate:self];
  [dialogMessage setStringValue:@"Looking for available printers…"];
  [self request:@"discover" values:nil change:NO];
  [dialog setInitialFirstResponder:dialogTable];
  [self showDialog];
}

- (void)loadDiscovery:(NSDictionary *)value
{
  [devices release];
  devices = [value[@"devices"] copy];
  [dialogTable reloadData];
  id current = Choice(driver);
  [driver removeAllItems];
  Item(driver, @"AirPrint / IPP Everywhere", @"everywhere");
  for (NSDictionary *item in value[@"drivers"]) Item(driver, item[@"name"], item[@"id"]);
  SelectItem(driver, current ?: @"everywhere");
  [self chooseGenericDriverIfNeeded];
  [dialogMessage setStringValue:[value[@"discoveryError"] length] ? @"Discovery unavailable. Enter a printer address manually." :
    ([devices count] ? @"Select a printer or enter its address." : @"No printers were discovered. Enter an address to add one.")];
}

- (void)protocolChanged:(id)sender
{
  NSString *scheme = Choice(protocol);
  [queuePath setEnabled:[@[@"ipp", @"ipps", @"lpd"] containsObject:scheme]];
  [self chooseGenericDriverIfNeeded];
}

- (BOOL)browsingPrinters
{
  return [[[addTabs selectedTabViewItem] identifier] isEqual:@"Discovered Printers"];
}

- (void)tabView:(NSTabView *)tabView didSelectTabViewItem:(NSTabViewItem *)item
{
  [editName setStringValue:@""];
  [editLocation setStringValue:@""];
  SelectItem(driver, @"everywhere");
  if ([self browsingPrinters]) [self selectDevice];
  else [self chooseGenericDriverIfNeeded];
  [dialog makeFirstResponder:[self browsingPrinters] ? (NSView *)dialogTable : address];
}

- (void)chooseGenericDriverIfNeeded
{
  NSString *scheme = nil;
  if ([self browsingPrinters]) {
    NSInteger row = [dialogTable selectedRow];
    if (row >= 0 && row < (NSInteger)[devices count])
      scheme = [[devices[row][@"uri"] componentsSeparatedByString:@":"] firstObject];
  } else {
    scheme = Choice(protocol);
    if (![scheme length]) scheme = [[[address stringValue] componentsSeparatedByString:@":"] firstObject];
  }
  if (![scheme length] || ![Choice(driver) isEqual:@"everywhere"] ||
      [@[@"", @"ipp", @"ipps", @"dnssd"] containsObject:scheme]) return;
  for (NSMenuItem *item in [driver itemArray])
    if ([[item title] rangeOfString:@"Generic PostScript" options:NSCaseInsensitiveSearch].location != NSNotFound) {
      [driver selectItem:item];
      return;
    }
}

- (void)controlTextDidEndEditing:(NSNotification *)notification
{
  if ([notification object] != address || [[editName stringValue] length]) return;
  NSString *host = [[address stringValue] stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]];
  if ([host containsString:@"://"]) host = [[NSURL URLWithString:host] host] ?: host;
  else host = [[host componentsSeparatedByString:@"/"] firstObject];
  if ([host length]) [editName setStringValue:host];
}

- (void)selectDevice
{
  NSInteger row = [dialogTable selectedRow];
  if (![self browsingPrinters] || row < 0 || row >= (NSInteger)[devices count]) return;
  NSDictionary *device = devices[row];
  [editName setStringValue:device[@"name"]];
  [editLocation setStringValue:device[@"location"]];
  SelectItem(driver, @"everywhere");
  for (NSMenuItem *item in [driver itemArray])
    if ([[item title] caseInsensitiveCompare:device[@"model"]] == NSOrderedSame) {
      [driver selectItem:item];
      break;
    }
  [self chooseGenericDriverIfNeeded];
}

- (void)createPool:(id)sender
{
  if (dialog || changing || [pool isHidden]) return;
  NSView *view = [self newDialog:PoolDialog title:@"Create Printer Pool" size:NSMakeSize(386, 132)];
  Field(view, NSMakeRect(16, 90, 90, 20), @"Pool name:", NO);
  editName = Field(view, NSMakeRect(106, 88, 264, 25), @"Printer Pool", YES);
  [dialog setInitialFirstResponder:editName];
  [self showDialog];
}

- (void)acceptDialog:(id)sender
{
  if (changing) return;
  [dialog makeFirstResponder:nil];
  NSString *title = [[editName stringValue] stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]];
  if (![title length]) {
    [dialogMessage setStringValue:@"Enter a printer name."];
    [dialog makeFirstResponder:editName];
    return;
  }
  if (dialogKind == PoolDialog) {
    [self request:@"pool" values:@{@"name":title, @"members":[self selectedIDs]} change:YES];
  } else if (dialogKind == AddDialog) {
    BOOL discovery = [self browsingPrinters];
    NSInteger row = [dialogTable selectedRow];
    if (discovery && (row < 0 || row >= (NSInteger)[devices count])) {
      [dialogMessage setStringValue:@"Select a printer or open Network Address."];
      return;
    }
    NSString *uri = discovery ? devices[row][@"uri"] :
      [[address stringValue] stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]];
    NSString *scheme = discovery ? @"" : Choice(protocol);
    if (![uri length]) {
      [dialogMessage setStringValue:@"Enter the printer’s address."];
      [dialog makeFirstResponder:address];
      return;
    }
    if ([scheme length] && [uri rangeOfString:@"://"].location == NSNotFound)
      uri = [NSString stringWithFormat:@"%@://%@", scheme, uri];
    if (!discovery && [queuePath isEnabled] && [uri rangeOfString:@"://"].location != NSNotFound) {
      NSRange separator = [uri rangeOfString:@"://"];
      NSUInteger hostStart = NSMaxRange(separator);
      NSRange slash = [uri rangeOfString:@"/" options:0 range:NSMakeRange(hostStart, [uri length] - hostStart)];
      NSString *path = [[queuePath stringValue] stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]];
      if ([path length] || slash.location == NSNotFound) {
        if (![path length] && ![scheme isEqual:@"lpd"]) path = @"ipp/print";
        if ([path length]) {
          if (![path hasPrefix:@"/"]) path = [@"/" stringByAppendingString:path];
          if (slash.location != NSNotFound) uri = [uri substringToIndex:slash.location];
          uri = [uri stringByAppendingString:path];
        }
      }
    }
    [self request:@"add" values:@{@"name":title, @"location":[editLocation stringValue],
                                  @"uri":uri, @"driver":Choice(driver)} change:YES];
  } else if (dialogKind == OptionsDialog) {
    NSMutableDictionary *updates = [NSMutableDictionary dictionary];
    for (NSDictionary *option in originalOptions) {
      id value = Choice(optionControls[option[@"id"]]);
      if (value && ![value isEqual:option[@"value"]]) updates[option[@"id"]] = value;
    }
    [self request:@"options" values:@{@"id":dialogPrinter[@"id"], @"name":title,
      @"oldName":dialogPrinter[@"name"], @"location":[editLocation stringValue],
      @"oldLocation":dialogPrinter[@"location"], @"options":updates,
      @"driver":Choice(driver) ?: @"", @"uri":dialogPrinter[@"uri"] ?: @""} change:YES];
  }
}

- (void)openOptions:(id)sender
{
  NSDictionary *printer = [self selectedPrinter];
  if (dialog || changing || !printer) return;
  dialogPrinter = [printer copy];
  NSView *view = [self newDialog:OptionsDialog title:@"Options & Supplies" size:NSMakeSize(530, 350)];
  NSTabView *tabs = [[[NSTabView alloc] initWithFrame:NSMakeRect(16, 74, 498, 260)] autorelease];
  [view addSubview:tabs];
  NSView *general = PrefsTab(tabs, @"General");
  CGFloat top = NSHeight([general bounds]) - 35;
  CGFloat width = NSWidth([general bounds]) - 126;
  Label(general, NSMakeRect(12, top, 94, 20), @"Name:");
  editName = Field(general, NSMakeRect(114, top - 2, width, 25), printer[@"name"], YES);
  Label(general, NSMakeRect(12, top - 30, 94, 20), @"Location:");
  editLocation = Field(general, NSMakeRect(114, top - 32, width, 25), printer[@"location"], YES);
  Label(general, NSMakeRect(12, top - 74, 94, 20), @"Queue name:");
  [Field(general, NSMakeRect(114, top - 74, width, 20), printer[@"id"], NO) setSelectable:YES];
  Label(general, NSMakeRect(12, top - 102, 94, 20), @"URL:");
  NSTextField *url = Field(general, NSMakeRect(114, top - 142, width, 60), printer[@"uri"], NO);
  [[url cell] setWraps:YES];
  [url setSelectable:YES];
  NSView *driverTab = PrefsTab(tabs, @"Driver");
  Label(driverTab, NSMakeRect(12, top, 94, 20), @"Print using:");
  driver = Popup(driverTab, NSMakeRect(114, top - 2, width, 25), self, @selector(optionDriverChanged:));
  Item(driver, printer[@"model"], @"");
  SelectItem(driver, @"");
  [driver setEnabled:NO];
  optionContent = ScrollingContent(driverTab, NSMakeRect(10, 10, NSWidth([driverTab bounds]) - 20, top - 18));
  NSView *supplies = PrefsTab(tabs, @"Supply Levels");
  supplyContent = ScrollingContent(supplies, NSInsetRect([supplies bounds], 10, 10));
  [dialogMessage setStringValue:@"Reading printer options…"];
  [self request:@"details" values:@{@"id":printer[@"id"]} change:NO];
  [self showDialog];
}

- (void)loadOptions:(NSDictionary *)value
{
  [originalOptions release];
  originalOptions = [value[@"options"] copy];
  [optionControls release];
  optionControls = [NSMutableDictionary new];
  if (![dialogPrinter[@"class"] boolValue]) {
    Item(driver, @"AirPrint / IPP Everywhere", @"everywhere");
    for (NSDictionary *item in value[@"drivers"]) Item(driver, item[@"name"], item[@"id"]);
    [driver setEnabled:YES];
  }
  for (NSView *child in [[[optionContent subviews] copy] autorelease]) [child removeFromSuperview];
  NSArray *supplies = value[@"supplies"];
  CGFloat y = LayoutScrollingContent(optionContent, 37 + 27 * [originalOptions count]) - 26;
  if ([originalOptions count]) {
    for (NSDictionary *option in originalOptions) {
      CGFloat width = NSWidth([optionContent bounds]);
      Field(optionContent, NSMakeRect(8, y, 206, 20), option[@"title"], NO);
      NSPopUpButton *popup = Popup(optionContent, NSMakeRect(214, y - 2, width - 222, 25), nil, NULL);
      for (NSDictionary *choice in option[@"choices"]) Item(popup, choice[@"title"], choice[@"id"]);
      SelectItem(popup, option[@"value"]);
      optionControls[option[@"id"]] = popup;
      y -= 27;
    }
  } else Field(optionContent, NSMakeRect(8, y, 420, 20), @"No installable options are reported.", NO);

  y = LayoutScrollingContent(supplyContent, 28 + 27 * MAX(1, [supplies count])) - 26;
  if (![supplies count])
    Field(supplyContent, NSMakeRect(8, y, 420, 20), @"Supply level information is unavailable.", NO);
  for (NSDictionary *supply in supplies) {
    CGFloat width = NSWidth([supplyContent bounds]);
    Field(supplyContent, NSMakeRect(8, y, width - 194, 20), supply[@"name"], NO);
    NSInteger level = [supply[@"level"] integerValue];
    if (level >= 0 && level <= 100) {
      NSLevelIndicator *indicator = [[[NSLevelIndicator alloc] initWithFrame:NSMakeRect(width - 178, y+4, 124, 14)] autorelease];
      [indicator setMinValue:0];
      [indicator setMaxValue:100];
      [indicator setDoubleValue:level];
      [supplyContent addSubview:indicator];
      Field(supplyContent, NSMakeRect(width - 52, y, 48, 20), [NSString stringWithFormat:@"%ld%%", (long)level], NO);
    } else Field(supplyContent, NSMakeRect(width - 178, y, 164, 20), @"Unknown", NO);
    y -= 27;
  }
  [dialogMessage setStringValue:@""];
}

- (void)optionDriverChanged:(id)sender
{
  BOOL keepingDriver = ![Choice(driver) length];
  for (NSPopUpButton *control in [optionControls allValues]) [control setEnabled:keepingDriver];
  [dialogMessage setStringValue:keepingDriver ? @"" : @"Installable options will be read from the new driver."];
}

- (void)openQueue:(id)sender
{
  NSDictionary *printer = [self selectedPrinter];
  if (dialog || changing || !printer) return;
  dialogPrinter = [printer copy];
  NSView *view = [self newDialog:QueueDialog title:printer[@"name"] size:NSMakeSize(516, 315)];
  pause = Button(view, NSMakeRect(16, 275, 124, 27), @"Pause Printer", self, @selector(pauseQueue:));
  holdJob = Button(view, NSMakeRect(148, 275, 104, 27), @"Hold Job", self, @selector(holdJob:));
  cancelJob = Button(view, NSMakeRect(258, 275, 104, 27), @"Delete Job", self, @selector(deleteJob:));
  Button(view, NSMakeRect(370, 275, 130, 27), @"Print Test Page", self, @selector(testPage:));
  dialogTable = Table(view, NSMakeRect(16, 74, 484, 193), self, @[@"Document", @"User", @"Status"], @[@250, @110, @104], YES);
  [dialogMessage setStringValue:@"Reading print queue…"];
  [self refresh:nil];
  [self showDialog];
}

- (void)loadJobs:(NSDictionary *)value
{
  BOOL changed = ![jobs isEqual:value[@"jobs"]];
  if (changed) {
    NSInteger index = [dialogTable selectedRow];
    id jobID = index >= 0 && index < (NSInteger)[jobs count] ? jobs[index][@"id"] : nil;
    [jobs release];
    jobs = [value[@"jobs"] copy];
    rendering = YES;
    [dialogTable reloadData];
    [dialogTable deselectAll:nil];
    for (NSUInteger i = 0; i < [jobs count]; i++)
      if ([jobs[i][@"id"] isEqual:jobID])
        [dialogTable selectRowIndexes:[NSIndexSet indexSetWithIndex:i] byExtendingSelection:NO];
    rendering = NO;
  }
  printerPaused = [value[@"paused"] boolValue];
  [pause setTitle:printerPaused ? @"Resume Printer" : @"Pause Printer"];
  if ([[dialogMessage stringValue] isEqual:@"Reading print queue…"] ||
      [[dialogMessage stringValue] isEqual:@"No print jobs."] || ![[dialogMessage stringValue] length])
    [dialogMessage setStringValue:[jobs count] ? @"" : @"No print jobs."];
}

- (NSDictionary *)selectedJob
{
  NSInteger row = [dialogTable selectedRow];
  return dialogKind == QueueDialog && row >= 0 && row < (NSInteger)[jobs count] ? jobs[row] : nil;
}

- (void)renderJobs
{
  if (dialogKind != QueueDialog) return;
  NSDictionary *job = [self selectedJob];
  [pause setEnabled:!changing && jobs != nil];
  [holdJob setEnabled:!changing && job != nil];
  [cancelJob setEnabled:!changing && job != nil];
  [holdJob setTitle:[job[@"state"] intValue] == 4 ? @"Resume Job" : @"Hold Job"];
}

- (void)pauseQueue:(id)sender
{
  [self request:@"pause" values:@{@"id":dialogPrinter[@"id"], @"value":@(!printerPaused)} change:YES];
}

- (void)testPage:(id)sender
{
  if (!changing && jobs) [self request:@"test" values:@{@"id":dialogPrinter[@"id"]} change:YES];
}

- (void)holdJob:(id)sender
{
  NSDictionary *job = [self selectedJob];
  if (job) [self request:@"job" values:@{@"job":job[@"id"], @"operation":[job[@"state"] intValue] == 4 ? @"resume" : @"hold"} change:YES];
}

- (void)deleteJob:(id)sender
{
  NSDictionary *job = [self selectedJob];
  if (job) [self request:@"job" values:@{@"job":job[@"id"], @"operation":@"cancel"} change:YES];
}

- (void)dealloc
{
  [timer invalidate];
  [icon release];
  [pane release];
  [printers release];
  [snapshot release];
  [pending release];
  [super dealloc];
}
@end
