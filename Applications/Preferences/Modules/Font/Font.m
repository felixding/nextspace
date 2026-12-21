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
#import <math.h>

#import <Foundation/NSUserDefaults.h>
#import <Foundation/NSData.h>
#import <Foundation/NSFileManager.h>
#import <Foundation/NSPathUtilities.h>
#import <Foundation/NSDistributedNotificationCenter.h>

#import <AppKit/NSImage.h>
#import <AppKit/NSEvent.h>
#import <AppKit/NSPopUpButton.h>
#import <AppKit/NSButton.h>
#import <AppKit/NSTextField.h>
#import <AppKit/NSTextView.h>
#import <AppKit/NSFont.h>
#import <AppKit/NSFontPanel.h>
#import <AppKit/NSNibLoading.h>
#import <AppKit/NSOpenPanel.h>

#import <AppKit/NSApplication.h>
#import <AppKit/NSAttributedString.h>

#import <DesktopKit/NXTWorkspace.h>
#import <SystemKit/OSESessionSettings.h>
#import <GNUstepGUI/GSPasteboardServer.h>

#import "Font.h"

@interface NXTShellSelector : NSSegmentedControl
@end
@implementation NXTShellSelector
- (BOOL)acceptsFirstMouse:(NSEvent *)event { return YES; }
- (BOOL)acceptsFirstResponder { return [self isEnabled]; }
- (void)mouseDown:(NSEvent *)event
{
  if ([self isEnabled]) [[self window] makeFirstResponder:self];
  [super mouseDown:event];
}
- (void)keyDown:(NSEvent *)event
{
  NSString *characters = [event charactersIgnoringModifiers];
  if ([self isEnabled] && [characters length] == 1) {
    unichar key = [characters characterAtIndex:0];
    NSInteger segment = [self selectedSegment];
    if (key == NSLeftArrowFunctionKey || key == NSRightArrowFunctionKey) {
      segment = key == NSLeftArrowFunctionKey ? 0 : 1;
      if ([self isEnabledForSegment:segment]) {
        [self setSelectedSegment:segment];
        [self sendAction:[self action] to:[self target]];
      }
      return;
    }
    if (key == ' ' && segment >= 0 && [self isEnabledForSegment:segment]) {
      [self sendAction:[self action] to:[self target]];
      return;
    }
  }
  [super keyDown:event];
}
@end

@interface Font (Defaults)

- (BOOL)_getBoolDefault:(NSString *)name;
- (void)_setBoolDefault:(BOOL)aBool forName:(NSString *)name;
- (NSString *)_getStringDefault:(NSString *)name;
- (void)_setStringDefault:(NSString *)string forName:(NSString *)name;
- (float)_getFloatDefault:(NSString *)name;
- (void)_setFloatDefault:(CGFloat)aFloat forName:(NSString *)name;
- (int)_getIntDefault:(NSString *)name;
- (void)_setIntDefault:(int)anInt forName:(NSString *)name;

- (void)_setWMPreference:(NSString *)value forKey:(NSString *)key;
- (void)_setWMFont:(NSFont *)font forKey:(NSString *)key;

@end

@implementation Font (Defaults)

static NSBundle *bundle = nil;
static NSUserDefaults *defaults = nil;
static NSMutableDictionary *domain = nil;
static NSPanel *fontPanel = nil;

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

- (BOOL)_getBoolDefault:(NSString *)name
{
  NSString *str = [domain objectForKey:name];

  if (!str) {
    str = [defaultValues objectForKey:name];
  }
  return [str hasPrefix:@"Y"];
}
- (void)_setBoolDefault:(BOOL)aBool forName:(NSString *)name
{
  [domain setObject:(aBool ? @"YES" : @"NO") forKey:name];
  [defaults setPersistentDomain:domain forName:NSGlobalDomain];
  [defaults synchronize];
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

- (int)_getIntDefault:(NSString *)name
{
  NSString *sNum = [domain objectForKey:name];

  if (!sNum) {
    sNum = [defaultValues objectForKey:name];
  }

  return [sNum intValue];
}
- (void)_setIntDefault:(int)anInt forName:(NSString *)name
{
  [domain setObject:[NSString stringWithFormat:@"%d", anInt] forKey:name];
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
  value = [NSMutableString
      stringWithFormat:@"%@:postscriptname=%@:pixelsize=%.0f:antialias=%@:embeddedbitmap=%@",
                       [font familyName], [font fontName], [font pointSize],
                       [enableAntiAliasingButton state] ? @"true" : @"false",
                       [enableAntiAliasingButton state] ? @"false" : @"true"];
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
  [fontCategories release];
  [shellSelection release];
  [view release];
  [NSObject cancelPreviousPerformRequestsWithTarget:self];
  [[NSDistributedNotificationCenter defaultCenter] removeObserver:self];

  // if (view) {
  //   [normalExampleString release];
  //   [boldExampleString release];
  // }

  [super dealloc];
}

- (id)init
{
  NSString *imagePath;

  self = [super init];

  defaults = [NSUserDefaults standardUserDefaults];
  domain = [[defaults persistentDomainForName:NSGlobalDomain] mutableCopy];
  if (!domain) domain = [NSMutableDictionary new];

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

  fontCategories = @{
    @"Application Font" : @"NSUserFont",
    @"Fixed Pitch Font" : @"NSUserFixedPitchFont",
    @"System Font" : @"NSFont",
    @"Bold System Font" : @"NSBoldFont",
    @"Tool Tips Font" : @"NSToolTipsFont"
  };
  [fontCategories retain];

  return self;
}

- (void)awakeFromNib
{
  if (!view) {
    view = [[window contentView] retain];
    [view removeFromSuperview];
  }
  [window release];
  window = nil;

  exampleString = NSLocalizedStringFromTableInBundle(@"Example Text", @"Localizable", bundle, @"");
  [fontExampleTextView setText:exampleString];

  [self installShellControls];
  [self updateUI];
}

- (NSView *)view
{
  if (view == nil) {
    if (![NSBundle loadNibNamed:@"Fonts" owner:self]) {
      NSLog(@"Font: Could not load nib \"Fonts\", aborting.");
      return nil;
    }
  }
  return view;
}

- (void)installShellControls
{
  NSView *fonts = view;
  NSSize size = [fonts frame].size;
  view = [[NSView alloc] initWithFrame:NSMakeRect(0,0,size.width,size.height+105)];
  [fonts setFrameOrigin:NSZeroPoint];
  [view addSubview:fonts];
  [fonts release];
  CGFloat left = 20, control = 110, top = size.height;
  PrefsLabel(view, NSMakeRect(left,top+72,82,22), @"Shell:", NSRightTextAlignment);
  shellSelector = [[[NXTShellSelector alloc] initWithFrame:NSMakeRect(control,top+70,210,26)] autorelease];
  [shellSelector setSegmentCount:2];
  [shellSelector setLabel:@"NEXTSTEP" forSegment:0];
  [shellSelector setLabel:@"Aqua" forSegment:1];
  [shellSelector setWidth:110 forSegment:0];
  [shellSelector setWidth:100 forSegment:1];
  [shellSelector setSelectedSegment:0];
  [shellSelector setEnabled:NO];
  [shellSelector setTarget:self];
  [shellSelector setAction:@selector(changeShell:)];
  [shellSelector setToolTip:@"Select the desktop shell"];
  [view addSubview:shellSelector];

  PrefsLabel(view, NSMakeRect(left,top+40,82,22), @"Theme:", NSRightTextAlignment);
  themeSelector = [[[NSPopUpButton alloc] initWithFrame:NSMakeRect(control,top+38,210,26) pullsDown:NO] autorelease];
  [themeSelector addItemsWithTitles:@[@"—", @"Tiger"]];
  [themeSelector setAutoenablesItems:NO];
  [[themeSelector itemAtIndex:0] setEnabled:NO];
  [themeSelector setEnabled:NO];
  [themeSelector setTarget:self];
  [themeSelector setAction:@selector(changeTheme:)];
  [view addSubview:themeSelector];

  shellNotice = PrefsLabel(view, NSMakeRect(control,top+4,MAX(0,size.width-control-12),30),
                           @"Tiger preview currently changes push buttons only.", NSLeftTextAlignment);
  [shellNotice setFont:[NSFont systemFontOfSize:11]];
  [[shellNotice cell] setWraps:YES];
  [shellSelector setNextKeyView:themeSelector];
  [themeSelector setNextKeyView:fontCategoryPopUp];
  [enableAntiAliasingButton setNextKeyView:shellSelector];
}

- (void)displayShellSelection:(NSDictionary *)selection error:(NSString *)error
{
  BOOL available = [[selection objectForKey:@"available"] containsObject:@"aqua"];
  BOOL aqua = [[selection objectForKey:@"mode"] isEqual:@"aqua"] &&
              [[selection objectForKey:@"theme"] isEqual:@"tiger"];
  [shellSelector setEnabled:selection != nil];
  [shellSelector setEnabled:available forSegment:1];
  [shellSelector setSelectedSegment:aqua ? 1 : 0];
  [themeSelector selectItemAtIndex:aqua ? 1 : 0];
  [themeSelector setEnabled:aqua && available];
  NSString *notice = error ?: [selection objectForKey:@"error"];
  if (!notice && !selection) notice = @"The desktop appearance service is unavailable.";
  if (!notice && !available) notice = @"The Tiger theme is unavailable in this session.";
  [shellNotice setStringValue:notice ?: @"Tiger preview currently changes push buttons only."];
}

- (void)applyShellSelection:(NSDictionary *)selection error:(NSString *)error
{
  id available = [selection objectForKey:@"available"];
  id mode = [selection objectForKey:@"mode"];
  BOOL valid = [available isKindOfClass:[NSArray class]] && [available containsObject:@"nextstep"] &&
    ([mode isEqual:@"nextstep"] || ([mode isEqual:@"aqua"] && [[selection objectForKey:@"theme"] isEqual:@"tiger"]));
  if (!valid) {
    // Retain the last acknowledged choice while the service is unavailable.
    [self displayShellSelection:shellSelection error:error ?: @"The desktop appearance service is unavailable."];
    [shellSelector setEnabled:NO];
    [themeSelector setEnabled:NO];
    return;
  }
  if (selection != shellSelection) {
    [shellSelection release];
    shellSelection = [selection copy];
  }
  [self displayShellSelection:shellSelection error:error];
}

- (void)refreshShellSelection
{
  [self applyShellSelection:OSERequestSessionSettings(@{@"action":@"shell-mode"}) error:nil];
}

- (void)shellModeChanged:(NSNotification *)notification
{
  if (!paneOpen) return;
  [NSObject cancelPreviousPerformRequestsWithTarget:self selector:@selector(refreshShellSelection) object:nil];
  [self performSelector:@selector(refreshShellSelection) withObject:nil afterDelay:0];
}

- (void)setPaneWindow:(NSWindow *)paneWindow
{
  BOOL opening = paneWindow != nil;
  if (opening != paneOpen) {
    paneOpen = opening;
    NSDistributedNotificationCenter *center = [NSDistributedNotificationCenter defaultCenter];
    if (opening) [center addObserver:self selector:@selector(shellModeChanged:)
      name:@"NXTShellModeDidChange" object:GSSessionServiceName(@"Workspace")];
    else {
      [center removeObserver:self name:@"NXTShellModeDidChange" object:GSSessionServiceName(@"Workspace")];
      [NSObject cancelPreviousPerformRequestsWithTarget:self selector:@selector(refreshShellSelection) object:nil];
    }
  }
  if (opening) [self refreshShellSelection];
}

- (void)selectAqua:(BOOL)aqua
{
  NSDictionary *request = aqua ? @{@"action":@"shell-mode", @"mode":@"aqua", @"theme":@"tiger"}
                                : @{@"action":@"shell-mode", @"mode":@"nextstep"};
  [shellSelector setEnabled:NO];
  [themeSelector setEnabled:NO];
  NSDictionary *selection = OSERequestSessionSettings(request);
  if (selection) [self applyShellSelection:selection error:nil];
  else {
    selection = OSERequestSessionSettings(@{@"action":@"shell-mode"});
    [self applyShellSelection:selection error:@"The appearance request timed out. Check the current selection."];
  }
}

- (void)changeShell:(id)sender { [self selectAqua:[sender selectedSegment] == 1]; }
- (void)changeTheme:(id)sender { if ([sender indexOfSelectedItem] == 1) [self selectAqua:YES]; }

- (NSArray *)searchTargets
{
  return @[
    @{@"id":@"shell", @"title":@"Shell", @"aliases":@[@"NEXTSTEP", @"Aqua", @"desktop appearance"]},
    @{@"id":@"theme", @"title":@"Theme", @"aliases":@[@"Tiger", @"Aqua"]}
  ];
}

- (NSView *)revealSearchTarget:(NSString *)target
{
  if ([target isEqual:@"shell"]) return shellSelector;
  if ([target isEqual:@"theme"]) return [themeSelector isEnabled] ? (NSView *)themeSelector : shellSelector;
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

- (void)updateUI
{
  NSString *fontKey;
  NSString *fontSizeKey;
  NSFont *font;

  fontKey = [fontCategories objectForKey:[fontCategoryPopUp titleOfSelectedItem]];
  if (!fontKey) {  // no selected item, bail out
    [fontNameTextField setStringValue:@"Unable to determine font type."];
    [fontExampleTextView setFont:[NSFont systemFontOfSize:12.0]];
    [view setNeedsDisplay:YES];
    return;
  }

  fontSizeKey = [NSString stringWithFormat:@"%@Size", fontKey];
  font = [NSFont fontWithName:[self _getStringDefault:fontKey]
                         size:[self _getFloatDefault:fontSizeKey]];
  //
  [fontNameTextField setFont:font];
  [fontNameTextField setStringValue:[NSString stringWithFormat:@"%@ %g point", [font displayName],
                                                               [font pointSize]]];
  //
  [fontExampleTextView setFont:font];
  //
  [enableAntiAliasingButton setIntValue:[self _getBoolDefault:@"GSFontAntiAlias"]];
  [view setNeedsDisplay:YES];
}

- (void)updateFontPanel
{
  NSString *fontKey;
  NSString *fontSizeKey;
  NSFont *font;
  NSFontManager *fontManager;

  fontKey = [fontCategories objectForKey:[fontCategoryPopUp titleOfSelectedItem]];
  fontSizeKey = [NSString stringWithFormat:@"%@Size", fontKey];

  font = [NSFont fontWithName:[self _getStringDefault:fontKey]
                         size:[self _getFloatDefault:fontSizeKey]];

  fontManager = [NSFontManager sharedFontManager];
  [fontManager setSelectedFont:font isMultiple:NO];
  if (!fontPanel) {
    fontPanel = [fontManager fontPanel:YES];
    [fontPanel setDelegate:self];
  }
}

- (IBAction)fontCategoryChanged:(id)sender
{
  [self updateUI];
  [self updateFontPanel];
}

- (IBAction)setFont:(id)sender
{
  [self updateFontPanel];
  [fontPanel makeKeyAndOrderFront:self];
}

- (IBAction)enableAntiAliasingChanged:(id)sender
{
  NSFont *font;
  NSString *fontName;
  CGFloat fontSize;

  // GS
  [self _setBoolDefault:[sender intValue] forName:@"GSFontAntiAlias"];

  // WM
  // [self setWMPreference:([sender intValue] ? @"YES" : @"NO") forKey:@"UseAntialiasedText"];

  fontName = [self _getStringDefault:@"NSBoldFont"];
  fontSize = [self _getFloatDefault:@"NSBoldFontSize"];
  font = [NSFont fontWithName:fontName size:fontSize];
  if (!font) font = [NSFont boldSystemFontOfSize:fontSize];
  [self _setWMFont:font forKey:@"MenuTitleFont"];
  [self _setWMFont:font forKey:@"WindowTitleFont"];

  fontName = [self _getStringDefault:@"NSFont"];
  fontSize = [self _getFloatDefault:@"NSFontSize"];
  font = [NSFont fontWithName:fontName size:fontSize];
  if (!font) font = [NSFont systemFontOfSize:fontSize];
  fontName = [font fontName];
  [self _setWMFont:font forKey:@"MenuTextFont"];
  [self _setWMFont:[NSFont fontWithName:fontName size:fontSize - 3.0] forKey:@"IconTitleFont"];
  [self _setWMFont:[NSFont fontWithName:fontName size:fontSize * 2.0] forKey:@"LargeDisplayFont"];

  [[NSDistributedNotificationCenter defaultCenter]
      postNotificationName:WMDidChangeAppearanceSettingsNotification
                    object:@"GSWorkspaceNotification"];

  [self updateUI];
}

// --- Class methods

- (void)changeFont:(id)sender
{
  NSString *fontName, *fontKey;
  CGFloat fontSize;
  NSFontManager *fontManager = [NSFontManager sharedFontManager];
  NSFont *font;

  font = [fontManager convertFont:[fontExampleTextView font]];
  fontName = [font fontName];
  fontSize = [font pointSize];
  fontKey = [fontCategories objectForKey:[fontCategoryPopUp titleOfSelectedItem]];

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
  [self updateUI];
  [[NSDistributedNotificationCenter defaultCenter]
      postNotificationName:@"NXTSystemFontPreferencesDidChangeNotification"
                    object:@"Preferences"];
}

@end  // Font
