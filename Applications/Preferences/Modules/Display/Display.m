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
#import <AppKit/NSButton.h>
#import <AppKit/NSSegmentedControl.h>
#import <AppKit/NSWindow.h>
#import <AppKit/NSScreen.h>
#import <AppKit/NSScrollView.h>
#import <AppKit/NSScroller.h>
#import <AppKit/NSClipView.h>
#import <AppKit/NSImage.h>
#import <AppKit/NSFont.h>
#import <AppKit/NSPopUpButton.h>
#import <AppKit/NSBrowser.h>
#import <AppKit/NSBrowserCell.h>
#import <AppKit/NSMatrix.h>
#import <AppKit/NSSlider.h>
#import <AppKit/NSTextField.h>
#import <DesktopKit/NXTDisplayConfiguration.h>

#import <SystemKit/OSEDefaults.h>
#import <DesktopKit/NXTNumericField.h>
#import <DesktopKit/NXTCountdownAlert.h>

#import <SystemKit/OSEScreen.h>
#import <SystemKit/OSEDisplay.h>
#import <SystemKit/OSESessionSettings.h>

#import <dispatch/dispatch.h>

#import "AppController.h"
#import "Display.h"
#import "Screen.h"
#import <AppKit/NSTabView.h>
#import <AppKit/NSTabViewItem.h>

static NSString *const DisplayDockVisibilityDidChange = @"DisplayDockVisibilityDidChange";
static const CGFloat displayTabHeaderHeight = 34;

@interface DisplayPrefs ()
- (void)selectDisplay:(OSEDisplay *)display;
- (void)reloadCompanions;
- (void)updateArrangementTab;
- (void)addDisplayActions;
- (void)gatherOnDisplay:(NSString *)name;
@end

@implementation DisplayPrefs

//
#pragma mark - Init & protocol
//

- (id)init
{
  NSBundle *bundle;
  NSString *imagePath;

  self = [super init];

  bundle = [NSBundle bundleForClass:[self class]];
  imagePath = [bundle pathForResource:@"Monitor" ofType:@"tiff"];
  image = [[NSImage alloc] initWithContentsOfFile:imagePath];

  lastGoodResolution = [NSMutableDictionary new];

  return self;
}

- (id)initForDisplayName:(NSString *)name
{
  if ((self = [self init])) {
    isCompanion = YES;
    selectedDisplayName = [name copy];
  }
  return self;
}

- (void)dealloc
{
  NSLog(@"DisplayPrefs -dealloc");

  [[NSNotificationCenter defaultCenter] removeObserver:self];
  if (systemScreen && ![systemScreen isNativeDisplay]) {
    [[NSDistributedNotificationCenter notificationCenterForType:GSPublicNotificationCenterType] removeObserver:self];
  }

  [image release];
  [companions release]; [displayWindow close]; [displayWindow release]; [hostDisplayName release];
  [gatheredDisplayName release]; [arrangementTab release];

  [arrangement release];
  [view release];
  [systemScreen release];
  if (saveConfigTimer) {
    [saveConfigTimer release];
  }
  [lastGoodResolution release];
  [selectedDisplay release]; [selectedDisplayName release];
  [super dealloc];
}

- (void)awakeFromNib
{
  [view retain];
  [window release];

  systemScreen = [OSEScreen sharedScreen];
  [systemScreen retain];
  [systemScreen setUseAutosave:YES];

  // Setup NXNumericField float constraints
  [gammaField setMinimumValue:0.1];
  [gammaField setMaximumValue:2.0];
  [[gammaField formatter] setMinimumIntegerDigits:1];
  [[gammaField formatter] setMinimumFractionDigits:2];

  // Setup NXNumericField integer constraints
  [brightnessField setMinimumValue:0.5];
  [brightnessField setMaximumValue:100.0];

  if ([systemScreen isNativeDisplay]) [self setupNativeControls];

  if (isCompanion) [self selectDisplay:[systemScreen displayWithName:selectedDisplayName]];
  else if ([systemScreen isNativeDisplay]) [self selectDisplay:[[systemScreen activeDisplays] firstObject]];
  else {
    [monitorsList loadColumnZero];
    [self selectFirstEnabledMonitor];
  }

  if (![systemScreen isNativeDisplay]) {
    [rotationBtn setEnabled:NO]; [reflectionBtn setEnabled:NO];
  }

  if (![systemScreen isNativeDisplay]) {
    NSView *colorGroup = [colorBtn superview];
    while (colorGroup && ![colorGroup isKindOfClass:[NSBox class]]) colorGroup = [colorGroup superview];
    if ([[(NSBox *)colorGroup title] isEqual:@"Background Color"]) [colorGroup removeFromSuperview];
    else [colorBtn setHidden:YES];
  }

  if (!isCompanion) arrangement = [ScreenPreferences new];
  NSView *layout = [arrangement view];
  if (layout) {
    NSView *settings = view;
    NSSize size = [settings frame].size;
    size.width = MAX(size.width, NSWidth([layout frame])) + 20;
    size.height = MAX(size.height, NSHeight([layout frame])) + ([systemScreen isNativeDisplay] ? 12 : 40);
    tabs = [[NSTabView alloc] initWithFrame:NSMakeRect(0, 0, size.width, size.height)];
    if ([systemScreen isNativeDisplay]) {
      [tabs setTabViewType:NSNoTabsNoBorder];
      [tabs setDelegate:self];
    }
    for (NSView *content in @[settings, layout]) {
      NSString *name = content == settings ? @"Display" : @"Arrangement";
      NSTabViewItem *tab = [[[NSTabViewItem alloc] initWithIdentifier:name] autorelease];
      [tab setLabel:name];
      NSView *page = [[[NSView alloc] initWithFrame:[tabs contentRect]] autorelease];
      [content setFrameOrigin:NSMakePoint(floor((NSWidth([page bounds]) - NSWidth([content frame])) / 2),
                                          floor((NSHeight([page bounds]) - NSHeight([content frame])) / 2))];
      [page addSubview:content];
      [tab setView:page];
      [tabs addTabViewItem:tab];
      if ([name isEqual:@"Arrangement"]) arrangementTab = [tab retain];
    }
    view = tabs;
    [settings release];
  }

  if ([systemScreen isNativeDisplay]) {
    [self addDisplayActions];
    [self updateArrangementTab];
  }

  if (!isCompanion)
    [[NSNotificationCenter defaultCenter] addObserver:self
                                             selector:@selector(screenDidUpdate:)
                                                 name:OSEScreenDidUpdateNotification
                                               object:systemScreen];
  if ([systemScreen isNativeDisplay])
    [[NSNotificationCenter defaultCenter] addObserver:self selector:@selector(dockVisibilityDidChange:)
      name:DisplayDockVisibilityDidChange object:nil];
  if (![systemScreen isNativeDisplay]) [[NSDistributedNotificationCenter notificationCenterForType:GSPublicNotificationCenterType]
      addObserver:self
         selector:@selector(screenDidChange:)
             name:OSEScreenDidChangeNotification
           object:nil];
}

- (NSView *)view
{
  if (view == nil) {
    if (![NSBundle loadNibNamed:@"Display" owner:self]) {
      NSLog(@"Display.preferences: Could not load NIB, aborting.");
      return nil;
    }
  }

  return view;
}

- (NSString *)buttonCaption
{
  return @"Display Preferences";
}

- (NSImage *)buttonImage
{
  return image;
}

- (NSArray *)searchTargets
{
  return @[
    @{@"id": @"scale", @"title": @"Fractional Scaling",
      @"aliases": @[@"display scale", @"HiDPI", @"effective size"]},
    @{@"id": @"dock", @"title": @"Show Dock on this display",
      @"aliases": @[@"dock monitor", @"dock display"]},
    @{@"id": @"arrangement", @"title": @"Arrangement",
      @"aliases": @[@"monitor position", @"main display", @"enable display", @"disable display"]},
    @{@"id": @"resolution", @"title": @"Resolution",
      @"aliases": @[@"screen size", @"monitor resolution", @"display mode", @"pixels"]},
    @{@"id": @"refreshRate", @"title": @"Refresh Rate",
      @"aliases": @[@"screen refresh", @"frequency", @"hertz", @"hz"]}
  ];
}

- (NSView *)revealSearchTarget:(NSString *)identifier
{
  if ([identifier isEqualToString:@"arrangement"]) {
    if (arrangementTab && ![[tabs tabViewItems] containsObject:arrangementTab]) return nil;
    [tabs selectTabViewItemWithIdentifier:@"Arrangement"];
    return [arrangement view];
  }
  [tabs selectTabViewItemWithIdentifier:@"Display"];
  if ([identifier isEqualToString:@"scale"]) return scaleBtn;
  if ([identifier isEqualToString:@"dock"]) return dockBtn;
  if ([identifier isEqualToString:@"resolution"]) {
    return resolutionsList ?: resolutionBtn;
  }
  if ([identifier isEqualToString:@"refreshRate"]) {
    return rateBtn;
  }
  return nil;
}

//
#pragma mark - Helper methods
//
static NSTextField *displayLabel(NSString *title, NSRect frame)
{
  NSTextField *label = [[[NSTextField alloc] initWithFrame:frame] autorelease];
  [label setStringValue:title];
  [label setEditable:NO]; [label setSelectable:NO]; [label setBezeled:NO];
  [label setDrawsBackground:NO]; [label setAlignment:NSRightTextAlignment];
  return label;
}

static void placeDisplayControl(NSView *control, NSView *parent, NSRect frame)
{
  [control retain];
  [control removeFromSuperview];
  [control setFrame:frame];
  [control setAutoresizingMask:NSViewNotSizable];
  [parent addSubview:control];
  [control release];
}

- (void)setupNativeControls
{
  NSView *original = view;
  CGFloat offset = 40;
  view = [[NSView alloc] initWithFrame:NSMakeRect(0, 0, 540, isCompanion ? 232 : 260)];
  if (!isCompanion) {
    displayNameLabel = displayLabel(@"", NSMakeRect(10, 226, 520, 24));
    [displayNameLabel setAlignment:NSCenterTextAlignment];
    [displayNameLabel setFont:[NSFont boldSystemFontOfSize:[NSFont systemFontSize]]];
    [view addSubview:displayNameLabel];
  }
  resolutionsList = monitorsList;
  [resolutionsList setTarget:self]; [resolutionsList setAction:@selector(resolutionClicked:)];
  placeDisplayControl(resolutionsList, view, NSMakeRect(12, 49, 184, 171));
  [resolutionsList loadColumnZero];
  colorsBtn = [[[NSPopUpButton alloc] initWithFrame:NSZeroRect pullsDown:NO] autorelease];
  [colorsBtn addItemWithTitle:@"Millions"];
  [colorsBtn setEnabled:NO];
  scaleBtn = [[[NSPopUpButton alloc] initWithFrame:NSZeroRect pullsDown:NO] autorelease];
  NSArray *labels = @[@"Colors:", @"Refresh Rate:", @"Fractional Scaling:", @"Rotation:"];
  NSArray *buttons = @[colorsBtn, rateBtn, scaleBtn, rotationBtn];
  for (NSUInteger row = 0; row < [buttons count]; row++) {
    CGFloat y = 190 - 32 * row;
    [view addSubview:displayLabel([labels objectAtIndex:row], NSMakeRect(164 + offset, y, 138, 24))];
    placeDisplayControl([buttons objectAtIndex:row], view, NSMakeRect(310 + offset, y, 176, 24));
  }
  for (NSInteger numerator = 120; numerator <= 240; numerator += 30) {
    [scaleBtn addItemWithTitle:[NSString stringWithFormat:@"%ld%%", (long)(numerator * 100 / 120)]];
    [[scaleBtn lastItem] setTag:numerator];
  }
  [scaleBtn setTarget:self]; [scaleBtn setAction:@selector(nativeDisplayChanged:)];

  NSTextField *sizeLabel = displayLabel(@"Effective Size:", NSMakeRect(12, 25, 184, 22));
  [sizeLabel setAlignment:NSLeftTextAlignment]; [view addSubview:sizeLabel];
  effectiveSize = displayLabel(@"", NSMakeRect(12, 5, 184, 22));
  [effectiveSize setAlignment:NSLeftTextAlignment]; [view addSubview:effectiveSize];

  dockBtn = [[[NSButton alloc] initWithFrame:NSZeroRect] autorelease];
  [dockBtn setButtonType:NSSwitchButton];
  [dockBtn setTitle:@"Show Dock on this display"];
  [dockBtn setState:NSOnState];
  [dockBtn setTarget:self]; [dockBtn setAction:@selector(dockVisibilityChanged:)];
  [view addSubview:dockBtn];
  NSMutableArray *keyViews = [NSMutableArray array];
  [keyViews addObject:resolutionsList];
  [keyViews addObjectsFromArray:buttons];
  [keyViews addObject:dockBtn];
  for (NSUInteger i = 0; i < [keyViews count]; i++)
    [[keyViews objectAtIndex:i] setNextKeyView:[keyViews objectAtIndex:(i + 1) % [keyViews count]]];
  monitorsList = nil; resolutionBtn = nil; reflectionBtn = nil;
  gammaSlider = nil; gammaField = nil; brightnessSlider = nil; brightnessField = nil;
  monitorsScroll = nil; brightnessBox = nil; colorBtn = nil;
  [original release];
  [rotationBtn removeAllItems];
  for (NSInteger turn = 0; turn < 4; turn++) {
    [rotationBtn addItemWithTitle:[NSString stringWithFormat:@"%ld degrees", (long)turn * 90]];
    [[rotationBtn lastItem] setTag:turn];
  }
  [rotationBtn setTarget:self]; [rotationBtn setAction:@selector(nativeDisplayChanged:)];
}

- (void)updateArrangementTab
{
  if (!arrangementTab || ![systemScreen isNativeDisplay]) return;
  BOOL present = [[tabs tabViewItems] containsObject:arrangementTab];
  BOOL available = [[systemScreen connectedDisplays] count] > 1;
  if (available && !present) [tabs addTabViewItem:arrangementTab];
  if (!available && present) {
    [tabs selectTabViewItemWithIdentifier:@"Display"];
    [tabs removeTabViewItem:arrangementTab];
  }
  [tabSelector setHidden:!available];
  for (NSTabViewItem *item in [tabs tabViewItems]) {
    NSView *page = [item view];
    NSView *content = [[page subviews] firstObject];
    [content setFrameOrigin:NSMakePoint(floor((NSWidth([tabs contentRect]) - NSWidth([content frame])) / 2),
                                        floor((NSHeight([tabs contentRect]) - NSHeight([content frame])) / 2))];
  }
  NSSize size = [view frame].size;
  CGFloat height = NSMaxY([tabs frame]) + (available ? displayTabHeaderHeight : 0);
  if (size.height != height) {
    [view setFrameSize:NSMakeSize(size.width, height)];
    [[NSNotificationCenter defaultCenter] postNotificationName:PrefsPaneSizeDidChangeNotification object:view];
  }
}

- (void)selectDisplayTab:(id)sender
{
  [tabs selectTabViewItemWithIdentifier:[tabSelector selectedSegment] == 0 ? @"Display" : @"Arrangement"];
}

- (void)tabView:(NSTabView *)tabView didSelectTabViewItem:(NSTabViewItem *)item
{
  BOOL displayTab = [[item identifier] isEqual:@"Display"];
  [tabSelector setSelectedSegment:displayTab ? 0 : 1];
  [dockBtn setHidden:!displayTab];
}

- (void)addDisplayActions
{
  NSView *body = view;
  NSSize size = [body frame].size;
  view = [[NSView alloc] initWithFrame:NSMakeRect(0, 0, size.width, size.height + 40)];
  [body setFrameOrigin:NSMakePoint(0, 40)];
  [view addSubview:body];
  if (!isCompanion) {
    tabSelector = [[[NSSegmentedControl alloc] initWithFrame:NSMakeRect((size.width - 210) / 2,
      size.height + 44, 210, 26)] autorelease];
    [tabSelector setSegmentCount:2];
    [tabSelector setLabel:@"Display" forSegment:0]; [tabSelector setWidth:92 forSegment:0];
    [tabSelector setLabel:@"Arrangement" forSegment:1]; [tabSelector setWidth:118 forSegment:1];
    [tabSelector setSelectedSegment:0];
    [tabSelector setTarget:self]; [tabSelector setAction:@selector(selectDisplayTab:)];
    [tabSelector setHidden:YES];
    [view addSubview:tabSelector];
  }
  placeDisplayControl(dockBtn, view, NSMakeRect(12, 8, 250, 26));
  [body release];
  gatherBtn = [[[NSButton alloc] initWithFrame:NSMakeRect(size.width - 264, 8, 126, 26)] autorelease];
  [gatherBtn setTitle:@"Gather Windows"];
  [gatherBtn setTarget:self]; [gatherBtn setAction:@selector(gatherWindows:)];
  [gatherBtn setEnabled:[[systemScreen activeDisplays] count] > 1];
  [view addSubview:gatherBtn];
  NSButton *detect = [[[NSButton alloc] initWithFrame:NSMakeRect(size.width - 132, 8, 126, 26)] autorelease];
  [detect setTitle:@"Detect Displays"];
  [detect setTarget:self]; [detect setAction:@selector(detectDisplays:)];
  [view addSubview:detect];
  [gatherBtn setNextKeyView:detect];
  [detect setNextKeyView:resolutionsList];
  [dockBtn setNextKeyView:gatherBtn];
}

- (void)detectDisplays:(id)sender
{
  [systemScreen refreshDisplays];
}

- (void)gatherWindows:(id)sender
{
  if (isCompanion) [owner gatherOnDisplay:owner->gatheredDisplayName ?: selectedDisplayName];
  else [self gatherOnDisplay:gatheredDisplayName ?: hostDisplayName];
}

- (void)updateNativeControls
{
  BOOL configurable = [systemScreen supportsDisplayTransactions] && [selectedDisplay isActive];
  [resolutionsList setEnabled:configurable];
  [rateBtn setEnabled:configurable && [[rateBtn itemArray] count] > 1];
  [scaleBtn setEnabled:configurable]; [rotationBtn setEnabled:configurable];
  NSUInteger scale = [selectedDisplay scaleNumerator];
  if (scale && ![[scaleBtn menu] itemWithTag:scale]) {
    [scaleBtn addItemWithTitle:[NSString stringWithFormat:@"%g%%", scale * 100.0 / 120]];
    [[scaleBtn lastItem] setTag:scale];
  }
  if (scale) {
    if ([scaleBtn itemWithTitle:@"Unavailable"]) [scaleBtn removeItemWithTitle:@"Unavailable"];
    [scaleBtn selectItemWithTag:scale];
  } else {
    if (![scaleBtn itemWithTitle:@"Unavailable"]) [scaleBtn addItemWithTitle:@"Unavailable"];
    [scaleBtn selectItemWithTitle:@"Unavailable"];
  }
  [rotationBtn selectItemWithTag:[selectedDisplay transform] & 3];
  NSSize logical = [selectedDisplay frame].size;
  [effectiveSize setStringValue:[NSString stringWithFormat:@"%g x %g points", logical.width, logical.height]];
  NSDictionary *visibility = OSERequestSessionSettings(@{@"action": @"dock-displays"});
  [self updateDockVisibility:visibility];
}

- (void)updateDockVisibility:(NSDictionary *)visibility
{
  NSString *name = [selectedDisplay outputName];
  NSNumber *shown = name ? [visibility objectForKey:name] : nil;
  [dockBtn setEnabled:shown != nil && [selectedDisplay isActive]];
  [dockBtn setState:shown && ![shown boolValue] ? NSOffState : NSOnState];
}

- (void)dockVisibilityDidChange:(NSNotification *)notification
{
  [self updateDockVisibility:[notification userInfo]];
  [arrangement updateDockDisplays:[notification userInfo]];
}

- (void)dockVisibilityChanged:(id)sender
{
  NSString *output = [selectedDisplay outputName];
  if (!output) return;
  [[self retain] autorelease];
  NSDictionary *result = OSERequestSessionSettings(@{@"action": @"dock-displays", @"output": output,
    @"visible": @([dockBtn state] == NSOnState)});
  if (!result) [self updateNativeControls];
  else [[NSNotificationCenter defaultCenter] postNotificationName:DisplayDockVisibilityDidChange
    object:self userInfo:result];
}
- (void)nativeDisplayChanged:(id)sender
{
  if (![systemScreen supportsDisplayTransactions] || ![selectedDisplay isActive]) return;
  [[self retain] autorelease];
  NSDictionary *mode = [[rateBtn selectedItem] representedObject];
  if (!mode) return;
  NSArray *current = [systemScreen currentLayout];
  NSMutableArray *layout = [NSMutableArray array];
  for (NSDictionary *entry in current) {
    NSMutableDictionary *changed = [[entry mutableCopy] autorelease];
    if ([[entry objectForKey:OSEDisplayIDKey] isEqual:[selectedDisplay uniqueID]]) {
      [changed setObject:mode forKey:OSEDisplayModeKey];
      [changed setObject:[NSNumber numberWithInteger:[[scaleBtn selectedItem] tag]] forKey:OSEDisplayScaleKey];
      [changed setObject:[NSNumber numberWithInteger:[[rotationBtn selectedItem] tag] |
        ([selectedDisplay transform] & 4)] forKey:OSEDisplayTransformKey];
    }
    [layout addObject:changed];
  }
  if (![current isEqualToArray:layout]) NXTConfirmDisplayLayout(systemScreen, layout);
}

- (void)fillRateButton
{
  NSString *resBtnTitle;
  NSString *rateTitle;
  NSString *resolutionTitle;
  NSDictionary *res;
  double rateValue = 0.0;
  NSString *rateFormat = @"%.2f Hz";

  [rateBtn removeAllItems];

  // Fill the buttion with items
  resBtnTitle = resolutionsList ? [[resolutionsList selectedCell] title] : [resolutionBtn titleOfSelectedItem];
  for (res in [selectedDisplay allResolutions]) {
    resolutionTitle = [res objectForKey:OSEDisplayResolutionNameKey];
    if ([resolutionTitle isEqualToString:resBtnTitle]) {
      rateValue = [[res objectForKey:OSEDisplayResolutionRateKey] doubleValue];
      rateTitle = [NSString stringWithFormat:rateFormat, rateValue];
      [rateBtn addItemWithTitle:rateTitle];
      [[rateBtn itemWithTitle:rateTitle] setRepresentedObject:res];
    }
  }
}

- (void)updateRateButton
{
  NSString *rateTitle;

  if ([[rateBtn itemArray] count] == 1) {
    [rateBtn setEnabled:NO];
  } else {
    rateTitle = [NSString stringWithFormat:@"%.2f Hz", selectedDisplay.activeRate];
    [rateBtn selectItemWithTitle:rateTitle];
    [rateBtn setEnabled:YES];
  }  
}

- (void)setResolution
{
  NSDictionary *activeResolution;
  // NSString *resolutionTitle;
  NSDictionary *targetResolution = [[rateBtn selectedCell] representedObject];
  NSString *targetResolutionTitle = nil;
  NSString *lastGoodResolutionTitle = nil;

  if (targetResolution == nil) {
    NSLog(@"%s - resolution dictionary is nil! Resolution button is %@", __func__,
          [resolutionBtn title]);
    return;
  }

  targetResolutionTitle = [targetResolution objectForKey:OSEDisplayResolutionNameKey];
  if (lastGoodResolution) {
    lastGoodResolutionTitle = [lastGoodResolution objectForKey:OSEDisplayResolutionNameKey];
  }
  if (lastGoodResolution && [lastGoodResolutionTitle isEqualToString:targetResolutionTitle] &&
      [lastGoodResolution objectForKey:OSEDisplayResolutionRateKey] ==
          [targetResolution objectForKey:OSEDisplayResolutionRateKey]) {
    return;
  }

  // Save current resolution
  // activeResolution = [selectedDisplay activeResolution];
  // NSLog(@"%s: saving last good resolution - %@", __func__,
  //       [activeResolution objectForKey:OSEDisplayResolutionNameKey]);
  // [lastGoodResolution setObject:[selectedDisplay activeResolution]
  //                        forKey:[selectedDisplay outputName]];

  // Set resolution only to active display.
  // Display activating implemented in 'Screen' Preferences' module.
  if ([selectedDisplay isActive]) {
    // NSLog(@"%s - %@", __func__, [[rateBtn selectedCell] representedObject]);
    [systemScreen setDisplay:selectedDisplay resolution:[[rateBtn selectedCell] representedObject]];
  }
}

- (void)selectFirstEnabledMonitor
{
  NSArray *cells = [[monitorsList matrixInColumn:0] cells];

  for (int i = 0; i < [cells count]; i++) {
    if ([[cells objectAtIndex:i] isEnabled] == YES) {
      [monitorsList selectRow:i inColumn:0];
      break;
    }
  }

  [self monitorsListClicked:monitorsList];
}

- (void)saveDisplayConfig
{
  NSLog(@"Display: save current Display.confg");
  [systemScreen saveCurrentDisplayLayout];
}

//
#pragma mark - Action methods
//
- (IBAction)monitorsListClicked:(id)sender
{
  [self selectDisplay:[[sender selectedCell] representedObject]];
}

- (void)selectDisplay:(OSEDisplay *)display
{
  NSString *resolutionTitle;
  NSDictionary *activeResolution;

  ASSIGN(selectedDisplay, display);
  if (display || !isCompanion) ASSIGNCOPY(selectedDisplayName, [selectedDisplay outputName]);
  [displayNameLabel setStringValue:selectedDisplayName ?: @""];
  [gatherBtn setEnabled:[[systemScreen activeDisplays] count] > 1];
  if (!selectedDisplay) {
    [resolutionBtn removeAllItems]; [rateBtn removeAllItems];
    [resolutionBtn setEnabled:NO];
    [resolutionsList reloadColumn:0]; [resolutionsList setEnabled:NO];
    for (id control in @[rateBtn, rotationBtn]) [control setEnabled:NO];
    [reflectionBtn setEnabled:NO]; [gammaSlider setEnabled:NO]; [gammaField setEnabled:NO];
    [brightnessSlider setEnabled:NO]; [brightnessField setEnabled:NO];
    [scaleBtn setEnabled:NO]; [dockBtn setEnabled:NO];
    [effectiveSize setStringValue:@"Unavailable"];
    return;
  }
  NSLog(@"%s: selected monitor with title: %@", __func__, [selectedDisplay outputName]);

  // Resolution
  activeResolution = [selectedDisplay activeResolution];
  resolutionTitle = [activeResolution objectForKey:OSEDisplayResolutionNameKey];
  if (resolutionsList) {
    [resolutionsList reloadColumn:0];
    NSArray *cells = [[resolutionsList matrixInColumn:0] cells];
    for (NSUInteger row = 0; row < [cells count]; row++) {
      if ([[[cells objectAtIndex:row] title] isEqual:resolutionTitle]) {
        [resolutionsList selectRow:row inColumn:0];
        break;
      }
    }
  } else {
    [resolutionBtn removeAllItems];
    for (NSDictionary *res in [selectedDisplay allResolutions])
      [resolutionBtn addItemWithTitle:[res objectForKey:OSEDisplayResolutionNameKey]];
    [resolutionBtn selectItemWithTitle:resolutionTitle];
  }
  [lastGoodResolution setObject:activeResolution forKey:selectedDisplayName];
  NSLog(@"%s: last good reolution: %@", __func__, resolutionTitle);

  // Rate button filled here. Items tagged with resolution description object
  [self fillRateButton];
  [self updateRateButton];
  if ([systemScreen isNativeDisplay]) [self updateNativeControls];

  if ([selectedDisplay isGammaSupported] == YES) {
    [gammaSlider setEnabled:YES];
    [gammaField setEnabled:YES];
    [brightnessSlider setEnabled:YES];
    [brightnessField setEnabled:YES];
    [self updateGammaValues];
  } else {
    [gammaSlider setEnabled:NO];
    [gammaField setEnabled:NO];
    [brightnessSlider setEnabled:NO];
    [brightnessField setEnabled:NO];
  }
}

- (void)updateGammaValues
{
  NSString *gamma = [NSString stringWithFormat:@"%.2f", [selectedDisplay gamma]];
  [gammaSlider setFloatValue:[gamma floatValue]]; [gammaField setStringValue:gamma];
  CGFloat brightness = [selectedDisplay gammaBrightness] * 100;
  [brightnessSlider setFloatValue:brightness];
  [brightnessField setStringValue:[NSString stringWithFormat:@"%.0f", brightness]];
}

- (IBAction)resolutionClicked:(id)sender
{
  [self fillRateButton];
  if ([systemScreen isNativeDisplay]) [self nativeDisplayChanged:sender];
  else [self setResolution];
  [self updateRateButton];
}

- (IBAction)rateClicked:(id)sender
{
  if ([systemScreen isNativeDisplay]) [self nativeDisplayChanged:sender];
  else [self setResolution];
}

- (IBAction)sliderMoved:(id)sender
{
  CGFloat value = [sender floatValue];

  [saveConfigTimer invalidate];
  [saveConfigTimer release];
  saveConfigTimer = [NSTimer scheduledTimerWithTimeInterval:2
                                                     target:self
                                                   selector:@selector(saveDisplayConfig)
                                                   userInfo:nil
                                                    repeats:NO];
  [saveConfigTimer retain];

  if (sender == gammaSlider) {
    // NSLog(@"Gamma slider moved");
    [gammaField setStringValue:[NSString stringWithFormat:@"%.2f", value]];

    if ([systemScreen isNativeDisplay]) { [selectedDisplay setGamma:value]; [self updateGammaValues]; }
    else dispatch_async(dispatch_get_global_queue(DISPATCH_QUEUE_PRIORITY_HIGH, 0), ^{
      [selectedDisplay setGamma:value];
    });
  } else if (sender == brightnessSlider) {
    // NSLog(@"Brightness slider moved");
    // if (value > 1.0) value = 1.0;
    [brightnessField setIntValue:[sender intValue]];
    if ([systemScreen isNativeDisplay]) { [selectedDisplay setGammaBrightness:value / 100]; [self updateGammaValues]; }
    else dispatch_async(dispatch_get_global_queue(DISPATCH_QUEUE_PRIORITY_HIGH, 0), ^{
      [selectedDisplay setGammaBrightness:value / 100];
    });
  } else {
    NSLog(@"Unknown slider moved");
  }
}

//
#pragma mark - Browser delegate (monitors list)
//
- (NSString *)browser:(NSBrowser *)sender titleOfColumn:(NSInteger)column
{
  if (column > 0)
    return @"";

  return sender == resolutionsList ? @"Resolutions" : @"Monitors";
}

- (void)browser:(NSBrowser *)sender
    createRowsForColumn:(NSInteger)column
               inMatrix:(NSMatrix *)matrix
{
  NSBrowserCell *bc;

  if (column > 0)
    return;

  if (sender == resolutionsList) {
    NSMutableSet *added = [NSMutableSet set];
    for (NSDictionary *mode in [selectedDisplay allResolutions]) {
      NSString *title = [mode objectForKey:OSEDisplayResolutionNameKey];
      if ([added containsObject:title]) continue;
      [added addObject:title];
      [matrix addRow];
      bc = [matrix cellAtRow:[matrix numberOfRows] - 1 column:0];
      [bc setTitle:title]; [bc setLeaf:YES]; [bc setEnabled:[selectedDisplay isActive]];
    }
    return;
  }

  for (OSEDisplay *d in [systemScreen connectedDisplays]) {
    [matrix addRow];
    bc = [matrix cellAtRow:[matrix numberOfRows] - 1 column:0];
    [bc setTitle:[d outputName]];
    [bc setRepresentedObject:d];
    [bc setLeaf:YES];
    [bc setRefusesFirstResponder:YES];
    [bc setEnabled:[d isActive]];
  }
}

//
#pragma mark - TextField Delegate
//
- (void)controlTextDidEndEditing:(NSNotification *)aNotification
{
  id tf = [aNotification object];
  CGFloat value = [tf floatValue];

  NSLog(@"Display set gamma: %f", value);

  if (tf == gammaField) {
    [gammaSlider setFloatValue:value];
    [selectedDisplay setGamma:value];
    [tf setFloatValue:value];
  } else if (tf == brightnessField) {
    [selectedDisplay setGammaBrightness:value / 100];
    value = [selectedDisplay gammaBrightness] * 100;
    [brightnessSlider setFloatValue:value];
    // [tf setIntValue:[strVal intValue]];
    [tf setFloatValue:value];
  }

  if ([systemScreen isNativeDisplay]) [self updateGammaValues];
  // Gamma changes also need to reach the saved display profile.
  // That's why saving display configuration is here.
  [systemScreen saveCurrentDisplayLayout];
}

// Notifications
- (void)selectMonitorNamed:(NSString *)name
{
  if ([systemScreen isNativeDisplay]) {
    OSEDisplay *display = [systemScreen displayWithName:name];
    if (![display isActive]) display = [[systemScreen activeDisplays] firstObject];
    [self selectDisplay:display];
    return;
  }
  NSArray *cells = [[monitorsList matrixInColumn:0] cells];
  for (NSUInteger index = 0; index < [cells count]; index++) {
    id cell = [cells objectAtIndex:index];
    if ([cell isEnabled] && [[cell title] isEqual:name]) {
      [monitorsList selectRow:index inColumn:0]; [self monitorsListClicked:monitorsList]; return;
    }
  }
  [self selectFirstEnabledMonitor];
}

- (void)screenDidUpdate:(NSNotification *)aNotif
{
  NSString *name = [[selectedDisplayName copy] autorelease];
  [self updateArrangementTab];
  [monitorsList reloadColumn:0];
  [self selectMonitorNamed:name];
  [self reloadCompanions];
}

static NSRect displayWindowFrame(OSEDisplay *display, CGFloat bottom)
{
  NSRect frame = [display frame];
  frame.origin.y = bottom - NSMaxY(frame);
  return frame;
}

static NSRect displayWorkFrame(NSRect frame)
{
  for (NSScreen *screen in [NSScreen screens]) {
    if (NSEqualRects([screen frame], frame)) {
      NSRect visible = NSIntersectionRect([screen visibleFrame], frame);
      if (!NSIsEmptyRect(visible)) return visible;
    }
  }
  return frame;
}

- (void)showOnDisplay:(NSRect)screen
{
  BOOL newWindow = !displayWindow;
  NSView *content = [self view];
  if (!content || NSIsEmptyRect(screen) || NSIsEmptyRect([content frame])) return;
  NSSize size = [content frame].size;
  if (newWindow) {
    displayWindow = [[NSWindow alloc] initWithContentRect:NSMakeRect(0, 0, size.width, size.height)
      styleMask:NSTitledWindowMask backing:NSBackingStoreBuffered defer:YES];
    [displayWindow setReleasedWhenClosed:NO];
    NSScrollView *scroll = [[[NSScrollView alloc] initWithFrame:[content frame]] autorelease];
    [scroll setBorderType:NSNoBorder];
    [scroll setBackgroundColor:[NSColor windowBackgroundColor]];
    [scroll setDocumentView:content];
    [displayWindow setContentView:scroll];
    [[NSNotificationCenter defaultCenter] addObserver:self selector:@selector(companionMoved:)
      name:NSWindowDidMoveNotification object:displayWindow];
  }
  [displayWindow setTitle:[NSString stringWithFormat:@"Displays — %@", selectedDisplayName]];
  NSRect work = displayWorkFrame(screen);
  NSSize room = [displayWindow contentRectForFrameRect:work].size;
  CGFloat scrollbar = [NSScroller scrollerWidth];
  BOOL vertical = size.height > room.height, horizontal = size.width > room.width;
  vertical |= horizontal && size.height + scrollbar > room.height;
  horizontal |= vertical && size.width + scrollbar > room.width;
  NSRect frame = [displayWindow frameRectForContentRect:NSMakeRect(0, 0,
    MAX(1, MIN(room.width, size.width + (vertical ? scrollbar : 0))),
    MAX(1, MIN(room.height, size.height + (horizontal ? scrollbar : 0))))];
  NSRect previous = [displayWindow frame];
  NSScrollView *scroll = (NSScrollView *)[displayWindow contentView];
  if (newWindow || !NSEqualRects(screen, displayFrame) ||
      !NSEqualSizes(previous.size, frame.size) || !NSContainsRect(work, previous)) {
    BOOL recenter = newWindow || !NSEqualRects(screen, displayFrame);
    frame.origin = recenter ? NSMakePoint(round(NSMidX(work) - NSWidth(frame) / 2),
                                          round(NSMidY(work) - NSHeight(frame) / 2)) :
      NSMakePoint(MAX(NSMinX(work), MIN(previous.origin.x, NSMaxX(work) - NSWidth(frame))),
                  MAX(NSMinY(work), MIN(previous.origin.y, NSMaxY(work) - NSHeight(frame))));
    displayFrame = screen;
    [scroll setHasVerticalScroller:vertical];
    [scroll setHasHorizontalScroller:horizontal];
    [displayWindow setFrame:frame display:NO];
    if (recenter && vertical) {
      NSClipView *clip = [scroll contentView];
      [clip scrollToPoint:NSMakePoint(0, MAX(0, NSHeight([content bounds]) - NSHeight([clip bounds])))];
      [scroll reflectScrolledClipView:clip];
    }
  }
  if (![displayWindow isVisible]) [displayWindow orderFront:nil];
}

- (void)companionMoved:(NSNotification *)notification
{
  NSRect frame = [displayWindow frame];
  if (!NSIsEmptyRect(displayFrame) && NSIsEmptyRect(NSIntersectionRect(frame, displayFrame)))
    [displayWindow setFrameOrigin:NSMakePoint(round(NSMidX(displayFrame) - NSWidth(frame) / 2),
      round(NSMidY(displayFrame) - NSHeight(frame) / 2))];
}

- (void)closeCompanions:(NSNotification *)notification
{
  for (DisplayPrefs *pane in [companions allValues]) [pane->displayWindow orderOut:nil];
  [companions removeAllObjects];
  [gatheredDisplayName release]; gatheredDisplayName = nil;
}

- (void)hostMoved:(NSNotification *)notification
{
  if (gatheredDisplayName) return;
  NSRect frame = [hostWindow frame];
  if (!NSPointInRect(NSMakePoint(NSMidX(frame), NSMidY(frame)), hostDisplayFrame)) [self reloadCompanions];
}

- (void)hostOpened:(NSNotification *)notification { [self reloadCompanions]; }

- (void)setPaneWindow:(NSWindow *)paneWindow
{
  if (![systemScreen isNativeDisplay] || isCompanion) return;
  NSNotificationCenter *center = [NSNotificationCenter defaultCenter];
  if (paneWindow != hostWindow) {
    if (hostWindow) {
      [center removeObserver:self name:nil object:hostWindow];
      [self closeCompanions:nil];
    }
    hostWindow = paneWindow;
    [hostDisplayName release]; hostDisplayName = nil;
    if (hostWindow) {
      if (!companions) companions = [NSMutableDictionary new];
      for (NSString *name in @[NSWindowDidBecomeKeyNotification, NSWindowDidDeminiaturizeNotification])
        [center addObserver:self selector:@selector(hostOpened:) name:name object:hostWindow];
      for (NSString *name in @[NSWindowWillCloseNotification, NSWindowWillMiniaturizeNotification])
        [center addObserver:self selector:@selector(closeCompanions:) name:name object:hostWindow];
      [center addObserver:self selector:@selector(hostMoved:) name:NSWindowDidMoveNotification object:hostWindow];
    }
  }
  [self reloadCompanions];
}

- (void)reloadCompanions
{
  if (![hostWindow isVisible] || [hostWindow isMiniaturized]) return;
  NSArray *displays = [systemScreen activeDisplays];
  CGFloat bottom = MAX(0, NSMaxY([systemScreen logicalBounds]));
  OSEDisplay *gathered = [systemScreen displayWithName:gatheredDisplayName];
  if (gatheredDisplayName && ![gathered isActive]) {
    [gatheredDisplayName release]; gatheredDisplayName = nil; gathered = nil;
  }
  OSEDisplay *host = gathered ? [systemScreen displayWithName:hostDisplayName] : nil;
  if (![host isActive]) host = nil;
  CGFloat largest = -1;
  for (OSEDisplay *display in host ? @[] : displays) {
    NSRect frame = displayWindowFrame(display, bottom);
    NSRect overlap = NSIntersectionRect(frame, [hostWindow frame]);
    CGFloat area = NSWidth(overlap) * NSHeight(overlap);
    if (area > largest) { largest = area; host = display; hostDisplayFrame = frame; }
  }
  if (host) hostDisplayFrame = displayWindowFrame(host, bottom);
  if (![[host outputName] isEqual:hostDisplayName]) {
    ASSIGNCOPY(hostDisplayName, [host outputName]);
    [self selectMonitorNamed:hostDisplayName];
  }
  NSArray *names = [displays valueForKey:@"outputName"];
  for (NSString *name in [companions allKeys]) {
    if ([name isEqual:hostDisplayName] || ![names containsObject:name]) {
      DisplayPrefs *pane = [companions objectForKey:name];
      [pane->displayWindow orderOut:nil];
      [companions removeObjectForKey:name];
    }
  }
  for (OSEDisplay *display in displays) {
    NSString *name = [display outputName];
    if ([name isEqual:hostDisplayName]) continue;
    DisplayPrefs *pane = [companions objectForKey:name];
    if (!pane) {
      pane = [[[DisplayPrefs alloc] initForDisplayName:name] autorelease];
      pane->owner = self;
      [companions setObject:pane forKey:name];
    }
    [pane showOnDisplay:displayWindowFrame(gathered ?: display, bottom)];
    if (pane->displayWindow && pane->selectedDisplay != display) [pane selectDisplay:display];
  }
}

- (void)gatherOnDisplay:(NSString *)name
{
  OSEDisplay *display = [systemScreen displayWithName:name];
  if (![display isActive] || !hostWindow) return;
  ASSIGNCOPY(gatheredDisplayName, name);
  [self reloadCompanions];
  NSRect screen = displayWindowFrame(display, MAX(0, NSMaxY([systemScreen logicalBounds])));
  NSRect work = displayWorkFrame(screen);
  NSMutableArray *windows = [NSMutableArray arrayWithObject:hostWindow];
  for (NSString *key in [[companions allKeys] sortedArrayUsingSelector:@selector(compare:)]) {
    DisplayPrefs *pane = [companions objectForKey:key];
    if (pane->displayWindow) [windows addObject:pane->displayWindow];
  }
  CGFloat totalWidth = MAX(0, (NSInteger)[windows count] - 1) * 12;
  for (NSWindow *panel in windows) totalWidth += NSWidth([panel frame]);
  BOOL sideBySide = totalWidth <= NSWidth(work);
  CGFloat nextX = NSMidX(work) - totalWidth / 2;
  NSUInteger index = 0;
  for (NSWindow *panel in windows) {
    NSSize size = [panel frame].size;
    CGFloat x = sideBySide ? nextX : NSMinX(work) + 24 + index * 28;
    CGFloat y = sideBySide ? NSMidY(work) - size.height / 2 : NSMaxY(work) - size.height - 24 - index * 28;
    [panel setFrameOrigin:NSMakePoint(MAX(NSMinX(work), MIN(x, NSMaxX(work) - size.width)),
                                      MAX(NSMinY(work), MIN(y, NSMaxY(work) - size.height)))];
    if (sideBySide) [panel orderFront:nil];
    else [panel makeKeyAndOrderFront:nil];
    nextX += size.width + 12;
    index++;
  }
}

- (void)screenDidChange:(NSNotification *)aNotif
{
  if ([systemScreen isNativeDisplay]) return;
  NXTCountdownAlert *alert;
  NSDictionary *oldResolution = [lastGoodResolution objectForKey:[selectedDisplay outputName]];
  NSDictionary *activeResolution = [selectedDisplay activeResolution];

  NSLog(@"%s: Received ScreenDidChange notification", __func__);

  if ([[activeResolution objectForKey:OSEDisplayResolutionNameKey]
          isEqualToString:[oldResolution objectForKey:OSEDisplayResolutionNameKey]] != NO) {
    NSLog(@"%s: Resolution has been reverted to last good. Keep it!", __func__);
    return;
  }

    alert = [[NXTCountdownAlert alloc]
          initWithTitle:@"Display resolution"
                message:@"Do you want to keep current display resolution?\n"
                         "Resolution will be reverted in %i seconds."
          defaultButton:@"Revert"
        alternateButton:@"Keep"
            otherButton:nil];
  [alert setCountDownPeriod:5];

  if ([alert runModal] == NSAlertDefaultReturn) {
    NSDictionary *goodResolution = [lastGoodResolution objectForKey:[selectedDisplay outputName]];
    NSLog(@"%s: %@ goodResolution: %@", __func__, [selectedDisplay outputName], lastGoodResolution);
    if (goodResolution) {
      NSLog(@"Revert resoltuion to previous - %@.", goodResolution);
      [systemScreen setDisplay:selectedDisplay resolution:goodResolution];
    } else {
      NSLog(@"%s: PROBLEM: can't revert to previous resolution - it's nil", __func__);
    }
  } else {
    NSLog(@"Keep current resoltuion.");
  }
  [alert release];
}


@end
