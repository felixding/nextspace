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
  NSButtonCell *clear = [[self cell] cancelButtonCell];
  if (clear && sel_isEqual(selector, @selector(cancelOperation:)) && [[editor string] length]) {
    return [NSApp sendAction:[clear action] to:[clear target] from:clear];
  }
  return NO;
}

@end
