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

#import <AppKit/AppKit.h>
#import <DesktopKit/NXTBundle.h>
#import <DesktopKit/NXTSearchField.h>
#import <GNUstepGUI/GSTheme.h>
#include <objc/runtime.h>

#import "Preferences.h"
#import "PrefsController.h"

static NSString * const overviewTitle = @"System Preferences";
enum {
  toolbarHeight = 36,
  panesPerRow = 7,
  paneColumnWidth = 78,
  gridInset = 10,
  headingInset = 13,
  overviewWidth = panesPerRow * paneColumnWidth + 2 * gridInset,
  rowHeight = 96,
  overviewBottomInset = 6,
  paneTopInset = 24,
  paneIconSize = 36,
  paneIconInset = 4,
  paneCaptionGap = 2
};

static const struct {
  NSString *title;
  struct {
    NSString *title;
    NSString *moduleClass;
    NSString *keywords;
  } panes[panesPerRow];
} categories[] = {
  {@"Personal", {
    {@"Appearance", @"Font", @"fonts typography"},
    {@"Desktop", @"ScreenPreferences", @"background wallpaper screen"},
    {@"Dock", nil, nil},
    {@"Workspaces", nil, @"desktops"},
    {@"Language & Text", @"Localization", @"language locale region formats"},
  }},
  {@"Hardware", {
    {@"Displays", @"DisplayPrefs", @"screen monitor resolution scale"},
    {@"Power", @"Power", @"battery sleep energy"},
    {@"Keyboard", @"Keyboard", @"shortcuts layouts key repeat"},
    {@"Mouse", @"Mouse", @"pointer buttons clicks"},
    {@"Trackpad", nil, @"touchpad gestures"},
    {@"Printers", nil, @"printing"},
    {@"Sound", @"Sound", @"audio volume speakers microphone"},
  }},
  {@"Connectivity", {
    {@"Network", @"NetworkPrefs", @"wifi wi-fi ethernet"},
    {@"Bluetooth", nil, nil},
    {@"Sharing", nil, nil},
  }},
  {@"System", {
    {@"Users & Login", @"Login", @"accounts password"},
    {@"Date & Time", @"Date", @"clock calendar time zone"},
    {@"Updates", nil, @"software update"},
  }},
};
enum {
  categoryCount = sizeof(categories) / sizeof(categories[0]),
  overviewHeight = categoryCount * rowHeight + overviewBottomInset
};

static NSTextField *label(NSRect frame, NSString *title)
{
  NSTextField *field = [[[NSTextField alloc] initWithFrame:frame] autorelease];
  [field setStringValue:title];
  [field setEditable:NO];
  [field setSelectable:NO];
  [field setBordered:NO];
  [field setBezeled:NO];
  [field setDrawsBackground:NO];
  return field;
}

static NSColor *overviewBackground(void)
{
  return [[NSColor windowBackgroundColor] blendedColorWithFraction:0.78 ofColor:[NSColor textBackgroundColor]];
}

static NSBox *addFill(NSView *view, NSRect frame, NSColor *color)
{
  NSBox *fill = [[[NSBox alloc] initWithFrame:frame] autorelease];
  [fill setBoxType:NSBoxCustom];
  [fill setBorderType:NSNoBorder];
  [fill setTitlePosition:NSNoTitle];
  [fill setFillColor:color];
  [fill setAutoresizingMask:NSViewWidthSizable];
  [view addSubview:fill];
  return fill;
}

@interface PrefsToolbarButtonCell : NSButtonCell
+ (instancetype)cellWithDirection:(NSInteger)direction;
@end

@implementation PrefsToolbarButtonCell

+ (instancetype)cellWithDirection:(NSInteger)direction
{
  PrefsToolbarButtonCell *cell = [[[self alloc] initTextCell:@""] autorelease];
  [cell setTag:direction];
  return cell;
}

- (void)drawBezelWithFrame:(NSRect)frame inView:(NSView *)view
{
  NSInteger direction = [self tag];
  NSRect bezel = frame;
  // Clip the inner bevels so the two arrows share one divider.
  if (direction != 0) {
    bezel.size.width += 2;
    if (direction > 0) {
      bezel.origin.x -= 2;
    }
  }

  [NSGraphicsContext saveGraphicsState];
  NSRectClip(frame);
  BOOL pressed = [self isHighlighted];
  NSColor *face = pressed ? [NSColor selectedControlColor] : [NSColor controlBackgroundColor];
  [face setFill];
  NSRectFill(frame);
  GSTheme *theme = [GSTheme theme];
  if (pressed) {
    [theme drawGrayBezel:bezel withClip:frame];
  } else {
    [theme drawButton:bezel withClip:frame];
  }
  if (direction > 0) {
    [[NSColor controlShadowColor] setFill];
    NSRectFill(NSMakeRect(NSMinX(frame), NSMinY(frame) + 2, 1, NSHeight(frame) - 4));
  }
  [NSGraphicsContext restoreGraphicsState];
}

- (void)drawInteriorWithFrame:(NSRect)frame inView:(NSView *)view
{
  NSInteger direction = [self tag];
  if (direction == 0) {
    [super drawInteriorWithFrame:frame inView:view];
    return;
  }

  CGFloat x = NSMidX(frame);
  CGFloat y = NSMidY(frame);
  NSBezierPath *arrow = [NSBezierPath bezierPath];
  [arrow moveToPoint:NSMakePoint(x + 3 * direction, y)];
  [arrow lineToPoint:NSMakePoint(x - 3 * direction, y + 4)];
  [arrow lineToPoint:NSMakePoint(x - 3 * direction, y - 4)];
  [arrow closePath];
  NSColor *color = [self isEnabled] ? [NSColor controlTextColor] : [NSColor disabledControlTextColor];
  [color setFill];
  [arrow fill];
}

@end

@interface PrefsPaneCell : NSButtonCell
@end

@implementation PrefsPaneCell

- (NSRect)imageRectForBounds:(NSRect)bounds
{
  CGFloat y = [[self controlView] isFlipped] ? NSMinY(bounds) + paneIconInset
                                          : NSMaxY(bounds) - paneIconInset - paneIconSize;
  return NSMakeRect(NSMidX(bounds) - paneIconSize / 2, y, paneIconSize, paneIconSize);
}

- (void)drawInteriorWithFrame:(NSRect)frame inView:(NSView *)view
{
  NSRect iconRect = [self imageRectForBounds:frame];
  [self drawImage:[self image] withFrame:iconRect inView:view];

  NSRect caption;
  NSRect unused;
  NSDivideRect(frame, &unused, &caption, paneIconInset + paneIconSize + paneCaptionGap,
               [view isFlipped] ? NSMinYEdge : NSMaxYEdge);
  [[self attributedTitle] drawWithRect:caption options:NSStringDrawingUsesLineFragmentOrigin];
}

@end

@interface PrefsSpotlightFade : NSAnimation
{
  NSView *view;
}
- (id)initWithView:(NSView *)target;
@end

@implementation PrefsSpotlightFade

- (id)initWithView:(NSView *)target
{
  self = [super initWithDuration:0.14 animationCurve:NSAnimationEaseInOut];
  if (self) {
    view = target;
    [self setAnimationBlockingMode:NSAnimationNonblocking];
    [self setFrameRate:60];
  }
  return self;
}

- (void)setCurrentProgress:(NSAnimationProgress)progress
{
  [super setCurrentProgress:progress];
  [[view superview] setNeedsDisplay:YES];
}

@end

@interface PrefsSpotlight : NSView <NSAnimationDelegate>
{
  NSArray *spotCenters;
  NSAnimation *fade;
  CGFloat fadeFrom;
  BOOL searching;
}
- (void)setSpotCenters:(NSArray *)centers;
@end

@implementation PrefsSpotlight

- (void)dealloc
{
  [fade setDelegate:nil];
  [fade stopAnimation];
  [fade release];
  [spotCenters release];
  [super dealloc];
}

- (CGFloat)shadeLevel
{
  CGFloat target = searching ? 1 : 0;
  return fade ? fadeFrom + (target - fadeFrom) * [fade currentValue] : target;
}

- (void)setSpotCenters:(NSArray *)centers
{
  BOOL active = centers != nil;
  if (active == searching && (!active || [centers isEqualToArray:spotCenters])) {
    return;
  }
  if (active) {
    [spotCenters release];
    spotCenters = [centers copy];
  }
  if (active != searching) {
    CGFloat level = [self shadeLevel];
    [fade setDelegate:nil];
    [fade stopAnimation];
    [fade release];
    fadeFrom = level;
    searching = active;

    fade = [[PrefsSpotlightFade alloc] initWithView:self];
    [fade setDelegate:self];
    [self setHidden:NO];
    [fade startAnimation];
  }
  [[self superview] setNeedsDisplay:YES];
}

- (void)animationDidEnd:(NSAnimation *)animation
{
  [self setHidden:!searching];
  [[self superview] setNeedsDisplay:YES];
}

- (NSView *)hitTest:(NSPoint)point
{
  return nil;
}

- (void)drawRect:(NSRect)dirtyRect
{
  const CGFloat radius = paneColumnWidth / 2.0;
  const CGFloat dimAmount = 0.19 * [self shadeLevel];
  if (dimAmount <= 0) {
    return;
  }
  NSColor *shade = [NSColor colorWithCalibratedRed:0.05 green:0.05 blue:0.05 alpha:dimAmount];
  NSBezierPath *outsideSpots = [NSBezierPath bezierPathWithRect:[self bounds]];
  NSMutableArray *spots = [NSMutableArray arrayWithCapacity:[spotCenters count]];
  [outsideSpots setWindingRule:NSEvenOddWindingRule];
  for (NSValue *value in spotCenters) {
    NSPoint center = [value pointValue];
    center.y -= 8; // Let the light reach the pane caption.
    NSRect bounds = NSMakeRect(center.x - radius, center.y - radius, 2 * radius, 2 * radius);
    NSBezierPath *spot = [NSBezierPath bezierPathWithOvalInRect:bounds];
    [spots addObject:spot];
    [outsideSpots appendBezierPath:spot];
  }
  [shade setFill];
  [outsideSpots fill];

  NSGradient *edge = [[[NSGradient alloc] initWithColors:@[
    [shade colorWithAlphaComponent:0],
    [shade colorWithAlphaComponent:dimAmount * 0.12],
    [shade colorWithAlphaComponent:dimAmount * 0.38],
    [shade colorWithAlphaComponent:dimAmount * 0.79],
    shade
  ]] autorelease];
  for (NSUInteger index = 0; index < [spots count]; index++) {
    NSBezierPath *spot = [spots objectAtIndex:index];
    NSRect bounds = [spot bounds];
    NSPoint center = NSMakePoint(NSMidX(bounds), NSMidY(bounds));
    // The first spotlight marks the pane opened by Return.
    CGFloat coreRadius = index == 0 ? radius - 4 : 14;
    [NSGraphicsContext saveGraphicsState];
    [spot addClip];
    [edge drawFromCenter:center radius:coreRadius toCenter:center radius:radius options:0];
    [NSGraphicsContext restoreGraphicsState];
  }
}

@end

@interface PrefsController () <NSTextFieldDelegate, NSMenuValidation>
{
  NSWindow *window;
  NSBox *pageBox;
  NSView *page;
  NSViewAnimation *pageResize;
  NSView *overview;
  PrefsSpotlight *spotlight;
  NSTextField *noResults;
  NSButton *paneButtons[categoryCount][panesPerRow];
  NSButton *backButton;
  NSButton *forwardButton;
  NSButton *showAllButton;
  NXTSearchField *searchField;
  NSMutableDictionary *modules;
  NSMutableArray *history;
  NSUInteger historyIndex;
}

- (void)showCurrentPage;
- (void)clearSearch;

@end

@implementation PrefsController

- (NSButton *)button:(NSString *)title frame:(NSRect)frame action:(SEL)action
              inView:(NSView *)view cell:(NSButtonCell *)cell
{
  NSButton *button = [[[NSButton alloc] initWithFrame:frame] autorelease];
  [button setCell:cell];
  [button setTitle:title];
  [button setBezelStyle:NSRegularSquareBezelStyle];
  [button setTarget:self];
  [button setAction:action];
  [view addSubview:button];
  return button;
}

- (void)buildToolbar:(NSView *)toolbar
{
  const CGFloat inset = 12;
  const CGFloat controlHeight = 24;
  const CGFloat controlY = (toolbarHeight - controlHeight) / 2;
  NSFont *toolbarFont = [NSFont systemFontOfSize:12];
  NSColor *toolbarColor = [[NSColor windowBackgroundColor] blendedColorWithFraction:0.16
                                                                          ofColor:[NSColor textBackgroundColor]];
  addFill(toolbar, [toolbar bounds], toolbarColor);

  NSRect arrowFrame = NSMakeRect(inset, controlY, 26, controlHeight);
  backButton = [self button:@"Back" frame:arrowFrame action:@selector(goBack:)
                     inView:toolbar cell:[PrefsToolbarButtonCell cellWithDirection:-1]];
  arrowFrame = NSOffsetRect(arrowFrame, NSWidth(arrowFrame), 0);
  forwardButton = [self button:@"Forward" frame:arrowFrame action:@selector(goForward:)
                         inView:toolbar cell:[PrefsToolbarButtonCell cellWithDirection:1]];
  showAllButton = [self button:@"Show All" frame:NSMakeRect(NSMaxX(arrowFrame) + 10, controlY, 76, controlHeight)
                       action:@selector(showAll:)
                       inView:toolbar cell:[PrefsToolbarButtonCell cellWithDirection:0]];
  [showAllButton setFont:toolbarFont];
  [backButton setToolTip:@"Back"];
  [forwardButton setToolTip:@"Forward"];

  const CGFloat searchWidth = 172;
  NSRect searchFrame = NSMakeRect(NSWidth([toolbar bounds]) - inset - searchWidth, controlY, searchWidth, controlHeight);
  searchField = [[[NXTSearchField alloc] initWithFrame:searchFrame] autorelease];
  [searchField setAutoresizingMask:NSViewMinXMargin];
  [searchField setFont:toolbarFont];
  [searchField setDelegate:self];
  [searchField setTarget:self];
  [searchField setAction:@selector(submitSearch:)];
  [(NSSearchFieldCell *)[searchField cell] setSendsWholeSearchString:YES];
  [toolbar addSubview:searchField];
  NSColor *rule = [[NSColor controlShadowColor] blendedColorWithFraction:0.62 ofColor:toolbarColor];
  addFill(toolbar, NSMakeRect(0, 0, NSWidth([toolbar bounds]), 1), rule);
}

- (void)buildOverviewWithModules:(NSArray *)installedModules
{
  NSMutableDictionary *byClass = [NSMutableDictionary dictionary];
  for (id<PrefsModule> module in installedModules) {
    [byClass setObject:module forKey:NSStringFromClass([module class])];
  }

  overview = [[NSView alloc] initWithFrame:NSMakeRect(0, 0, overviewWidth, overviewHeight)];
  [overview setAutoresizingMask:NSViewWidthSizable];
  NSColor *background = overviewBackground();
  NSColor *alternate = [background blendedColorWithFraction:0.12 ofColor:[NSColor windowBackgroundColor]];
  NSColor *rule = [background blendedColorWithFraction:0.28 ofColor:[NSColor windowBackgroundColor]];
  NSColor *headingColor = [[NSColor controlTextColor] blendedColorWithFraction:0.16 ofColor:background];
  NSFont *headingFont = [NSFont boldSystemFontOfSize:12];
  NSFont *captionFont = [NSFont labelFontOfSize:11];
  NSMutableParagraphStyle *captionStyle = [[[NSMutableParagraphStyle alloc] init] autorelease];
  [captionStyle setAlignment:NSCenterTextAlignment];
  [captionStyle setLineBreakMode:NSLineBreakByWordWrapping];
  [captionStyle setMaximumLineHeight:ceil([captionFont ascender] - [captionFont descender])];
  NSDictionary *captionAttributes = @{
    NSFontAttributeName: captionFont,
    NSForegroundColorAttributeName: [NSColor controlTextColor],
    NSParagraphStyleAttributeName: captionStyle
  };
  NSBundle *bundle = [NSBundle mainBundle];
  for (NSUInteger group = 0; group < categoryCount; group++) {
    CGFloat bottomInset = group == categoryCount - 1 ? overviewBottomInset : 0;
    CGFloat height = rowHeight + bottomInset;
    CGFloat y = overviewHeight - (group + 1) * rowHeight - bottomInset;
    NSView *row = [[[NSView alloc] initWithFrame:NSMakeRect(0, y, overviewWidth, height)] autorelease];
    [row setAutoresizingMask:NSViewWidthSizable];
    [overview addSubview:row];
    if (group % 2) {
      addFill(row, [row bounds], alternate);
    }
    if (group > 0) {
      addFill(row, NSMakeRect(0, height - 1, overviewWidth, 1), rule);
    }
    NSTextField *heading = label(NSMakeRect(headingInset, height - paneTopInset, overviewWidth - 2 * headingInset, 18),
                                 categories[group].title);
    [heading setFont:headingFont];
    [heading setTextColor:headingColor];
    [row addSubview:heading];

    for (NSUInteger column = 0; column < panesPerRow && categories[group].panes[column].title; column++) {
      NSString *title = categories[group].panes[column].title;
      NSString *className = categories[group].panes[column].moduleClass;
      id<PrefsModule> module = className ? [byClass objectForKey:className] : nil;
      if (module) {
        [modules setObject:module forKey:title];
      }

      NSString *path = [bundle pathForResource:title ofType:@"tiff" inDirectory:@"PaneIcons"];
      NSImage *icon = path ? [[[NSImage alloc] initWithContentsOfFile:path] autorelease] : nil;
      if (!icon) {
        icon = [[[module buttonImage] copy] autorelease];
      }
      if (!icon) {
        path = [bundle pathForResource:title ofType:@"png" inDirectory:@"PaneIcons"];
        icon = path ? [[[NSImage alloc] initWithContentsOfFile:path] autorelease] : nil;
      }
      NSSize size = [icon size];
      if (size.width > 0 && size.height > 0) {
        CGFloat scale = paneIconSize / MAX(size.width, size.height);
        [icon setSize:NSMakeSize(size.width * scale, size.height * scale)];
      }

      PrefsPaneCell *cell = [[[PrefsPaneCell alloc] initTextCell:title] autorelease];
      CGFloat x = gridInset + column * paneColumnWidth;
      NSButton *button = [self button:title frame:NSMakeRect(x, bottomInset, paneColumnWidth, rowHeight - paneTopInset)
                              action:@selector(openPane:) inView:row cell:cell];
      paneButtons[group][column] = button;
      [cell setAttributedTitle:[[[NSAttributedString alloc] initWithString:title attributes:captionAttributes] autorelease]];
      [button setImage:icon];
      [button setImagePosition:icon ? NSImageAbove : NSNoImage];
      [button setShowsBorderOnlyWhileMouseInside:YES];
    }
  }

  spotlight = [[[PrefsSpotlight alloc] initWithFrame:[overview bounds]] autorelease];
  [spotlight setHidden:YES];
  [overview addSubview:spotlight];

  CGFloat statusWidth = 2 * paneColumnWidth;
  noResults = label(NSMakeRect(overviewWidth - headingInset - statusWidth, overviewHeight - paneTopInset, statusWidth, 18),
                    @"No matching preferences.");
  [noResults setFont:[NSFont labelFontOfSize:11]];
  [noResults setAlignment:NSRightTextAlignment];
  [noResults setHidden:YES];
  [overview addSubview:noResults];
}

- (void)buildViewMenuWithModules:(NSArray *)installedModules
{
  NSMenu *menu = [[[NSMenu alloc] initWithTitle:@"View"] autorelease];
  [[menu addItemWithTitle:@"Show All" action:@selector(showAll:) keyEquivalent:@"l"] setTarget:self];
  [[menu addItemWithTitle:@"Back" action:@selector(goBack:) keyEquivalent:@"["] setTarget:self];
  [[menu addItemWithTitle:@"Forward" action:@selector(goForward:) keyEquivalent:@"]"] setTarget:self];
  [[menu addItemWithTitle:@"Search" action:@selector(focusSearch:) keyEquivalent:@"f"] setTarget:self];

  NSSet *indexedClasses = [NSSet setWithArray:[[modules allValues] valueForKey:@"className"]];
  BOOL needsSeparator = YES;
  for (id<PrefsModule> module in installedModules) {
    NSString *title = [module buttonCaption];
    if (![title length] || [indexedClasses containsObject:NSStringFromClass([module class])] || [modules objectForKey:title]) {
      continue;
    }
    if (needsSeparator) {
      [menu addItem:[NSMenuItem separatorItem]];
      needsSeparator = NO;
    }
    [modules setObject:module forKey:title];
    [[menu addItemWithTitle:title action:@selector(openPane:) keyEquivalent:@""] setTarget:self];
  }

  NSMenu *mainMenu = [NSApp mainMenu];
  NSInteger index = [mainMenu indexOfItemWithTitle:@"Edit"] + 1;
  id<NSMenuItem> viewItem = [mainMenu insertItemWithTitle:@"View" action:NULL keyEquivalent:@"" atIndex:index];
  [mainMenu setSubmenu:menu forItem:viewItem];
}

- (id)init
{
  self = [super init];
  if (!self) {
    return nil;
  }

  modules = [[NSMutableDictionary alloc] init];
  history = [[NSMutableArray alloc] initWithObjects:@"", nil];
  NXTBundle *loader = [NXTBundle shared];
  NSDictionary *registry = [loader registerBundlesOfType:@"preferences" atPath:nil];
  NSArray *installedModules = [loader loadRegisteredBundles:registry type:@"Preferences" protocol:@protocol(PrefsModule)];

  [self buildOverviewWithModules:installedModules];
  NSRect frame = NSMakeRect(0, 0, overviewWidth, overviewHeight + toolbarHeight);
  window = [[NSWindow alloc] initWithContentRect:frame
                                      styleMask:NSTitledWindowMask | NSClosableWindowMask | NSMiniaturizableWindowMask
                                        backing:NSBackingStoreBuffered defer:NO];
  [window setReleasedWhenClosed:NO];
  [window setAutorecalculatesKeyViewLoop:YES];
  [window center];
  [window setFrameAutosaveName:@"PreferencesMainWindow"];

  NSView *content = [window contentView];
  CGFloat contentHeight = NSHeight([content bounds]);
  CGFloat contentWidth = NSWidth([content bounds]);
  pageBox = addFill(content, NSMakeRect(0, 0, contentWidth, contentHeight - toolbarHeight), overviewBackground());
  [pageBox setContentViewMargins:NSZeroSize];
  [pageBox setAutoresizingMask:NSViewWidthSizable | NSViewHeightSizable];

  NSView *toolbar = [[[NSView alloc] initWithFrame:NSMakeRect(0, contentHeight - toolbarHeight, contentWidth, toolbarHeight)] autorelease];
  [toolbar setAutoresizingMask:NSViewWidthSizable | NSViewMinYMargin];
  [self buildToolbar:toolbar];
  [content addSubview:toolbar];
  [window setInitialFirstResponder:searchField];

  [self buildViewMenuWithModules:installedModules];
  [self showCurrentPage];
  [[NSNotificationCenter defaultCenter] addObserver:self selector:@selector(screenParametersChanged:)
    name:NSApplicationDidChangeScreenParametersNotification object:NSApp];
  return self;
}

- (void)dealloc
{
  [[NSNotificationCenter defaultCenter] removeObserver:self];
  [pageResize stopAnimation];
  [pageResize release];
  [window close];
  [window release];
  [overview release];
  [modules release];
  [history release];
  [super dealloc];
}

- (NSWindow *)window
{
  return window;
}

- (NSButton *)highlightSearchMatches:(NSString *)query
{
  if (![query length]) {
    [spotlight setSpotCenters:nil];
    [noResults setHidden:YES];
    return nil;
  }

  NSArray *words = [query componentsSeparatedByCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]];
  NSMutableArray *centers = [NSMutableArray array];
  NSButton *firstMatch = nil;
  for (NSUInteger group = 0; group < categoryCount; group++) {
    for (NSUInteger column = 0; column < panesPerRow && categories[group].panes[column].title; column++) {
      NSButton *button = paneButtons[group][column];
      NSString *keywords = categories[group].panes[column].keywords;
      NSString *terms = keywords ? [NSString stringWithFormat:@"%@ %@", [button title], keywords] : [button title];
      BOOL matches = YES;
      for (NSString *word in words) {
        if ([word length] && [terms rangeOfString:word options:NSCaseInsensitiveSearch].location == NSNotFound) {
          matches = NO;
          break;
        }
      }
      if (!matches) {
        continue;
      }
      if (!firstMatch) {
        firstMatch = button;
      }
      NSRect icon = [(PrefsPaneCell *)[button cell] imageRectForBounds:[button bounds]];
      NSPoint center = [spotlight convertPoint:NSMakePoint(NSMidX(icon), NSMidY(icon)) fromView:button];
      [centers addObject:[NSValue valueWithPoint:center]];
    }
  }
  [spotlight setSpotCenters:centers];
  [noResults setHidden:firstMatch != nil];
  return firstMatch;
}

- (void)fitPageToScreenAnimating:(BOOL)animate
{
  [pageResize stopAnimation];
  [pageResize release];
  pageResize = nil;

  NSRect bounds = [page bounds];
  NSScreen *screen = [window screen] ?: [NSScreen mainScreen];
  NSRect visible = [screen visibleFrame];
  NSSize available = [window contentRectForFrameRect:visible].size;
  // Fit the whole pane on small displays while keeping its native layout.
  CGFloat scale = MIN(1, MIN(available.width / NSWidth(bounds),
                            MAX(1, available.height - toolbarHeight) / MAX(1, NSHeight(bounds))));
  NSSize fitted = NSMakeSize(NSWidth(bounds) * scale, NSHeight(bounds) * scale);
  NSView *container = [pageBox contentView];
  [page setFrame:NSMakeRect(0, NSHeight([container bounds]) - fitted.height, fitted.width, fitted.height)];
  [page setBounds:bounds];

  CGFloat height = MIN(available.height, MAX(190, ceil(fitted.height) + toolbarHeight));
  NSRect frame = [window frameRectForContentRect:NSMakeRect(0, 0, ceil(fitted.width), height)];
  NSRect oldFrame = [window frame];
  frame.origin.x = MAX(NSMinX(visible), MIN(NSMinX(oldFrame), NSMaxX(visible) - NSWidth(frame)));
  frame.origin.y = MAX(NSMinY(visible), MIN(NSMaxY(oldFrame), NSMaxY(visible)) - NSHeight(frame));
  NSRect menuFrame = [[[[NSApp mainMenu] menuRepresentation] window] frame];
  CGFloat nextToMenu = NSMaxX(menuFrame) + 4;
  if (NSIntersectsRect(frame, menuFrame) && nextToMenu + NSWidth(frame) <= NSMaxX(visible)) {
    frame.origin.x = nextToMenu;
  }
  NSTimeInterval duration = MIN(0.2, [window animationResizeTime:frame]);
  if (animate && [window isVisible] && duration > 0 && !NSEqualSizes(oldFrame.size, frame.size)) {
    pageResize = [[NSViewAnimation alloc] initWithViewAnimations:@[
      @{NSViewAnimationTargetKey: window, NSViewAnimationEndFrameKey: [NSValue valueWithRect:frame]}
    ]];
    [pageResize setAnimationBlockingMode:NSAnimationNonblocking];
    [pageResize setDuration:duration];
    [pageResize setFrameRate:60];
    [pageResize startAnimation];
  } else {
    [window setFrame:frame display:YES];
  }
}

- (void)screenParametersChanged:(NSNotification *)notification
{
  [self fitPageToScreenAnimating:NO];
}

- (void)showView:(NSView *)view title:(NSString *)title
{
  [window setTitle:title];
  if (page && [view superview] == page) {
    return;
  }

  [page removeFromSuperview];
  NSSize size = [view frame].size;
  CGFloat width = MAX(overviewWidth, size.width);
  page = [[[NSView alloc] initWithFrame:NSMakeRect(0, 0, width, size.height)] autorelease];
  [page setAutoresizingMask:NSViewMinYMargin];
  [page setAutoresizesSubviews:NO];
  [view setFrameOrigin:NSMakePoint(floor((width - size.width) / 2), 0)];
  [page addSubview:view];
  [[pageBox contentView] addSubview:page];
  [pageBox setFillColor:view == overview ? overviewBackground() : [window backgroundColor]];
  [self fitPageToScreenAnimating:YES];
}

- (void)showCurrentPage
{
  [self highlightSearchMatches:@""];
  [backButton setEnabled:historyIndex > 0];
  [forwardButton setEnabled:historyIndex + 1 < [history count]];
  NSString *title = [history objectAtIndex:historyIndex];
  [showAllButton setEnabled:[title length] > 0];
  if (![title length]) {
    [self showView:overview title:overviewTitle];
    return;
  }

  id<PrefsModule> module = [modules objectForKey:title];
  NSView *view = [module view];
  if (!view) {
    view = [[[NSView alloc] initWithFrame:NSMakeRect(0, 0, overviewWidth, 142)] autorelease];
    NSString *message = @"These preferences aren’t available yet.";
    if ([title isEqualToString:@"Dock"] || [title isEqualToString:@"Workspaces"]) {
      message = @"Open Preferences from Workspace’s Info menu to change these settings.";
    } else if (module) {
      message = @"Couldn’t open these preferences.";
    }
    NSTextField *notice = label(NSMakeRect(12, 60, overviewWidth - 24, 22), message);
    [notice setAlignment:NSCenterTextAlignment];
    [view addSubview:notice];
  }
  [self showView:view title:title];
}

- (void)visit:(NSString *)title
{
  if (![window makeFirstResponder:nil]) {
    return;
  }
  if (![title isEqualToString:[history objectAtIndex:historyIndex]]) {
    NSUInteger next = historyIndex + 1;
    [history removeObjectsInRange:NSMakeRange(next, [history count] - next)];
    [history addObject:title];
    historyIndex = next;
  }
  [self clearSearch];
}

- (void)openPane:(id)sender
{
  [self visit:[sender title]];
}

- (void)showAll:(id)sender
{
  if ([showAllButton isEnabled]) {
    [self visit:@""];
  }
}

- (void)moveInHistory:(NSInteger)offset
{
  NSInteger index = (NSInteger)historyIndex + offset;
  if (index >= 0 && (NSUInteger)index < [history count] && [window makeFirstResponder:nil]) {
    historyIndex = index;
    [self clearSearch];
  }
}

- (void)goBack:(id)sender
{
  [self moveInHistory:-1];
}

- (void)goForward:(id)sender
{
  [self moveInHistory:1];
}

- (BOOL)validateMenuItem:(id<NSMenuItem>)item
{
  if (sel_isEqual([item action], @selector(goBack:))) {
    return [backButton isEnabled];
  }
  if (sel_isEqual([item action], @selector(goForward:))) {
    return [forwardButton isEnabled];
  }
  if (sel_isEqual([item action], @selector(showAll:))) {
    return [showAllButton isEnabled];
  }
  return YES;
}

- (void)focusSearch:(id)sender
{
  [searchField selectText:sender];
}

- (NSString *)searchQuery
{
  return [[searchField stringValue] stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]];
}

- (void)controlTextDidChange:(NSNotification *)notification
{
  NSString *query = [self searchQuery];
  if ([query length]) {
    [showAllButton setEnabled:YES];
    [self highlightSearchMatches:query];
    [self showView:overview title:overviewTitle];
  } else {
    [self showCurrentPage];
  }
}

- (void)submitSearch:(id)sender
{
  NSString *query = [self searchQuery];
  if (![query length]) {
    [self showCurrentPage];
    [self focusSearch:sender];
    return;
  }

  NSButton *match = [self highlightSearchMatches:query];
  if (match) {
    [self openPane:match];
  } else {
    NSBeep();
  }
}

- (void)clearSearch
{
  [searchField setStringValue:@""];
  [self showCurrentPage];
}

@end
