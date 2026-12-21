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
#import <Foundation/NSDistributedNotificationCenter.h>

#import <DesktopKit/NXTWorkspace.h>
#import <SystemKit/OSESessionSettings.h>
#import <GNUstepGUI/GSPasteboardServer.h>

#import "Font.h"

static const struct {
  NSString *identifier;
  NSString *title;
  NSString *preview;
} appearanceThemes[] = {
  {@"nextstep", @"NeXTSTEP", @"NextstepPreview"},
  {@"tiger", @"Tiger", @"TigerPreview"}
};

enum { AppearanceThemeCount = sizeof(appearanceThemes) / sizeof(appearanceThemes[0]) };
static const CGFloat themePreviewWidth = 232, themePreviewHeight = 145;
static const CGFloat themeRadioHeight = 22, themeRadioGap = 6, themeSpacing = 28;

static NSInteger themeIndex(NSString *identifier)
{
  for (NSInteger i = 0; i < AppearanceThemeCount; i++)
    if ([identifier isEqual:appearanceThemes[i].identifier]) return i;
  return NSNotFound;
}

static const struct {
  NSString *title;
  NSString *key;
} fontRoles[AppearanceFontRoleCount] = {
  {@"Application", @"NSUserFont"},
  {@"Fixed Pitch", @"NSUserFixedPitchFont"},
  {@"System", @"NSFont"},
  {@"Bold System", @"NSBoldFont"},
  {@"Tool Tips", @"NSToolTipsFont"}
};

static NSString *fontRoleTitle(NSInteger role)
{
  return [fontRoles[role].title stringByAppendingString:@" Font"];
}

@interface ThemePreviewCell : NSButtonCell
@end

@implementation ThemePreviewCell
- (void)drawWithFrame:(NSRect)frame inView:(NSView *)controlView
{
  NSImage *picture = [self representedObject];
  NSRect preview = NSMakeRect(NSMinX(frame), NSMinY(frame), themePreviewWidth, themePreviewHeight);
  NSGraphicsContext *context = [NSGraphicsContext currentContext];
  NSImageInterpolation interpolation = [context imageInterpolation];
  [context setImageInterpolation:NSImageInterpolationHigh];
  [picture drawInRect:preview fromRect:NSZeroRect operation:NSCompositeSourceOver
    fraction:[self isEnabled] ? 1.0 : 0.5 respectFlipped:YES hints:nil];
  [context setImageInterpolation:interpolation];

  // Keep the native radio and its caption centered beneath the preview.
  CGFloat width = MIN(NSWidth(frame), [self cellSize].width + 4);
  NSRect radio = NSMakeRect(round(NSMidX(frame) - width/2), NSMaxY(frame) - themeRadioHeight,
    width, themeRadioHeight);
  [super drawWithFrame:radio inView:controlView];
}
@end

@interface Font (Defaults)

- (void)reloadDefaults;
- (BOOL)_getBoolDefault:(NSString *)name;
- (NSString *)_getStringDefault:(NSString *)name;
- (void)_setStringDefault:(NSString *)string forName:(NSString *)name;
- (float)_getFloatDefault:(NSString *)name;
- (void)_setFloatDefault:(CGFloat)aFloat forName:(NSString *)name;

- (void)_setWMPreference:(NSString *)value forKey:(NSString *)key;
- (void)_setWMFont:(NSFont *)font forKey:(NSString *)key;

@end

@implementation Font (Defaults)

static NSBundle *bundle = nil;
static NSUserDefaults *defaults = nil;
static NSMutableDictionary *domain = nil;
static NSFontPanel *fontPanel = nil;

// + userFontOfSize:            [Application Font]  <NSUserFont>
// + userFixedPitchFontOfSize: 	[Fixed Pitch Font]	<NSUserFixedPitchFont>
// + systemFontOfSize:          [System Font]       <NSFont>
// + boldSystemFontOfSize:      [Bold System Font]  <NSBoldFont>
// ========================== MACOSX, GS_API_LATEST ===========================
// + toolTipsFontOfSize:        [System Font:11]    <NSToolTipsFont>
// + menuFontOfSize:            [System Font]       <NSMenuFont>
// + messageFontOfSize:         [System Font:14]    <NSMessageFont>
// + controlContentFontOfSize:  [System Font]       <NSControlContentFont>
// + labelFontOfSize:           [System Font]       <NSLabelFont>
// + titleBarFontOfSize:        [Bold System Font]  <NSTitleBarFont>
// + menuBarFontOfSize:         [Bold System Font]  <NSMenuBarFont>
// + paletteFontOfSize:         [Bold System Font]  <NSPaletteFont>
// ========================== MACOSX, GS_API_LATEST ===========================

- (void)reloadDefaults
{
  [defaults synchronize];
  [domain release];
  domain = [[defaults persistentDomainForName:NSGlobalDomain] mutableCopy];
  if (!domain) domain = [NSMutableDictionary new];
}

- (BOOL)_getBoolDefault:(NSString *)name
{
  NSString *str = [domain objectForKey:name];

  if (!str) {
    str = [defaultValues objectForKey:name];
  }
  return [str boolValue];
}

- (NSString *)_getStringDefault:(NSString *)name
{
  NSString *str = [domain objectForKey:name];

  if (!str) {
    str = [defaultValues objectForKey:name];
  }

  return str;
}
- (void)_setStringDefault:(NSString *)string forName:(NSString *)name
{
  [domain setObject:string forKey:name];
  [defaults setPersistentDomain:domain forName:NSGlobalDomain];
}

- (float)_getFloatDefault:(NSString *)name
{
  NSString *sNum = [domain objectForKey:name];

  if (!sNum) {
    sNum = [defaultValues objectForKey:name];
  }
  return [sNum floatValue];
}
- (void)_setFloatDefault:(CGFloat)aFloat forName:(NSString *)name
{
  [domain setObject:[NSString stringWithFormat:@"%g", aFloat] forKey:name];
  [defaults setPersistentDomain:domain forName:NSGlobalDomain];
}

- (void)_setWMPreference:(NSString *)value forKey:(NSString *)key
{
  NSString *wmDefaultsPath;
  NSMutableDictionary *wmDefaults;

  wmDefaultsPath =
      [NSString stringWithFormat:@"%@/.NextSpace/WM.plist", GSDefaultsRootForUser(NSUserName())];
  [[NSFileManager defaultManager] createDirectoryAtPath:[wmDefaultsPath stringByDeletingLastPathComponent]
    withIntermediateDirectories:YES attributes:nil error:NULL];

  if (![[NSFileManager defaultManager] fileExistsAtPath:wmDefaultsPath]) {
    NSLog(@"[Font] can't find existing WM defaults database! Creating new...");
    wmDefaults = [NSMutableDictionary new];
  } else {
    wmDefaults = [[NSMutableDictionary alloc] initWithContentsOfFile:wmDefaultsPath];
  }

  [wmDefaults setObject:value forKey:key];
  [wmDefaults writeToFile:wmDefaultsPath atomically:YES];
  [wmDefaults release];
}

- (void)_setWMFont:(NSFont *)font forKey:(NSString *)key
{
  NSMutableString *value;
  if (!font) return;

  // Convert font name into the FontConfig format.
  BOOL antialias = [self _getBoolDefault:@"GSFontAntiAlias"];
  value = [NSMutableString
      stringWithFormat:@"%@:postscriptname=%@:pixelsize=%.0f:antialias=%@:embeddedbitmap=%@",
                       [font familyName], [font fontName], [font pointSize],
                       antialias ? @"true" : @"false",
                       antialias ? @"false" : @"true"];
  [self _setWMPreference:value forKey:key];
}

@end

@implementation Font

- (void)dealloc
{
  NSLog(@"FontPrefs -dealloc");

  [domain release];
  [image release];
  [defaultValues release];
  [themeSelection release];
  [view release];
  if ([fontPanel delegate] == self) [fontPanel setDelegate:nil];
  [NSObject cancelPreviousPerformRequestsWithTarget:self];
  [[NSDistributedNotificationCenter defaultCenter] removeObserver:self];
  [[NSNotificationCenter defaultCenter] removeObserver:self];

  [super dealloc];
}

- (id)init
{
  NSString *imagePath;

  self = [super init];

  defaults = [NSUserDefaults standardUserDefaults];
  [self reloadDefaults];

  bundle = [NSBundle bundleForClass:[self class]];
  imagePath = [bundle pathForResource:@"FontPreferences" ofType:@"tiff"];
  image = [[NSImage alloc] initWithContentsOfFile:imagePath];

  defaultValues = @{
    @"NSFont" : @"Helvetica-Medium",
    @"NSLabelFont" : @"Helvetica-Medium",
    @"NSMenuFont" : @"Helvetica-Medium",
    @"NSMessageFont" : @"Helvetica-Medium",
    @"NSPaletteFont" : @"Helvetica-Bold",
    @"NSTitleBarFont" : @"Helvetica-Bold",
    @"NSBoldFont" : @"Helvetica-Bold",
    @"NSToolTipsFont" : @"Helvetica-Medium",
    @"NSControlContentFont" : @"Helvetica-Medium",
    @"NSUserFont" : @"Helvetica-Medium",
    @"NSUserFixedPitchFont" : @"Keith-Medium",

    @"NSFontSize" : [NSString stringWithFormat:@"%g", 12.0],
    @"NSLabelFontSize" : [NSString stringWithFormat:@"%g", 12.0],
    @"NSMenuFontSize" : [NSString stringWithFormat:@"%g", 12.0],
    @"NSMessageFontSize" : [NSString stringWithFormat:@"%g", 12.0],
    @"NSPaletteFontSize" : [NSString stringWithFormat:@"%g", 12.0],
    @"NSTitleBarFontSize" : [NSString stringWithFormat:@"%g", 12.0],
    @"NSBoldFontSize" : [NSString stringWithFormat:@"%g", 12.0],
    @"NSToolTipsFontSize" : [NSString stringWithFormat:@"%g", 11.0],
    @"NSControlContentFontSize" : [NSString stringWithFormat:@"%g", 12.0],
    @"NSUserFontSize" : [NSString stringWithFormat:@"%g", 12.0],
    @"NSUserFixedPitchFontSize" : [NSString stringWithFormat:@"%g", 12.0],

    @"GSFontAntiAlias" : @"NO"
  };
  [defaultValues retain];

  selectedFontRole = NSNotFound;

  return self;
}

- (NSView *)view
{
  if (view) return view;

  const CGFloat contentWidth = 2 * themePreviewWidth + themeSpacing;
  const CGFloat previewX = (PrefsPaneWidth - contentWidth)/2;
  const CGFloat tileHeight = themePreviewHeight + themeRadioGap + themeRadioHeight;

  view = [[NSView alloc] initWithFrame:NSMakeRect(0, 0, PrefsPaneWidth, 400)];
  NSTextField *heading = PrefsLabel(view, NSMakeRect(previewX, 366, contentWidth, 20),
    @"Theme", NSLeftTextAlignment);
  [heading setFont:[NSFont boldSystemFontOfSize:13]];
  [heading setAutoresizingMask:NSViewMinYMargin];

  ThemePreviewCell *radio = [[[ThemePreviewCell alloc] initTextCell:@""] autorelease];
  [radio setButtonType:NSRadioButton];
  themeSelector = [[[NSMatrix alloc] initWithFrame:NSZeroRect
    mode:NSRadioModeMatrix prototype:radio numberOfRows:1 numberOfColumns:0] autorelease];
  [themeSelector setCellSize:NSMakeSize(themePreviewWidth, tileHeight)];
  [themeSelector setIntercellSpacing:NSMakeSize(themeSpacing, 0)];
  [themeSelector setAutosizesCells:NO];
  [themeSelector setDrawsBackground:NO];
  [themeSelector setTarget:self];
  [themeSelector setAction:@selector(changeTheme:)];
  [themeSelector setEnabled:NO];

  NSScrollView *themes = [[[NSScrollView alloc] initWithFrame:
    NSMakeRect(previewX, 186, contentWidth, tileHeight)] autorelease];
  [themes setBorderType:NSNoBorder];
  [themes setDrawsBackground:NO];
  [themes setAutoresizingMask:NSViewHeightSizable];
  [themes setDocumentView:themeSelector];
  [view addSubview:themes];
  themeNotice = PrefsLabel(view, NSMakeRect(previewX + 144, 360, contentWidth - 144, 34),
    @"", NSRightTextAlignment);
  [themeNotice setFont:[NSFont systemFontOfSize:11]];
  [themeNotice setAutoresizingMask:NSViewMinYMargin];
  [[themeNotice cell] setWraps:YES];

  NSBox *divider = [[[NSBox alloc] initWithFrame:NSMakeRect(previewX, 175, contentWidth, 1)] autorelease];
  [divider setBoxType:NSBoxSeparator];
  [view addSubview:divider];
  [PrefsLabel(view, NSMakeRect(previewX, 149, contentWidth, 20), @"Fonts", NSLeftTextAlignment)
    setFont:[NSFont boldSystemFontOfSize:13]];

  for (NSInteger i = 0; i < AppearanceFontRoleCount; i++) {
    CGFloat y = 121 - 26*i;
    PrefsLabel(view, NSMakeRect(previewX, y, 140, 22),
      [fontRoles[i].title stringByAppendingString:@":"], NSRightTextAlignment);
    fontValues[i] = PrefsLabel(view, NSMakeRect(previewX + 152, y, 240, 22), @"", NSLeftTextAlignment);
    [[fontValues[i] cell] setLineBreakMode:NSLineBreakByTruncatingTail];
    fontButtons[i] = PrefsButton(view, NSMakeRect(previewX + contentWidth - 88, y, 88, 24),
      @"Change…", self, @selector(setFont:));
    [fontButtons[i] setTag:i];
    [fontButtons[i] setToolTip:[@"Change " stringByAppendingString:fontRoleTitle(i)]];
    if (i > 0) [fontButtons[i-1] setNextKeyView:fontButtons[i]];
  }
  [fontButtons[AppearanceFontRoleCount-1] setNextKeyView:themeSelector];
  [themeSelector setNextKeyView:fontButtons[0]];
  [self updateFontRows];
  [self displayThemeSelection:themeSelection error:nil];
  return view;
}

- (void)reloadThemeChoices:(NSArray *)available
{
  NSMutableArray *choices = [NSMutableArray array];
  for (NSInteger i = 0; i < AppearanceThemeCount; i++) {
    if ([available containsObject:appearanceThemes[i].identifier])
      [choices addObject:@(i)];
  }
  [themeSelector renewRows:1 columns:[choices count]];
  for (NSUInteger column = 0; column < [choices count]; column++) {
    NSInteger i = [[choices objectAtIndex:column] integerValue];
    NSButtonCell *cell = [themeSelector cellAtRow:0 column:column];
    NSImage *picture = [[[NSImage alloc] initWithContentsOfFile:
      [bundle pathForResource:appearanceThemes[i].preview ofType:@"png"]] autorelease];
    [cell setRepresentedObject:picture];
    [cell setTitle:appearanceThemes[i].title];
    [cell setTag:i];
  }
  [themeSelector sizeToCells];
  NSScrollView *scroll = [themeSelector enclosingScrollView];
  CGFloat width = NSWidth([scroll frame]), height = NSHeight([themeSelector frame]);
  BOOL overflow = NSWidth([themeSelector frame]) > width;
  NSSize size = [NSScrollView frameSizeForContentSize:NSMakeSize(width, height)
    hasHorizontalScroller:overflow hasVerticalScroller:NO borderType:NSNoBorder];
  [scroll setHasHorizontalScroller:overflow];
  [view setFrameSize:NSMakeSize(PrefsPaneWidth, 400 + size.height - height)];
}

- (void)displayThemeSelection:(NSDictionary *)selection error:(NSString *)error
{
  NSInteger index = themeIndex([selection objectForKey:@"theme"]);
  if (index != NSNotFound) [themeSelector selectCellWithTag:index];
  [themeSelector setEnabled:selection != nil];
  [themeSelector setNeedsDisplay:YES];
  NSString *notice = error ?: [selection objectForKey:@"error"];
  if (!notice && !selection) notice = @"The desktop appearance service is unavailable.";
  [themeNotice setStringValue:notice ?: @""];
  [view setNeedsDisplay:YES];
}

- (void)applyThemeSelection:(NSDictionary *)selection error:(NSString *)error
{
  id available = [selection objectForKey:@"available"];
  NSString *identifier = [selection objectForKey:@"theme"];
  BOOL valid = [available isKindOfClass:[NSArray class]] && [available containsObject:@"nextstep"] &&
    themeIndex(identifier) != NSNotFound && [available containsObject:identifier];
  if (!valid) {
    // Retain the last acknowledged choice while the service is unavailable.
    [self displayThemeSelection:themeSelection error:error ?: @"The desktop appearance service is unavailable."];
    [themeSelector setEnabled:NO];
    return;
  }
  BOOL reveal = ![identifier isEqual:[themeSelection objectForKey:@"theme"]];
  if (![available isEqual:[themeSelection objectForKey:@"available"]]) {
    [self reloadThemeChoices:available];
    reveal = YES;
  }
  if (selection != themeSelection) {
    [themeSelection release];
    themeSelection = [selection copy];
  }
  [self displayThemeSelection:themeSelection error:error];
  if (reveal) [themeSelector scrollCellToVisibleAtRow:0 column:[themeSelector selectedColumn]];
}

- (void)refreshThemeSelection
{
  [self applyThemeSelection:OSERequestSessionSettings(@{@"action":@"theme"}) error:nil];
}

- (void)themeChanged:(NSNotification *)notification
{
  if (!paneOpen) return;
  [NSObject cancelPreviousPerformRequestsWithTarget:self selector:@selector(refreshThemeSelection) object:nil];
  [self performSelector:@selector(refreshThemeSelection) withObject:nil afterDelay:0];
}

- (void)fitFontPanel:(NSNotification *)notification
{
  if ([fontPanel delegate] != self || (notification && ![fontPanel isVisible])) return;
  NSScreen *screen = [fontPanel screen] ?: [[view window] screen] ?: [NSScreen mainScreen];
  NSRect current = [fontPanel frame];
  NSRect fitted = [fontPanel constrainFrameRect:current toScreen:screen];
  if (!NSEqualRects(current, fitted)) [fontPanel setFrame:fitted display:[fontPanel isVisible]];
}

- (void)setPaneWindow:(NSWindow *)paneWindow
{
  BOOL opening = paneWindow != nil;
  if (opening != paneOpen) {
    paneOpen = opening;
    NSDistributedNotificationCenter *center = [NSDistributedNotificationCenter defaultCenter];
    if (opening) {
      [center addObserver:self selector:@selector(themeChanged:)
        name:@"NXTThemeDidChange" object:GSSessionServiceName(@"Workspace")];
      [[NSNotificationCenter defaultCenter] addObserver:self selector:@selector(fitFontPanel:)
        name:NSApplicationDidChangeScreenParametersNotification object:NSApp];
    } else {
      [center removeObserver:self name:@"NXTThemeDidChange" object:GSSessionServiceName(@"Workspace")];
      [[NSNotificationCenter defaultCenter] removeObserver:self
        name:NSApplicationDidChangeScreenParametersNotification object:NSApp];
      [NSObject cancelPreviousPerformRequestsWithTarget:self selector:@selector(refreshThemeSelection) object:nil];
    }
  }
  if (opening) {
    [self reloadDefaults];
    [self updateFontRows];
    [self refreshThemeSelection];
  } else if ([fontPanel delegate] == self) {
    [fontPanel orderOut:nil];
    [fontPanel setDelegate:nil];
    selectedFontRole = NSNotFound;
  }
}

- (void)changeTheme:(id)sender
{
  NSCell *selected = [themeSelector selectedCell];
  if (!selected) return;
  NSInteger choice = [selected tag];
  if (choice < 0 || choice >= AppearanceThemeCount) return;
  if ([appearanceThemes[choice].identifier isEqual:[themeSelection objectForKey:@"theme"]]) return;
  NSDictionary *request = @{@"action":@"theme", @"theme":appearanceThemes[choice].identifier};
  [themeSelector setEnabled:NO];
  NSDictionary *selection = OSERequestSessionSettings(request);
  if (selection) [self applyThemeSelection:selection error:nil];
  else {
    selection = OSERequestSessionSettings(@{@"action":@"theme"});
    [self applyThemeSelection:selection error:@"The appearance request timed out. Check the current selection."];
  }
}

- (NSArray *)searchTargets
{
  NSMutableArray *aliases = [NSMutableArray arrayWithArray:@[@"shell", @"desktop appearance"]];
  for (NSInteger i = 0; i < AppearanceThemeCount; i++)
    [aliases addObject:appearanceThemes[i].title];
  NSMutableArray *targets = [NSMutableArray arrayWithArray:@[
    @{@"id":@"theme", @"title":@"Theme", @"aliases":aliases}
  ]];
  for (NSInteger i = 0; i < AppearanceFontRoleCount; i++)
    [targets addObject:@{@"id":fontRoles[i].key, @"title":fontRoleTitle(i)}];
  return targets;
}

- (NSView *)revealSearchTarget:(NSString *)target
{
  if ([target isEqual:@"theme"]) return themeSelector;
  for (NSInteger i = 0; i < AppearanceFontRoleCount; i++)
    if ([target isEqual:fontRoles[i].key]) return fontButtons[i];
  return nil;
}

- (NSString *)buttonCaption
{
  return NSLocalizedStringFromTableInBundle(@"Font Preferences", @"Localizable", bundle, @"");
}

- (NSImage *)buttonImage
{
  return image;
}

// --- Action methods

- (NSFont *)fontForRole:(NSInteger)role
{
  NSString *key = fontRoles[role].key;
  CGFloat size = [self _getFloatDefault:[key stringByAppendingString:@"Size"]];
  NSFont *font = [NSFont fontWithName:[self _getStringDefault:key] size:size];
  return font ?: [NSFont systemFontOfSize:size];
}

- (void)updateFontRows
{
  for (NSInteger i = 0; i < AppearanceFontRoleCount; i++) {
    NSFont *font = [self fontForRole:i];
    NSString *value = [NSString stringWithFormat:@"%@ %g pt", [font displayName], [font pointSize]];
    [fontValues[i] setStringValue:value];
    [fontValues[i] setToolTip:value];
  }
  [view setNeedsDisplay:YES];
}

- (IBAction)setFont:(id)sender
{
  selectedFontRole = [sender tag];
  NSFont *font = [self fontForRole:selectedFontRole];
  NSFontManager *manager = [NSFontManager sharedFontManager];
  fontPanel = [manager fontPanel:YES];
  [fontPanel setDelegate:self];
  [fontPanel setTitle:fontRoleTitle(selectedFontRole)];
  [manager setSelectedFont:font isMultiple:NO];
  // Reset pending choices even when two roles begin with the same font.
  [fontPanel setPanelFont:font isMultiple:NO];
  [self fitFontPanel:nil];
  [fontPanel makeKeyAndOrderFront:self];
}

// --- Class methods

- (void)changeFont:(id)sender
{
  NSString *fontName, *fontKey;
  CGFloat fontSize;
  if (!paneOpen || selectedFontRole == NSNotFound) return;
  NSFont *font = [[NSFontManager sharedFontManager] convertFont:[self fontForRole:selectedFontRole]];
  if (!font) return;
  [self reloadDefaults];
  fontName = [font fontName];
  fontSize = [font pointSize];
  fontKey = fontRoles[selectedFontRole].key;

  if ([fontKey isEqualToString:@"NSUserFont"]) {  // Application
    // NSUserFont, NSUserFontSize=12
    [self _setStringDefault:fontName forName:@"NSUserFont"];
    [self _setFloatDefault:fontSize  forName:@"NSUserFontSize"];
  } else if ([fontKey isEqualToString:@"NSUserFixedPitchFont"]) {  // Fixed Pitch
    // NSUserFixedPitchFont, NSUserFixedPitchFontSize
    [self _setStringDefault:fontName forName:@"NSUserFixedPitchFont"];
    [self _setFloatDefault:fontSize forName:@"NSUserFixedPitchFontSize"];
  } else if ([fontKey isEqualToString:@"NSFont"]) {  // System
    // NSFont, NSFontSize=12
    [self _setStringDefault:fontName forName:@"NSFont"];
    [self _setFloatDefault:fontSize forName:@"NSFontSize"];
    // NSMenuFont, NSMenuFontSize=12
    [self _setStringDefault:fontName forName:@"NSMenuFont"];
    [self _setFloatDefault:fontSize forName:@"NSMenuFontSize"];
    // NSMessageFont, NSMessageFontSize = NSFontSize+2
    [self _setStringDefault:fontName forName:@"NSMessageFont"];
    [self _setFloatDefault:fontSize + 2.0 forName:@"NSMessageFontSize"];
    // NSControlContentFont, NSControlContentFontSize=12
    [self _setStringDefault:fontName forName:@"NSControlContentFont"];
    [self _setFloatDefault:fontSize forName:@"NSControlContentFontSize"];
    // NSLabelFont, NSLabelFontSize=12
    [self _setStringDefault:fontName forName:@"NSLabelFont"];
    [self _setFloatDefault:fontSize forName:@"NSLabelFontSize"];
    // NSMiniFontSize=9, NSSmallFontSize=11
    [self _setFloatDefault:fontSize - 3.0 forName:@"NSMiniFontSize"];
    [self _setFloatDefault:fontSize - 2.0 forName:@"NSSmallFontSize"];
    // WM
    [self _setWMFont:font forKey:@"MenuTextFont"];
    [self _setWMFont:[NSFont fontWithName:fontName size:fontSize - 3.0] forKey:@"IconTitleFont"];
    [self _setWMFont:[NSFont fontWithName:fontName size:fontSize * 2.0] forKey:@"LargeDisplayFont"];
    [[NSDistributedNotificationCenter defaultCenter]
        postNotificationName:WMDidChangeAppearanceSettingsNotification
                      object:@"GSWorkspaceNotification"];
  } else if ([fontKey isEqualToString:@"NSBoldFont"]) {  // Bold System
    // NSBoldFont, NSBoldFontSize=12
    [self _setStringDefault:fontName forName:@"NSBoldFont"];
    [self _setFloatDefault:fontSize forName:@"NSBoldFontSize"];
    // NSTitleBarFont, NSTitleBarFontSize=12
    [self _setStringDefault:fontName forName:@"NSTitleBarFont"];
    [self _setFloatDefault:fontSize forName:@"NSTitleBarFontSize"];
    // NSMenuBarFont
    [self _setStringDefault:fontName forName:@"NSMenuBarFont"];
    // NSPaletteFont, NSPaletteFontSize=12
    [self _setStringDefault:fontName forName:@"NSPaletteFont"];
    [self _setFloatDefault:fontSize forName:@"NSPaletteFontSize"];
    // WM
    [self _setWMFont:font forKey:@"MenuTitleFont"];
    [self _setWMFont:font forKey:@"WindowTitleFont"];
    [[NSDistributedNotificationCenter defaultCenter]
        postNotificationName:WMDidChangeAppearanceSettingsNotification
                      object:@"GSWorkspaceNotification"];
  } else if ([fontKey isEqualToString:@"NSToolTipsFont"]) {  // Tool Tips
    // NSToolTipsFont, NSToolTipsFontSize=11
    [self _setStringDefault:fontName forName:@"NSToolTipsFont"];
    [self _setFloatDefault:fontSize forName:@"NSToolTipsFontSize"];
  }

  [defaults synchronize];
  [self updateFontRows];
  [[NSDistributedNotificationCenter defaultCenter]
      postNotificationName:@"NXTSystemFontPreferencesDidChangeNotification"
                    object:@"Preferences"];
}

@end  // Font
