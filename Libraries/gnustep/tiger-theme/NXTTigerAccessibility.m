/* Export the ordinary stock AppKit buttons on the desktop accessibility bus.
 * Their attributes, Press and Show Menu still use the native control API.
 * GPL-2.0-or-later. */
#import <AppKit/AppKit.h>
#import "NXTTigerTextAccessibility.h"
#import "NXTTigerAccessibility.h"
#include <gio/gio.h>
#include <atspi/atspi-constants.h>
#include <math.h>

@interface NSButton (NXTAccessibleButton)
- (BOOL)isAccessibilityElement;
- (NSString *)accessibilityRole;
- (BOOL)isAccessibilityFocused;
- (NSArray *)accessibilityActionNames;
- (BOOL)accessibilityPerformPress;
- (BOOL)accessibilityPerformShowMenu;
@end

@interface NSSlider (NXTRangeAccessibility)
- (NSString *)accessibilityLabel;
- (BOOL)accessibilityPerformIncrement;
- (BOOL)accessibilityPerformDecrement;
- (void)accessibilitySetValue:(id)value forAttribute:(NSString *)attribute;
@end

@interface NSLevelIndicator (NXTTigerLevelAccessibility)
- (BOOL)nxsThemedLevel;
- (BOOL)nxsAccessibilitySetLevelValue:(double)value;
- (NSString *)accessibilityLabel;
- (BOOL)accessibilityPerformIncrement;
- (BOOL)accessibilityPerformDecrement;
@end

@interface NSMatrix (NXTRadioAccessibility)
- (BOOL)_nxsRadioMatrix;
@end

/* An NSMatrix owns its cells; expose each stock radio cell through the same
 * native action, state and component API used by a standalone button. */
@interface NXTAccessibleRadioCell : NSObject {
  NSMatrix *matrix;
  NSButtonCell *cell;
}
- (id)initWithMatrix:(NSMatrix *)owner cell:(NSButtonCell *)button;
- (BOOL)isAccessibilityFocused;
- (BOOL)accessibilityPerformPress;
- (BOOL)grabFocus;
- (NSRect)screenRect:(BOOL)screen;
@end
@implementation NXTAccessibleRadioCell
- (id)initWithMatrix:(NSMatrix *)owner cell:(NSButtonCell *)button {
  if((self=[super init])){matrix=[owner retain];cell=[button retain];}return self;
}
- (void)dealloc {[matrix release];[cell release];[super dealloc];}
- (NSString *)title {return [cell title];}
- (NSString *)accessibilityRole {return NSAccessibilityRadioButtonRole;}
- (NSArray *)accessibilityActionNames {return @[NSAccessibilityPressAction];}
- (BOOL)isEnabled {return [cell isEnabled];}
- (NSInteger)state {return [cell state];}
- (NSWindow *)window {return [matrix window];}
- (BOOL)isHiddenOrHasHiddenAncestor {return [matrix isHiddenOrHasHiddenAncestor];}
- (BOOL)isAccessibilityFocused {return [[matrix window] firstResponder]==matrix&&[matrix keyCell]==cell;}
- (BOOL)accessibilityPerformPress {
  NSInteger row,column;
  if(![cell isEnabled]||![matrix getRow:&row column:&column ofCell:cell])return NO;
  [matrix selectCellAtRow:row column:column];[matrix sendAction];return YES;
}
- (BOOL)grabFocus {
  if(![cell isEnabled]||![[matrix window] makeFirstResponder:matrix])return NO;
  [matrix setKeyCell:cell];return [matrix keyCell]==cell;
}
- (NSRect)screenRect:(BOOL)screen {
  NSInteger row,column;
  if(![matrix getRow:&row column:&column ofCell:cell])return NSZeroRect;
  NSRect rect=[matrix convertRect:[matrix cellFrameAtRow:row column:column] toView:nil];
  return screen?[[matrix window] convertRectToScreen:rect]:rect;
}
@end

@interface NSSegmentedControl (NXTSegmentAccessibility)
- (BOOL)nxsThemedSegments;
- (NSRect)nxsSegmentRect:(NSInteger)index;
- (NSInteger)nxsKeySegment;
- (BOOL)nxsFocusSegment:(NSInteger)index;
- (BOOL)nxsActivateSegment:(NSInteger)index;
@end

@interface NXTAccessibleSegmentCell : NSObject {
  NSSegmentedControl *control;
  NSInteger index;
}
- (id)initWithControl:(NSSegmentedControl *)owner index:(NSInteger)segment;
- (BOOL)grabFocus;
- (NSRect)screenRect:(BOOL)screen;
@end
@implementation NXTAccessibleSegmentCell
- (id)initWithControl:(NSSegmentedControl *)owner index:(NSInteger)segment
{
  if((self=[super init])){control=[owner retain];index=segment;}return self;
}
- (void)dealloc {[control release];[super dealloc];}
- (NSString *)title
{
  NSString *label=[control labelForSegment:index];return label.length?label:[NSString stringWithFormat:@"Segment %ld",(long)index+1];
}
- (NSString *)accessibilityRole
{
  NSSegmentSwitchTracking mode=[(NSSegmentedCell *)[control cell] trackingMode];
  return mode==NSSegmentSwitchTrackingSelectAny?NSAccessibilityCheckBoxRole:
    mode==NSSegmentSwitchTrackingMomentary?NSAccessibilityButtonRole:NSAccessibilityRadioButtonRole;
}
- (NSArray *)accessibilityActionNames
{
  return [control menuForSegment:index]?@[NSAccessibilityPressAction,NSAccessibilityShowMenuAction]:@[NSAccessibilityPressAction];
}
- (BOOL)isEnabled {return [control isEnabled]&&[control isEnabledForSegment:index];}
- (NSInteger)state {return [control isSelectedForSegment:index]?NSOnState:NSOffState;}
- (NSWindow *)window {return [control window];}
- (BOOL)isHiddenOrHasHiddenAncestor {return [control isHiddenOrHasHiddenAncestor];}
- (BOOL)isAccessibilityFocused
{
  return [[control window] isKeyWindow]&&[[control window] firstResponder]==control&&[control nxsKeySegment]==index;
}
- (void)openMenu:(id)unused {[control nxsActivateSegment:index];}
- (BOOL)accessibilityPerformPress
{
  if(![self isEnabled])return NO;
  if([control menuForSegment:index]){
    [self performSelector:@selector(openMenu:) withObject:nil afterDelay:0];return YES;
  }
  return [control nxsActivateSegment:index];
}
- (BOOL)accessibilityPerformShowMenu
{
  return [control menuForSegment:index]&&[self accessibilityPerformPress];
}
- (BOOL)grabFocus {return [control nxsFocusSegment:index];}
- (NSRect)screenRect:(BOOL)screen
{
  NSRect rect=[control convertRect:[control nxsSegmentRect:index] toView:nil];
  return screen?[[control window] convertRectToScreen:rect]:rect;
}
@end

static BOOL accessibleSegmentGroup(id object)
{
  return [object isKindOfClass:[NSSegmentedControl class]]&&[object nxsThemedSegments];
}

static BOOL accessibleLevel(id object)
{
  return [object isKindOfClass:[NSLevelIndicator class]]&&[object nxsThemedLevel];
}

static BOOL accessibleSlider(id object)
{
  return accessibleLevel(object)||([object isKindOfClass:[NSSlider class]]&&[object isAccessibilityElement]);
}

@interface NSScroller (NXTTigerScrollerAccessibility)
- (BOOL)nxsThemedScroller;
- (BOOL)nxsAccessibilitySetValue:(double)value;
- (BOOL)nxsAccessibilityLine:(BOOL)increment;
@end

static BOOL accessibleScroller(id object)
{
  return [object isKindOfClass:[NSScroller class]]&&[object respondsToSelector:@selector(nxsThemedScroller)]&&[object nxsThemedScroller];
}

@interface NSStepper (NXTTigerStepperAccessibility)
- (BOOL)nxsThemedStepper;
- (BOOL)nxsAccessibilityStep:(BOOL)increment;
- (BOOL)nxsAccessibilitySetValue:(double)value;
- (NSRect)nxsStepperPart:(BOOL)increment;
@end

@interface NXTAccessibleStepperArrow : NSObject {
  NSStepper *control;
  BOOL increment;
}
- (id)initWithControl:(NSStepper *)owner increment:(BOOL)direction;
- (BOOL)grabFocus;
- (NSRect)screenRect:(BOOL)screen;
@end
@implementation NXTAccessibleStepperArrow
- (id)initWithControl:(NSStepper *)owner increment:(BOOL)direction
{
  if((self=[super init])){control=[owner retain];increment=direction;}return self;
}
- (void)dealloc {[control release];[super dealloc];}
- (NSString *)title {return increment?@"Increment":@"Decrement";}
- (NSString *)accessibilityRole {return NSAccessibilityButtonRole;}
- (NSArray *)accessibilityActionNames {return @[NSAccessibilityPressAction];}
- (BOOL)isEnabled {return [control isEnabled];}
- (NSWindow *)window {return [control window];}
- (BOOL)isHiddenOrHasHiddenAncestor {return [control isHiddenOrHasHiddenAncestor];}
- (BOOL)isAccessibilityFocused {return NO;}
- (BOOL)accessibilityPerformPress {return [control nxsAccessibilityStep:increment];}
- (BOOL)grabFocus {return NO;}
- (NSRect)screenRect:(BOOL)screen
{
  NSRect rect=[control convertRect:[control nxsStepperPart:increment] toView:nil];
  return screen?[[control window] convertRectToScreen:rect]:rect;
}
@end

static BOOL accessibleStepper(id object)
{
  return [object isKindOfClass:[NSStepper class]]&&[object respondsToSelector:@selector(nxsThemedStepper)]&&[object nxsThemedStepper];
}

static BOOL accessibleStepperArrow(id object)
{
  return [object isKindOfClass:[NXTAccessibleStepperArrow class]];
}

@interface NSProgressIndicator (NXTTigerProgressAccessibility)
- (BOOL)nxsThemedProgress;
- (BOOL)nxsProgressRunning;
- (id)accessibilityValue;
@end

static BOOL accessibleProgress(id object)
{
  return [object isKindOfClass:[NSProgressIndicator class]]&&
    [object respondsToSelector:@selector(nxsThemedProgress)]&&[object nxsThemedProgress];
}

@interface NSDatePicker (NXTTigerDatePickerAccessibility)
- (BOOL)nxsThemedDatePicker;
- (NSString *)accessibilityLabel;
- (BOOL)nxsAccessibilitySetDateValue:(NSDate *)date;
- (NSArray *)accessibilityActionNames;
- (BOOL)accessibilityPerformShowMenu;
@end

static BOOL accessibleDatePicker(id object)
{
  return [object isKindOfClass:[NSDatePicker class]]&&[object respondsToSelector:@selector(nxsThemedDatePicker)]&&[object nxsThemedDatePicker];
}

static double accessibleCurrentValue(id object)
{
  if(accessibleDatePicker(object)){
    NSDate *date=[object dateValue];return date?[date timeIntervalSince1970]:NAN;
  }
  if(accessibleProgress(object)){
    NSNumber *value=[object accessibilityValue];
    return value?[value doubleValue]:NAN;
  }
  if(accessibleScroller(object))return [object floatValue];
  return [object doubleValue];
}

static BOOL nativeAccessibilityFocused(id object)
{
  return [object respondsToSelector:@selector(isAccessibilityFocused)]&&[object isAccessibilityFocused];
}

static BOOL accessibleValueControl(id object)
{
  return accessibleSlider(object)||accessibleScroller(object)||accessibleStepper(object)||accessibleProgress(object)||accessibleDatePicker(object);
}

@interface NSSearchField (NXTTigerSearchAccessibility)
- (BOOL)nxsThemedSearchField;
- (NSArray *)accessibilityChildren;
@end
@interface NSObject (NXTTigerSearchAccessibilityButton)
- (BOOL)nxsSearchFieldButton;
- (BOOL)clearsSearch;
@end

static BOOL accessibleSearchField(id object)
{
  return [object isKindOfClass:[NSSearchField class]]&&[object respondsToSelector:@selector(nxsThemedSearchField)]&&
    [object nxsThemedSearchField];
}
static BOOL accessibleSearchButton(id object)
{
  return [object respondsToSelector:@selector(nxsSearchFieldButton)]&&[object nxsSearchFieldButton];
}

@interface NSComboBox (NXTTigerComboAccessibility)
- (BOOL)nxsThemedComboBox;
- (BOOL)nxsComboExpanded;
- (NSArray *)accessibilityChildren;
@end
@interface NSObject (NXTComboPart)
- (BOOL)nxsComboPart;
- (NSInteger)itemRow;
- (NSArray *)accessibilityChildren;
- (BOOL)isSelected;
@end

static BOOL accessibleCombo(id object)
{
  return [object isKindOfClass:[NSComboBox class]]&&[object respondsToSelector:@selector(nxsThemedComboBox)]&&[object nxsThemedComboBox];
}

static BOOL accessibleComboPart(id object)
{
  return [object respondsToSelector:@selector(nxsComboPart)]&&[object nxsComboPart];
}

@interface NSColorWell (NXTTigerColorWellAccessibility)
- (BOOL)nxsThemedColorWell;
- (NSString *)accessibilityLabel;
- (id)accessibilityValue;
@end

static BOOL accessibleColorWell(id object)
{
  return [object isKindOfClass:[NSColorWell class]]&&[object respondsToSelector:@selector(nxsThemedColorWell)]&&[object nxsThemedColorWell];
}

@interface NSImageView (NXTTigerImageWellAccessibility)
- (BOOL)nxsThemedImageWell;
- (NSString *)accessibilityLabel;
- (NSArray *)accessibilityActionNames;
- (BOOL)accessibilityPerformShowMenu;
@end

static BOOL accessibleImageWell(id object)
{
  return [object isKindOfClass:[NSImageView class]]&&[object respondsToSelector:@selector(nxsThemedImageWell)]&&[object nxsThemedImageWell];
}

static BOOL accessibleSecureField(id object)
{
  return NXTTigerSecureCell(object)!=nil || [object isKindOfClass:[NSSecureTextField class]];
}

@interface NSButton (NXTTigerDisclosureAccessibility)
- (BOOL)_nxsDisclosureButton;
- (BOOL)nxsDisclosureExpanded;
@end
@interface NSOutlineView (NXTTigerOutlineAccessibility)
- (BOOL)nxsThemedOutlineDisclosure;
- (NSArray *)accessibilityRows;
@end
@interface NSObject (NXTTigerOutlineAccessibleRow)
- (id)nxsOutlineItem;
- (BOOL)nxsOutlineExpandable;
- (BOOL)nxsOutlineExpanded;
- (BOOL)nxsSetOutlineExpanded:(BOOL)value;
- (NSNumber *)accessibilityDisclosureLevelAttribute;
- (id)accessibilityDisclosedByRowAttribute;
- (NSArray *)accessibilityDisclosedRowsAttribute;
- (BOOL)grabFocus;
- (NSRect)screenRect:(BOOL)screen;
- (BOOL)isSelected;
@end

static BOOL accessibleDisclosure(id object)
{
  return [object isKindOfClass:[NSButton class]]&&[object respondsToSelector:@selector(_nxsDisclosureButton)]&&
    [object _nxsDisclosureButton];
}
static BOOL accessibleOutline(id object)
{
  return [object isKindOfClass:[NSOutlineView class]]&&[object respondsToSelector:@selector(nxsThemedOutlineDisclosure)]&&
    [object nxsThemedOutlineDisclosure];
}
static BOOL accessibleOutlineRow(id object)
{
  return [object respondsToSelector:@selector(nxsOutlineItem)]&&[object nxsOutlineItem]!=nil;
}

@interface NSTabView (NXTPaneAccessibility)
- (BOOL)nxsThemedPane;
- (BOOL)nxsFocusPaneItem:(NSTabViewItem *)item;
- (BOOL)nxsSelectPaneFromUser:(NSTabViewItem *)item;
@end
@interface NSTabViewItem (NXTPaneAccessibility)
- (BOOL)isAccessibilityEnabled;
- (BOOL)isAccessibilitySelected;
- (BOOL)isAccessibilityFocused;
- (BOOL)accessibilityPerformPress;
- (NSArray *)accessibilityActionNames;
- (NSString *)accessibilityRole;
- (NSRect)nxsAccessibilityRectInScreen:(BOOL)screen;
@end

@interface NXTAccessiblePaneItem : NSObject {
  NSTabView *pane;
  NSTabViewItem *item;
}
- (id)initWithPane:(NSTabView *)owner item:(NSTabViewItem *)tab;
- (BOOL)isSelected;
- (BOOL)isAccessibilityFocused;
@end
@implementation NXTAccessiblePaneItem
- (id)initWithPane:(NSTabView *)owner item:(NSTabViewItem *)tab
{
  if((self=[super init])){pane=[owner retain];item=[tab retain];}
  return self;
}
- (void)dealloc {[item release];[pane release];[super dealloc];}
- (NSString *)title {return [item label]?:@"";}
- (NSString *)accessibilityRole {return [item accessibilityRole];}
- (NSArray *)accessibilityActionNames {return [item accessibilityActionNames];}
- (BOOL)isEnabled {return [item tabView]==pane&&[item isAccessibilityEnabled];}
- (BOOL)isSelected {return [item isAccessibilitySelected]&&[item tabView]==pane;}
- (BOOL)isAccessibilityFocused {return [item isAccessibilityFocused]&&[item tabView]==pane;}
- (BOOL)isHiddenOrHasHiddenAncestor
{
  return [item tabView]!=pane||[pane isHiddenOrHasHiddenAncestor]||NSIsEmptyRect([item nxsAccessibilityRectInScreen:NO]);
}
- (NSWindow *)window {return [pane window];}
- (NSRect)screenRect:(BOOL)screen {return [item nxsAccessibilityRectInScreen:screen];}
- (BOOL)grabFocus {return [pane nxsFocusPaneItem:item];}
- (BOOL)accessibilityPerformPress {return [self isEnabled]&&[item accessibilityPerformPress];}
@end

static BOOL accessiblePaneGroup(id object)
{
  return [object isKindOfClass:[NSTabView class]]&&[object respondsToSelector:@selector(nxsThemedPane)]&&
    [object nxsThemedPane]&&[object tabViewType]<=NSRightTabsBezelBorder;
}
static BOOL accessiblePaneItem(id object)
{
  return [object isKindOfClass:[NXTAccessiblePaneItem class]];
}

static BOOL accessibleChoice(id object)
{
  return accessiblePaneGroup(object)||accessiblePaneItem(object)||accessibleImageWell(object)||accessibleColorWell(object)||accessibleOutline(object)||accessibleOutlineRow(object)||accessibleCombo(object)||accessibleComboPart(object)||[object isKindOfClass:[NSButton class]]||[object isKindOfClass:[NXTAccessibleRadioCell class]]||accessibleValueControl(object)||accessibleSegmentGroup(object)||[object isKindOfClass:[NXTAccessibleSegmentCell class]]||accessibleStepperArrow(object)||accessibleSearchButton(object);
}
static BOOL accessibleRadioMatrix(NSView *view)
{
  return [view isKindOfClass:[NSMatrix class]]&&[view respondsToSelector:@selector(_nxsRadioMatrix)]&&[(NSMatrix *)view _nxsRadioMatrix];
}

static NSString *const rootPath=@"/org/a11y/atspi/accessible/root";
static NSString *const nullPath=@"/org/a11y/atspi/null";
static const char *cachePath="/org/a11y/atspi/cache";
static const char *cacheInterface="org.a11y.atspi.Cache";
#define CACHE_ITEM "(so)(so)(so)iiassusau"
static const char *accessibleInterface="org.a11y.atspi.Accessible";
static const char *actionInterface="org.a11y.atspi.Action";
static const char *applicationInterface="org.a11y.atspi.Application";
static const char *componentInterface="org.a11y.atspi.Component";
static const char *selectionInterface="org.a11y.atspi.Selection";
static const char *imageInterface="org.a11y.atspi.Image";
static const char *valueInterface="org.a11y.atspi.Value";
static const char *textInterface="org.a11y.atspi.Text";
static const char *editableTextInterface="org.a11y.atspi.EditableText";

#define NXT_VALUE_PROPERTIES(access) \
  "<property name='MinimumValue' type='d' access='read'/>" \
  "<property name='MaximumValue' type='d' access='read'/>" \
  "<property name='MinimumIncrement' type='d' access='read'/>" \
  "<property name='CurrentValue' type='d' access='" access "'/>" \
  "<property name='Text' type='s' access='read'/>"

static const char readOnlyValueXML[]=
  "<node><interface name='org.a11y.atspi.Value'>"
  NXT_VALUE_PROPERTIES("read")
  "</interface></node>";

static const char xml[]=
"<node>"
"<interface name='org.a11y.atspi.Accessible'>"
"<property name='Name' type='s' access='read'/><property name='Description' type='s' access='read'/>"
"<property name='Parent' type='(so)' access='read'/><property name='ChildCount' type='i' access='read'/>"
"<property name='Locale' type='s' access='read'/><property name='AccessibleId' type='s' access='read'/>"
"<method name='GetChildren'><arg type='a(so)' direction='out'/></method>"
"<method name='GetChildAtIndex'><arg type='i' direction='in'/><arg type='(so)' direction='out'/></method>"
"<method name='GetIndexInParent'><arg type='i' direction='out'/></method>"
"<method name='GetRole'><arg type='u' direction='out'/></method>"
"<method name='GetRoleName'><arg type='s' direction='out'/></method>"
"<method name='GetLocalizedRoleName'><arg type='s' direction='out'/></method>"
"<method name='GetState'><arg type='au' direction='out'/></method>"
"<method name='GetInterfaces'><arg type='as' direction='out'/></method>"
"<method name='GetApplication'><arg type='(so)' direction='out'/></method>"
"<method name='GetAttributes'><arg type='a{ss}' direction='out'/></method>"
"<method name='GetRelationSet'><arg type='a(ua(so))' direction='out'/></method>"
"</interface>"
"<interface name='org.a11y.atspi.Action'>"
"<property name='NActions' type='i' access='read'/>"
"<method name='GetActions'><arg type='a(sss)' direction='out'/></method>"
"<method name='GetName'><arg type='i' direction='in'/><arg type='s' direction='out'/></method>"
"<method name='GetDescription'><arg type='i' direction='in'/><arg type='s' direction='out'/></method>"
"<method name='GetLocalizedName'><arg type='i' direction='in'/><arg type='s' direction='out'/></method>"
"<method name='GetKeyBinding'><arg type='i' direction='in'/><arg type='s' direction='out'/></method>"
"<method name='DoAction'><arg type='i' direction='in'/><arg type='b' direction='out'/></method>"
"</interface>"
"<interface name='org.a11y.atspi.Application'>"
"<property name='ToolkitName' type='s' access='read'/><property name='Version' type='s' access='read'/>"
"<property name='AtspiVersion' type='s' access='read'/><property name='Id' type='i' access='readwrite'/>"
"<method name='GetApplicationBusAddress'><arg type='s' direction='out'/></method>"
"</interface>"
"<interface name='org.a11y.atspi.Image'>"
"<property name='ImageDescription' type='s' access='read'/>"
"<property name='ImageLocale' type='s' access='read'/>"
"<method name='GetImageExtents'><arg type='u' direction='in'/><arg type='(iiii)' direction='out'/></method>"
"<method name='GetImagePosition'><arg type='u' direction='in'/><arg type='i' direction='out'/><arg type='i' direction='out'/></method>"
"<method name='GetImageSize'><arg type='i' direction='out'/><arg type='i' direction='out'/></method>"
"</interface>"
"<interface name='org.a11y.atspi.Component'>"
"<method name='GetExtents'><arg type='u' direction='in'/><arg type='(iiii)' direction='out'/></method>"
"<method name='GrabFocus'><arg type='b' direction='out'/></method>"
"</interface>"
"<interface name='org.a11y.atspi.Selection'>"
"<property name='NSelectedChildren' type='i' access='read'/>"
"<method name='GetSelectedChild'><arg type='i' direction='in'/><arg type='(so)' direction='out'/></method>"
"<method name='SelectChild'><arg type='i' direction='in'/><arg type='b' direction='out'/></method>"
"<method name='IsChildSelected'><arg type='i' direction='in'/><arg type='b' direction='out'/></method>"
"<method name='DeselectSelectedChild'><arg type='i' direction='in'/><arg type='b' direction='out'/></method>"
"<method name='DeselectChild'><arg type='i' direction='in'/><arg type='b' direction='out'/></method>"
"<method name='SelectAll'><arg type='b' direction='out'/></method>"
"<method name='ClearSelection'><arg type='b' direction='out'/></method>"
"</interface>"
"<interface name='org.a11y.atspi.Value'>"
NXT_VALUE_PROPERTIES("readwrite")
"</interface>"
"<interface name='org.a11y.atspi.Text'>"
"<property name='CharacterCount' type='i' access='read'/><property name='CaretOffset' type='i' access='read'/>"
"<method name='GetText'><arg type='i' direction='in'/><arg type='i' direction='in'/><arg type='s' direction='out'/></method>"
"<method name='GetCharacterAtOffset'><arg type='i' direction='in'/><arg type='i' direction='out'/></method>"
"<method name='GetStringAtOffset'><arg type='i' direction='in'/><arg type='u' direction='in'/><arg type='s' direction='out'/><arg type='i' direction='out'/><arg type='i' direction='out'/></method>"
"<method name='SetCaretOffset'><arg type='i' direction='in'/><arg type='b' direction='out'/></method>"
"<method name='GetNSelections'><arg type='i' direction='out'/></method>"
"<method name='GetSelection'><arg type='i' direction='in'/><arg type='i' direction='out'/><arg type='i' direction='out'/></method>"
"<method name='AddSelection'><arg type='i' direction='in'/><arg type='i' direction='in'/><arg type='b' direction='out'/></method>"
"<method name='SetSelection'><arg type='i' direction='in'/><arg type='i' direction='in'/><arg type='i' direction='in'/><arg type='b' direction='out'/></method>"
"<method name='RemoveSelection'><arg type='i' direction='in'/><arg type='b' direction='out'/></method>"
"<method name='GetCharacterExtents'><arg type='i' direction='in'/><arg type='u' direction='in'/><arg type='i' direction='out'/><arg type='i' direction='out'/><arg type='i' direction='out'/><arg type='i' direction='out'/></method>"
"<method name='GetRangeExtents'><arg type='i' direction='in'/><arg type='i' direction='in'/><arg type='u' direction='in'/><arg type='i' direction='out'/><arg type='i' direction='out'/><arg type='i' direction='out'/><arg type='i' direction='out'/></method>"
"<method name='GetOffsetAtPoint'><arg type='i' direction='in'/><arg type='i' direction='in'/><arg type='u' direction='in'/><arg type='i' direction='out'/></method>"
"</interface>"
"<interface name='org.a11y.atspi.EditableText'>"
"<method name='SetTextContents'><arg type='s' direction='in'/><arg type='b' direction='out'/></method>"
"<method name='InsertText'><arg type='i' direction='in'/><arg type='s' direction='in'/><arg type='i' direction='in'/><arg type='b' direction='out'/></method>"
"<method name='DeleteText'><arg type='i' direction='in'/><arg type='i' direction='in'/><arg type='b' direction='out'/></method>"
"<method name='CopyText'><arg type='i' direction='in'/><arg type='i' direction='in'/></method>"
"<method name='CutText'><arg type='i' direction='in'/><arg type='i' direction='in'/><arg type='b' direction='out'/></method>"
"<method name='PasteText'><arg type='i' direction='in'/><arg type='b' direction='out'/></method>"
"</interface>"
"<interface name='org.a11y.atspi.Cache'>"
"<method name='GetItems'><arg type='a(" CACHE_ITEM ")' direction='out'/></method>"
"<signal name='AddAccessible'><arg type='(" CACHE_ITEM ")'/></signal>"
"<signal name='RemoveAccessible'><arg type='(so)'/></signal>"
"</interface>"
"</node>";

@class NXTTigerAccessibility;
@interface NXTAccessibleNode : NSObject {
@public
  NXTTigerAccessibility *bridge;
  id object;
  NSString *path, *parent;
  NSMutableArray *children;
  guint registrations[8];
  BOOL paneSelectedKnown,paneSelected;
  uintptr_t paneSelectionIdentity;
  BOOL focused;
  BOOL showing;
  BOOL cached;
  BOOL valueKnown,expanded,lastExpandable,lastSelected;
  NSInteger comboSelection;
  BOOL enabledKnown, lastEnabled;
  NSString *lastEntryText;
  NSString *lastImageName;
  double lastValue;
  NSString *lastColorValue;
}
- (NSUInteger)role;
- (NSString *)name;
- (NSArray *)actions;
@end

@implementation NXTAccessibleNode
- (void)dealloc { [object release];[path release];[parent release];[children release];[lastColorValue release];[lastEntryText release];[lastImageName release];[super dealloc]; }
- (NSUInteger)role {
  if(accessiblePaneGroup(object))return ATSPI_ROLE_PAGE_TAB_LIST;
  if(accessiblePaneItem(object))return ATSPI_ROLE_PAGE_TAB;
  if(accessibleSecureField(object))return ATSPI_ROLE_PASSWORD_TEXT;
  if(accessibleImageWell(object))return ATSPI_ROLE_IMAGE;
  if(accessibleColorWell(object))return ATSPI_ROLE_COLOR_CHOOSER;
  if(accessibleOutline(object))return ATSPI_ROLE_TREE_TABLE;
  if(accessibleOutlineRow(object))return ATSPI_ROLE_TREE_ITEM;
  if(accessibleCombo(object))return ATSPI_ROLE_COMBO_BOX;
  if(accessibleComboPart(object)){
    NSInteger row=[object itemRow];return row==-1?ATSPI_ROLE_PUSH_BUTTON:row==-2?ATSPI_ROLE_LIST:ATSPI_ROLE_LIST_ITEM;
  }
  if(NXTTigerAccessibleText(object))return [object isKindOfClass:[NSTextField class]]?ATSPI_ROLE_ENTRY:ATSPI_ROLE_TEXT;
  if(accessibleSlider(object))return ATSPI_ROLE_SLIDER;
  if(accessibleScroller(object))return ATSPI_ROLE_SCROLL_BAR;
  if(accessibleStepper(object))return ATSPI_ROLE_SPIN_BUTTON;
  if(accessibleDatePicker(object))return ATSPI_ROLE_DATE_EDITOR;
  if(accessibleProgress(object))return ATSPI_ROLE_PROGRESS_BAR;
  if(accessibleSegmentGroup(object))return ATSPI_ROLE_PANEL;
  if (accessibleChoice(object)) {
    NSString *role=[object accessibilityRole];
    if ([role isEqual:NSAccessibilityRadioButtonRole])return ATSPI_ROLE_RADIO_BUTTON;
    if ([role isEqual:NSAccessibilityPopUpButtonRole])return ATSPI_ROLE_COMBO_BOX;
    if ([role isEqual:NSAccessibilityCheckBoxRole])return ATSPI_ROLE_CHECK_BOX;
    return ATSPI_ROLE_PUSH_BUTTON;
  }
  if ([object isKindOfClass:[NSWindow class]])return ATSPI_ROLE_FRAME;
  return ATSPI_ROLE_APPLICATION;
}
- (NSString *)name {
  if(accessiblePaneGroup(object))return @"Tabs";
  if(accessibleSecureField(object))return NXTTigerTextName(object);
  if(accessibleImageWell(object))return [object accessibilityLabel]?:@"";
  if(accessibleColorWell(object))return [object accessibilityLabel];
  if(NXTTigerAccessibleText(object))return NXTTigerTextName(object);
  if(accessibleOutline(object))return [object toolTip]?:@"Outline";
  if(accessibleDisclosure(object)&&![[object title] length])return [object toolTip]?:@"Disclosure";
  if(accessibleSegmentGroup(object))return @"Segments";
  if(accessibleScroller(object))return [object toolTip]?:@"Scroll bar";
  if(accessibleStepper(object))return [object toolTip]?:@"Stepper";
  if(accessibleDatePicker(object))return [object accessibilityLabel];
  if(accessibleProgress(object))return [object toolTip]?:@"Progress indicator";
  if(accessibleSlider(object))return [object accessibilityLabel]?:([object toolTip]?:@"Slider");
  if ([object respondsToSelector:@selector(title)])return [object title]?:@"";
  return [[NSProcessInfo processInfo] processName];
}
- (NSArray *)actions {
  if(accessiblePaneGroup(object))return @[];
  if(accessibleImageWell(object))return [[object accessibilityActionNames] containsObject:NSAccessibilityShowMenuAction]?@[@"show menu"]:@[];
  if(accessibleOutline(object))return @[];
  if(accessibleOutlineRow(object))
    return [object nxsOutlineExpandable]?@[[object nxsOutlineExpanded]?@"collapse":@"expand"]:@[];
  if(accessibleDisclosure(object)){
    return [[object accessibilityActionNames] containsObject:NSAccessibilityShowMenuAction]?
      @[@"show menu",@"press"]:@[@"press"];
  }
  if(accessibleComboPart(object)&&[object itemRow]==-2)return @[];
  if(accessibleProgress(object))return @[];
  if(accessibleDatePicker(object))return [[object accessibilityActionNames] containsObject:NSAccessibilityShowMenuAction]?@[@"show menu"]:@[];
  if(accessibleValueControl(object))return @[@"increment",@"decrement"];
  if(accessibleSegmentGroup(object))return @[];
  if (accessibleChoice(object)) {
    NSArray *native=[object accessibilityActionNames];
    return [native containsObject:NSAccessibilityShowMenuAction]?@[@"press",@"show menu"]:@[@"press"];
  }
  return @[];
}
@end

@interface NXTTigerAccessibility () {
  GDBusConnection *bus;
  GDBusProxy *paneAccessibilityStatus;
  GDBusNodeInfo *interfaces,*readOnlyValueInterfaces;
  NSMutableDictionary *nodes;
  NSTimer *timer;
  guint cacheRegistration;
  gint applicationID;
  BOOL updating;
  NSTimeInterval retryBusAt;
}
- (GVariant *)reference:(NSString *)path;
- (NXTAccessibleNode *)nodeForPath:(NSString *)path;
- (gint)applicationID;
- (void)setApplicationID:(gint)value;
- (GVariant *)cacheItems;
@end

static GVariant *property(GDBusConnection *connection,const gchar *sender,const gchar *object_path,
 const gchar *interface,const gchar *name,GError **error,gpointer data)
{
  NXTAccessibleNode *node=data;
  if (strcmp(interface,accessibleInterface)==0) {
    if (!strcmp(name,"Name"))return g_variant_new_string([[node name] UTF8String]);
    if (!strcmp(name,"Description"))return g_variant_new_string(accessibleImageWell(node->object)?[([node->object toolTip]?:@"") UTF8String]:(accessibleColorWell(node->object)?[[node->object accessibilityValue] UTF8String]?:"":""));
    if (!strcmp(name,"Parent"))return [node->bridge reference:node->parent];
    if (!strcmp(name,"ChildCount"))return g_variant_new_int32((gint)[node->children count]);
    if (!strcmp(name,"Locale")){
      NSString *locale=accessibleDatePicker(node->object)?[[node->object locale] localeIdentifier]:nil;
      return g_variant_new_string([locale UTF8String]?:"C");
    }
    if (!strcmp(name,"AccessibleId"))return g_variant_new_string([node->path UTF8String]);
  } else if(!strcmp(interface,selectionInterface)&&accessiblePaneGroup(node->object)&&!strcmp(name,"NSelectedChildren"))
    return g_variant_new_int32([node->object selectedTabViewItem]?1:0);
  else if (!strcmp(interface,actionInterface) && !strcmp(name,"NActions"))
    return g_variant_new_int32((gint)[[node actions] count]);
  else if (!strcmp(interface,applicationInterface)) {
    if (!strcmp(name,"ToolkitName"))return g_variant_new_string("GNUstep");
    if (!strcmp(name,"Version"))return g_variant_new_string("0.32");
    if (!strcmp(name,"AtspiVersion"))return g_variant_new_string("2.0");
    if (!strcmp(name,"Id"))return g_variant_new_int32([node->bridge applicationID]);
  }
  if(!strcmp(interface,imageInterface)&&accessibleImageWell(node->object)){
    if(!strcmp(name,"ImageDescription"))return g_variant_new_string([[node name] UTF8String]);
    if(!strcmp(name,"ImageLocale"))return g_variant_new_string([[[NSLocale currentLocale] localeIdentifier] UTF8String]);
  }
  if (!strcmp(interface,valueInterface)&&accessibleValueControl(node->object)) {
    id control=node->object;BOOL scroll=accessibleScroller(control),progress=accessibleProgress(control);
    BOOL date=accessibleDatePicker(control);
    double minimum,maximum;
    if(date){
      NSDate *minDate=[control minDate],*maxDate=[control maxDate];
      minimum=minDate?[minDate timeIntervalSince1970]:-G_MAXDOUBLE;
      maximum=maxDate?[maxDate timeIntervalSince1970]:G_MAXDOUBLE;
    }else{
      minimum=scroll||progress?0.:[control minValue];maximum=scroll||progress?1.:[control maxValue];
    }
    double current=accessibleCurrentValue(control);
    if(!strcmp(name,"MinimumValue"))return g_variant_new_double(minimum);
    if(!strcmp(name,"MaximumValue"))return g_variant_new_double(maximum);
    if(!strcmp(name,"MinimumIncrement"))return g_variant_new_double(date?0.:scroll?.025:accessibleProgress(control)?0.:accessibleStepper(control)?[control increment]:accessibleLevel(control)?1.:(maximum-minimum)/20.);
    if(!strcmp(name,"CurrentValue"))return g_variant_new_double(current);
    if(!strcmp(name,"Text")){
      NSString *display=date?[control stringValue]:[NSString stringWithFormat:@"%g",current];
      return g_variant_new_string([display UTF8String]?:"");
    }
  }
  if(!strcmp(interface,textInterface)&&NXTTigerAccessibleText(node->object)){
    GVariant *result=NXTTigerTextProperty(node->object,name);if(result)return result;
  }
  g_set_error(error,G_IO_ERROR,G_IO_ERROR_NOT_SUPPORTED,"Unknown accessibility property: %s",name);
  return NULL;
}

static gboolean set_property(GDBusConnection *connection,const gchar *sender,const gchar *object_path,
 const gchar *interface,const gchar *name,GVariant *value,GError **error,gpointer data)
{
  NXTAccessibleNode *node=data;
  if (!strcmp(interface,applicationInterface) && !strcmp(name,"Id")) {
    [node->bridge setApplicationID:g_variant_get_int32(value)];return TRUE;
  }
  if(!strcmp(interface,valueInterface)&&!strcmp(name,"CurrentValue")){
    id control=node->object;
    double number=g_variant_get_double(value);
    BOOL accepted=NO;
    if(accessibleDatePicker(control)){
      if(isfinite(number))accepted=[control nxsAccessibilitySetDateValue:[NSDate dateWithTimeIntervalSince1970:number]];
    }else if(accessibleScroller(control)||accessibleStepper(control))
      accepted=[control nxsAccessibilitySetValue:number];
    else if(accessibleLevel(control))
      accepted=[control nxsAccessibilitySetLevelValue:number];
    else if(accessibleSlider(control)){
      NSSlider *slider=control;
      if([slider isEnabled]&&isfinite(number)&&number>=[slider minValue]&&number<=[slider maxValue]){
        [slider accessibilitySetValue:@(number) forAttribute:NSAccessibilityValueAttribute];accepted=YES;
      }
    }
    if(accepted)return TRUE;
    g_set_error(error,G_DBUS_ERROR,accessibleProgress(control)?G_DBUS_ERROR_PROPERTY_READ_ONLY:G_DBUS_ERROR_INVALID_ARGS,
                "The accessible value cannot be changed");
    return FALSE;
  }
  g_set_error(error,G_DBUS_ERROR,G_DBUS_ERROR_PROPERTY_READ_ONLY,"The accessible property cannot be changed");
  return FALSE;
}

static void state_bit(guint32 states[2],unsigned state) { states[state/32]|=1U<<(state%32); }

static GVariant *nodeStates(NXTAccessibleNode *node)
{
  guint32 bits[2]={0,0};
  BOOL button=accessibleChoice(node->object),text=NXTTigerAccessibleText(node->object);
  BOOL combo=accessibleCombo(node->object),comboPart=accessibleComboPart(node->object);
  BOOL outlineRow=accessibleOutlineRow(node->object),disclosure=accessibleDisclosure(node->object);
  BOOL secure=accessibleSecureField(node->object);
  BOOL control=button||text||secure;
  if (!control || ![node->object isHiddenOrHasHiddenAncestor])state_bit(bits,ATSPI_STATE_VISIBLE);
  if (!control || (![node->object isHiddenOrHasHiddenAncestor] && [[node->object window] isVisible]&&
      (!(comboPart||outlineRow)||!NSIsEmptyRect([node->object screenRect:YES]))))state_bit(bits,ATSPI_STATE_SHOWING);
  BOOL enabled=!control||accessiblePaneGroup(node->object)||accessibleProgress(node->object)||([node->object isKindOfClass:[NSTextView class]]?YES:[node->object isEnabled]);
  if(enabled){state_bit(bits,ATSPI_STATE_ENABLED);state_bit(bits,ATSPI_STATE_SENSITIVE);}
  if(text||secure){
    BOOL singleLine=secure||([node->object isKindOfClass:[NSTextField class]]&&
      ![node->object isKindOfClass:[NSTokenField class]]);
    state_bit(bits,singleLine?ATSPI_STATE_SINGLE_LINE:ATSPI_STATE_MULTI_LINE);
    if(enabled&&[(secure?(id)NXTTigerSecureCell(node->object):node->object) isSelectable])state_bit(bits,ATSPI_STATE_FOCUSABLE);
    if(secure?(enabled&&[NXTTigerSecureCell(node->object) isEditable]):NXTTigerTextEditable(node->object))state_bit(bits,ATSPI_STATE_EDITABLE);
    if(NXTTigerTextFocused(node->object))state_bit(bits,ATSPI_STATE_FOCUSED);
  }
  if(disclosure||(outlineRow&&[node->object nxsOutlineExpandable])){
    BOOL expanded=disclosure?[node->object nxsDisclosureExpanded]:[node->object nxsOutlineExpanded];
    state_bit(bits,ATSPI_STATE_EXPANDABLE);
    state_bit(bits,expanded?ATSPI_STATE_EXPANDED:ATSPI_STATE_COLLAPSED);
  }
  if(outlineRow){
    if(enabled)state_bit(bits,ATSPI_STATE_SELECTABLE);
    if([node->object isSelected])state_bit(bits,ATSPI_STATE_SELECTED);
  }
  if(combo){
    state_bit(bits,ATSPI_STATE_EXPANDABLE);
    state_bit(bits,[node->object nxsComboExpanded]?ATSPI_STATE_EXPANDED:ATSPI_STATE_COLLAPSED);
  }
  if(comboPart&&[node->object itemRow]>=0){
    if(enabled)state_bit(bits,ATSPI_STATE_SELECTABLE);
    if([node->object isSelected])state_bit(bits,ATSPI_STATE_SELECTED);
  }
  if(accessiblePaneItem(node->object)){
    if(enabled){state_bit(bits,ATSPI_STATE_SELECTABLE);state_bit(bits,ATSPI_STATE_FOCUSABLE);}
    if([node->object isSelected])state_bit(bits,ATSPI_STATE_SELECTED);
    if(nativeAccessibilityFocused(node->object))state_bit(bits,ATSPI_STATE_FOCUSED);
  }
  if (button&&!accessiblePaneGroup(node->object)&&!accessiblePaneItem(node->object)&&!combo&&!comboPart) {
    if(accessibleImageWell(node->object)){
      if(enabled&&[node->object acceptsFirstResponder])state_bit(bits,ATSPI_STATE_FOCUSABLE);
    }else if(accessibleScroller(node->object)){
      NSRect frame=[node->object frame];
      state_bit(bits,NSWidth(frame)>NSHeight(frame)?ATSPI_STATE_HORIZONTAL:ATSPI_STATE_VERTICAL);
    }else if(accessibleProgress(node->object)){
      if([node->object isIndeterminate])state_bit(bits,ATSPI_STATE_INDETERMINATE);
      if([node->object isIndeterminate]&&[node->object nxsProgressRunning])state_bit(bits,ATSPI_STATE_BUSY);
    }else if(accessibleColorWell(node->object)){
      if(enabled&&[node->object acceptsFirstResponder])state_bit(bits,ATSPI_STATE_FOCUSABLE);
     }else if(accessibleDatePicker(node->object)){
      if(enabled)state_bit(bits,ATSPI_STATE_EDITABLE);
      if(enabled&&[node->object acceptsFirstResponder])state_bit(bits,ATSPI_STATE_FOCUSABLE);
    }else if(!accessibleStepper(node->object)&&!accessibleStepperArrow(node->object)&&!accessibleSearchButton(node->object))state_bit(bits,ATSPI_STATE_FOCUSABLE);
    if ([node role]==ATSPI_ROLE_CHECK_BOX || [node role]==ATSPI_ROLE_RADIO_BUTTON) {
      if ([node->object state]==NSOnState)state_bit(bits,ATSPI_STATE_CHECKED);
      if ([node->object state]==NSMixedState)state_bit(bits,ATSPI_STATE_INDETERMINATE);
    }
    if (nativeAccessibilityFocused(node->object))state_bit(bits,ATSPI_STATE_FOCUSED);
  }
  return g_variant_new_fixed_array(G_VARIANT_TYPE_UINT32,bits,2,sizeof(guint32));
}

static GVariant *nodeInterfaces(NXTAccessibleNode *node)
{
  GVariantBuilder b;g_variant_builder_init(&b,G_VARIANT_TYPE("as"));
  g_variant_builder_add(&b,"s",accessibleInterface);
  if(accessiblePaneGroup(node->object)){
    g_variant_builder_add(&b,"s",componentInterface);
    g_variant_builder_add(&b,"s",selectionInterface);
  }else if(accessiblePaneItem(node->object)){
    g_variant_builder_add(&b,"s",componentInterface);
    g_variant_builder_add(&b,"s",actionInterface);
  }else if(accessibleSecureField(node->object))g_variant_builder_add(&b,"s",componentInterface);
  else if(NXTTigerAccessibleText(node->object)){
    g_variant_builder_add(&b,"s",componentInterface);g_variant_builder_add(&b,"s",textInterface);
    if(NXTTigerTextEditable(node->object))g_variant_builder_add(&b,"s",editableTextInterface);
    if(accessibleCombo(node->object))g_variant_builder_add(&b,"s",actionInterface);
  }else if(accessibleOutline(node->object)||accessibleOutlineRow(node->object)){
    g_variant_builder_add(&b,"s",componentInterface);
    if(accessibleOutlineRow(node->object))g_variant_builder_add(&b,"s",actionInterface);
  }else if(accessibleComboPart(node->object)){
    g_variant_builder_add(&b,"s",componentInterface);
    if([node->object itemRow]!=-2)g_variant_builder_add(&b,"s",actionInterface);
  }else if ([node role]==ATSPI_ROLE_IMAGE){
    g_variant_builder_add(&b,"s",actionInterface);
    g_variant_builder_add(&b,"s",componentInterface);
    g_variant_builder_add(&b,"s",imageInterface);
  }else if ([node role]==ATSPI_ROLE_PUSH_BUTTON || [node role]==ATSPI_ROLE_CHECK_BOX || [node role]==ATSPI_ROLE_RADIO_BUTTON || [node role]==ATSPI_ROLE_COMBO_BOX || [node role]==ATSPI_ROLE_COLOR_CHOOSER) {
    g_variant_builder_add(&b,"s",actionInterface);
    g_variant_builder_add(&b,"s",componentInterface);
   }else if ([node role]==ATSPI_ROLE_PROGRESS_BAR||[node role]==ATSPI_ROLE_DATE_EDITOR){
    if(accessibleDatePicker(node->object)&&[[node actions] count])g_variant_builder_add(&b,"s",actionInterface);
    g_variant_builder_add(&b,"s",componentInterface);
    g_variant_builder_add(&b,"s",valueInterface);
  } else if ([node role]==ATSPI_ROLE_SLIDER||[node role]==ATSPI_ROLE_SCROLL_BAR||[node role]==ATSPI_ROLE_SPIN_BUTTON){
    g_variant_builder_add(&b,"s",actionInterface);
    g_variant_builder_add(&b,"s",componentInterface);
    g_variant_builder_add(&b,"s",valueInterface);
  } else if ([node role]==ATSPI_ROLE_PANEL)g_variant_builder_add(&b,"s",componentInterface);
  else if ([node role]==ATSPI_ROLE_APPLICATION)g_variant_builder_add(&b,"s",applicationInterface);
  return g_variant_builder_end(&b);
}

static BOOL containsAccessibleButton(NSView *view)
{
  if ([view isHiddenOrHasHiddenAncestor]) return NO;
  if (accessibleImageWell(view)||([view isKindOfClass:[NSButton class]] && [(NSButton *)view isAccessibilityElement])||accessibleColorWell(view)||accessibleValueControl(view)||accessibleSegmentGroup(view)||accessiblePaneGroup(view)||NXTTigerAccessibleText(view)||accessibleSecureField(view))return YES;
  if (accessibleRadioMatrix(view)||accessibleOutline(view))return YES;
  for(NSView *child in [view subviews])if(containsAccessibleButton(child))return YES;
  return NO;
}

static void method(GDBusConnection *connection,const gchar *sender,const gchar *object_path,
 const gchar *interface,const gchar *name,GVariant *parameters,GDBusMethodInvocation *call,gpointer data)
{
  @autoreleasepool {
    NXTAccessibleNode *node=data;GVariant *result=NULL;gint index=0;
    BOOL button=accessibleChoice(node->object);
    if (!strcmp(interface,accessibleInterface)) {
      if (!strcmp(name,"GetChildren")) {
        GVariantBuilder b;g_variant_builder_init(&b,G_VARIANT_TYPE("a(so)"));
        for (NSString *child in node->children)g_variant_builder_add_value(&b,[node->bridge reference:child]);
        result=g_variant_new("(a(so))",&b);
      } else if (!strcmp(name,"GetChildAtIndex")) {
        g_variant_get(parameters,"(i)",&index);
        NSString *child=index>=0&&(NSUInteger)index<[node->children count]?node->children[index]:nil;
        result=g_variant_new("(@(so))",[node->bridge reference:child]);
      } else if (!strcmp(name,"GetIndexInParent")) {
        NXTAccessibleNode *parent=[node->bridge nodeForPath:node->parent];
        NSUInteger value=parent?[parent->children indexOfObject:node->path]:NSNotFound;
        result=g_variant_new("(i)",value==NSNotFound?-1:(gint)value);
      } else if (!strcmp(name,"GetRole")) result=g_variant_new("(u)",(guint)[node role]);
      else if ((!strcmp(name,"GetRoleName")||!strcmp(name,"GetLocalizedRoleName"))&&accessibleSecureField(node->object))
        result=g_variant_new("(s)","password text");
      else if ((!strcmp(name,"GetRoleName")||!strcmp(name,"GetLocalizedRoleName"))&&
               (accessibleOutline(node->object)||accessibleOutlineRow(node->object)))
        result=g_variant_new("(s)",accessibleOutlineRow(node->object)?"tree item":"tree table");
      else if ((!strcmp(name,"GetRoleName")||!strcmp(name,"GetLocalizedRoleName"))&&accessibleCombo(node->object))
        result=g_variant_new("(s)","combo box");
      else if ((!strcmp(name,"GetRoleName")||!strcmp(name,"GetLocalizedRoleName"))&&accessibleComboPart(node->object)){
        NSInteger row=[node->object itemRow];result=g_variant_new("(s)",row==-1?"push button":row==-2?"list":"list item");
      }else if ((!strcmp(name,"GetRoleName")||!strcmp(name,"GetLocalizedRoleName"))&&accessiblePaneGroup(node->object))
        result=g_variant_new("(s)","page tab list");
      else if ((!strcmp(name,"GetRoleName")||!strcmp(name,"GetLocalizedRoleName"))&&accessiblePaneItem(node->object))
        result=g_variant_new("(s)","page tab");
      else if (!strcmp(name,"GetRoleName") || !strcmp(name,"GetLocalizedRoleName"))
        result=g_variant_new("(s)",accessibleImageWell(node->object)?"image":accessibleDatePicker(node->object)?"date editor":NXTTigerAccessibleText(node->object)?([node role]==ATSPI_ROLE_ENTRY?"entry":"text"):button?([node role]==ATSPI_ROLE_COLOR_CHOOSER?"color chooser":[node role]==ATSPI_ROLE_CHECK_BOX?"check box":[node role]==ATSPI_ROLE_RADIO_BUTTON?"radio button":[node role]==ATSPI_ROLE_COMBO_BOX?"combo box":[node role]==ATSPI_ROLE_SLIDER?"slider":[node role]==ATSPI_ROLE_SCROLL_BAR?"scroll bar":[node role]==ATSPI_ROLE_SPIN_BUTTON?"spin button":[node role]==ATSPI_ROLE_PROGRESS_BAR?"progress bar":[node role]==ATSPI_ROLE_PANEL?"panel":"push button"):[node role]==ATSPI_ROLE_FRAME?"frame":"application");
      else if (!strcmp(name,"GetState")) {
        result=g_variant_new("(@au)",nodeStates(node));
      } else if (!strcmp(name,"GetInterfaces")) {
        result=g_variant_new("(@as)",nodeInterfaces(node));
      } else if (!strcmp(name,"GetApplication"))result=g_variant_new("(@(so))",[node->bridge reference:rootPath]);
      else if (!strcmp(name,"GetAttributes")) {
        GVariantBuilder b;g_variant_builder_init(&b,G_VARIANT_TYPE("a{ss}"));
        if(accessibleSearchField(node->object))g_variant_builder_add(&b,"{ss}","xml-roles","searchbox");
        if(accessibleDatePicker(node->object)){
          NSDatePicker *picker=node->object;
          g_variant_builder_add(&b,"{ss}","date-time-components",[[NSString stringWithFormat:@"%lu",(unsigned long)[picker datePickerElements]] UTF8String]);
          g_variant_builder_add(&b,"{ss}","date-picker-mode",[picker datePickerMode]==NSRangeDateMode?"range":"single");
          g_variant_builder_add(&b,"{ss}","time-zone",[[[picker timeZone] name] UTF8String]?:"");
        }
        if(accessibleOutlineRow(node->object)){
          NSString *level=[NSString stringWithFormat:@"%ld",(long)[[node->object accessibilityDisclosureLevelAttribute] integerValue]+1];
          g_variant_builder_add(&b,"{ss}","level",[level UTF8String]);
        }
        if(accessibleColorWell(node->object))g_variant_builder_add(&b,"{ss}","value",[[node->object accessibilityValue] UTF8String]?:"");
        result=g_variant_new("(a{ss})",&b);
      }
      else if (!strcmp(name,"GetRelationSet")){
        GVariantBuilder b;g_variant_builder_init(&b,G_VARIANT_TYPE("a(ua(so))"));
        if(accessibleOutlineRow(node->object)){
          id parent=[node->object accessibilityDisclosedByRowAttribute];
          NSArray *children=[node->object accessibilityDisclosedRowsAttribute];
          if(parent){
            NSString *path=[NSString stringWithFormat:@"%@/item_%llx",node->parent,(unsigned long long)(uintptr_t)[parent nxsOutlineItem]];
            GVariantBuilder refs;g_variant_builder_init(&refs,G_VARIANT_TYPE("a(so)"));
            g_variant_builder_add_value(&refs,[node->bridge reference:path]);
            g_variant_builder_add(&b,"(u@a(so))",ATSPI_RELATION_NODE_CHILD_OF,g_variant_builder_end(&refs));
          }
          if([children count]){
            GVariantBuilder refs;g_variant_builder_init(&refs,G_VARIANT_TYPE("a(so)"));
            for(id child in children){
              NSString *path=[NSString stringWithFormat:@"%@/item_%llx",node->parent,(unsigned long long)(uintptr_t)[child nxsOutlineItem]];
              g_variant_builder_add_value(&refs,[node->bridge reference:path]);
            }
            g_variant_builder_add(&b,"(u@a(so))",ATSPI_RELATION_NODE_PARENT_OF,g_variant_builder_end(&refs));
          }
        }
        result=g_variant_new("(a(ua(so)))",&b);
      }
    } else if(!strcmp(interface,selectionInterface)&&accessiblePaneGroup(node->object)){
      NSTabView *pane=node->object;
      NSArray *tabs=[pane tabViewItems];
      NSTabViewItem *selected=[pane selectedTabViewItem];
      if(!strcmp(name,"GetSelectedChild")){
        g_variant_get(parameters,"(i)",&index);
        NSUInteger slot=selected?[tabs indexOfObjectIdenticalTo:selected]:NSNotFound;
        NSString *path=index==0&&slot!=NSNotFound?[node->path stringByAppendingFormat:@"/item_%llx",(unsigned long long)(uintptr_t)selected]:nil;
        result=g_variant_new("(@(so))",[node->bridge reference:path]);
      }else if(!strcmp(name,"SelectChild")||!strcmp(name,"IsChildSelected")){
        g_variant_get(parameters,"(i)",&index);
        NSTabViewItem *item=index>=0&&(NSUInteger)index<[tabs count]?[tabs objectAtIndex:index]:nil;
        BOOL value=item&&(!strcmp(name,"SelectChild")?[pane nxsSelectPaneFromUser:item]:item==selected);
        result=g_variant_new("(b)",value);
      }else if(!strcmp(name,"DeselectSelectedChild")||!strcmp(name,"DeselectChild")||
               !strcmp(name,"SelectAll")||!strcmp(name,"ClearSelection"))
        result=g_variant_new("(b)",FALSE);
    } else if (!strcmp(interface,actionInterface) && button) {
      NSArray *actions=[node actions];
      if (!strcmp(name,"GetActions")) {
        GVariantBuilder b;g_variant_builder_init(&b,G_VARIANT_TYPE("a(sss)"));
        for(NSString *action in actions)g_variant_builder_add(&b,"(sss)",[action UTF8String],[action UTF8String],"");
        result=g_variant_new("(a(sss))",&b);
      } else {
        g_variant_get(parameters,"(i)",&index);
        BOOL valid=index>=0&&(NSUInteger)index<[actions count];
        if(!strcmp(name,"DoAction")) {
          BOOL accepted=valid && ![node->object isHiddenOrHasHiddenAncestor];
          if(accepted&&accessibleOutlineRow(node->object))
            accepted=[node->object nxsSetOutlineExpanded:![node->object nxsOutlineExpanded]];
          else if(accepted&&accessibleDisclosure(node->object))
            accepted=[actions[index] isEqual:@"show menu"]?[node->object accessibilityPerformShowMenu]:
              [node->object accessibilityPerformPress];
          else if(accepted&&accessibleScroller(node->object))accepted=[node->object nxsAccessibilityLine:index==0];
          else if(accepted&&accessibleStepper(node->object))accepted=[node->object nxsAccessibilityStep:index==0];
          else if(accepted&&accessibleSlider(node->object)){
            NSSlider *slider=node->object;
            accepted=index==0?[slider accessibilityPerformIncrement]:[slider accessibilityPerformDecrement];
          }else if(accepted&&(accessibleImageWell(node->object)||accessibleDatePicker(node->object)))accepted=[node->object accessibilityPerformShowMenu];
          else if(accepted)accepted=(index==0?[node->object accessibilityPerformPress]:[node->object accessibilityPerformShowMenu]);
          result=g_variant_new("(b)",accepted);
        } else if(!strcmp(name,"GetName")||!strcmp(name,"GetDescription")||!strcmp(name,"GetLocalizedName"))
          result=g_variant_new("(s)",valid?[actions[index] UTF8String]:"");
        else if(!strcmp(name,"GetKeyBinding"))result=g_variant_new("(s)","");
      }
    } else if (!strcmp(interface,applicationInterface) && !strcmp(name,"GetApplicationBusAddress"))
      // The objects are exported on the shared accessibility bus. There is
      // no supplementary private peer connection.
      result=g_variant_new("(s)","");
    else if(NXTTigerAccessibleText(node->object)&&(!strcmp(interface,textInterface)||!strcmp(interface,editableTextInterface)))
      result=NXTTigerTextMethod(node->object,interface,name,parameters);
    else if(!strcmp(interface,imageInterface)&&accessibleImageWell(node->object)){
      NSView *view=node->object;
      if(!strcmp(name,"GetImageSize")){
        NSRect frame=[view bounds];result=g_variant_new("(ii)",(gint)NSWidth(frame),(gint)NSHeight(frame));
      }else if(!strcmp(name,"GetImageExtents")||!strcmp(name,"GetImagePosition")){
        guint coord;g_variant_get(parameters,"(u)",&coord);
        NSRect frame=[view convertRect:[view bounds] toView:nil];
        if(coord==0)frame=[[view window] convertRectToScreen:frame];
        if(!strcmp(name,"GetImageExtents"))result=g_variant_new("((iiii))",(gint)NSMinX(frame),(gint)NSMinY(frame),(gint)NSWidth(frame),(gint)NSHeight(frame));
        else result=g_variant_new("(ii)",(gint)NSMinX(frame),(gint)NSMinY(frame));
      }
    }
    else if (!strcmp(interface,componentInterface) && (button||NXTTigerAccessibleText(node->object)||accessibleSecureField(node->object))) {
      id view=node->object;BOOL matrixCell=[view isKindOfClass:[NXTAccessibleRadioCell class]]||[view isKindOfClass:[NXTAccessibleSegmentCell class]]||accessibleStepperArrow(view)||accessibleComboPart(view)||accessibleSearchButton(view)||accessibleOutlineRow(view)||accessiblePaneItem(view);
      if(!strcmp(name,"GrabFocus")&&accessibleSecureField(view))
        result=g_variant_new("(b)",[view isEnabled]&&[NXTTigerSecureCell(view) isSelectable]&&![view isHiddenOrHasHiddenAncestor]&&[[view window] makeFirstResponder:view]);
      else if(!strcmp(name,"GrabFocus"))result=g_variant_new("(b)",matrixCell?[view grabFocus]:!accessibleStepper(view)&&!accessibleProgress(view)&&(!accessibleImageWell(view)||[view acceptsFirstResponder])&&[[view window] makeFirstResponder:view]);
      else if(!strcmp(name,"GetExtents")) {
        guint coord;g_variant_get(parameters,"(u)",&coord);
        NSRect frame=matrixCell?[view screenRect:coord==0]:[view convertRect:[view bounds] toView:nil];
        if(!matrixCell&&coord==0)frame=[[view window] convertRectToScreen:frame];
        result=g_variant_new("((iiii))",(gint)NSMinX(frame),(gint)NSMinY(frame),(gint)NSWidth(frame),(gint)NSHeight(frame));
      }
    }
    if(result)g_dbus_method_invocation_return_value(call,result);
    else g_dbus_method_invocation_return_error(call,G_IO_ERROR,G_IO_ERROR_NOT_SUPPORTED,"Unknown accessibility method: %s",name);
  }
}

static const GDBusInterfaceVTable vtable={method,property,set_property,{0}};

static void cacheMethod(GDBusConnection *connection,const gchar *sender,const gchar *path,
 const gchar *interface,const gchar *name,GVariant *parameters,GDBusMethodInvocation *call,gpointer data)
{
  @autoreleasepool {
    NXTTigerAccessibility *bridge=data;
    if (!strcmp(name,"GetItems"))
      g_dbus_method_invocation_return_value(call,g_variant_new("(@a(" CACHE_ITEM "))",[bridge cacheItems]));
    else g_dbus_method_invocation_return_error(call,G_IO_ERROR,G_IO_ERROR_NOT_SUPPORTED,"Unknown cache method");
  }
}

static const GDBusInterfaceVTable cacheVtable={cacheMethod,NULL,NULL,{0}};

@implementation NXTTigerAccessibility
- (id)init {
  if((self=[super init]))nodes=[NSMutableDictionary new];
  return self;
}
- (BOOL)enhancedUserInterfaceEnabled
{
  if(!paneAccessibilityStatus)return NO;
  GVariant *value=g_dbus_proxy_get_cached_property(paneAccessibilityStatus,"ScreenReaderEnabled");
  BOOL enabled=value&&g_variant_is_of_type(value,G_VARIANT_TYPE_BOOLEAN)&&g_variant_get_boolean(value);
  if(value)g_variant_unref(value);
  return enabled;
}
- (gint)applicationID { return applicationID; }
- (void)setApplicationID:(gint)value { applicationID=value; }
- (NXTAccessibleNode *)nodeForPath:(NSString *)path { return path?nodes[path]:nil; }
- (GVariant *)reference:(NSString *)path {
  const gchar *name=path&&bus?g_dbus_connection_get_unique_name(bus):"";
  return g_variant_new("(so)",name?:"",[(path?:nullPath) UTF8String]);
}
- (BOOL)connectBus {
  const char *session=getenv("DBUS_SESSION_BUS_ADDRESS");
  if(!session||!*session)return NO;
  GError *error=NULL;GDBusConnectionFlags flags=G_DBUS_CONNECTION_FLAGS_AUTHENTICATION_CLIENT|G_DBUS_CONNECTION_FLAGS_MESSAGE_BUS_CONNECTION;
  GDBusConnection *desktop=g_dbus_connection_new_for_address_sync(session,flags,NULL,NULL,&error);
  if(!desktop){g_clear_error(&error);return NO;}
  GVariant *reply=g_dbus_connection_call_sync(desktop,"org.a11y.Bus","/org/a11y/bus","org.a11y.Bus","GetAddress",NULL,G_VARIANT_TYPE("(s)"),G_DBUS_CALL_FLAGS_NONE,1000,NULL,&error);
  if(reply&&!paneAccessibilityStatus)
    paneAccessibilityStatus=g_dbus_proxy_new_sync(desktop,G_DBUS_PROXY_FLAGS_DO_NOT_AUTO_START,NULL,
      "org.a11y.Bus","/org/a11y/bus","org.a11y.Status",NULL,NULL);
  g_object_unref(desktop);
  if(!reply){g_clear_error(&error);return NO;}
  const char *value;g_variant_get(reply,"(&s)",&value);
  bus=g_dbus_connection_new_for_address_sync(value,flags,NULL,NULL,&error);g_variant_unref(reply);
  if(!bus){g_clear_error(&error);return NO;}
  g_dbus_connection_set_exit_on_close(bus,FALSE);
  interfaces=g_dbus_node_info_new_for_xml(xml,&error);
  if(!interfaces){g_clear_error(&error);g_object_unref(bus);bus=NULL;return NO;}
  readOnlyValueInterfaces=g_dbus_node_info_new_for_xml(readOnlyValueXML,&error);
  if(!readOnlyValueInterfaces){
    g_clear_error(&error);g_dbus_node_info_unref(interfaces);interfaces=NULL;g_object_unref(bus);bus=NULL;return NO;
  }
  cacheRegistration=g_dbus_connection_register_object(bus,cachePath,
    g_dbus_node_info_lookup_interface(interfaces,cacheInterface),&cacheVtable,self,NULL,&error);
  if(!cacheRegistration) {
    g_clear_error(&error);g_dbus_node_info_unref(interfaces);interfaces=NULL;
    g_dbus_node_info_unref(readOnlyValueInterfaces);readOnlyValueInterfaces=NULL;
    g_object_unref(bus);bus=NULL;return NO;
  }
  return YES;
}
- (GVariant *)cacheItem:(NXTAccessibleNode *)node {
  NXTAccessibleNode *parent=[self nodeForPath:node->parent];
  NSUInteger index=parent?[parent->children indexOfObject:node->path]:NSNotFound;
  return g_variant_new("(@(so)@(so)@(so)ii@assus@au)",
    [self reference:node->path],[self reference:rootPath],[self reference:node->parent],
    index==NSNotFound?-1:(gint)index,(gint)[node->children count],nodeInterfaces(node),
    [[node name] UTF8String],(guint)[node role],"",nodeStates(node));
}
- (GVariant *)cacheItems {
  GVariantBuilder b;g_variant_builder_init(&b,G_VARIANT_TYPE("a(" CACHE_ITEM ")"));
  for(NXTAccessibleNode *node in [nodes allValues])g_variant_builder_add_value(&b,[self cacheItem:node]);
  return g_variant_builder_end(&b);
}
- (NXTAccessibleNode *)addObject:(id)object path:(NSString *)path parent:(NSString *)parent {
  NXTAccessibleNode *node=nodes[path];
  if(!node) {
    node=[NXTAccessibleNode new];node->bridge=self;node->object=[object retain];node->path=[path copy];
    node->children=[NSMutableArray new];nodes[path]=node;[node release];
    const char *names[]={accessibleInterface,accessibleChoice(object)&&!accessiblePaneGroup(object)&&!accessibleOutline(object)&&!accessibleSegmentGroup(object)&&!accessibleProgress(object)&&(!accessibleComboPart(object)||[object itemRow]!=-2)?actionInterface:
      ([path isEqual:rootPath]?applicationInterface:NULL),accessibleChoice(object)||NXTTigerAccessibleText(object)||accessibleSecureField(object)?componentInterface:NULL,
      accessibleValueControl(object)?valueInterface:NULL,NXTTigerAccessibleText(object)?textInterface:NULL,
      NXTTigerAccessibleText(object)?editableTextInterface:NULL,accessibleImageWell(object)?imageInterface:NULL,accessiblePaneGroup(object)?selectionInterface:NULL};
    _Static_assert(sizeof(names)/sizeof(*names)==sizeof(node->registrations)/sizeof(*node->registrations),
      "Accessibility interface registration count");
    for(unsigned i=0;i<sizeof(names)/sizeof(*names);i++)if(names[i]) {
      GDBusNodeInfo *schema=accessibleProgress(object)&&!strcmp(names[i],valueInterface)?readOnlyValueInterfaces:interfaces;
      GDBusInterfaceInfo *info=g_dbus_node_info_lookup_interface(schema,names[i]);
      node->registrations[i]=g_dbus_connection_register_object(bus,[path UTF8String],info,&vtable,node,NULL,NULL);
    }
  }
  if(![node->parent isEqual:parent]){[node->parent release];node->parent=[parent copy];}
  [node->children removeAllObjects];return node;
}
- (void)emitState:(const char *)state value:(BOOL)value node:(NXTAccessibleNode *)node {
  GVariantBuilder props;g_variant_builder_init(&props,G_VARIANT_TYPE("a{sv}"));
  g_variant_builder_add(&props,"{sv}","accessible-name",g_variant_new_string([[node name] UTF8String]));
  g_dbus_connection_emit_signal(bus,NULL,[node->path UTF8String],"org.a11y.atspi.Event.Object","StateChanged",
    g_variant_new("(siiv@a{sv})",state,(gint)value,0,g_variant_new_int32(0),g_variant_builder_end(&props)),NULL);
}
/* AT-SPI text offsets are Unicode scalar offsets, not UTF-16 units. Retain
 * only the changed range so real clients receive the editor's insert/delete
 * events when a stock field changes. */
- (void)emitEntryTextChange:(NSString *)text node:(NXTAccessibleNode *)node
{
  NSString *previous=node->lastEntryText;
  if(previous&&![previous isEqual:text]){
    const gchar *a=[previous UTF8String],*b=[text UTF8String];
    const gchar *ae=a+strlen(a),*be=b+strlen(b);gint offset=0;
    while(a<ae&&b<be&&g_utf8_get_char(a)==g_utf8_get_char(b)){
      a=g_utf8_next_char(a);b=g_utf8_next_char(b);offset++;
    }
    while(a<ae&&b<be){
      const gchar *pa=g_utf8_find_prev_char(a,ae),*pb=g_utf8_find_prev_char(b,be);
      if(!pa||!pb||g_utf8_get_char(pa)!=g_utf8_get_char(pb))break;
      ae=pa;be=pb;
    }
    const gchar *starts[]={a,b},*ends[]={ae,be},*names[]={"delete","insert"};
    for(int i=0;i<2;i++)if(starts[i]<ends[i]){
      NSString *piece=[[[NSString alloc] initWithBytes:starts[i] length:ends[i]-starts[i] encoding:NSUTF8StringEncoding] autorelease];
      GVariantBuilder props;g_variant_builder_init(&props,G_VARIANT_TYPE("a{sv}"));
      g_dbus_connection_emit_signal(bus,NULL,[node->path UTF8String],"org.a11y.atspi.Event.Object","TextChanged",
        g_variant_new("(siiv@a{sv})",names[i],offset,(gint)g_utf8_strlen(starts[i],ends[i]-starts[i]),
          g_variant_new_string([piece UTF8String]),g_variant_builder_end(&props)),NULL);
    }
  }
  NSString *saved=[text copy];[node->lastEntryText release];node->lastEntryText=saved;
}

- (void)emitOutlineChild:(NSString *)path index:(NSUInteger)index added:(BOOL)added node:(NXTAccessibleNode *)node
{
  GVariantBuilder props;g_variant_builder_init(&props,G_VARIANT_TYPE("a{sv}"));
  g_dbus_connection_emit_signal(bus,NULL,[node->path UTF8String],"org.a11y.atspi.Event.Object","ChildrenChanged",
    g_variant_new("(siiv@a{sv})",added?"add":"remove",(gint)index,0,[self reference:path],g_variant_builder_end(&props)),NULL);
}

- (void)scanView:(NSView *)view parent:(NXTAccessibleNode *)parent seen:(NSMutableSet *)seen {
  if(accessiblePaneGroup(view)){
    NSTabView *pane=(NSTabView *)view;
    NSString *groupPath=[NSString stringWithFormat:@"/org/a11y/atspi/accessible/tabs_%llx",(unsigned long long)(uintptr_t)pane];
    NXTAccessibleNode *group=[self addObject:pane path:groupPath parent:parent->path];
    [seen addObject:groupPath];[parent->children addObject:groupPath];
    BOOL groupShowing=![view isHiddenOrHasHiddenAncestor]&&[[view window] isVisible];
    if(group->showing!=groupShowing){
      group->showing=groupShowing;[self emitState:"showing" value:groupShowing node:group];
      [self emitState:"visible" value:groupShowing node:group];
    }
    for(NSTabViewItem *item in [pane tabViewItems]){
      NSString *path=[groupPath stringByAppendingFormat:@"/item_%llx",(unsigned long long)(uintptr_t)item];
      NXTAccessiblePaneItem *choice=[[[NXTAccessiblePaneItem alloc] initWithPane:pane item:item] autorelease];
      NXTAccessibleNode *node=[self addObject:choice path:path parent:groupPath];
      [seen addObject:path];[group->children addObject:path];
      BOOL showing=groupShowing&&![choice isHiddenOrHasHiddenAncestor];
      if(node->showing!=showing){node->showing=showing;[self emitState:"showing" value:showing node:node];[self emitState:"visible" value:showing node:node];}
      BOOL focus=showing&&[choice isAccessibilityFocused];
      if(node->focused!=focus){node->focused=focus;[self emitState:"focused" value:focus node:node];}
      BOOL selected=[choice isSelected];
      if(!node->paneSelectedKnown||node->paneSelected!=selected){
        node->paneSelectedKnown=YES;node->paneSelected=selected;
        [self emitState:"selected" value:selected node:node];
      }
      BOOL enabled=[choice isEnabled];
      if(!node->enabledKnown||node->lastEnabled!=enabled){
        node->enabledKnown=YES;node->lastEnabled=enabled;
        [self emitState:"enabled" value:enabled node:node];[self emitState:"sensitive" value:enabled node:node];
      }
    }
    uintptr_t selected=(uintptr_t)[pane selectedTabViewItem];
    if(group->paneSelectionIdentity!=selected){
      group->paneSelectionIdentity=selected;
      GVariantBuilder props;g_variant_builder_init(&props,G_VARIANT_TYPE("a{sv}"));
      g_dbus_connection_emit_signal(bus,NULL,[group->path UTF8String],"org.a11y.atspi.Event.Object","SelectionChanged",
        g_variant_new("(siiv@a{sv})","",0,0,g_variant_new_int32(0),g_variant_builder_end(&props)),NULL);
    }
    for(NSView *child in [pane subviews])[self scanView:child parent:group seen:seen];
    return;
  }
  if(accessibleOutline(view)){
    NSOutlineView *outline=(NSOutlineView *)view;
    NSString *path=[NSString stringWithFormat:@"/org/a11y/atspi/accessible/outline_%llx",(unsigned long long)(uintptr_t)view];
    NXTAccessibleNode *previous=nodes[path];
    NSArray *oldRows=previous?[[previous->children copy] autorelease]:@[];
    NXTAccessibleNode *group=[self addObject:outline path:path parent:parent->path];
    [seen addObject:path];[parent->children addObject:path];
    BOOL showing=![view isHiddenOrHasHiddenAncestor]&&[[view window] isVisible];
    if(group->showing!=showing){group->showing=showing;[self emitState:"showing" value:showing node:group];}
    for(id row in [outline accessibilityRows]){
      NSString *rowPath=[NSString stringWithFormat:@"%@/item_%llx",path,(unsigned long long)(uintptr_t)[row nxsOutlineItem]];
      NXTAccessibleNode *child=[self addObject:row path:rowPath parent:path];
      [seen addObject:rowPath];[group->children addObject:rowPath];
      BOOL visible=showing&&!NSIsEmptyRect([row screenRect:YES]);
      if(child->showing!=visible){child->showing=visible;[self emitState:"showing" value:visible node:child];}
      BOOL enabled=[row isEnabled],expanded=[row nxsOutlineExpanded],expandable=[row nxsOutlineExpandable];
      BOOL selection=[row isSelected],focused=visible&&nativeAccessibilityFocused(row);
      if(child->enabledKnown&&child->lastEnabled!=enabled){
        [self emitState:"enabled" value:enabled node:child];[self emitState:"sensitive" value:enabled node:child];
      }
      child->lastEnabled=enabled;child->enabledKnown=YES;
      if(child->expanded!=expanded||child->lastExpandable!=expandable){
        [self emitState:"expandable" value:expandable node:child];
        [self emitState:"expanded" value:expanded node:child];
        [self emitState:"collapsed" value:expandable&&!expanded node:child];
      }
      child->expanded=expanded;child->lastExpandable=expandable;
      if(child->lastSelected!=selection){
        child->lastSelected=selection;[self emitState:"selected" value:selection node:child];
      }
      if(child->focused!=focused){
        child->focused=focused;[self emitState:"focused" value:focused node:child];
      }
    }
    if(group->cached){
      for(NSString *oldRow in oldRows)if([oldRow hasPrefix:[path stringByAppendingString:@"/item_"]]&&!
          [group->children containsObject:oldRow])
        [self emitOutlineChild:oldRow index:[oldRows indexOfObject:oldRow] added:NO node:group];
      for(NSString *rowPath in group->children)if(![oldRows containsObject:rowPath])
        [self emitOutlineChild:rowPath index:[group->children indexOfObject:rowPath] added:YES node:group];
    }
    /* View-based rows may own native editor controls. Keep their accessible
     * controls available alongside the stock outline row objects. */
    for(NSView *child in [view subviews])[self scanView:child parent:group seen:seen];
    return;
  }
  BOOL secure=accessibleSecureField(view),text=NXTTigerAccessibleText(view),combo=accessibleCombo(view);
  if(accessibleImageWell(view)||([view isKindOfClass:[NSButton class]] && [(NSButton *)view isAccessibilityElement])||accessibleColorWell(view)||accessibleValueControl(view)||text||secure) {
    NSString *path=[NSString stringWithFormat:@"/org/a11y/atspi/accessible/%@_%llx",combo?@"combo":accessibleImageWell(view)?@"image":secure?@"password":text?@"text":accessibleColorWell(view)?@"colorwell":accessibleSlider(view)?@"slider":accessibleScroller(view)?@"scroller":accessibleStepper(view)?@"stepper":accessibleDatePicker(view)?@"date":accessibleProgress(view)?@"progress":@"button",(unsigned long long)(uintptr_t)view];
    NXTAccessibleNode *node=[self addObject:view path:path parent:parent->path];
    [seen addObject:path];[parent->children addObject:path];
    BOOL showing=![view isHiddenOrHasHiddenAncestor] && [[view window] isVisible];
    if(node->showing!=showing) {
      node->showing=showing;
      [self emitState:"showing" value:showing node:node];
      [self emitState:"visible" value:showing node:node];
    }
    if(accessibleDisclosure(view)){
      BOOL expanded=[(NSButton *)view nxsDisclosureExpanded];
      if(node->expanded!=expanded){
        node->expanded=expanded;[self emitState:"expanded" value:expanded node:node];
        [self emitState:"collapsed" value:!expanded node:node];
      }
      BOOL enabled=[(NSButton *)view isEnabled];
      if(node->enabledKnown&&node->lastEnabled!=enabled){
        [self emitState:"enabled" value:enabled node:node];[self emitState:"sensitive" value:enabled node:node];
      }
      node->enabledKnown=YES;node->lastEnabled=enabled;
    }
    if(combo){
      NSComboBox *control=(NSComboBox *)view;BOOL expanded=[control nxsComboExpanded];
      if(node->expanded!=expanded){
        node->expanded=expanded;[self emitState:"expanded" value:expanded node:node];
        [self emitState:"collapsed" value:!expanded node:node];
      }
      NSString *listPath=[path stringByAppendingString:@"/list"];
      BOOL hadList=nodes[listPath]!=nil;
      for(id part in [control accessibilityChildren]){
        if([part itemRow]==-1){
          NSString *arrowPath=[path stringByAppendingString:@"/arrow"];
          NXTAccessibleNode *arrow=[self addObject:part path:arrowPath parent:path];
          [seen addObject:arrowPath];[node->children addObject:arrowPath];
          if(arrow->showing!=showing){arrow->showing=showing;[self emitState:"showing" value:showing node:arrow];}
          BOOL enabled=[part isEnabled];
          if(arrow->enabledKnown&&arrow->lastEnabled!=enabled){[self emitState:"enabled" value:enabled node:arrow];[self emitState:"sensitive" value:enabled node:arrow];}
          arrow->lastEnabled=enabled;arrow->enabledKnown=YES;
        }else{
          NXTAccessibleNode *group=[self addObject:part path:listPath parent:path];
          [seen addObject:listPath];[node->children addObject:listPath];
          if(!group->showing){group->showing=YES;[self emitState:"showing" value:YES node:group];}
          for(id item in [part accessibilityChildren]){
            NSInteger row=[item itemRow];
            NSString *itemPath=[NSString stringWithFormat:@"%@/row_%ld",listPath,(long)row];
            NXTAccessibleNode *child=[self addObject:item path:itemPath parent:listPath];
            [seen addObject:itemPath];[group->children addObject:itemPath];
            BOOL itemVisible=!NSIsEmptyRect([item screenRect:YES]);
            if(child->showing!=itemVisible){child->showing=itemVisible;[self emitState:"showing" value:itemVisible node:child];}
            if(node->comboSelection!=[control indexOfSelectedItem]){
              if(row==node->comboSelection)[self emitState:"selected" value:NO node:child];
              if(row==[control indexOfSelectedItem])[self emitState:"selected" value:YES node:child];
            }
          }
        }
      }
      if(node->cached&&hadList!=expanded){
        GVariantBuilder props;g_variant_builder_init(&props,G_VARIANT_TYPE("a{sv}"));
        g_dbus_connection_emit_signal(bus,NULL,[node->path UTF8String],"org.a11y.atspi.Event.Object","ChildrenChanged",
          g_variant_new("(siiv@a{sv})",expanded?"add":"remove",1,0,[self reference:listPath],g_variant_builder_end(&props)),NULL);
      }
      node->comboSelection=[control indexOfSelectedItem];
      NSString *value=[control currentEditor]?[[control currentEditor] string]:[control stringValue];
      if(node->lastEntryText&&![node->lastEntryText isEqualToString:value]){
        GVariantBuilder props;g_variant_builder_init(&props,G_VARIANT_TYPE("a{sv}"));
        g_dbus_connection_emit_signal(bus,NULL,[node->path UTF8String],"org.a11y.atspi.Event.Object","PropertyChange",
          g_variant_new("(siiv@a{sv})","accessible-value",0,0,g_variant_new_string([value UTF8String]),g_variant_builder_end(&props)),NULL);
      }
      [self emitEntryTextChange:value node:node];
    }
    if(accessibleStepper(view)){
      for(int direction=1;direction>=0;--direction){
        NSString *arrowPath=[path stringByAppendingString:direction?@"/increment":@"/decrement"];
        NXTAccessibleStepperArrow *arrow=[[[NXTAccessibleStepperArrow alloc] initWithControl:(NSStepper *)view increment:direction] autorelease];
        NXTAccessibleNode *child=[self addObject:arrow path:arrowPath parent:path];
        [seen addObject:arrowPath];[node->children addObject:arrowPath];
        if(child->showing!=showing){
          child->showing=showing;
          [self emitState:"showing" value:showing node:child];[self emitState:"visible" value:showing node:child];
        }
      }
    }
    if(accessibleSearchField(view)){
      NSSearchField *search=(NSSearchField *)view;
      NSString *clearPath=[path stringByAppendingString:@"/clear"];
      BOOL hadClear=nodes[clearPath]!=nil,hasClear=NO;
      for(id button in [search accessibilityChildren]){
        BOOL clear=[button clearsSearch];hasClear|=clear;
        NSString *buttonPath=[path stringByAppendingString:clear?@"/clear":@"/search"];
        NXTAccessibleNode *child=[self addObject:button path:buttonPath parent:path];
        [seen addObject:buttonPath];[node->children addObject:buttonPath];
        if(child->showing!=showing){child->showing=showing;[self emitState:"showing" value:showing node:child];[self emitState:"visible" value:showing node:child];}
        BOOL enabled=[button isEnabled];
        if(child->enabledKnown&&child->lastEnabled!=enabled){[self emitState:"enabled" value:enabled node:child];[self emitState:"sensitive" value:enabled node:child];}
        child->lastEnabled=enabled;child->enabledKnown=YES;
      }
      if(node->cached&&hadClear!=hasClear){
        GVariantBuilder props;g_variant_builder_init(&props,G_VARIANT_TYPE("a{sv}"));
        g_dbus_connection_emit_signal(bus,NULL,[node->path UTF8String],"org.a11y.atspi.Event.Object","ChildrenChanged",
          g_variant_new("(siiv@a{sv})",hasClear?"add":"remove",[[search cell] searchButtonCell]?1:0,0,
            [self reference:clearPath],g_variant_builder_end(&props)),NULL);
      }
      NSText *editor=[search currentEditor];
      [self emitEntryTextChange:editor?[editor string]:[search stringValue] node:node];
    }
    if(accessibleColorWell(view)){
      NSString *value=[(NSColorWell *)view accessibilityValue]?:@"";
      if(node->lastColorValue&&![node->lastColorValue isEqualToString:value]){
        GVariantBuilder props;g_variant_builder_init(&props,G_VARIANT_TYPE("a{sv}"));
        g_dbus_connection_emit_signal(bus,NULL,[node->path UTF8String],"org.a11y.atspi.Event.Object","PropertyChange",
          g_variant_new("(siiv@a{sv})","accessible-value",0,0,g_variant_new_string([value UTF8String]),g_variant_builder_end(&props)),NULL);
      }
      NSString *saved=[value copy];[node->lastColorValue release];node->lastColorValue=saved;
    }
    if(accessibleImageWell(view)){
      NSString *name=[node name];
      if(node->lastImageName&&![node->lastImageName isEqual:name]){
        GVariantBuilder props;g_variant_builder_init(&props,G_VARIANT_TYPE("a{sv}"));
        g_dbus_connection_emit_signal(bus,NULL,[node->path UTF8String],"org.a11y.atspi.Event.Object","PropertyChange",
          g_variant_new("(siiv@a{sv})","accessible-name",0,0,g_variant_new_string([name UTF8String]),g_variant_builder_end(&props)),NULL);
      }
      [node->lastImageName release];node->lastImageName=[name copy];
      BOOL enabled=[(NSImageView *)view isEnabled];
      if(node->enabledKnown&&node->lastEnabled!=enabled){[self emitState:"enabled" value:enabled node:node];[self emitState:"sensitive" value:enabled node:node];}
      node->lastEnabled=enabled;node->enabledKnown=YES;
    }
    if(accessibleDatePicker(view)){
      BOOL enabled=[(NSDatePicker *)view isEnabled];
      if(node->enabledKnown&&node->lastEnabled!=enabled){
        [self emitState:"enabled" value:enabled node:node];[self emitState:"sensitive" value:enabled node:node];
      }
      node->lastEnabled=enabled;node->enabledKnown=YES;
    }
    if(accessibleValueControl(view)){
      double value=accessibleCurrentValue(view);
      if(node->valueKnown&&node->lastValue!=value&&!(isnan(node->lastValue)&&isnan(value))){
        GVariantBuilder props;g_variant_builder_init(&props,G_VARIANT_TYPE("a{sv}"));
        g_dbus_connection_emit_signal(bus,NULL,[node->path UTF8String],"org.a11y.atspi.Event.Object","PropertyChange",
          g_variant_new("(siiv@a{sv})","accessible-value",0,0,g_variant_new_double(value),g_variant_builder_end(&props)),NULL);
      }
      node->lastValue=value;node->valueKnown=YES;
    }
    if(secure){
      BOOL enabled=[(NSSecureTextField *)view isEnabled];
      if(node->enabledKnown&&node->lastEnabled!=enabled){
        [self emitState:"enabled" value:enabled node:node];[self emitState:"sensitive" value:enabled node:node];
      }
      node->enabledKnown=YES;node->lastEnabled=enabled;
    }
    BOOL focused=showing && ((text||secure)?NXTTigerTextFocused(view):nativeAccessibilityFocused(view));
    if(node->focused!=focused) {
      node->focused=focused;
      [self emitState:"focused" value:focused node:node];
    }
    return;
  }
  if(accessibleSegmentGroup(view)){
    NSSegmentedControl *control=(NSSegmentedControl *)view;
    NSString *groupPath=[NSString stringWithFormat:@"/org/a11y/atspi/accessible/segments_%llx",(unsigned long long)(uintptr_t)view];
    NXTAccessibleNode *group=[self addObject:control path:groupPath parent:parent->path];
    [seen addObject:groupPath];[parent->children addObject:groupPath];
    for(NSInteger i=0;i<[control segmentCount];i++){
      NSString *path=[NSString stringWithFormat:@"%@/segment_%ld",groupPath,(long)i];
      NXTAccessibleSegmentCell *choice=[[[NXTAccessibleSegmentCell alloc] initWithControl:control index:i] autorelease];
      NXTAccessibleNode *node=[self addObject:choice path:path parent:groupPath];
      [seen addObject:path];[group->children addObject:path];
      BOOL showing=![view isHiddenOrHasHiddenAncestor]&&[[view window] isVisible];
      if(node->showing!=showing){node->showing=showing;[self emitState:"showing" value:showing node:node];[self emitState:"visible" value:showing node:node];}
      BOOL focused=showing&&[choice isAccessibilityFocused];
      if(node->focused!=focused){node->focused=focused;[self emitState:"focused" value:focused node:node];}
    }
    return;
  }
  if(accessibleRadioMatrix(view)) {
    for(NSButtonCell *cell in [(NSMatrix *)view cells]) {
      if(![cell isKindOfClass:[NSButtonCell class]]||[cell image]!=[NSImage imageNamed:@"NSRadioButton"])continue;
      NSString *path=[NSString stringWithFormat:@"/org/a11y/atspi/accessible/radio_%llx",(unsigned long long)(uintptr_t)cell];
      NXTAccessibleRadioCell *choice=[[[NXTAccessibleRadioCell alloc] initWithMatrix:(NSMatrix *)view cell:cell] autorelease];
      NXTAccessibleNode *node=[self addObject:choice path:path parent:parent->path];
      [seen addObject:path];[parent->children addObject:path];
      BOOL showing=![view isHiddenOrHasHiddenAncestor]&&[[view window] isVisible];
      if(node->showing!=showing){node->showing=showing;[self emitState:"showing" value:showing node:node];[self emitState:"visible" value:showing node:node];}
      BOOL focused=showing&&[choice isAccessibilityFocused];
      if(node->focused!=focused){node->focused=focused;[self emitState:"focused" value:focused node:node];}
    }
    return;
  }
  for(NSView *child in [view subviews])[self scanView:child parent:parent seen:seen];
}
- (void)tick:(NSTimer *)unused {
  if(updating)return;updating=YES;
  @try {
    if(!bus) {
      BOOL visible=NO;
      for(NSWindow *window in [NSApp windows])if([window isVisible] && containsAccessibleButton([window contentView])){visible=YES;break;}
      NSTimeInterval now=[[NSProcessInfo processInfo] systemUptime];
      if(!visible || now<retryBusAt)return;
      if(![self connectBus]){retryBusAt=now+2;return;}
    }
    BOOL newRoot=nodes[rootPath]==nil;
    NXTAccessibleNode *root=[self addObject:NSApp path:rootPath parent:nil];
    NSMutableSet *seen=[NSMutableSet setWithObject:rootPath];
    for(NSWindow *window in [NSApp windows])if([window isVisible]) {
      NSString *path=[NSString stringWithFormat:@"/org/a11y/atspi/accessible/window_%llx",(unsigned long long)(uintptr_t)window];
      NXTAccessibleNode *node=[self addObject:window path:path parent:rootPath];
      [self scanView:[window contentView] parent:node seen:seen];
      if([node->children count]){[seen addObject:path];[root->children addObject:path];}
    }
    for(NSString *path in [nodes allKeys])if(![seen containsObject:path]) {
      NXTAccessibleNode *node=nodes[path];
      if(node->cached)g_dbus_connection_emit_signal(bus,NULL,cachePath,cacheInterface,"RemoveAccessible",
        g_variant_new("(@(so))",[self reference:path]),NULL);
      for(unsigned i=0;i<sizeof(node->registrations)/sizeof(*node->registrations);i++)if(node->registrations[i])g_dbus_connection_unregister_object(bus,node->registrations[i]);
      [nodes removeObjectForKey:path];
    }
    for(NXTAccessibleNode *node in [nodes allValues])if(!node->cached) {
      node->cached=YES;
      g_dbus_connection_emit_signal(bus,NULL,cachePath,cacheInterface,"AddAccessible",
        g_variant_new("(@(" CACHE_ITEM "))",[self cacheItem:node]),NULL);
    }
    if(newRoot)g_dbus_connection_call(bus,"org.a11y.atspi.Registry",[rootPath UTF8String],"org.a11y.atspi.Socket","Embed",
        g_variant_new("(@(so))",[self reference:rootPath]),NULL,G_DBUS_CALL_FLAGS_NONE,5000,NULL,NULL,NULL);
    for(unsigned i=0;i<64 && g_main_context_pending(NULL);i++)g_main_context_iteration(NULL,FALSE);
  } @finally {updating=NO;}
}
- (void)setActive:(BOOL)active {
  if(active && !timer) {
    timer=[[NSTimer scheduledTimerWithTimeInterval:.06 target:self selector:@selector(tick:) userInfo:nil repeats:YES] retain];
    [[NSRunLoop currentRunLoop] addTimer:timer forMode:NSModalPanelRunLoopMode];
    [[NSRunLoop currentRunLoop] addTimer:timer forMode:NSEventTrackingRunLoopMode];
  } else if(!active) {
    [timer invalidate];[timer release];timer=nil;
    if(paneAccessibilityStatus){g_object_unref(paneAccessibilityStatus);paneAccessibilityStatus=NULL;}
    if(bus) {
      if(cacheRegistration)g_dbus_connection_unregister_object(bus,cacheRegistration);
      cacheRegistration=0;
      for(NXTAccessibleNode *node in [nodes allValues])for(unsigned i=0;i<sizeof(node->registrations)/sizeof(*node->registrations);i++)
        if(node->registrations[i])g_dbus_connection_unregister_object(bus,node->registrations[i]);
      [nodes removeAllObjects];g_dbus_connection_close(bus,NULL,NULL,NULL);g_object_unref(bus);bus=NULL;
    }
    if(interfaces){g_dbus_node_info_unref(interfaces);interfaces=NULL;}
    if(readOnlyValueInterfaces){g_dbus_node_info_unref(readOnlyValueInterfaces);readOnlyValueInterfaces=NULL;}
  }
}
- (void)dealloc {[self setActive:NO];[nodes release];[super dealloc];}
@end
