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

static BOOL accessibleSlider(id object)
{
  return [object isKindOfClass:[NSSlider class]]&&[object isAccessibilityElement];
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

static BOOL nativeAccessibilityFocused(id object)
{
  return [object respondsToSelector:@selector(isAccessibilityFocused)]&&[object isAccessibilityFocused];
}

static BOOL accessibleValueControl(id object)
{
  return accessibleSlider(object)||accessibleScroller(object);
}

static BOOL accessibleChoice(id object)
{
  return [object isKindOfClass:[NSButton class]]||[object isKindOfClass:[NXTAccessibleRadioCell class]]||accessibleValueControl(object)||accessibleSegmentGroup(object)||[object isKindOfClass:[NXTAccessibleSegmentCell class]];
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
static const char *valueInterface="org.a11y.atspi.Value";
static const char *textInterface="org.a11y.atspi.Text";
static const char *editableTextInterface="org.a11y.atspi.EditableText";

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
"<interface name='org.a11y.atspi.Component'>"
"<method name='GetExtents'><arg type='u' direction='in'/><arg type='(iiii)' direction='out'/></method>"
"<method name='GrabFocus'><arg type='b' direction='out'/></method>"
"</interface>"
"<interface name='org.a11y.atspi.Value'>"
"<property name='MinimumValue' type='d' access='read'/>"
"<property name='MaximumValue' type='d' access='read'/>"
"<property name='MinimumIncrement' type='d' access='read'/>"
"<property name='CurrentValue' type='d' access='readwrite'/>"
"<property name='Text' type='s' access='read'/>"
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
  guint registrations[6];
  BOOL focused;
  BOOL showing;
  BOOL cached;
}
- (NSUInteger)role;
- (NSString *)name;
- (NSArray *)actions;
@end

@implementation NXTAccessibleNode
- (void)dealloc { [object release];[path release];[parent release];[children release];[super dealloc]; }
- (NSUInteger)role {
  if(NXTTigerAccessibleText(object))return [object isKindOfClass:[NSTextField class]]?ATSPI_ROLE_ENTRY:ATSPI_ROLE_TEXT;
  if(accessibleSlider(object))return ATSPI_ROLE_SLIDER;
  if(accessibleScroller(object))return ATSPI_ROLE_SCROLL_BAR;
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
  if(NXTTigerAccessibleText(object))return NXTTigerTextName(object);
  if(accessibleSegmentGroup(object))return @"Segments";
  if(accessibleScroller(object))return [object toolTip]?:@"Scroll bar";
  if(accessibleSlider(object))return [object accessibilityLabel]?:([object toolTip]?:@"Slider");
  if ([object respondsToSelector:@selector(title)])return [object title]?:@"";
  return [[NSProcessInfo processInfo] processName];
}
- (NSArray *)actions {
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
  GDBusNodeInfo *interfaces;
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
    if (!strcmp(name,"Description"))return g_variant_new_string("");
    if (!strcmp(name,"Parent"))return [node->bridge reference:node->parent];
    if (!strcmp(name,"ChildCount"))return g_variant_new_int32((gint)[node->children count]);
    if (!strcmp(name,"Locale"))return g_variant_new_string("C");
    if (!strcmp(name,"AccessibleId"))return g_variant_new_string([node->path UTF8String]);
  } else if (!strcmp(interface,actionInterface) && !strcmp(name,"NActions"))
    return g_variant_new_int32((gint)[[node actions] count]);
  else if (!strcmp(interface,applicationInterface)) {
    if (!strcmp(name,"ToolkitName"))return g_variant_new_string("GNUstep");
    if (!strcmp(name,"Version"))return g_variant_new_string("0.32");
    if (!strcmp(name,"AtspiVersion"))return g_variant_new_string("2.0");
    if (!strcmp(name,"Id"))return g_variant_new_int32([node->bridge applicationID]);
  }
  if (!strcmp(interface,valueInterface)&&accessibleValueControl(node->object)) {
    id control=node->object;BOOL scroll=accessibleScroller(control);
    double minimum=scroll?0.:[control minValue],maximum=scroll?1.:[control maxValue];
    double current=scroll?[control floatValue]:[control doubleValue];
    if(!strcmp(name,"MinimumValue"))return g_variant_new_double(minimum);
    if(!strcmp(name,"MaximumValue"))return g_variant_new_double(maximum);
    if(!strcmp(name,"MinimumIncrement"))return g_variant_new_double(scroll?.025:(maximum-minimum)/20.);
    if(!strcmp(name,"CurrentValue"))return g_variant_new_double(current);
    if(!strcmp(name,"Text"))return g_variant_new_string([[NSString stringWithFormat:@"%g",current] UTF8String]);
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
  if(!strcmp(interface,valueInterface)&&!strcmp(name,"CurrentValue")&&accessibleScroller(node->object))
    return [node->object nxsAccessibilitySetValue:g_variant_get_double(value)];
  if(!strcmp(interface,valueInterface)&&!strcmp(name,"CurrentValue")&&accessibleSlider(node->object)){
    NSSlider *slider=node->object;double newValue=g_variant_get_double(value);
    if(![slider isEnabled]||!isfinite(newValue)||newValue<[slider minValue]||newValue>[slider maxValue])return FALSE;
    [slider accessibilitySetValue:@(newValue) forAttribute:NSAccessibilityValueAttribute];return TRUE;
  }
  return FALSE;
}

static void state_bit(guint32 states[2],unsigned state) { states[state/32]|=1U<<(state%32); }

static GVariant *nodeStates(NXTAccessibleNode *node)
{
  guint32 bits[2]={0,0};
  BOOL button=accessibleChoice(node->object),text=NXTTigerAccessibleText(node->object);
  BOOL control=button||text;
  if (!control || ![node->object isHiddenOrHasHiddenAncestor])state_bit(bits,ATSPI_STATE_VISIBLE);
  if (!control || (![node->object isHiddenOrHasHiddenAncestor] && [[node->object window] isVisible]))
    state_bit(bits,ATSPI_STATE_SHOWING);
  BOOL enabled=!control||([node->object isKindOfClass:[NSTextView class]]?YES:[node->object isEnabled]);
  if(enabled){state_bit(bits,ATSPI_STATE_ENABLED);state_bit(bits,ATSPI_STATE_SENSITIVE);}
  if(text){
    state_bit(bits,[node->object isKindOfClass:[NSTextField class]]?ATSPI_STATE_SINGLE_LINE:ATSPI_STATE_MULTI_LINE);
    if(enabled&&[node->object isSelectable])state_bit(bits,ATSPI_STATE_FOCUSABLE);
    if(NXTTigerTextEditable(node->object))state_bit(bits,ATSPI_STATE_EDITABLE);
    if(NXTTigerTextFocused(node->object))state_bit(bits,ATSPI_STATE_FOCUSED);
  }
  if (button) {
    if(accessibleScroller(node->object)){
      NSRect frame=[node->object frame];
      state_bit(bits,NSWidth(frame)>NSHeight(frame)?ATSPI_STATE_HORIZONTAL:ATSPI_STATE_VERTICAL);
    }else state_bit(bits,ATSPI_STATE_FOCUSABLE);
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
  if(NXTTigerAccessibleText(node->object)){
    g_variant_builder_add(&b,"s",componentInterface);g_variant_builder_add(&b,"s",textInterface);
    if(NXTTigerTextEditable(node->object))g_variant_builder_add(&b,"s",editableTextInterface);
  }else if ([node role]==ATSPI_ROLE_PUSH_BUTTON || [node role]==ATSPI_ROLE_CHECK_BOX || [node role]==ATSPI_ROLE_RADIO_BUTTON || [node role]==ATSPI_ROLE_COMBO_BOX) {
    g_variant_builder_add(&b,"s",actionInterface);
    g_variant_builder_add(&b,"s",componentInterface);
  } else if ([node role]==ATSPI_ROLE_SLIDER||[node role]==ATSPI_ROLE_SCROLL_BAR){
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
  if (([view isKindOfClass:[NSButton class]] && [(NSButton *)view isAccessibilityElement])||accessibleValueControl(view)||accessibleSegmentGroup(view)||NXTTigerAccessibleText(view))return YES;
  if (accessibleRadioMatrix(view))return YES;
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
      else if (!strcmp(name,"GetRoleName") || !strcmp(name,"GetLocalizedRoleName"))
        result=g_variant_new("(s)",NXTTigerAccessibleText(node->object)?([node role]==ATSPI_ROLE_ENTRY?"entry":"text"):button?([node role]==ATSPI_ROLE_CHECK_BOX?"check box":[node role]==ATSPI_ROLE_RADIO_BUTTON?"radio button":[node role]==ATSPI_ROLE_COMBO_BOX?"combo box":[node role]==ATSPI_ROLE_SLIDER?"slider":[node role]==ATSPI_ROLE_SCROLL_BAR?"scroll bar":[node role]==ATSPI_ROLE_PANEL?"panel":"push button"):[node role]==ATSPI_ROLE_FRAME?"frame":"application");
      else if (!strcmp(name,"GetState")) {
        result=g_variant_new("(@au)",nodeStates(node));
      } else if (!strcmp(name,"GetInterfaces")) {
        result=g_variant_new("(@as)",nodeInterfaces(node));
      } else if (!strcmp(name,"GetApplication"))result=g_variant_new("(@(so))",[node->bridge reference:rootPath]);
      else if (!strcmp(name,"GetAttributes")) {GVariantBuilder b;g_variant_builder_init(&b,G_VARIANT_TYPE("a{ss}"));result=g_variant_new("(a{ss})",&b);}
      else if (!strcmp(name,"GetRelationSet")) {GVariantBuilder b;g_variant_builder_init(&b,G_VARIANT_TYPE("a(ua(so))"));result=g_variant_new("(a(ua(so)))",&b);}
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
          if(accepted&&accessibleScroller(node->object))accepted=[node->object nxsAccessibilityLine:index==0];
          else if(accepted&&accessibleSlider(node->object)){
            NSSlider *slider=node->object;
            accepted=index==0?[slider accessibilityPerformIncrement]:[slider accessibilityPerformDecrement];
          }else if(accepted)accepted=(index==0?[node->object accessibilityPerformPress]:[node->object accessibilityPerformShowMenu]);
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
    else if (!strcmp(interface,componentInterface) && (button||NXTTigerAccessibleText(node->object))) {
      id view=node->object;BOOL matrixCell=[view isKindOfClass:[NXTAccessibleRadioCell class]]||[view isKindOfClass:[NXTAccessibleSegmentCell class]];
      if(!strcmp(name,"GrabFocus"))result=g_variant_new("(b)",matrixCell?[view grabFocus]:[[view window] makeFirstResponder:view]);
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
  g_object_unref(desktop);
  if(!reply){g_clear_error(&error);return NO;}
  const char *value;g_variant_get(reply,"(&s)",&value);
  bus=g_dbus_connection_new_for_address_sync(value,flags,NULL,NULL,&error);g_variant_unref(reply);
  if(!bus){g_clear_error(&error);return NO;}
  g_dbus_connection_set_exit_on_close(bus,FALSE);
  interfaces=g_dbus_node_info_new_for_xml(xml,&error);
  if(!interfaces){g_clear_error(&error);g_object_unref(bus);bus=NULL;return NO;}
  cacheRegistration=g_dbus_connection_register_object(bus,cachePath,
    g_dbus_node_info_lookup_interface(interfaces,cacheInterface),&cacheVtable,self,NULL,&error);
  if(!cacheRegistration) {
    g_clear_error(&error);g_dbus_node_info_unref(interfaces);interfaces=NULL;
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
    const char *names[]={accessibleInterface,accessibleChoice(object)&&!accessibleSegmentGroup(object)?actionInterface:
      ([path isEqual:rootPath]?applicationInterface:NULL),accessibleChoice(object)||NXTTigerAccessibleText(object)?componentInterface:NULL,
      accessibleValueControl(object)?valueInterface:NULL,NXTTigerAccessibleText(object)?textInterface:NULL,
      NXTTigerAccessibleText(object)?editableTextInterface:NULL};
    for(unsigned i=0;i<6;i++)if(names[i]) {
      GDBusInterfaceInfo *info=g_dbus_node_info_lookup_interface(interfaces,names[i]);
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
- (void)scanView:(NSView *)view parent:(NXTAccessibleNode *)parent seen:(NSMutableSet *)seen {
  BOOL text=NXTTigerAccessibleText(view);
  if(([view isKindOfClass:[NSButton class]] && [(NSButton *)view isAccessibilityElement])||accessibleValueControl(view)||text) {
    NSString *path=[NSString stringWithFormat:@"/org/a11y/atspi/accessible/%@_%llx",text?@"text":accessibleSlider(view)?@"slider":accessibleScroller(view)?@"scroller":@"button",(unsigned long long)(uintptr_t)view];
    NXTAccessibleNode *node=[self addObject:view path:path parent:parent->path];
    [seen addObject:path];[parent->children addObject:path];
    BOOL showing=![view isHiddenOrHasHiddenAncestor] && [[view window] isVisible];
    if(node->showing!=showing) {
      node->showing=showing;
      [self emitState:"showing" value:showing node:node];
      [self emitState:"visible" value:showing node:node];
    }
    BOOL focused=showing && (text?NXTTigerTextFocused(view):nativeAccessibilityFocused(view));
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
      for(unsigned i=0;i<6;i++)if(node->registrations[i])g_dbus_connection_unregister_object(bus,node->registrations[i]);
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
  } else if(!active) {
    [timer invalidate];[timer release];timer=nil;
    if(bus) {
      if(cacheRegistration)g_dbus_connection_unregister_object(bus,cacheRegistration);
      cacheRegistration=0;
      for(NXTAccessibleNode *node in [nodes allValues])for(unsigned i=0;i<6;i++)
        if(node->registrations[i])g_dbus_connection_unregister_object(bus,node->registrations[i]);
      [nodes removeAllObjects];g_dbus_connection_close(bus,NULL,NULL,NULL);g_object_unref(bus);bus=NULL;
    }
    if(interfaces){g_dbus_node_info_unref(interfaces);interfaces=NULL;}
  }
}
- (void)dealloc {[self setActive:NO];[nodes release];[super dealloc];}
@end
