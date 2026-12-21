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

#import "PrefsControls.h"
#import "Mouse.h"
#import <SystemKit/OSEMouse.h>
#include <math.h>

@implementation Mouse

- (void)dealloc
{
  [mouse release];
  [image release];
  [view release];
  [super dealloc];
}

- (NSString *)buttonCaption { return @"Mouse Preferences"; }

- (NSImage *)buttonImage
{
  if (!image) {
    NSString *path = [[NSBundle bundleForClass:[self class]] pathForResource:@"Mouse" ofType:@"tiff"];
    image = [[NSImage alloc] initWithContentsOfFile:path];
  }
  return image;
}

- (void)refreshSettings
{
  [mouse release];
  [[NSUserDefaults standardUserDefaults] synchronize];
  mouse = [OSEMouse new];
  [trackingSlider setIntegerValue:lround(4.5 * ([mouse normalizedAcceleration] + 1))];
  [doubleClickSlider setIntegerValue:[mouse doubleClickSpeed]];
  [scrollingSlider setIntegerValue:MAX(0, MIN(7, [mouse wheelScrollLines] - 1))];
  [primaryButtonMatrix selectCellWithTag:[mouse primaryButtonOnRight]];
}

- (NSView *)view
{
  if (view) return view;
  view = [[NSView alloc] initWithFrame:NSMakeRect(0, 0, PrefsPaneWidth, 255)];
  // RegularMouse.nib places the two columns 240 points apart.
  trackingSlider = PrefsSpeedSlider(view, 137, 182, 153, @"Tracking Speed", 10, nil, self, @selector(changeTracking:));
  scrollingSlider = PrefsSpeedSlider(view, 137, 100, 153, @"Scrolling Speed", 8, nil, self, @selector(changeScrolling:));
  doubleClickSlider = PrefsSpeedSlider(view, 377, 182, 153, @"Double-Click Speed",
    [[OSEMouse doubleClickIntervals] count], nil, self, @selector(changeDoubleClick:));

  NSBox *separator = [[[NSBox alloc] initWithFrame:NSMakeRect(333, 60, 1, 170)] autorelease];
  [separator setBoxType:NSBoxSeparator];
  [view addSubview:separator];
  PrefsLabel(view, NSMakeRect(376, 135, 200, 20), @"Primary mouse button:", NSLeftTextAlignment);
  NSButtonCell *radio = [[[NSButtonCell alloc] initTextCell:@""] autorelease];
  [radio setButtonType:NSRadioButton];
  primaryButtonMatrix = [[[NSMatrix alloc] initWithFrame:NSMakeRect(377, 82, 130, 48)
    mode:NSRadioModeMatrix prototype:radio numberOfRows:2 numberOfColumns:1] autorelease];
  [primaryButtonMatrix setCellSize:NSMakeSize(130, 23)];
  [primaryButtonMatrix setIntercellSpacing:NSMakeSize(0, 2)];
  for (NSInteger i = 0; i < 2; i++) {
    NSButtonCell *cell = [primaryButtonMatrix cellAtRow:i column:0];
    [cell setTitle:i == 0 ? @"Left" : @"Right"];
    [cell setTag:i];
  }
  [primaryButtonMatrix setTarget:self];
  [primaryButtonMatrix setAction:@selector(changePrimaryButton:)];
  [view addSubview:primaryButtonMatrix];

  bluetoothButton = PrefsButton(view, NSMakeRect(230, 14, 208, 28), @"Set Up Bluetooth Mouse…", nil, @selector(openBluetoothSetup:));
  return view;
}

- (void)setPaneWindow:(NSWindow *)window
{
  if (window) {
    [self refreshSettings];
    [bluetoothButton setEnabled:NSClassFromString(@"BluetoothPrefs") != Nil];
  }
}

- (NSArray *)searchTargets
{
  return @[@{@"id":@"tracking", @"title":@"Tracking Speed", @"aliases":@[@"mouse speed", @"pointer", @"cursor", @"sensitivity"]},
           @{@"id":@"doubleClick", @"title":@"Double-Click Speed", @"aliases":@[@"double click", @"click delay"]},
           @{@"id":@"scrolling", @"title":@"Scrolling Speed", @"aliases":@[@"wheel", @"scroll speed"]},
           @{@"id":@"primary", @"title":@"Primary mouse button", @"aliases":@[@"left handed", @"right handed", @"swap mouse buttons"]}];
}

- (NSView *)revealSearchTarget:(NSString *)identifier
{
  if ([identifier isEqual:@"tracking"]) return trackingSlider;
  if ([identifier isEqual:@"doubleClick"]) return doubleClickSlider;
  if ([identifier isEqual:@"scrolling"]) return scrollingSlider;
  if ([identifier isEqual:@"primary"]) return primaryButtonMatrix;
  return nil;
}

- (void)changeTracking:(NSSlider *)sender
{
  double speed = 2.0 * [sender integerValue] / 9 - 1;
  if (![mouse setNormalizedAcceleration:speed profile:[mouse accelerationProfile]]) {
    [trackingSlider setIntegerValue:lround(4.5 * ([mouse normalizedAcceleration] + 1))];
    NSBeep();
  }
}

- (NSArray *)doubleClickIntervals
{
  return [OSEMouse doubleClickIntervals];
}

- (void)changeDoubleClick:(NSSlider *)sender
{
  [mouse setDoubleClickSpeed:[sender integerValue]];
}

- (void)changeScrolling:(NSSlider *)sender
{
  [mouse setWheelScrollLines:[sender integerValue] + 1];
  [mouse saveToDefaults];
}

- (void)changePrimaryButton:(NSMatrix *)sender
{
  [mouse setPrimaryButtonOnRight:[[sender selectedCell] tag] == 1];
}

@end
