#import <AppKit/AppKit.h>
#import <DesktopKit/NXTDesktopPicture.h>
#import <SystemKit/OSESessionSettings.h>
#import <SystemKit/OSEScreen.h>
#import <Preferences.h>

@interface DesktopPrefs : NSObject <PrefsModule>
{
  NSView *view;
  NSImageView *preview;
  NSRect previewSlot;
  NSTextField *pictureName, *empty;
  NSPopUpButton *outputs, *placement, *interval;
  NSButton *remove, *rotate, *random, *allDisplays;
  NSColorWell *colorWell;
  NSOutlineView *sources;
  NSMatrix *grid;
  NSScrollView *gallery;
  NSArray *folders, *items, *heads;
  NSDictionary *config;
  NSString *source;
}
- (void)openPath:(NSString *)path;
@end

@interface DesktopPicturePane : NSView
@end
@implementation DesktopPicturePane
- (BOOL)isOpaque { return YES; }
- (void)drawRect:(NSRect)rect
{
  [[NSColor windowBackgroundColor] set];
  NSRectFill(rect);
}
@end

@interface DesktopPictureGallery : NSView
@end
@implementation DesktopPictureGallery
- (BOOL)isFlipped { return YES; }
- (BOOL)isOpaque { return YES; }
- (void)drawRect:(NSRect)rect
{
  [[NSColor textBackgroundColor] set];
  NSRectFill(rect);
}
@end

@interface DesktopPicturePreview : NSImageView
{
  DesktopPrefs *owner;
}
- (void)setOwner:(DesktopPrefs *)pane;
@end
@implementation DesktopPicturePreview
- (void)setOwner:(DesktopPrefs *)pane
{
  owner = pane;
  [self registerForDraggedTypes:@[NSFilenamesPboardType]];
}
- (NSDragOperation)draggingEntered:(id<NSDraggingInfo>)sender
{
  return [[sender draggingPasteboard] availableTypeFromArray:@[NSFilenamesPboardType]] ? NSDragOperationCopy : NSDragOperationNone;
}
- (BOOL)performDragOperation:(id<NSDraggingInfo>)sender
{
  NSString *path = [[[sender draggingPasteboard] propertyListForType:NSFilenamesPboardType] firstObject];
  if (![path isKindOfClass:[NSString class]]) return NO;
  [owner openPath:path];
  return YES;
}
@end

@interface DesktopSourceCell : NSTextFieldCell
@end
@implementation DesktopSourceCell
- (void)drawWithFrame:(NSRect)frame inView:(NSView *)control
{
  NSAttributedString *title = [self attributedStringValue];
  CGFloat height = ceil([title size].height);
  NSRect text = NSMakeRect(NSMinX(frame) + 4, round(NSMidY(frame) - height / 2),
                           MAX(0, NSWidth(frame) - 8), height);
  [title drawInRect:text];
}
@end

@interface DesktopSourceList : NSOutlineView
@end
@implementation DesktopSourceList
- (NSRect)frameOfOutlineCellAtRow:(NSInteger)row
{
  NSRect frame = [super frameOfOutlineCellAtRow:row];
  if (NSIsEmptyRect(frame)) return frame;
  NSString *name = [self isItemExpanded:[self itemAtRow:row]] ? @"common_ArrowDownH" : @"common_ArrowRightH";
  // GNUstep's outline theme draws the disclosure image in a frame five points taller than its image.
  CGFloat height = [[NSImage imageNamed:name] size].height + 5;
  frame.origin.x += 4;
  frame.origin.y = round(NSMidY([self rectOfRow:row]) - height / 2);
  return frame;
}
@end

@interface DesktopPictureCell : NSButtonCell
@end
@implementation DesktopPictureCell
- (void)drawWithFrame:(NSRect)frame inView:(NSView *)control
{
  NSString *item = [self representedObject];
  if (!item) return;
  NSRect rect = NSInsetRect(frame, 3, 3);
  if ([self state] == NSOnState) {
    [[NSColor darkGrayColor] set];
    NSFrameRectWithWidth(frame, 2);
  }
  if ([item hasPrefix:@"#"]) {
    [NXTDesktopColor([item substringFromIndex:1]) set];
    NSRectFill(rect);
    return;
  }
  static NSCache *thumbs;
  if (!thumbs) { thumbs = [NSCache new]; [thumbs setCountLimit:180]; }
  NSImage *image = [thumbs objectForKey:item];
  if (!image) {
    NSSize size = NSMakeSize(2 * NSWidth(rect), 2 * NSHeight(rect));
    image = NXTDesktopPicturePreview(item, @"Fill Screen", @"535374", size, size);
    if (image) [thumbs setObject:image forKey:item];
  }
  if (image) [image drawInRect:rect fromRect:NSZeroRect operation:NSCompositeSourceOver fraction:1 respectFlipped:YES hints:nil];
  else { [[NSColor lightGrayColor] set]; NSFrameRect(rect); }
}
@end

static NSTextField *label(NSView *parent, NSRect frame)
{
  NSTextField *field = [[[NSTextField alloc] initWithFrame:frame] autorelease];
  [field setEditable:NO]; [field setSelectable:NO]; [field setBezeled:NO]; [field setDrawsBackground:NO];
  [field setFont:[NSFont systemFontOfSize:12]];
  [parent addSubview:field];
  return field;
}
static NSButton *button(NSView *parent, NSRect frame, NSString *title, id target, SEL action, BOOL checkbox)
{
  NSButton *control = [[[NSButton alloc] initWithFrame:frame] autorelease];
  if (checkbox) [control setButtonType:NSSwitchButton];
  [control setFont:[NSFont systemFontOfSize:checkbox ? 12 : 14]];
  [control setTitle:title]; [control setTarget:target]; [control setAction:action];
  [parent addSubview:control];
  return control;
}
static NSPopUpButton *popup(NSView *parent, NSRect frame, NSArray *titles, id target, SEL action)
{
  NSPopUpButton *control = [[[NSPopUpButton alloc] initWithFrame:frame pullsDown:NO] autorelease];
  [control setFont:[NSFont systemFontOfSize:12]];
  [control addItemsWithTitles:titles]; [control setTarget:target]; [control setAction:action];
  [parent addSubview:control];
  return control;
}
static NSScrollView *scroll(NSView *parent, NSRect frame)
{
  NSScrollView *control = [[[NSScrollView alloc] initWithFrame:frame] autorelease];
  [control setBorderType:NSBezelBorder];
  [parent addSubview:control];
  return control;
}
static NSString *picturesFolder(void)
{
  NSString *directory = [NSSearchPathForDirectoriesInDomains(NSPicturesDirectory, NSUserDomainMask, YES) firstObject];
  BOOL isDirectory = NO;
  if (directory && [[NSFileManager defaultManager] fileExistsAtPath:directory isDirectory:&isDirectory] && isDirectory)
    return directory;
  return [NSHomeDirectory() stringByAppendingPathComponent:@"Pictures"];
}

@implementation DesktopPrefs
- (NSString *)buttonCaption { return @"Desktop"; }
- (NSImage *)buttonImage
{
  NSString *path = [[NSBundle bundleForClass:[self class]] pathForResource:@"Screen" ofType:@"tiff"];
  return [[[NSImage alloc] initWithContentsOfFile:path] autorelease];
}
- (void)dealloc
{
  [[NSNotificationCenter defaultCenter] removeObserver:self];
  [[NSDistributedNotificationCenter defaultCenter] removeObserver:self];
  [view release]; [items release]; [folders release]; [heads release]; [source release]; [config release];
  [super dealloc];
}
- (NSView *)view
{
  if (view) { [self reloadOutputs]; return view; }
  CGFloat margin = 18, sidebarWidth = 152, gutter = 12;
  CGFloat galleryX = margin + sidebarWidth + gutter, galleryWidth = 566 - galleryX - margin;
  view = [[DesktopPicturePane alloc] initWithFrame:NSMakeRect(0, 0, 566, 434)];
  previewSlot = NSMakeRect(margin, 320, sidebarWidth, 96);
  preview = [[[DesktopPicturePreview alloc] initWithFrame:previewSlot] autorelease];
  [(DesktopPicturePreview *)preview setOwner:self];
  [preview setImageFrameStyle:NSImageFramePhoto]; [preview setImageScaling:NSImageScaleAxesIndependently];
  [view addSubview:preview];
  pictureName = label(view, NSMakeRect(galleryX, 372, 210, 20));
  [pictureName setFont:[NSFont boldSystemFontOfSize:14]];
  placement = popup(view, NSMakeRect(galleryX, 338, 178, 25), NXTDesktopPlacements(), self, @selector(changePlacement:));
  colorWell = [[[NSColorWell alloc] initWithFrame:NSMakeRect(galleryX, 338, 48, 25)] autorelease];
  [colorWell setTarget:self]; [colorWell setAction:@selector(changeColor:)]; [view addSubview:colorWell];
  outputs = popup(view, NSMakeRect(406, 371, 142, 25), @[], self, @selector(changeOutput:));

  NSScrollView *side = scroll(view, NSMakeRect(margin, 108, sidebarWidth, 198));
  sources = [[[DesktopSourceList alloc] initWithFrame:[[side contentView] bounds]] autorelease];
  NSColor *sidebarColor = [[NSColor windowBackgroundColor] blendedColorWithFraction:0.55 ofColor:[NSColor textBackgroundColor]];
  [side setBackgroundColor:sidebarColor]; [sources setBackgroundColor:sidebarColor];
  NSTableColumn *column = [[[NSTableColumn alloc] initWithIdentifier:@"Source"] autorelease];
  DesktopSourceCell *sourceCell = [[[DesktopSourceCell alloc] initTextCell:@""] autorelease];
  [sourceCell setEditable:NO]; [sourceCell setLineBreakMode:NSLineBreakByTruncatingTail]; [column setDataCell:sourceCell];
  [column setWidth:NSWidth([[side contentView] bounds])];
  [sources addTableColumn:column]; [sources setOutlineTableColumn:column]; [sources setHeaderView:nil];
  [sources setIndentationPerLevel:26]; [sources setRowHeight:22];
  [sources setIntercellSpacing:NSZeroSize]; [sources setDrawsGrid:NO]; [sources setAllowsEmptySelection:NO];
  [sources setDataSource:self]; [sources setDelegate:self]; [side setDocumentView:sources];
  gallery = scroll(view, NSMakeRect(galleryX, 108, galleryWidth, 198));
  [gallery setBackgroundColor:[NSColor textBackgroundColor]];
  NSView *sheet = [[[DesktopPictureGallery alloc] initWithFrame:[[gallery contentView] bounds]] autorelease];
  [gallery setDocumentView:sheet];
  DesktopPictureCell *cell = [[[DesktopPictureCell alloc] initImageCell:nil] autorelease];
  grid = [[[NSMatrix alloc] initWithFrame:NSZeroRect mode:NSRadioModeMatrix prototype:cell numberOfRows:0 numberOfColumns:5] autorelease];
  [grid setAllowsEmptySelection:YES]; [grid setDrawsBackground:NO];
  [grid setIntercellSpacing:NSMakeSize(2, 2)]; [grid setTarget:self]; [grid setAction:@selector(selectPicture:)];
  [sheet addSubview:grid];
  empty = label(view, NSMakeRect(galleryX + 8, 193, galleryWidth - 16, 24)); [empty setAlignment:NSCenterTextAlignment];
  [empty setStringValue:@"No pictures in this folder."]; [empty setHidden:YES];
  CGFloat rowHeight = 24, rowStep = 26;
  CGFloat firstRowY = NSMinY([side frame]) - 4 - rowHeight;
  button(view, NSMakeRect(margin, firstRowY, 27, rowHeight), @"+", self, @selector(addFolder:), NO);
  remove = button(view, NSMakeRect(margin + 30, firstRowY, 27, rowHeight), @"−", self, @selector(removeFolder:), NO);
  rotate = button(view, NSMakeRect(galleryX, firstRowY, 111, rowHeight), @"Change picture", self, @selector(changeRotation:), YES);
  NSArray *times = @[@"When logging in", @"When waking from sleep", @"Every 5 seconds", @"Every minute",
                     @"Every 5 minutes", @"Every 15 minutes", @"Every 30 minutes", @"Every hour", @"Every day"];
  interval = popup(view, NSMakeRect(galleryX + 119, firstRowY, 193, rowHeight), times, self, @selector(changeRotation:));
  random = button(view, NSMakeRect(galleryX, firstRowY - rowStep, 147, rowHeight), @"Random order", self, @selector(changeRotation:), YES);

  allDisplays = button(view, NSMakeRect(galleryX, firstRowY - 2 * rowStep, galleryWidth, rowHeight), @"Show this wallpaper on all displays",
                      self, @selector(changeAllDisplays:), YES);

  folders = [[[NSUserDefaults standardUserDefaults] arrayForKey:@"DesktopPictureFolders"] copy];
  [sources reloadData]; [sources expandItem:@"NEXTSPACE"]; [sources expandItem:@"Folders"];
  [self updateSourceScroller];
  [self selectSource:NXTDesktopPictures];
  [[NSNotificationCenter defaultCenter] addObserver:self selector:@selector(screenChanged:) name:OSEScreenDidUpdateNotification object:nil];
  [[NSNotificationCenter defaultCenter] addObserver:self selector:@selector(screenChanged:) name:NSApplicationDidChangeScreenParametersNotification object:nil];
  [[NSDistributedNotificationCenter defaultCenter] addObserver:self selector:@selector(wallpaperChanged:)
    name:@"NXTDesktopPictureDidChange" object:nil];
  [self reloadOutputs];
  return view;
}
- (NSArray *)children:(id)item
{
  if (!item) return @[@"NEXTSPACE", @"Folders"];
  if ([item isEqual:@"NEXTSPACE"]) return @[NXTDesktopPictures, NXTDesktopColors];
  if ([item isEqual:@"Folders"]) return [@[picturesFolder()] arrayByAddingObjectsFromArray:folders ?: @[]];
  return nil;
}
- (NSInteger)outlineView:(NSOutlineView *)list numberOfChildrenOfItem:(id)item { return [[self children:item] count]; }
- (id)outlineView:(NSOutlineView *)list child:(NSInteger)index ofItem:(id)item { return [[self children:item] objectAtIndex:index]; }
- (BOOL)outlineView:(NSOutlineView *)list isItemExpandable:(id)item { return [self children:item] != nil; }
- (BOOL)outlineView:(NSOutlineView *)list shouldSelectItem:(id)item { return ![self outlineView:list isItemExpandable:item]; }
- (void)outlineView:(NSOutlineView *)list willDisplayCell:(id)cell forTableColumn:(NSTableColumn *)column item:(id)item
{
  [cell setFont:[self outlineView:list isItemExpandable:item] ? [NSFont boldSystemFontOfSize:12] : [NSFont systemFontOfSize:12]];
}
- (void)outlineView:(NSOutlineView *)list willDisplayOutlineCell:(id)cell forTableColumn:(NSTableColumn *)column item:(id)item
{
  if (![self outlineView:list isItemExpandable:item]) [cell setImage:nil];
}
- (void)updateSourceScroller
{
  NSScrollView *side = [sources enclosingScrollView];
  CGFloat rowHeight = [sources rowHeight] + [sources intercellSpacing].height;
  [side setHasVerticalScroller:[sources numberOfRows] * rowHeight > [side contentSize].height];
  [[[sources tableColumns] firstObject] setWidth:[side contentSize].width];
}
- (void)outlineViewItemDidExpand:(NSNotification *)note { [self updateSourceScroller]; }
- (void)outlineViewItemDidCollapse:(NSNotification *)note { [self updateSourceScroller]; }
- (id)outlineView:(NSOutlineView *)list objectValueForTableColumn:(NSTableColumn *)col byItem:(id)item
{
  if ([item isEqual:picturesFolder()]) return @"Pictures";
  return [item isAbsolutePath] ? [item lastPathComponent] : item;
}
- (void)outlineViewSelectionDidChange:(NSNotification *)notification
{
  NSInteger row = [sources selectedRow];
  id item = row >= 0 ? [sources itemAtRow:row] : nil;
  if (item && ![self outlineView:sources isItemExpandable:item]) [self browse:item];
}
- (void)selectSource:(NSString *)item
{
  [sources expandItem:[item isAbsolutePath] ? @"Folders" : @"NEXTSPACE"];
  for (NSInteger row = 0; row < [sources numberOfRows]; row++)
    if ([[sources itemAtRow:row] isEqual:item]) {
      [sources selectRowIndexes:[NSIndexSet indexSetWithIndex:row] byExtendingSelection:NO];
      [sources scrollRowToVisible:row];
      break;
    }
  [self browse:item];
}
- (void)browse:(NSString *)item
{
  [item retain]; [source release]; source = item;
  [items release];
  items = [([source isEqual:NXTDesktopColors] ? NXTDesktopPalette() : NXTDesktopPictureFiles(source)) copy];
  NSInteger columns = [source isEqual:NXTDesktopColors] || [items count] > 3 ? 5 : 3;
  NSInteger rows = ([items count] + columns - 1) / columns;
  CGFloat cellHeight = columns == 3 ? 80 : 52, padding = 6;
  CGFloat contentHeight = 2 * padding + rows * cellHeight + MAX(0, rows - 1) * [grid intercellSpacing].height;
  [gallery setHasVerticalScroller:contentHeight > [gallery contentSize].height];
  NSSize area = [gallery contentSize];
  CGFloat cellWidth = floor((area.width - 2 * padding - (columns - 1) * [grid intercellSpacing].width) / columns);
  [grid renewRows:rows columns:columns];
  [grid setCellSize:NSMakeSize(cellWidth, cellHeight)];
  NSString *directory = NXTDesktopPictureDirectory(source);
  NSInteger i = 0;
  for (NSCell *cell in [grid cells]) {
    NSString *name = i < (NSInteger)[items count] ? items[i] : nil;
    NSString *value = !name ? nil : [source isEqual:NXTDesktopColors] ? [@"#" stringByAppendingString:name] :
      [directory stringByAppendingPathComponent:name];
    [cell setRepresentedObject:value]; [cell setEnabled:value != nil];
    i++;
  }
  [grid sizeToCells];
  [[gallery documentView] setFrameSize:NSMakeSize(area.width, MAX(area.height, contentHeight))];
  [grid setFrameOrigin:NSMakePoint(floor((area.width - NSWidth([grid frame])) / 2), padding)];
  [[gallery documentView] scrollPoint:NSZeroPoint]; [empty setHidden:[items count] != 0];
  [remove setEnabled:[folders containsObject:source]];
  [self refreshControls];
}
- (void)reloadOutputs
{
  NSString *selected = [[[outputs titleOfSelectedItem] copy] autorelease];
  NSArray *available = OSERequestSessionSettings(@{@"action":@"state"})[@"heads"];
  NSMutableArray *active = [NSMutableArray array]; NSString *primary = nil;
  for (NSDictionary *head in available) if ([head[@"enabled"] boolValue]) {
    [active addObject:head]; if ([head[@"primary"] boolValue]) primary = head[@"name"];
  }
  [heads release]; heads = [active copy];
  [outputs removeAllItems];
  for (NSDictionary *head in heads) [outputs addItemWithTitle:head[@"name"]];
  [outputs selectItemWithTitle:[outputs indexOfItemWithTitle:selected ?: @""] >= 0 ? selected : primary ?: @""];
  [outputs setHidden:[heads count] < 2];
  [self readSettings];
}
- (void)readSettings
{
  NSString *output = [outputs titleOfSelectedItem];
  NSDictionary *value = output ? OSERequestSessionSettings(@{@"action":@"wallpaper", @"output":output}) : nil;
  [value retain]; [config release]; config = value;
  [self refreshControls];
}
- (void)changeOutput:(id)sender
{
  [self readSettings];
  if (config) [self selectSource:config[@"source"]];
}
- (void)screenChanged:(NSNotification *)notification { [self reloadOutputs]; }
- (void)wallpaperChanged:(NSNotification *)notification
{
  NSString *output = [notification userInfo][@"output"];
  if (![output length] || [output isEqual:[outputs titleOfSelectedItem]]) [self readSettings];
}
- (void)refreshControls
{
  BOOL solid = [config[@"source"] isEqual:NXTDesktopColors];
  NSString *file = config[@"file"], *mode = config[@"placement"];
  [pictureName setStringValue:!config ? @"Desktop picture unavailable" : solid ? @"Solid Color" : [file stringByDeletingPathExtension]];
  [placement setHidden:solid || !config]; if (mode) [placement selectItemWithTitle:mode];
  [allDisplays setEnabled:config != nil]; [allDisplays setState:[config[@"allDisplays"] boolValue]];
  BOOL palette = [source isEqual:NXTDesktopColors];
  [colorWell setHidden:!config || !(palette || solid || [mode isEqual:@"Center"] || [mode isEqual:@"Fit to Screen"])];
  NSRect place = [placement frame];
  [colorWell setFrameOrigin:NSMakePoint(solid ? NSMinX(place) : NSMaxX(place) + 8, NSMinY(place))];
  [colorWell setColor:NXTDesktopColor(config[@"color"])];
  NSInteger index = [outputs indexOfSelectedItem];
  NSDictionary *head = index >= 0 && index < (NSInteger)[heads count] ? heads[index] : nil;
  int w = [head[@"width"] intValue], h = [head[@"height"] intValue];
  NSSize screen = [head[@"transform"] intValue] & 1 ? NSMakeSize(h,w) : NSMakeSize(w,h);
  if (screen.width > 0 && screen.height > 0) {
    NSRect inside = [[preview cell] drawingRectForBounds:previewSlot];
    CGFloat scale = MIN(NSWidth(inside) / screen.width, NSHeight(inside) / screen.height);
    NSSize content = NSMakeSize(screen.width * scale, screen.height * scale);
    CGFloat width = round(content.width + NSWidth(previewSlot) - NSWidth(inside));
    CGFloat height = round(content.height + NSHeight(previewSlot) - NSHeight(inside));
    [preview setFrame:NSMakeRect(NSMinX(previewSlot), round(NSMidY(previewSlot) - height / 2), width, height)];
    NSSize size = NSMakeSize(MAX(1, round(content.width * 2)), MAX(1, round(content.height * 2)));
    NSString *path = solid ? nil : [NXTDesktopPictureDirectory(config[@"source"]) stringByAppendingPathComponent:file ?: @""];
    [preview setImage:config ? NXTDesktopPicturePreview(path, mode, config[@"color"], size, screen) : nil];
  } else [preview setImage:nil];
  [grid deselectAllCells];
  if ([source isEqual:config[@"source"]]) {
    NSUInteger position = [items indexOfObject:solid ? config[@"color"] : file];
    NSInteger columns = [grid numberOfColumns];
    if (position != NSNotFound && position < [items count]) [grid selectCellAtRow:position / columns column:position % columns];
  }
  [grid setNeedsDisplay:YES];
  BOOL changing = [config[@"rotate"] boolValue] && [source isEqual:config[@"source"]];
  [rotate setEnabled:config && !palette && [items count] > 0]; [rotate setState:changing];
  [random setEnabled:changing]; [random setState:[config[@"random"] boolValue]];
  [interval setEnabled:changing];
  NSUInteger time = [NXTDesktopIntervals() indexOfObject:config[@"interval"] ?: @1800];
  if (time != NSNotFound) [interval selectItemAtIndex:time];
  [view setNeedsDisplay:YES];
}
- (void)apply:(NSDictionary *)changes
{
  NSString *output = [outputs titleOfSelectedItem];
  if (!output) return;
  NSDictionary *value = OSERequestSessionSettings(@{@"action":@"wallpaper", @"output":output, @"changes":changes});
  if (value) { [value retain]; [config release]; config = value; }
  [self refreshControls];
  if (!value) NSRunAlertPanel(@"Desktop", @"The desktop picture could not be applied.", @"OK", nil, nil);
}
- (void)selectPicture:(id)sender
{
  NSString *item = [[grid selectedCell] representedObject];
  if (!item) return;
  if ([source isEqual:NXTDesktopColors])
    [self apply:@{@"source":source, @"color":[item substringFromIndex:1], @"file":@"", @"rotate":@NO}];
  else [self apply:@{@"source":source, @"file":[item lastPathComponent]}];
}
- (void)changeAllDisplays:(id)sender { [self apply:@{@"allDisplays":@([allDisplays state] == NSOnState)}]; }
- (void)changePlacement:(id)sender { [self apply:@{@"placement":[placement titleOfSelectedItem]}]; }
- (void)changeColor:(id)sender
{
  NSString *hex = NXTDesktopHex([colorWell color]);
  if ([source isEqual:NXTDesktopColors] || [config[@"source"] isEqual:NXTDesktopColors])
    [self apply:@{@"source":NXTDesktopColors, @"file":@"", @"color":hex, @"rotate":@NO}];
  else [self apply:@{@"color":hex}];
}
- (void)changeRotation:(id)sender
{
  NSMutableDictionary *changes = [@{@"rotate":@([rotate state] == NSOnState), @"random":@([random state] == NSOnState),
    @"interval":NXTDesktopIntervals()[[interval indexOfSelectedItem]]} mutableCopy];
  if ([rotate state] && ![source isEqual:config[@"source"]] && [items count]) {
    changes[@"source"] = source; changes[@"file"] = [items firstObject];
  }
  [self apply:changes]; [changes release];
}
- (void)saveFolders:(NSArray *)newFolders
{
  NSArray *copy = [newFolders copy]; [folders release]; folders = copy;
  [[NSUserDefaults standardUserDefaults] setObject:folders forKey:@"DesktopPictureFolders"];
  [[NSUserDefaults standardUserDefaults] synchronize];
  [sources reloadData]; [sources expandItem:@"Folders"]; [self updateSourceScroller];
}
- (void)addFolder:(id)sender
{
  NSOpenPanel *panel = [NSOpenPanel openPanel];
  [panel setCanChooseDirectories:YES]; [panel setCanChooseFiles:NO]; [panel setAllowsMultipleSelection:NO];
  if ([panel runModal] == NSOKButton && [[panel filenames] count]) [self openPath:[[panel filenames] firstObject]];
}
- (void)openPath:(NSString *)path
{
  BOOL directory = NO;
  if (![[NSFileManager defaultManager] fileExistsAtPath:path isDirectory:&directory]) return;
  NSString *folder = [(directory ? path : [path stringByDeletingLastPathComponent]) stringByStandardizingPath];
  if (![folder isEqual:picturesFolder()] && ![folders containsObject:folder])
    [self saveFolders:[(folders ?: @[]) arrayByAddingObject:folder]];
  [self selectSource:folder];
  if (!directory) [self apply:@{@"source":folder, @"file":[path lastPathComponent], @"rotate":@NO}];
}
- (void)removeFolder:(id)sender
{
  if (![folders containsObject:source]) return;
  NSMutableArray *remaining = [[folders mutableCopy] autorelease];
  [remaining removeObject:source]; [self saveFolders:remaining]; [self selectSource:NXTDesktopPictures];
}
@end
