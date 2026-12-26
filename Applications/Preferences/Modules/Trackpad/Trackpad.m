// NEXTSPACE Trackpad preferences.
#import "PrefsControls.h"
#import <AppKit/AppKit.h>
#import <SystemKit/OSEMouse.h>
#import "../../Preferences.h"

static const struct {
  OSETrackpadOption option;
  NSString *identifier, *title, *help;
  CGFloat x, y;
} gestures[] = {
  {OSETrackpadTap, @"tap", @"Tap to Click", @"Tap with one finger to click.", 20, 241},
  {OSETrackpadDrag, @"drag", @"Dragging", @"Tap, then move a finger without lifting it.", 20, 216},
  {OSETrackpadDragLock, @"dragLock", @"Drag Lock", @"Lift and reposition your finger during a drag. Tap again to release.", 20, 191},
  {OSETrackpadScroll, @"scroll", @"Scroll", @"Move two fingers to scroll through a window.", 344, 241},
  {OSETrackpadHorizontal, @"horizontal", @"Allow horizontal scrolling", @"Scroll sideways with two fingers.", 344, 216},
  {OSETrackpadPinch, @"pinch", @"Pinch Open & Close", @"Pinch to zoom in supported applications.", 344, 155},
  {OSETrackpadRotate, @"rotate", @"Rotate", @"Rotate two fingers in supported applications.", 344, 130},
  {OSETrackpadNavigate, @"navigate", @"Swipe to Navigate", @"Swipe three fingers to navigate in supported applications.", 20, 130},
  {OSETrackpadSwitchApps, @"switchApps", @"Swipe Left/Right to Switch Applications", @"Swipe four fingers left or right to open the application switcher.", 20, 68},
  {OSETrackpadIgnoreTyping, @"ignoreTyping", @"Ignore accidental trackpad input", @"Temporarily ignore the trackpad while typing.", 344, 68}
};
enum { gestureCount = sizeof(gestures) / sizeof(gestures[0]) };

@interface Trackpad : NSObject <PrefsModule>
{
  NSView *view;
  NSImage *image;
  OSEMouse *mouse;
  NSSlider *trackingSlider, *doubleClickSlider, *scrollingSlider;
  NSButton *buttons[gestureCount], *bluetoothButton;
  NSPopUpButton *secondaryClick;
  NSTextField *status;
  NSDictionary *settings;
  NSTimer *timer;
}
@end

@implementation Trackpad

- (void)dealloc
{
  [timer invalidate];
  [timer release];
  [settings release];
  [mouse release];
  [image release];
  [view release];
  [super dealloc];
}

- (NSString *)buttonCaption { return @"Trackpad"; }

- (NSImage *)buttonImage
{
  if (!image) {
    NSString *path = [[NSBundle mainBundle] pathForResource:@"Trackpad" ofType:@"tiff" inDirectory:@"PaneIcons"];
    image = [[NSImage alloc] initWithContentsOfFile:path];
  }
  return image;
}

- (void)refresh:(id)sender
{
  NSDictionary *current = [mouse trackpadSettings];
  [[NSUserDefaults standardUserDefaults] synchronize];
  NSUInteger speed = [mouse doubleClickSpeed];
  if ([doubleClickSlider integerValue] != speed) [doubleClickSlider setIntegerValue:speed];
  if (settings && [settings isEqualToDictionary:current]) return;
  [settings release];
  settings = [current copy];
  BOOL available = settings != nil;
  NSUInteger devices = [[settings objectForKey:@"devices"] unsignedIntegerValue];
  OSETrackpadOption options = [[settings objectForKey:@"options"] unsignedIntegerValue];
  OSETrackpadOption caps = [[settings objectForKey:@"capabilities"] unsignedIntegerValue];
  // Allow settings to be chosen before connecting a trackpad.
  if (!devices && available) caps = (OSETrackpadIgnoreTyping << 1) - 1;
  [trackingSlider setEnabled:available];
  [scrollingSlider setEnabled:available && (caps & OSETrackpadScroll) && (options & OSETrackpadScroll)];
  if (available) {
    [trackingSlider setIntegerValue:[[settings objectForKey:@"tracking"] integerValue]];
    [scrollingSlider setIntegerValue:[[settings objectForKey:@"scrolling"] integerValue]];
  }
  for (NSUInteger i = 0; i < gestureCount; i++) {
    OSETrackpadOption option = gestures[i].option;
    BOOL enabled = (caps & option) != 0;
    if (option == OSETrackpadDrag) enabled &= (options & OSETrackpadTap) != 0;
    if (option == OSETrackpadDragLock)
      enabled &= (options & (OSETrackpadTap | OSETrackpadDrag)) == (OSETrackpadTap | OSETrackpadDrag);
    if (option == OSETrackpadHorizontal) enabled &= (options & OSETrackpadScroll) != 0;
    [buttons[i] setEnabled:enabled];
    [buttons[i] setState:(options & option) ? NSOnState : NSOffState];
  }
  [secondaryClick setEnabled:(caps & OSETrackpadClickFinger) != 0];
  [secondaryClick selectItemAtIndex:options & OSETrackpadClickFinger ? 0 : 1];
  [status setStringValue:!available ? @"Trackpad settings are unavailable." :
    !devices ? @"No trackpad connected. Settings apply when a trackpad is connected." : @""];
}

- (void)changeSetting:(id)sender
{
  if (!settings) return;
  NSUInteger tracking = [trackingSlider integerValue], scrolling = [scrollingSlider integerValue];
  OSETrackpadOption options = [[settings objectForKey:@"options"] unsignedIntegerValue];
  if (sender == secondaryClick) {
    if ([secondaryClick indexOfSelectedItem] == 0) options |= OSETrackpadClickFinger;
    else options &= ~OSETrackpadClickFinger;
  } else if ([sender isKindOfClass:[NSButton class]]) {
    OSETrackpadOption option = [sender tag];
    if ([sender state] == NSOnState) options |= option;
    else options &= ~option;
  }
  if (tracking == [[settings objectForKey:@"tracking"] unsignedIntegerValue] &&
      scrolling == [[settings objectForKey:@"scrolling"] unsignedIntegerValue] &&
      options == [[settings objectForKey:@"options"] unsignedIntegerValue]) return;
  BOOL success = [mouse setTrackpadTracking:tracking scrolling:scrolling options:options];
  [settings release];
  settings = nil;
  [self refresh:nil];
  if (!success) {
    [status setStringValue:@"The trackpad could not apply this setting."];
    NSBeep();
  }
}

- (void)changeDoubleClick:(NSSlider *)sender
{
  // Read the shared mouse preferences afresh before updating the threshold.
  OSEMouse *current = [[OSEMouse new] autorelease];
  [current setDoubleClickSpeed:[sender integerValue]];
}

- (void)heading:(NSString *)title at:(NSPoint)origin
{
  NSTextField *field = PrefsLabel(view, NSMakeRect(origin.x, origin.y, 260, 22), title, NSLeftTextAlignment);
  [field setFont:[NSFont boldSystemFontOfSize:13]];
}

- (NSView *)view
{
  if (view) return view;
  mouse = [OSEMouse new];
  view = [[NSView alloc] initWithFrame:NSMakeRect(0, 0, PrefsPaneWidth, 409)];
  trackingSlider = PrefsSpeedSlider(view, 57, 336, 149, @"Tracking Speed", 10, nil, self, @selector(changeSetting:));
  doubleClickSlider = PrefsSpeedSlider(view, 259, 336, 149, @"Double-Click Speed",
    [[OSEMouse doubleClickIntervals] count], nil, self, @selector(changeDoubleClick:));
  scrollingSlider = PrefsSpeedSlider(view, 461, 336, 149, @"Scrolling Speed", 10, nil, self, @selector(changeSetting:));

  NSBox *line = [[[NSBox alloc] initWithFrame:NSMakeRect(20, 302, PrefsPaneWidth - 40, 1)] autorelease];
  [line setBoxType:NSBoxSeparator];
  [view addSubview:line];
  [self heading:@"One Finger" at:NSMakePoint(20, 265)];
  [self heading:@"Two Fingers" at:NSMakePoint(344, 265)];
  [self heading:@"Three Fingers" at:NSMakePoint(20, 153)];
  [self heading:@"Four Fingers" at:NSMakePoint(20, 92)];
  [self heading:@"Trackpad Options" at:NSMakePoint(344, 92)];
  for (NSUInteger i = 0; i < gestureCount; i++) {
    NSRect frame = NSMakeRect(gestures[i].x, gestures[i].y, 304, 23);
    NSButton *button = PrefsCheckbox(view, frame, gestures[i].title, self, @selector(changeSetting:));
    [button setToolTip:gestures[i].help];
    [button setTag:gestures[i].option];
    buttons[i] = button;
  }

  PrefsLabel(view, NSMakeRect(344, 188, 112, 22), @"Secondary Click:", NSLeftTextAlignment);
  secondaryClick = [[[NSPopUpButton alloc] initWithFrame:NSMakeRect(456, 185, 192, 26) pullsDown:NO] autorelease];
  [secondaryClick addItemsWithTitles:@[@"Two Fingers", @"Bottom Right Corner"]];
  [secondaryClick setToolTip:@"Choose how to perform a secondary click on a clickpad."];
  [secondaryClick setTarget:self];
  [secondaryClick setAction:@selector(changeSetting:)];
  [view addSubview:secondaryClick];

  status = PrefsLabel(view, NSMakeRect(20, 39, PrefsPaneWidth - 40, 20), @"", NSCenterTextAlignment);
  [status setFont:[NSFont systemFontOfSize:11]];
  bluetoothButton = PrefsButton(view, NSMakeRect(230, 9, 208, 28), @"Bluetooth Settings…", nil, @selector(openBluetooth:));
  return view;
}

- (void)setPaneWindow:(NSWindow *)window
{
  [timer invalidate];
  [timer release];
  timer = nil;
  if (window) {
    [settings release];
    settings = nil;
    [self refresh:nil];
    [bluetoothButton setEnabled:NSClassFromString(@"BluetoothPrefs") != Nil];
    timer = [[NSTimer scheduledTimerWithTimeInterval:2 target:self selector:@selector(refresh:)
                                           userInfo:nil repeats:YES] retain];
  }
}

- (NSArray *)searchTargets
{
  NSMutableArray *targets = [NSMutableArray arrayWithArray:@[
    @{@"id":@"tracking", @"title":@"Tracking Speed", @"aliases":@[@"trackpad speed", @"pointer", @"cursor"]},
    @{@"id":@"doubleClick", @"title":@"Double-Click Speed", @"aliases":@[@"double click", @"click delay"]},
    @{@"id":@"scrolling", @"title":@"Scrolling Speed", @"aliases":@[@"scroll speed"]},
    @{@"id":@"secondary", @"title":@"Secondary Click", @"aliases":@[@"right click", @"two fingers", @"corner click"]}
  ]];
  for (NSUInteger i = 0; i < gestureCount; i++)
    [targets addObject:@{@"id":gestures[i].identifier, @"title":gestures[i].title}];
  return targets;
}

- (NSView *)revealSearchTarget:(NSString *)identifier
{
  if ([identifier isEqual:@"tracking"]) return trackingSlider;
  if ([identifier isEqual:@"doubleClick"]) return doubleClickSlider;
  if ([identifier isEqual:@"scrolling"]) return scrollingSlider;
  if ([identifier isEqual:@"secondary"]) return secondaryClick;
  for (NSUInteger i = 0; i < gestureCount; i++)
    if ([identifier isEqual:gestures[i].identifier]) return buttons[i];
  return nil;
}

@end
