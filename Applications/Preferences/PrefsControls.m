#import "PrefsControls.h"
#include <math.h>

NSTextField *PrefsLabel(NSView *parent, NSRect frame, NSString *title, NSTextAlignment alignment)
{
  NSTextField *label = [[[NSTextField alloc] initWithFrame:frame] autorelease];
  [label setEditable:NO];
  [label setSelectable:NO];
  [label setBordered:NO];
  [label setBezeled:NO];
  [label setDrawsBackground:NO];
  [label setAlignment:alignment];
  [label setStringValue:title];
  [parent addSubview:label];
  return label;
}

NSButton *PrefsButton(NSView *parent, NSRect frame, NSString *title, id target, SEL action)
{
  NSButton *button = [[[NSButton alloc] initWithFrame:frame] autorelease];
  [button setTitle:title];
  [button setTarget:target];
  [button setAction:action];
  [parent addSubview:button];
  return button;
}

NSButton *PrefsCheckbox(NSView *parent, NSRect frame, NSString *title, id target, SEL action)
{
  NSButton *button = PrefsButton(parent, frame, title, target, action);
  [button setButtonType:NSSwitchButton];
  return button;
}

// The tabbed panes share 13-point side margins and an 18-point top margin.
NSTabView *PrefsTabs(NSView *parent, CGFloat bottom)
{
  NSRect bounds = [parent bounds];
  NSRect frame = NSMakeRect(13, bottom, NSWidth(bounds) - 26, NSHeight(bounds) - bottom - 18);
  NSTabView *tabs = [[[NSTabView alloc] initWithFrame:frame] autorelease];
  [parent addSubview:tabs];
  return tabs;
}

NSView *PrefsTab(NSTabView *tabs, NSString *title)
{
  NSTabViewItem *item = [[[NSTabViewItem alloc] initWithIdentifier:title] autorelease];
  [item setLabel:title];
  NSView *page = [[[NSView alloc] initWithFrame:[tabs contentRect]] autorelease];
  [item setView:page];
  [tabs addTabViewItem:item];
  return page;
}

// GNUstep snaps to ticks but doesn't draw them. Use the track the cell
// actually drew, including the theme's bezel and knob insets.
@interface PrefsSpeedCell : NSSliderCell
@end

@implementation PrefsSpeedCell
- (void)drawInteriorWithFrame:(NSRect)frame inView:(NSView *)view
{
  frame.size.height -= 6;
  if (![view isFlipped]) frame.origin.y += 6;
  [super drawInteriorWithFrame:frame inView:view];

  NSRect track = [self trackRect];
  CGFloat inset = [self knobThickness] / 2;
  CGFloat start = NSMinX(track) + inset;
  CGFloat span = NSWidth(track) - 2 * inset;
  CGFloat y = [view isFlipped] ? NSMaxY(track) + 1 : NSMinY(track) - 5;
  NSInteger count = [self numberOfTickMarks];
  if (count < 2) return;
  [[NSColor controlShadowColor] set];
  for (NSInteger i = 0; i < count; i++)
    NSRectFill(NSMakeRect(round(start + span * i / (count - 1)), y, 1, 4));
}
@end

NSSlider *PrefsSpeedSlider(NSView *parent, CGFloat x, CGFloat y, CGFloat width,
                           NSString *title, NSInteger steps, NSArray *captions, id target, SEL action)
{
  PrefsLabel(parent, NSMakeRect(x - 10, y + 34, width + 20, 20), title, NSCenterTextAlignment);
  NSSlider *slider = [[[NSSlider alloc] initWithFrame:NSMakeRect(x, y - 6, width, 31)] autorelease];
  [slider setCell:[[[PrefsSpeedCell alloc] init] autorelease]];
  [slider setMinValue:0];
  [slider setMaxValue:steps - 1];
  [slider setNumberOfTickMarks:steps];
  [slider setAllowsTickMarkValuesOnly:YES];
  [slider setContinuous:YES];
  [slider setTarget:target];
  [slider setAction:action];
  [parent addSubview:slider];
  if (!captions) captions = @[@"Slow", @"Fast"];
  NSFont *font = [NSFont systemFontOfSize:11];
  [PrefsLabel(parent, NSMakeRect(x - 4, y - 23, 50, 17), [captions firstObject], NSLeftTextAlignment) setFont:font];
  [PrefsLabel(parent, NSMakeRect(x + width - 46, y - 23, 50, 17), [captions lastObject], NSRightTextAlignment) setFont:font];
  if ([captions count] == 3)
    [PrefsLabel(parent, NSMakeRect(x + 16, y - 23, 36, 17), captions[1], NSCenterTextAlignment) setFont:font];
  return slider;
}

@implementation PrefsLockButton
{
  NSTextField *status;
  BOOL open;
}

- (BOOL)drawLock:(NSCustomImageRep *)rep
{
  NSBezierPath *shackle = [NSBezierPath bezierPath];
  CGFloat x = open ? 14 : 5;
  [shackle moveToPoint:NSMakePoint(x,14)];
  [shackle lineToPoint:NSMakePoint(x,22)];
  [shackle appendBezierPathWithArcWithCenter:NSMakePoint(x+5,22) radius:5 startAngle:180 endAngle:0 clockwise:YES];
  [shackle lineToPoint:NSMakePoint(x+10,open ? 18 : 14)];
  [[NSColor colorWithCalibratedWhite:0.34 alpha:1] setStroke]; [shackle setLineWidth:4]; [shackle stroke];
  [[NSColor colorWithCalibratedWhite:0.79 alpha:1] setStroke]; [shackle setLineWidth:2]; [shackle stroke];
  NSBezierPath *body = [NSBezierPath bezierPathWithRoundedRect:NSMakeRect(2,2,19,15) xRadius:2 yRadius:2];
  NSGradient *metal = [[[NSGradient alloc] initWithStartingColor:[NSColor colorWithCalibratedRed:0.74 green:0.48 blue:0.17 alpha:1]
      endingColor:[NSColor colorWithCalibratedRed:0.99 green:0.82 blue:0.42 alpha:1]] autorelease];
  [metal drawInBezierPath:body angle:90];
  [[NSColor colorWithCalibratedRed:0.56 green:0.39 blue:0.18 alpha:1] setStroke]; [body stroke];
  [[NSColor colorWithCalibratedRed:0.40 green:0.29 blue:0.16 alpha:1] setFill];
  [[NSBezierPath bezierPathWithOvalInRect:NSMakeRect(10,9,3,3)] fill]; NSRectFill(NSMakeRect(11,6,1,4));
  return YES;
}

- (void)setMessage:(NSString *)message
{
  [status setStringValue:message];
}

- (void)setUnlocked:(BOOL)unlocked message:(NSString *)message
{
  open = unlocked;
  [self setToolTip:open ? @"Lock" : @"Unlock…"];
  [self setMessage:message ?: (open ? @"Click the lock to prevent further changes." : @"Click the lock to make changes.")];
  [self setNeedsDisplay:YES];
}

- (void)setHidden:(BOOL)hidden
{
  [super setHidden:hidden];
  [status setHidden:hidden];
}

+ (instancetype)lockInView:(NSView *)parent target:(id)target action:(SEL)action
{
  PrefsLockButton *lock = [[[self alloc] initWithFrame:NSMakeRect(20, 20, 28, 32)] autorelease];
  [lock setTarget:target];
  [lock setAction:action];
  [lock setBordered:NO];
  [lock setImagePosition:NSImageOnly];
  NSCustomImageRep *rep = [[[NSCustomImageRep alloc] initWithDrawSelector:@selector(drawLock:) delegate:lock] autorelease];
  [rep setSize:[lock bounds].size];
  NSImage *image = [[[NSImage alloc] initWithSize:[rep size]] autorelease];
  [image setCacheMode:NSImageCacheNever];
  [image addRepresentation:rep];
  [lock setImage:image];
  [parent addSubview:lock];
  lock->status = PrefsLabel(parent, NSMakeRect(56, 24, 568, 24), @"", NSLeftTextAlignment);
  [[lock->status cell] setWraps:YES];
  return lock;
}
@end
