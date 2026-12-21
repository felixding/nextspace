/* Language & Text preferences. The four pages share the global defaults used
 * by GNUstep; the input source page reads and changes the session's Fcitx state. */
#import "PrefsControls.h"
#import "Localization.h"
#import <AppKit/NSSpellChecker.h>

static const NSRect ListFrame = {{20, 56}, {276, 364}};
static NSString * const LanguageRow = @"NEXTSPACE.LanguageRow";
static NSString * const ReplacementKey = @"NSUserReplacementItems";
static NSArray *SourceIDs(void) { return @[@"keyboard-us", @"rime", @"mozc"]; }
static NSArray *SourceNames(void) { return @[@"English", @"Pinyin – Simplified Chinese", @"Japanese – Mozc"]; }

static id Global(NSString *key)
{
  return [[[NSUserDefaults standardUserDefaults] persistentDomainForName:NSGlobalDomain] objectForKey:key];
}

static void SaveGlobals(NSDictionary *values, NSArray *remove)
{
  NSUserDefaults *defaults = [NSUserDefaults standardUserDefaults];
  [defaults synchronize];
  (void)[NSLocale autoupdatingCurrentLocale];
  NSMutableDictionary *domain = [NSMutableDictionary dictionaryWithDictionary:
    [defaults persistentDomainForName:NSGlobalDomain] ?: @{}];
  [domain removeObjectsForKeys:remove ?: @[]];
  [domain addEntriesFromDictionary:values];
  [defaults setPersistentDomain:domain forName:NSGlobalDomain];
  [defaults synchronize];
}

static void Save(NSString *key, id value)
{
  SaveGlobals(value ? @{key:value} : @{}, value ? nil : @[key]);
}

static NSTextField *Label(NSView *parent, NSRect frame, NSString *title, BOOL small)
{
  NSTextField *field = PrefsLabel(parent, frame, title, NSLeftTextAlignment);
  [field setFont:[NSFont systemFontOfSize:small ? 11 : 13]];
  [[field cell] setWraps:YES];
  return field;
}

static NSButton *Button(NSView *parent, NSRect frame, NSString *title, id target, SEL action)
{
  NSButton *button = PrefsButton(parent, frame, title, target, action);
  [button setBezelStyle:NSRoundedBezelStyle];
  return button;
}

static NSPopUpButton *Popup(NSView *parent, NSRect frame, NSArray *titles, id target, SEL action)
{
  NSPopUpButton *popup = [[[NSPopUpButton alloc] initWithFrame:frame pullsDown:NO] autorelease];
  [popup addItemsWithTitles:titles];
  [popup setTarget:target];
  [popup setAction:action];
  [parent addSubview:popup];
  return popup;
}

// GNUstep begins a table drag only from an already selected row. Select the
// pressed language first so a single vertical gesture can move it.
@interface LanguageOrderTable : NSTableView
@end
@implementation LanguageOrderTable
- (void)mouseDown:(NSEvent *)event
{
  NSInteger row = [self rowAtPoint:[self convertPoint:[event locationInWindow] fromView:nil]];
  if (row >= 0) [self selectRowIndexes:[NSIndexSet indexSetWithIndex:row] byExtendingSelection:NO];
  [super mouseDown:event];
}
@end

static NSTableView *Table(NSView *parent, NSRect frame, id owner, Class tableClass)
{
  NSScrollView *scroll = [[[NSScrollView alloc] initWithFrame:frame] autorelease];
  [scroll setBorderType:NSBezelBorder];
  [scroll setHasVerticalScroller:YES];
  [scroll setAutohidesScrollers:YES];
  NSTableView *table = [[[tableClass alloc] initWithFrame:[[scroll contentView] bounds]] autorelease];
  [table setRowHeight:20];
  [table setColumnAutoresizingStyle:NSTableViewLastColumnOnlyAutoresizingStyle];
  [table setAllowsEmptySelection:YES];
  [table setDataSource:owner];
  [table setDelegate:owner];
  [scroll setDocumentView:table];
  [parent addSubview:scroll];
  return table;
}

static void Column(NSTableView *table, NSString *key, NSString *title, CGFloat width, BOOL editable, BOOL check)
{
  NSTableColumn *column = [[[NSTableColumn alloc] initWithIdentifier:key] autorelease];
  [[column headerCell] setStringValue:title];
  [column setWidth:width];
  [column setMinWidth:width];
  [column setEditable:editable];
  if (check) {
    NSButtonCell *cell = [[[NSButtonCell alloc] init] autorelease];
    [cell setButtonType:NSSwitchButton];
    [cell setTitle:@""];
    [cell setEditable:YES];
    [column setDataCell:cell];
  }
  [table addTableColumn:column];
}

static NSString *LanguageName(NSString *language)
{
  static NSMutableDictionary *names;
  if (!names) names = [NSMutableDictionary new];
  NSString *name = [names objectForKey:language];
  if (!name) {
    NSBundle *base = [NSBundle bundleForLibrary:@"gnustep-base"];
    NSString *path = [base pathForResource:language ofType:@"" inDirectory:@"Languages"];
    NSDictionary *details = path ? [NSDictionary dictionaryWithContentsOfFile:path] : nil;
    name = [details objectForKey:@"NSFormalName"] ?: language;
    [names setObject:name forKey:language];
  }
  return name;
}

static NSArray *AvailableLanguages(void)
{
  NSBundle *base = [NSBundle bundleForLibrary:@"gnustep-base"];
  NSString *path = [[base pathForResource:@"English" ofType:@"" inDirectory:@"Languages"] stringByDeletingLastPathComponent];
  NSMutableArray *result = [NSMutableArray array];
  NSArray *entries = path ? [[NSFileManager defaultManager] contentsOfDirectoryAtPath:path error:NULL] : nil;
  for (NSString *name in entries) {
    if (![name hasPrefix:@"."] && [name rangeOfString:@"."].location == NSNotFound && ![name isEqual:@"README"])
      [result addObject:name];
  }
  if (![result containsObject:@"English"]) {
    [result addObjectsFromArray:@[@"English", @"Japanese", @"SimplifiedChinese", @"French", @"German", @"Spanish"]];
  }
  return [result sortedArrayUsingSelector:@selector(localizedCaseInsensitiveCompare:)];
}

static NSArray *Styles(void) { return @[@(NSDateFormatterFullStyle), @(NSDateFormatterLongStyle),
                                          @(NSDateFormatterMediumStyle), @(NSDateFormatterShortStyle)]; }
static NSArray *StyleNames(void) { return @[@"Full", @"Long", @"Medium", @"Short"]; }
static NSArray *CalendarNames(void)
{
  return @[@"Gregorian", @"Buddhist", @"Coptic", @"Ethiopic", @"Ethiopic, Amete Alem", @"Hebrew",
           @"Indian National", @"Islamic", @"Islamic, Civil", @"Japanese", @"Persian", @"Republic of China"];
}
static NSArray *CalendarIDs(void)
{
  return @[@"gregorian", @"buddhist", @"coptic", @"ethiopic", @"ethiopic-amete-alem", @"hebrew",
           @"indian", @"islamic", @"islamic-civil", @"japanese", @"persian", @"roc"];
}
static NSString *RegionID(void)
{
  NSString *identifier = Global(@"Locale") ?: [[NSLocale currentLocale] localeIdentifier] ?: @"en_US";
  return [[identifier componentsSeparatedByString:@"@"] objectAtIndex:0];
}
static NSLocale *FormatLocale(void)
{
  return [[[NSLocale alloc] initWithLocaleIdentifier:Global(@"Locale") ?: RegionID()] autorelease];
}

static NSString *LanguageLocale(NSString *language)
{
  static NSDictionary *canonical;
  if (!canonical) {
    NSBundle *base = [NSBundle bundleForLibrary:@"gnustep-base"];
    NSString *path = [base pathForResource:@"Locale" ofType:@"canonical" inDirectory:@"Languages"];
    canonical = path ? [[NSDictionary alloc] initWithContentsOfFile:path] : [@{} retain];
  }
  return [canonical objectForKey:language] ?: @"";
}

@implementation Localization

- (id)init
{
  if ((self = [super init])) {
    NSBundle *bundle = [NSBundle bundleForClass:[self class]];
    image = [[NSImage alloc] initWithContentsOfFile:[bundle pathForResource:@"Localization" ofType:@"tiff"]];
  }
  return self;
}

- (void)dealloc
{
  [view release]; [image release]; [languages release]; [allLanguages release];
  [replacements release]; [sourceState release]; [visibleSources release];
  [dateExamples release]; [timeExamples release]; [numberExamples release];
  [super dealloc];
}

- (NSString *)buttonCaption { return @"Language & Text"; }
- (NSImage *)buttonImage { return image; }

- (NSArray *)searchTargets
{
  return @[@{@"id":@"Language", @"title":@"Language", @"aliases":@[@"preferred languages", @"sorted lists"]},
           @{@"id":@"Text", @"title":@"Text", @"aliases":@[@"spelling", @"smart quotes", @"substitution", @"word break"]},
           @{@"id":@"Formats", @"title":@"Formats", @"aliases":@[@"region", @"calendar", @"currency", @"measurement", @"date format"]},
           @{@"id":@"Input Sources", @"title":@"Input Sources", @"aliases":@[@"input method", @"Pinyin", @"Rime", @"Chinese", @"Japanese", @"Mozc"]}];
}

- (NSView *)revealSearchTarget:(NSString *)identifier
{
  [tabs selectTabViewItemWithIdentifier:identifier];
  if ([identifier isEqual:@"Language"]) return languageList;
  if ([identifier isEqual:@"Text"]) return replacementList;
  if ([identifier isEqual:@"Formats"]) return region;
  return sourceList;
}

- (void)buildLanguagePage:(NSView *)page
{
  Label(page, NSMakeRect(20, 427, 276, 20), @"Drag to reorder languages.", NO);
  languageList = Table(page, ListFrame, self, [LanguageOrderTable class]);
  [languageList setAllowsEmptySelection:NO];
  [languageList setVerticalMotionCanBeginDrag:YES];
  [languageList setHeaderView:nil];
  [languageList setDrawsGrid:NO];
  Column(languageList, @"language", @"", 254, NO, NO);
  [languageList registerForDraggedTypes:@[LanguageRow]];
  [languageList setDraggingSourceOperationMask:NSDragOperationMove forLocal:YES];
  Button(page, NSMakeRect(20, 18, 105, 26), @"Edit List…", self, @selector(editLanguages:));
  languageNotice = Label(page, NSMakeRect(330, 298, 272, 84), @"", YES);
  regionNotice = Label(page, NSMakeRect(330, 218, 272, 65), @"", YES);
  Label(page, NSMakeRect(330, 87, 272, 20), @"Order for sorted lists:", NO);
  sorting = Popup(page, NSMakeRect(330, 56, 272, 26), @[], self, @selector(changeSorting:));
  [sorting addItemWithTitle:@"Standard"];
  [[sorting lastItem] setRepresentedObject:@""];
  for (NSString *name in allLanguages) {
    NSString *identifier = LanguageLocale(name);
    if (![identifier length] || [sorting indexOfItemWithRepresentedObject:identifier] >= 0) continue;
    [sorting addItemWithTitle:LanguageName(name)];
    [[sorting lastItem] setRepresentedObject:identifier];
  }
  [self refreshLanguage];
}

- (void)refreshLanguage
{
  [languageList reloadData];
  NSInteger index = [sorting indexOfItemWithRepresentedObject:Global(@"AppleCollationOrder") ?: @""];
  [sorting selectItemAtIndex:MAX(index, 0)];
  NSString *preferred = [languages count] ? LanguageName([languages objectAtIndex:0]) : @"English";
  NSString *preferredCode = [LanguageLocale([languages firstObject]) componentsSeparatedByString:@"_"][0];
  NSString *regionCode = [FormatLocale() objectForKey:NSLocaleLanguageCode];
  [regionNotice setStringValue:[preferredCode isEqual:regionCode] ? @"" :
    [NSString stringWithFormat:@"Your preferred language (%@) is different from the language used for date, time and number formats.", preferred]];
}

- (void)saveLanguages
{
  Save(@"NSLanguages", languages);
  if (region) [self changeShowAll:showAllRegions];
  [languageNotice setStringValue:@"Changes take effect in applications the next time you open them. Log out and in again to update the desktop."];
  [self refreshLanguage];
}

- (void)changeSorting:(id)sender
{
  NSString *name = [[sender selectedItem] representedObject];
  Save(@"AppleCollationOrder", [name length] ? name : nil);
}

- (void)endPanel:(NSButton *)sender { [NSApp stopModalWithCode:[sender tag]]; }

- (NSPanel *)editingPanel:(NSString *)title size:(NSSize)size
{
  NSPanel *panel = [[[NSPanel alloc] initWithContentRect:NSMakeRect(0, 0, size.width, size.height)
                               styleMask:NSTitledWindowMask backing:NSBackingStoreBuffered defer:NO] autorelease];
  [panel setTitle:title];
  NSButton *cancel = Button([panel contentView], NSMakeRect(size.width-174, 10, 76, 26), @"Cancel", self, @selector(endPanel:));
  [cancel setTag:NSModalResponseCancel]; [cancel setKeyEquivalent:@"\e"];
  NSButton *ok = Button([panel contentView], NSMakeRect(size.width-88, 10, 76, 26), @"OK", self, @selector(endPanel:));
  [ok setTag:NSModalResponseOK]; [ok setKeyEquivalent:@"\r"];
  [panel setDefaultButtonCell:[ok cell]];
  return panel;
}

- (void)editLanguages:(id)sender
{
  editedLanguages = [languages mutableCopy];
  NSPanel *panel = [self editingPanel:@"Languages" size:NSMakeSize(386, 387)];
  NSView *content = [panel contentView];
  Label(content, NSMakeRect(20, 350, 350, 20), @"Select the items you want in the Languages list:", NO);
  languageEditor = Table(content, NSMakeRect(20, 52, 346, 290), self, [NSTableView class]);
  [languageEditor setHeaderView:nil];
  [languageEditor setDrawsGrid:NO];
  Column(languageEditor, @"on", @"", 36, YES, YES);
  Column(languageEditor, @"language", @"", 282, NO, NO);
  [languageEditor reloadData];
  [panel center];
  if ([NSApp runModalForWindow:panel] == NSModalResponseOK && [editedLanguages count]) {
    [languages setArray:editedLanguages];
    [self saveLanguages];
  }
  [panel orderOut:self];
  languageEditor = nil;
  [editedLanguages release]; editedLanguages = nil;
}

- (void)buildTextPage:(NSView *)page
{
  Label(page, NSMakeRect(20, 427, 276, 20), @"Symbol and Text Substitution", NO);
  replacementList = Table(page, ListFrame, self, [NSTableView class]);
  Column(replacementList, @"on", @"On", 30, YES, YES);
  Column(replacementList, @"replace", @"Replace", 111, YES, NO);
  Column(replacementList, @"with", @"With", 112, YES, NO);
  [replacementList reloadData];
  Button(page, NSMakeRect(20, 18, 27, 26), @"+", self, @selector(addReplacement:));
  removeReplacement = Button(page, NSMakeRect(47, 18, 27, 26), @"−", self, @selector(removeReplacement:));
  [removeReplacement setEnabled:NO];
  Button(page, NSMakeRect(165, 18, 131, 26), @"Restore Defaults", self, @selector(restoreReplacements:));
  [Label(page, NSMakeRect(310, 394, 92, 20), @"Spelling:", NO) setAlignment:NSRightTextAlignment];
  spelling = Popup(page, NSMakeRect(406, 390, 196, 26), @[@"Automatic by Language"], self, @selector(changeTextOption:));
  NSArray *spellLanguages = [[NSSpellChecker sharedSpellChecker] availableLanguages];
  if ([spellLanguages count]) [spelling addItemsWithTitles:spellLanguages];
  [Label(page, NSMakeRect(310, 354, 92, 20), @"Word Break:", NO) setAlignment:NSRightTextAlignment];
  wordBreak = Popup(page, NSMakeRect(406, 350, 196, 26), @[@"Standard", @"Japanese", @"Chinese"], self, @selector(changeTextOption:));
  [Label(page, NSMakeRect(310, 315, 92, 20), @"Smart Quotes:", YES) setAlignment:NSRightTextAlignment];
  doubleQuotes = Popup(page, NSMakeRect(406, 311, 135, 26),
                        @[@"“abc”", @"„abc“", @"„abc”", @"”abc”", @"« abc »", @"«abc»", @"»abc«", @"\"abc\""], self, @selector(changeTextOption:));
  singleQuotes = Popup(page, NSMakeRect(406, 279, 135, 26),
                        @[@"‘abc’", @"‚abc‘", @"‚abc’", @"’abc’", @"‹ abc ›", @"‹abc›", @"›abc‹", @"'abc'"], self, @selector(changeTextOption:));
  [spelling selectItemWithTitle:Global(@"NSPreferredSpellLanguage") ?: @"Automatic by Language"];
  [wordBreak selectItemWithTitle:[Global(@"AppleTextBreakLocale") isEqual:@"ja"] ? @"Japanese" : [Global(@"AppleTextBreakLocale") isEqual:@"zh_Hans"] ? @"Chinese" : @"Standard"];
  [doubleQuotes selectItemWithTitle:Global(@"NSPreferredDoubleQuote") ?: @"“abc”"];
  [singleQuotes selectItemWithTitle:Global(@"NSPreferredSingleQuote") ?: @"‘abc’"];
}

- (void)changeTextOption:(NSPopUpButton *)sender
{
  NSString *key = sender == spelling ? @"NSPreferredSpellLanguage" : sender == wordBreak ? @"AppleTextBreakLocale" :
                  sender == doubleQuotes ? @"NSPreferredDoubleQuote" : @"NSPreferredSingleQuote";
  NSString *title = [sender titleOfSelectedItem];
  if ((sender == spelling || sender == wordBreak) && [sender indexOfSelectedItem] == 0) title = nil;
  if (sender == wordBreak && title) title = [title isEqual:@"Japanese"] ? @"ja" : @"zh_Hans";
  Save(key, title);
  if (sender == spelling && title) [[NSSpellChecker sharedSpellChecker] setLanguage:title];
}

- (void)saveReplacements { Save(ReplacementKey, replacements); }

- (void)addReplacement:(id)sender
{
  [[replacementList window] endEditingFor:nil];
  [replacements addObject:@{@"on":@YES, @"replace":@"", @"with":@""}];
  [replacementList reloadData];
  NSInteger row = [replacements count]-1;
  [replacementList selectRowIndexes:[NSIndexSet indexSetWithIndex:row] byExtendingSelection:NO];
  [replacementList scrollRowToVisible:row];
  [replacementList editColumn:1 row:row withEvent:nil select:YES];
}

- (void)removeReplacement:(id)sender
{
  [[replacementList window] endEditingFor:nil];
  NSInteger row = [replacementList selectedRow];
  if (row < 0 || row >= [replacements count]) return;
  [replacements removeObjectAtIndex:row];
  [replacementList reloadData];
  [self saveReplacements];
}

- (void)restoreReplacements:(id)sender
{
  if (NSRunAlertPanel(@"Restore Defaults", @"Replace your substitutions with the default list?", @"Restore", @"Cancel", nil) != NSAlertDefaultReturn) return;
  [[replacementList window] endEditingFor:nil];
  [replacements setArray:[NSSpellChecker defaultTextReplacementItems]];
  [replacementList reloadData];
  [self saveReplacements];
}

static void FillRegions(NSPopUpButton *popup, BOOL all, NSArray *preferred)
{
  [popup removeAllItems];
  NSLocale *display = [[[NSLocale alloc] initWithLocaleIdentifier:@"en_US"] autorelease];
  NSMutableSet *codes = [NSMutableSet set];
  for (NSString *language in preferred) {
    NSString *code = [LanguageLocale(language) componentsSeparatedByString:@"_"][0];
    if ([code length]) [codes addObject:code];
  }
  NSMutableDictionary *items = [NSMutableDictionary dictionary];
  for (NSString *identifier in [NSLocale availableLocaleIdentifiers]) {
    NSLocale *locale = [[[NSLocale alloc] initWithLocaleIdentifier:identifier] autorelease];
    NSString *country = [locale objectForKey:NSLocaleCountryCode];
    if (![country length]) continue;
    NSString *code = [locale objectForKey:NSLocaleLanguageCode];
    if (!all && ![codes containsObject:code] && ![identifier isEqual:RegionID()]) continue;
    NSString *title = [display displayNameForKey:NSLocaleIdentifier value:identifier] ?: identifier;
    [items setObject:identifier forKey:title];
  }
  for (NSString *title in [[items allKeys] sortedArrayUsingSelector:@selector(localizedCaseInsensitiveCompare:)]) {
    [popup addItemWithTitle:title];
    [[popup lastItem] setRepresentedObject:[items objectForKey:title]];
  }
  NSInteger index = [popup indexOfItemWithRepresentedObject:RegionID()];
  if (index < 0) {
    [popup insertItemWithTitle:RegionID() atIndex:0];
    [[popup itemAtIndex:0] setRepresentedObject:RegionID()];
    index = 0;
  }
  [popup selectItemAtIndex:index];
}

- (NSMutableArray *)examplesIn:(NSView *)page title:(NSString *)title frame:(NSRect)frame count:(NSInteger)count
{
  Label(page, NSMakeRect(frame.origin.x, NSMaxY(frame)+4, frame.size.width, 20), title, NO);
  NSBox *box = [[[NSBox alloc] initWithFrame:frame] autorelease];
  [box setTitlePosition:NSNoTitle];
  [box setBorderType:NSBezelBorder];
  [page addSubview:box];
  NSView *content = [box contentView];
  NSMutableArray *fields = [NSMutableArray array];
  CGFloat line = (NSHeight([content bounds])-10)/count;
  for (NSInteger i=0; i<count; i++) {
    NSTextField *field = Label(content, NSMakeRect(5, NSHeight([content bounds])-5-(i+1)*line,
                                                   NSWidth([content bounds])-10, line), @"", NO);
    [fields addObject:field];
  }
  return fields;
}

- (void)buildFormatsPage:(NSView *)page
{
  [Label(page, NSMakeRect(47, 418, 60, 20), @"Region:", NO) setAlignment:NSRightTextAlignment];
  region = Popup(page, NSMakeRect(109, 414, 287, 26), @[], self, @selector(changeRegion:));
  showAllRegions = PrefsCheckbox(page, NSMakeRect(417, 415, 172, 24), @"Show all regions", self, @selector(changeShowAll:));
  FillRegions(region, NO, languages);
  dateExamples = [[self examplesIn:page title:@"Dates" frame:NSMakeRect(17, 270, 298, 115) count:4] retain];
  [Label(page, NSMakeRect(360, 363, 72, 20), @"Calendar:", NO) setAlignment:NSRightTextAlignment];
  calendar = Popup(page, NSMakeRect(438, 359, 165, 26), CalendarNames(), self, @selector(changeFormatOption:));
  [Label(page, NSMakeRect(332, 335, 100, 20), @"First weekday:", YES) setAlignment:NSRightTextAlignment];
  firstDay = Popup(page, NSMakeRect(438, 331, 165, 26), @[@"Sunday", @"Monday", @"Tuesday", @"Wednesday", @"Thursday", @"Friday", @"Saturday"], self, @selector(changeFormatOption:));
  NSButton *dates = Button(page, NSMakeRect(486, 270, 117, 26), @"Customize…", self, @selector(customizeFormats:));
  [dates setTag:0];
  timeExamples = [[self examplesIn:page title:@"Times" frame:NSMakeRect(17, 154, 298, 90) count:4] retain];
  NSButton *times = Button(page, NSMakeRect(486, 184, 117, 26), @"Customize…", self, @selector(customizeFormats:));
  [times setTag:1];
  numberExamples = [[self examplesIn:page title:@"Numbers" frame:NSMakeRect(17, 54, 298, 75) count:2] retain];
  [Label(page, NSMakeRect(334, 110, 98, 20), @"Currency:", NO) setAlignment:NSRightTextAlignment];
  currency = Popup(page, NSMakeRect(438, 105, 165, 26), [NSLocale commonISOCurrencyCodes], self, @selector(changeFormatOption:));
  NSButton *numbers = Button(page, NSMakeRect(486, 65, 117, 26), @"Customize…", self, @selector(customizeFormats:));
  [numbers setTag:2];
  [Label(page, NSMakeRect(18, 17, 128, 20), @"Measurement units:", YES) setAlignment:NSRightTextAlignment];
  units = Popup(page, NSMakeRect(149, 13, 166, 26), @[@"US", @"Metric"], self, @selector(changeFormatOption:));
  [self refreshFormats];
}

- (NSDateFormatter *)formatterForStyle:(NSDateFormatterStyle)style time:(BOOL)time
{
  NSDateFormatter *formatter = [[[NSDateFormatter alloc] init] autorelease];
  [formatter setLocale:FormatLocale()];
  [formatter setDateStyle:time ? NSDateFormatterNoStyle : style];
  [formatter setTimeStyle:time ? style : NSDateFormatterNoStyle];
  NSDictionary *custom = Global(time ? @"AppleICUTimeFormatStrings" : @"AppleICUDateFormatStrings");
  NSString *format = [custom objectForKey:[NSString stringWithFormat:@"%ld", (long)style]];
  if ([format length]) [formatter setDateFormat:format];
  return formatter;
}

- (NSNumberFormatter *)numberFormatter:(BOOL)isCurrency
{
  NSNumberFormatter *formatter = [[[NSNumberFormatter alloc] init] autorelease];
  [formatter setLocale:FormatLocale()];
  [formatter setNumberStyle:isCurrency ? NSNumberFormatterCurrencyStyle : NSNumberFormatterDecimalStyle];
  [formatter setUsesGroupingSeparator:YES];
  NSDictionary *symbols = Global(@"AppleICUNumberSymbols");
  NSString *decimal = [symbols objectForKey:isCurrency ? @"currencyDecimal" : @"decimal"];
  NSString *group = [symbols objectForKey:isCurrency ? @"currencyGroup" : @"group"];
  if ([decimal length]) {
    if (isCurrency) [formatter setCurrencyDecimalSeparator:decimal]; else [formatter setDecimalSeparator:decimal];
  }
  if ([group length]) {
    if (isCurrency) [formatter setCurrencyGroupingSeparator:group]; else [formatter setGroupingSeparator:group];
  }
  return formatter;
}

- (void)refreshFormats
{
  NSLocale *locale = FormatLocale();
  NSDate *now = [NSDate date];
  for (NSUInteger i=0; i<[Styles() count]; i++) {
    NSDateFormatterStyle style = [[Styles() objectAtIndex:i] integerValue];
    [[dateExamples objectAtIndex:i] setStringValue:[[self formatterForStyle:style time:NO] stringFromDate:now] ?: @""];
    [[timeExamples objectAtIndex:i] setStringValue:[[self formatterForStyle:style time:YES] stringFromDate:now] ?: @""];
  }
  [[numberExamples objectAtIndex:0] setStringValue:[[self numberFormatter:NO] stringFromNumber:@1234567.89] ?: @""];
  [[numberExamples objectAtIndex:1] setStringValue:[[self numberFormatter:YES] stringFromNumber:@1234567.89] ?: @""];
  NSString *calendarID = [[locale objectForKey:NSLocaleCalendar] calendarIdentifier];
  NSUInteger index = [CalendarIDs() indexOfObject:calendarID ?: @"gregorian"];
  [calendar selectItemAtIndex:index == NSNotFound ? 0 : index];
  NSCalendar *localeCalendar = [locale objectForKey:NSLocaleCalendar];
  NSUInteger first = [Global(@"NXTFirstWeekday") unsignedIntegerValue] ?: [localeCalendar firstWeekday];
  [firstDay selectItemAtIndex:first >= 1 && first <= 7 ? first-1 : 0];
  [currency selectItemWithTitle:[locale objectForKey:NSLocaleCurrencyCode] ?: @"USD"];
  NSString *measurement = Global(@"NSMeasurementUnit");
  BOOL metric = measurement ? ![measurement isEqual:@"Inches"] : [[locale objectForKey:NSLocaleUsesMetricSystem] boolValue];
  [units selectItemAtIndex:metric ? 1 : 0];
}

- (void)changeShowAll:(id)sender { FillRegions(region, [sender state] == NSOnState, languages); }

- (void)changeRegion:(id)sender
{
  NSString *name = [[region selectedItem] representedObject];
  if (!name) return;
  NSLocale *locale = [[[NSLocale alloc] initWithLocaleIdentifier:name] autorelease];
  BOOL metric = [[locale objectForKey:NSLocaleUsesMetricSystem] boolValue];
  SaveGlobals(@{@"Locale":name, @"NSMeasurementUnit":metric ? @"Centimeters" : @"Inches"},
              @[@"NXTFirstWeekday", @"AppleICUDateFormatStrings", @"AppleICUTimeFormatStrings", @"AppleICUNumberSymbols"]);
  [self refreshFormats];
}

- (void)changeFormatOption:(NSPopUpButton *)sender
{
  if (sender == calendar || sender == currency) {
    NSString *calendarID = sender == calendar ? [CalendarIDs() objectAtIndex:[sender indexOfSelectedItem]]
      : [[FormatLocale() objectForKey:NSLocaleCalendar] calendarIdentifier];
    NSString *currencyID = sender == currency ? [sender titleOfSelectedItem] : [FormatLocale() objectForKey:NSLocaleCurrencyCode];
    Save(@"Locale", [NSString stringWithFormat:@"%@@calendar=%@;currency=%@", RegionID(), calendarID ?: @"gregorian", currencyID ?: @"USD"]);
  } else if (sender == firstDay) Save(@"NXTFirstWeekday", @([sender indexOfSelectedItem]+1));
  else Save(@"NSMeasurementUnit", [sender indexOfSelectedItem] == 0 ? @"Inches" : @"Centimeters");
  [self refreshFormats];
}

- (void)customizeFormats:(NSButton *)sender
{
  NSInteger group = [sender tag];
  NSPanel *panel = [self editingPanel:@[@"Date Formats", @"Time Formats", @"Number Formats"][group] size:NSMakeSize(415, 240)];
  NSView *content = [panel contentView];
  NSMutableArray *fields = [NSMutableArray array];
  NSArray *labels = group == 2 ? @[@"Decimal", @"Thousands", @"Currency decimal", @"Currency thousands"] : [[StyleNames() reverseObjectEnumerator] allObjects];
  NSArray *styleOrder = [[Styles() reverseObjectEnumerator] allObjects];
  NSArray *keys = @[@"decimal", @"group", @"currencyDecimal", @"currencyGroup"];
  NSNumberFormatter *number = [self numberFormatter:NO], *money = [self numberFormatter:YES];
  NSArray *values = @[[number decimalSeparator] ?: @".", [number groupingSeparator] ?: @",", [money currencyDecimalSeparator] ?: @".", [money currencyGroupingSeparator] ?: @","];
  Label(content, NSMakeRect(16, 207, 380, 20), group == 2 ? @"Choose the separators used in numbers and currency." : @"Edit the date or time patterns for each format.", YES);
  for (NSUInteger i=0; i<4; i++) {
    Label(content, NSMakeRect(18, 177-i*35, 132, 22), [labels objectAtIndex:i], NO);
    NSTextField *field = [[[NSTextField alloc] initWithFrame:NSMakeRect(155, 176-i*35, 241, 24)] autorelease];
    NSString *value = group == 2 ? [values objectAtIndex:i] : [[self formatterForStyle:[[styleOrder objectAtIndex:i] integerValue] time:group == 1] dateFormat];
    [field setStringValue:value ?: @""];
    [content addSubview:field]; [fields addObject:field];
  }
  [panel center];
  while ([NSApp runModalForWindow:panel] == NSModalResponseOK) {
    [panel makeFirstResponder:nil];
    NSArray *strings = [fields valueForKey:@"stringValue"];
    if ([strings containsObject:@""] || (group == 2 && ([[strings objectAtIndex:0] isEqual:[strings objectAtIndex:1]] || [[strings objectAtIndex:2] isEqual:[strings objectAtIndex:3]]))) {
      NSRunAlertPanel(@"Invalid Format", @"Enter a nonempty format. Decimal and thousands separators must be different.", @"OK", nil, nil);
      continue;
    }
    if (group != 2) {
      BOOL valid = YES;
      for (NSString *pattern in strings) {
        NSDateFormatter *test = [[[NSDateFormatter alloc] init] autorelease];
        [test setLocale:FormatLocale()];
        [test setDateFormat:pattern];
        if (![[test stringFromDate:[NSDate date]] length]) { valid = NO; break; }
      }
      if (!valid) {
        NSRunAlertPanel(@"Invalid Format", @"The formatter could not use one of the patterns.", @"OK", nil, nil);
        continue;
      }
      NSMutableArray *styleKeys = [NSMutableArray array];
      for (NSNumber *style in styleOrder) [styleKeys addObject:[style stringValue]];
      keys = styleKeys;
    }
    Save(@[@"AppleICUDateFormatStrings", @"AppleICUTimeFormatStrings", @"AppleICUNumberSymbols"][group],
         [NSDictionary dictionaryWithObjects:strings forKeys:keys]);
    [self refreshFormats];
    break;
  }
  [panel orderOut:self];
}

- (NSDictionary *)inputRequest:(NSArray *)arguments
{
  NSString *path = [[NSBundle bundleForClass:[self class]] pathForResource:@"input-sources" ofType:@"py"];
  NSTask *task = [[[NSTask alloc] init] autorelease];
  NSPipe *pipe = [NSPipe pipe];
  [task setLaunchPath:@"/usr/bin/python3"];
  if (!path) return @{@"error":@"Input method support is unavailable."};
  [task setArguments:[@[path] arrayByAddingObjectsFromArray:arguments ?: @[]]];
  [task setStandardOutput:pipe];
  @try {
    [task launch];
    NSData *data = [[pipe fileHandleForReading] readDataToEndOfFile];
    [task waitUntilExit];
    id result = [NSPropertyListSerialization propertyListWithData:data options:NSPropertyListImmutable format:NULL error:NULL];
    if ([result isKindOfClass:[NSDictionary class]]) return result;
  } @catch (NSException *exception) { NSLog(@"Input sources: %@", exception); }
  return @{@"error":@"The input method service is unavailable."};
}

- (void)readInputSources:(NSArray *)arguments
{
  NSAutoreleasePool *pool = [[NSAutoreleasePool alloc] init];
  NSDictionary *result = [self inputRequest:arguments];
  NSString *error = [result objectForKey:@"error"];
  if (error && [arguments count]) result = [self inputRequest:nil];
  [self performSelectorOnMainThread:@selector(receiveInputSources:)
                         withObject:@[result, error ?: @""] waitUntilDone:NO];
  [pool drain];
}

- (void)updateInputSources:(NSArray *)arguments
{
  if (sourceWorking) return;
  sourceWorking = YES;
  [sourceScope setEnabled:NO]; [inputIndicator setEnabled:NO];
  [keyboardShortcuts setEnabled:NO]; [currentSource setEnabled:NO];
  [sourceList reloadData];
  [sourceNotice setStringValue:[arguments count] ? @"Updating input sources…" : @"Reading input sources…"];
  [NSThread detachNewThreadSelector:@selector(readInputSources:) toTarget:self withObject:arguments];
}

- (void)receiveInputSources:(NSArray *)response
{
  sourceWorking = NO;
  NSDictionary *result = [response objectAtIndex:0];
  NSString *error = [response objectAtIndex:1];
  [sourceState release]; sourceState = [result copy];
  BOOL available = ![result objectForKey:@"error"];
  [sourceScope setEnabled:available]; [inputIndicator setEnabled:available];
  [keyboardShortcuts setEnabled:available]; [currentSource setEnabled:available];
  [sourceScope selectCellAtRow:[[result objectForKey:@"globalSource"] boolValue] ? 0 : 1 column:0];
  [toggleShortcut setStringValue:[NSString stringWithFormat:@"Select previous input source:   %@", [self shortcutTitle:[result objectForKey:@"toggle"]]]];
  [nextShortcut setStringValue:[NSString stringWithFormat:@"Select next input source:       %@", [self shortcutTitle:[result objectForKey:@"next"]]]];
  [currentSource removeAllItems];
  for (NSString *name in [result objectForKey:@"enabled"]) {
    NSUInteger i = [SourceIDs() indexOfObject:name];
    if (i == NSNotFound) continue;
    [currentSource addItemWithTitle:[SourceNames() objectAtIndex:i]];
    [[currentSource lastItem] setRepresentedObject:name];
  }
  NSInteger selected = [currentSource indexOfItemWithRepresentedObject:[result objectForKey:@"current"] ?: @""];
  if (selected >= 0) [currentSource selectItemAtIndex:selected];
  [inputIndicator setState:[[result objectForKey:@"indicator"] boolValue] ? NSOnState : NSOffState];
  [sourceNotice setStringValue:[error length] ? error : [result objectForKey:@"error"] ?: @""];
  [sourceList reloadData];
}

- (void)buildInputPage:(NSView *)page
{
  Label(page, NSMakeRect(20, 427, 276, 20), @"Select input methods to use.", NO);
  sourceList = Table(page, ListFrame, self, [NSTableView class]);
  Column(sourceList, @"on", @"On", 30, YES, YES);
  Column(sourceList, @"source", @"Input Source", 224, NO, NO);
  sourceSearch = [[[NSSearchField alloc] initWithFrame:NSMakeRect(20, 18, 276, 26)] autorelease];
  [sourceSearch setTarget:self]; [sourceSearch setAction:@selector(filterSources:)];
  [[sourceSearch cell] setSendsWholeSearchString:NO];
  [[sourceSearch cell] setSendsSearchStringImmediately:YES];
  [page addSubview:sourceSearch];
  visibleSources = [SourceIDs() copy];
  [sourceList reloadData];
  Label(page, NSMakeRect(306, 403, 296, 20), @"Input source shortcuts", NO);
  toggleShortcut = Label(page, NSMakeRect(306, 378, 296, 19), @"", YES);
  nextShortcut = Label(page, NSMakeRect(306, 355, 296, 19), @"", YES);
  keyboardShortcuts = Button(page, NSMakeRect(438, 319, 164, 26), @"Keyboard Shortcuts…", self, @selector(editInputShortcuts:));
  Label(page, NSMakeRect(306, 298, 296, 20), @"Input source options", NO);
  NSButtonCell *radio = [[[NSButtonCell alloc] init] autorelease];
  [radio setButtonType:NSRadioButton];
  [radio setFont:[NSFont systemFontOfSize:12]];
  sourceScope = [[[NSMatrix alloc] initWithFrame:NSMakeRect(306, 248, 296, 46) mode:NSRadioModeMatrix
                                          prototype:radio numberOfRows:2 numberOfColumns:1] autorelease];
  [sourceScope setCellSize:NSMakeSize(296, 23)];
  [sourceScope setIntercellSpacing:NSZeroSize];
  [[sourceScope cellAtRow:0 column:0] setTitle:@"Use the same one in all documents"];
  [[sourceScope cellAtRow:1 column:0] setTitle:@"Allow a different one for each document"];
  [sourceScope setTarget:self]; [sourceScope setAction:@selector(changeInputScope:)];
  [page addSubview:sourceScope];
  Label(page, NSMakeRect(306, 210, 296, 20), @"Current input source:", NO);
  currentSource = Popup(page, NSMakeRect(306, 180, 296, 26), @[], self, @selector(selectInputSource:));
  inputIndicator = PrefsCheckbox(page, NSMakeRect(306, 18, 296, 26), @"Show input source when switching", self, @selector(changeInputIndicator:));
  sourceNotice = Label(page, NSMakeRect(306, 72, 296, 90), @"", YES);
}

- (void)filterSources:(id)sender
{
  NSString *query = [sourceSearch stringValue];
  NSMutableArray *match = [NSMutableArray array];
  NSArray *aliases = @[@"US American English", @"中文 简体中文 雾凇拼音 Rime", @"Japanese 日本語 Mozc"];
  for (NSUInteger i=0; i<[SourceIDs() count]; i++)
    if (![query length] || [[SourceNames() objectAtIndex:i] rangeOfString:query options:NSCaseInsensitiveSearch].location != NSNotFound ||
        [[aliases objectAtIndex:i] rangeOfString:query options:NSCaseInsensitiveSearch].location != NSNotFound)
      [match addObject:[SourceIDs() objectAtIndex:i]];
  [visibleSources release]; visibleSources = [match copy];
  [sourceList reloadData];
}
- (void)changeInputScope:(id)sender
{ [self updateInputSources:@[@"global", [sender selectedRow] == 0 ? @"yes" : @"no"]]; }
- (void)changeInputIndicator:(id)sender
{ [self updateInputSources:@[@"indicator", [sender state] == NSOnState ? @"yes" : @"no"]]; }

- (NSString *)shortcutTitle:(NSString *)shortcut
{
  if (![shortcut length]) return @"—";
  NSString *title = [shortcut stringByReplacingOccurrencesOfString:@"Alt+" withString:@"⌘"];
  title = [title stringByReplacingOccurrencesOfString:@"Super+" withString:@"⌥"];
  title = [title stringByReplacingOccurrencesOfString:@"Control+" withString:@"⌃"];
  title = [title stringByReplacingOccurrencesOfString:@"Shift+" withString:@"⇧"];
  return [title stringByReplacingOccurrencesOfString:@"space" withString:@"Space"];
}

- (void)selectInputSource:(NSPopUpButton *)sender
{
  NSString *name = [[sender selectedItem] representedObject];
  if (name) {
    // Fcitx activates a source in the focused input context. Establish one
    // before selecting from a page that may have just been opened.
    [sourceSearch selectText:nil];
    [self updateInputSources:@[@"select", name]];
  }
}

- (void)editInputShortcuts:(id)sender
{
  NSPanel *panel = [self editingPanel:@"Input Source Shortcuts" size:NSMakeSize(410, 146)];
  NSView *content = [panel contentView];
  NSMutableArray *choices = [NSMutableArray arrayWithArray:@[@"Alt+space", @"Alt+Super+space", @"Control+space", @"Control+Shift+space", @"Alt+Shift+space", @"Super+space"]];
  for (NSString *key in @[@"toggle", @"next"]) {
    NSString *shortcut = [sourceState objectForKey:key];
    if ([shortcut length] && ![choices containsObject:shortcut]) [choices addObject:shortcut];
  }
  NSMutableArray *titles = [NSMutableArray array];
  for (NSString *choice in choices) [titles addObject:[self shortcutTitle:choice]];
  Label(content, NSMakeRect(16, 105, 235, 20), @"Select previous input source:", NO);
  Label(content, NSMakeRect(16, 69, 235, 20), @"Select next input source:", NO);
  NSPopUpButton *previous = Popup(content, NSMakeRect(252, 102, 142, 26), titles, nil, NULL);
  NSPopUpButton *next = Popup(content, NSMakeRect(252, 66, 142, 26), titles, nil, NULL);
  [previous selectItemWithTitle:[self shortcutTitle:[sourceState objectForKey:@"toggle"]]];
  [next selectItemWithTitle:[self shortcutTitle:[sourceState objectForKey:@"next"]]];
  if ([previous indexOfSelectedItem] == [next indexOfSelectedItem]) [next selectItemAtIndex:1];
  [panel center];
  while ([NSApp runModalForWindow:panel] == NSModalResponseOK) {
    if ([previous indexOfSelectedItem] == [next indexOfSelectedItem]) {
      NSRunAlertPanel(@"Input Source Shortcuts", @"Choose two different shortcuts.", @"OK", nil, nil);
      continue;
    }
    [self updateInputSources:@[@"shortcuts", [choices objectAtIndex:[previous indexOfSelectedItem]], [choices objectAtIndex:[next indexOfSelectedItem]]]];
    break;
  }
  [panel orderOut:self];
}

- (NSView *)view
{
  if (!view) {
    NSBundle *bundle = [NSBundle bundleForClass:[self class]];
    NSArray *saved = Global(@"NSLanguages");
    if (![saved isKindOfClass:[NSArray class]] || ![saved count]) {
      NSMutableArray *initial = [NSMutableArray arrayWithArray:[NSUserDefaults userLanguages] ?: @[@"English"]];
      for (NSString *name in [NSArray arrayWithContentsOfFile:[bundle pathForResource:@"languages" ofType:@"list"]])
        if (![initial containsObject:name]) [initial addObject:name];
      saved = initial;
    }
    languages = [[NSMutableArray alloc] initWithArray:saved];
    NSMutableSet *supported = [NSMutableSet setWithArray:AvailableLanguages()];
    [supported addObjectsFromArray:languages];
    allLanguages = [[[supported allObjects] sortedArrayUsingSelector:@selector(localizedCaseInsensitiveCompare:)] retain];
    NSArray *items = Global(ReplacementKey);
    replacements = [[NSMutableArray alloc] initWithArray:[items isKindOfClass:[NSArray class]] ? items : [NSSpellChecker defaultTextReplacementItems]];
    view = [[NSView alloc] initWithFrame:NSMakeRect(0, 0, PrefsPaneWidth, 508)];
    tabs = PrefsTabs(view, 13);
    [self buildLanguagePage:PrefsTab(tabs, @"Language")];
    [self buildTextPage:PrefsTab(tabs, @"Text")];
    [self buildFormatsPage:PrefsTab(tabs, @"Formats")];
    [self buildInputPage:PrefsTab(tabs, @"Input Sources")];
    [tabs setDelegate:self];
  }
  return view;
}

- (void)setPaneWindow:(NSWindow *)window
{
  if (window && [[[tabs selectedTabViewItem] identifier] isEqual:@"Input Sources"]) [self updateInputSources:nil];
}

- (void)tabView:(NSTabView *)tabView didSelectTabViewItem:(NSTabViewItem *)item
{
  if ([[item identifier] isEqual:@"Input Sources"]) [self updateInputSources:nil];
  else if ([[item identifier] isEqual:@"Language"]) [self refreshLanguage];
  else if ([[item identifier] isEqual:@"Formats"]) [self refreshFormats];
}

- (NSInteger)numberOfRowsInTableView:(NSTableView *)table
{
  if (table == languageList) return [languages count];
  if (table == languageEditor) return [allLanguages count];
  if (table == replacementList) return [replacements count];
  return [visibleSources count];
}

- (id)tableView:(NSTableView *)table objectValueForTableColumn:(NSTableColumn *)column row:(NSInteger)row
{
  NSString *key = [column identifier];
  if (table == languageList) return LanguageName([languages objectAtIndex:row]);
  if (table == languageEditor) {
    NSString *name = [allLanguages objectAtIndex:row];
    return [key isEqual:@"on"] ? @([editedLanguages containsObject:name]) : LanguageName(name);
  }
  if (table == replacementList) return [[replacements objectAtIndex:row] objectForKey:key];
  NSString *name = [visibleSources objectAtIndex:row];
  if ([key isEqual:@"on"]) return @([[sourceState objectForKey:@"enabled"] containsObject:name] || [name isEqual:@"keyboard-us"]);
  return [SourceNames() objectAtIndex:[SourceIDs() indexOfObject:name]];
}

- (BOOL)tableView:(NSTableView *)table shouldEditTableColumn:(NSTableColumn *)column row:(NSInteger)row
{
  if (table == languageList) return NO;
  if (table != sourceList) return [column isEditable];
  NSString *name = [visibleSources objectAtIndex:row];
  return !sourceWorking && [[column identifier] isEqual:@"on"] && ![name isEqual:@"keyboard-us"] && [[sourceState objectForKey:@"available"] containsObject:name];
}

- (void)tableView:(NSTableView *)table willDisplayCell:(id)cell forTableColumn:(NSTableColumn *)column row:(NSInteger)row
{
  if (table == sourceList && [[column identifier] isEqual:@"on"])
    [cell setEnabled:[self tableView:table shouldEditTableColumn:column row:row]];
}

- (void)tableView:(NSTableView *)table setObjectValue:(id)value forTableColumn:(NSTableColumn *)column row:(NSInteger)row
{
  NSString *key = [column identifier];
  if (table == languageEditor) {
    NSString *name = [allLanguages objectAtIndex:row];
    if ([value boolValue]) { if (![editedLanguages containsObject:name]) [editedLanguages addObject:name]; }
    else if ([editedLanguages count] > 1) [editedLanguages removeObject:name];
    [table reloadData];
  } else if (table == replacementList) {
    NSMutableDictionary *item = [NSMutableDictionary dictionaryWithDictionary:[replacements objectAtIndex:row]];
    if ([key isEqual:@"replace"] && [value length]) {
      for (NSUInteger i=0; i<[replacements count]; i++)
        if (i != row && [[[replacements objectAtIndex:i] objectForKey:key] isEqual:value]) { NSBeep(); [table reloadData]; return; }
    }
    [item setObject:value ?: @"" forKey:key];
    [replacements replaceObjectAtIndex:row withObject:item];
    [self saveReplacements];
  } else if (table == sourceList && [self tableView:table shouldEditTableColumn:column row:row]) {
    NSString *name = [visibleSources objectAtIndex:row];
    NSMutableArray *items = [NSMutableArray arrayWithArray:[sourceState objectForKey:@"enabled"] ?: @[]];
    if ([value boolValue]) { if (![items containsObject:name]) [items addObject:name]; }
    else [items removeObject:name];
    [self updateInputSources:[@[@"sources"] arrayByAddingObjectsFromArray:items]];
  }
}

- (void)tableViewSelectionDidChange:(NSNotification *)notification
{
  if ([notification object] == replacementList) [removeReplacement setEnabled:[replacementList selectedRow] >= 0];
}

- (BOOL)tableView:(NSTableView *)table writeRowsWithIndexes:(NSIndexSet *)indices toPasteboard:(NSPasteboard *)pasteboard
{
  if (table != languageList || [indices count] != 1) return NO;
  [pasteboard declareTypes:@[LanguageRow] owner:nil];
  [pasteboard setString:[@([indices firstIndex]) stringValue] forType:LanguageRow];
  return YES;
}

- (NSDragOperation)tableView:(NSTableView *)table validateDrop:(id<NSDraggingInfo>)info proposedRow:(NSInteger)row proposedDropOperation:(NSTableViewDropOperation)operation
{
  if (table != languageList || [info draggingSource] != table) return NSDragOperationNone;
  [table setDropRow:row dropOperation:NSTableViewDropAbove];
  return NSDragOperationMove;
}

- (BOOL)tableView:(NSTableView *)table acceptDrop:(id<NSDraggingInfo>)info row:(NSInteger)row dropOperation:(NSTableViewDropOperation)operation
{
  if (table != languageList || [info draggingSource] != table || row < 0 || row > [languages count]) return NO;
  NSString *number = [[info draggingPasteboard] stringForType:LanguageRow];
  if (!number || [number integerValue] < 0 || [number integerValue] >= [languages count]) return NO;
  NSInteger old = [number integerValue];
  NSString *name = [[[languages objectAtIndex:old] retain] autorelease];
  [languages removeObjectAtIndex:old];
  if (row > old) row--;
  [languages insertObject:name atIndex:row];
  [self saveLanguages];
  [table selectRowIndexes:[NSIndexSet indexSetWithIndex:row] byExtendingSelection:NO];
  return YES;
}
@end
