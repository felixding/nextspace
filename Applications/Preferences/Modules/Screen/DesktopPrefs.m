#import <AppKit/AppKit.h>
#import <DesktopKit/NXTDesktopPicture.h>
#import <DesktopKit/Utilities.h>
#import <SystemKit/OSESessionSettings.h>
#import <SystemKit/OSEScreen.h>
#import <Preferences.h>
#include <sys/stat.h>

@class DesktopColorWell, DesktopPictureGallery, DesktopPicturePreview;
@interface DesktopPrefs : NSObject <PrefsModule>
{
  NSView *view;
  NSView *rotationControls;
  DesktopPicturePreview *preview;
  DesktopPictureGallery *sheet;
  NSRect previewSlot, hostOutputFrame, displayFrame;
  NSWindow *hostWindow, *displayWindow;
  NSMutableDictionary *companions;
  NSTextField *pictureName, *empty;
  NSPopUpButton *placement, *interval;
  DesktopColorWell *colorWell;
  NSButton *remove, *rotate, *random, *applyAll;
  NSOutlineView *sources;
  NSMatrix *grid;
  NSScrollView *gallery;
  NSArray *folders, *folderSources, *items;
  NSDictionary *config, *targetHead;
  NSString *source;
}
- (void)reloadOutputs;
- (void)openPath:(NSString *)path;
@end

@interface DesktopColorWell : NSColorWell
- (void)closePanel;
@end
@implementation DesktopColorWell
- (void)closePanel
{
  if (![self isActive]) return;
  [self deactivate];
  [[NSColorPanel sharedColorPanel] close];
}
- (void)performClick:(id)sender
{
  if ([self isActive]) [self closePanel];
  else [super performClick:sender];
}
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
@property (copy) NSString *directory;
@end
@implementation DesktopPictureGallery
@synthesize directory;
- (void)dealloc { [directory release]; [super dealloc]; }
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
  NSArray *renderInputs;
}
- (void)setOwner:(DesktopPrefs *)pane;
- (void)showPath:(NSString *)path settings:(NSDictionary *)settings size:(NSSize)size screen:(NSSize)screen;
@end
@implementation DesktopPicturePreview
- (void)dealloc { [renderInputs release]; [super dealloc]; }
- (void)showPath:(NSString *)path settings:(NSDictionary *)settings size:(NSSize)size screen:(NSSize)screen
{
  struct stat file = {0};
  if (path && stat([path fileSystemRepresentation], &file) != 0) {
    [self setImage:nil];
    return;
  }
  // Include the target file's identity and change time so edits and symlink replacements are visible.
  NSArray *inputs = @[path ?: @"", settings[@"placement"] ?: @"", settings[@"color"] ?: @"",
                      [NSValue valueWithSize:size], [NSValue valueWithSize:screen],
                      @(file.st_dev), @(file.st_ino), @(file.st_ctim.tv_sec), @(file.st_ctim.tv_nsec)];
  if ([self image] && [renderInputs isEqual:inputs]) return;
  [self setImage:NXTDesktopPicturePreview(path, settings[@"placement"], settings[@"color"], size, screen)];
  [renderInputs release];
  renderInputs = [inputs retain];
}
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

@interface DesktopPictureCell : NSActionCell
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
  NSString *directory = [(DesktopPictureGallery *)[control superview] directory];
  if (!directory) {
    NSColor *color = NXTDesktopColor(item);
    [color set];
    NSRectFill(rect);
    [[color blendedColorWithFraction:0.25 ofColor:[NSColor blackColor]] set];
    NSFrameRectWithWidth(rect, 1);
    return;
  }
  static NSCache *thumbs;
  if (!thumbs) { thumbs = [NSCache new]; [thumbs setCountLimit:180]; }
  NSString *path = [directory stringByAppendingPathComponent:item];
  NSImage *image = [thumbs objectForKey:path];
  if (!image) {
    NSSize size = NSMakeSize(2 * NSWidth(rect), 2 * NSHeight(rect));
    image = NXTDesktopPicturePreview(path, @"Fill Screen", @"535374", size, size);
    if (image) [thumbs setObject:image forKey:path];
  }
  if (image) [image drawInRect:rect fromRect:NSZeroRect operation:NSCompositeSourceOver fraction:1 respectFlipped:YES hints:nil];
  else { [[NSColor lightGrayColor] set]; NSFrameRect(rect); }
}
@end

@interface DesktopCheckboxCell : NSButtonCell
@end
static const CGFloat checkboxTitleInset = 4;
@implementation DesktopCheckboxCell
- (NSRect)drawTitle:(NSAttributedString *)title withFrame:(NSRect)frame inView:(NSView *)control
{
  frame.origin.x += checkboxTitleInset;
  frame.size.width = MAX(0, NSMaxX([control bounds]) - NSMinX(frame));
  return [super drawTitle:title withFrame:frame inView:control];
}
- (NSSize)cellSize
{
  NSSize size = [super cellSize];
  size.width += checkboxTitleInset;
  return size;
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
  if (checkbox) {
    [control setCell:[[[DesktopCheckboxCell alloc] initTextCell:title] autorelease]];
    [control setButtonType:NSSwitchButton];
  }
  [control setFont:[NSFont systemFontOfSize:checkbox ? 12 : 14]];
  [control setTitle:title]; [control setTarget:target]; [control setAction:action];
  if (checkbox) [control setFrameSize:NSMakeSize(ceil([[control cell] cellSize].width), NSHeight(frame))];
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
  [control setBorderType:NSNoBorder];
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

static NSRect screenFrame(NSDictionary *head, CGFloat bottom)
{
  CGFloat height = [head[@"logical_height"] doubleValue];
  return NSMakeRect([head[@"x"] doubleValue], bottom - [head[@"y"] doubleValue] - height,
                    [head[@"logical_width"] doubleValue], height);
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
  [colorWell closePanel];
  [companions release]; [displayWindow close]; [displayWindow release];
  [view release]; [items release]; [folders release]; [folderSources release];
  [targetHead release]; [source release]; [config release];
  [super dealloc];
}
- (NSView *)view
{
  if (view) return view;
  CGFloat margin = 18, sidebarWidth = 152, gutter = 12, rowHeight = 24, rowGap = 8;
  CGFloat rowStep = rowHeight + rowGap, titleHeight = 20, menuWidth = 180;
  view = [[DesktopPicturePane alloc] initWithFrame:NSMakeRect(0, 0, 566, 408)];
  CGFloat top = NSMaxY([view bounds]) - margin;
  CGFloat placementY = top - titleHeight - rowGap - rowHeight;
  CGFloat optionsY = placementY - 2 * rowStep;
  CGFloat browserY = margin + rowHeight + 4;
  NSRect browserFrame = NSMakeRect(margin, browserY, NSWidth([view bounds]) - 2 * margin, optionsY - gutter - browserY);
  NSBox *browser = [[[NSBox alloc] initWithFrame:browserFrame] autorelease];
  [browser setTitlePosition:NSNoTitle]; [browser setBorderType:NSLineBorder];
  [browser setContentViewMargins:NSZeroSize]; [view addSubview:browser];
  NSView *columns = [browser contentView];
  NSRect left, right;
  NSDivideRect([columns bounds], &left, &right, sidebarWidth, NSMinXEdge);
  right.origin.x += 1; right.size.width -= 1;
  NSScrollView *side = scroll(columns, left);
  gallery = scroll(columns, right);
  CGFloat galleryX = NSMinX(browserFrame) + NSMinX([columns frame]) + NSMinX(right);
  CGFloat galleryWidth = NSWidth(right);

  previewSlot = NSMakeRect(margin, optionsY, galleryX - gutter - margin, top - optionsY);
  preview = [[[DesktopPicturePreview alloc] initWithFrame:previewSlot] autorelease];
  [preview setOwner:self];
  [preview setImageFrameStyle:NSImageFramePhoto]; [preview setImageScaling:NSImageScaleAxesIndependently];
  [view addSubview:preview];
  pictureName = label(view, NSMakeRect(galleryX, top - titleHeight, galleryWidth, titleHeight));
  [pictureName setFont:[NSFont boldSystemFontOfSize:14]];
  NSRect placementFrame = NSMakeRect(galleryX, placementY, menuWidth, rowHeight);
  placement = popup(view, placementFrame, NXTDesktopPlacements(), self, @selector(changePlacement:));
  colorWell = [[[DesktopColorWell alloc] initWithFrame:
    NSMakeRect(NSMaxX(placementFrame) + rowGap, placementY, 44, rowHeight)] autorelease];
  [colorWell setToolTip:@"Background Color"];
  [colorWell setTarget:self]; [colorWell setAction:@selector(changeBackgroundColor:)];
  [colorWell setHidden:YES];
  [view addSubview:colorWell];
  rotationControls = [[[NSView alloc] initWithFrame:NSMakeRect(galleryX, optionsY, galleryWidth, rowHeight + rowStep)] autorelease];
  [view addSubview:rotationControls];
  rotate = button(rotationControls, NSMakeRect(0, rowStep, 0, rowHeight), @"Change picture", self, @selector(changeRotation:), YES);
  NSArray *times = @[@"When logging in", @"When waking from sleep", @"Every 5 seconds", @"Every minute",
                     @"Every 5 minutes", @"Every 15 minutes", @"Every 30 minutes", @"Every hour", @"Every day"];
  interval = popup(rotationControls, NSMakeRect(NSMaxX([rotate frame]) + gutter, rowStep, menuWidth, rowHeight), times, self, @selector(changeRotation:));
  random = button(rotationControls, NSMakeRect(0, 0, 0, rowHeight), @"Random order", self, @selector(changeRotation:), YES);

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
  [gallery setBackgroundColor:[NSColor textBackgroundColor]];
  sheet = [[[DesktopPictureGallery alloc] initWithFrame:[[gallery contentView] bounds]] autorelease];
  [gallery setDocumentView:sheet];
  DesktopPictureCell *cell = [[[DesktopPictureCell alloc] initImageCell:nil] autorelease];
  grid = [[[NSMatrix alloc] initWithFrame:NSZeroRect mode:NSRadioModeMatrix prototype:cell numberOfRows:0 numberOfColumns:5] autorelease];
  [grid setAllowsEmptySelection:YES]; [grid setDrawsBackground:NO];
  [grid setIntercellSpacing:NSMakeSize(2, 2)]; [grid setTarget:self]; [grid setAction:@selector(selectPicture:)];
  [sheet addSubview:grid];
  empty = label(sheet, NSMakeRect(8, NSMidY([sheet bounds]) - 12, galleryWidth - 16, 24)); [empty setAlignment:NSCenterTextAlignment];
  [empty setStringValue:@"No pictures in this folder."]; [empty setHidden:YES];
  button(view, NSMakeRect(margin, margin, 27, rowHeight), @"+", self, @selector(addFolder:), NO);
  remove = button(view, NSMakeRect(margin + 30, margin, 27, rowHeight), @"−", self, @selector(removeFolder:), NO);
  applyAll = button(view, NSMakeRect(galleryX, margin, 143, rowHeight), @"Apply to All Displays", self, @selector(copyToAll:), NO);
  [applyAll setFont:[NSFont systemFontOfSize:12]]; [applyAll setHidden:YES];

  folders = [[[NSUserDefaults standardUserDefaults] arrayForKey:@"DesktopPictureFolders"] copy];
  [self reloadSources]; [sources expandItem:@"NEXTSPACE"]; [sources expandItem:@"Folders"];
  [self updateSourceScroller];
  [self selectSource:NXTDesktopPictures];
  [[NSNotificationCenter defaultCenter] addObserver:self selector:@selector(foldersChanged:)
    name:@"DesktopPictureFoldersDidChange" object:nil];
  [[NSDistributedNotificationCenter defaultCenter] addObserver:self selector:@selector(wallpaperChanged:)
    name:@"NXTDesktopPictureDidChange" object:nil];
  return view;
}
- (void)reloadSources
{
  [folderSources release];
  folderSources = [[@[picturesFolder()] arrayByAddingObjectsFromArray:folders ?: @[]] retain];
  [sources reloadData];
}
- (NSArray *)children:(id)item
{
  if (!item) return @[@"NEXTSPACE", @"Folders"];
  if ([item isEqual:@"NEXTSPACE"]) return @[NXTDesktopPictures, NXTDesktopColors];
  if ([item isEqual:@"Folders"]) return folderSources;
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
  if ([item isEqual:[folderSources firstObject]]) return @"Pictures";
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
      BOOL changed = [sources selectedRow] != row;
      if (changed) [sources selectRowIndexes:[NSIndexSet indexSetWithIndex:row] byExtendingSelection:NO];
      [sources scrollRowToVisible:row];
      // Selecting a different row already browses it through the outline delegate.
      if (changed && [source isEqual:item]) return;
      break;
    }
  [self browse:item];
}
- (void)browse:(NSString *)item
{
  [item retain]; [source release]; source = item;
  [items release];
  NSString *directory = NXTDesktopPictureDirectory(source);
  items = [([source isEqual:NXTDesktopColors] ? NXTDesktopPalette() : NXTDesktopPictureFiles(directory)) copy];
  NSInteger columns = [source isEqual:NXTDesktopColors] || [items count] > 3 ? 5 : 3;
  NSInteger rows = ([items count] + columns - 1) / columns;
  CGFloat cellHeight = columns == 3 ? 80 : 48, padding = 6;
  CGFloat contentHeight = 2 * padding + rows * cellHeight + MAX(0, rows - 1) * [grid intercellSpacing].height;
  [gallery setHasVerticalScroller:contentHeight > [gallery contentSize].height];
  NSSize area = [gallery contentSize];
  CGFloat cellWidth = floor((area.width - 2 * padding - (columns - 1) * [grid intercellSpacing].width) / columns);
  // GNUstep keeps cells outside the dimensions passed to renewRows:columns: for reuse.
  if ([grid selectedRow] >= rows) [grid deselectAllCells];
  for (NSInteger row = [grid numberOfRows]; row > rows; row--) [grid removeRow:row - 1];
  [grid renewRows:rows columns:columns];
  [grid setCellSize:NSMakeSize(cellWidth, cellHeight)];
  [sheet setDirectory:directory];
  NSInteger i = 0;
  for (NSCell *cell in [grid cells]) {
    NSString *name = i < (NSInteger)[items count] ? items[i] : nil;
    [cell setRepresentedObject:name]; [cell setEnabled:name != nil];
    i++;
  }
  [sheet setFrameSize:NSMakeSize(area.width, MAX(area.height, contentHeight))];
  [grid setFrameOrigin:NSMakePoint(floor((area.width - NSWidth([grid frame])) / 2), padding)];
  [sheet scrollPoint:NSZeroPoint]; [empty setHidden:[items count] != 0];
  [remove setEnabled:[folders containsObject:source]];
  [self refreshControls];
}
- (void)readSettingsRefreshingControls:(BOOL)force
{
  NSString *output = targetHead[@"name"];
  NSDictionary *value = output ? OSERequestSessionSettings(@{@"action":@"wallpaper", @"output":output}) : nil;
  if (!force && value && [config isEqualToDictionary:value]) {
    [self refreshPreview];
    return;
  }
  BOOL changedSource = value && ![value[@"source"] isEqual:config[@"source"]];
  [value retain]; [config release]; config = value;
  if (changedSource) [self selectSource:config[@"source"]];
  else [self refreshControls];
}
- (void)useHead:(NSDictionary *)head multiple:(BOOL)multiple
{
  [applyAll setHidden:!multiple];
  if (![targetHead[@"name"] isEqual:head[@"name"]]) [colorWell closePanel];
  [head retain]; [targetHead release]; targetHead = head;
  [self readSettingsRefreshingControls:YES];
}
- (void)showOnDisplay:(NSRect)screen title:(NSString *)title
{
  BOOL newWindow = !displayWindow;
  if (newWindow) {
    displayWindow = [[NSWindow alloc] initWithContentRect:NSMakeRect(0, 0, 566, 408)
      styleMask:NSTitledWindowMask backing:NSBackingStoreBuffered defer:YES];
    [displayWindow setReleasedWhenClosed:NO];
    [[displayWindow contentView] addSubview:[self view]];
    [[NSNotificationCenter defaultCenter] addObserver:self selector:@selector(displayWindowMoved:)
      name:NSWindowDidMoveNotification object:displayWindow];
  }
  [displayWindow setTitle:[NSString stringWithFormat:@"Desktop — %@", title]];
  if (newWindow || !NSEqualRects(screen, displayFrame)) {
    displayFrame = screen;
    NSSize room = [displayWindow contentRectForFrameRect:screen].size;
    NSSize size = [view frame].size;
    CGFloat scale = MIN(1, MIN(room.width / size.width, room.height / size.height));
    NSRect frame = [displayWindow frameRectForContentRect:NSMakeRect(0, 0, floor(size.width * scale), floor(size.height * scale))];
    frame.origin = NSMakePoint(round(NSMidX(screen) - NSWidth(frame) / 2), round(NSMidY(screen) - NSHeight(frame) / 2));
    [displayWindow setFrame:frame display:NO];
    [[displayWindow contentView] setBoundsSize:size];
  }
  if (![displayWindow isVisible]) [displayWindow orderFront:nil];
}
- (void)displayWindowMoved:(NSNotification *)note
{
  NSRect frame = [displayWindow frame];
  if (!NSIsEmptyRect(displayFrame) && NSIsEmptyRect(NSIntersectionRect(frame, displayFrame)))
    [displayWindow setFrameOrigin:NSMakePoint(round(NSMidX(displayFrame) - NSWidth(frame) / 2),
                                              round(NSMidY(displayFrame) - NSHeight(frame) / 2))];
}
- (void)setPaneWindow:(NSWindow *)window
{
  if (window != hostWindow) {
    NSNotificationCenter *center = [NSNotificationCenter defaultCenter];
    if (hostWindow) {
      [center removeObserver:self name:nil object:hostWindow];
      [center removeObserver:self name:NSApplicationDidChangeScreenParametersNotification object:NSApp];
      [center removeObserver:self name:OSEScreenDidUpdateNotification object:nil];
      [self closeCompanions:nil];
    }
    hostWindow = window;
    if (window) {
      if (!companions) companions = [NSMutableDictionary new];
      for (NSString *name in @[NSWindowDidBecomeKeyNotification, NSWindowDidDeminiaturizeNotification])
        [center addObserver:self selector:@selector(screenChanged:) name:name object:window];
      for (NSString *name in @[NSWindowWillCloseNotification, NSWindowWillMiniaturizeNotification])
        [center addObserver:self selector:@selector(closeCompanions:) name:name object:window];
      [center addObserver:self selector:@selector(hostMoved:) name:NSWindowDidMoveNotification object:window];
      [center addObserver:self selector:@selector(screenChanged:) name:NSApplicationDidChangeScreenParametersNotification object:NSApp];
      [center addObserver:self selector:@selector(screenChanged:) name:OSEScreenDidUpdateNotification object:nil];
    }
  }
  if (window) [self reloadOutputs];
}
- (void)closeCompanions:(NSNotification *)note
{
  [colorWell closePanel];
  for (DesktopPrefs *pane in [companions allValues]) {
    [pane->colorWell closePanel];
    [pane->displayWindow orderOut:nil];
  }
  [companions removeAllObjects];
}
- (void)screenChanged:(NSNotification *)note { [self reloadOutputs]; }
- (void)hostMoved:(NSNotification *)note
{
  NSRect frame = [hostWindow frame];
  if (!NSPointInRect(NSMakePoint(NSMidX(frame), NSMidY(frame)), hostOutputFrame)) [self reloadOutputs];
}
- (void)reloadOutputs
{
  if (![hostWindow isVisible] || [hostWindow isMiniaturized]) return;
  NSArray *available = OSERequestSessionSettings(@{@"action":@"state"})[@"heads"];
  if (!available) return;
  NSMutableArray *heads = [NSMutableArray array];
  CGFloat bottom = 0;
  for (NSDictionary *head in available) if ([head[@"enabled"] boolValue]) {
    [heads addObject:head];
    bottom = MAX(bottom, [head[@"y"] doubleValue] + [head[@"logical_height"] doubleValue]);
  }
  [heads sortUsingDescriptors:@[[NSSortDescriptor sortDescriptorWithKey:@"primary" ascending:NO],
                                [NSSortDescriptor sortDescriptorWithKey:@"name" ascending:YES]]];
  NSDictionary *host = nil;
  CGFloat largest = -1;
  for (NSDictionary *head in heads) {
    NSRect frame = screenFrame(head, bottom);
    NSRect intersection = NSIntersectionRect(frame, [hostWindow frame]);
    CGFloat area = NSWidth(intersection) * NSHeight(intersection);
    if (area > largest) { largest = area; host = head; hostOutputFrame = frame; }
  }
  [self useHead:host multiple:[heads count] > 1];
  NSArray *names = [heads valueForKey:@"name"];
  for (NSString *name in [companions allKeys]) {
    if ([name isEqual:host[@"name"]] || ![names containsObject:name]) {
      DesktopPrefs *pane = companions[name];
      [pane->colorWell closePanel];
      [pane->displayWindow orderOut:nil];
      [companions removeObjectForKey:name];
    }
  }
  for (NSDictionary *head in heads) {
    if (head == host) continue;
    NSString *name = head[@"name"];
    DesktopPrefs *pane = companions[name];
    if (!pane) { pane = [[[DesktopPrefs alloc] init] autorelease]; companions[name] = pane; }
    NSString *title = head[@"model"];
    if (![title length] || [title caseInsensitiveCompare:@"Unknown"] == NSOrderedSame || [title isEqual:name])
      title = [head[@"primary"] boolValue] ? @"Main Display" : [NSString stringWithFormat:@"Display %lu", (unsigned long)[heads indexOfObject:head] + 1];
    NSRect screen = screenFrame(head, bottom);
    if (NSIsEmptyRect(screen)) continue;
    [pane showOnDisplay:screen title:title];
    [pane useHead:head multiple:YES];
  }
}
- (void)wallpaperChanged:(NSNotification *)notification
{
  NSString *output = [notification userInfo][@"output"];
  if (!targetHead || ([output length] && ![output isEqual:targetHead[@"name"]])) return;
  [self readSettingsRefreshingControls:NO];
  if (![output length] && config && ![source isEqual:config[@"source"]]) [self selectSource:config[@"source"]];
}
- (void)refreshPreview
{
  NSRect previousFrame = [preview frame];
  NSImage *previousImage = [preview image];
  int w = [targetHead[@"width"] intValue], h = [targetHead[@"height"] intValue];
  NSSize screen = [targetHead[@"transform"] intValue] & 1 ? NSMakeSize(h,w) : NSMakeSize(w,h);
  if (screen.width > 0 && screen.height > 0) {
    NSRect inside = [[preview cell] drawingRectForBounds:previewSlot];
    CGFloat scale = MIN(NSWidth(inside) / screen.width, NSHeight(inside) / screen.height);
    NSSize content = NSMakeSize(screen.width * scale, screen.height * scale);
    CGFloat width = round(content.width + NSWidth(previewSlot) - NSWidth(inside));
    CGFloat height = round(content.height + NSHeight(previewSlot) - NSHeight(inside));
    NSRect frame = NSMakeRect(NSMinX(previewSlot), NSMaxY(previewSlot) - height, width, height);
    if (!NSEqualRects([preview frame], frame)) [preview setFrame:frame];
    NSSize size = NSMakeSize(MAX(1, round(content.width * 2)), MAX(1, round(content.height * 2)));
    NSString *folder = [source isEqual:config[@"source"]] ? [sheet directory] : NXTDesktopPictureDirectory(config[@"source"]);
    NSString *path = [config[@"source"] isEqual:NXTDesktopColors] ? nil : [folder stringByAppendingPathComponent:config[@"file"] ?: @""];
    if (config) [preview showPath:path settings:config size:size screen:screen];
    else [preview setImage:nil];
  } else [preview setImage:nil];
  if (previousImage != [preview image] || !NSEqualRects(previousFrame, [preview frame])) [view setNeedsDisplay:YES];
}
- (void)refreshControls
{
  BOOL solid = [config[@"source"] isEqual:NXTDesktopColors];
  NSString *file = config[@"file"], *mode = config[@"placement"];
  NSString *title = !config ? @"Desktop picture unavailable" : solid ? NXTDesktopColorName(config[@"color"]) : [file stringByDeletingPathExtension];
  CGFloat width = NSWidth([[pictureName cell] titleRectForBounds:[pictureName bounds]]);
  BOOL fits = [[pictureName font] widthOfString:title] <= width;
  [pictureName setStringValue:fits ? title : NXTShortenString(title, width, [pictureName font], NXSymbolElement, NXTDotsAtRight)];
  [pictureName setToolTip:fits ? nil : title];
  [placement setHidden:solid || !config]; if (mode) [placement selectItemWithTitle:mode];
  BOOL canSetColor = !solid && ([mode isEqual:@"Fit to Screen"] || [mode isEqual:@"Center"]);
  [colorWell setHidden:!canSetColor];
  if (canSetColor) {
    NSColor *color = NXTDesktopColor(config[@"color"]);
    if (![[colorWell color] isEqual:color]) [colorWell setColor:color];
  } else [colorWell closePanel];
  NSRect slot = [placement frame];
  CGFloat step = NSMinY([rotate frame]) - NSMinY([random frame]);
  [rotationControls setFrameOrigin:NSMakePoint(NSMinX(slot), NSMinY(slot) - (solid ? step : 2 * step))];
  [applyAll setEnabled:config != nil];
  [self refreshPreview];
  NSString *selection = [source isEqual:config[@"source"]] ? (solid ? [config[@"color"] lowercaseString] : file) : nil;
  NSCell *selected = [grid selectedCell];
  BOOL selectionMatches = [selected state] == NSOnState && [grid keyCell] == selected &&
                          [[selected representedObject] isEqual:selection];
  if (selection && !selectionMatches) {
    NSUInteger position = [items indexOfObject:selection];
    NSInteger columns = [grid numberOfColumns];
    if (position != NSNotFound) [grid selectCellAtRow:position / columns column:position % columns];
    else if (selected) [grid deselectAllCells];
  } else if (!selection && selected) [grid deselectAllCells];
  BOOL changing = [config[@"rotate"] boolValue] && [source isEqual:config[@"source"]];
  [rotate setEnabled:config && [items count] > 0]; [rotate setState:changing];
  [random setEnabled:changing]; [random setState:[config[@"random"] boolValue]];
  [interval setEnabled:changing];
  NSUInteger time = [NXTDesktopIntervals() indexOfObject:config[@"interval"] ?: @1800];
  if (time != NSNotFound) [interval selectItemAtIndex:time];
  // Redraw transparent controls over the pane's opaque background on every settings change.
  [view setNeedsDisplay:YES];
}
- (void)apply:(NSDictionary *)changes
{
  NSString *output = targetHead[@"name"];
  if (!output) return;
  NSDictionary *value = OSERequestSessionSettings(@{@"action":@"wallpaper", @"output":output, @"changes":changes});
  if (value) { [value retain]; [config release]; config = value; [self refreshControls]; }
  else {
    [self readSettingsRefreshingControls:YES];
    NSRunAlertPanel(@"Desktop", @"The desktop picture could not be applied.", @"OK", nil, nil);
  }
}
- (NSDictionary *)settingsForItem:(NSString *)item
{
  if ([source isEqual:NXTDesktopColors])
    return @{@"source":source, @"color":item, @"file":@""};
  return @{@"source":source, @"file":item};
}
- (void)selectPicture:(id)sender
{
  NSInteger index = [grid selectedRow] * [grid numberOfColumns] + [grid selectedColumn];
  if (index >= 0 && index < (NSInteger)[items count]) [self apply:[self settingsForItem:items[index]]];
}
- (void)copyToAll:(id)sender { [self apply:@{@"applyToAll":@YES}]; }
- (void)changePlacement:(id)sender { [self apply:@{@"placement":[placement titleOfSelectedItem]}]; }
- (void)changeBackgroundColor:(NSColorWell *)sender
{
  if ([sender isHidden]) return;
  NSColor *color = [[sender color] colorUsingColorSpaceName:NSDeviceRGBColorSpace];
  if (!color) {
    [self refreshControls];
    return;
  }
  NSString *hex = NXTDesktopHex(color);
  if (![hex isEqual:config[@"color"]]) [self apply:@{@"color":hex}];
}
- (void)changeRotation:(id)sender
{
  NSMutableDictionary *changes = [@{@"rotate":@([rotate state] == NSOnState), @"random":@([random state] == NSOnState),
    @"interval":NXTDesktopIntervals()[[interval indexOfSelectedItem]]} mutableCopy];
  if ([rotate state] && ![source isEqual:config[@"source"]] && [items count]) {
    [changes addEntriesFromDictionary:[self settingsForItem:[items firstObject]]];
  }
  [self apply:changes]; [changes release];
}
- (void)saveFolders:(NSArray *)newFolders
{
  [[NSUserDefaults standardUserDefaults] setObject:newFolders forKey:@"DesktopPictureFolders"];
  [[NSUserDefaults standardUserDefaults] synchronize];
  [[NSNotificationCenter defaultCenter] postNotificationName:@"DesktopPictureFoldersDidChange" object:nil];
}
- (void)foldersChanged:(NSNotification *)notification
{
  NSArray *updated = [[NSUserDefaults standardUserDefaults] arrayForKey:@"DesktopPictureFolders"];
  if ([updated isEqual:folders]) return;
  [folders release]; folders = [updated copy];
  [self reloadSources]; [sources expandItem:@"Folders"]; [self updateSourceScroller];
  [self selectSource:[source isAbsolutePath] && ![source isEqual:[folderSources firstObject]] && ![folders containsObject:source]
                      ? NXTDesktopPictures : source];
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
  if (![folderSources containsObject:folder])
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
