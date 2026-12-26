#import "PrefsControls.h"
#import "Date.h"
#import "TimeView.h"
#import <DesktopKit/NXTClockView.h>
#import <SystemKit/OSEDefaults.h>

static NSString *const DateAdmin = @"/usr/NextSpace/libexec/nextspace-date-time";
static NSString *const DefaultServer = @"System default";

static NSString *Run(NSString *path, NSArray *arguments, BOOL *succeeded)
{
  NSTask *task = [[[NSTask alloc] init] autorelease];
  NSPipe *pipe = [NSPipe pipe];
  [task setLaunchPath:path];
  [task setArguments:arguments];
  [task setStandardOutput:pipe];
  [task setStandardError:pipe];
  @try {
    [task launch];
    NSData *data = [[pipe fileHandleForReading] readDataToEndOfFile];
    [task waitUntilExit];
    *succeeded = [task terminationStatus] == 0;
    return [[[[NSString alloc] initWithData:data encoding:NSUTF8StringEncoding] autorelease]
        stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]] ?: @"";
  } @catch (NSException *exception) {
    *succeeded = NO;
    return [exception reason];
  }
}

@interface NSDatePicker (TigerDatePreferences)
- (BOOL)nxsThemedDatePicker;
@end

static BOOL TigerDatePicker(NSDatePicker *picker)
{
  return [picker respondsToSelector:@selector(nxsThemedDatePicker)] && [picker nxsThemedDatePicker];
}

static const NSRect DateTextAllocation = {{129,322},{152,24}};
static const NSRect TimeTextAllocation = {{351,322},{152,24}};
static const NSRect CalendarAllocation = {{106,131},{198,182}};

static void LayoutDateTextPicker(NSDatePicker *picker, NSRect allocation)
{
  if (!TigerDatePicker(picker)) {
    [picker setFrame:allocation];
    return;
  }
  NSSize size = [[picker cell] cellSize];
  [picker setFrame:NSMakeRect(NSMidX(allocation) - size.width / 2,
      NSMidY(allocation) - size.height / 2, size.width, size.height)];
}

static void LayoutDateCalendar(NSDatePicker *picker)
{
  NSSize size = [[picker cell] cellSize];
  [picker setFrame:NSMakeRect(NSMidX(CalendarAllocation) - size.width / 2,
      NSMaxY(CalendarAllocation) - size.height, size.width, size.height)];
}

@interface DateGraphicalPicker : NSDatePicker
@end

@interface Date () <NSTabViewDelegate, NSComboBoxDelegate>
{
  NSView *view;
  NSImage *image;
  NSWindow *paneWindow;
  NSTabView *tabs;
  PrefsLockButton *lock;
  NSButton *automatic, *save, *revert;
  NSTextField *zoneLabel;
  NSComboBox *server, *city;
  NSMatrix *clockStyle;
  TimeView *map;
  NSArray *pickers, *zones;
  NSMutableDictionary *clockControls;
  NSTimer *timer;
  NSObject *openingRequest;
  NSDate *pending;
  NSString *systemZone, *configuredServer;
  BOOL unlocked, available, networkTime, serverAvailable, refreshing, popupOpen;
}
- (BOOL)beginGraphicalDateEdit:(NSDatePicker *)sender;
- (void)updatePickerEnabledState;
- (void)updateControls;
- (void)applySystemState:(NSDictionary *)reply;
- (void)tick:(NSTimer *)timer;
@end

@implementation DateGraphicalPicker

- (void)mouseDown:(NSEvent *)event
{
  /* The original preference pane starts a manual edit before forwarding
     its first graphical click to the stock picker. */
  if (TigerDatePicker(self) && ![(Date *)[self target] beginGraphicalDateEdit:self]) return;
  [super mouseDown:event];
}

@end

@implementation Date

- (instancetype)init
{
  if ((self = [super init])) {
    image = [[NSImage alloc] initWithContentsOfFile:[[NSBundle bundleForClass:[self class]] pathForResource:@"Date" ofType:@"tiff"]];
    [[NSNotificationCenter defaultCenter] addObserver:self selector:@selector(dateThemeChanged:)
        name:@"GSThemeDidActivateNotification" object:nil];
  }
  return self;
}

- (void)dealloc
{
  [[NSNotificationCenter defaultCenter] removeObserver:self];
  [timer invalidate];
  [openingRequest release];
  [image release]; [view release]; [pickers release]; [zones release];
  [clockControls release]; [pending release]; [systemZone release]; [configuredServer release];
  [super dealloc];
}

- (NSString *)buttonCaption { return @"Date & Time Preferences"; }
- (NSImage *)buttonImage { return image; }

- (NSDatePicker *)picker:(NSView *)parent frame:(NSRect)frame style:(NSDatePickerStyle)style elements:(NSDatePickerElementFlags)elements
{
  Class pickerClass = style == NSClockAndCalendarDatePickerStyle ? [DateGraphicalPicker class] : [NSDatePicker class];
  NSDatePicker *picker = [[[pickerClass alloc] initWithFrame:frame] autorelease];
  [picker setDatePickerStyle:style]; [picker setDatePickerElements:elements];
  [picker setDrawsBackground:YES];
  [picker setBackgroundColor:[NSColor textBackgroundColor]];
  if (style == NSTextFieldAndStepperDatePickerStyle) LayoutDateTextPicker(picker, frame);
  [picker setDateValue:[NSDate date]];
  if (style == NSClockAndCalendarDatePickerStyle && elements == NSYearMonthDayDatePickerElementFlag) {
    [picker setFont:[NSFont systemFontOfSize:11]];
    LayoutDateCalendar(picker);
  }
  [picker setTarget:self]; [picker setAction:@selector(dateChanged:)];
  [parent addSubview:picker];
  return picker;
}

- (NSComboBox *)combo:(NSView *)parent frame:(NSRect)frame action:(SEL)action
{
  NSComboBox *combo = [[[NSComboBox alloc] initWithFrame:frame] autorelease];
  [combo setCompletes:YES]; [combo setTarget:self]; [combo setAction:action]; [combo setDelegate:self];
  [parent addSubview:combo];
  return combo;
}

- (void)buildDatePage:(NSView *)page
{
  automatic = PrefsCheckbox(page, NSMakeRect(52, 379, 235, 24), @"Set date and time automatically:", self, @selector(changeAutomatic:));
  server = [self combo:page frame:NSMakeRect(291, 378, 279, 26) action:@selector(changeServer:)];
  [server addItemsWithObjectValues:@[DefaultServer, @"pool.ntp.org", @"time.cloudflare.com", @"time.google.com"]];
  PrefsLabel(page, NSMakeRect(101, 350, 208, 20), @"Today’s Date", NSCenterTextAlignment);
  PrefsLabel(page, NSMakeRect(337, 350, 180, 20), @"Current Time", NSCenterTextAlignment);
  pickers = [@[
    [self picker:page frame:DateTextAllocation style:NSTextFieldAndStepperDatePickerStyle elements:NSYearMonthDayDatePickerElementFlag],
    [self picker:page frame:TimeTextAllocation style:NSTextFieldAndStepperDatePickerStyle elements:NSHourMinuteSecondDatePickerElementFlag],
    [self picker:page frame:CalendarAllocation style:NSClockAndCalendarDatePickerStyle elements:NSYearMonthDayDatePickerElementFlag],
    [self picker:page frame:NSMakeRect(363, 185, 128, 128) style:NSClockAndCalendarDatePickerStyle elements:NSHourMinuteSecondDatePickerElementFlag]
  ] retain];
  revert = PrefsButton(page, NSMakeRect(227, 92, 84, 28), @"Revert", self, @selector(revertTime:));
  save = PrefsButton(page, NSMakeRect(315, 92, 84, 28), @"Save", self, @selector(saveTime:));
  NSTextField *formats = PrefsLabel(page, NSMakeRect(26, 56, 389, 20),
      @"To set date and time formats, use Language & Text preferences.", NSRightTextAlignment);
  [formats setFont:[NSFont systemFontOfSize:11]];
  PrefsButton(page, NSMakeRect(421, 52, 184, 28), @"Open Language & Text…", nil, @selector(openLanguageAndText:));
}

- (NSString *)cityTitle:(NSString *)identifier
{
  if (!identifier) return @"";
  if ([identifier isEqual:@"UTC"] || [identifier isEqual:@"Etc/UTC"]) return @"UTC";
  return [NSString stringWithFormat:@"%@ — %@", [[identifier lastPathComponent] stringByReplacingOccurrencesOfString:@"_" withString:@" "], identifier];
}

- (void)buildZonePage:(NSView *)page
{
  NSTextField *hint = PrefsLabel(page, NSMakeRect(12, 372, 604, 30),
      @"To select a time zone, click the map near your location and choose a city from the Closest City menu.", NSCenterTextAlignment);
  [hint setFont:[NSFont systemFontOfSize:11]];
  [[hint cell] setWraps:YES];
  NSButton *location = PrefsCheckbox(page, NSMakeRect(140, 346, 380, 24),
      @"Set time zone automatically using current location", nil, NULL);
  [location setEnabled:NO]; [location setToolTip:@"A system location service is unavailable."];
  map = [[[TimeView alloc] initWithFrame:NSMakeRect(26, 84, 581, 244) owner:self] autorelease];
  [page addSubview:map];
  NSMutableArray *allZones = [NSMutableArray arrayWithArray:[map timeZones]];
  [allZones addObject:@"UTC"];
  zones = [[allZones sortedArrayUsingComparator:^NSComparisonResult(NSString *a, NSString *b) {
    return [[self cityTitle:a] localizedCaseInsensitiveCompare:[self cityTitle:b]];
  }] retain];
  PrefsLabel(page, NSMakeRect(127, 50, 110, 23), @"Time Zone:", NSRightTextAlignment);
  zoneLabel = PrefsLabel(page, NSMakeRect(245, 50, 363, 23), @"", NSLeftTextAlignment);
  PrefsLabel(page, NSMakeRect(127, 20, 110, 24), @"Closest City:", NSRightTextAlignment);
  city = [self combo:page frame:NSMakeRect(245, 20, 290, 25) action:@selector(changeCity:)];
  for (NSString *zone in zones) [city addItemWithObjectValue:[self cityTitle:zone]];
}

- (void)buildClockPage:(NSView *)page
{
  clockControls = [[NSMutableDictionary alloc] init];
  NSArray *options = @[
    @[@"ClockViewVisible", @"Show date and time in the Dock"],
    @[@"ClockViewShowSeconds", @"Display the time with seconds"],
    @[@"ClockViewFlashSeparators", @"Flash the time separators"],
    @[NXTClockView24HourFormat, @"Use a 24-hour clock"],
    @[@"ClockViewShowAMPM", @"Show AM/PM"],
    @[@"ClockViewShowDay", @"Show the day of the week"],
    @[@"ClockViewShowDate", @"Show date"]
  ];
  PrefsLabel(page, NSMakeRect(89, 348, 105, 22), @"Time options:", NSRightTextAlignment);
  PrefsLabel(page, NSMakeRect(89, 224, 105, 22), @"Date options:", NSRightTextAlignment);
  NSButtonCell *radio = [[[NSButtonCell alloc] initTextCell:@""] autorelease];
  [radio setButtonType:NSRadioButton];
  clockStyle = [[[NSMatrix alloc] initWithFrame:NSMakeRect(202, 348, 184, 22) mode:NSRadioModeMatrix
                                     prototype:radio numberOfRows:1 numberOfColumns:2] autorelease];
  [[clockStyle cellAtRow:0 column:0] setTitle:@"Digital"];
  [[clockStyle cellAtRow:0 column:1] setTitle:@"Analog"];
  [clockStyle setTarget:self]; [clockStyle setAction:@selector(changeClockStyle:)];
  [page addSubview:clockStyle];
  NSInteger i = 0;
  for (NSArray *option in options) {
    CGFloat y = i == 0 ? 379 : (i < 5 ? 348 - i * 22 : 224 - (i - 5) * 22);
    NSButton *button = PrefsCheckbox(page, NSMakeRect(i == 0 ? 52 : 202, y, 310, 22), [option lastObject], self, @selector(changeClock:));
    [clockControls setObject:button forKey:[option firstObject]];
    i++;
  }
}

/* Most visits use only the pickers. Reading zone.tab, parsing the map
 * and populating hundreds of city entries belong to the Time Zone tab. */
- (void)preparePage:(NSTabViewItem *)item
{
  if (!map && [[item identifier] isEqual:@"Time Zone"]) [self buildZonePage:[item view]];
  if (!clockControls && [[item identifier] isEqual:@"Clock"]) [self buildClockPage:[item view]];
}

- (NSView *)view
{
  if (view) return view;
  view = [[NSView alloc] initWithFrame:NSMakeRect(0, 0, PrefsPaneWidth, 530)];
  tabs = PrefsTabs(view, 60);
  [self buildDatePage:PrefsTab(tabs, @"Date & Time")];
  PrefsTab(tabs, @"Time Zone");
  PrefsTab(tabs, @"Clock");
  lock = [PrefsLockButton lockInView:view target:self action:@selector(changeLock:)];
  NSString *selected = [[NSUserDefaults standardUserDefaults] stringForKey:@"DateTimeSelectedTab"];
  if (selected && [tabs indexOfTabViewItemWithIdentifier:selected] != NSNotFound)
    [tabs selectTabViewItemWithIdentifier:selected];
  [self preparePage:[tabs selectedTabViewItem]];
  [tabs setDelegate:self];
  return view;
}

- (void)setPaneWindow:(NSWindow *)window
{
  if (paneWindow == window) return;
  paneWindow = window;
  if (window) {
    /* The date is available immediately. Read service status off the
       main thread while the locked clock first appears. */
    openingRequest = [NSObject new];
    available = NO;
    [self updateControls];
    [self tick:nil];
    if (clockControls) [self updateClockControls];
    [NSThread detachNewThreadSelector:@selector(readOpeningState:) toTarget:self withObject:openingRequest];
    timer = [NSTimer scheduledTimerWithTimeInterval:1 target:self selector:@selector(tick:) userInfo:nil repeats:YES];
  } else {
    DESTROY(openingRequest);
    [timer invalidate]; timer = nil;
    unlocked = NO;
    DESTROY(pending);
  }
}

- (NSString *)admin:(NSArray *)arguments
{
  BOOL ok;
  NSString *output = Run(@"/usr/bin/pkexec", [@[DateAdmin] arrayByAddingObjectsFromArray:arguments], &ok);
  if (ok) return nil;
  return [output length] ? output : @"The change was not authorized or could not be applied.";
}

- (NSDictionary *)readSystemState:(NSObject *)request
{
  BOOL ok;
  NSString *info = Run(@"/usr/bin/timedatectl", @[@"show", @"--property=Timezone", @"--property=NTP"], &ok);
  BOOL authorized = ok && [[NSFileManager defaultManager] isExecutableFileAtPath:DateAdmin];
  NSString *enabled = Run(@"/usr/bin/systemctl", @[@"show", @"-p", @"LoadState", @"--value", @"systemd-timesyncd.service"], &ok);
  BOOL loaded = ok && [enabled isEqual:@"loaded"];
  NSString *configuration = [NSString stringWithContentsOfFile:@"/etc/systemd/timesyncd.conf.d/90-nextspace.conf" encoding:NSUTF8StringEncoding error:NULL];
  NSString *value = DefaultServer;
  for (NSString *line in [configuration componentsSeparatedByString:@"\n"]) {
    if ([line hasPrefix:@"NTP="] && [line length] > 4) value = [line substringFromIndex:4];
  }
  return @{@"request":request, @"settings":info, @"available":@(authorized),
           @"loaded":@(loaded), @"server":value};
}

- (void)readOpeningState:(NSObject *)request
{
  @autoreleasepool {
    NSDictionary *reply = [self readSystemState:request];
    [self performSelectorOnMainThread:@selector(finishOpening:) withObject:reply waitUntilDone:NO];
  }
}

- (void)finishOpening:(NSDictionary *)reply
{
  /* A previous visit can finish after closing and reopening this pane. */
  if ([reply objectForKey:@"request"] != openingRequest) return;
  DESTROY(openingRequest);
  [self applySystemState:reply];
}

- (void)refreshSystem
{
  DESTROY(openingRequest);
  [self applySystemState:[self readSystemState:[NSNull null]]];
}

- (void)applySystemState:(NSDictionary *)reply
{
  available = [[reply objectForKey:@"available"] boolValue];
  serverAvailable = [[reply objectForKey:@"loaded"] boolValue];
  NSString *info = [reply objectForKey:@"settings"];
  NSString *value = [reply objectForKey:@"server"];
  for (NSString *line in [info componentsSeparatedByString:@"\n"]) {
    if ([line hasPrefix:@"Timezone="]) {
      NSString *zone = [line substringFromIndex:9];
      if (![zone isEqual:systemZone]) {
        ASSIGN(systemZone, zone);
        NSTimeZone *selectedZone = [NSTimeZone timeZoneWithName:zone];
        [NSTimeZone resetSystemTimeZone];
        [NSTimeZone setDefaultTimeZone:selectedZone];
        for (NSDatePicker *picker in pickers) [picker setTimeZone:selectedZone];
      }
    } else if ([line hasPrefix:@"NTP="]) networkTime = [line hasSuffix:@"yes"];
  }
  ASSIGN(configuredServer, value);
  refreshing = YES;
  NSString *cityName = [self cityTitle:systemZone];
  for (NSComboBox *combo in city ? @[server, city] : @[server]) {
    NSString *title = combo == server ? value : cityName;
    NSInteger index = [combo indexOfItemWithObjectValue:title];
    if (index >= 0 && index < [combo numberOfItems]) [combo selectItemAtIndex:index];
    else if ([combo indexOfSelectedItem] >= 0) [combo deselectItemAtIndex:[combo indexOfSelectedItem]];
    [combo setStringValue:title];
  }
  [map setSelectedZone:systemZone];
  refreshing = NO;
  [self updateControls];
  [self tick:nil];
}

- (void)updateControls
{
  BOOL editable = available && unlocked;
  BOOL manual = editable && !networkTime;
  BOOL clockPage = [[[tabs selectedTabViewItem] identifier] isEqual:@"Clock"];
  [lock setHidden:clockPage];
  [lock setEnabled:available || openingRequest != nil];
  NSString *message = openingRequest ? @"Reading time settings…" : @"System time settings are unavailable.";
  [lock setUnlocked:unlocked message:available ? nil : message];
  [automatic setEnabled:editable];
  [automatic setState:networkTime ? NSOnState : NSOffState];
  [server setEnabled:editable && networkTime && serverAvailable];
  [self updatePickerEnabledState];
  [save setEnabled:manual && pending != nil]; [revert setEnabled:manual && pending != nil];
  [map setEnabled:editable]; [city setEnabled:editable];
}

- (void)dateThemeChanged:(NSNotification *)notification
{
  if ([pickers count] > 2) {
    LayoutDateTextPicker(pickers[0], DateTextAllocation);
    LayoutDateTextPicker(pickers[1], TimeTextAllocation);
    LayoutDateCalendar(pickers[2]);
  }
  [self updatePickerEnabledState];
}

- (void)updatePickerEnabledState
{
  BOOL manual = available && unlocked && !networkTime;
  for (NSDatePicker *picker in pickers) {
    BOOL waitsForEdit = TigerDatePicker(picker) &&
        [picker datePickerStyle] == NSClockAndCalendarDatePickerStyle;
    BOOL enabled = manual && (!waitsForEdit || pending != nil);
    if ([picker isEnabled] != enabled) [picker setEnabled:enabled];
  }
}

- (BOOL)beginGraphicalDateEdit:(NSDatePicker *)sender
{
  if (!available || !unlocked || networkTime || ![sender dateValue]) return NO;
  if (!pending) {
    ASSIGN(pending, [sender dateValue]);
    for (NSDatePicker *picker in pickers) {
      if (picker != sender) [picker setDateValue:pending];
    }
    [self updateControls];
  }
  return YES;
}

- (void)tick:(NSTimer *)ignored
{
  if (!pending) {
    NSDate *now = [NSDate date];
    for (NSDatePicker *picker in pickers) [picker setDateValue:now];
  }
  NSTimeZone *zone = systemZone ? [NSTimeZone timeZoneWithName:systemZone] : nil;
  if (zoneLabel && zone) {
    NSString *title = [zone name];
    NSString *abbreviation = [zone abbreviation];
    if ([abbreviation length]) title = [NSString stringWithFormat:@"%@ (%@)", title, abbreviation];
    if (![[zoneLabel stringValue] isEqual:title]) [zoneLabel setStringValue:title];
  }
}

- (void)dateChanged:(NSDatePicker *)sender
{
  if (!unlocked || networkTime || ![sender dateValue]) return;
  ASSIGN(pending, [sender dateValue]);
  for (NSDatePicker *picker in pickers) if (picker != sender) [picker setDateValue:pending];
  [self updateControls];
}

- (BOOL)applyPending
{
  if (!pending) return YES;
  NSString *seconds = [NSString stringWithFormat:@"%lld", (long long)[pending timeIntervalSince1970]];
  NSString *error = [self admin:@[@"time", seconds]];
  if (error) { [lock setMessage:error]; return NO; }
  DESTROY(pending);
  [self refreshSystem];
  return YES;
}

- (void)saveTime:(id)sender { [self applyPending]; }
- (void)revertTime:(id)sender { DESTROY(pending); [self tick:nil]; [self updateControls]; }

- (BOOL)shouldUnselect
{
  if (!pending) return YES;
  NSInteger result = NSRunAlertPanel(@"Save changes to the date and time?", @"The date and time have been changed.", @"Save", @"Revert", @"Cancel");
  if (result == NSAlertDefaultReturn) return [self applyPending];
  if (result == NSAlertAlternateReturn) { [self revertTime:nil]; return YES; }
  return NO;
}

- (void)changeLock:(id)sender
{
  /* During the first read the lock is the only actionable control.
     Recheck the service before starting an explicit unlock. */
  if (openingRequest) [self refreshSystem];
  if (!available) return;
  if (unlocked) {
    if (![self shouldUnselect]) return;
    unlocked = NO;
  } else {
    NSString *error = [self admin:@[@"unlock"]];
    if (error) { [lock setMessage:error]; return; }
    unlocked = YES;
  }
  [self refreshSystem];
}

- (void)changeAutomatic:(id)sender
{
  BOOL enable = [automatic state] == NSOnState;
  if (![self shouldUnselect]) {
    [automatic setState:networkTime ? NSOnState : NSOffState];
    return;
  }
  NSString *error = [self admin:@[@"ntp", enable ? @"on" : @"off"]];
  [self refreshSystem];
  if (error) [lock setMessage:error];
}

- (void)changeServer:(id)sender
{
  if (refreshing || ![server isEnabled]) return;
  NSString *value = [[server stringValue] stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]];
  if (![value length]) value = DefaultServer;
  if ([value isEqual:configuredServer]) return;
  NSString *error = [self admin:@[@"server", [value isEqual:DefaultServer] ? @"" : value]];
  [self refreshSystem];
  if (error) [lock setMessage:error];
}

- (void)selectTimeZone:(NSString *)identifier
{
  if (!unlocked || [identifier isEqual:systemZone]) return;
  NSString *error = [self admin:@[@"zone", identifier]];
  [self refreshSystem];
  if (error) [lock setMessage:error];
  else [[NSDistributedNotificationCenter defaultCenter] postNotificationName:@"NXTSystemTimeZoneDidChange" object:systemZone];
}

- (void)changeCity:(id)sender
{
  if (refreshing || ![city isEnabled]) return;
  NSString *value = [city stringValue];
  for (NSString *identifier in zones) {
    if ([value caseInsensitiveCompare:[self cityTitle:identifier]] == NSOrderedSame ||
        [value caseInsensitiveCompare:identifier] == NSOrderedSame ||
        [value caseInsensitiveCompare:[[identifier lastPathComponent] stringByReplacingOccurrencesOfString:@"_" withString:@" "]] == NSOrderedSame) {
      [self selectTimeZone:identifier];
      [city setStringValue:[self cityTitle:systemZone]];
      return;
    }
  }
  [city setStringValue:[self cityTitle:systemZone]];
  [lock setMessage:@"Choose a city from the list or the map."];
}

- (void)comboBoxWillPopUp:(NSNotification *)notification { popupOpen = YES; }
- (void)comboBoxWillDismiss:(NSNotification *)notification { popupOpen = NO; }

- (void)controlTextDidEndEditing:(NSNotification *)notification
{
  if (popupOpen) return;
  if ([notification object] == server) [self changeServer:server];
  else if ([notification object] == city) [self changeCity:city];
}

- (BOOL)tabView:(NSTabView *)sender shouldSelectTabViewItem:(NSTabViewItem *)item { return [self shouldUnselect]; }
- (void)tabView:(NSTabView *)sender willSelectTabViewItem:(NSTabViewItem *)item
{
  [self preparePage:item];
}

- (void)tabView:(NSTabView *)sender didSelectTabViewItem:(NSTabViewItem *)item
{
  [[NSUserDefaults standardUserDefaults] setObject:[item identifier] forKey:@"DateTimeSelectedTab"];
  if (!paneWindow) return;
  if (clockControls && [[item identifier] isEqual:@"Clock"]) [self updateClockControls];
  if (openingRequest) [self updateControls];
  else [self refreshSystem];
}

- (void)updateClockControls
{
  OSEDefaults *defaults = [OSEDefaults globalUserDefaults];
  for (NSString *key in clockControls) {
    BOOL fallback = [@[@"ClockViewVisible", @"ClockViewFlashSeparators", @"ClockViewShowDay", @"ClockViewShowDate", @"ClockViewShowAMPM"] containsObject:key];
    BOOL flag = [defaults objectForKey:key] ? [defaults boolForKey:key] : fallback;
    [[clockControls objectForKey:key] setState:flag ? NSOnState : NSOffState];
  }
  BOOL visible = [[clockControls objectForKey:@"ClockViewVisible"] state] == NSOnState;
  BOOL digital = ![defaults boolForKey:@"ClockViewAnalog"];
  [clockStyle selectCellAtRow:0 column:digital ? 0 : 1];
  [clockStyle setEnabled:visible];
  for (NSString *key in clockControls) {
    BOOL enabled = [key isEqual:@"ClockViewVisible"] || (visible && digital);
    if ([key isEqual:@"ClockViewShowAMPM"] && [[clockControls objectForKey:NXTClockView24HourFormat] state] == NSOnState) enabled = NO;
    [[clockControls objectForKey:key] setEnabled:enabled];
  }
}

- (void)changeClockStyle:(id)sender
{
  OSEDefaults *defaults = [OSEDefaults globalUserDefaults];
  [defaults setBool:[clockStyle selectedColumn] == 1 forKey:@"ClockViewAnalog"];
  [defaults synchronize];
  [self updateClockControls];
}

- (void)changeClock:(id)sender
{
  NSString *key = [[clockControls allKeysForObject:sender] firstObject];
  if (!key) return;
  OSEDefaults *defaults = [OSEDefaults globalUserDefaults];
  [defaults setBool:[sender state] == NSOnState forKey:key];
  [defaults synchronize];
  [self updateClockControls];
}

- (NSArray *)searchTargets
{
  return @[@{@"id":@"date", @"title":@"Set date and time", @"aliases":@[@"calendar", @"network time", @"NTP"]},
           @{@"id":@"zone", @"title":@"Time Zone", @"aliases":@[@"city", @"timezone"]},
           @{@"id":@"clock", @"title":@"Clock", @"aliases":@[@"24-hour", @"seconds", @"date and time in Dock"]}];
}

- (NSView *)revealSearchTarget:(NSString *)identifier
{
  if ([identifier isEqual:@"zone"]) { [tabs selectTabViewItemWithIdentifier:@"Time Zone"]; return city; }
  if ([identifier isEqual:@"clock"]) { [tabs selectTabViewItemWithIdentifier:@"Clock"]; return [clockControls objectForKey:@"ClockViewVisible"]; }
  [tabs selectTabViewItemWithIdentifier:@"Date & Time"];
  return automatic;
}
@end
