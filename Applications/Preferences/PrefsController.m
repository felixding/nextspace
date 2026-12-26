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
#include <math.h>
#include <objc/runtime.h>
#include <string.h>

#import "Preferences.h"
#import "PrefsController.h"
#import "PrefsControls.h"

NSString *const PrefsPaneSizeDidChangeNotification = @"PrefsPaneSizeDidChangeNotification";
static NSString * const overviewTitle = @"System Preferences";
enum {
  toolbarHeight = 36,
  minimumContentHeight = 190,
  toolbarInset = 12,
  toolbarControlGap = 10,
  searchFieldWidth = 172,
  minimumSearchWidth = 90,
  panesPerRow = 8,
  gridInset = 6,
  headingInset = 12,
  iconRowHeight = 75,
  overviewBottomInset = 1,
  paneTopInset = 26,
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
    {@"Appearance", @"Font", @"fonts typography shell theme desktop appearance NeXTSTEP Tiger"},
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
    {@"Trackpad", @"Trackpad", @"touchpad gestures"},
    {@"Printers", @"PrintersPrefs", @"printing print queue paper printer sharing"},
    {@"Sound", @"Sound", @"audio volume speakers microphone"},
  }},
  {@"Connectivity", {
    {@"Network", @"NetworkPrefs", @"wifi wi-fi ethernet"},
    {@"Bluetooth", @"BluetoothPrefs", @"wireless devices pairing discoverable"},
    {@"Sharing", @"SharingPrefs", @"remote access vnc smb ssh"},
  }},
  {@"System", {
    {@"Accounts", @"AccountsPrefs", @"users login password administrator"},
    {@"Date & Time", @"Date", @"clock calendar time zone"},
    {@"Updates", nil, @"software update"},
  }},
};
enum {
  categoryCount = sizeof(categories) / sizeof(categories[0])
};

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

static NSUInteger searchRank(NSDictionary *entry, NSString *query, NSArray *words)
{
  NSString *name = [entry objectForKey:@"name"];
  if ([name caseInsensitiveCompare:query] == NSOrderedSame) return 0;
  if ([name rangeOfString:query options:NSCaseInsensitiveSearch | NSAnchoredSearch].location != NSNotFound) return 1;
  if (matchesSearchWords(name, words)) return 2;
  if (matchesSearchWords([entry objectForKey:@"aliases"], words)) return 3;
  return 4;
}

static NSRect paneImageRect(NSRect bounds, BOOL flipped)
{
  CGFloat y = flipped ? NSMinY(bounds) + paneIconInset : NSMaxY(bounds) - paneIconInset - paneIconSize;
  return NSMakeRect(NSMidX(bounds) - paneIconSize / 2, y, paneIconSize, paneIconSize);
}

static NSUInteger overviewColumns(CGFloat width)
{
  return MIN(panesPerRow, MAX(1, (NSUInteger)floor(MAX(0, width - 2 * gridInset) / 70)));
}

static CGFloat overviewGroupHeight(NSArray *titles, NSUInteger columns, BOOL alphabetical)
{
  CGFloat headingHeight = alphabetical ? 8 : paneTopInset;
  return headingHeight + iconRowHeight * (([titles count] + columns - 1) / columns);
}

static NSRect spotlightRect(NSValue *value, CGFloat radius)
{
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

@interface PrefsController (Navigation)
- (void)rememberFocusedView:(NSView *)view;
- (void)moveFromPane:(NSButton *)button direction:(unichar)direction;
- (BOOL)isShowingOverview;
- (void)displaySearchResults;
@end

@interface PrefsWindow : NSWindow
@end

@implementation PrefsWindow

- (BOOL)makeFirstResponder:(NSResponder *)responder
{
  NSResponder *previous = [self firstResponder];
  id focused = previous;
  if ([previous isKindOfClass:[NSTextView class]] && [(NSTextView *)previous isFieldEditor]) {
    focused = [(NSTextView *)previous delegate];
    if ([focused isKindOfClass:[NSCell class]]) focused = [focused controlView];
  }
  [focused retain];
  BOOL accepted = [super makeFirstResponder:responder];
  if (accepted && previous != [self firstResponder] && [focused isKindOfClass:[NSView class]]) {
    [(PrefsController *)[self delegate] rememberFocusedView:focused];
  }
  [focused release];
  return accepted;
}

- (void)displayIfNeeded
{
  PrefsController *controller = (PrefsController *)[self delegate];
  if (![self viewsNeedDisplay] || ![controller isShowingOverview]) {
    [super displayIfNeeded];
    return;
  }
  // Partial GNUstep redraws can paint individual buttons twice or above the
  // spotlight. Paint the small overview in its normal subview order.
  [self disableFlushWindow];
  @try {
    [super display];
    [controller displaySearchResults];
  } @finally {
    [self enableFlushWindow];
  }
  [self flushWindowIfNeeded];
}

@end

@interface PrefsPaneButton : NSButton
@end

@implementation PrefsPaneButton

- (void)keyDown:(NSEvent *)event
{
  NSString *characters = [event charactersIgnoringModifiers];
  if ([characters length] == 1 && !([event modifierFlags] & (NSCommandKeyMask | NSControlKeyMask | NSAlternateKeyMask))) {
    unichar key = [characters characterAtIndex:0];
    if (key >= NSUpArrowFunctionKey && key <= NSRightArrowFunctionKey) {
      [(PrefsController *)[self target] moveFromPane:self direction:key];
      return;
    }
    if (key == '\r' || key == '\n') {
      [self performClick:self];
      return;
    }
  }
  [super keyDown:event];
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
  self = [super initWithDuration:0.20 animationCurve:NSAnimationEaseInOut];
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
  CGFloat spotRadius;
  BOOL searching;
}
- (void)setSpotCenters:(NSArray *)centers selectedCenter:(NSValue *)selected;
- (void)setSpotRadius:(CGFloat)radius;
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

- (void)setSpotRadius:(CGFloat)radius
{
  if (spotRadius == radius) return;
  spotRadius = radius;
  invalidateSpotlight(self, [self bounds]);
}

- (void)setSpotCenters:(NSArray *)centers selectedCenter:(NSValue *)selected
{
  BOOL active = centers != nil;
  NSUInteger index = selected ? [centers indexOfObject:selected] : NSNotFound;
  if (active == searching && (!active || (index == selectedSpot && [centers isEqual:spotCenters]))) return;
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
  }
  // Redraw the grid and overlay together, including any previously lit icons.
  invalidateSpotlight(self, [self bounds]);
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
  const CGFloat radius = spotRadius;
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
    NSRect bounds = spotlightRect([spotCenters objectAtIndex:index], radius);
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
    CGFloat coreRadius = MAX(0, radius - 4);
    if (spot != selectedPath) coreRadius = MIN(coreRadius, 14);
    [NSGraphicsContext saveGraphicsState];
    [spot addClip];
    [edge drawFromCenter:center radius:coreRadius toCenter:center radius:radius options:0];
    [NSGraphicsContext restoreGraphicsState];
  }
}

@end

@interface PrefsController () <NSTextFieldDelegate, NSMenuValidation, NSWindowDelegate>
{
  NSWindow *window;
  NXTPaneView *paneHost;
  NSView *page;
  NSScrollView *pageScroll;
  NSView *overview;
  PrefsSpotlight *spotlight;
  NSMutableDictionary *paneCenters;
  NSMutableDictionary *paneButtons;
  NSArray *overviewGroups;
  BOOL alphabetical;
  NSMutableDictionary *paneFocus;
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
  showAllButton = [self button:@"Show All" frame:NSMakeRect(NSMaxX(arrowFrame) + toolbarControlGap, controlY, 76, controlHeight)
                       action:@selector(showAll:)
                       inView:toolbar cell:[PrefsToolbarButtonCell cellWithDirection:0]];
  [showAllButton setFont:toolbarFont];
  [backButton setToolTip:@"Back"];
  [forwardButton setToolTip:@"Forward"];

  NSRect searchFrame = NSMakeRect(0, controlY, searchFieldWidth, controlHeight);
  searchField = [[[NXTSearchField alloc] initWithFrame:searchFrame] autorelease];
  [searchField setAutoresizingMask:NSViewMinXMargin];
  [searchField setFont:toolbarFont];
  [searchField setDelegate:self];
  [searchField setTarget:self];
  [searchField setAction:@selector(submitSearch:)];
  [searchField setResultSelectionAction:@selector(searchSelectionChanged:)];
  [(NSSearchFieldCell *)[searchField cell] setSendsWholeSearchString:YES];
  [toolbar addSubview:searchField];
  [self layoutSearchField];
  NSColor *rule = [[NSColor controlShadowColor] blendedColorWithFraction:0.62 ofColor:toolbarColor];
  addFill(toolbar, NSMakeRect(0, 0, NSWidth([toolbar bounds]), 1), rule);
}

- (void)layoutSearchField
{
  if (!searchField) return;
  NSRect frame = [searchField frame];
  CGFloat right = NSWidth([[searchField superview] bounds]) - toolbarInset;
  frame.size.width = MIN(searchFieldWidth, MAX(0, right - NSMaxX([showAllButton frame]) - toolbarControlGap));
  frame.origin.x = right - frame.size.width;
  if (!NSEqualRects(frame, [searchField frame])) [searchField setFrame:frame];
}

- (void)windowDidResize:(NSNotification *)notification
{
  [self layoutSearchField];
}

- (void)indexSearchPane:(NSString *)title keywords:(NSString *)keywords
{
  NSString *terms = keywords ? [NSString stringWithFormat:@"%@ %@", title, keywords] : title;
  NSMutableArray *entries = [NSMutableArray arrayWithObject:@{@"pane": title, @"name": title,
    @"label": title, @"terms": terms, @"aliases": keywords ?: @""}];
  id<PrefsModule> module = [modules objectForKey:title];
  if ([module respondsToSelector:@selector(searchTargets)] && [module respondsToSelector:@selector(revealSearchTarget:)]) {
    for (NSDictionary *target in [module searchTargets]) {
      NSString *name = [target objectForKey:@"title"];
      NSString *identifier = [target objectForKey:@"id"];
      if (![name length] || ![identifier length]) {
        continue;
      }
      NSString *aliases = [[target objectForKey:@"aliases"] componentsJoinedByString:@" "] ?: @"";
      [entries addObject:@{@"pane": title, @"id": identifier, @"name": name, @"aliases": aliases,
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
  NSMutableArray *groups = [NSMutableArray array];
  for (NSUInteger group = 0; group < categoryCount; group++) {
    NSMutableArray *titles = [NSMutableArray array];
    for (NSUInteger column = 0; column < panesPerRow && categories[group].panes[column].title; column++) {
      NSString *title = categories[group].panes[column].title;
      NSString *className = categories[group].panes[column].moduleClass;
      id<PrefsModule> module = className ? [byClass objectForKey:className] : nil;
      if (module) [modules setObject:module forKey:title];

      NSString *path = [bundle pathForResource:title ofType:@"tiff" inDirectory:@"PaneIcons"];
      NSImage *icon = path ? [[[NSImage alloc] initWithContentsOfFile:path] autorelease] : nil;
      if (!icon) icon = [[[module buttonImage] copy] autorelease];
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
      PrefsPaneButton *button = [[[PrefsPaneButton alloc] initWithFrame:NSZeroRect] autorelease];
      [button setCell:cell];
      [button setTitle:title];
      [button setTarget:self];
      [button setAction:@selector(openPane:)];
      [button setBezelStyle:NSRegularSquareBezelStyle];
      [cell setAttributedTitle:[[[NSAttributedString alloc] initWithString:title attributes:captionAttributes] autorelease]];
      [button setImage:icon];
      [button setImagePosition:icon ? NSImageAbove : NSNoImage];
      [button setShowsBorderOnlyWhileMouseInside:YES];
      [paneButtons setObject:button forKey:title];
      [titles addObject:title];
    }
    [groups addObject:titles];
  }
  overviewGroups = [groups copy];
  overview = [[NSView alloc] initWithFrame:NSZeroRect];
  spotlight = [[PrefsSpotlight alloc] initWithFrame:NSZeroRect];
  [spotlight setHidden:YES];
  [self layoutOverviewWidth:PrefsPaneWidth];
}

- (NSArray *)orderedOverviewGroups
{
  return alphabetical ? @[[[paneButtons allKeys] sortedArrayUsingSelector:@selector(localizedCaseInsensitiveCompare:)]] : overviewGroups;
}

- (CGFloat)overviewHeightForWidth:(CGFloat)width
{
  CGFloat height = overviewBottomInset;
  NSUInteger columns = overviewColumns(width);
  for (NSArray *titles in [self orderedOverviewGroups]) height += overviewGroupHeight(titles, columns, alphabetical);
  return height;
}

- (void)layoutOverviewWidth:(CGFloat)width
{
  NSUInteger columns = overviewColumns(width);
  // Snow Leopard's NSPPLayoutManager fits eight columns into 647 points.
  CGFloat columnWidth = MIN(647.0 / panesPerRow, (width - 2 * gridInset) / columns);
  CGFloat headingHeight = alphabetical ? 8 : paneTopInset;
  NSArray *groups = [self orderedOverviewGroups];
  CGFloat totalHeight = [self overviewHeightForWidth:width];

  for (NSView *row in [[[overview subviews] copy] autorelease]) [row removeFromSuperview];
  [overview setFrameSize:NSMakeSize(width, totalHeight)];
  [paneCenters removeAllObjects];
  NSColor *background = overviewBackground();
  NSColor *alternate = [background blendedColorWithFraction:0.12 ofColor:[NSColor windowBackgroundColor]];
  NSColor *rule = [background blendedColorWithFraction:0.28 ofColor:[NSColor windowBackgroundColor]];
  NSColor *headingColor = [[NSColor controlTextColor] blendedColorWithFraction:0.16 ofColor:background];
  NSFont *headingFont = [NSFont boldSystemFontOfSize:13];
  CGFloat top = totalHeight;
  CGFloat spotDiameter = MIN(iconRowHeight, columnWidth);
  for (NSUInteger group = 0; group < [groups count]; group++) {
    NSArray *titles = [groups objectAtIndex:group];
    CGFloat bottomInset = group + 1 == [groups count] ? overviewBottomInset : 0;
    CGFloat height = overviewGroupHeight(titles, columns, alphabetical) + bottomInset;
    top -= height;
    NSView *row = [[[NSView alloc] initWithFrame:NSMakeRect(0, top, width, height)] autorelease];
    [overview addSubview:row];
    addFill(row, [row bounds], group % 2 ? alternate : background);
    if (group > 0) addFill(row, NSMakeRect(0, height - 1, width, 1), rule);
    if (!alphabetical) {
      NSTextField *heading = PrefsLabel(row, NSMakeRect(headingInset, height - 22, width - 2 * headingInset, 17),
                                        categories[group].title, NSLeftTextAlignment);
      [heading setFont:headingFont];
      [heading setTextColor:headingColor];
    }
    for (NSUInteger index = 0; index < [titles count]; index++) {
      NSString *title = [titles objectAtIndex:index];
      NSButton *button = [paneButtons objectForKey:title];
      CGFloat x = gridInset + (index % columns) * columnWidth;
      CGFloat y = height - headingHeight - (index / columns + 1) * iconRowHeight;
      [button setFrame:NSMakeRect(x, y, columnWidth, iconRowHeight)];
      [row addSubview:button];
      NSRect icon = paneImageRect([button bounds], [button isFlipped]);
      NSPoint center = [overview convertPoint:NSMakePoint(NSMidX(icon), NSMidY(icon)) fromView:button];
      [paneCenters setObject:[NSValue valueWithPoint:center] forKey:title];
    }
  }
  [spotlight setFrame:[overview bounds]];
  // Wrapped rows and narrower grids bring lights closer together. Keep their
  // circles disjoint so the even-odd shade path doesn't darken their overlap.
  [spotlight setSpotRadius:spotDiameter / 2];
  [overview addSubview:spotlight];
  if (searchResults) [self searchSelectionChanged:searchField];
}

- (void)buildViewMenuWithModules:(NSArray *)installedModules
{
  NSMenu *menu = [[[NSMenu alloc] initWithTitle:@"View"] autorelease];
  [[menu addItemWithTitle:@"Show All" action:@selector(showAll:) keyEquivalent:@"l"] setTarget:self];
  [[menu addItemWithTitle:@"Back" action:@selector(goBack:) keyEquivalent:@"["] setTarget:self];
  [[menu addItemWithTitle:@"Forward" action:@selector(goForward:) keyEquivalent:@"]"] setTarget:self];
  [[menu addItemWithTitle:@"Search" action:@selector(focusSearch:) keyEquivalent:@"f"] setTarget:self];
  [menu addItem:[NSMenuItem separatorItem]];
  id<NSMenuItem> categoriesItem = [menu addItemWithTitle:@"Organize by Categories" action:@selector(changeOverviewOrder:) keyEquivalent:@""];
  [categoriesItem setTarget:self];
  [categoriesItem setTag:0];
  id<NSMenuItem> alphabeticalItem = [menu addItemWithTitle:@"Organize Alphabetically" action:@selector(changeOverviewOrder:) keyEquivalent:@""];
  [alphabeticalItem setTarget:self];
  [alphabeticalItem setTag:1];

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
  paneButtons = [[NSMutableDictionary alloc] init];
  paneFocus = [[NSMutableDictionary alloc] init];
  searchIndex = [[NSMutableArray alloc] init];
  history = [[NSMutableArray alloc] initWithObjects:@"", nil];
  alphabetical = [[NSUserDefaults standardUserDefaults] boolForKey:@"PreferencesShowAlphabetically"];
  NXTBundle *loader = [[[PrefsBundleLoader alloc] init] autorelease];
  NSDictionary *registry = [loader registerBundlesOfType:@"preferences" atPath:nil];
  NSArray *installedModules = [loader loadRegisteredBundles:registry type:@"Preferences" protocol:@protocol(PrefsModule)];
  [registry release];

  [self buildOverviewWithModules:installedModules];
  NSRect frame = NSMakeRect(0, 0, PrefsPaneWidth, NSHeight([overview frame]) + toolbarHeight);
  window = [[PrefsWindow alloc] initWithContentRect:frame
                                      styleMask:NSTitledWindowMask | NSClosableWindowMask | NSMiniaturizableWindowMask
                                        backing:NSBackingStoreBuffered defer:NO];
  [window setDelegate:self];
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
  [[NSNotificationCenter defaultCenter] addObserver:self selector:@selector(screenParametersChanged:)
    name:NSApplicationDidChangeScreenParametersNotification object:NSApp];
  [[NSNotificationCenter defaultCenter] addObserver:self selector:@selector(paneSizeChanged:)
    name:PrefsPaneSizeDidChangeNotification object:nil];
  return self;
}

- (void)unselectPane
{
  if ([currentModule respondsToSelector:@selector(setPaneWindow:)]) [currentModule setPaneWindow:nil];
  currentModule = nil;
}

- (void)dealloc
{
  [[NSNotificationCenter defaultCenter] removeObserver:self];
  [self unselectPane];
  [window setDelegate:nil];
  [window close];
  [window release];
  [spotlight release];
  [overview release];
  [overviewGroups release];
  [paneCenters release];
  [paneButtons release];
  [paneFocus release];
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

- (void)showWindow
{
  if (![window isVisible] && ![window isMiniaturized]) [self showCurrentPageRevealing:nil];
  if (![window isKeyWindow] || ![window isVisible]) [window makeKeyAndOrderFront:self];
}

- (void)windowWillClose:(NSNotification *)notification
{
  // The Dock clock keeps Preferences alive after the window closes.
  [self unselectPane];
  [history setArray:@[@""]];
  historyIndex = 0;
  [paneFocus removeAllObjects];
}

- (NSArray *)matchesForQuery:(NSString *)query
{
  NSMutableArray *words = [NSMutableArray arrayWithArray:[query componentsSeparatedByCharactersInSet:
    [NSCharacterSet whitespaceAndNewlineCharacterSet]]];
  [words removeObject:@""];
  NSString *phrase = [words componentsJoinedByString:@" "];
  NSMutableArray *matches = [NSMutableArray array];
  for (NSArray *entries in searchIndex) {
    NSDictionary *pane = [entries firstObject];
    BOOL matchesPaneName = matchesSearchWords([pane objectForKey:@"name"], words);
    NSUInteger previousCount = [matches count];
    for (NSUInteger index = 1; index < [entries count]; index++) {
      NSDictionary *target = [entries objectAtIndex:index];
      if (matchesSearchWords([target objectForKey:@"terms"], words) &&
          (!matchesPaneName || searchRank(target, phrase, words) < 4)) {
        [matches addObject:target];
      }
    }
    if (matchesPaneName || ([matches count] == previousCount && matchesSearchWords([pane objectForKey:@"terms"], words))) {
      [matches addObject:pane];
    }
  }
  [matches sortUsingComparator:^NSComparisonResult(NSDictionary *left, NSDictionary *right) {
    NSUInteger a = searchRank(left, phrase, words), b = searchRank(right, phrase, words);
    if (a != b) return a < b ? NSOrderedAscending : NSOrderedDescending;
    BOOL leftIsPane = [left objectForKey:@"id"] == nil, rightIsPane = [right objectForKey:@"id"] == nil;
    if (leftIsPane != rightIsPane) return leftIsPane ? NSOrderedAscending : NSOrderedDescending;
    return [[left objectForKey:@"label"] localizedCaseInsensitiveCompare:[right objectForKey:@"label"]];
  }];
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
  NSButton *selectedButton = selectedPane ? [paneButtons objectForKey:selectedPane] : nil;
  if ([selectedButton window] == window) {
    [selectedButton scrollRectToVisible:[selectedButton bounds]];
  }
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

- (void)updateSearchResults
{
  if (lastSearchQuery && [overview window] == window) {
    [self showSearchResults:[self matchesForQuery:lastSearchQuery]];
  }
}

- (BOOL)isShowingOverview { return [overview window] == window; }
- (void)displaySearchResults { [searchField displayResultOverlay]; }

- (void)paneScrolled:(NSNotification *)notification
{
  if ([self isShowingOverview]) [[window contentView] setNeedsDisplay:YES];
}

- (void)fitView:(NSView *)view animated:(BOOL)animated completion:(void (^)(void))completion
{
  if (!view) return;
  NSScreen *screen = [window screen] ?: [NSScreen mainScreen];
  NSRect visible = [screen visibleFrame];
  NSRect menuFrame = [[[[NSApp mainMenu] menuRepresentation] window] frame];
  BOOL isOverview = view == overview;
  CGFloat targetWidth = isOverview ? PrefsPaneWidth : MAX(PrefsPaneWidth, NSWidth([view frame]));
  CGFloat nextToMenu = NSMaxX(menuFrame) + 4;
  if (nextToMenu < NSMaxX(visible) && NSIntersectsRect(visible, menuFrame)) {
    NSRect besideMenu = NSMakeRect(nextToMenu, NSMinY(visible), NSMaxX(visible) - nextToMenu, NSHeight(visible));
    CGFloat besideWidth = NSWidth([window contentRectForFrameRect:besideMenu]);
    CGFloat toolbarWidth = NSMaxX([showAllButton frame]) + toolbarControlGap + minimumSearchWidth + toolbarInset;
    if (besideWidth >= toolbarWidth && besideWidth < targetWidth) visible = besideMenu;
  }
  NSRect oldFrame = [window frame];
  CGFloat top = MIN(NSMaxY(oldFrame), NSMaxY(visible));
  NSSize available = [window contentRectForFrameRect:visible].size;
  // Fit the entire work area first. The final frame moves up when necessary
  // to make room for a larger pane.
  CGFloat width = MIN(available.width, targetWidth);
  CGFloat paneLimit = MAX(1, available.height - toolbarHeight);

  // Fit the viewport to the work area, leaving the pane's controls at their natural size.
  NSResponder *focused = [window firstResponder];
  // Reflow removes and reattaches the same buttons, which can clear focus.
  NSButton *focusedPane = isOverview && [focused isKindOfClass:[PrefsPaneButton class]] ? (NSButton *)focused : nil;
  NSSize naturalSize = [view frame].size;
  if (isOverview) naturalSize = NSMakeSize(width, [self overviewHeightForWidth:width]);
  BOOL vertical = naturalSize.height > paneLimit;
  BOOL horizontal = !isOverview && naturalSize.width > width;
  NSSize limit = NSMakeSize(width, paneLimit);
  NSSize clip = [NSScrollView contentSizeForFrameSize:limit hasHorizontalScroller:horizontal
    hasVerticalScroller:vertical borderType:NSNoBorder];
  vertical |= naturalSize.height > clip.height;
  horizontal |= !isOverview && naturalSize.width > clip.width;
  clip = [NSScrollView contentSizeForFrameSize:limit hasHorizontalScroller:horizontal
    hasVerticalScroller:vertical borderType:NSNoBorder];
  if (isOverview) {
    if (NSWidth([overview frame]) != clip.width) [self layoutOverviewWidth:clip.width];
    naturalSize = [view frame].size;
  }
  CGFloat height = MIN(available.height, MAX(minimumContentHeight,
    ceil(naturalSize.height + paneLimit - clip.height) + toolbarHeight));
  NSRect frame = [window frameRectForContentRect:NSMakeRect(0, 0, width, height)];
  frame.origin.x = MAX(NSMinX(visible), MIN(NSMinX(oldFrame), NSMaxX(visible) - NSWidth(frame)));
  frame.origin.y = MAX(NSMinY(visible), top - NSHeight(frame));
  if (NSIntersectsRect(frame, menuFrame) && nextToMenu + NSWidth(frame) <= NSMaxX(visible)) frame.origin.x = nextToMenu;

  NSRect paneFrame = NSMakeRect(0, 0, width, height - toolbarHeight);
  CGFloat scrollFromTop = 0, scrollX = 0;
  if (view != [[page subviews] firstObject]) {
    if (pageScroll) [[NSNotificationCenter defaultCenter] removeObserver:self
      name:NSViewBoundsDidChangeNotification object:[pageScroll contentView]];
    NSColor *background = isOverview ? overviewBackground() : [window backgroundColor];
    pageScroll = [[[NSScrollView alloc] initWithFrame:paneFrame] autorelease];
    [pageScroll setBorderType:NSNoBorder];
    [pageScroll setBackgroundColor:background];
    [[pageScroll contentView] setCopiesOnScroll:NO];
    [[pageScroll contentView] setPostsBoundsChangedNotifications:YES];
    [[NSNotificationCenter defaultCenter] addObserver:self selector:@selector(paneScrolled:)
      name:NSViewBoundsDidChangeNotification object:[pageScroll contentView]];
    page = [[[NSView alloc] initWithFrame:NSZeroRect] autorelease];
    [page setAutoresizesSubviews:NO];
    [pageScroll setDocumentView:page];
    [page addSubview:view];
  } else {
    NSRect oldClip = [[pageScroll contentView] bounds];
    scrollFromTop = MAX(0, NSHeight([page bounds]) - NSMaxY(oldClip));
    scrollX = NSMinX(oldClip);
    [pageScroll setFrame:paneFrame];
  }
  [pageScroll setHasVerticalScroller:vertical];
  [pageScroll setHasHorizontalScroller:horizontal];
  clip = [pageScroll contentSize];
  NSSize documentSize = NSMakeSize(MAX(naturalSize.width, clip.width), MAX(naturalSize.height, clip.height));
  [page setFrame:NSMakeRect(0, 0, documentSize.width, documentSize.height)];
  [view setFrameOrigin:NSMakePoint(floor((documentSize.width - naturalSize.width) / 2), documentSize.height - naturalSize.height)];
  NSClipView *clipView = [pageScroll contentView];
  [clipView scrollToPoint:NSMakePoint(MIN(scrollX, MAX(0, documentSize.width - clip.width)),
    MAX(0, documentSize.height - clip.height - scrollFromTop))];
  [pageScroll reflectScrolledClipView:clipView];
  [paneHost setContentView:pageScroll windowFrame:frame animated:animated completion:completion];
  if ([focusedPane window] == window) {
    [focusedPane scrollRectToVisible:[focusedPane bounds]];
    [window makeFirstResponder:focusedPane];
  }
}

- (void)paneSizeChanged:(NSNotification *)notification
{
  NSView *view = [notification object];
  if (view == [[page subviews] firstObject]) [self fitView:view animated:NO completion:nil];
}

- (void)screenParametersChanged:(NSNotification *)notification
{
  [self fitView:[[page subviews] firstObject] animated:NO completion:nil];
  if (lastSearchQuery && [overview window] == window) {
    [self updateSearchResults];
    [self searchSelectionChanged:searchField];
  }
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

- (void)rememberFocusedView:(NSView *)view
{
  if (page && [view window] == window && [view isDescendantOf:page]) {
    NSString *title = [view isDescendantOf:overview] ? @"" : [history objectAtIndex:historyIndex];
    [paneFocus setObject:view forKey:title];
  }
}

- (void)restoreFocusInView:(NSView *)view title:(NSString *)title
{
  if ([searchField currentEditor]) return;
  NSView *focus = [paneFocus objectForKey:title];
  if ([focus window] == window && [focus isDescendantOf:view] && ![focus isHiddenOrHasHiddenAncestor] &&
      (![focus isKindOfClass:[NSControl class]] || [(NSControl *)focus isEnabled])) {
    [focus scrollRectToVisible:[focus bounds]];
    [window makeFirstResponder:focus];
  }
}

- (void)moveFromPane:(NSButton *)button direction:(unichar)direction
{
  NSPoint from = [[paneCenters objectForKey:[button title]] pointValue];
  BOOL horizontal = direction == NSLeftArrowFunctionKey || direction == NSRightArrowFunctionKey;
  NSInteger sign = direction == NSRightArrowFunctionKey || direction == NSUpArrowFunctionKey ? 1 : -1;
  NSButton *nearest = nil;
  CGFloat bestDistance = CGFLOAT_MAX;
  for (NSString *title in paneCenters) {
    NSPoint to = [[paneCenters objectForKey:title] pointValue];
    CGFloat along = sign * (horizontal ? to.x - from.x : to.y - from.y);
    CGFloat across = fabs(horizontal ? to.y - from.y : to.x - from.x);
    if (along <= 0 || (horizontal && across > 1)) continue;
    CGFloat distance = along * 10 + across;
    if (distance < bestDistance) {
      nearest = [paneButtons objectForKey:title];
      bestDistance = distance;
    }
  }
  if (nearest) {
    [nearest scrollRectToVisible:[nearest bounds]];
    [window makeFirstResponder:nearest];
  }
}

- (void)showView:(NSView *)view title:(NSString *)title completion:(void (^)(void))completion
{
  [searchTargetMarker removeFromSuperview];
  searchTargetMarker = nil;
  if (![[window title] isEqualToString:title]) {
    [window setTitle:title];
  }
  [self fitView:view animated:YES completion:completion];
}

- (void)showCurrentPageRevealing:(NSString *)identifier
{
  if ([[searchField stringValue] length]) [searchField setStringValue:@""];
  [lastSearchQuery release];
  lastSearchQuery = nil;
  BOOL hadResults = [searchResults count] > 0;
  [self showSearchResults:nil];
  // A results list overlaps the pane. Remove it from the backing before capturing a transition.
  if (hadResults) [window displayIfNeeded];
  [backButton setEnabled:historyIndex > 0];
  [forwardButton setEnabled:historyIndex + 1 < [history count]];
  NSString *title = [history objectAtIndex:historyIndex];
  // Remember the pane that actually opened, including menu and search visits.
  // Resigning the previous responder must not overwrite this selection.
  NSButton *visitedPane = [paneButtons objectForKey:title];
  if (visitedPane) [paneFocus setObject:visitedPane forKey:@""];
  id<PrefsModule> module = [modules objectForKey:title];
  if (currentModule != module) [self unselectPane];
  currentModule = module;
  [showAllButton setEnabled:[title length] > 0];
  if (![title length]) {
    [self showView:overview title:overviewTitle completion:^{ [self restoreFocusInView:overview title:@""]; }];
    return;
  }

  NSView *view = [module view];
  if (!view && [[window title] isEqual:title]) view = [[page subviews] firstObject];
  if (!view) {
    view = [[[NSView alloc] initWithFrame:NSMakeRect(0, 0, PrefsPaneWidth, 142)] autorelease];
    NSString *message = @"These preferences aren’t available yet.";
    if ([title isEqualToString:@"Dock"] || [title isEqualToString:@"Workspaces"]) {
      message = @"Open Preferences from Workspace’s Info menu to change these settings.";
    } else if (module) {
      message = @"Couldn’t open these preferences.";
    }
    PrefsLabel(view, NSMakeRect(12, 60, PrefsPaneWidth - 24, 22), message, NSCenterTextAlignment);
  }
  if ([module respondsToSelector:@selector(setPaneWindow:)]) [module setPaneWindow:window];
  [self showView:view title:title completion:^{
    if (identifier) [self revealTarget:identifier inPane:title];
    else [self restoreFocusInView:view title:title];
  }];
}

- (BOOL)canUnselectPane
{
  return ![currentModule respondsToSelector:@selector(shouldUnselect)] || [currentModule shouldUnselect];
}

- (BOOL)acceptNavigation
{
  return ![window attachedSheet] && [window makeFirstResponder:nil] && [self canUnselectPane];
}

- (BOOL)windowShouldClose:(id)sender
{
  return [self acceptNavigation];
}

- (void)visitAccepted:(NSString *)title revealTarget:(NSString *)identifier
{
  if (![title isEqualToString:[history objectAtIndex:historyIndex]]) {
    NSUInteger next = historyIndex + 1;
    [history removeObjectsInRange:NSMakeRange(next, [history count] - next)];
    [history addObject:title];
    historyIndex = next;
  }
  [self showCurrentPageRevealing:identifier];
}

- (void)visit:(NSString *)title revealTarget:(NSString *)identifier
{
  if ([self acceptNavigation]) [self visitAccepted:title revealTarget:identifier];
}

- (void)visit:(NSString *)title
{
  [self visit:title revealTarget:nil];
}

- (void)openPane:(id)sender
{
  [self visit:[sender title]];
}

- (void)openBluetooth:(id)sender
{
  [self visit:@"Bluetooth" revealTarget:@"setup"];
}

- (void)openBluetoothSetup:(id)sender
{
  [self visit:@"Bluetooth" revealTarget:@"pair"];
}

- (void)openInputSources:(id)sender
{
  [self visit:@"Language & Text" revealTarget:@"Input Sources"];
}

- (void)openLanguageAndText:(id)sender
{
  [self visit:@"Language & Text"];
}

- (void)showAll:(id)sender
{
  if ([showAllButton isEnabled]) {
    [self visit:@""];
  }
}

- (void)changeOverviewOrder:(id)sender
{
  BOOL enabled = [sender tag] != 0;
  if (enabled == alphabetical && [overview window] == window && !lastSearchQuery) return;
  if (![self acceptNavigation]) return;
  if (alphabetical != enabled) {
    alphabetical = enabled;
    [[NSUserDefaults standardUserDefaults] setBool:enabled forKey:@"PreferencesShowAlphabetically"];
    [self layoutOverviewWidth:NSWidth([overview frame])];
  }
  [self visitAccepted:@"" revealTarget:nil];
}

- (void)moveInHistory:(NSInteger)offset
{
  NSInteger index = (NSInteger)historyIndex + offset;
  if (index >= 0 && (NSUInteger)index < [history count] && [self acceptNavigation]) {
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
  if (sel_isEqual([item action], @selector(changeOverviewOrder:))) {
    [(NSMenuItem *)item setState:(alphabetical == ([item tag] != 0)) ? NSOnState : NSOffState];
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
  BOOL starting = lastSearchQuery == nil;
  if (starting && ![self canUnselectPane]) {
    [searchField setStringValue:@""];
    return;
  }
  [lastSearchQuery release];
  lastSearchQuery = [query copy];
  if (starting) {
    [self unselectPane];
    [showAllButton setEnabled:YES];
    if ([overview window] != window) {
      [self showView:overview title:overviewTitle completion:^{ [self updateSearchResults]; }];
      return;
    }
  }
  [self updateSearchResults];
}

- (void)submitSearch:(id)sender
{
  NSString *query = [self searchQuery];
  if (![query length]) {
    [self showCurrentPageRevealing:nil];
    [self focusSearch:sender];
    return;
  }

  NSDictionary *match = searchResults ? [self selectedSearchResult] : [[self matchesForQuery:query] firstObject];
  if (match) {
    [self visit:[match objectForKey:@"pane"] revealTarget:[match objectForKey:@"id"]];
  } else {
    NSBeep();
  }
}

@end
