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
#import <DesktopKit/NXTPaneView.h>
#import <DesktopKit/NXTSearchField.h>
#import <GNUstepGUI/GSTheme.h>
#include <fts.h>
#include <objc/runtime.h>
#include <string.h>

#import "Preferences.h"
#import "PrefsController.h"

static NSString * const overviewTitle = @"System Preferences";
enum {
  toolbarHeight = 36,
  minimumContentHeight = 190,
  toolbarInset = 12,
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
    {@"Desktop", @"DesktopPrefs", @"background wallpaper pictures solid colors folders slideshow"},
    {@"Dock", nil, nil},
    {@"Workspaces", nil, @"desktops"},
    {@"Language & Text", @"Localization", @"language locale region formats"},
  }},
  {@"Hardware", {
    {@"Displays", @"DisplayPrefs", @"screen monitor resolution scale arrangement primary"},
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
    {@"Sharing", @"SharingPrefs", @"remote access vnc smb ssh"},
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

static BOOL matchesSearchWords(NSString *terms, NSArray *words)
{
  for (NSString *word in words) {
    if ([word length] && [terms rangeOfString:word options:NSCaseInsensitiveSearch].location == NSNotFound) {
      return NO;
    }
  }
  return YES;
}

static NSRect paneImageRect(NSRect bounds, BOOL flipped)
{
  CGFloat y = flipped ? NSMinY(bounds) + paneIconInset : NSMaxY(bounds) - paneIconInset - paneIconSize;
  return NSMakeRect(NSMidX(bounds) - paneIconSize / 2, y, paneIconSize, paneIconSize);
}

static NSRect spotlightRect(NSValue *value)
{
  CGFloat radius = paneColumnWidth / 2.0;
  NSPoint center = [value pointValue];
  center.y -= 8; // Let the light reach the pane caption.
  return NSMakeRect(center.x - radius, center.y - radius, 2 * radius, 2 * radius);
}

static void invalidateSpotlight(NSView *view, NSRect rect)
{
  // Redraw the results above the grid along with the spotlight beneath them.
  NSView *content = [[view window] contentView];
  if (content) {
    [content setNeedsDisplayInRect:[view convertRect:rect toView:content]];
  }
}

static void invalidateSpot(NSView *view, NSValue *center)
{
  invalidateSpotlight(view, NSInsetRect(spotlightRect(center), -1, -1));
}

@interface PrefsBundleLoader : NXTBundle
@end

@implementation PrefsBundleLoader

- (NSArray *)bundlePathsOfType:(NSString *)fileExtension atPath:(NSString *)directory
{
  if (![fileExtension length] || ![directory length]) {
    return [super bundlePathsOfType:fileExtension atPath:directory];
  }
  // Discovery covers entire application and library trees. Read metadata only for bundle candidates.
  char *roots[] = {(char *)[directory fileSystemRepresentation], NULL};
  FTS *tree = fts_open(roots, FTS_PHYSICAL | FTS_COMFOLLOW | FTS_NOCHDIR | FTS_NOSTAT, NULL);
  if (!tree) {
    return [super bundlePathsOfType:fileExtension atPath:directory];
  }

  NSMutableArray *paths = [NSMutableArray new];
  NSFileManager *manager = [NSFileManager defaultManager];
  const char *extension = [fileExtension UTF8String];
  FTSENT *entry;
  while ((entry = fts_read(tree))) {
    if (entry->fts_level == 0 || entry->fts_info == FTS_DP) {
      continue;
    }
    const char *dot = strrchr(entry->fts_name, '.');
    if (dot && dot != entry->fts_name && strcmp(dot + 1, extension) == 0) {
      [paths addObject:[manager stringWithFileSystemRepresentation:entry->fts_path length:entry->fts_pathlen]];
    }
  }
  fts_close(tree);
  return paths;
}

@end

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

static NSSize paneArtworkOffset(NSImage *image)
{
  // Use the densest bitmap so placement stays stable across display scales.
  NSBitmapImageRep *bitmap = nil;
  for (NSImageRep *rep in [image representations]) {
    if ([rep isKindOfClass:[NSBitmapImageRep class]] && [rep pixelsWide] > [bitmap pixelsWide]) {
      bitmap = (NSBitmapImageRep *)rep;
    }
  }
  if (![bitmap hasAlpha]) {
    return NSZeroSize;
  }

  NSInteger width = [bitmap pixelsWide], height = [bitmap pixelsHigh];
  NSInteger left = width, right = 0, top = height, bottom = 0;
  NSAutoreleasePool *pool = [NSAutoreleasePool new];
  for (NSInteger y = 0; y < height; y++) {
    for (NSInteger x = 0; x < width; x++) {
      if ([[bitmap colorAtX:x y:y] alphaComponent] >= 0.5) {
        left = MIN(left, x);
        right = MAX(right, x + 1);
        top = MIN(top, y);
        bottom = MAX(bottom, y + 1);
      }
    }
  }
  [pool drain];
  if (left >= right || top >= bottom) {
    return NSZeroSize;
  }

  NSSize size = [image size];
  CGFloat x = (left + right) / (2.0 * width);
  CGFloat y = (top + bottom) / (2.0 * height);
  return NSMakeSize((0.5 - x) * size.width, (0.5 - y) * size.height);
}

@interface PrefsPaneCell : NSButtonCell
{
  NSSize artworkOffset;
}
@end

@implementation PrefsPaneCell

- (void)setImage:(NSImage *)image
{
  artworkOffset = paneArtworkOffset(image);
  [super setImage:image];
}

- (NSRect)imageRectForBounds:(NSRect)bounds
{
  BOOL flipped = [[self controlView] isFlipped];
  NSRect slot = paneImageRect(bounds, flipped);
  return NSOffsetRect(slot, artworkOffset.width, flipped ? artworkOffset.height : -artworkOffset.height);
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

@interface PrefsSearchTargetMarker : NSView
@end

@implementation PrefsSearchTargetMarker

- (NSView *)hitTest:(NSPoint)point
{
  return nil;
}

- (void)drawRect:(NSRect)dirtyRect
{
  [[GSTheme theme] drawFocusFrame:NSInsetRect([self bounds], 1, 1) view:self];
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
  invalidateSpotlight(view, [view bounds]);
}

@end

@interface PrefsSpotlight : NSView <NSAnimationDelegate>
{
  NSArray *spotCenters;
  NSUInteger selectedSpot;
  NSAnimation *fade;
  CGFloat fadeFrom;
  BOOL searching;
}
- (void)setSpotCenters:(NSArray *)centers selectedCenter:(NSValue *)selected;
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

- (void)setSpotCenters:(NSArray *)centers selectedCenter:(NSValue *)selected
{
  BOOL active = centers != nil;
  NSUInteger index = selected ? [centers indexOfObject:selected] : NSNotFound;
  if (active == searching) {
    if (!active || (index == selectedSpot && [centers isEqual:spotCenters])) {
      return;
    }
    NSValue *previous = selectedSpot == NSNotFound ? nil : [spotCenters objectAtIndex:selectedSpot];
    for (NSValue *center in spotCenters) {
      if (![centers containsObject:center] || ([center isEqual:previous] && ![center isEqual:selected])) {
        invalidateSpot(self, center);
      }
    }
    for (NSValue *center in centers) {
      if (![spotCenters containsObject:center] || ([center isEqual:selected] && ![center isEqual:previous])) {
        invalidateSpot(self, center);
      }
    }
  }
  if (active) {
    [spotCenters release];
    spotCenters = [centers copy];
    selectedSpot = index;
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
    invalidateSpotlight(self, [self bounds]);
  }
}

- (void)animationDidEnd:(NSAnimation *)animation
{
  [self setHidden:!searching];
  invalidateSpotlight(self, [self bounds]);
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
  NSBezierPath *selectedPath = nil;
  [outsideSpots setWindingRule:NSEvenOddWindingRule];
  for (NSUInteger index = 0; index < [spotCenters count]; index++) {
    NSRect bounds = spotlightRect([spotCenters objectAtIndex:index]);
    if (![self needsToDrawRect:bounds]) {
      continue;
    }
    NSBezierPath *spot = [NSBezierPath bezierPathWithOvalInRect:bounds];
    [spots addObject:spot];
    [outsideSpots appendBezierPath:spot];
    if (index == selectedSpot) {
      selectedPath = spot;
    }
  }
  [shade setFill];
  [outsideSpots fill];
  if (![spots count]) {
    return;
  }

  NSGradient *edge = [[[NSGradient alloc] initWithColors:@[
    [shade colorWithAlphaComponent:0],
    [shade colorWithAlphaComponent:dimAmount * 0.12],
    [shade colorWithAlphaComponent:dimAmount * 0.38],
    [shade colorWithAlphaComponent:dimAmount * 0.79],
    shade
  ]] autorelease];
  for (NSBezierPath *spot in spots) {
    NSRect bounds = [spot bounds];
    NSPoint center = NSMakePoint(NSMidX(bounds), NSMidY(bounds));
    CGFloat coreRadius = spot == selectedPath ? radius - 4 : 14;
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
  NXTPaneView *paneHost;
  NSView *page;
  NSView *overview;
  PrefsSpotlight *spotlight;
  NSMutableDictionary *paneCenters;
  NSButton *backButton;
  NSButton *forwardButton;
  NSButton *showAllButton;
  NXTSearchField *searchField;
  NSView *searchTargetMarker;
  NSMutableArray *searchIndex;
  NSString *lastSearchQuery;
  NSArray *searchResults;
  NSMutableDictionary *modules;
  id<PrefsModule> currentModule;
  NSMutableArray *history;
  NSUInteger historyIndex;
}

- (void)showCurrentPageRevealing:(NSString *)identifier;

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
  const CGFloat controlHeight = 24;
  const CGFloat controlY = (toolbarHeight - controlHeight) / 2;
  NSFont *toolbarFont = [NSFont systemFontOfSize:12];
  NSColor *toolbarColor = [[NSColor windowBackgroundColor] blendedColorWithFraction:0.16
                                                                          ofColor:[NSColor textBackgroundColor]];
  addFill(toolbar, [toolbar bounds], toolbarColor);

  NSRect arrowFrame = NSMakeRect(toolbarInset, controlY, 26, controlHeight);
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
  NSRect searchFrame = NSMakeRect(NSWidth([toolbar bounds]) - toolbarInset - searchWidth, controlY, searchWidth, controlHeight);
  searchField = [[[NXTSearchField alloc] initWithFrame:searchFrame] autorelease];
  [searchField setAutoresizingMask:NSViewMinXMargin];
  [searchField setFont:toolbarFont];
  [searchField setDelegate:self];
  [searchField setTarget:self];
  [searchField setAction:@selector(submitSearch:)];
  [searchField setResultSelectionAction:@selector(searchSelectionChanged:)];
  [(NSSearchFieldCell *)[searchField cell] setSendsWholeSearchString:YES];
  [toolbar addSubview:searchField];
  NSColor *rule = [[NSColor controlShadowColor] blendedColorWithFraction:0.62 ofColor:toolbarColor];
  addFill(toolbar, NSMakeRect(0, 0, NSWidth([toolbar bounds]), 1), rule);
}

- (void)indexSearchPane:(NSString *)title keywords:(NSString *)keywords
{
  NSString *terms = keywords ? [NSString stringWithFormat:@"%@ %@", title, keywords] : title;
  NSMutableArray *entries = [NSMutableArray arrayWithObject:@{@"pane": title, @"label": title, @"terms": terms}];
  id<PrefsModule> module = [modules objectForKey:title];
  if ([module respondsToSelector:@selector(searchTargets)] && [module respondsToSelector:@selector(revealSearchTarget:)]) {
    for (NSDictionary *target in [module searchTargets]) {
      NSString *name = [target objectForKey:@"title"];
      NSString *identifier = [target objectForKey:@"id"];
      if (![name length] || ![identifier length]) {
        continue;
      }
      NSString *aliases = [[target objectForKey:@"aliases"] componentsJoinedByString:@" "] ?: @"";
      [entries addObject:@{@"pane": title, @"id": identifier,
        @"label": [NSString stringWithFormat:@"%@ — %@", name, title],
        @"terms": [NSString stringWithFormat:@"%@ %@ %@", name, title, aliases]}];
    }
  }
  [searchIndex addObject:entries];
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
      [button setAutoresizingMask:NSViewMinXMargin | NSViewWidthSizable | NSViewMaxXMargin];
      [cell setAttributedTitle:[[[NSAttributedString alloc] initWithString:title attributes:captionAttributes] autorelease]];
      [button setImage:icon];
      [button setImagePosition:icon ? NSImageAbove : NSNoImage];
      [button setShowsBorderOnlyWhileMouseInside:YES];
    }
  }

  spotlight = [[[PrefsSpotlight alloc] initWithFrame:[overview bounds]] autorelease];
  [spotlight setAutoresizingMask:NSViewWidthSizable];
  [spotlight setHidden:YES];
  [overview addSubview:spotlight];
  [self fitOverviewWidth:overviewWidth];
}

- (void)fitOverviewWidth:(CGFloat)width
{
  [overview setFrameSize:NSMakeSize(width, overviewHeight)];
  for (NSView *row in [overview subviews]) {
    for (NSButton *button in [row subviews]) {
      if (![button isKindOfClass:[NSButton class]]) continue;
      NSRect icon = paneImageRect([button bounds], [button isFlipped]);
      NSPoint center = [overview convertPoint:NSMakePoint(NSMidX(icon), NSMidY(icon)) fromView:button];
      [paneCenters setObject:[NSValue valueWithPoint:center] forKey:[button title]];
    }
  }
  if (searchResults) [self searchSelectionChanged:searchField];
}

- (void)buildViewMenuWithModules:(NSArray *)installedModules
{
  NSMenu *menu = [[[NSMenu alloc] initWithTitle:@"View"] autorelease];
  [[menu addItemWithTitle:@"Show All" action:@selector(showAll:) keyEquivalent:@"l"] setTarget:self];
  [[menu addItemWithTitle:@"Back" action:@selector(goBack:) keyEquivalent:@"["] setTarget:self];
  [[menu addItemWithTitle:@"Forward" action:@selector(goForward:) keyEquivalent:@"]"] setTarget:self];
  [[menu addItemWithTitle:@"Search" action:@selector(focusSearch:) keyEquivalent:@"f"] setTarget:self];

  NSMutableSet *indexedClasses = [NSMutableSet set];
  for (id<PrefsModule> module in [modules allValues]) {
    [indexedClasses addObject:NSStringFromClass([module class])];
  }
  for (id<PrefsModule> module in installedModules) {
    NSString *title = [module buttonCaption];
    if (![title length] || [indexedClasses containsObject:NSStringFromClass([module class])] || [modules objectForKey:title]) {
      continue;
    }
    [modules setObject:module forKey:title];
  }
  if ([modules count]) {
    [menu addItem:[NSMenuItem separatorItem]];
  }
  for (NSString *title in [[modules allKeys] sortedArrayUsingSelector:@selector(localizedCaseInsensitiveCompare:)]) {
    [[menu addItemWithTitle:title action:@selector(openPane:) keyEquivalent:@""] setTarget:self];
  }

  NSMenu *mainMenu = [NSApp mainMenu];
  NSInteger index = [mainMenu indexOfItemWithTitle:@"Edit"] + 1;
  id<NSMenuItem> viewItem = [mainMenu insertItemWithTitle:@"View" action:NULL keyEquivalent:@"" atIndex:index];
  [mainMenu setSubmenu:menu forItem:viewItem];
}

- (void)buildSearchIndex
{
  for (NSUInteger group = 0; group < categoryCount; group++) {
    for (NSUInteger column = 0; column < panesPerRow && categories[group].panes[column].title; column++) {
      [self indexSearchPane:categories[group].panes[column].title keywords:categories[group].panes[column].keywords];
    }
  }
  for (NSString *title in [[modules allKeys] sortedArrayUsingSelector:@selector(localizedCaseInsensitiveCompare:)]) {
    if (![paneCenters objectForKey:title]) {
      [self indexSearchPane:title keywords:nil];
    }
  }
}

- (id)init
{
  self = [super init];
  if (!self) {
    return nil;
  }

  modules = [[NSMutableDictionary alloc] init];
  paneCenters = [[NSMutableDictionary alloc] init];
  searchIndex = [[NSMutableArray alloc] init];
  history = [[NSMutableArray alloc] initWithObjects:@"", nil];
  NXTBundle *loader = [[[PrefsBundleLoader alloc] init] autorelease];
  NSDictionary *registry = [loader registerBundlesOfType:@"preferences" atPath:nil];
  NSArray *installedModules = [loader loadRegisteredBundles:registry type:@"Preferences" protocol:@protocol(PrefsModule)];
  [registry release];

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
  paneHost = [[[NXTPaneView alloc] initWithFrame:NSMakeRect(0, 0, contentWidth, contentHeight - toolbarHeight)] autorelease];
  [content addSubview:paneHost];

  NSView *toolbar = [[[NSView alloc] initWithFrame:NSMakeRect(0, contentHeight - toolbarHeight, contentWidth, toolbarHeight)] autorelease];
  [toolbar setAutoresizingMask:NSViewWidthSizable | NSViewMinYMargin];
  [self buildToolbar:toolbar];
  [content addSubview:toolbar];
  [window setInitialFirstResponder:searchField];

  [self buildViewMenuWithModules:installedModules];
  [self buildSearchIndex];
  [self showCurrentPageRevealing:nil];
  [[NSNotificationCenter defaultCenter] addObserver:self selector:@selector(screenParametersChanged:)
    name:NSApplicationDidChangeScreenParametersNotification object:NSApp];
  return self;
}

- (void)dealloc
{
  [[NSNotificationCenter defaultCenter] removeObserver:self];
  if ([currentModule respondsToSelector:@selector(setPaneWindow:)]) [currentModule setPaneWindow:nil];
  [window close];
  [window release];
  [overview release];
  [paneCenters release];
  [searchIndex release];
  [lastSearchQuery release];
  [searchResults release];
  [modules release];
  [history release];
  [super dealloc];
}

- (NSWindow *)window
{
  return window;
}

- (NSArray *)matchesForQuery:(NSString *)query
{
  NSArray *words = [query componentsSeparatedByCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]];
  NSMutableArray *matches = [NSMutableArray array];
  for (NSArray *entries in searchIndex) {
    NSUInteger previousCount = [matches count];
    for (NSUInteger index = 1; index < [entries count]; index++) {
      NSDictionary *target = [entries objectAtIndex:index];
      if (matchesSearchWords([target objectForKey:@"terms"], words)) {
        [matches addObject:target];
      }
    }
    NSDictionary *pane = [entries firstObject];
    if ([matches count] == previousCount && matchesSearchWords([pane objectForKey:@"terms"], words)) {
      [matches addObject:pane];
    }
  }
  return matches;
}

- (NSDictionary *)selectedSearchResult
{
  NSInteger row = [searchField selectedResultIndex];
  return row >= 0 && (NSUInteger)row < [searchResults count] ? [searchResults objectAtIndex:row] : nil;
}

- (void)searchSelectionChanged:(id)sender
{
  NSMutableArray *centers = searchResults ? [NSMutableArray array] : nil;
  for (NSDictionary *result in searchResults) {
    NSValue *center = [paneCenters objectForKey:[result objectForKey:@"pane"]];
    if (center && ![centers containsObject:center]) [centers addObject:center];
  }
  NSString *selectedPane = [[self selectedSearchResult] objectForKey:@"pane"];
  NSValue *selectedCenter = selectedPane ? [paneCenters objectForKey:selectedPane] : nil;
  [spotlight setSpotCenters:centers selectedCenter:selectedCenter];
}

- (void)showSearchResults:(NSArray *)matches
{
  if (searchResults == matches || [searchResults isEqual:matches]) {
    return;
  }
  [searchResults release];
  searchResults = [matches copy];
  [searchField setResultTitles:[matches valueForKey:@"label"]];
  [self searchSelectionChanged:searchField];
}

- (void)fitView:(NSView *)view animated:(BOOL)animated completion:(void (^)(void))completion
{
  NSSize layout = [view frame].size;
  layout.width = view == overview ? overviewWidth : MAX(overviewWidth, layout.width);
  NSScreen *screen = [window screen] ?: [NSScreen mainScreen];
  NSRect visible = [screen visibleFrame];
  NSRect menuFrame = [[[[NSApp mainMenu] menuRepresentation] window] frame];
  CGFloat nextToMenu = NSMaxX(menuFrame) + 4;
  if (nextToMenu < NSMaxX(visible) && NSIntersectsRect(visible, menuFrame)) {
    NSRect besideMenu = NSMakeRect(nextToMenu, NSMinY(visible), NSMaxX(visible) - nextToMenu, NSHeight(visible));
    CGFloat besideWidth = NSWidth([window contentRectForFrameRect:besideMenu]);
    CGFloat toolbarWidth = NSMaxX([showAllButton frame]) + NSWidth([searchField frame]) + 2 * toolbarInset;
    // Keep the toolbar reachable even when a narrow display needs the pane scaled down.
    if (besideWidth >= toolbarWidth && besideWidth < overviewWidth) {
      visible = besideMenu;
    }
  }
  NSRect oldFrame = [window frame];
  CGFloat top = MIN(NSMaxY(oldFrame), NSMaxY(visible));
  NSSize available = [window contentRectForFrameRect:visible].size;
  CGFloat width = MIN(available.width, overviewWidth);
  CGFloat scale = MIN(1, MIN(width / layout.width,
                            MAX(1, available.height - toolbarHeight) / MAX(1, layout.height)));
  NSSize fitted = NSMakeSize(layout.width * scale, layout.height * scale);
  if (view != overview && fitted.width < width) {
    CGFloat toolbarWidth = NSMaxX([showAllButton frame]) + NSWidth([searchField frame]) + 2 * toolbarInset;
    width = MIN(width, MAX(ceil(fitted.width), toolbarWidth));
  } else if (view == overview && scale > 0) {
    // Fit the icons uniformly and give their columns the full width of the window.
    fitted.width = width;
    layout.width = width / scale;
    if (NSWidth([overview frame]) != layout.width) [self fitOverviewWidth:layout.width];
  }
  CGFloat height = MIN(available.height, MAX(minimumContentHeight, ceil(fitted.height) + toolbarHeight));
  NSRect frame = [window frameRectForContentRect:NSMakeRect(0, 0, width, height)];
  frame.origin.x = MAX(NSMinX(visible), MIN(NSMinX(oldFrame), NSMaxX(visible) - NSWidth(frame)));
  frame.origin.y = MAX(NSMinY(visible), top - NSHeight(frame));
  if (NSIntersectsRect(frame, menuFrame) && nextToMenu + NSWidth(frame) <= NSMaxX(visible)) {
    frame.origin.x = nextToMenu;
  }
  NSRect paneFrame = NSMakeRect(0, 0, width, height - toolbarHeight);
  NSBox *box = (NSBox *)[paneHost contentView];
  if (view != [[page subviews] firstObject]) {
    box = addFill(nil, paneFrame, view == overview ? overviewBackground() : [window backgroundColor]);
    [box setContentViewMargins:NSZeroSize];
    page = [[[NSView alloc] initWithFrame:NSZeroRect] autorelease];
    [page setAutoresizesSubviews:NO];
    [[box contentView] addSubview:page];
    [view setFrameOrigin:NSMakePoint(floor((layout.width - NSWidth([view frame])) / 2), 0)];
    [page addSubview:view];
  } else {
    [box setFrame:paneFrame];
  }
  [page setFrame:NSMakeRect(floor((width - fitted.width) / 2), height - toolbarHeight - fitted.height,
                           fitted.width, fitted.height)];
  [page setBounds:NSMakeRect(0, 0, layout.width, layout.height)];
  [paneHost setContentView:box windowFrame:frame animated:animated completion:completion];
}

- (void)screenParametersChanged:(NSNotification *)notification
{
  [self fitView:[[page subviews] firstObject] animated:NO completion:nil];
}

- (void)revealTarget:(NSString *)identifier inPane:(NSString *)title
{
  if ([searchField currentEditor]) return;
  NSView *target = [[modules objectForKey:title] revealSearchTarget:identifier];
  if ([target window] == window && ![target isHiddenOrHasHiddenAncestor]) {
    [target scrollRectToVisible:[target bounds]];
    if (![window makeFirstResponder:target]) {
      NSRect frame = [page convertRect:[target bounds] fromView:target];
      searchTargetMarker = [[[PrefsSearchTargetMarker alloc] initWithFrame:frame] autorelease];
      [page addSubview:searchTargetMarker];
    }
  }
}

- (void)showView:(NSView *)view title:(NSString *)title revealTarget:(NSString *)identifier
{
  [searchTargetMarker removeFromSuperview];
  searchTargetMarker = nil;
  if (![[window title] isEqualToString:title]) {
    [window setTitle:title];
  }
  [self fitView:view animated:![searchField currentEditor]
     completion:identifier ? ^{ [self revealTarget:identifier inPane:title]; } : NULL];
}

- (void)showCurrentPageRevealing:(NSString *)identifier
{
  if ([[searchField stringValue] length]) [searchField setStringValue:@""];
  [lastSearchQuery release];
  lastSearchQuery = nil;
  [self showSearchResults:nil];
  [backButton setEnabled:historyIndex > 0];
  [forwardButton setEnabled:historyIndex + 1 < [history count]];
  NSString *title = [history objectAtIndex:historyIndex];
  id<PrefsModule> module = [modules objectForKey:title];
  if (currentModule != module && [currentModule respondsToSelector:@selector(setPaneWindow:)])
    [currentModule setPaneWindow:nil];
  currentModule = module;
  [showAllButton setEnabled:[title length] > 0];
  if (![title length]) {
    [self showView:overview title:overviewTitle revealTarget:nil];
    return;
  }

  NSView *view = [module view];
  if (!view && [[window title] isEqual:title]) view = [[page subviews] firstObject];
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
  [self showView:view title:title revealTarget:identifier];
  if ([module respondsToSelector:@selector(setPaneWindow:)]) [module setPaneWindow:window];
}

- (void)visit:(NSString *)title revealTarget:(NSString *)identifier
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
  [self showCurrentPageRevealing:identifier];
}

- (void)visit:(NSString *)title
{
  [self visit:title revealTarget:nil];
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
    [self showCurrentPageRevealing:nil];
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
  if (![query length]) {
    if (lastSearchQuery) {
      [self showCurrentPageRevealing:nil];
    }
    return;
  }
  if ([query isEqualToString:lastSearchQuery]) {
    return;
  }
  if (!lastSearchQuery) {
    [showAllButton setEnabled:YES];
    [self showView:overview title:overviewTitle revealTarget:nil];
  }
  [lastSearchQuery release];
  lastSearchQuery = [query copy];
  [self showSearchResults:[self matchesForQuery:query]];
}

- (void)submitSearch:(id)sender
{
  NSString *query = [self searchQuery];
  if (![query length]) {
    [self showCurrentPageRevealing:nil];
    [self focusSearch:sender];
    return;
  }

  NSDictionary *match = [self selectedSearchResult];
  if (match) {
    [self visit:[match objectForKey:@"pane"] revealTarget:[match objectForKey:@"id"]];
  } else {
    NSBeep();
  }
}

@end
