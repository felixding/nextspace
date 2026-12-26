/* SPDX-License-Identifier: GPL-2.0-or-later */

#import <AppKit/AppKit.h>
#include <objc/runtime.h>

#import "NXTSearchField.h"

// GNUstep forwards the field editor command through this delegate method.
@interface NSTextField (NXTSearchFieldEditing)
- (BOOL)textView:(NSTextView *)editor doCommandBySelector:(SEL)selector;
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

- (id)initWithFrame:(NSRect)frame
{
  self = [super initWithFrame:frame];
  if (self) {
    [self setBezelStyle:NSTextFieldRoundedBezel];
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

// The field remains the first responder while arrows navigate results.
// Expose the complete selected title, independent of the column width.
- (NSString *)accessibilityLabel
{
  NSInteger row = [self selectedResultIndex];
  if (row >= 0 && (NSUInteger)row < [_resultTitles count]) {
    return [_resultTitles objectAtIndex:row];
  }
  return [self toolTip] ?: [[self cell] placeholderString];
}

- (void)displayResultOverlay
{
  if ([_resultTitles count] && [_resultsView window] && ![_resultsView isHidden]) {
    // The attached list owns the join, including the inner highlight of the
    // field bezel. Lay down its opaque backing before the system scroll border.
    NSView *content = [_resultsView superview];
    NSRect panel = [_resultsView frame];
    CGFloat inset = NSMinY([[_resultsView contentView] frame]);
    if ([content isFlipped]) panel.origin.y -= inset;
    panel.size.height += inset;
    [content lockFocus];
    [[NSColor textBackgroundColor] setFill];
    NSRectFill(panel);
    [content unlockFocus];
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
  return NO;
}

@end
