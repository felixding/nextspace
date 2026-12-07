/* SPDX-License-Identifier: GPL-2.0-or-later */

#import "NXTPaneView.h"
#import <AppKit/AppKit.h>
#import <GNUstepGUI/GSDisplayServer.h>
#include <math.h>

@interface GSDisplayServer (NXTPaneBacking)
- (void)setOffscreenBackingScale:(CGFloat)scale forWindow:(int)window;
@end

static NSRect topCentered(NSSize size, NSRect bounds)
{
  return NSMakeRect(NSMinX(bounds) + floor((NSWidth(bounds) - size.width) / 2),
                    NSMaxY(bounds) - size.height, size.width, size.height);
}

// Both snapshots include the window background out to the larger extent.
// Drawing the second over the first at p gives the first a weight of 1 - p.
static NSCachedImageRep *snapshot(NSView *view, NSWindow *window, NSSize size, BOOL displayed)
{
  NSRect bounds = {NSZeroPoint, size};
  if (NSIsEmptyRect(bounds)) return nil;
  NSWindow *cache = [[[NSWindow alloc] initWithContentRect:bounds styleMask:NSBorderlessWindowMask
    backing:NSBackingStoreBuffered defer:NO screen:[window screen]] autorelease];
  [cache setAutodisplay:NO];
  GSDisplayServer *server = GSServerForWindow(cache);
  if ([server respondsToSelector:@selector(setOffscreenBackingScale:forWindow:)]) {
    [server setOffscreenBackingScale:[window backingScaleFactor] forWindow:[cache windowNumber]];
  }
  NSView *canvas = [cache contentView];
  if (![canvas canDraw] || [cache backingScaleFactor] != [window backingScaleFactor] ||
      ![[cache graphicsContext] supportsDrawGState]) return nil;
  NSRect placement = topCentered([view frame].size, bounds);
  [canvas lockFocus];
  @try {
    [[window backgroundColor] setFill];
    NSRectFill(bounds);
    if (displayed) {
      // Copy the actual backing, including an interrupted transition's blend.
      [[NSGraphicsContext currentContext] GSdraw:[window gState] toPoint:placement.origin
        fromRect:[view convertRect:[view bounds] toView:nil] operation:NSCompositeCopy fraction:1];
    }
  } @finally {
    [canvas unlockFocus];
  }
  if (!displayed) {
    [view setFrameOrigin:placement.origin];
    [canvas addSubview:view];
    @try {
      if (![view canDraw]) return nil;
      [view displayRectIgnoringOpacity:[view bounds]];
    } @finally {
      [view removeFromSuperview];
    }
  }
  return [[[NSCachedImageRep alloc] initWithWindow:cache rect:bounds] autorelease];
}

@interface NXTPaneView () {
  NSView *_contentView;
  NSAnimation *_animation;
  NSCachedImageRep *_outgoing, *_incoming;
  NSRect _startFrame, _targetFrame;
  CGFloat _blend;
  void (^_completion)(void);
}
- (void)advanceToProgress:(CGFloat)progress;
@end

@interface NXTPaneAnimation : NSAnimation
@end

@implementation NXTPaneAnimation
- (void)setCurrentProgress:(NSAnimationProgress)progress
{
  [super setCurrentProgress:progress];
  [(NXTPaneView *)[self delegate] advanceToProgress:[self currentProgress]];
}
@end

@implementation NXTPaneView
@synthesize contentView = _contentView;

- (id)initWithFrame:(NSRect)frame
{
  self = [super initWithFrame:frame];
  if (self) [self setAutoresizingMask:NSViewWidthSizable | NSViewHeightSizable];
  return self;
}

- (void)discardAnimation
{
  [_animation setDelegate:nil];
  [_animation stopAnimation];
  // The last progress callback can still be returning through NSAnimation.
  [_animation autorelease];
  _animation = nil;
  [_outgoing release];
  _outgoing = nil;
  [_incoming release];
  _incoming = nil;
  [_completion release];
  _completion = nil;
}

- (void)dealloc
{
  [[NSNotificationCenter defaultCenter] removeObserver:self];
  [self discardAnimation];
  [_contentView release];
  [super dealloc];
}

- (void)resizeSubviewsWithOldSize:(NSSize)oldSize
{
  if ([_contentView superview] == self) {
    [_contentView setFrameOrigin:topCentered([_contentView frame].size, [self bounds]).origin];
  }
}

- (void)installContentView
{
  if (_contentView && [_contentView superview] != self) [self addSubview:_contentView];
  [_contentView setFrameOrigin:topCentered([_contentView frame].size, [self bounds]).origin];
  [self setNeedsDisplay:YES];
}

- (void)finishAtFrame:(NSRect)frame completion:(void (^)(void))completion
{
  NSView *selected = _contentView;
  [self installContentView];
  [[self window] setFrame:frame display:NO];
  // Resize observers can select another pane synchronously.
  if (completion && selected == _contentView && !_animation) completion();
}

- (void)windowWillClose:(NSNotification *)notification
{
  if (_animation) {
    [self discardAnimation];
    [self finishAtFrame:_targetFrame completion:nil];
  }
}

- (void)viewWillMoveToWindow:(NSWindow *)newWindow
{
  NSWindow *previous = [self window];
  if (previous != newWindow) {
    NSNotificationCenter *center = [NSNotificationCenter defaultCenter];
    [center removeObserver:self name:NSWindowWillCloseNotification object:previous];
    if (_animation) {
      [self discardAnimation];
      [self installContentView];
    }
    if (newWindow) [center addObserver:self selector:@selector(windowWillClose:)
                                 name:NSWindowWillCloseNotification object:newWindow];
  }
  [super viewWillMoveToWindow:newWindow];
}

- (void)setContentView:(NSView *)view animated:(BOOL)animated
{
  NSWindow *window = [self window];
  NSRect frame = [window frame];
  NSScreen *screen = [window screen] ?: [NSScreen mainScreen];
  NSRect work = [screen visibleFrame];
  CGFloat top = MIN(NSMaxY(frame), NSMaxY(work));
  CGFloat height = NSHeight(frame) - NSHeight([self frame]) + NSHeight([view frame]);
  CGFloat limit = MAX(0, top - NSMinY(work));
  if ([window maxSize].height > 0) limit = MIN(limit, [window maxSize].height);
  frame.size.height = MAX([window minSize].height, MIN(ceil(height), limit));
  frame.origin.y = MAX(NSMinY(work), top - NSHeight(frame));
  [self setContentView:view windowFrame:frame animated:animated completion:nil];
}

- (void)setContentView:(NSView *)view windowFrame:(NSRect)frame animated:(BOOL)animated
            completion:(void (^)(void))completion
{
  NSWindow *window = [self window];
  NSRect current = [window frame];
  if (view == _contentView && !completion) completion = [[_completion retain] autorelease];
  if (view == _contentView && NSEqualRects(frame, _animation ? _targetFrame : current)) {
    if (!_animation) {
      [view setFrameOrigin:topCentered([view frame].size, [self bounds]).origin];
      if (completion) completion();
      return;
    }
    if (animated) {
      if (completion != _completion) {
        [_completion release];
        _completion = [completion copy];
      }
      return;
    }
  }
  NSResponder *responder = [window firstResponder];
  if ([responder isKindOfClass:[NSView class]] && [(NSView *)responder isDescendantOf:_contentView]) {
    if (view == _contentView) animated = NO;
    else if (![window makeFirstResponder:nil]) return;
  }

  [view retain];
  NSCachedImageRep *from = nil, *to = nil;
  const NSTimeInterval fadeTime = 0.14;
  NSTimeInterval duration = NSEqualSizes(frame.size, current.size) ? fadeTime : [window animationResizeTime:frame];
  if (animated && duration > 0 && [window isVisible] && _contentView && view) {
    NSSize size = [self bounds].size;
    size.width += MAX(0, NSWidth(frame) - NSWidth(current));
    size.height += MAX(0, NSHeight(frame) - NSHeight(current));
    @try {
      from = snapshot(self, window, size, YES);
      if (from) to = snapshot(view, window, size, NO);
    } @catch (NSException *exception) {
      NSLog(@"Pane snapshot failed: %@", exception);
    }
  }
  [self discardAnimation];
  if (_contentView != view || to) [_contentView removeFromSuperview];
  [_contentView release];
  _contentView = view;
  _targetFrame = frame;
  if (!to) {
    [self finishAtFrame:frame completion:completion];
    return;
  }
  _outgoing = [from retain];
  _incoming = [to retain];
  _completion = [completion copy];
  _startFrame = current;
  _blend = 0;
  // A few points of travel can take less than one display frame.
  _animation = [[NXTPaneAnimation alloc] initWithDuration:MAX(fadeTime, duration) animationCurve:NSAnimationLinear];
  [_animation setDelegate:self];
  [_animation setAnimationBlockingMode:NSAnimationNonblocking];
  [_animation setFrameRate:60];
  [_animation startAnimation];
}

static CGFloat interpolate(CGFloat start, CGFloat end, CGFloat blend)
{
  return start + round((end - start) * blend);
}

- (void)advanceToProgress:(CGFloat)progress
{
  NSWindow *window = [self window];
  if (progress >= 1) {
    void (^completion)(void) = [[_completion retain] autorelease];
    [self discardAnimation];
    [self finishAtFrame:_targetFrame completion:completion];
  } else {
    _blend = (1 - cos(M_PI * progress)) / 2;
    CGFloat height = interpolate(NSHeight(_startFrame), NSHeight(_targetFrame), _blend);
    NSRect frame = NSMakeRect(interpolate(NSMinX(_startFrame), NSMinX(_targetFrame), _blend),
      interpolate(NSMaxY(_startFrame), NSMaxY(_targetFrame), _blend) - height,
      interpolate(NSWidth(_startFrame), NSWidth(_targetFrame), _blend), height);
    [self setNeedsDisplay:YES];
    [window setFrame:frame display:NO];
  }
  [window displayIfNeeded];
  [window flushWindowIfNeeded];
}

- (void)drawRect:(NSRect)dirtyRect
{
  if (!_incoming) return;
  NSRect rect = topCentered([_incoming size], [self bounds]);
  [_outgoing drawInRect:rect fromRect:NSZeroRect operation:NSCompositeSourceOver
               fraction:1 respectFlipped:NO hints:nil];
  [_incoming drawInRect:rect fromRect:NSZeroRect operation:NSCompositeSourceOver
               fraction:_blend respectFlipped:NO hints:nil];
}
@end
