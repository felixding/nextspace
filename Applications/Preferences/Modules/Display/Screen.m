/* -*- mode: objc -*- */
//
// Project: Preferences
//
// Copyright (C) 2014-2019 Sergii Stoian
//
// This application is free software; you can redistribute it and/or
// modify it under the terms of the GNU General Public
// License as published by the Free Software Foundation; either
// version 2 of the License, or (at your option) any later version.
//
// This application is distributed in the hope that it will be useful,
// but WITHOUT ANY WARRANTY; without even the implied warranty of
// MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU
// Library General Public License for more details.
//
// You should have received a copy of the GNU General Public
// License along with this library; if not, write to the Free
// Software Foundation, Inc., 59 Temple Place, Suite 330, Boston, MA 02111 USA.
//

#import <AppKit/NSApplication.h>
#import <AppKit/NSNibLoading.h>
#import <AppKit/NSView.h>
#import <AppKit/NSBox.h>
#import <AppKit/NSImage.h>
#import <AppKit/NSButton.h>
#import <AppKit/NSGraphics.h>

#import <AppKit/PSOperators.h>
#import <AppKit/NSEvent.h>
#import <AppKit/NSWindow.h>

#import <AppKit/NSScreen.h>
#import <AppKit/NSPanel.h>

#import <SystemKit/OSEDisplay.h>
#import <SystemKit/OSESessionSettings.h>
#import <DesktopKit/NXTDisplayConfiguration.h>

#import "ScreenCanvas.h"
#import "DisplayBox.h"
#import "Screen.h"

@implementation ScreenPreferences

@synthesize dockImage;
@synthesize appIconYardImage;
@synthesize iconYardImage;

- (id)init
{
  NSString *imagePath;
  NSBundle *bundle;

  self = [super init];

  bundle = [NSBundle bundleForClass:[self class]];

  imagePath = [bundle pathForResource:@"dock" ofType:@"tiff"];
  dockImage = [[NSImage alloc] initWithContentsOfFile:imagePath];
  imagePath = [bundle pathForResource:@"appiconyard" ofType:@"tiff"];
  appIconYardImage = [[NSImage alloc] initWithContentsOfFile:imagePath];
  imagePath = [bundle pathForResource:@"iconyard" ofType:@"tiff"];
  iconYardImage = [[NSImage alloc] initWithContentsOfFile:imagePath];

  return self;
}

- (void)dealloc
{
  NSLog(@"Screen: -dealloc");
  [[NSNotificationCenter defaultCenter] removeObserver:self];

  [dockImage release];
  [appIconYardImage release];
  [iconYardImage release];

  [displayBoxList release]; [nativePositions release]; [dockDisplays release];
  [systemScreen release];
  [view release];

  [super dealloc];
}

- (void)awakeFromNib
{
  [view retain];
  [window release];

  systemScreen = [OSEScreen sharedScreen];
  [systemScreen retain];
  [systemScreen setUseAutosave:YES];
  if ([systemScreen isNativeDisplay]) {
    [applyBtn setHidden:YES];
    [revertBtn setHidden:YES];
    [view setFrameSize:NSMakeSize(540, 272)];
    NSTextField *instruction = [[[NSTextField alloc] initWithFrame:NSMakeRect(12, 234, 516, 24)] autorelease];
    [instruction setStringValue:@"Drag the displays to arrange them."];
    [instruction setEditable:NO]; [instruction setSelectable:NO];
    [instruction setBezeled:NO]; [instruction setDrawsBackground:NO];
    [view addSubview:instruction];
    [canvas setFrame:NSMakeRect(12, 48, 516, 178)];
    [setMainBtn setFrameOrigin:NSMakePoint(12, 12)];
    [setStateBtn setFrameOrigin:NSMakePoint(88, 12)];
  }

  // Get info about monitors and layout
  displayBoxList = [[NSMutableArray alloc] init];
  [self updateDisplayBoxList];

  [[NSNotificationCenter defaultCenter] addObserver:self
                                           selector:@selector(screenDidUpdate:)
                                               name:OSEScreenDidUpdateNotification
                                             object:systemScreen];

  // Open/close lid events
  [[NSNotificationCenter defaultCenter] addObserver:self
                                           selector:@selector(lidDidChange:)
                                               name:OSEPowerLidDidChangeNotification
                                             object:nil];

  [[NSNotificationCenter defaultCenter] addObserver:self
                                           selector:@selector(displayBoxPositionDidChange:)
                                               name:DisplayBoxPositionDidChangeNotification
                                             object:nil];
}

- (NSView *)view
{
  if (view == nil) {
    if (![NSBundle loadNibNamed:@"Screen" owner:self]) {
      NSLog(@"Screen.preferences: Could not load NIB, aborting.");
      return nil;
    }
  }

  return view;
}

//
// Action methods
//
- (void)displayBoxClicked:(DisplayBox *)sender
{
  [sender setSelected:YES];
  selectedBox = sender;
  for (DisplayBox *db in displayBoxList) {
    if (db != sender)
      [db setSelected:NO];
  }

  BOOL configurable = sender && [systemScreen supportsDisplayConfiguration];
  [setMainBtn setEnabled:(configurable && ![sender isMain] && [sender isActive])];

  [setStateBtn setTitle:[sender isActive] ? @"Disable" : @"Enable"];

  if (configurable && (([sender isActive] && [[systemScreen activeDisplays] count] > 1) ||
      (![sender isActive] && ![systemScreen isLidClosed]))) {
    [setStateBtn setEnabled:YES];
  } else {
    [setStateBtn setEnabled:NO];
  }
}

- (void)setMainDisplay:(id)sender
{
  OSEDisplay *display;

  display = [systemScreen displayWithName:selectedBox.displayName];
  if ([systemScreen isNativeDisplay]) {
    NSMutableArray *layout = [NSMutableArray array];
    for (NSDictionary *entry in [systemScreen currentLayout]) {
      NSMutableDictionary *changed = [[entry mutableCopy] autorelease];
      [changed setObject:[[entry objectForKey:OSEDisplayIDKey] isEqual:[display uniqueID]] ? @"YES" : @"NO"
        forKey:OSEDisplayIsMainKey];
      [layout addObject:changed];
    }
    NXTConfirmDisplayLayout(systemScreen, layout);
  } else [systemScreen setMainDisplay:display];
}

- (void)setDisplayState:(id)sender
{
  OSEDisplay *display;

  display = [systemScreen displayWithName:selectedBox.displayName];

  if ([systemScreen isNativeDisplay]) {
    BOOL enable = ![display isActive], primary = NO;
    NSMutableArray *layout = [NSMutableArray array];
    for (NSDictionary *entry in [systemScreen currentLayout]) {
      NSMutableDictionary *changed = [[entry mutableCopy] autorelease];
      if ([[entry objectForKey:OSEDisplayIDKey] isEqual:[display uniqueID]]) {
        [changed setObject:enable ? @"YES" : @"NO" forKey:OSEDisplayIsActiveKey];
        if (enable) [changed setObject:[entry objectForKey:OSEDisplayHiddenFrameKey] forKey:OSEDisplayFrameKey];
        else [changed setObject:@"NO" forKey:OSEDisplayIsMainKey];
      }
      primary |= [[changed objectForKey:OSEDisplayIsMainKey] boolValue];
      [layout addObject:changed];
    }
    if (!primary) for (NSMutableDictionary *entry in layout)
      if ([[entry objectForKey:OSEDisplayIsActiveKey] boolValue]) { [entry setObject:@"YES" forKey:OSEDisplayIsMainKey]; break; }
    NXTConfirmDisplayLayout(systemScreen, layout); return;
  }
  if ([[sender title] isEqualToString:@"Disable"]) {
    [systemScreen deactivateDisplay:display];
  } else {
    [systemScreen activateDisplay:display];
  }
}

- (void)revertArrangement:(id)sender
{
  if (![systemScreen isNativeDisplay]) [systemScreen applyDisplayLayout:[systemScreen arrangedDisplayLayout]];
  [self updateDisplayBoxList];

  [revertBtn setEnabled:NO];
  [applyBtn setEnabled:NO];
}

NSComparisonResult compareDisplayBoxes(DisplayBox *displayA, DisplayBox *displayB, void *context)
{
  NSPoint aPoint = displayA.frame.origin;
  NSPoint bPoint = displayB.frame.origin;
  BOOL aIsActive, bIsActive;

  aIsActive = [displayA.display isActive];
  bIsActive = [displayB.display isActive];

  if (aIsActive == NO && bIsActive == YES)
    return NSOrderedDescending;
  else if (aIsActive == YES && bIsActive == NO)
    return NSOrderedAscending;

  if (aPoint.x < bPoint.x || aPoint.y < bPoint.y)
    return NSOrderedAscending;
  else
    return NSOrderedDescending;
}

- (void)applyArrangement:(id)sender
{
  if ([systemScreen isNativeDisplay]) {
    if (scaleFactor <= 0) return;
    NSMutableArray *layout = [NSMutableArray array];
    for (NSDictionary *entry in [systemScreen currentLayout]) {
      NSMutableDictionary *changed = [[entry mutableCopy] autorelease];
      for (DisplayBox *box in displayBoxList) if ([[entry objectForKey:OSEDisplayIDKey] isEqual:[box.display uniqueID]]) {
        NSPoint original = [[nativePositions objectForKey:box.displayName] pointValue];
        if (NSEqualPoints([box frame].origin, original)) break;
        NSRect frame = NSRectFromString([entry objectForKey:OSEDisplayFrameKey]);
        frame.origin.x += round(([box frame].origin.x - original.x) / scaleFactor);
        frame.origin.y += round(([box frame].origin.y - original.y) / scaleFactor);
        NSRect positioned = [box frame];
        for (DisplayBox *other in displayBoxList) {
          if (other == box || ![other isActive]) continue;
          NSRect peer = [other frame], logical = other.displayFrame;
          if (NSMinY(positioned) < NSMaxY(peer) && NSMaxY(positioned) > NSMinY(peer)) {
            if (NSMaxX(positioned) == NSMinX(peer)) frame.origin.x = NSMinX(logical) - NSWidth(frame);
            if (NSMinX(positioned) == NSMaxX(peer)) frame.origin.x = NSMaxX(logical);
          }
          if (NSMinX(positioned) < NSMaxX(peer) && NSMaxX(positioned) > NSMinX(peer)) {
            if (NSMaxY(positioned) == NSMinY(peer)) frame.origin.y = NSMinY(logical) - NSHeight(frame);
            if (NSMinY(positioned) == NSMaxY(peer)) frame.origin.y = NSMaxY(logical);
          }
        }
        [changed setObject:NSStringFromRect(frame) forKey:OSEDisplayFrameKey];
      }
      [layout addObject:changed];
    }
    if (![layout isEqualToArray:[systemScreen currentLayout]])
      [systemScreen applyDisplayLayout:layout];
    [self updateDisplayBoxList]; [revertBtn setEnabled:NO]; [applyBtn setEnabled:NO]; return;
  }
  NSLog(@"Convert DisplayBox positions and set to OSEDisplay.");

  NSArray *dbList;
  NSArray *layout = [systemScreen currentLayout];
  NSMutableArray *newLayout = [NSMutableArray new];
  NSMutableDictionary *displayDesc;
  NSRect boxGroupRect = [canvas boxGroupRect];
  NSRect boxFrame, boxLastFrame;
  NSRect displayFrame, displayLastFrame;
  CGFloat xOffset = .0, yOffset = .0;

  dbList = [displayBoxList sortedArrayUsingFunction:compareDisplayBoxes context:NULL];
  displayLastFrame = NSMakeRect(0, 0, 0, 0);
  for (DisplayBox *db in dbList) {
    // 1. Get frame of OSEDisplay
    displayFrame = db.display.frame;

    // 2. Calculate NSPoint for OSEDisplay
    boxFrame = db.frame;

    if (NSIsEmptyRect(displayLastFrame) && boxFrame.origin.x == boxGroupRect.origin.x)
      displayFrame.origin.x = 0;
    else if (NSMinX(boxFrame) == NSMinX(boxLastFrame))  // top|bottom: left aligned
      displayFrame.origin.x = displayLastFrame.origin.x;
    else if (NSMaxX(boxFrame) == NSMaxX(boxLastFrame))  // top|bottom: right aligned
      displayFrame.origin.x = NSMaxX(displayLastFrame) - NSWidth(displayFrame);
    else if (NSMaxX(boxFrame) > NSMaxX(boxLastFrame))  // right
      displayFrame.origin.x = displayLastFrame.size.width;
    else  // left - starts new row of displays
      displayFrame.origin.x = NSMinX(displayLastFrame) - NSWidth(displayFrame);

    if (displayFrame.origin.x < xOffset)
      xOffset = fabs(displayFrame.origin.x);

    if (NSIsEmptyRect(displayLastFrame) && boxFrame.origin.y == boxGroupRect.origin.y)
      displayFrame.origin.y = 0;
    else if (NSMinY(boxFrame) == NSMinY(boxLastFrame))  // right|left: bottom aligned
      displayFrame.origin.y = displayLastFrame.origin.y;
    else if (NSMaxY(boxFrame) == NSMaxY(boxLastFrame))  // right|left: top aligned
      displayFrame.origin.y = NSMaxY(displayLastFrame) - NSHeight(displayFrame);
    else if (NSMaxY(boxFrame) > NSMaxY(boxLastFrame))  // top
      displayFrame.origin.y = NSHeight(displayLastFrame);
    else  // bottom - should never be called
      displayFrame.origin.y = NSMinY(displayLastFrame) - NSHeight(displayFrame);

    if (displayFrame.origin.y < yOffset)
      yOffset = fabs(displayFrame.origin.y);

    displayLastFrame = displayFrame;
    boxLastFrame = boxFrame;

    // 3. Change frame origin of OSEDisplay in layout description
    displayDesc = [[systemScreen descriptionOfDisplay:db.display inLayout:layout] mutableCopy];
    [displayDesc setObject:NSStringFromRect(displayFrame) forKey:OSEDisplayFrameKey];
    NSLog(@"Set frame for %@: %@", db.displayName, NSStringFromRect(displayFrame));
    [newLayout addObject:displayDesc];
    [displayDesc release];
  }

  if (xOffset > 0 || yOffset > 0) {
    for (NSMutableDictionary *d in newLayout) {
      displayFrame = NSRectFromString([d objectForKey:OSEDisplayFrameKey]);
      displayFrame.origin.x += xOffset;
      displayFrame.origin.y += yOffset;
      NSLog(@"Adjust frame for %@: %@", [d objectForKey:OSEDisplayNameKey],
            NSStringFromRect(displayFrame));
      [d setObject:NSStringFromRect(displayFrame) forKey:OSEDisplayFrameKey];
    }
  }

  [systemScreen applyDisplayLayout:newLayout];
  // [newLayout writeToFile:@"PreferencesDisplays.config" atomically:YES];
  [newLayout release];

  [revertBtn setEnabled:NO];
  [applyBtn setEnabled:NO];
}

//
// Helper methods
//

- (void)selectFirstEnabledMonitor
{
  for (DisplayBox *db in displayBoxList) {
    if ([[systemScreen displayWithName:db.displayName] isActive]) {
      [self displayBoxClicked:db];
      return;
    }
  }
  [self displayBoxClicked:nil];
}

- (BOOL)showsDockOnDisplay:(NSString *)name
{
  if (![systemScreen isNativeDisplay]) return [[systemScreen displayWithName:name] isMain];
  NSNumber *visible = [dockDisplays objectForKey:name];
  return !visible || [visible boolValue];
}

- (void)updateDockDisplays:(NSDictionary *)visibility
{
  ASSIGNCOPY(dockDisplays, visibility);
  for (DisplayBox *box in displayBoxList) [box setNeedsDisplay:YES];
}

// Translates OSEDisplay coordinates into ScreenCanvas coordinates
- (void)updateDisplayBoxList
{
  if ([systemScreen isNativeDisplay])
    [self updateDockDisplays:OSERequestSessionSettings(@{@"action": @"dock-displays"})];
  NSArray *displays;
  NSRect canvasRect = [[canvas contentView] frame];
  NSRect displayRect, dBoxRect;
  NSRect group = NSZeroRect;
  CGFloat dMaxWidth = 0.0, dMaxHeight = 0.0;
  CGFloat scaleWidth, scaleHeight;
  DisplayBox *dBox;

  // NSLog(@"Screen: update display box list.");

  NSString *selection = [[selectedBox.displayName copy] autorelease];
  selectedBox = nil;
  // Clear view and array
  for (dBox in displayBoxList) {
    [dBox removeFromSuperview];
  }
  [displayBoxList removeAllObjects];

  displays = [systemScreen connectedDisplays];

  // Calculate scale factor
  for (OSEDisplay *d in displays) {
    displayRect = [d isActive] ? d.frame : d.hiddenFrame;
    dMaxWidth = MAX(dMaxWidth, displayRect.size.width);
    dMaxHeight = MAX(dMaxHeight, displayRect.size.height);
    if (!NSIsEmptyRect(displayRect)) group = NSIsEmptyRect(group) ? displayRect : NSUnionRect(group, displayRect);
  }
  scaleWidth = (canvasRect.size.width / MAX(1, dMaxWidth)) / 3;
  scaleHeight = (canvasRect.size.height / MAX(1, dMaxHeight)) / 3;
  if ([systemScreen isNativeDisplay]) {
    scaleWidth = MAX(1, NSWidth(canvasRect) * 0.70) / MAX(1, NSWidth(group));
    scaleHeight = MAX(1, NSHeight(canvasRect) * 0.66) / MAX(1, NSHeight(group));
  }
  scaleFactor = (scaleWidth < scaleHeight) ? scaleWidth : scaleHeight;

  // Create and add display boxes
  for (OSEDisplay *d in displays) {
    if ([d isActive] == NO)
      displayRect = d.hiddenFrame;
    else
      displayRect = d.frame;

    dBoxRect.origin.x = floor(displayRect.origin.x * scaleFactor);
    /* The canvas content view and output coordinates both grow downward. */
    dBoxRect.origin.y = floor(displayRect.origin.y * scaleFactor);
    dBoxRect.size.width = MAX(1, floor(displayRect.size.width * scaleFactor));
    dBoxRect.size.height = MAX(1, floor(displayRect.size.height * scaleFactor));

    dBox = [[DisplayBox alloc] initWithFrame:dBoxRect display:d owner:self];
    dBox.displayFrame = displayRect;
    dBox.displayName = [d outputName];
    [dBox setActive:[d isActive]];
    [dBox setMain:[d isMain]];
    if ([displays indexOfObject:d] != 0) {
      [canvas addSubview:dBox positioned:NSWindowAbove relativeTo:[displayBoxList lastObject]];
    } else {
      [canvas addSubview:dBox];
    }
    [displayBoxList addObject:dBox];
    [dBox release];
  }

  [(ScreenCanvas *)canvas centerBoxes];
  NSMutableDictionary *positions = [NSMutableDictionary dictionary];
  for (DisplayBox *box in displayBoxList) [positions setObject:[NSValue valueWithPoint:[box frame].origin]
    forKey:box.displayName];
  [nativePositions release]; nativePositions = [positions copy];
  [applyBtn setEnabled:NO]; [revertBtn setEnabled:NO];
  for (DisplayBox *box in displayBoxList) {
    if ([box.displayName isEqual:selection]) {
      [self displayBoxClicked:box];
      return;
    }
  }
  [self selectFirstEnabledMonitor];
}

//
// Notifications
//
- (void)screenDidUpdate:(NSNotification *)aNotif
{
  NSLog(@"Screen: display configuration changed, refreshing...");
  if ([systemScreen isNativeDisplay] && [displayBoxList count] == [[systemScreen connectedDisplays] count]) {
    BOOL sameGeometry = YES;
    for (DisplayBox *box in displayBoxList) {
      OSEDisplay *display = [systemScreen displayWithName:box.displayName];
      if (!display) { sameGeometry = NO; break; }
      NSRect frame = [display isActive] ? [display frame] : [display hiddenFrame];
      if (![[display uniqueID] isEqual:[box.display uniqueID]] ||
          [display isActive] != [box isActive] || [display isMain] != [box isMain] ||
          !NSEqualRects(frame, box.displayFrame)) {
        sameGeometry = NO;
        break;
      }
    }
    if (sameGeometry) {
      [self updateDockDisplays:OSERequestSessionSettings(@{@"action": @"dock-displays"})];
      return;
    }
  }
  [self updateDisplayBoxList];
}

- (void)lidDidChange:(NSNotification *)aNotif
{
  OSEDisplay *builtinDisplay = nil;

  // for (DisplayBox *db in displayBoxList)
  for (OSEDisplay *d in [systemScreen connectedDisplays]) {
    if ([d isBuiltin]) {
      builtinDisplay = d;
      break;
    }
  }

  if (builtinDisplay) {
    if (![[aNotif object] isLidClosed] && ![builtinDisplay isActive]) {
      NSLog(@"Screen: activating display %@", [builtinDisplay outputName]);
      [systemScreen activateDisplay:builtinDisplay];
    } else if ([[aNotif object] isLidClosed] && [builtinDisplay isActive]) {
      NSLog(@"Screen: DEactivating display %@", [builtinDisplay outputName]);
      [systemScreen deactivateDisplay:builtinDisplay];
    }
  }
}

- (void)displayBoxPositionDidChange:(NSNotification *)aNotif
{
  if ([systemScreen isNativeDisplay]) {
    if ([displayBoxList containsObject:[aNotif object]])
      [self performSelector:@selector(applyArrangement:) withObject:nil afterDelay:0];
    return;
  }
  [revertBtn setEnabled:YES];
  [applyBtn setEnabled:YES];
}

@end
