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

#import <AppKit/NSImage.h>
#import <AppKit/NSColorWell.h>
#import <Preferences.h>

@class OSEScreen, NSPopUpButton, NSTextField, NSButton, NSBrowser;
@class OSEDisplay, NSTabView, NSTabViewItem, NSSegmentedControl, ScreenPreferences;

@interface DisplayPrefs : NSObject <PrefsModule>
{
  id view;
  id window;
  id brightnessBox;
  id brightnessField;
  id brightnessSlider;
  id gammaField;
  id gammaSlider;
  id monitorsList;
  id monitorsScroll;
  id rateBtn;
  id resolutionBtn;
  id rotationBtn;
  id reflectionBtn;
  NSColorWell *colorBtn;
  NSBrowser *resolutionsList;
  NSPopUpButton *colorsBtn, *scaleBtn;
  NSButton *dockBtn, *gatherBtn;
  NSTextField *effectiveSize, *displayNameLabel;

  NSImage *image;
  OSEScreen *systemScreen;
  OSEDisplay *selectedDisplay;
  NSString *selectedDisplayName;
  NSTabView *tabs;
  NSTabViewItem *arrangementTab;
  NSSegmentedControl *tabSelector;
  ScreenPreferences *arrangement;
  BOOL isCompanion;
  DisplayPrefs *owner;
  NSWindow *hostWindow, *displayWindow;
  NSMutableDictionary *companions;
  NSString *hostDisplayName, *gatheredDisplayName;
  NSRect displayFrame, hostDisplayFrame;

  // "Display output name" = {<Resolution disctonary>}
  NSMutableDictionary *lastGoodResolution;
  NSTimer *saveConfigTimer;
}

//
// Helper methods
//
- (void)fillRateButton;
- (void)setResolution;
- (void)selectFirstEnabledMonitor;

@end
