/* SPDX-License-Identifier: GPL-2.0-or-later */

#import <AppKit/AppKit.h>
#import <GNUstepGUI/GSTheme.h>
#include <objc/runtime.h>

#import "NXTSearchField.h"

static NSColor *searchHintColor(void)
{
  return [[NSColor controlTextColor] blendedColorWithFraction:0.42 ofColor:[NSColor textBackgroundColor]];
}

static CGFloat accessoryWidth(NSRect bounds)
{
  return MIN(NSWidth(bounds) / 3, MIN(28, MAX(20, NSHeight(bounds) + 2)));
}

@interface NXTSearchFieldCell : NSSearchFieldCell
@end

// GNUstep forwards the field editor command through this delegate method.
@interface NSTextField (NXTSearchFieldEditing)
- (BOOL)textView:(NSTextView *)editor doCommandBySelector:(SEL)selector;
@end

@implementation NXTSearchFieldCell

+ (BOOL)drawMagnifier:(NSCustomImageRep *)rep
{
  NSBezierPath *glyph = [NSBezierPath bezierPathWithOvalInRect:NSMakeRect(1.6, 4, 6.5, 6.5)];
  [glyph moveToPoint:NSMakePoint(7.2, 5)];
  [glyph lineToPoint:NSMakePoint(10.5, 1.7)];
  [glyph setLineWidth:1.35];
  [glyph setLineCapStyle:NSRoundLineCapStyle];
  [searchHintColor() setStroke];
  [glyph stroke];
  return YES;
}

+ (BOOL)drawClear:(NSCustomImageRep *)rep
{
  NSBezierPath *glyph = [NSBezierPath bezierPath];
  [glyph moveToPoint:NSMakePoint(3, 3)];
  [glyph lineToPoint:NSMakePoint(9, 9)];
  [glyph moveToPoint:NSMakePoint(9, 3)];
  [glyph lineToPoint:NSMakePoint(3, 9)];
  [glyph setLineWidth:1.35];
  [glyph setLineCapStyle:NSRoundLineCapStyle];
  [searchHintColor() setStroke];
  [glyph stroke];
  return YES;
}

+ (NSImage *)imageWithDrawingSelector:(SEL)selector
{
  NSSize size = NSMakeSize(12, 12);
  NSCustomImageRep *rep = [[[NSCustomImageRep alloc] initWithDrawSelector:selector delegate:self] autorelease];
  [rep setSize:size];
  NSImage *image = [[[NSImage alloc] initWithSize:size] autorelease];
  [image setCacheMode:NSImageCacheNever];
  [image addRepresentation:rep];
  return image;
}

- (void)resetSearchButtonCell
{
  [super resetSearchButtonCell];
  NSButtonCell *button = [self searchButtonCell];
  [button setImage:[[self class] imageWithDrawingSelector:@selector(drawMagnifier:)]];
  [button setImageScaling:NSImageScaleProportionallyDown];
  [button setAction:@selector(search:)];
}

- (void)resetCancelButtonCell
{
  [super resetCancelButtonCell];
  NSButtonCell *button = [self cancelButtonCell];
  [button setImage:[[self class] imageWithDrawingSelector:@selector(drawClear:)]];
  [button setImageScaling:NSImageScaleProportionallyDown];
}

- (void)setEnabled:(BOOL)enabled
{
  [super setEnabled:enabled];
  [[self searchButtonCell] setEnabled:enabled];
  [[self cancelButtonCell] setEnabled:enabled];
}

- (void)search:(id)sender
{
  NSTextField *field = (NSTextField *)[self controlView];
  if ([[field stringValue] length]) {
    [self performClick:sender];
  } else {
    [field selectText:sender];
  }
}

- (void)clearSearch:(id)sender
{
  NSTextField *field = (NSTextField *)[self controlView];
  if (![[field stringValue] length]) {
    [field selectText:sender];
    return;
  }
  [field setStringValue:@""];
  [field sendAction:[self action] to:[self target]];
}

- (NSRect)searchButtonRectForBounds:(NSRect)bounds
{
  return NSMakeRect(NSMinX(bounds), NSMinY(bounds), accessoryWidth(bounds), NSHeight(bounds));
}

- (NSRect)cancelButtonRectForBounds:(NSRect)bounds
{
  CGFloat width = accessoryWidth(bounds);
  return NSMakeRect(NSMaxX(bounds) - width, NSMinY(bounds), width, NSHeight(bounds));
}

- (NSRect)searchTextRectForBounds:(NSRect)bounds
{
  CGFloat width = accessoryWidth(bounds);
  CGFloat leading = [self searchButtonCell] ? width : 4;
  CGFloat trailing = [self cancelButtonCell] ? width : 4;
  return NSMakeRect(NSMinX(bounds) + leading, NSMinY(bounds), MAX(0, NSWidth(bounds) - leading - trailing),
                    NSHeight(bounds));
}

- (NSRect)titleRectForBounds:(NSRect)bounds
{
  NSRect rect = [super titleRectForBounds:bounds];
  NSFont *font = [self font];
  CGFloat lineHeight = ceil([font ascender] - [font descender] + [font leading]);
  return NSInsetRect(rect, 0, MAX(0, floor((NSHeight(rect) - lineHeight) / 2)));
}

- (NSAttributedString *)styledPlaceholder
{
  NSAttributedString *placeholder = [self placeholderAttributedString];
  NSString *text = [self placeholderString];
  if (placeholder || !text) {
    return placeholder;
  }
  return [[[NSAttributedString alloc] initWithString:text
    attributes:@{NSFontAttributeName: [self font], NSForegroundColorAttributeName: searchHintColor()}] autorelease];
}

- (void)drawWithFrame:(NSRect)frame inView:(NSView *)view
{
  if (NSIsEmptyRect(frame)) {
    return;
  }
  // Keep the normal NSActionCell connection when drawing the parts together.
  [self setControlView:view];
  NSText *editor = [(NSControl *)view currentEditor];
  NSView *clipView = [editor superview];
  if ([clipView isKindOfClass:[NSClipView class]]) {
    // Keep the field background and the placeholder visible through the editor.
    [(NSClipView *)clipView setDrawsBackground:NO];
  }
  NSColor *face = [self isEnabled] ? [self backgroundColor] : [NSColor controlBackgroundColor];
  [face setFill];
  NSRectFill([self drawingRectForBounds:frame]);
  NSBorderType border = [self isBezeled] ? NSBezelBorder : ([self isBordered] ? NSLineBorder : NSNoBorder);
  [[GSTheme theme] drawBorderType:border frame:frame view:view];

  NSRect textRect = [self searchTextRectForBounds:frame];
  BOOL empty = [(editor ? [editor string] : [self stringValue]) length] == 0;
  [[self searchButtonCell] drawWithFrame:[self searchButtonRectForBounds:frame] inView:view];
  if (editor || !empty) {
    [super drawInteriorWithFrame:textRect inView:view];
  }
  if (empty) {
    [[self styledPlaceholder] drawInRect:[self titleRectForBounds:textRect]];
  } else {
    [[self cancelButtonCell] drawWithFrame:[self cancelButtonRectForBounds:frame] inView:view];
  }
}

@end

@interface NXTSearchResultTable : NSTableView
@end

@implementation NXTSearchResultTable

- (BOOL)acceptsFirstResponder
{
  return NO;
}

@end

@interface NXTSearchField () <NSTableViewDataSource, NSTableViewDelegate>
{
  NSScrollView *_resultsView;
  NSTableView *_resultsTable;
  NSArray *_resultTitles;
  SEL _resultSelectionAction;
  BOOL _updatingResults;
}
@end

@implementation NXTSearchField

+ (Class)cellClass
{
  return [NXTSearchFieldCell class];
}

- (id)initWithFrame:(NSRect)frame
{
  self = [super initWithFrame:frame];
  if (self) {
    [self setDrawsBackground:NO];
    [[self cell] setScrollable:YES];
    [[self cell] setPlaceholderString:NSLocalizedString(@"Search", @"Search field placeholder")];
  }
  return self;
}

- (void)dealloc
{
  [_resultsTable setDelegate:nil];
  [_resultsTable setDataSource:nil];
  [_resultsView removeFromSuperview];
  [_resultsView release];
  [_resultTitles release];
  [super dealloc];
}

- (void)buildResultsView
{
  _resultsView = [[NSScrollView alloc] initWithFrame:NSZeroRect];
  [_resultsView setBorderType:NSLineBorder];
  [[_resultsView contentView] setCopiesOnScroll:NO];
  [_resultsView setHidden:YES];

  _resultsTable = [[[NXTSearchResultTable alloc] initWithFrame:NSZeroRect] autorelease];
  [_resultsTable setHeaderView:nil];
  [_resultsTable setCornerView:nil];
  [_resultsTable setRowHeight:20];
  [_resultsTable setIntercellSpacing:NSZeroSize];
  NSTableColumn *column = [[[NSTableColumn alloc] initWithIdentifier:@"Result"] autorelease];
  [column setEditable:NO];
  [[column dataCell] setFont:[self font]];
  [[column dataCell] setLineBreakMode:NSLineBreakByTruncatingTail];
  [_resultsTable addTableColumn:column];
  [_resultsTable setDataSource:self];
  [_resultsTable setDelegate:self];
  [_resultsTable setTarget:self];
  [_resultsTable setAction:@selector(openClickedResult:)];
  [_resultsView setDocumentView:_resultsTable];
}

- (void)layoutResults
{
  NSView *content = [[self window] contentView];
  if (!content) {
    return;
  }

  const NSUInteger maxRows = 5;
  BOOL flipped = [content isFlipped];
  NSRect field = [self convertRect:[self bounds] toView:content];
  NSUInteger count = [_resultTitles count];
  CGFloat height = MIN(count, maxRows) * [_resultsTable rowHeight] + 2;
  NSRect oldFrame = [_resultsView frame];
  NSRect frame = NSMakeRect(NSMinX(field), flipped ? NSMaxY(field) : NSMinY(field) - height,
                            NSWidth(field), height);
  BOOL hasScroller = count > maxRows;
  BOOL needsColumnFit = NSWidth(frame) != NSWidth(oldFrame) || hasScroller != [_resultsView hasVerticalScroller];
  if (hasScroller != [_resultsView hasVerticalScroller]) {
    [_resultsView setHasVerticalScroller:hasScroller];
  }
  if (!NSEqualRects(frame, oldFrame)) {
    [_resultsView setFrame:frame];
  }
  if (needsColumnFit) {
    [_resultsTable sizeLastColumnToFit];
  }
  if ([_resultsView superview] != content) {
    NSUInteger horizontal = [self autoresizingMask] & (NSViewMinXMargin | NSViewWidthSizable | NSViewMaxXMargin);
    [_resultsView setAutoresizingMask:horizontal | (flipped ? NSViewMaxYMargin : NSViewMinYMargin)];
    [content addSubview:_resultsView];
  }
}

- (void)viewWillMoveToWindow:(NSWindow *)window
{
  if (window != [self window]) {
    [_resultsView removeFromSuperview];
  }
  [super viewWillMoveToWindow:window];
}

- (void)viewDidMoveToWindow
{
  [super viewDidMoveToWindow];
  if ([_resultTitles count]) {
    [self layoutResults];
  }
}

- (void)setFrame:(NSRect)frame
{
  BOOL widthChanged = NSWidth([self frame]) != NSWidth(frame);
  [super setFrame:frame];
  if (widthChanged && [_resultTitles count] && [_resultsView superview]) [self layoutResults];
}

- (void)setResultTitles:(NSArray<NSString *> *)titles
{
  if (_resultTitles == titles || [_resultTitles isEqual:titles]) {
    return;
  }
  NSArray *previousTitles = _resultTitles;
  _resultTitles = [titles copy];
  [previousTitles release];
  if (![_resultTitles count]) {
    [_resultsView setHidden:YES];
    return;
  }
  if (!_resultsView) {
    [self buildResultsView];
  }

  _updatingResults = YES;
  [_resultsTable reloadData];
  if ([_resultsView isHidden]) {
    [_resultsView setHidden:NO];
  }
  [self layoutResults];
  [_resultsTable selectRowIndexes:[NSIndexSet indexSetWithIndex:0] byExtendingSelection:NO];
  [_resultsTable scrollRowToVisible:0];
  _updatingResults = NO;
}

- (NSInteger)selectedResultIndex
{
  return [_resultTitles count] ? [_resultsTable selectedRow] : -1;
}

- (void)displayResultOverlay
{
  if ([_resultTitles count] && [_resultsView window] && ![_resultsView isHidden]) {
    [_resultsView displayRectIgnoringOpacity:[_resultsView bounds]];
  }
}

- (void)setResultSelectionAction:(SEL)action
{
  _resultSelectionAction = action;
}

- (NSInteger)numberOfRowsInTableView:(NSTableView *)tableView
{
  return [_resultTitles count];
}

- (id)tableView:(NSTableView *)tableView objectValueForTableColumn:(NSTableColumn *)column row:(NSInteger)row
{
  return row >= 0 && (NSUInteger)row < [_resultTitles count] ? [_resultTitles objectAtIndex:row] : nil;
}

- (void)tableViewSelectionDidChange:(NSNotification *)notification
{
  if (!_updatingResults && _resultSelectionAction) {
    [self sendAction:_resultSelectionAction to:[self target]];
  }
}

- (void)openClickedResult:(NSTableView *)table
{
  NSInteger row = [table clickedRow];
  if (row >= 0 && (NSUInteger)row < [_resultTitles count] && [self action]) {
    if (row != [self selectedResultIndex]) {
      [table selectRowIndexes:[NSIndexSet indexSetWithIndex:row] byExtendingSelection:NO];
    }
    [self sendAction:[self action] to:[self target]];
  }
}

- (void)textDidEndEditing:(NSNotification *)notification
{
  [super textDidEndEditing:notification];
  [self setNeedsDisplay:YES];
}

- (BOOL)textView:(NSTextView *)editor doCommandBySelector:(SEL)selector
{
  if ([super textView:editor doCommandBySelector:selector]) {
    return YES;
  }
  if (_resultTitles && [self action] && sel_isEqual(selector, @selector(insertNewline:))) {
    [self sendAction:[self action] to:[self target]];
    return YES;
  }
  BOOL up = sel_isEqual(selector, @selector(moveUp:));
  if ([_resultTitles count] && (up || sel_isEqual(selector, @selector(moveDown:)))) {
    NSInteger selected = [self selectedResultIndex];
    NSInteger row = MAX(0, MIN((NSInteger)[_resultTitles count] - 1, selected + (up ? -1 : 1)));
    if (row != selected) {
      [_resultsTable selectRowIndexes:[NSIndexSet indexSetWithIndex:row] byExtendingSelection:NO];
      [_resultsTable scrollRowToVisible:row];
    }
    return YES;
  }
  NSButtonCell *clear = [[self cell] cancelButtonCell];
  if (clear && sel_isEqual(selector, @selector(cancelOperation:)) && [[editor string] length]) {
    return [NSApp sendAction:[clear action] to:[clear target] from:clear];
  }
  return NO;
}

@end
