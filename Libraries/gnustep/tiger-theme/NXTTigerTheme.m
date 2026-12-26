/* Tiger push-button drawing and session theme state. GPL-2.0-or-later. */
#import <AppKit/AppKit.h>
#import <objc/runtime.h>
#import <GNUstepGUI/GSTheme.h>
#import <GNUstepGUI/GSDisplayServer.h>
#import <GNUstepGUI/GSFontInfo.h>
#import <GNUstepGUI/GSPasteboardServer.h>
#include <dlfcn.h>
#include <fontconfig/fontconfig.h>
#import "TigerPushButton.h"
#import "Fitted/CheckboxRenderer.h"
#import "Fitted/PopupRenderer.h"
#import "Fitted/SliderRenderer.h"
#import "Fitted/SegmentRenderer.h"
#import "Fitted/TabViewRenderer.h"
#include <limits.h>
#import "Fitted/FieldRenderer.h"
#import "Fitted/ComboRenderer.h"
#import "Fitted/DisclosureRenderer.h"
#import "Fitted/SearchRenderer.h"
#import "Fitted/TokenRenderer.h"
#import "Fitted/CapComposition.h"
#import "Fitted/AreaRenderer.h"
#import "Fitted/ScrollerRenderer.h"
#import "Fitted/CompactScrollerRenderer.h"
#import "Fitted/StepperRenderer.h"
#import "Fitted/ProgressRenderer.h"
#import "Fitted/SpinnerRenderer.h"
#import "Fitted/LevelRenderer.h"
#import "Fitted/RoundedFill.h"
#import "Fitted/DatePickerRenderer.h"
#import "Fitted/SquareBezel.h"
#import "Fitted/ImageWellRenderer.h"
#import "Fitted/ColorWellRenderer.h"
#import "Fitted/MenuSurface.h"
#import "Fitted/CheckboxFocus.h"
#import "Fitted/CaptionLayer.h"
#import "Fitted/RoundedLayer.h"
#import "NXTTigerAccessibility.h"
#include <math.h>
#include <string.h>
#include <stdio.h>

@interface NSSearchFieldCell (NXTTigerSearchGeometry)
- (CGFloat)nxsSearchTextHeight;
@end
@interface NSPopUpButtonCell (NXTTigerSearchMenu)
- (BOOL)nxsIsSearchMenu;
@end

@interface NSTextView (NXTTigerFieldCaret)
- (BOOL)nxsSecureCapsLockVisible;
@end

@interface NSSecureTextFieldCell (NXTTigerSecureHost)
- (NSTextView *)nxsSecureEditorInView:(NSView *)host;
- (NSInteger)nxsTigerCaretXInField:(NSView *)field;
- (NSRect)nxsTigerCaretRectInTextArea:(NSView *)area;
@end

/* The stock NSTabView computes ownership through the same layout and
 * renderer used by the independent native case registrations. */
@interface NSTabView (NXTTigerPaneHost)
- (BOOL)nxsUsesDefaultPaneFont;
- (void)nxsUpdatePaneTheme;
- (NSTabViewItem *)nxsFocusedPaneItem;
- (NSTabViewItem *)nxsPressedPaneItem;
- (BOOL)nxsPaneHasKeyboardFocus;
- (NSTabViewItem *)nxsPaneCommittedFrom;
- (void)nxsUpdatePaneToolTips:(NSArray *)specifications;
@end
@interface NSTabViewItem (NXTTigerPaneHost)
- (BOOL)_isTabEnabled;
- (void)nxsSetPaneTabRect:(NSRect)rect;
- (NSRect)nxsTokenCaretRectInField:(NSView *)field;
@end

@interface NSTokenFieldCell (NXTTigerTokenDragGeometry)
- (NSRect)nxsDragCaretRectForBounds:(NSRect)bounds;
@end

@interface NXTTigerTheme : GSTheme
{
  BOOL active;
  BOOL didReadTheme;
  BOOL workspaceOwner;
  NSTimer *themeTimer;
  NSString *themeMarkerPath;
  NSString *themeMarker;
  NSTimeInterval nextThemeRetry;
  NSTimer *pulseTimer;
  NSHashTable *defaultViews;
  NSButton *trackingButton;
  NSFont *regularCaptionFont;
  NSFont *smallCaptionFont;
  NSCharacterSet *regularUnsupportedCharacters;
  NSCharacterSet *smallUnsupportedCharacters;
  NSButtonCell *fittedCaptionCell;
  NXTTigerAccessibility *accessibility;
}
- (BOOL)active;
- (void)readInitialTheme;
- (BOOL)setActive:(BOOL)value;
- (void)refresh;
- (BOOL)supportsButton:(NSCell *)cell style:(NSInteger)style;
- (id)checkboxThemeForCell:(NSCell *)cell;
- (BOOL)supportsCheckbox:(NSCell *)cell;
- (BOOL)supportsDisclosure:(NSCell *)cell;
- (BOOL)supportsPopup:(NSCell *)cell;
- (id)fieldThemeForCell:(NSTextFieldCell *)cell;
- (BOOL)secureFieldFitsContents:(NSSecureTextFieldCell *)cell;
- (id)comboThemeForCell:(NSComboBoxCell *)cell;
- (id)searchFieldThemeForCell:(NSSearchFieldCell *)cell;
- (id)tokenThemeForCell:(NSTokenFieldCell *)cell;
- (id)textAreaThemeForView:(NSScrollView *)view;
- (id)scrollerThemeForView:(NSScroller *)view;
- (NSSize)buttonSize:(NSButtonCell *)cell content:(NSSize)content;
- (NSAttributedString *)buttonTitle:(NSAttributedString *)title cell:(NSButtonCell *)cell;
- (NSRect)buttonContentRect:(NSButtonCell *)cell bounds:(NSRect)bounds;
- (NSRect)buttonHitRect:(NSButtonCell *)cell bounds:(NSRect)bounds flipped:(BOOL)flipped;
- (void)setTrackingButton:(NSButton *)button;
@end

extern NSString *GSSessionServiceName(NSString *) __attribute__((weak));

@interface NSWindow (NXSAquaButtonWindow)
- (BOOL)nxsAquaButtonWindowActive;
- (NSColor *)nxsAquaButtonBackgroundColor;
- (BOOL)nxsComboPopup;
@end

@interface NSOutlineView (NXTTigerDisclosureLayout)
- (void)nxsRefreshDisclosureGeometry;
@end

@interface NSGraphicsContext (NXSAquaBacking)
- (BOOL)GSBackingAlignedRect:(NSRect)rect result:(NSRect *)result;
- (NSDictionary *)GSReadRectAtBackingScale:(NSRect)rect;
@end

@interface NSCell (NXTTigerCaptionAttributes)
- (NSDictionary *)_nonAutoreleasedTypingAttributes;
@end

@interface GSDisplayServer (NXTTigerTranslucency)
- (BOOL)supportsDitheredSurfaceShadows;
@end

@interface NSSegmentedCell (NXTTigerSegments)
- (NSInteger)nxsHighlightedSegment;
- (NSInteger)nxsKeySegment;
@end
@interface NSWindow (NXTTokenCompletionGeometry)
- (NSRect)nxsRectangularPopupPanelRect;
@end

@interface NSMenuView (NXTTigerPopupSurface)
- (NSSize)nxsAquaPopupPanelSize;
@end

@interface NSPopUpButtonCell (NXTTigerPopupArrow)
- (NSImage *)_currentArrowImage;
@end

static BOOL embeddedWindow(NSWindow *window)
{
  return [window respondsToSelector:@selector(nxsAquaButtonWindowActive)];
}

static BOOL activeButtonWindow(NSWindow *window)
{
  return embeddedWindow(window) ? [window nxsAquaButtonWindowActive] : [window isKeyWindow];
}

static BOOL comboListWindow(NSWindow *window)
{
  return [window respondsToSelector:@selector(nxsComboPopup)]&&[window nxsComboPopup];
}

static NSString *sessionThemeMarkerPath(void)
{
  NSDictionary *environment = [[NSProcessInfo processInfo] environment];
  NSString *runtime = [environment objectForKey:@"XDG_RUNTIME_DIR"];
  NSString *session = [environment objectForKey:@"NEXTSPACE_SESSION_ID"];
  if (![runtime isAbsolutePath] || ![session length] || ![session isEqual:[session lastPathComponent]]) return nil;
  return [runtime stringByAppendingPathComponent:[@"nextspace-theme-" stringByAppendingString:session]];
}

/* SystemKit is built after the toolkit themes. Resolve the same session
 * settings API when the desktop runtime is present, including embedded hosts. */
static NSDictionary *requestTheme(void)
{
  typedef NSDictionary *(*Request)(NSDictionary *);
  static Request request;
  if (!request) {
    request = (Request)dlsym(RTLD_DEFAULT, "OSERequestSessionSettings");
    if (!request) {
      void *systemKit = dlopen("libSystemKit.so", RTLD_LAZY | RTLD_LOCAL);
      if (systemKit) request = (Request)dlsym(systemKit,"OSERequestSessionSettings");
    }
  }
  return request ? request(@{@"action":@"theme"}) : nil;
}

static BOOL returnImage(NSButtonCell *cell)
{
  return [cell image] == [NSImage imageNamed:@"common_ret"] &&
         [[cell keyEquivalent] isEqualToString:@"\r"];
}

static BOOL suppliedButtonImage(NSButtonCell *cell)
{
  return [cell image] && [cell imagePosition] != NSNoImage && !returnImage(cell);
}

static BOOL smallButton(NSCell *cell)
{
  return [cell controlSize] != NSControlSizeRegular;
}

static BOOL plainRegularCaption(NSButtonCell *cell)
{
  if (smallButton(cell) ||
      fabs([[cell font] pointSize]-[NSFont systemFontSize])>=.01 ||
      ![[[cell font] fontName] isEqual:[[NSFont systemFontOfSize:[NSFont systemFontSize]] fontName]]) return NO;
  // The fitted caption is only for a stock title. Applications can supply
  // attributed captions, in which case the normal AppKit text path owns it.
  NSDictionary *attributes=[cell _nonAutoreleasedTypingAttributes];
  NSAttributedString *plain=[[[NSAttributedString alloc] initWithString:[cell title] attributes:attributes] autorelease];
  [attributes release];
  return [[cell attributedTitle] isEqualToAttributedString:plain];
}

static BOOL usesFittedCaption(NSButtonCell *cell)
{
  return !suppliedButtonImage(cell) && [[cell title] isEqualToString:@"Cancel"] && plainRegularCaption(cell);
}

static NSRect fromTigerRect(NXTTigerRect rect, NSRect bounds, BOOL flipped)
{
  CGFloat y = flipped ? rect.y : NSMaxY(bounds)-(rect.y-NSMinY(bounds))-rect.height;
  return NSMakeRect(rect.x, y, rect.width, rect.height);
}

static BOOL radioCell(NSButtonCell *cell)
{
  return [cell image]==[NSImage imageNamed:@"NSRadioButton"];
}

static void invalidateControls(NSView *view, NXTTigerTheme *theme)
{
  if([view isKindOfClass:[NSTabView class]]&&[view respondsToSelector:@selector(nxsUpdatePaneTheme)])
    [(NSTabView *)view nxsUpdatePaneTheme];
  if([view isKindOfClass:[NSTokenField class]]&&[view respondsToSelector:@selector(nxsTokenThemeDidChange)])
    [view performSelector:@selector(nxsTokenThemeDidChange)];

  if ([view isKindOfClass:[NSButton class]]) {
    NSButtonCell *cell = [(NSButton *)view cell];
    if ([theme supportsButton:cell style:[cell bezelStyle]] || [theme supportsCheckbox:cell] || [theme supportsPopup:cell] || [theme supportsDisclosure:cell]) {
      [view setNeedsDisplay:YES];
      if([theme supportsDisclosure:cell]&&[view superview])
        [[view superview] setNeedsDisplayInRect:[view convertRect:NSInsetRect([view bounds],-3,-3) toView:[view superview]]];
      if ([view respondsToSelector:@selector(invalidateIntrinsicContentSize)])
        [view performSelector:@selector(invalidateIntrinsicContentSize)];
    }
  }
  if ([view isKindOfClass:[NSMatrix class]]) {
    for (NSCell *cell in [(NSMatrix *)view cells])
      if ([theme supportsCheckbox:cell]||[theme supportsDisclosure:cell]) { [view setNeedsDisplay:YES]; break; }
  }
  if([view isKindOfClass:[NSColorWell class]]||[view isKindOfClass:[NSLevelIndicator class]]||[view isKindOfClass:[NSDatePicker class]]||[view isKindOfClass:[NSProgressIndicator class]]||[view isKindOfClass:[NSStepper class]]||[view isKindOfClass:[NSSlider class]]||[view isKindOfClass:[NSSegmentedControl class]]||
     ([view isKindOfClass:[NSImageView class]]&&[[(NSImageView *)view cell] class]==[NSImageCell class])||
     ([view isKindOfClass:[NSComboBox class]]&&[theme comboThemeForCell:[(NSComboBox *)view cell]])||
     [view isKindOfClass:[NSTokenField class]]||
     ([view isKindOfClass:[NSTextField class]]&&[theme fieldThemeForCell:[(NSTextField *)view cell]])||
     ([view isKindOfClass:[NSSearchField class]]&&[theme searchFieldThemeForCell:[(NSSearchField *)view cell]])){
    [view setNeedsDisplay:YES];
    if([view superview])[[view superview] setNeedsDisplayInRect:
      [view convertRect:NSInsetRect([view bounds],-4,-4) toView:[view superview]]];
  }
  if([view isKindOfClass:[NSOutlineView class]]){
    [(NSOutlineView *)view nxsRefreshDisclosureGeometry];[view setNeedsDisplay:YES];
  }
  if([view isKindOfClass:[NSScrollView class]]){
    [(NSScrollView *)view tile];[view setNeedsDisplay:YES];
  }else if([view isKindOfClass:[NSScroller class]]&&![view.superview isKindOfClass:[NSScrollView class]]){
    [view setFrame:[view frame]];[view setNeedsDisplay:YES];
  }
  for (NSView *child in [view subviews]) invalidateControls(child, theme);
}

static NSColor *rgb(CGFloat red, CGFloat green, CGFloat blue, CGFloat alpha)
{
  return [NSColor colorWithDeviceRed:red green:green blue:blue alpha:alpha];
}

static NSImage *fittedCancelImage(int width,int height,int numerator,int denominator,
                                  NSInteger pixelWidth,NSInteger pixelHeight,NSSize size,
                                  NSData *backing,BOOL held,BOOL disabled,BOOL focused)
{
  NSBitmapImageRep *bitmap=[[[NSBitmapImageRep alloc]
    initWithBitmapDataPlanes:NULL pixelsWide:pixelWidth pixelsHigh:pixelHeight
    bitsPerSample:8 samplesPerPixel:4 hasAlpha:YES isPlanar:NO
    colorSpaceName:NSDeviceRGBColorSpace bytesPerRow:pixelWidth*4 bitsPerPixel:32] autorelease];
  bool (*raster)(int,int,int,int,const uint8_t *,int,int,uint8_t *)=
    disabled?NXTTigerRasterDisabledCancel:held?NXTTigerRasterHeldCancel:
    focused?NXTTigerRasterFocusedCancel:NXTTigerRasterFittedCancel;
  if(!bitmap || !raster(width,height,numerator,denominator,
       [backing bytes],(int)pixelWidth,(int)pixelHeight,[bitmap bitmapData]))return nil;
  [bitmap setSize:size];
  NSImage *image=[[[NSImage alloc] initWithSize:size] autorelease];
  [image setCacheMode:NSImageCacheNever];[image addRepresentation:bitmap];
  return image;
}

static NSMutableData *buttonBacking(NSGraphicsContext *context,NSRect destination,NSView *view,
                                    int logicalWidth,int logicalHeight,NSInteger pixelWidth,NSInteger pixelHeight,CGFloat density)
{
  // The standard desktop backing is constant along each row. Measure the
  // pixels outside the cell so a repaint cannot sample its previous face.
  NSMutableData *backing=nil;
  if ([context respondsToSelector:@selector(GSReadRectAtBackingScale:)]) {
    NSDictionary *read=[context GSReadRectAtBackingScale:destination];
    NSSize size=[[read objectForKey:@"Size"] sizeValue];
    NSData *data=[read objectForKey:@"Data"];
    NSInteger readWidth=(NSInteger)size.width, readHeight=(NSInteger)size.height;
    if (readWidth>0 && readHeight>0 && labs(readWidth-pixelWidth)<=1 && labs(readHeight-pixelHeight)<=1 &&
        [data length]==readWidth*readHeight*4) {
      const uint8_t *pixels=[data bytes];
      backing=[NSMutableData dataWithLength:(NSUInteger)logicalWidth*logicalHeight];
      uint8_t *gray=[backing mutableBytes];
      for(int y=0;y<logicalHeight;y++) {
        int py=MIN((int)readHeight-1,(int)floor((y+.5)*density));
        const uint8_t *left=pixels+(size_t)py*readWidth*4;
        const uint8_t *right=left+(readWidth-1)*4;
        if(left[3]!=255 || right[3]!=255 || left[0]!=left[1] || left[0]!=left[2] ||
           right[0]!=left[0] || right[1]!=left[0] || right[2]!=left[0]) {
          backing=nil;break;
        }
        memset(gray+(size_t)y*logicalWidth,left[0],logicalWidth);
      }
    }
  }
  // Embedded stock buttons are drawn on an explicitly filled AppKit image.
  // Its readback clips at the control bounds, so the three-point outer
  // margin is unavailable. Use the exact color of that host's backing.
  if (!backing && embeddedWindow([view window])) {
    NSWindow *host=[view window];
    NSColor *background=[host respondsToSelector:@selector(nxsAquaButtonBackgroundColor)] ?
      [host nxsAquaButtonBackgroundColor] : [NSColor controlBackgroundColor];
    NSColor *color=[background colorUsingColorSpaceName:NSDeviceRGBColorSpace];
    if (color && [color alphaComponent]==1 &&
        [color redComponent]==[color greenComponent] && [color redComponent]==[color blueComponent]) {
      backing=[NSMutableData dataWithLength:(NSUInteger)logicalWidth*logicalHeight];
      memset([backing mutableBytes],(int)lround([color redComponent]*255),[backing length]);
    }
  }
  return backing;
}

static NSData *roundedBacking(NSGraphicsContext *context, NSRect destination, NSView *view,
                             int width,int height,int pixelWidth,int pixelHeight,CGFloat density)
{
  NSData *backing=buttonBacking(context,destination,view,width,height,pixelWidth,pixelHeight,density);
  if(backing)return backing;
  // Shrinking a cell can leave part of its preceding cap in the right
  // readback margin until the enclosing view repaints. Verify the outside
  // strip against the window's neutral background before using it.
  NSColor *color=[[[view window] backgroundColor] colorUsingColorSpaceName:NSDeviceRGBColorSpace];
  if(!color||[color alphaComponent]!=1||[color redComponent]!=[color greenComponent]||
     [color redComponent]!=[color blueComponent]||
     ![context respondsToSelector:@selector(GSReadRectAtBackingScale:)])return nil;
  unsigned gray=(unsigned)lround([color redComponent]*255);
  NSDictionary *read=[context GSReadRectAtBackingScale:NSMakeRect(NSMinX(destination)-2,
    NSMinY(destination),1,NSHeight(destination))];
  NSSize size=[[read objectForKey:@"Size"] sizeValue];
  NSData *data=[read objectForKey:@"Data"];
  if(size.width<1||size.height<1||[data length]!=(NSUInteger)(size.width*size.height*4))return nil;
  const uint8_t *samples=[data bytes];
  for(NSUInteger i=0;i<[data length];i+=4)
    if(samples[i]!=gray||samples[i+1]!=gray||samples[i+2]!=gray||samples[i+3]!=255)return nil;
  NSMutableData *neutral=[NSMutableData dataWithLength:(NSUInteger)width*height];
  memset([neutral mutableBytes],gray,[neutral length]);
  return neutral;
}

static BOOL drawFittedCancel(NSRect frame, NSView *view, BOOL held, BOOL disabled, BOOL focused)
{
  NSGraphicsContext *context = [NSGraphicsContext currentContext];
  id target = [[context attributes] objectForKey:NSGraphicsContextDestinationAttributeName];
  NSWindow *window = [target isKindOfClass:[NSWindow class]] ? target : [view window];
  CGFloat density = window ? [window backingScaleFactor] : 1;
  int width = (int)round(NSWidth(frame)), height = (int)round(NSHeight(frame));
  if (!isfinite(density) || density<1 || density>2 || width<40 || height<24 ||
      width>4096 || height>4096 || fabs(NSWidth(frame)-width)>.001 || fabs(NSHeight(frame)-height)>.001)
    return NO;
  int numerator = (int)round(density*4), denominator = 4;
  if (fabs(density-(CGFloat)numerator/denominator)>.001) return NO;
  int logicalWidth=width+6, logicalHeight=height+6;
  NSInteger pixelWidth=(NSInteger)ceil(logicalWidth*density), pixelHeight=(NSInteger)ceil(logicalHeight*density);
  if (pixelWidth*pixelHeight>8*1024*1024) return NO;
  NSRect destination = NSInsetRect(frame,-3,-3);
  NSRect aligned;
  if ([context respondsToSelector:@selector(GSBackingAlignedRect:result:)] &&
      [context GSBackingAlignedRect:destination result:&aligned]) {
    destination.origin=aligned.origin;
  }
  destination.size=NSMakeSize(pixelWidth/density,pixelHeight/density);

  NSMutableData *backing=buttonBacking(context,destination,view,logicalWidth,logicalHeight,pixelWidth,pixelHeight,density);
  static NSCache *images;
  if (!images) {
    images=[NSCache new];[images setCountLimit:32];[images setTotalCostLimit:8*1024*1024];
  }
  NSArray *key=@[@(width),@(height),@(numerator),@(disabled?2:held?1:focused?3:0),backing ?: (id)[NSNull null]];
  NSImage *image=[images objectForKey:key];
  if (!image) {
    image=fittedCancelImage(width,height,numerator,denominator,pixelWidth,pixelHeight,destination.size,backing,held,disabled,focused);
    if(!image)return NO;
    [images setObject:image forKey:key cost:pixelWidth*pixelHeight*4];
    // Both visible faces must be ready before the first pointer press.
    // Precompute the held image once for this already-resolved backing
    // and device density, where the idle image is initially constructed.
    if(!held&&!disabled&&!focused&&backing.length) {
      const uint8_t *gray=[backing bytes];
      BOOL neutral=gray[0]==168||gray[0]==170;
      for(NSUInteger i=1;i<backing.length&&neutral;i++)neutral=gray[i]==gray[0];
      if(neutral) {
        NSArray *heldKey=@[@(width),@(height),@(numerator),@1,backing];
        if(![images objectForKey:heldKey]) {
          NSImage *pressed=fittedCancelImage(width,height,numerator,denominator,pixelWidth,pixelHeight,
              destination.size,backing,YES,NO,NO);
          if(pressed)[images setObject:pressed forKey:heldKey cost:pixelWidth*pixelHeight*4];
        }
        if(width<=160&&height<=64) {
          NSArray *focusKey=@[@(width),@(height),@(numerator),@3,backing];
          if(![images objectForKey:focusKey]) {
            NSImage *ring=fittedCancelImage(width,height,numerator,denominator,pixelWidth,pixelHeight,
                destination.size,backing,NO,NO,YES);
            if(ring)[images setObject:ring forKey:focusKey cost:pixelWidth*pixelHeight*4];
          }
        }
      }
    }
  }
  [NSGraphicsContext saveGraphicsState];
  [context setImageInterpolation:NSImageInterpolationNone];
  [image drawInRect:destination fromRect:NSZeroRect operation:NSCompositeSourceOver
           fraction:1 respectFlipped:YES hints:nil];
  [NSGraphicsContext restoreGraphicsState];
  if(getenv("NEXTSPACE_TIGER_CONTROL_TRACE")) {
    NSRect base=[view convertRect:frame toView:nil];
    fprintf(stderr,"NXT_TIGER fitted allocation Cancel %d %d %.2f %d %d %d base %.3f %.3f\n",
        width,height,density,held,disabled,focused,NSMinX(base),NSMinY(base));
  }
  return YES;
}

/* Allocate the image on the destination's physical pixel grid. A control at
 * a fractional window coordinate occupies the intersecting backing pixels;
 * the rasterizer samples the original cell within that allocation. */
@interface NXTTigerRoundedFrameOwner : NSObject {
@public NXTTigerRoundedFrame *frame;
}
@end
@implementation NXTTigerRoundedFrameOwner
- (void)dealloc {NXTTigerReleaseRoundedFrame(frame);[super dealloc];}
@end

static BOOL paintLayer(NSGraphicsContext *,NSData *,NSRect,int,int,int,CGFloat);

static NXTTigerRoundedFrameOwner *roundedFrameOwner(NSCache *frames,const NXTTigerRoundedModel *model,
    const NXTTigerRoundedVariant *variant,int width,int height,int p,int q,NSData *backing)
{
  NSArray *key=@[[NSString stringWithUTF8String:model->title],[NSString stringWithUTF8String:variant->name],@(width),@(height),@(p),backing];
  NXTTigerRoundedFrameOwner *owner=[frames objectForKey:key];
  if(owner)return owner;
  owner=[[[NXTTigerRoundedFrameOwner alloc]init]autorelease];
  owner->frame=NXTTigerPrepareRoundedFrame(model,variant,width,height,p,q,[backing bytes]);
  if(!owner->frame)return nil;
  NSUInteger logical=(NSUInteger)(width+6)*(height+6),device=(NSUInteger)((width+6)*p+q-1)/q*((height+6)*p+q-1)/q;
  [frames setObject:owner forKey:key cost:8*logical+6*device];
  return owner;
}

static BOOL drawFittedRounded(const NXTTigerRoundedModel *model,const NXTTigerRoundedVariant *variant,
                              NSRect frame,NSView *view,int phase,int steps)
{
  NSGraphicsContext *context=[NSGraphicsContext currentContext];
  id target=[[context attributes] objectForKey:NSGraphicsContextDestinationAttributeName];
  NSWindow *window=[target isKindOfClass:[NSWindow class]]?target:[view window];
  CGFloat density=window?[window backingScaleFactor]:1;
  int width=(int)round(NSWidth(frame)),height=(int)round(NSHeight(frame));
  if(!isfinite(density)||density<1||density>2||width<40||height<24||width>4096||height>4096||
     fabs(NSWidth(frame)-width)>.001||fabs(NSHeight(frame)-height)>.001)return NO;
  int p=(int)round(density*4),q=4;
  if(fabs(density-(CGFloat)p/q)>.001)return NO;
  int logicalWidth=width+6,logicalHeight=height+6,deviceWidth=(logicalWidth*p+q-1)/q,deviceHeight=(logicalHeight*p+q-1)/q;
  NSRect destination=NSInsetRect(frame,-3,-3),aligned;
  if([context respondsToSelector:@selector(GSBackingAlignedRect:result:)]&&
     [context GSBackingAlignedRect:destination result:&aligned])destination.origin=aligned.origin;
  destination.size=NSMakeSize(deviceWidth/density,deviceHeight/density);
  NSData *backing=roundedBacking(context,destination,view,logicalWidth,logicalHeight,deviceWidth,deviceHeight,density);
  if(!backing) {
    if(getenv("NEXTSPACE_TIGER_CONTROL_TRACE"))
      fprintf(stderr,"NXT_TIGER rounded backing unavailable %s %d %d %.2f\n",model->title,width,height,density);
    return NO;
  }
  static NSCache *frames;
  if(!frames){frames=[NSCache new];[frames setCountLimit:24];[frames setTotalCostLimit:16*1024*1024];}
  NXTTigerRoundedFrameOwner *owner=roundedFrameOwner(frames,model,variant,width,height,p,q,backing);
  if(!owner)return NO;
  if(!strcmp(variant->name,"pulse")||!strcmp(variant->name,"focused-pulse")) {
    BOOL focused=!strcmp(variant->name,"focused-pulse");
    const char *trackingStates[]={focused?"focused-paused":"paused",focused?"focused-held":"held"};
    for(int i=0;i<2;i++) {
      const NXTTigerRoundedVariant *tracking=NXTTigerRoundedVariantNamed(model,trackingStates[i]);
      if(tracking)roundedFrameOwner(frames,model,tracking,width,height,p,q,backing);
    }
  }
  NSMutableData *pixels=[NSMutableData dataWithLength:(NSUInteger)deviceWidth*deviceHeight*3];
  BOOL painted=NXTTigerDrawRoundedFrame(owner->frame,phase,steps,[pixels mutableBytes])&&
    paintLayer(context,pixels,destination,deviceWidth,deviceHeight,3,density);
  if(painted&&getenv("NEXTSPACE_TIGER_CONTROL_TRACE")) {
    NSRect base=[view convertRect:frame toView:nil];
    fprintf(stderr,"NXT_TIGER rounded allocation %s %d %d %.2f %d base %.3f %.3f\n",
      model->title,width,height,density,((const uint8_t *)[backing bytes])[0],NSMinX(base),NSMinY(base));
  }
  return painted;
}

static void drawRasterButton(NSRect frame, NSView *view, BOOL small, BOOL enabled,
                             BOOL accent, BOOL focused, CGFloat pulse)
{
  if (NSIsEmptyRect(frame)) return;
  NSGraphicsContext *context = [NSGraphicsContext currentContext];
  // The foreign toolkit host draws into an image-cache window at the
  // presentation density. Its NSButton belongs to a different window.
  id target = [[context attributes] objectForKey:NSGraphicsContextDestinationAttributeName];
  NSWindow *window = [target isKindOfClass:[NSWindow class]] ? target : [view window];
  CGFloat density = window ? [window backingScaleFactor] : 1;
  if (!isfinite(density) || density <= 0) return;
  NSRect destination;
  CGFloat scaleX = density, scaleY = density;
  if ([context respondsToSelector:@selector(GSBackingAlignedRect:result:)] &&
      [context GSBackingAlignedRect:frame result:&destination]) {
    // This backend helper includes the actual surface offset at fractional
    // density. Expand its nearest-aligned rectangle to contain the cell.
    CGFloat pixel = 1/density, tolerance = pixel/4096;
    CGFloat left = NSMinX(destination), right = NSMaxX(destination);
    CGFloat bottom = NSMinY(destination), top = NSMaxY(destination);
    if (left > NSMinX(frame)+tolerance) left -= pixel;
    if (right < NSMaxX(frame)-tolerance) right += pixel;
    if (bottom > NSMinY(frame)+tolerance) bottom -= pixel;
    if (top < NSMaxY(frame)-tolerance) top += pixel;
    destination = NSMakeRect(left,bottom,right-left,top-bottom);
  } else {
    NSRect base = [view convertRect:frame toView:nil];
    NSRect backing = NSMakeRect(base.origin.x*density,base.origin.y*density,
                               base.size.width*density,base.size.height*density);
    if (NSIsEmptyRect(backing)) return;
    NSRect aligned = NSIntegralRect(backing);
    NSRect destinationBase = NSMakeRect(aligned.origin.x/density,aligned.origin.y/density,
                                       aligned.size.width/density,aligned.size.height/density);
    destination = [view convertRect:destinationBase fromView:nil];
    scaleX = backing.size.width/frame.size.width;
    scaleY = backing.size.height/frame.size.height;
  }
  CGFloat pixelWidth = round(destination.size.width*scaleX);
  CGFloat pixelHeight = round(destination.size.height*scaleY);
  if (!isfinite(pixelWidth) || !isfinite(pixelHeight) || pixelWidth < 1 || pixelHeight < 1 ||
      pixelWidth > 8192 || pixelHeight > 8192 || pixelWidth*pixelHeight > 8*1024*1024) return;
  CGFloat insetY = [view isFlipped] ? NSMinY(frame)-NSMinY(destination) :
                                    NSMaxY(destination)-NSMaxY(frame);
  NXTTigerButtonRaster raster = {
    .cell = {MAX(0,NSMinX(frame)-NSMinX(destination)),MAX(0,insetY),
             frame.size.width,frame.size.height},
    .scaleX = scaleX, .scaleY = scaleY,
    .small = small, .enabled = enabled, .accent = accent,
    .focused = focused, .pulse = pulse
  };
  NSInteger width = (NSInteger)pixelWidth;
  NSInteger height = (NSInteger)pixelHeight;
  NSBitmapImageRep *bitmap = [[[NSBitmapImageRep alloc]
    initWithBitmapDataPlanes:NULL pixelsWide:width pixelsHigh:height
    bitsPerSample:8 samplesPerPixel:4 hasAlpha:YES isPlanar:NO
    colorSpaceName:NSDeviceRGBColorSpace bytesPerRow:width*4 bitsPerPixel:32] autorelease];
  if (!bitmap || !NXTTigerRasterPushButton(&raster,width,height,[bitmap bytesPerRow],[bitmap bitmapData])) return;
  [bitmap setSize:destination.size];
  NSImage *image = [[[NSImage alloc] initWithSize:destination.size] autorelease];
  [image setCacheMode:NSImageCacheNever];
  [image addRepresentation:bitmap];
  [NSGraphicsContext saveGraphicsState];
  [context setImageInterpolation:NSImageInterpolationNone];
  [image drawInRect:destination fromRect:NSZeroRect operation:NSCompositeSourceOver
           fraction:1 respectFlipped:YES hints:nil];
  [NSGraphicsContext restoreGraphicsState];
}

@implementation NXTTigerTheme

- (id)initWithBundle:(NSBundle *)bundle
{
  if ((self = [super initWithBundle:bundle])) {
    defaultViews = [[NSHashTable weakObjectsHashTable] retain];
    accessibility=[NXTTigerAccessibility new];
    workspaceOwner = [[[NSProcessInfo processInfo] processName] isEqualToString:@"Workspace"];
    themeMarkerPath = [sessionThemeMarkerPath() copy];
    if (!workspaceOwner && themeMarkerPath) {
      // A session generation marker wakes clients that missed the distributed
      // notification. The actual selection is always obtained from Workspace.
      themeTimer = [NSTimer scheduledTimerWithTimeInterval:.15 target:self
        selector:@selector(checkThemeMarker:) userInfo:nil repeats:YES];
      [[NSRunLoop currentRunLoop] addTimer:themeTimer forMode:NSModalPanelRunLoopMode];
    }
    [[NSDistributedNotificationCenter defaultCenter] addObserver:self
      selector:@selector(themeChanged:) name:@"NXTThemeDidChange"
      object:GSSessionServiceName ? GSSessionServiceName(@"Workspace") : @"Workspace"];
    NSNotificationCenter *center = [NSNotificationCenter defaultCenter];
    [center addObserver:self selector:@selector(windowStateChanged:) name:NSWindowDidBecomeKeyNotification object:nil];
    [center addObserver:self selector:@selector(windowStateChanged:) name:NSWindowDidResignKeyNotification object:nil];
  }
  return self;
}

- (void)dealloc
{
  [[NSDistributedNotificationCenter defaultCenter] removeObserver:self];
  [[NSNotificationCenter defaultCenter] removeObserver:self];
  [NSObject cancelPreviousPerformRequestsWithTarget:self];
  [themeTimer invalidate];
  [themeMarkerPath release];
  [themeMarker release];
  [pulseTimer invalidate];
  [defaultViews release];
  [regularCaptionFont release];
  [smallCaptionFont release];
  [regularUnsupportedCharacters release];
  [smallUnsupportedCharacters release];
  [accessibility setActive:NO];[accessibility release];
  [super dealloc];
}

- (void)windowStateChanged:(NSNotification *)note
{
  if (active) invalidateControls([[note object] contentView],self);
}

- (void)themeChanged:(NSNotification *)note
{
  [NSObject cancelPreviousPerformRequestsWithTarget:self selector:@selector(refresh) object:nil];
  [self performSelector:@selector(refresh) withObject:nil afterDelay:0];
}

- (void)checkThemeMarker:(NSTimer *)timer
{
  if ([[NSProcessInfo processInfo] systemUptime] < nextThemeRetry) return;
  NSString *marker = [NSString stringWithContentsOfFile:themeMarkerPath encoding:NSUTF8StringEncoding error:NULL];
  if (marker && ![marker isEqual:themeMarker]) [self refresh];
}

- (void)refresh
{
  NSString *marker = themeMarkerPath ?
    [NSString stringWithContentsOfFile:themeMarkerPath encoding:NSUTF8StringEncoding error:NULL] : nil;
  NSDictionary *result = requestTheme();
  NSString *identifier = [result objectForKey:@"theme"];
  NSArray *available = [result objectForKey:@"available"];
  if (![available isKindOfClass:[NSArray class]] || !identifier || ![available containsObject:identifier]) {
    nextThemeRetry = [[NSProcessInfo processInfo] systemUptime] + 2;
    return;
  }
  [themeMarker release];
  themeMarker = [marker copy];
  nextThemeRetry = 0;
  didReadTheme = YES;
  [self setActive:[identifier isEqual:@"tiger"]];
}

- (void)readInitialTheme
{
  if (didReadTheme) return;
  didReadTheme = YES;
  /* Workspace starts on NEXTSTEP and sets its local selection directly. */
  if (!workspaceOwner)
    [self refresh];
}

- (BOOL)active { return active; }

- (void)registerCaptionFonts
{
  static BOOL attempted;
  if (!attempted) {
    attempted = YES;
    BOOL registered = NO;
    for (NSString *name in @[@"Go-Medium", @"Go-Regular"]) {
      NSString *path = [[self bundle] pathForResource:name ofType:@"ttf"];
      if (path && FcConfigAppFontAddFile(NULL, (const FcChar8 *)[path fileSystemRepresentation]))
        registered = YES;
      else
        NSLog(@"Tiger caption font unavailable: %@", name);
    }
    if (registered)
      [[GSFontEnumerator sharedEnumerator] enumerateFontsAndFamilies];
  }
  if (!regularCaptionFont) {
    regularCaptionFont = [[NSFont fontWithName:@"GoMedium" size:13] retain];
    regularUnsupportedCharacters = [[[regularCaptionFont coveredCharacterSet] invertedSet] retain];
  }
  if (!smallCaptionFont) {
    smallCaptionFont = [[NSFont fontWithName:@"GoRegular" size:11] retain];
    smallUnsupportedCharacters = [[[smallCaptionFont coveredCharacterSet] invertedSet] retain];
  }
}

- (BOOL)setActive:(BOOL)value
{
  if (active == value) return YES;
  if (workspaceOwner && themeMarkerPath) {
    NSString *marker = [[NSProcessInfo processInfo] globallyUniqueString];
    if (![marker writeToFile:themeMarkerPath atomically:YES encoding:NSUTF8StringEncoding error:NULL]) return NO;
  }
  active = value;
  [accessibility setActive:value];
  if (active) [self registerCaptionFonts];
  if (!active) {
    trackingButton = nil;
    [pulseTimer invalidate];
    pulseTimer = nil;
    [defaultViews removeAllObjects];
  }
  [[NSNotificationCenter defaultCenter] postNotificationName:@"NXTButtonAppearanceDidChange" object:nil];
  for (NSWindow *window in [NSApp windows]) invalidateControls([window contentView],self);
  return YES;
}

- (void)setTrackingButton:(NSButton *)button
{
  NSWindow *window = [(button ?: trackingButton) window];
  trackingButton = button;
  NSView *defaultView = [[window defaultButtonCell] controlView];
  if (defaultView && defaultView != button) {
    [defaultView setNeedsDisplay:YES];
    [defaultView displayIfNeeded];
    [window flushWindow];
  }
}

- (BOOL)supportsCheckbox:(NSCell *)cell
{
  if (![cell isKindOfClass:[NSButtonCell class]] || [cell isBordered] ||
      [cell controlSize]!=NSControlSizeRegular || [cell isKindOfClass:[NSPopUpButtonCell class]]) return NO;
  NSButtonCell *button=(NSButtonCell *)cell;
  return ([button image]==[NSImage imageNamed:@"NSSwitch"] || radioCell(button)) &&
         [button showsStateBy]==NSContentsCellMask &&
         [button highlightsBy]==NSContentsCellMask &&
         ![button isTransparent] &&
         ([button imagePosition]==NSImageLeft || [button imagePosition]==NSImageOnly);
}

- (id)checkboxThemeForCell:(NSCell *)cell
{
  return [self supportsCheckbox:cell] ? self : nil;
}

- (NSAttributedString *)checkboxTitle:(NSButtonCell *)cell
{
  NSMutableAttributedString *title=[[[cell attributedTitle] mutableCopy] autorelease];
  NSRange range=NSMakeRange(0,[title length]);
  if (!range.length) return title;
  NSFont *font=[cell font];
  if (regularCaptionFont && fabs([font pointSize]-[NSFont systemFontSize])<.01 &&
      [[font fontName] isEqual:[[NSFont systemFontOfSize:[NSFont systemFontSize]] fontName]])
    [title addAttribute:NSFontAttributeName value:regularCaptionFont range:range];
  if (![cell isEnabled]) [title addAttribute:NSForegroundColorAttributeName value:rgb(.5,.5,.5,1) range:range];
  return title;
}

- (NSSize)checkboxSize:(NSButtonCell *)cell
{
  NSAttributedString *title=[self checkboxTitle:cell];
  if (radioCell(cell)) {
    const NXTTigerCaptionModel *model=plainRegularCaption(cell)?NXTTigerCaptionForTitle([[cell title] UTF8String]):NULL;
    return NSMakeSize(22+(model?model->width:ceil([title size].width)),18);
  }
  return NSMakeSize([title length] ? 21+ceil([title size].width) : 18,18);
}

/* Read a neutral substrate strip without sampling the previous control face. */
static BOOL neutralStrip(NSGraphicsContext *context, NSRect area, CGFloat density,
                         CGFloat stripX, uint8_t *rows, int height, BOOL strict)
{
  if (![context respondsToSelector:@selector(GSReadRectAtBackingScale:)]) return NO;
  NSRect strip=NSMakeRect(stripX,NSMinY(area),1,height);
  NSDictionary *read=[context GSReadRectAtBackingScale:strip];
  NSSize size=[[read objectForKey:@"Size"] sizeValue];
  NSData *data=[read objectForKey:@"Data"];
  if (size.width<1 || size.height<1 || [data length]!=(NSUInteger)(size.width*size.height*4)) return NO;
  const uint8_t *pixels=[data bytes];
  for(int y=0;y<height;y++) {
    int row=MIN((int)size.height-1,(int)floor((y+.5)*density));
    const uint8_t *value=pixels+row*(int)size.width*4;
    if(strict&&(value[3]!=255 || value[0]!=value[1] || value[1]!=value[2]))return NO;
    rows[y]=(value[0]+value[1]+value[2])/3;
  }
  return YES;
}

/* The uniform or striped substrate has few distinct shades. A nearby label
 * may cross a sample strip; prefer the cleaner opposite strip in that case. */
static unsigned stripVariation(const uint8_t *rows,int height)
{
  BOOL seen[256]={0};unsigned count=0;
  for(int y=0;y<height;y++)if(!seen[rows[y]]){seen[rows[y]]=YES;count++;}
  return count;
}

static void neutralRows(NSGraphicsContext *context, NSRect area, CGFloat density,
                        CGFloat stripX, CGFloat oppositeX, unsigned gray, uint8_t *background, int width, int height)
{
  uint8_t left[height],right[height];
  const uint8_t *rows=NULL;
  if(neutralStrip(context,area,density,stripX,left,height,isfinite(oppositeX)))rows=left;
  if(isfinite(oppositeX)&&neutralStrip(context,area,density,oppositeX,right,height,YES)) {
    if(!rows||stripVariation(right,height)<stripVariation(left,height))rows=right;
    else if(stripVariation(right,height)==stripVariation(left,height)) {
      unsigned leftError=0,rightError=0;
      for(int y=0;y<height;y++){leftError+=abs((int)left[y]-(int)gray);rightError+=abs((int)right[y]-(int)gray);}
      if(rightError<leftError)rows=right;
    }
  }
  for(int y=0;y<height;y++)memset(background+y*width,rows?rows[y]:gray,width);
}

static NSRect alignedLayer(NSGraphicsContext *context, NSRect rect)
{
  NSRect aligned;
  if ([context respondsToSelector:@selector(GSBackingAlignedRect:result:)] &&
      [context GSBackingAlignedRect:rect result:&aligned]) rect.origin=aligned.origin;
  return rect;
}

static BOOL paintLayer(NSGraphicsContext *context,NSData *pixels, NSRect rect,
                       int width,int height,int channels,CGFloat density)
{
  NSBitmapImageRep *bitmap=[[[NSBitmapImageRep alloc] initWithBitmapDataPlanes:NULL pixelsWide:width pixelsHigh:height
    bitsPerSample:8 samplesPerPixel:4 hasAlpha:YES isPlanar:NO colorSpaceName:NSDeviceRGBColorSpace
    bytesPerRow:width*4 bitsPerPixel:32] autorelease];
  if (!bitmap) return NO;
  const uint8_t *source=[pixels bytes];uint8_t *dest=[bitmap bitmapData];
  if(channels==4) memcpy(dest,source,(size_t)width*height*4);
  else for(int i=0;i<width*height;i++) {
    if(channels==3) memcpy(dest+i*4,source+i*3,3);
    else memset(dest+i*4,source[i],3);
    dest[i*4+3]=255;
  }
  rect.size=NSMakeSize(width/density,height/density);
  [bitmap setSize:rect.size];
  NSImage *image=[[[NSImage alloc] initWithSize:rect.size] autorelease];
  [image setCacheMode:NSImageCacheNever];[image addRepresentation:bitmap];
  [NSGraphicsContext saveGraphicsState];[context setImageInterpolation:NSImageInterpolationNone];
  [image drawInRect:rect fromRect:NSZeroRect operation:NSCompositeSourceOver fraction:1 respectFlipped:YES hints:nil];
  [NSGraphicsContext restoreGraphicsState];
  return YES;
}

/* A single cell in a table or matrix shares its view with other content.
 * An adjacent pixel can belong to a column separator, another indicator or
 * the previous selection. Recover the premultiplied layer from the painter's
 * response to black and white instead of guessing the row color. */
static BOOL checkboxLayer(int state, BOOL held, BOOL enabled, BOOL focused,
                          int p, int q, int side, uint8_t *rgba)
{
  uint8_t paper[24*24],dark[48*48*3],light[48*48*3];
  BOOL ring=focused && !held && state>=0;
  for(int pass=0;pass<2;pass++) {
    memset(paper,pass?255:0,sizeof(paper));
    uint8_t *rgb=pass?light:dark;
    BOOL ok=ring?NXTTigerRasterCheckboxFocus(state,p,q,paper,rgb):
      NXTTigerRasterCheckbox(state,held,enabled,focused,p,q,paper,side,side,rgb);
    if(!ok)return NO;
  }
  for(int i=0;i<side*side;i++) {
    /* Over black we get the premultiplied ink. Each channel gains
     * (1 - alpha) over white. Use the smallest gain to stay in gamut. */
    int transmission=255;
    for(int c=0;c<3;c++) {
      rgba[4*i+c]=dark[3*i+c];
      transmission=MIN(transmission,light[3*i+c]-dark[3*i+c]);
    }
    rgba[4*i+3]=255-MAX(0,transmission);
  }
  return YES;
}

- (BOOL)drawCheckbox:(NSButtonCell *)cell frame:(NSRect)frame view:(NSView *)view
{
  CGFloat density=[[view window] backingScaleFactor];
  if (!isfinite(density) || density<1 || density>2 || NSHeight(frame)<18 || NSWidth(frame)<18) return NO;
  int p=(int)round(density*4),q=4;
  if (fabs((CGFloat)p/q-density)>.001) return NO;
  NSGraphicsContext *context=[NSGraphicsContext currentContext];
  NSRect raw=NSMakeRect(NSMinX(frame),NSMidY(frame)-9,18,18);
  NSRect indicator=alignedLayer(context,raw);
  uint8_t background[18*18];
  NSColor *paper=[[[view window] backgroundColor] colorUsingColorSpaceName:NSDeviceRGBColorSpace];
  unsigned gray=paper?(unsigned)lround(([paper redComponent]+[paper greenComponent]+[paper blueComponent])/3*255):236;
  int state=[cell state]==NSMixedState?-1:([cell state]==NSOnState?1:0);
  BOOL radio=radioCell(cell),active=activeButtonWindow([view window]);
  BOOL focused=[cell isEnabled] && [cell showsFirstResponder] && active;
  BOOL exterior=focused && ![cell isHighlighted] && state>=0;
  static NSCache *switchRasters,*captionRasters;
  if(!switchRasters) {switchRasters=[NSCache new];[switchRasters setCountLimit:128];}
  if(!captionRasters) {captionRasters=[NSCache new];[captionRasters setCountLimit:64];}
  int logicalSide=exterior?24:18,side=(logicalSide*p+q-1)/q;
  NSRect allocation=exterior?alignedLayer(context,NSInsetRect(raw,-3,-3)):indicator;
  uint8_t outside[24*24];
  BOOL shared=!radio && ![view isKindOfClass:[NSButton class]];
  int channels=shared?4:3;
  NSData *substrate=[NSData data];
  if(!shared) {
    if(exterior) neutralRows(context,allocation,density,NSMinX(indicator)-5,NAN,gray,outside,24,24);
    neutralRows(context,indicator,density,NSMinX(indicator)-5,NAN,gray,background,18,18);
    substrate=[NSData dataWithBytes:exterior?outside:background length:exterior?sizeof(outside):sizeof(background)];
  }
  NSArray *key=@[@(state),@([cell isHighlighted]),@([cell isEnabled]),@(focused),@(p),@(radio),@(active),substrate];
  NSData *pixels=[switchRasters objectForKey:key];
  if(!pixels) {
    NSMutableData *rendered=[NSMutableData dataWithLength:side*side*channels];
    BOOL ok;
    if (shared) ok=checkboxLayer(state,[cell isHighlighted],[cell isEnabled],focused,p,q,side,[rendered mutableBytes]);
    else if (radio) ok=exterior?NXTTigerRasterRadioFocus(state,p,q,outside,[rendered mutableBytes]):
      NXTTigerRasterRadio(state,[cell isHighlighted],[cell isEnabled],focused,active,p,q,background,side,side,[rendered mutableBytes]);
    else ok=exterior?NXTTigerRasterCheckboxFocus(state,p,q,outside,[rendered mutableBytes]):
      NXTTigerRasterCheckbox(state,[cell isHighlighted],[cell isEnabled],focused,p,q,background,side,side,[rendered mutableBytes]);
    if(!ok)return NO;
    [switchRasters setObject:rendered forKey:key cost:rendered.length];pixels=rendered;
    if([cell isEnabled] && ![cell isHighlighted] && !focused && !radio) {
      NSArray *heldKey=@[@(state),@YES,@YES,@NO,@(p),@NO,@(active),substrate];
      if(![switchRasters objectForKey:heldKey]) {
        NSMutableData *heldPixels=[NSMutableData dataWithLength:side*side*channels];
        if(shared ? checkboxLayer(state,YES,YES,NO,p,q,side,[heldPixels mutableBytes]) :
           NXTTigerRasterCheckbox(state,YES,YES,NO,p,q,background,side,side,[heldPixels mutableBytes]))
          [switchRasters setObject:heldPixels forKey:heldKey cost:heldPixels.length];
      }
    }
  }
  [NSGraphicsContext saveGraphicsState];
  if([view superview]) NSRectClip([view convertRect:[[view superview] visibleRect] fromView:[view superview]]);
  if(focused && !exterior) {
    NSBezierPath *ring=[NSBezierPath bezierPathWithRoundedRect:NSInsetRect(indicator,-1,-1) xRadius:4 yRadius:4];
    [rgb(.29,.57,.95,.58) setStroke];[ring setLineWidth:3.5];[ring stroke];
  }
  BOOL drawn=paintLayer(context,pixels,allocation,side,side,channels,density);
  [NSGraphicsContext restoreGraphicsState];
  if(!drawn)return NO;
  if ([cell imagePosition]!=NSImageOnly && NSWidth(frame)>20) {
    NSRect caption=NSMakeRect(NSMinX(frame)+20,NSMinY(frame),NSWidth(frame)-20,NSHeight(frame));
    NSAttributedString *title=[self checkboxTitle:cell];
    if(shared) {
      if ([title length]) [cell drawTitle:title withFrame:caption inView:view];
      return YES;
    }
    const NXTTigerCaptionModel *model=(radio || [cell isEnabled]) && plainRegularCaption(cell) ?
          NXTTigerCaptionForTitle([[cell title] UTF8String]):NULL;
    int captionOffset=radio?20:21;
    if(model && NSWidth(frame)>=captionOffset+model->width) {
      NSRect area=alignedLayer(context,NSMakeRect(NSMinX(raw)+captionOffset,NSMinY(raw),model->width,model->height));
      int w=(model->width*p+q-1)/q,h=(model->height*p+q-1)/q;
      NSMutableData *backing=[NSMutableData dataWithLength:model->width*model->height];
      neutralRows(context,area,density,NSMinX(indicator)-5,NAN,gray,[backing mutableBytes],model->width,model->height);
      unsigned ink=[cell isEnabled]?0:128;
      NSArray *captionKey=@[[cell title],@(p),@(ink),backing];NSData *data=[captionRasters objectForKey:captionKey];
      if(!data) {
        NSMutableData *rendered=[NSMutableData dataWithLength:w*h];
        if(NXTTigerRasterCaptionTint(model,p,q,[backing bytes],ink,[rendered mutableBytes])) {
          [captionRasters setObject:rendered forKey:captionKey cost:rendered.length];data=rendered;
        }
      }
      if(data) {
        CGFloat right=NSMinX(area)+w/density;
        if(right<NSMaxX(caption))for(int row=0;row<18;row++) {
          CGFloat y=[view isFlipped]?NSMidY(frame)-9+row:NSMidY(frame)+8-row;
          [[NSColor colorWithDeviceWhite:background[row*18]/255. alpha:1] setFill];
          NSRectFill(NSMakeRect(right,y,NSMaxX(caption)-right,1));
        }
        if(paintLayer(context,data,area,w,h,1,density))return YES;
      }
    }
    if ([title length]) {
      for(int row=0;row<18;row++) {
        CGFloat y=[view isFlipped]?NSMidY(frame)-9+row:NSMidY(frame)+8-row;
        [[NSColor colorWithDeviceWhite:background[row*18]/255. alpha:1] setFill];
        NSRectFill(NSMakeRect(NSMinX(caption),y,NSWidth(caption),1));
      }
      [cell drawTitle:title withFrame:caption inView:view];
    }
  }
  return YES;
}

- (BOOL)supportsPopup:(NSCell *)cell
{
  if (![cell isKindOfClass:[NSPopUpButtonCell class]] || [cell controlSize]!=NSControlSizeRegular) return NO;
  NSPopUpButtonCell *popup=(NSPopUpButtonCell *)cell;
  if([popup respondsToSelector:@selector(nxsIsSearchMenu)]&&[popup nxsIsSearchMenu])return YES;
  NSMenuItem *item=[popup selectedItem];
  NSImage *image=[item image];
  return ![popup pullsDown] && (!image || image==[popup _currentArrowImage]) && ![item attributedTitle];
}

- (id)popupThemeForCell:(NSCell *)cell
{
  return [self supportsPopup:cell]?self:nil;
}

- (id)contextMenuThemeForMenu:(NSMenu *)menu
{
  if(![[menu itemArray] count])return nil;
  for(NSMenuItem *item in [menu itemArray])
    if([item hasSubmenu]||[item image]||[item attributedTitle]||
       ([item respondsToSelector:@selector(view)]&&[item performSelector:@selector(view)]))return nil;
  return self;
}

- (CGFloat)popupMenuTitleWidth:(NSMenuItem *)item
{
  NSFont *font=[NSFont fontWithName:@"GoRegular" size:14]?:[NSFont menuFontOfSize:14];
  int naturalWidth=NXTTigerMenuNaturalCaptionWidth([[item title] UTF8String]);
  CGFloat width=naturalWidth>0?naturalWidth:[font widthOfString:[item title]?:@""];
  if([[item keyEquivalent] length])width+=18+[font widthOfString:[item keyEquivalent]];
  if([item image] && [[item image] size].width>16)width+=[[item image] size].width;
  return ceil(width)+40;
}

- (BOOL)drawPopupMenu:(NSMenuView *)view
{
  NSMenu *menu=[view menu];NSArray *items=[menu itemArray];NSUInteger count=[items count];
  if(!count)return NO;
  int width=(int)round([view nxsAquaPopupPanelSize].width);
  CGFloat density=[[view window] backingScaleFactor];
  int p=(int)round(density*4),q=4;
  if(width<1||p<4||p>8||fabs(density-p/4.)>.001)return NO;
  NSMutableData *rowData=[NSMutableData dataWithLength:count*sizeof(NXTTigerMenuRow)];
  NXTTigerMenuRow *rows=[rowData mutableBytes];NSMutableArray *key=[NSMutableArray arrayWithObjects:@(width),@(p),nil];
  GSDisplayServer *server=GSCurrentServer();
  BOOL exact=[server respondsToSelector:@selector(supportsDitheredSurfaceShadows)]&&[server supportsDitheredSurfaceShadows];
  [key addObject:@(exact)];
  NSInteger highlighted=[view highlightedItemIndex];
  for(NSUInteger i=0;i<count;i++) {
    NSMenuItem *item=[items objectAtIndex:i];NSString *title=[item title]?:@"";
    rows[i]=(NXTTigerMenuRow){NXTTigerMenuCaption([title UTF8String]),i==highlighted,[item state]==NSOnState,[item isEnabled],[item isSeparatorItem]};
    [key addObject:@[title,@(rows[i].selected),@(rows[i].checked),@(rows[i].enabled),@(rows[i].separator)]];
  }
  int logicalWidth=width+2*NXTTigerMenuHorizontalShadow;
  int logicalHeight=NXTTigerMenuHeight(rows,count)+NXTTigerMenuTopShadow+NXTTigerMenuBottomShadow;
  int w=(logicalWidth*p+q-1)/q,h=(logicalHeight*p+q-1)/q;
  if(NSHeight([view bounds])<logicalHeight||NSWidth([view bounds])<logicalWidth)return NO;
  static NSCache *cache;if(!cache){cache=[NSCache new];[cache setTotalCostLimit:24*1024*1024];}
  NSData *pixels=[cache objectForKey:key];
  if(!pixels){
    NSMutableData *rendered=[NSMutableData dataWithLength:(NSUInteger)w*h*4];
    BOOL valid=exact?NXTTigerRasterMenuPaper(width,rows,count,p,q,[rendered mutableBytes]):
      NXTTigerRasterMenu(width,rows,count,p,q,[rendered mutableBytes]);
    if(!valid)return NO;
    [cache setObject:rendered forKey:key cost:rendered.length];pixels=rendered;
  }
  NSBitmapImageRep *bitmap=[[[NSBitmapImageRep alloc] initWithBitmapDataPlanes:NULL pixelsWide:w pixelsHigh:h
    bitsPerSample:8 samplesPerPixel:4 hasAlpha:YES isPlanar:NO colorSpaceName:NSDeviceRGBColorSpace bytesPerRow:w*4 bitsPerPixel:32] autorelease];
  if(!bitmap)return NO;
  memcpy([bitmap bitmapData],[pixels bytes],(NSUInteger)w*h*4);
  NSRect bounds=[view bounds];bounds.size=NSMakeSize(w/density,h/density);
  if(![view isFlipped])bounds.origin.y=NSMaxY([view bounds])-bounds.size.height;
  [bitmap setSize:bounds.size];
  NSImage *image=[[[NSImage alloc] initWithSize:bounds.size] autorelease];[image setCacheMode:NSImageCacheNever];[image addRepresentation:bitmap];
  [NSGraphicsContext saveGraphicsState];[[NSGraphicsContext currentContext] setImageInterpolation:NSImageInterpolationNone];
  [[NSColor clearColor] set];NSRectFillUsingOperation([view bounds],NSCompositeCopy);
  [image drawInRect:bounds fromRect:NSZeroRect operation:NSCompositeCopy fraction:1 respectFlipped:YES hints:nil];
  NSFont *font=[NSFont fontWithName:@"GoRegular" size:14]?:[NSFont menuFontOfSize:14];
  for(NSUInteger i=0;i<count;i++) {
    if(rows[i].separator)continue;
    NSMenuItem *item=[items objectAtIndex:i];NSRect rect=[view rectOfItemAtIndex:i];
    CGFloat ink=rows[i].enabled?(rows[i].selected?1:0):.55;
    NSDictionary *attrs=@{NSFontAttributeName:font,NSForegroundColorAttributeName:rgb(ink,ink,ink,1)};
    if(!rows[i].caption){
      [NSGraphicsContext saveGraphicsState];
      NSRect clip=NSMakeRect(NSMinX(rect)+21,NSMinY(rect),MAX(0,NSWidth(rect)-40),NSHeight(rect));NSRectClip(clip);
      [[item title] drawAtPoint:NSMakePoint(NSMinX(clip),NSMinY(rect)+2) withAttributes:attrs];
      [NSGraphicsContext restoreGraphicsState];
    }
    NSString *shortcut=[item keyEquivalent];
    if(shortcut.length){CGFloat advance=[shortcut sizeWithAttributes:attrs].width;[shortcut drawAtPoint:NSMakePoint(NSMaxX(rect)-19-advance,NSMinY(rect)+2) withAttributes:attrs];}
  }
  [NSGraphicsContext restoreGraphicsState];return YES;
}

- (NSSize)popupSize:(NSPopUpButtonCell *)cell
{
  NSMenuItem *item=[cell selectedItem];
  if(!item)return NSMakeSize(32,26);
  NSString *title=[item title];
  if(!title.length)return NSMakeSize(57,26);
  NSFont *font=[NSFont fontWithName:@"GoRegular" size:13]?:[cell font];
  CGFloat advance=[font widthOfString:title];
  return NSMakeSize(ceil(61+advance),26);
}

- (BOOL)drawPopup:(NSPopUpButtonCell *)cell frame:(NSRect)frame view:(NSView *)view
{
  CGFloat density=[[view window] backingScaleFactor];
  if(!isfinite(density)||density<1||density>2||NSWidth(frame)<32||NSHeight(frame)<18)return NO;
  int p=(int)round(density*4),q=4,logicalWidth=(int)round(NSWidth(frame))+6;
  if(fabs((CGFloat)p/q-density)>.001||logicalWidth>4096)return NO;
  NSGraphicsContext *context=[NSGraphicsContext currentContext];
  NSRect raw=NSMakeRect(NSMinX(frame),NSMidY(frame)-13,logicalWidth-6,26);
  NSRect area=alignedLayer(context,NSInsetRect(raw,-3,-3));
  NSMutableData *backing=[NSMutableData dataWithLength:logicalWidth*32];
  NSColor *paper=[[[view window] backgroundColor] colorUsingColorSpaceName:NSDeviceRGBColorSpace];
  unsigned gray=paper?(unsigned)lround(([paper redComponent]+[paper greenComponent]+[paper blueComponent])/3*255):236;
  neutralRows(context,area,density,NSMinX(raw)-5,NSMaxX(raw)+5,gray,[backing mutableBytes],logicalWidth,32);
  BOOL active=activeButtonWindow([view window]),held=[cell isHighlighted],enabled=[cell isEnabled];
  BOOL focused=enabled&&active&&[cell showsFirstResponder];
  NSMenuItem *item=[cell selectedItem];NSString *title=[item title]?:@"";
  unsigned ink=enabled&&(!item||[item isEnabled])?0:128;
  const NXTTigerCaptionModel *caption=NXTTigerPopupCaptionForTitle([title UTF8String]);
  int w=(logicalWidth*p+q-1)/q,h=(32*p+q-1)/q;
  static NSCache *cache;if(!cache){cache=[NSCache new];[cache setCountLimit:80];}
  NSArray *key=@[@(logicalWidth),@(p),@(held),@(enabled),@(active),@(focused),@(ink),title,backing];
  NSData *pixels=[cache objectForKey:key];
  if(!pixels){
    NSMutableData *rendered=[NSMutableData dataWithLength:w*h*3];
    if(!NXTTigerRasterPopup(held,enabled,focused,active,logicalWidth,p,q,[backing bytes],caption?[title UTF8String]:NULL,ink,[rendered mutableBytes]))return NO;
    [cache setObject:rendered forKey:key cost:rendered.length];pixels=rendered;
  }
  [NSGraphicsContext saveGraphicsState];
  if([view superview])NSRectClip([view convertRect:[[view superview] visibleRect] fromView:[view superview]]);
  BOOL result=paintLayer(context,pixels,area,w,h,3,density);
  if(result&&!caption&&title.length){
    NSFont *font=[NSFont fontWithName:@"GoRegular" size:13]?:[cell font];
    NSDictionary *attrs=@{NSFontAttributeName:font,NSForegroundColorAttributeName:rgb(ink/255.,ink/255.,ink/255.,1)};
    NSAttributedString *text=[[[NSAttributedString alloc] initWithString:title attributes:attrs] autorelease];
    NSRect labelRect=NSMakeRect(NSMinX(raw)+11,NSMidY(raw)-[text size].height/2.,MAX(0,NSWidth(raw)-35),[text size].height);
    NSRectClip(labelRect);[text drawInRect:labelRect];
  }
  [NSGraphicsContext restoreGraphicsState];return result;
}

/* Read the exact device-sized substrate for shared layered controls. */
static NSMutableData *rgbLayerBackingOverPaper(NSGraphicsContext *context,NSRect allocation,NSView *view,
                                     int logicalWidth,int logicalHeight,int w,int h,CGFloat density,
                                     const uint8_t *paper)
{
  NSMutableData *background=[NSMutableData dataWithLength:logicalWidth*logicalHeight*3];
  uint8_t *back=[background mutableBytes];
  /* Read the same rounded device allocation that paintLayer emits. In
   * particular a 27-point layer at 125% has 34 physical rows. */
  NSRect measure=allocation;
  measure.size=NSMakeSize((w+.0001)/density,(h+.0001)/density);
  NSDictionary *read=[context respondsToSelector:@selector(GSReadRectAtBackingScale:)]?
    [context GSReadRectAtBackingScale:measure]:nil;
  NSSize backingSize=[[read objectForKey:@"Size"] sizeValue];
  NSData *backingPixels=[read objectForKey:@"Data"];
  int bw=(int)backingSize.width,bh=(int)backingSize.height;
  if(bw>0&&bh>0&&backingPixels.length==(NSUInteger)bw*bh*4){
    const uint8_t *source=[backingPixels bytes];
    for(int y=0;y<logicalHeight;y++)for(int x=0;x<logicalWidth;x++){
      int px=MIN(bw-1,(int)floor((x+.5)*density));
      int py=MIN(bh-1,(int)floor((y+.5)*density));
      const uint8_t *sample=source+4*((size_t)py*bw+px);
      uint8_t *target=back+3*((size_t)y*logicalWidth+x);
      if(paper&&sample[3]!=255){
        unsigned remainder=255-sample[3];
        for(int channel=0;channel<3;channel++)
          target[channel]=sample[channel]+(paper[channel]*remainder+127)/255;
      }else memcpy(target,sample,3);
    }
  }else{
    uint8_t color[3]={236,236,236};
    if(paper)memcpy(color,paper,3);
    else{
      NSColor *windowColor=[[[view window] backgroundColor] colorUsingColorSpaceName:NSDeviceRGBColorSpace];
      if(windowColor){color[0]=lround([windowColor redComponent]*255);color[1]=lround([windowColor greenComponent]*255);color[2]=lround([windowColor blueComponent]*255);}
    }
    for(int i=0;i<logicalWidth*logicalHeight;i++)memcpy(back+3*i,color,3);
  }
  return background;
}

static NSMutableData *rgbLayerBacking(NSGraphicsContext *context,NSRect allocation,NSView *view,
                                     int logicalWidth,int logicalHeight,int w,int h,CGFloat density)
{
  return rgbLayerBackingOverPaper(context,allocation,view,logicalWidth,logicalHeight,w,h,density,NULL);
}

- (BOOL)supportsDisclosure:(NSCell *)cell
{
  if(![cell isKindOfClass:[NSButtonCell class]]||![cell isBordered]||
     [cell isKindOfClass:[NSPopUpButtonCell class]])return NO;
  NSButtonCell *button=(NSButtonCell *)cell;
  NSInteger style=[button bezelStyle];
  return (style==NSDisclosureBezelStyle||style==NSRoundedDisclosureBezelStyle)&&
    ![button isTransparent]&&![button showsBorderOnlyWhileMouseInside]&&
    [button methodForSelector:@selector(drawBezelWithFrame:inView:)]==
      [NSButtonCell instanceMethodForSelector:@selector(drawBezelWithFrame:inView:)]&&
    [button methodForSelector:@selector(drawInteriorWithFrame:inView:)]==
      [NSButtonCell instanceMethodForSelector:@selector(drawInteriorWithFrame:inView:)];
}

- (id)disclosureThemeForCell:(NSCell *)cell
{
  return [self supportsDisclosure:cell]?self:nil;
}

- (id)outlineDisclosureThemeForView:(NSView *)view
{
  return [view isKindOfClass:[NSOutlineView class]]?self:nil;
}

- (NSSize)disclosureSize:(NSButtonCell *)cell
{
  int w,h;
  return NXTTigerDisclosureNaturalSize([cell bezelStyle],[cell controlSize],&w,&h)?
    NSMakeSize(w,h):NSZeroSize;
}

- (NSRect)outlineDisclosureFrameForView:(NSOutlineView *)view row:(NSInteger)row content:(BOOL)content
{
  if(row<0||row>=[view numberOfRows])return NSZeroRect;
  NSUInteger index=[[view tableColumns] indexOfObjectIdenticalTo:[view outlineTableColumn]];
  if(index==NSNotFound)return NSZeroRect;
  NSRect column=[view rectOfColumn:index],line=[view rectOfRow:row];
  NSSize spacing=[view intercellSpacing];NXTTigerOutlineGeometry geometry;
  if(!NXTTigerOutlineLayout(NSMinX(column),NSWidth(column),NSMinY(line),NSHeight(line),
      spacing.width,spacing.height,[view levelForRow:row],[view indentationPerLevel],
      [view indentationMarkerFollowsCell],&geometry))return NSZeroRect;
  NXTTigerDisclosureRect rect=content?geometry.content:geometry.indicator;
  return NSMakeRect(rect.x,rect.y,rect.width,rect.height);
}

/* The same RGB layer renderer handles the two native bezel styles and the
 * marker drawn by the outline's own row cell. Read the current row backing
 * after the table has painted selection and alternating backgrounds. */
static BOOL paintDisclosure(NSButtonCell *cell,NSRect frame,NSView *view,int style,
                             BOOL enabled,BOOL active,BOOL expanded,BOOL held,BOOL focused)
{
  CGFloat density=[[view window] backingScaleFactor];
  int width=round(NSWidth(frame)),height=round(NSHeight(frame)),p=round(density*4),q=4;
  if(width<1||height<1||width>4080||height>4080||density<1||density>2||
     fabs((CGFloat)p/q-density)>.001)return NO;
  int pad=style==NXT_TIGER_OUTLINE_DISCLOSURE?0:3;
  int logicalWidth=width+2*pad,logicalHeight=height+2*pad;
  int w=(logicalWidth*p+q-1)/q,h=(logicalHeight*p+q-1)/q;
  frame.size=NSMakeSize(width,height);
  NSGraphicsContext *context=[NSGraphicsContext currentContext];
  NSRect area=alignedLayer(context,NSInsetRect(frame,-pad,-pad));
  NSData *background=rgbLayerBacking(context,area,view,logicalWidth,logicalHeight,w,h,density);
  int size=[cell controlSize],tint=[NSColor currentControlTint],cellTint=[cell controlTint];
  static NSCache *cache;
  if(!cache){cache=[NSCache new];[cache setTotalCostLimit:8*1024*1024];}
  NSArray *key=@[@(style),@(width),@(height),@(size),@(tint),@(cellTint),@(enabled),@(active),
    @(expanded),@(held),@(focused),@(p),background];
  NSData *pixels=[cache objectForKey:key];
  if(!pixels){
    NSMutableData *rendered=[NSMutableData dataWithLength:(NSUInteger)w*h*3];
    if(!NXTTigerRasterDisclosure(style,width,height,size,tint,cellTint,enabled,active,expanded,held,focused,
        p,q,[background bytes],[rendered mutableBytes]))return NO;
    [cache setObject:rendered forKey:key cost:rendered.length];pixels=rendered;
  }
  [NSGraphicsContext saveGraphicsState];
  if(style==NXT_TIGER_OUTLINE_DISCLOSURE)NSRectClip([view visibleRect]);
  else if([view superview])NSRectClip([view convertRect:[[view superview] visibleRect] fromView:[view superview]]);
  BOOL result=paintLayer(context,pixels,area,w,h,3,density);
  [NSGraphicsContext restoreGraphicsState];return result;
}

- (BOOL)drawDisclosureButton:(NSButtonCell *)cell frame:(NSRect)frame view:(NSView *)view
{
  BOOL windowActive=activeButtonWindow([view window]),enabled=[cell isEnabled];
  NSUInteger stateMask=[cell showsStateBy],highlightMask=[cell highlightsBy];
  BOOL expanded=([cell state]!=NSOffState)&&(stateMask&(NSChangeGrayCellMask|NSChangeBackgroundCellMask));
  BOOL held=[cell isHighlighted]&&(highlightMask&(NSPushInCellMask|NSChangeGrayCellMask|NSChangeBackgroundCellMask));
  BOOL focused=enabled&&windowActive&&[cell showsFirstResponder]&&[cell focusRingType]!=NSFocusRingTypeNone&&
    [[view window] firstResponder]==view;
  return paintDisclosure(cell,frame,view,[cell bezelStyle],enabled,windowActive,expanded,held,focused);
}
- (BOOL)drawOutlineDisclosure:(NSButtonCell *)cell frame:(NSRect)frame view:(NSOutlineView *)view
{
  return paintDisclosure(cell,frame,view,NXT_TIGER_OUTLINE_DISCLOSURE,[cell isEnabled]&&[view isEnabled],
    activeButtonWindow([view window]),[cell state]!=NSOffState,[cell isHighlighted],NO);
}

/* Tiger's list highlight is an independent preference from the Aqua bezel
 * tint. The original NSTableView chooses a secondary solid when focus or
 * key-window ownership is lost. Keep the marker on that actual substrate. */
static BOOL primaryOutlineSelection(NSOutlineView *view)
{
  NSWindow *window=[view window];id first=[window firstResponder];
  return (first==view||first==[view currentEditor])&&
    (activeButtonWindow(window)||![window canBecomeKeyWindow]);
}

static NSColor *outlinePrimaryColor(BOOL alternate)
{
  NSString *setting=[[NSUserDefaults standardUserDefaults] stringForKey:@"AppleHighlightColor"];
  double r=181./255,g=213./255,b=1.;
  if([setting length]){
    double x,y,z;
    if(sscanf([setting UTF8String],"%lf %lf %lf",&x,&y,&z)==3&&
       isfinite(x)&&isfinite(y)&&isfinite(z)&&x>=0&&x<=1&&y>=0&&y<=1&&z>=0&&z<=1){
      r=x;g=y;b=z;
    }
  }
  NSColor *primary=[NSColor colorWithDeviceRed:r green:g blue:b alpha:1];
  if(!alternate)return primary;
  static const uint32_t presets[][2]={
    {0xc7d0db,0x738499},{0xc6c6c6,0x7f7f7f},{0xb5d5ff,0x3875d7},{0xfbed73,0xffc11f},
    {0xffb18c,0xf34648},{0xffd281,0xff8a22},{0xc3f991,0x66c547},{0xe9b8ff,0x8c4eb8}
  };
  uint32_t value=((uint32_t)lround(r*255)<<16)|((uint32_t)lround(g*255)<<8)|(uint32_t)lround(b*255);
  for(unsigned i=0;i<sizeof(presets)/sizeof(*presets);i++)if(value==presets[i][0]){
    uint32_t rgb=presets[i][1];
    return [NSColor colorWithDeviceRed:(rgb>>16)/255. green:((rgb>>8)&255)/255.
      blue:(rgb&255)/255. alpha:1];
  }
  CGFloat hue,saturation,brightness,alpha;
  [primary getHue:&hue saturation:&saturation brightness:&brightness alpha:&alpha];
  return [NSColor colorWithDeviceHue:hue saturation:saturation>0?MIN(1,saturation+.2):0
    brightness:MAX(0,brightness-.2) alpha:1];
}

- (NSColor *)outlineSelectionColorForView:(NSOutlineView *)view
{
  if(!primaryOutlineSelection(view))return [NSColor colorWithDeviceWhite:212./255 alpha:1];
  BOOL alternate=![[NSUserDefaults standardUserDefaults] boolForKey:@"NSAlternateListHighlightCompatibility_10_1"];
  return outlinePrimaryColor(alternate);
}

// A fractional NSRectFill can leave its final device row partly uncovered.
// Allocate the row and the stock disclosure with the same device-grid rule.
- (BOOL)drawOutlineSelection:(NSRect)row color:(NSColor *)color inView:(NSOutlineView *)view
{
  CGFloat density=[[view window] backingScaleFactor];
  if(density<=1||density>=2)return NO;
  row=NSIntersectionRect(row,[view visibleRect]);
  if(NSIsEmptyRect(row))return YES;
  CGFloat width=ceil(NSWidth(row)*density),height=ceil(NSHeight(row)*density);
  if(width<1||height<1||width*height>8192*256)return NO;
  NSColor *device=[color colorUsingColorSpaceName:NSDeviceRGBColorSpace];
  if(!device||[device alphaComponent]!=1)return NO;
  uint8_t rgb[3]={lround([device redComponent]*255),lround([device greenComponent]*255),
                  lround([device blueComponent]*255)};
  NSUInteger length=(NSUInteger)width*(NSUInteger)height*3;
  NSMutableData *layer=[NSMutableData dataWithLength:length];
  uint8_t *pixels=[layer mutableBytes];
  for(NSUInteger offset=0;offset<length;offset+=3)memcpy(pixels+offset,rgb,3);
  NSGraphicsContext *context=[NSGraphicsContext currentContext];
  return paintLayer(context,layer,alignedLayer(context,row),(int)width,(int)height,3,density);
}

- (NSColor *)outlineSelectionTextColorForView:(NSOutlineView *)view
{
  BOOL alternate=![[NSUserDefaults standardUserDefaults] boolForKey:@"NSAlternateListHighlightCompatibility_10_1"];
  return alternate&&primaryOutlineSelection(view)?[NSColor whiteColor]:[NSColor controlTextColor];
}

static BOOL stockSearchAccessory(NSButtonCell *button,NSString *name,BOOL enabled)
{
  if(!button)return YES;
  NSImage *image=[button image],*alternate=[button alternateImage];
  return [button class]==[NSButtonCell class]&&([image isEqual:[NSImage imageNamed:name]]||[[image name] isEqual:name])&&
    (!alternate||alternate==image)&&[button isEnabled]==enabled;
}

- (id)searchFieldThemeForCell:(NSSearchFieldCell *)cell
{
  if([cell class]!=[NSSearchFieldCell class]||![cell isBezeled]||![cell drawsBackground])return nil;
  NSColor *color=[[cell backgroundColor] colorUsingColorSpaceName:NSDeviceRGBColorSpace];
  if(!color||[color alphaComponent]!=1||[color redComponent]<.99||[color greenComponent]<.99||[color blueComponent]<.99)return nil;
  NSButtonCell *search=[cell searchButtonCell],*clear=[cell cancelButtonCell];
  if(!stockSearchAccessory(search,@"GSSearch",[cell isEnabled])||!stockSearchAccessory(clear,@"GSStop",[cell isEnabled]))return nil;
  NSView *view=[cell controlView];
  return !view||[view isKindOfClass:[NSSearchField class]]?self:nil;
}

- (NSRect)searchFieldTextRect:(NSSearchFieldCell *)cell bounds:(NSRect)bounds
{
  NXTTigerSearchRect rect=NXTTigerSearchTextRect(NSWidth(bounds),NSHeight(bounds),[cell nxsSearchTextHeight],
    [cell searchButtonCell]!=nil,[cell cancelButtonCell]!=nil,[cell searchMenuTemplate]!=nil);
  if(rect.width<=0)return NSZeroRect;
  BOOL flipped=![cell controlView]||[[cell controlView] isFlipped];
  return NSMakeRect(NSMinX(bounds)+rect.x,flipped?NSMinY(bounds)+rect.y:NSMaxY(bounds)-rect.y-rect.height,
    rect.width,rect.height);
}

- (NSRect)searchFieldButtonRect:(NSSearchFieldCell *)cell bounds:(NSRect)bounds clear:(BOOL)clear
{
  NXTTigerSearchRect rect=NXTTigerSearchButtonRect(NSWidth(bounds),NSHeight(bounds),clear);
  BOOL flipped=![cell controlView]||[[cell controlView] isFlipped];
  return NSMakeRect(NSMinX(bounds)+rect.x,flipped?NSMinY(bounds)+rect.y:NSMaxY(bounds)-rect.y-rect.height,
    rect.width,rect.height);
}

- (NSSize)searchFieldSize:(NSSearchFieldCell *)cell bounds:(NSRect)bounds textWidth:(CGFloat)width
{
  NXTTigerSearchSize size=NXTTigerSearchPreferred(NSHeight(bounds),width,[cell nxsSearchTextHeight],
    [cell searchButtonCell]!=nil,[cell cancelButtonCell]!=nil,[cell searchMenuTemplate]!=nil);
  return NSMakeSize(size.width,size.height);
}

- (BOOL)drawSearchField:(NSSearchFieldCell *)cell frame:(NSRect)frame view:(NSView *)view
{
  CGFloat density=[[view window] backingScaleFactor];
  int width=(int)round(NSWidth(frame)),height=(int)round(NSHeight(frame)),p=(int)round(density*4),q=4;
  if(width<24||width>4080||height<12||height>64||density<1||density>2||fabs((CGFloat)p/q-density)>.001)return NO;
  int textHeight=(int)round([cell nxsSearchTextHeight]);
  BOOL enabled=[cell isEnabled],editable=[cell isEditable];
  NSText *editor=[(NSSearchField *)view currentEditor];
  BOOL focused=enabled&&editable&&editor&&activeButtonWindow([view window])&&
    [cell focusRingType]!=NSFocusRingTypeNone&&[view focusRingType]!=NSFocusRingTypeNone;
  BOOL menu=[cell searchMenuTemplate]!=nil, search=[cell searchButtonCell]!=nil,clear=[cell cancelButtonCell]!=nil;
  BOOL nonempty=[(editor?[editor string]:[cell stringValue]) length]!=0,pressed=[[cell cancelButtonCell] isHighlighted];
  NSControlTint tint=[cell controlTint];if(tint==NSDefaultControlTint)tint=[NSColor currentControlTint];
  BOOL graphite=tint==NSGraphiteControlTint;
  NSGraphicsContext *context=[NSGraphicsContext currentContext];
  int margin=NXTTigerSearchExterior(height),logicalWidth=width+2*margin,logicalHeight=height+2*margin;
  NSRect allocation=alignedLayer(context,NSInsetRect(frame,-margin,-margin));
  int w=(logicalWidth*p+q-1)/q,h=(logicalHeight*p+q-1)/q;
  NSData *background=rgbLayerBacking(context,allocation,view,logicalWidth,logicalHeight,w,h,density);
  static NSCache *cache;
  if(!cache){cache=[NSCache new];[cache setTotalCostLimit:8*1024*1024];}
  NSArray *key=@[@(width),@(height),@(textHeight),@(p),@(enabled),@(editable),@(menu),@(search),@(clear),
    @(nonempty),@(pressed),@(focused),@(graphite),background];
  NSData *pixels=[cache objectForKey:key];
  if(!pixels){
    NSMutableData *rendered=[NSMutableData dataWithLength:(NSUInteger)w*h*3];
    if(!NXTTigerRasterSearchField(width,height,textHeight,enabled,editable,menu,search,clear,nonempty,pressed,
      focused,graphite,p,q,[background bytes],[rendered mutableBytes]))return NO;
    [cache setObject:rendered forKey:key cost:rendered.length];pixels=rendered;
  }
  [NSGraphicsContext saveGraphicsState];
  if([view superview])NSRectClip([view convertRect:[[view superview] visibleRect] fromView:[view superview]]);
  BOOL result=paintLayer(context,pixels,allocation,w,h,3,density);
  [NSGraphicsContext restoreGraphicsState];return result;
}

- (id)fieldThemeForCell:(NSTextFieldCell *)cell
{
  BOOL secure=[cell class]==[NSSecureTextFieldCell class];
  if(!secure&&[cell class]!=[NSTextFieldCell class])return nil;
  if(!secure&&(![cell isBezeled]||![cell drawsBackground]||
     [cell bezelStyle]!=NSTextFieldSquareBezel||[cell controlSize]!=NSRegularControlSize))return nil;
  if(secure&&([cell controlSize]>NSMiniControlSize||
     ([cell isBezeled]&&[cell bezelStyle]!=NSTextFieldSquareBezel&&[cell bezelStyle]!=NSTextFieldRoundedBezel)))return nil;
  if([cell drawsBackground]){
    NSColor *color=[[cell backgroundColor] colorUsingColorSpaceName:NSDeviceRGBColorSpace];
    if(!color||[color alphaComponent]!=1)return nil;
    if(!secure&&([color redComponent]<.99||[color greenComponent]<.99||[color blueComponent]<.99))return nil;
  }
  NSView *view=[cell controlView];
  return secure||!view||[view isKindOfClass:[NSTextField class]]?self:nil;
}

static int fieldInk(NSColor *color)
{
  NSColor *rgb=[color colorUsingColorSpaceName:NSDeviceRGBColorSpace];
  if(!rgb||[rgb alphaComponent]!=1)return -1;
  return ((int)lround([rgb redComponent]*255)<<16)|((int)lround([rgb greenComponent]*255)<<8)|
         (int)lround([rgb blueComponent]*255);
}

static int echoSize(NSSecureTextFieldCell *cell)
{
  NSFont *font=[cell font];
  if([font isEqual:[NSFont systemFontOfSize:0]])return 13;
  int points=(int)lround([font pointSize]);
  return (points==9||points==11||points==13||points==17)&&[font isEqual:[NSFont systemFontOfSize:points]]?points:0;
}

static int fieldEdge(NSTextFieldCell *cell)
{
  if([cell isBezeled])return [cell bezelStyle]==NSTextFieldRoundedBezel?NXTFieldRounded:NXTFieldSquare;
  if([cell isBordered])return NXTFieldLine;
  return [cell drawsBackground]?NXTFieldPlain:NXTFieldTransparent;
}

- (BOOL)secureFieldFitsContents:(NSSecureTextFieldCell *)cell
{
  int points=echoSize(cell);
  if(!points||![self fieldThemeForCell:cell]||fieldInk([cell textColor])<0)return NO;
  if(![cell isEnabled] && points!=13)return NO;
  switch([cell alignment]){
    case NSLeftTextAlignment:case NSNaturalTextAlignment:case NSCenterTextAlignment:case NSRightTextAlignment:return YES;
    default:return NO;
  }
}

- (CGFloat)secureFieldBulletAdvance {return NXTTigerSecureBulletAdvance();}

- (BOOL)drawField:(NSTextFieldCell *)cell frame:(NSRect)frame view:(NSView *)view
{
  CGFloat density=[[view window] backingScaleFactor];
  BOOL secure=[cell class]==[NSSecureTextFieldCell class];
  int width=(int)round(NSWidth(frame)),height=secure?(int)round(NSHeight(frame)):22;
  int p=(int)round(density*4),q=4;
  if(width<12||width>4090||density<1||density>2||fabs((CGFloat)p/q-density)>.001||
     (secure?(height<14||height>64||fabs(height-NSHeight(frame))>.001):(NSHeight(frame)<21||NSHeight(frame)>26)))return NO;
  NSRect face=secure?frame:NSMakeRect(NSMinX(frame),NSMidY(frame)-11,width,22);
  NSGraphicsContext *context=[NSGraphicsContext currentContext];
  NSRect allocation=alignedLayer(context,NSInsetRect(face,-3,-3));
  int logicalWidth=width+6,logicalHeight=height+6,w=(logicalWidth*p+q-1)/q,h=(logicalHeight*p+q-1)/q;
  NSData *background=rgbLayerBacking(context,allocation,view,logicalWidth,logicalHeight,w,h,density);
  BOOL enabled=[cell isEnabled],editable=[cell isEditable],windowActive=activeButtonWindow([view window]);
  NSTextView *editor=secure?[(NSSecureTextFieldCell *)cell nxsSecureEditorInView:view]:
    ([view isKindOfClass:[NSTextField class]]?(NSTextView *)[(NSTextField *)view currentEditor]:nil);
  BOOL editing=enabled&&editable&&windowActive&&editor!=nil;
  BOOL focused=editing&&[cell focusRingType]!=NSFocusRingTypeNone;
  // AppKit selects the secure echo in direct control hosts, but the host
  // decides how to draw its key-view indication.
  if(secure&&![view isKindOfClass:[NSTextField class]])focused=NO;
  NSInteger caret=editing&&[editor respondsToSelector:@selector(nxsTigerCaretXInField:)]?
    [editor nxsTigerCaretXInField:view]:-1;
  if(secure&&caret>=0)caret-=(NSInteger)round(NSMinX(face)-NSMinX([view bounds]));
  NSControlTint tint=[cell controlTint];if(tint==NSDefaultControlTint)tint=[NSColor currentControlTint];
  BOOL graphite=secure&&tint==NSGraphiteControlTint;
  BOOL fittedContents=secure&&[self secureFieldFitsContents:(NSSecureTextFieldCell *)cell];
  BOOL selected=fittedContents&&editor&&[editor selectedRange].length!=0;
  int points=secure?echoSize((NSSecureTextFieldCell *)cell):13;
  int edge=secure?fieldEdge(cell):NXTFieldSquare;
  int alignment=[cell alignment]==NSCenterTextAlignment?1:[cell alignment]==NSRightTextAlignment?2:0;
  int ink=secure?fieldInk([cell textColor]):0;
  int fill=secure&&[cell drawsBackground]?fieldInk([cell backgroundColor]):-1;
  if(fill==0xffffff)fill=-1;
  BOOL echo=secure&&[(NSSecureTextFieldCell *)cell echosBullets];
  int count=0,scroll=0,capsX=-1;
  if(fittedContents){
    // Only the echo length is passed to the independent renderer or its cache.
    count=(int)MIN(INT_MAX,editor?[[editor string] length]:[[cell stringValue] length]);
    if([[editor superview] isKindOfClass:[NSClipView class]])
      scroll=(int)MAX(0,MIN(INT_MAX,round(NSMinX([editor visibleRect])-NSMinX([editor bounds]))));
    if(windowActive&&[editor respondsToSelector:@selector(nxsSecureCapsLockVisible)]&&[editor nxsSecureCapsLockVisible]){
      NSRect bounds=[editor visibleRect];
      NSPoint badge=[editor convertPoint:NSMakePoint(NSMaxX(bounds)-18,NSMinY(bounds)) toView:view];
      capsX=(int)round(badge.x-NSMinX(face))+3;
    }
  }
  static NSCache *cache;
  if(!cache){cache=[NSCache new];[cache setTotalCostLimit:8*1024*1024];}
  NSArray *key=@[@(width),@(height),@(p),@(enabled),@(editable),@(focused),@(caret),@(secure),
    @(graphite),@(fittedContents),@(windowActive),@(selected),@(count),@(echo),@(scroll),@(capsX),@(points),@(edge),@(alignment),@(ink),@(fill),background];
  NSData *pixels=[cache objectForKey:key];
  if(!pixels){
    NSMutableData *rendered=[NSMutableData dataWithLength:(NSUInteger)w*h*3];
    BOOL result;
    if(secure&&!fittedContents&&edge!=NXTFieldSquare)return NO;
    if(fittedContents)result=NXTTigerRasterSecureField(width,height,enabled,editable,focused,graphite,windowActive,
      selected,caret>=0,count,echo,scroll,capsX,points,edge,alignment,ink,fill,p,q,[background bytes],[rendered mutableBytes]);
    else if(secure)result=NXTTigerRasterSizedField(width,height,enabled,editable,focused,graphite,(int)caret,
      p,q,[background bytes],[rendered mutableBytes]);
    else result=NXTTigerRasterField(width,enabled,editable,focused,(int)caret,p,q,[background bytes],[rendered mutableBytes]);
    if(!result)return NO;
    [cache setObject:rendered forKey:key cost:rendered.length];pixels=rendered;
  }
  [NSGraphicsContext saveGraphicsState];
  if([view superview])NSRectClip([view convertRect:[[view superview] visibleRect] fromView:[view superview]]);
  BOOL result=paintLayer(context,pixels,allocation,w,h,3,density);
  [NSGraphicsContext restoreGraphicsState];return result;
}

- (id)comboThemeForCell:(NSComboBoxCell *)cell
{
  if([cell class]!=[NSComboBoxCell class]||![cell isBezeled]||![cell drawsBackground]||
     [cell bezelStyle]!=NSTextFieldSquareBezel||[cell controlSize]>NSMiniControlSize||
     [cell controlTint]==NSClearControlTint)return nil;
  NSColor *color=[[cell backgroundColor] colorUsingColorSpaceName:NSDeviceRGBColorSpace];
  if(!color||[color alphaComponent]!=1||[color redComponent]<.99||[color greenComponent]<.99||[color blueComponent]<.99)return nil;
  return self;
}

- (NSRect)comboTextFrame:(NSRect)frame cell:(NSComboBoxCell *)cell
{
  NXTTigerComboGeometry geometry;
  if(!NXTTigerComboLayout([cell controlSize],NSWidth(frame),NSHeight(frame),&geometry))return frame;
  return NSMakeRect(NSMinX(frame),NSMinY(frame)+geometry.text_top,MAX(0,geometry.text_width),MAX(0,geometry.text_height));
}

- (NSRect)comboButtonFrame:(NSRect)frame cell:(NSComboBoxCell *)cell
{
  NXTTigerComboGeometry geometry;
  if(!NXTTigerComboLayout([cell controlSize],NSWidth(frame),NSHeight(frame),&geometry))return NSZeroRect;
  return NSMakeRect(NSMinX(frame)+geometry.button_x,NSMinY(frame),geometry.button_width,NSHeight(frame));
}

- (NSRect)comboEditorFrame:(NSRect)textFrame cell:(NSComboBoxCell *)cell
{
  NSRect bounds=NSInsetRect(textFrame,2,2);
  if(NSHeight(textFrame)!=21||![[cell font] isEqual:[NSFont systemFontOfSize:13]]){
    bounds.origin.y+=1;bounds.size.height=MAX(0,NSHeight(bounds)-1);
  }
  bounds.size.width=MAX(0,NSWidth(bounds));
  return bounds;
}

- (NSSize)comboSizeForCell:(NSComboBoxCell *)cell textSize:(NSSize)textSize
{
  int size=(int)[cell controlSize];NXTTigerComboGeometry geometry;
  int natural=NXTTigerComboNaturalHeight(size);
  if(!NXTTigerComboLayout(size,100,natural,&geometry))return textSize;
  CGFloat systemSize=size==NSRegularControlSize?13:size==NSSmallControlSize?11:9;
  CGFloat height=[[cell font] pointSize]<=systemSize?natural:MAX(natural,textSize.height+natural-geometry.text_height);
  return NSMakeSize(ceil(textSize.width+100-geometry.text_width),ceil(height));
}

- (BOOL)drawCombo:(NSComboBoxCell *)cell frame:(NSRect)frame view:(NSView *)view held:(BOOL)held
{
  CGFloat density=[[view window] backingScaleFactor];
  int width=round(NSWidth(frame)),height=round(NSHeight(frame)),p=round(density*4),q=4;
  if(width<25||height<10||width>4090||height>4090||density<1||density>2||fabs((CGFloat)p/q-density)>.001)return NO;
  int size=[cell controlSize];NSControlTint tint=[cell controlTint];
  NSControlTint focusTint=[NSColor currentControlTint];
  if(tint==NSDefaultControlTint)tint=focusTint;
  BOOL enabled=[cell isEnabled],editable=[cell isEditable],bordered=[cell isButtonBordered];
  BOOL keyWindow=activeButtonWindow([view window]),flipped=[view isFlipped];
  NSTextView *editor=[view isKindOfClass:[NSControl class]]?(NSTextView *)[(NSControl *)view currentEditor]:nil;
  BOOL focused=enabled&&[cell isSelectable]&&keyWindow&&editor&&[cell focusRingType]!=NSFocusRingTypeNone;
  int caretX=focused&&editable&&[editor respondsToSelector:@selector(nxsTigerCaretXInField:)]?
    (int)[editor nxsTigerCaretXInField:view]:-1;
  NSRect title=[cell titleRectForBounds:frame];
  int caretY=3+round(flipped?NSMinY(title)-NSMinY(frame):NSMaxY(frame)-NSMaxY(title));
  int caretHeight=MAX(0,round(NSHeight(title)));
  CGFloat fontSize=[[cell font] pointSize];
  if(size==NSMiniControlSize&&fontSize==9){caretY--;caretHeight=MIN(caretHeight+1,12);}
  else if(size==NSSmallControlSize&&fontSize==11)caretHeight=MIN(caretHeight,14);
  else if(size==NSRegularControlSize&&fontSize==13)caretHeight=MIN(caretHeight,height==26?17:16);
  NSGraphicsContext *context=[NSGraphicsContext currentContext];
  NSRect allocation=alignedLayer(context,NSInsetRect(frame,-3,-3));
  int logicalWidth=width+6,logicalHeight=height+6,w=(logicalWidth*p+q-1)/q,h=(logicalHeight*p+q-1)/q;
  NSData *backing=rgbLayerBacking(context,allocation,view,logicalWidth,logicalHeight,w,h,density);
  static NSCache *cache;
  if(!cache){cache=[NSCache new];[cache setTotalCostLimit:10*1024*1024];}
  NSArray *key=@[@(width),@(height),@(size),@(tint),@(focusTint),@(enabled),@(editable),@(held),@(bordered),@(keyWindow),
    @(focused),@(flipped),@(caretX),@(caretY),@(caretHeight),@(p),backing];
  NSData *pixels=[cache objectForKey:key];
  if(!pixels){
    NSMutableData *rendered=[NSMutableData dataWithLength:(NSUInteger)w*h*3];
    if(!NXTTigerRasterComboBox(width,height,size,(int)tint,(int)focusTint,enabled,editable,held,bordered,keyWindow,focused,
      flipped,caretX,caretY,caretHeight,p,q,[backing bytes],[rendered mutableBytes]))return NO;
    [cache setObject:rendered forKey:key cost:rendered.length];pixels=rendered;
  }
  [NSGraphicsContext saveGraphicsState];
  if([view superview])NSRectClip([view convertRect:[[view superview] visibleRect] fromView:[view superview]]);
  BOOL result=paintLayer(context,pixels,allocation,w,h,3,density);
  [NSGraphicsContext restoreGraphicsState];return result;
}

- (id)tokenThemeForCell:(NSTokenFieldCell *)cell
{
  if(cell&&![cell isKindOfClass:[NSTokenFieldCell class]])return nil;
  return self;
}

static BOOL defaultTokenFont(NSFont *font,NSControlSize size)
{
  CGFloat points=size==NSMiniControlSize?9:size==NSSmallControlSize?11:13;
  return fabs([font pointSize]-points)<.01&&
    [[font fontName] isEqual:[[NSFont systemFontOfSize:points] fontName]];
}

- (NSFont *)tokenCaptionFont:(NSFont *)font text:(NSString *)text
{
  CGFloat points=[font pointSize];
  NSControlSize size=fabs(points-9)<.01?NSMiniControlSize:fabs(points-11)<.01?NSSmallControlSize:NSRegularControlSize;
  if(defaultTokenFont(font,size)){
    NSFont *licensed=[NSFont fontWithName:@"GoRegular" size:points];
    if(licensed&&[text rangeOfCharacterFromSet:[[licensed coveredCharacterSet] invertedSet]].location==NSNotFound)
      return licensed;
  }
  return font?:[NSFont systemFontOfSize:13];
}

- (CGFloat)tokenCaptionWidth:(NSString *)text font:(NSFont *)font size:(NSControlSize)size
{
  int height=size==NSMiniControlSize?11:size==NSSmallControlSize?14:17;
  if(defaultTokenFont(font,size)){
    const NXTTigerCaptionModel *model=NXTTigerTokenCaptionModel([text UTF8String],height);
    if(model)return model->width-2;
    if([text rangeOfCharacterFromSet:[[NSCharacterSet characterSetWithCharactersInString:@" "] invertedSet]].location==NSNotFound)
      return [text length]*[font pointSize]*.31640625;
  }
  return [text sizeWithAttributes:@{NSFontAttributeName:[self tokenCaptionFont:font text:text]}].width;
}

static const uint8_t tokenCompletionSelectionRGB[3]={56,117,215};

- (NSColor *)tokenCompletionSelectionColor
{
  const uint8_t *rgb=tokenCompletionSelectionRGB;
  return [NSColor colorWithDeviceRed:rgb[0]/255. green:rgb[1]/255. blue:rgb[2]/255. alpha:1];
}

- (BOOL)drawTokenCompletionCaption:(NSString *)caption inRect:(NSRect)rect view:(NSView *)view ink:(NSColor *)ink
{
  const NXTTigerCaptionModel *model=NXTTigerTokenCaptionModel([caption UTF8String],17);
  CGFloat density=[[view window] backingScaleFactor];int p=(int)round(density*4),q=4;
  if(!model||model->width>NSWidth(rect)||p<4||p>8||fabs(density-p/4.)>.001)return NO;
  NSColor *color=[ink colorUsingColorSpaceName:NSDeviceRGBColorSpace];
  if(!color||[color alphaComponent]<.99)return NO;
  BOOL white=[color redComponent]>.99&&[color greenComponent]>.99&&[color blueComponent]>.99;
  BOOL black=[color redComponent]<.01&&[color greenComponent]<.01&&[color blueComponent]<.01;
  if(!white&&!black)return NO;
  NSGraphicsContext *context=[NSGraphicsContext currentContext];
  // Stock completion table text draws two points into the title rect and
  // one point below its rounded center allocation (flipped table coordinates).
  CGFloat dx=2,dy=[view isFlipped]?1:-1;
  NSRect allocation=alignedLayer(context,NSMakeRect(round(NSMinX(rect))+dx,
    floor(NSMidY(rect)-model->height/2.+.5)+dy,model->width,model->height));
  int w=(model->width*p+q-1)/q,h=(model->height*p+q-1)/q;
  // Preserve the sampled fractional selection edge. The row paper also
  // extends behind the part of the caption that is clipped by the viewport.
  const uint8_t unselected[3]={255,255,255};
  NSData *paper=rgbLayerBackingOverPaper(context,allocation,view,model->width,model->height,w,h,
    density,white?tokenCompletionSelectionRGB:unselected);
  NSMutableData *pixels=[NSMutableData dataWithLength:(NSUInteger)w*h*3];
  NXTTigerCapCaption placement={.model=model,.x=0,.y=0,.ink=white?255:0};
  if(!NXTTigerRasterCapLayersWithCaptions(NULL,0,&placement,1,model->width,model->height,
      p,q,[paper bytes],[pixels mutableBytes]))return NO;
  [NSGraphicsContext saveGraphicsState];NSRectClip(rect);
  BOOL painted=paintLayer(context,pixels,allocation,w,h,3,density);
  [NSGraphicsContext restoreGraphicsState];return painted;
}

- (BOOL)tokenFieldUsesSquareSurface:(NSTokenFieldCell *)cell
{
  if(![cell isBezeled]||![cell drawsBackground]||[cell bezelStyle]!=NSTextFieldSquareBezel)return NO;
  NSColor *color=[[cell backgroundColor] colorUsingColorSpaceName:NSDeviceRGBColorSpace];
  return color&&[color alphaComponent]==1&&[color redComponent]>=.99&&
         [color greenComponent]>=.99&&[color blueComponent]>=.99;
}

- (BOOL)drawTokenField:(NSTokenFieldCell *)cell frame:(NSRect)frame view:(NSView *)view
{
  if(![self tokenFieldUsesSquareSurface:cell])return NO;
  CGFloat density=[[view window] backingScaleFactor];
  int width=(int)round(NSWidth(frame)),height=(int)round(NSHeight(frame)),p=(int)round(density*4),q=4;
  if(width<6||height<6||width>4090||height>4090||density<1||density>2||fabs((CGFloat)p/q-density)>.001)return NO;
  NSGraphicsContext *context=[NSGraphicsContext currentContext];
  NSRect allocation=alignedLayer(context,NSInsetRect(frame,-3,-3));
  int lw=width+6,lh=height+6,w=(lw*p+q-1)/q,h=(lh*p+q-1)/q;
  NSData *paper=rgbLayerBacking(context,allocation,view,lw,lh,w,h,density);
  NSTextView *editor=[view isKindOfClass:[NSTokenField class]]?(NSTextView *)[(NSTokenField *)view currentEditor]:nil;
  BOOL enabled=[cell isEnabled],editable=[cell isEditable];
  BOOL focused=enabled&&editable&&editor&&activeButtonWindow([view window])&&
      [cell focusRingType]!=NSFocusRingTypeNone&&[view focusRingType]!=NSFocusRingTypeNone;
  NSControlTint controlTint=[cell controlTint];
  if(controlTint==NSDefaultControlTint)controlTint=[NSColor currentControlTint];
  int tint=focused?(controlTint==NSGraphiteControlTint?6:1):0;
  NSRect caret=[cell respondsToSelector:@selector(nxsDragCaretRectForBounds:)]?
    [cell nxsDragCaretRectForBounds:frame]:NSZeroRect;
  if(NSIsEmptyRect(caret)&&[editor respondsToSelector:@selector(nxsTokenCaretRectInField:)])
    caret=[editor nxsTokenCaretRectInField:view];
  int cx=NSIsEmptyRect(caret)?-1:(int)round(NSMinX(caret)-NSMinX(frame))+3;
  int cy=NSIsEmptyRect(caret)?0:(int)round(NSMinY(caret)-NSMinY(frame))+3;
  int ch=NSIsEmptyRect(caret)?0:(int)round(NSHeight(caret));
  static NSCache *cache;
  if(!cache){cache=[NSCache new];[cache setTotalCostLimit:8*1024*1024];}
  NSArray *key=@[@(width),@(height),@(p),@(enabled),@(editable),@(tint),@(cx),@(cy),@(ch),paper];
  NSData *pixels=[cache objectForKey:key];
  if(!pixels){
    NSMutableData *rendered=[NSMutableData dataWithLength:(NSUInteger)w*h*3];
    if(!NXTTigerRasterTokenField(width,height,enabled,editable,tint,cx,cy,ch,p,q,[paper bytes],[rendered mutableBytes]))return NO;
    [cache setObject:rendered forKey:key cost:rendered.length];pixels=rendered;
  }
  [NSGraphicsContext saveGraphicsState];
  if([view superview])NSRectClip([view convertRect:[[view superview] visibleRect] fromView:[view superview]]);
  BOOL result=paintLayer(context,pixels,allocation,w,h,3,density);
  [NSGraphicsContext restoreGraphicsState];
  return result;
}

- (BOOL)drawTokenAttachment:(NSRect)frame inView:(NSView *)view
                      state:(NSInteger)state joined:(NSUInteger)joined menu:(BOOL)menu
                    caption:(NSString *)caption font:(NSFont *)font ink:(NSColor *)ink
{
  CGFloat density=[[view window] backingScaleFactor];
  int width=(int)round(NSWidth(frame)),height=(int)round(NSHeight(frame)),p=(int)round(density*4),q=4;
  if(width<33||width>4090||density<1||density>2||fabs((CGFloat)p/q-density)>.001)return NO;
  NSGraphicsContext *context=[NSGraphicsContext currentContext];
  NSRect allocation=alignedLayer(context,frame);
  int w=(width*p+q-1)/q,h=(height*p+q-1)/q;
  NSData *paper=rgbLayerBacking(context,allocation,view,width,height,w,h,density);
  static NSCache *cache;
  if(!cache){cache=[NSCache new];[cache setTotalCostLimit:8*1024*1024];}
  NSControlSize size=height==11?NSMiniControlSize:height==14?NSSmallControlSize:NSRegularControlSize;
  NSColor *device=[ink colorUsingColorSpaceName:NSDeviceRGBColorSpace];
  BOOL fittedInk=device&&[device alphaComponent]>.99&&
    (state==2?([device redComponent]>.99&&[device greenComponent]>.99&&[device blueComponent]>.99):
      ([device redComponent]<.01&&[device greenComponent]<.01&&[device blueComponent]<.01));
  const NXTTigerCaptionModel *captionModel=defaultTokenFont(font,size)&&fittedInk?
    NXTTigerTokenCaptionModel([caption UTF8String],height):NULL;
  if(captionModel&&captionModel->width-2+34!=width)captionModel=NULL;
  NSArray *key=@[@(width),@(height),@(p),@(state),@(joined),@(menu),captionModel?caption:@"",paper];
  NSData *pixels=[cache objectForKey:key];
  if(!pixels){
    NSMutableData *rendered=[NSMutableData dataWithLength:(NSUInteger)w*h*3];
    if(!NXTTigerRasterTokenAttachmentWithCaption(width,height,(int)state,(int)joined,menu,captionModel,
        p,q,[paper bytes],[rendered mutableBytes]))return NO;
    [cache setObject:rendered forKey:key cost:rendered.length];pixels=rendered;
  }
  [NSGraphicsContext saveGraphicsState];
  if(!(joined&2)){
    // The adjoining glyph begins at its own device-aligned edge.
    NSRect next=alignedLayer(context,NSOffsetRect(frame,NSWidth(frame),0));
    NSRectClip(NSMakeRect(NSMinX(allocation),NSMinY(allocation),
      MIN(NSMinX(next)-NSMinX(allocation),w/density),h/density));
  }
  BOOL drawn=paintLayer(context,pixels,allocation,w,h,3,density);
  if(drawn&&[caption length]&&!captionModel){
    NSRectClip(frame);
    NSDictionary *attrs=@{NSFontAttributeName:[self tokenCaptionFont:font text:caption],
      NSForegroundColorAttributeName:ink?:[NSColor blackColor]};
    NSSize size=[caption sizeWithAttributes:attrs];
    CGFloat top=[view isFlipped]?NSMaxY(frame)-ceil(size.height)+1:NSMinY(frame);
    [caption drawInRect:NSMakeRect(round(NSMinX(frame)+18),round(top),ceil(size.width)+1,ceil(size.height)+1) withAttributes:attrs];
  }
  [NSGraphicsContext restoreGraphicsState];
  return drawn;
}


- (id)textAreaThemeForView:(NSScrollView *)view
{
  if([view borderType]!=NSBezelBorder||[view hasHorizontalScroller])return nil;
  NSTextView *text=[view documentView];
  if(![text isKindOfClass:[NSTextView class]]||[text isFieldEditor]||![text drawsBackground])return nil;
  NSColor *color=[[text backgroundColor] colorUsingColorSpaceName:NSDeviceRGBColorSpace];
  return color&&[color alphaComponent]==1&&[color redComponent]>=.99&&
    [color greenComponent]>=.99&&[color blueComponent]>=.99?self:nil;
}

- (BOOL)drawTextArea:(NSScrollView *)view
{
  CGFloat density=[[view window] backingScaleFactor];NSRect frame=[view bounds];
  int width=(int)round(NSWidth(frame)),height=(int)round(NSHeight(frame)),p=(int)round(density*4),q=4;
  if(width<18||height<3||width>4096||height>4096||density<1||density>2||fabs((CGFloat)p/q-density)>.001)return NO;
  NSTextView *text=[view documentView];NSRect caret=NSZeroRect;
  if([text respondsToSelector:@selector(nxsTigerCaretRectInTextArea:)])caret=[text nxsTigerCaretRectInTextArea:view];
  int cx=NSIsEmptyRect(caret)?-1:(int)round(NSMinX(caret)-NSMinX(frame));
  int cy=NSIsEmptyRect(caret)?-1:(int)round(NSMinY(caret)-NSMinY(frame));
  BOOL track=[view hasVerticalScroller]&&![[view verticalScroller] isEnabled];
  NSGraphicsContext *context=[NSGraphicsContext currentContext];
  NSRect allocation=alignedLayer(context,frame);
  int w=(width*p+q-1)/q,h=(height*p+q-1)/q;
  static NSCache *cache;
  if(!cache){cache=[NSCache new];[cache setTotalCostLimit:12*1024*1024];}
  NSArray *key=@[@(width),@(height),@(p),@(track),@(cx),@(cy)];
  NSData *pixels=[cache objectForKey:key];
  if(!pixels){
    NSMutableData *background=[NSMutableData dataWithLength:(NSUInteger)width*height*3];
    memset([background mutableBytes],255,background.length);
    NSMutableData *rendered=[NSMutableData dataWithLength:(NSUInteger)w*h*3];
    if(!NXTTigerRasterTextArea(width,height,track,cx,cy,p,q,[background bytes],[rendered mutableBytes]))return NO;
    [cache setObject:rendered forKey:key cost:rendered.length];pixels=rendered;
  }
  [NSGraphicsContext saveGraphicsState];
  if([view superview])NSRectClip([view convertRect:[[view superview] visibleRect] fromView:[view superview]]);
  BOOL result=paintLayer(context,pixels,allocation,w,h,3,density);
  [NSGraphicsContext restoreGraphicsState];return result;
}

- (id)scrollerThemeForView:(NSScroller *)view
{
  NSSize size=[view bounds].size;
  BOOL combo=comboListWindow([view window]);
  BOOL compact=[view controlSize]==NSSmallControlSize&&fabs(size.width-11.)<.01&&size.height>=11;
  BOOL regular=([view controlSize]==NSRegularControlSize||combo)&&
    MAX(size.width,size.height)>=([view isEnabled]?60:8)&&MIN(size.width,size.height)<=24;
  return (regular||compact)&&[view arrowsPosition]!=NSScrollerArrowsNone?self:nil;
}

- (NSRect)scrollerRectForPart:(NSScrollerPart)part view:(NSScroller *)view
{
  NSSize size=[view bounds].size;BOOL horizontal=size.width>size.height;
  int length=(int)round(horizontal?size.width:size.height);
  BOOL compact=!horizontal&&[view controlSize]==NSSmallControlSize&&fabs(size.width-11.)<.01;
  int extent=compact?11:comboListWindow([view window])?(int)round(MIN(size.width,size.height)):15;
  NXTTigerScrollerInterval segment=compact?
    NXTTigerCompactScrollerPart(length,[view isEnabled],[view floatValue],[view knobProportion],(int)part):
    NXTTigerScrollerPart(length,[view isEnabled],[view floatValue],[view knobProportion],(int)part);
  if(!segment.length&&(!compact||!segment.start))return NSZeroRect;
  return horizontal?NSMakeRect(segment.start,0,segment.length,extent):NSMakeRect(0,segment.start,extent,segment.length);
}

- (BOOL)drawScroller:(NSScroller *)view pressedPart:(NSScrollerPart)pressedPart
{
  NSRect frame=[view bounds];BOOL horizontal=NSWidth(frame)>NSHeight(frame);
  int length=(int)round(horizontal?NSWidth(frame):NSHeight(frame));
  int extent=(int)round(MIN(NSWidth(frame),NSHeight(frame)));
  NSWindow *window=[view window];
  BOOL combo=comboListWindow(window);
  BOOL completion=!combo&&[window respondsToSelector:@selector(nxsRectangularPopupPanelRect)]&&
    !NSIsEmptyRect([window nxsRectangularPopupPanelRect]);
  BOOL compact=!horizontal&&[view controlSize]==NSSmallControlSize&&extent==11;
  int logicalWidth=horizontal?length:extent,logicalHeight=horizontal?extent:length;
  CGFloat density=[[view window] backingScaleFactor];int p=(int)round(density*4),q=4;
  if(length<(compact?11:([view isEnabled]?60:8))||length>4096||fabs(MIN(NSWidth(frame),NSHeight(frame))-(compact?11:15))>.01||density<1||density>2||fabs((CGFloat)p/q-density)>.001)return NO;
  NSGraphicsContext *context=[NSGraphicsContext currentContext];NSRect allocation=alignedLayer(context,frame);
  int w=(logicalWidth*p+q-1)/q,h=(logicalHeight*p+q-1)/q;
  NSData *background;
  if(compact&&combo){
    // The native list paper ends at the lane's right edge. Keep the complete
    // device-pixel lane inside that edge when its logical width is fractional.
    NSRect right=alignedLayer(context,NSMakeRect(NSMaxX(frame),NSMinY(frame),1,1));
    allocation.origin.x=NSMinX(right)-w/density;
  }
  if((compact&&combo)||completion){
    // Both list panels have an opaque white paper layer under the scroller.
    // Use its color even when a scrolled backing is only partially repainted.
    NSMutableData *paper=[NSMutableData dataWithLength:(NSUInteger)logicalWidth*logicalHeight*3];
    memset([paper mutableBytes],255,paper.length);background=paper;
  }else background=rgbLayerBacking(context,allocation,view,logicalWidth,logicalHeight,w,h,density);
  BOOL enabled=[view isEnabled],key=completion||activeButtonWindow(window);
  NSControlTint tint=[NSColor currentControlTint];
  if(combo&&!compact&&tint==NSGraphiteControlTint)key=NO;
  int compactTint=compact?(tint==NSGraphiteControlTint?6:1):0;
  float value=[view floatValue],proportion=[view knobProportion];
  NXTTigerScrollerInterval knob=compact?NXTTigerCompactScrollerPart(length,enabled,value,proportion,NSScrollerKnob):
    NXTTigerScrollerPart(length,enabled,value,proportion,NSScrollerKnob);
  int pressed=(pressedPart==NSScrollerDecrementLine||pressedPart==NSScrollerIncrementLine)?(int)pressedPart:0;
  static NSCache *cache;
  if(!cache){cache=[NSCache new];[cache setTotalCostLimit:8*1024*1024];}
  NSArray *cacheKey=@[@(horizontal),@(length),@(extent),@(p),@(enabled),@(key),@(compactTint),@(knob.start),@(knob.length),@(pressed),background];
  NSData *pixels=[cache objectForKey:cacheKey];
  if(!pixels){
    NSMutableData *rendered=[NSMutableData dataWithLength:(NSUInteger)w*h*3];
    BOOL ok=compact?NXTTigerRasterCompactScroller(length,enabled,key,compactTint,value,proportion,pressed,p,q,[background bytes],[rendered mutableBytes]):
      NXTTigerRasterScroller(length,horizontal,enabled,key,value,proportion,pressed,p,q,[background bytes],[rendered mutableBytes]);
    if(!ok)return NO;
    [cache setObject:rendered forKey:cacheKey cost:rendered.length];pixels=rendered;
  }
  [NSGraphicsContext saveGraphicsState];
  if([view superview])NSRectClip([view convertRect:[[view superview] visibleRect] fromView:[view superview]]);
  BOOL result=paintLayer(context,pixels,allocation,w,h,3,density);
  [NSGraphicsContext restoreGraphicsState];return result;
}

/* Color wells use explicit stock view bounds and their own swatch, while
 * application-defined swatch painting continues through NSColorWell. */
- (BOOL)drawTigerColorWell:(NSColorWell *)well withBounds:(NSRect)bounds
{
  CGFloat density=[[well window] backingScaleFactor];
  int width=round(NSWidth(bounds)),height=round(NSHeight(bounds)),p=round(density*4),q=4;
  BOOL bordered=[well isBordered],enabled=[well isEnabled];
  BOOL textured=([[well window] styleMask]&NSTexturedBackgroundWindowMask)!=0;
  if(width<(bordered?6:4)||height<(bordered?10:4)||width>4088||height>4088||
     density<1||density>2||fabs((CGFloat)p/q-density)>.001)return NO;
  BOOL pressed=[[well cell] isHighlighted],selected=[well isActive]!=pressed;
  BOOL focused=bordered&&[[well window] isKeyWindow]&&[[well window] firstResponder]==well&&[well focusRingType]!=NSFocusRingTypeNone;
  NSControlTint tint=[[well cell] controlTint];if(tint==NSDefaultControlTint)tint=[NSColor currentControlTint];
  BOOL graphite=tint==NSGraphiteControlTint;
  int pad=NXTTigerColorWellExterior(bordered,focused),logicalWidth=width+2*pad,logicalHeight=height+2*pad;
  int w=(logicalWidth*p+q-1)/q,h=(logicalHeight*p+q-1)/q;
  NSGraphicsContext *context=[NSGraphicsContext currentContext];
  NSRect face=NSMakeRect(NSMinX(bounds),NSMinY(bounds),width,height);
  NSRect allocation=alignedLayer(context,NSInsetRect(face,-pad,-pad));
  NSData *background=rgbLayerBacking(context,allocation,well,logicalWidth,logicalHeight,w,h,density);
  NSColor *originalColor=[well color];
  NSString *space=[originalColor colorSpaceName];
  BOOL deviceMark=[space isEqual:NSDeviceRGBColorSpace]||[space isEqual:NSDeviceWhiteColorSpace]||[space isEqual:NSDeviceCMYKColorSpace];
  NSColor *color=[originalColor colorUsingColorSpaceName:NSDeviceRGBColorSpace];
  BOOL drawSwatch=color&&[well methodForSelector:@selector(drawWellInside:)]==[NSColorWell instanceMethodForSelector:@selector(drawWellInside:)];
  double red=drawSwatch?255*[color redComponent]:0,green=drawSwatch?255*[color greenComponent]:0,
      blue=drawSwatch?255*[color blueComponent]:0,alpha=drawSwatch?255*[color alphaComponent]:255;
  red=MAX(0,MIN(255,red));green=MAX(0,MIN(255,green));blue=MAX(0,MIN(255,blue));alpha=MAX(0,MIN(255,alpha));
  static NSCache *cache;if(!cache){cache=[NSCache new];[cache setTotalCostLimit:8*1024*1024];}
  NSArray *key=@[@(width),@(height),@(p),@(bordered),@(enabled),@(selected),@(focused),@(graphite),@(textured),
    @(drawSwatch),@(deviceMark),@(red),@(green),@(blue),@(alpha),background];
  NSData *pixels=[cache objectForKey:key];
  if(!pixels){
    NSMutableData *rendered=[NSMutableData dataWithLength:(NSUInteger)w*h*3];
    if(!NXTTigerRasterColorWell(width,height,bordered,enabled,selected,focused,graphite,textured,red,green,blue,alpha,
      drawSwatch,deviceMark,p,q,[background bytes],[rendered mutableBytes]))return NO;
    [cache setObject:rendered forKey:key cost:rendered.length];pixels=rendered;
  }
  [NSGraphicsContext saveGraphicsState];
  if([well superview])NSRectClip([well convertRect:[[well superview] visibleRect] fromView:[well superview]]);
  BOOL result=paintLayer(context,pixels,allocation,w,h,3,density);
  if(result&&!drawSwatch){
    NSRect inner=NSInsetRect(face,NXTTigerColorWellInset(bordered),NXTTigerColorWellInset(bordered));
    if(!NSIsEmptyRect(inner)){
      [NSGraphicsContext saveGraphicsState];NSRectClip(inner);
      [well drawWellInside:inner];
      if(bordered){
        NSRect remainder=inner,strip;
        NSRectEdge edges[]={NSMinXEdge,NSMaxXEdge,NSMinYEdge,NSMaxYEdge};
        [[NSColor colorWithCalibratedWhite:0 alpha:.2] set];
        for(int edge=0;edge<4;edge++){
          NSDivideRect(remainder,&strip,&remainder,1,edges[edge]);NSRectFillUsingOperation(strip,NSCompositeSourceOver);
        }
        [[NSColor colorWithCalibratedWhite:0 alpha:.1] set];
        for(int edge=0;edge<2;edge++){
          NSDivideRect(remainder,&strip,&remainder,1,edges[edge]);NSRectFillUsingOperation(strip,NSCompositeSourceOver);
        }
        NSDivideRect(remainder,&strip,&remainder,1,[well isFlipped]?NSMinYEdge:NSMaxYEdge);
        NSRectFillUsingOperation(strip,NSCompositeSourceOver);
      }
      [NSGraphicsContext restoreGraphicsState];
    }
  }
  [NSGraphicsContext restoreGraphicsState];return result;
}

- (id)datePickerThemeForCell:(NSDatePickerCell *)cell
{
  return [cell class]==[NSDatePickerCell class]&&
    [cell datePickerStyle]<=NSClockAndCalendarDatePickerStyle&&
    [cell controlTint]!=NSClearControlTint&&
    ![cell allowsEmptyDate]&&![cell displaysWeekOfYear]&&
    [[cell formatter] isKindOfClass:[NSDateFormatter class]]?self:nil;
}

- (NSFont *)datePickerFontForCell:(NSDatePickerCell *)cell
{
  NSFont *font=[cell font];
  CGFloat size=[font pointSize];
  if(!font||[[font fontName] isEqual:[[NSFont systemFontOfSize:size] fontName]]){
    if(!font||fabs(size-[NSFont systemFontSize])<.01)size=13;
    return [NSFont fontWithName:@"GoRegular" size:size]?:[NSFont systemFontOfSize:size];
  }
  return font;
}

static NSMutableData *datePickerDeviceBacking(NSGraphicsContext *context,NSRect allocation,int w,int h,CGFloat density)
{
  NSRect measure=allocation;
  measure.size=NSMakeSize((w+.0001)/density,(h+.0001)/density);
  NSDictionary *read=[context respondsToSelector:@selector(GSReadRectAtBackingScale:)]?
    [context GSReadRectAtBackingScale:measure]:nil;
  NSSize backingSize=[[read objectForKey:@"Size"] sizeValue];
  NSData *backingPixels=[read objectForKey:@"Data"];
  int bw=backingSize.width,bh=backingSize.height;
  if(bw<w||bh<h||backingPixels.length!=(NSUInteger)bw*bh*4)return nil;
  NSMutableData *rendered=[NSMutableData dataWithLength:(NSUInteger)w*h*3];
  uint8_t *pixels=[rendered mutableBytes];
  const uint8_t *source=[backingPixels bytes];
  for(int y=0;y<h;y++)for(int x=0;x<w;x++)
    memcpy(pixels+3*((size_t)y*w+x),source+4*((size_t)y*bw+x),3);
  return rendered;
}

- (BOOL)drawDatePickerRoundedFill:(NSRect)frame radius:(CGFloat)radius clip:(NSRect)clip
  color:(NSColor *)color view:(NSView *)view
{
  NSColor *device=[color colorUsingColorSpaceName:NSDeviceRGBColorSpace];
  if(!device||[device alphaComponent]!=1||NSIsEmptyRect(frame)||NSIsEmptyRect(clip))return NO;
  CGFloat density=[[view window] backingScaleFactor]?:1;
  int p=round(density*4),q=4;
  if(density<1||density>2||fabs((CGFloat)p/q-density)>.001)return NO;
  NSRect logical=NSIntegralRect(frame);
  int width=NSWidth(logical),height=NSHeight(logical),w=(width*p+q-1)/q,h=(height*p+q-1)/q;
  NSGraphicsContext *context=[NSGraphicsContext currentContext];
  NSRect allocation=alignedLayer(context,logical);
  NSMutableData *pixels=datePickerDeviceBacking(context,allocation,w,h,density);
  if(!pixels)return NO;
  CGFloat x=NSMinX(frame)-NSMinX(logical),y=[view isFlipped]?NSMinY(frame)-NSMinY(logical):NSMaxY(logical)-NSMaxY(frame);
  CGFloat left=NSMinX(clip)-NSMinX(logical),right=NSMaxX(clip)-NSMinX(logical);
  uint8_t ink[]={lround([device redComponent]*255),lround([device greenComponent]*255),lround([device blueComponent]*255)};
  uint8_t *rgb=[pixels mutableBytes];
  if(!NXTTigerRasterRoundedFillOverDevice(x,y,NSWidth(frame),NSHeight(frame),radius,left,right,
      width,height,p,q,ink,rgb,rgb))return NO;
  return paintLayer(context,pixels,allocation,w,h,3,density);
}

- (CGFloat)datePickerTextAdvance:(NSString *)text pointSize:(NSInteger)size bold:(BOOL)bold
{
  double advance;
  return NXTTigerDatePickerTextAdvance([text UTF8String],size,bold,&advance)?advance:-1;
}

- (BOOL)drawDatePickerText:(NSString *)text atX:(CGFloat)x baseline:(CGFloat)baseline
  alignment:(NSTextAlignment)alignment pointSize:(NSInteger)size bold:(BOOL)bold
  snap:(BOOL)snap roundAdvance:(BOOL)roundAdvance color:(NSColor *)color view:(NSView *)view
{
  NSColor *device=[color colorUsingColorSpaceName:NSDeviceRGBColorSpace];
  if(!device)return NO;
  if([device alphaComponent]==0)return YES;
  if([device alphaComponent]!=1)return NO;
  double advance;
  if(!NXTTigerDatePickerTextAdvance([text UTF8String],size,bold,&advance))return NO;
  if(![text length])return YES;
  CGFloat density=[[view window] backingScaleFactor]?:1;
  int p=round(density*4),q=4;
  if(density<1||density>2||fabs((CGFloat)p/q-density)>.001)return NO;
  CGFloat start=x-(alignment==NSRightTextAlignment?advance:alignment==NSCenterTextAlignment?advance/2:0);
  if(snap)start=floor(start);
  CGFloat left=floor(start)-2;
  int logicalWidth=ceil(start+advance+2)-left,logicalHeight=18;
  int w=(logicalWidth*p+q-1)/q,h=(logicalHeight*p+q-1)/q;
  NSGraphicsContext *context=[NSGraphicsContext currentContext];
  CGFloat top=[view isFlipped]?baseline-13:baseline-(logicalHeight-13);
  NSRect allocation=alignedLayer(context,NSMakeRect(left,top,logicalWidth,logicalHeight));
  NSMutableData *rendered=datePickerDeviceBacking(context,allocation,w,h,density);
  if(!rendered)return NO;
  uint8_t *pixels=[rendered mutableBytes];
  uint8_t ink[]={lround([device redComponent]*255),lround([device greenComponent]*255),lround([device blueComponent]*255)};
  if(!NXTTigerRasterDatePickerText([text UTF8String],size,bold,start-left,13,roundAdvance,
      logicalWidth,logicalHeight,ink,p,q,pixels,pixels))return NO;
  return paintLayer(context,rendered,allocation,w,h,3,density);
}

- (BOOL)drawDatePickerBezel:(NSDatePickerCell *)cell frame:(NSRect)frame
                      view:(NSView *)view editable:(BOOL)editable focused:(BOOL)focused
{
  CGFloat density=[[view window] backingScaleFactor]?:1;
  int p=round(density*4),q=4,pad=NXTTigerSquareBezelPad;
  if(NSWidth(frame)<4||NSHeight(frame)<4||NSWidth(frame)>4088||NSHeight(frame)>4088||
      density<1||density>2||fabs((CGFloat)p/q-density)>.001)return NO;
  int logicalWidth=ceil(NSWidth(frame))+2*pad,logicalHeight=ceil(NSHeight(frame))+2*pad;
  int w=(logicalWidth*p+q-1)/q,h=(logicalHeight*p+q-1)/q;
  NSGraphicsContext *context=[NSGraphicsContext currentContext];
  NSRect allocation=alignedLayer(context,NSInsetRect(frame,-pad,-pad));
  NSControlTint tint=[cell controlTint];if(tint==NSDefaultControlTint)tint=[NSColor currentControlTint];
  NSColor *color=[[cell backgroundColor] colorUsingColorSpaceName:NSDeviceRGBColorSpace];
  BOOL fill=[cell drawsBackground]&&color!=nil;
  /* Preserve explicitly supplied translucent or pattern colors through AppKit's
   * ordinary background fill. The procedural bezel composes over that backing. */
  if([cell drawsBackground]&&(!color||[color alphaComponent]<1)){
    [[cell backgroundColor] set];NSRectFill(frame);fill=NO;
  }
  int red=color?lround([color redComponent]*255):0,green=color?lround([color greenComponent]*255):0,
      blue=color?lround([color blueComponent]*255):0;
  NSData *backing=rgbLayerBacking(context,allocation,view,logicalWidth,logicalHeight,w,h,density);
  static NSCache *cache;
  if(!cache){cache=[NSCache new];[cache setTotalCostLimit:4*1024*1024];}
  BOOL bezeled=[cell isBezeled],bordered=[cell isBordered],graphite=tint==NSGraphiteControlTint;
  NSArray *key=@[@(NSWidth(frame)),@(NSHeight(frame)),@(p),@(editable),@(bezeled),@(bordered),@(focused),
      @(graphite),@(fill),@(red),@(green),@(blue),backing];
  NSData *pixels=[cache objectForKey:key];
  if(!pixels){
    NSMutableData *rendered=[NSMutableData dataWithLength:(NSUInteger)w*h*3];
    if(!NXTTigerRasterSquareBezel(NSWidth(frame),NSHeight(frame),editable,bezeled,bordered,
       focused,graphite,fill,red,green,blue,p,q,[backing bytes],[rendered mutableBytes]))return NO;
    [cache setObject:rendered forKey:key cost:rendered.length];pixels=rendered;
  }
  [NSGraphicsContext saveGraphicsState];
  if([view superview])NSRectClip([view convertRect:[[view superview] visibleRect] fromView:[view superview]]);
  /* The rasterizer preserves unfocused padding. A second logical
   * clipping pass here discards partially covered native rows and the
   * antialiasing of a half-point border at integral HiDPI densities. */
  BOOL result=paintLayer(context,pixels,allocation,w,h,3,density);
  [NSGraphicsContext restoreGraphicsState];return result;
}

- (BOOL)drawDatePickerOpticalLayer:(NSInteger)mark frame:(NSRect)frame view:(NSView *)view
{
  CGFloat density=[[view window] backingScaleFactor]?:1;
  int p=round(density*4),q=4,width=mark<0?122:mark==NXTTigerDatePickerClockCenter?8:12,
      height=mark<0?123:width;
  if(density<1||density>2||fabs((CGFloat)p/q-density)>.001)return NO;
  BOOL center=mark==NXTTigerDatePickerClockCenter;
  /* NSImage's stock half-point draw encloses the logical destination before
   * sampling it. The generated dial and center use that same allocation. */
  NSRect destination=(mark<0||center)?NSIntegralRect(frame):frame;
  BOOL expandX=NSWidth(destination)>width,expandY=NSHeight(destination)>height;
  width+=expandX;height+=expandY;
  int w=(width*p+q-1)/q,h=(height*p+q-1)/q;
  NSGraphicsContext *context=[NSGraphicsContext currentContext];NSRect allocation=alignedLayer(context,destination);
  NSData *pixels=nil;
  if(center){
    NSMutableData *rendered=datePickerDeviceBacking(context,allocation,w,h,density);
    if(!rendered)return NO;
    uint8_t *rgb=[rendered mutableBytes];
    if(!NXTTigerRasterDatePickerMarkOverDevice(mark,expandX,expandY,p,q,rgb,rgb))return NO;
    pixels=rendered;
  }else{
    NSData *backing=rgbLayerBacking(context,allocation,view,width,height,w,h,density);
    if(mark<0){
      NSMutableData *rendered=[NSMutableData dataWithLength:(NSUInteger)w*h*3];
      if(!NXTTigerRasterDatePickerClockFaceInRect(expandX,expandY,p,q,[backing bytes],[rendered mutableBytes]))return NO;
      pixels=rendered;
    }else{
      static NSCache *cache;
      if(!cache){cache=[NSCache new];[cache setTotalCostLimit:4*1024*1024];}
      NSArray *key=@[@(mark),@(p),backing];
      pixels=[cache objectForKey:key];
      if(!pixels){
        NSMutableData *rendered=[NSMutableData dataWithLength:(NSUInteger)w*h*3];
        if(!NXTTigerRasterDatePickerMark(mark,p,q,[backing bytes],[rendered mutableBytes]))return NO;
        [cache setObject:rendered forKey:key cost:rendered.length];pixels=rendered;
      }
    }
  }
  [NSGraphicsContext saveGraphicsState];
  if([view superview])NSRectClip([view convertRect:[[view superview] visibleRect] fromView:[view superview]]);
  BOOL result=paintLayer(context,pixels,allocation,w,h,3,density);
  [NSGraphicsContext restoreGraphicsState];return result;
}

- (BOOL)drawDatePickerMark:(NSInteger)mark frame:(NSRect)frame view:(NSView *)view
{
  return [self drawDatePickerOpticalLayer:mark frame:frame view:view];
}

- (void)prepareDatePickerClock:(NSRect)face forWindow:(NSWindow *)window
{
  CGFloat scale=[window backingScaleFactor];
  int p=(int)lround(scale*4);
  if(scale<1||scale>2||fabs((CGFloat)p/4.-scale)>.001)return;
  NSColor *base=[[window backgroundColor] colorUsingColorSpaceName:NSDeviceRGBColorSpace];
  if(!base||[base alphaComponent]<1)return;
  NSRect destination=NSIntegralRect(face);
  uint8_t paper[3]={lround(255*[base redComponent]),lround(255*[base greenComponent]),
                    lround(255*[base blueComponent])};
  NXTTigerPrepareDatePickerClock(NSWidth(destination)>122,NSHeight(destination)>123,p,4,paper);
}

- (BOOL)drawDatePickerClockFace:(NSRect)frame view:(NSView *)view
{
  return [self drawDatePickerOpticalLayer:-1 frame:frame view:view];
}

- (BOOL)drawDatePickerClockHands:(NSRect)clock hour:(double)hour minute:(double)minute
  second:(double)second showSeconds:(BOOL)seconds view:(NSView *)view
{
  CGFloat density=[[view window] backingScaleFactor]?:1;
  if(density<1||density>2||fabs(density*4-round(density*4))>.001||
     NSWidth(clock)!=122||NSHeight(clock)!=123)return NO;
  NSGraphicsContext *context=[NSGraphicsContext currentContext];
  NSRect logical=NSIntegralRect(clock),allocation=alignedLayer(context,logical);
  int w=ceil(NSWidth(logical)*density),h=ceil(NSHeight(logical)*density);
  NSMutableData *back=datePickerDeviceBacking(context,allocation,w,h,density);
  if(!back)return NO;
  double cx=(NSMidX(clock)-NSMinX(logical))*density;
  double cy=([view isFlipped]?NSMidY(clock)-NSMinY(logical):NSMaxY(logical)-NSMidY(clock))*density;
  if(!NXTTigerRasterDatePickerHands(hour,minute,second,seconds,density,cx,cy,w,h,[back mutableBytes]))return NO;
  [NSGraphicsContext saveGraphicsState];
  if([view superview])NSRectClip([view convertRect:[[view superview] visibleRect] fromView:[view superview]]);
  BOOL result=paintLayer(context,back,allocation,w,h,3,density);
  [NSGraphicsContext restoreGraphicsState];
  return result;
}



- (id)levelThemeForCell:(NSCell *)cell
{
  return [cell isKindOfClass:[NSLevelIndicatorCell class]]&&
    NXTTigerLevelHeight([(NSLevelIndicatorCell *)cell style])?self:nil;
}

- (NSSize)levelSizeForCell:(NSLevelIndicatorCell *)cell bounds:(NSRect)bounds
{
  int style=[cell style];NSImage *image=style==NSRatingLevelIndicatorStyle?[cell image]:nil;
  NSSize rank=image?[image size]:NSMakeSize(13,13);
  CGFloat width=style==NSRatingLevelIndicatorStyle?
    MAX(0.,floor([cell maxValue]-[cell minValue]+.5))*rank.width:
    NXTTigerLevelWidth(style,NSWidth(bounds),[cell minValue],[cell maxValue],round(rank.width));
  CGFloat height=style==NSRatingLevelIndicatorStyle?rank.height:NXTTigerLevelHeight(style);
  return NSMakeSize(width,height+NXTTigerLevelTickSpace([cell numberOfTickMarks],[cell numberOfMajorTickMarks]));
}

- (NSRect)levelTickForCell:(NSLevelIndicatorCell *)cell frame:(NSRect)frame index:(NSInteger)index view:(NSView *)view
{
  int x,y,w,h;
  NXTTigerLevelTick(round(NSWidth(frame)),round(NSHeight(frame)),[cell numberOfTickMarks],
    [cell numberOfMajorTickMarks],[cell tickMarkPosition]==NSTickMarkAbove,index,&x,&y,&w,&h);
  return NSMakeRect(NSMinX(frame)+x,[view isFlipped]?NSMinY(frame)+y:NSMaxY(frame)-y-h,w,h);
}

- (BOOL)drawLevel:(NSLevelIndicatorCell *)cell frame:(NSRect)frame view:(NSView *)view
{
  CGFloat density=[[view window] backingScaleFactor];
  int width=round(NSWidth(frame)),height=round(NSHeight(frame)),style=[cell style],p=round(density*4),q=4;
  if(width<1||height<1||width>4088||height>4088||density<1||density>2||fabs((CGFloat)p/q-density)>.001)return NO;
  BOOL focused=[cell isEnabled]&&activeButtonWindow([view window])&&[cell showsFirstResponder]&&
    [cell focusRingType]!=NSFocusRingTypeNone;
  NSControlTint tint=[cell controlTint];if(tint==NSDefaultControlTint)tint=[NSColor currentControlTint];
  bool graphite=tint==NSGraphiteControlTint,above=[cell tickMarkPosition]==NSTickMarkAbove;
  NSImage *image=style==NSRatingLevelIndicatorStyle?[cell image]:nil;
  NSSize rank=image?[image size]:NSMakeSize(13,13);
  if(rank.width<1||rank.height<1)return NO;
  int pad=focused?4:0,logicalWidth=width+2*pad,logicalHeight=height+2*pad;
  int w=(logicalWidth*p+q-1)/q,h=(logicalHeight*p+q-1)/q;
  NSGraphicsContext *context=[NSGraphicsContext currentContext];
  NSRect face=NSMakeRect(NSMinX(frame),NSMinY(frame),width,height);
  NSRect allocation=alignedLayer(context,NSInsetRect(face,-pad,-pad));
  NSData *background=rgbLayerBacking(context,allocation,view,logicalWidth,logicalHeight,w,h,density);
  int windowX=round([view convertPoint:face.origin toView:nil].x);
  int ticks=[cell numberOfTickMarks],major=[cell numberOfMajorTickMarks];
  double minimum=[cell minValue],maximum=[cell maxValue],value=[cell doubleValue],warning=[cell warningValue],critical=[cell criticalValue];
  static NSCache *cache;
  if(!cache){cache=[NSCache new];[cache setTotalCostLimit:16*1024*1024];}
  NSArray *key=@[@(width),@(height),@(style),@(minimum),@(maximum),@(value),@(warning),@(critical),
    @(ticks),@(major),@(above),@([cell isHighlighted]),@(focused),@(graphite),@(windowX&1),
    @(rank.width),@(rank.height),@(image!=nil),@(p),background];
  NSData *pixels=[cache objectForKey:key];
  if(!pixels){
    NSMutableData *rendered=[NSMutableData dataWithLength:(NSUInteger)w*h*3];
    if(!NXTTigerRasterLevel(width,height,style,minimum,maximum,value,warning,critical,ticks,major,above,
      [cell isHighlighted],focused,graphite,windowX,round(rank.width),round(rank.height),image!=nil,p,q,
      [background bytes],[rendered mutableBytes]))return NO;
    [cache setObject:rendered forKey:key cost:rendered.length];pixels=rendered;
  }
  [NSGraphicsContext saveGraphicsState];
  if([view superview])NSRectClip([view convertRect:[[view superview] visibleRect] fromView:[view superview]]);
  BOOL result=paintLayer(context,pixels,allocation,w,h,3,density);
  if(result&&image){
    int space=NXTTigerLevelTickSpace(ticks,major);CGFloat body=height-space;
    CGFloat inset=floor((body-rank.height)/2.);
    CGFloat top=above?space+inset:inset;
    int count=MAX(0,MIN((int)floor(maximum-minimum+.5),(int)floor(value-minimum+.5)));
    NSRectClip(face);
    for(int i=0;i<count;i++){
      CGFloat y=[view isFlipped]?NSMinY(face)+top:NSMaxY(face)-top-rank.height;
      [image drawInRect:NSMakeRect(NSMinX(face)+i*rank.width,y,rank.width,rank.height)
        fromRect:NSZeroRect operation:NSCompositeSourceOver fraction:1 respectFlipped:YES hints:nil];
    }
  }
  [NSGraphicsContext restoreGraphicsState];return result;
}

- (id)imageWellThemeForCell:(NSImageCell *)cell
{
  // Preserve custom NSImageCell drawing overrides while using the same stock
  // cell for all ordinary views, including app-owned NSImageView subclasses.
  return [cell class]==[NSImageCell class]&&[cell imageFrameStyle]<=NSImageFrameButton?self:nil;
}

- (NSSize)imageWellMinimumSize:(NSImageCell *)cell
{
  int width,height;NXTTigerImageWellMinimumSize([cell imageFrameStyle],&width,&height);
  return NSMakeSize(width,height);
}

- (NSRect)imageWellContentRect:(NSImageCell *)cell bounds:(NSRect)bounds flipped:(BOOL)flipped
{
  NXTTigerImageWellRect r=NXTTigerImageWellContentRect(
    (NXTTigerImageWellRect){NSMinX(bounds),NSMinY(bounds),NSWidth(bounds),NSHeight(bounds)},
    [cell imageFrameStyle],flipped);
  return NSMakeRect(r.x,r.y,r.width,r.height);
}

- (NSRect)imageWellImageRect:(NSImageCell *)cell content:(NSRect)content flipped:(BOOL)flipped
{
  NSSize image=[[cell image] size];
  NXTTigerImageWellRect r=NXTTigerImageWellImageRect(
    (NXTTigerImageWellRect){NSMinX(content),NSMinY(content),NSWidth(content),NSHeight(content)},
    image.width,image.height,[cell imageScaling],[cell imageAlignment],flipped);
  return NSMakeRect(r.x,r.y,r.width,r.height);
}

- (BOOL)drawImageWell:(NSImageCell *)cell frame:(NSRect)frame view:(NSView *)view
{
  NSWindow *window=[view window];
  CGFloat density=window?[window backingScaleFactor]:1;
  int width=round(NSWidth(frame)),height=round(NSHeight(frame)),p=round(density*4),q=4;
  if(width<1||height<1||width>4088||height>4088||density<1||density>2||fabs((CGFloat)p/q-density)>.001)return NO;
  BOOL focused=[view isKindOfClass:[NSImageView class]]&&[cell isSelectable]&&[(NSImageView *)view allowsCutCopyPaste]&&
    [window isKeyWindow]&&[window firstResponder]==view&&[cell focusRingType]!=NSFocusRingTypeNone&&[view focusRingType]!=NSFocusRingTypeNone;
  int style=[cell imageFrameStyle];
  if(style==NSImageFrameNone&&!focused)return YES;
  NSControlTint tint=[cell controlTint];if(tint==NSDefaultControlTint)tint=[NSColor currentControlTint];
  BOOL graphite=tint==NSGraphiteControlTint,highlighted=[cell isHighlighted],enabled=[cell isEnabled],flipped=[view isFlipped];
  NSRect base=[view convertRect:frame toView:nil];
  int windowY=(int)lround(NSMaxY(base))-1;
  int pad=focused?4:0,logicalWidth=width+2*pad,logicalHeight=height+2*pad;
  int w=(logicalWidth*p+q-1)/q,h=(logicalHeight*p+q-1)/q;
  if((size_t)w*h>8*1024*1024)return NO;
  NSGraphicsContext *context=[NSGraphicsContext currentContext];
  NSRect allocation=alignedLayer(context,NSInsetRect(frame,-pad,-pad));
  NSData *background=rgbLayerBacking(context,allocation,view,logicalWidth,logicalHeight,w,h,density);
  static NSCache *cache;
  if(!cache){cache=[NSCache new];[cache setTotalCostLimit:12*1024*1024];}
  NSArray *key=@[@(width),@(height),@(style),@(enabled),@(highlighted),@(focused),@(graphite),@(flipped),@(windowY&3),@(p),background];
  NSData *pixels=[cache objectForKey:key];
  if(!pixels){
    NSMutableData *rendered=[NSMutableData dataWithLength:(NSUInteger)w*h*3];
    if(!NXTTigerRasterImageWell(width,height,style,enabled,highlighted,focused,graphite,flipped,windowY,p,q,
      [background bytes],[rendered mutableBytes]))return NO;
    [cache setObject:rendered forKey:key cost:rendered.length];pixels=rendered;
  }
  [NSGraphicsContext saveGraphicsState];
  if([view superview])NSRectClip([view convertRect:[[view superview] visibleRect] fromView:[view superview]]);
  BOOL result=paintLayer(context,pixels,allocation,w,h,3,density);
  [NSGraphicsContext restoreGraphicsState];
  if(result&&getenv("NEXTSPACE_TIGER_CONTROL_TRACE")){
    fprintf(stderr,"NXT_TIGER image well style %d %d %d %.2f %d %d %d base %.3f %.3f\n",
      style,width,height,density,enabled,highlighted,focused,NSMinX(base),NSMinY(base));
  }
  return result;
}

- (id)progressThemeForView:(NSProgressIndicator *)view
{
  return ([view style]==NSProgressIndicatorSpinningStyle||
    ([view style]==NSProgressIndicatorBarStyle&&![view isVertical]))&&
    [view controlSize]<=NSMiniControlSize&&
    [view controlTint]!=NSClearControlTint?self:nil;
}

- (NSSize)progressSizeForView:(NSProgressIndicator *)view
{
  if([view style]==NSProgressIndicatorSpinningStyle){
    int size=NXTTigerSpinnerSize([view controlSize]);
    return NSMakeSize(size,size);
  }
  return NSMakeSize(NSWidth([view frame]),NXTTigerProgressHeight([view controlSize]));
}

- (int)progressPhaseForView:(NSProgressIndicator *)view centiseconds:(unsigned)ticks
{
  if([view style]==NSProgressIndicatorSpinningStyle)return NXTTigerSpinnerPhase(ticks);
  return NXTTigerProgressPhase([view isIndeterminate],ticks);
}

- (BOOL)drawSpinner:(NSProgressIndicator *)view frame:(NSRect)frame phase:(int)phase
{
  CGFloat density=[[view window] backingScaleFactor];
  int size=(int)[view controlSize],width=(int)round(NSWidth(frame)),
      height=(int)round(NSHeight(frame)),p=(int)round(density*4),q=4;
  if(width<1||height<1||width>4096||height>4096||density<1||density>2||
     fabs((CGFloat)p/q-density)>.001)return NO;
  NSGraphicsContext *context=[NSGraphicsContext currentContext];
  NSRect allocation=alignedLayer(context,frame);
  int w=(width*p+q-1)/q,h=(height*p+q-1)/q;
  NSData *background=rgbLayerBacking(context,allocation,view,width,height,w,h,density);
  NSWindow *window=[view window];
  BOOL active=activeButtonWindow(window)||([window styleMask]&NSUtilityWindowMask);
  static NSCache *cache;
  if(!cache){cache=[NSCache new];[cache setTotalCostLimit:8*1024*1024];}
  NSArray *key=@[@(size),@(width),@(height),@(p),@(active),@(phase%12),background];
  NSData *pixels=[cache objectForKey:key];
  if(!pixels){
    NSMutableData *rendered=[NSMutableData dataWithLength:w*h*3];
    if(!NXTTigerRasterSpinner(width,height,size,active,phase,p,q,
         [background bytes],[rendered mutableBytes]))return NO;
    [cache setObject:rendered forKey:key cost:rendered.length];pixels=rendered;
  }
  [NSGraphicsContext saveGraphicsState];
  if([view superview])NSRectClip([view convertRect:[[view superview] visibleRect] fromView:[view superview]]);
  BOOL result=paintLayer(context,pixels,allocation,w,h,3,density);
  [NSGraphicsContext restoreGraphicsState];return result;
}


- (BOOL)drawProgress:(NSProgressIndicator *)view frame:(NSRect)frame phase:(int)phase
{
  if([view style]==NSProgressIndicatorSpinningStyle)return [self drawSpinner:view frame:frame phase:phase];
  CGFloat density=[[view window] backingScaleFactor];
  int size=(int)[view controlSize],width=(int)round(NSWidth(frame)),
      height=NXTTigerProgressHeight(size),p=(int)round(density*4),q=4;
  if(width<8||width>4096||density<1||density>2||fabs((CGFloat)p/q-density)>.001)return NO;
  NSGraphicsContext *context=[NSGraphicsContext currentContext];
  NSRect face=NSMakeRect(NSMinX(frame),NSMinY(frame),width,height);
  NSRect allocation=alignedLayer(context,face);
  int w=(width*p+q-1)/q,h=(height*p+q-1)/q;
  NSData *background=rgbLayerBacking(context,allocation,view,width,height,w,h,density);
  NSWindow *window=[view window];
  BOOL active=activeButtonWindow(window)||([window styleMask]&NSUtilityWindowMask);
  NSControlTint tint=[view controlTint];
  if(tint==NSDefaultControlTint)tint=[NSColor currentControlTint];
  BOOL graphite=tint==NSGraphiteControlTint,busy=[view isIndeterminate];
  float fraction=NXTTigerProgressFraction([view minValue],[view maxValue],[view doubleValue]);
  static NSCache *cache;
  if(!cache){cache=[NSCache new];[cache setTotalCostLimit:24*1024*1024];}
  // A full or empty bar has a constant material, regardless of its clock.
  if(!busy&&(fraction==0||fraction==1))phase=0;
  NSArray *key=@[@(size),@(width),@(p),@(active),@(graphite),@(busy),@(fraction),@(phase),background];
  NSData *pixels=[cache objectForKey:key];
  if(!pixels){
    NSMutableData *rendered=[NSMutableData dataWithLength:w*h*3];
    if(!NXTTigerRasterProgress(width,size,active,graphite,busy,fraction,phase,p,q,
         [background bytes],[rendered mutableBytes]))return NO;
    [cache setObject:rendered forKey:key cost:rendered.length];pixels=rendered;
  }
  [NSGraphicsContext saveGraphicsState];
  if([view superview])NSRectClip([view convertRect:[[view superview] visibleRect] fromView:[view superview]]);
  if(NSHeight(frame)<height)NSRectClip(frame);
  BOOL result=paintLayer(context,pixels,allocation,w,h,3,density);
  [NSGraphicsContext restoreGraphicsState];return result;
}

- (id)stepperThemeForCell:(NSCell *)cell
{
  return [cell isKindOfClass:[NSStepperCell class]]&&
    NXTTigerStepperWidth((int)[cell controlSize])&&[cell controlTint]!=NSClearControlTint?self:nil;
}

- (NSSize)stepperSizeForCell:(NSCell *)cell
{
  int size=(int)[cell controlSize];
  return NSMakeSize(NXTTigerStepperWidth(size),NXTTigerStepperHeight(size));
}

- (BOOL)drawStepper:(NSStepperCell *)cell frame:(NSRect)frame view:(NSView *)view pressed:(int)pressed
{
  CGFloat density=[[view window] backingScaleFactor];
  int size=(int)[cell controlSize],p=(int)round(density*4),q=4;
  int width=NXTTigerStepperWidth(size),height=NXTTigerStepperHeight(size);
  if(!width||density<1||density>2||fabs((CGFloat)p/q-density)>.001)return NO;
  NSRect face=NSMakeRect(NSMinX(frame)+floor((NSWidth(frame)-width)/2),
                        NSMinY(frame)+floor((NSHeight(frame)-height)/2),width,height);
  NSGraphicsContext *context=[NSGraphicsContext currentContext];
  NSRect allocation=alignedLayer(context,face);
  int w=(width*p+q-1)/q,h=(height*p+q-1)/q;
  NSData *background=rgbLayerBacking(context,allocation,view,width,height,w,h,density);
  int state=[cell isEnabled]?pressed:3;
  BOOL graphite=[cell controlTint]==NSGraphiteControlTint;
  static NSCache *cache;
  if(!cache){cache=[NSCache new];[cache setTotalCostLimit:2*1024*1024];}
  NSArray *key=@[@(size),@(state),@(graphite),@(p),background];
  NSData *pixels=[cache objectForKey:key];
  if(!pixels){
    NSMutableData *rendered=[NSMutableData dataWithLength:w*h*3];
    if(!NXTTigerRasterStepper(size,graphite,state,p,q,[background bytes],[rendered mutableBytes]))return NO;
    [cache setObject:rendered forKey:key cost:rendered.length];pixels=rendered;
  }
  [NSGraphicsContext saveGraphicsState];
  if([view superview])NSRectClip([view convertRect:[[view superview] visibleRect] fromView:[view superview]]);
  if(NSWidth(frame)<width||NSHeight(frame)<height)NSRectClip(frame);
  BOOL result=paintLayer(context,pixels,allocation,w,h,3,density);
  [NSGraphicsContext restoreGraphicsState];return result;
}

- (id)sliderThemeForCell:(NSSliderCell *)cell
{
  if(![cell isKindOfClass:[NSSliderCell class]] ||
     [cell sliderType]!=NSLinearSlider || [cell numberOfTickMarks]!=0 ||
     [cell controlSize]!=NSRegularControlSize || [cell image] || [[cell title] length])return nil;
  NSView *view=[cell controlView];
  return !view || NSWidth([view bounds])>=NSHeight([view bounds]) ? self:nil;
}

- (BOOL)drawSlider:(NSSliderCell *)cell frame:(NSRect)frame view:(NSView *)view
{
  CGFloat density=[[view window] backingScaleFactor];
  int width=(int)round(NSWidth(frame)),p=(int)round(density*4),q=4;
  if(width<21 || width>4090 || NSHeight(frame)<21 || density<1 || density>2 ||
      fabs((CGFloat)p/q-density)>.001)return NO;
  NSGraphicsContext *context=[NSGraphicsContext currentContext];
  NSRect raw=NSMakeRect(NSMinX(frame),NSMidY(frame)-10.5,width,21);
  NSRect allocation=alignedLayer(context,NSInsetRect(raw,-3,-3));
  int logicalWidth=width+6,w=(logicalWidth*p+q-1)/q,h=(27*p+q-1)/q;
  NSData *background=rgbLayerBacking(context,allocation,view,logicalWidth,27,w,h,density);
  double range=[cell maxValue]-[cell minValue];
  float fraction=range>0?(float)(([cell doubleValue]-[cell minValue])/range):0;
  int position=MAX(0,MIN(width-21,(int)floorf(fraction*(width-21)+.5f)));
  BOOL active=activeButtonWindow([view window]),held=[cell isHighlighted],enabled=[cell isEnabled];
  BOOL focused=enabled&&active&&[cell focusRingType]!=NSFocusRingTypeNone&&[[view window] firstResponder]==view;
  static NSCache *cache;
  if(!cache){cache=[NSCache new];[cache setCountLimit:80];}
  NSArray *key=@[@(width),@(position),@(p),@(enabled),@(held),@(active),@(focused),background];
  NSData *pixels=[cache objectForKey:key];
  if(!pixels){
    NSMutableData *rendered=[NSMutableData dataWithLength:w*h*3];
    if(!NXTTigerRasterSlider(width,position,enabled,held,active,focused,p,q,[background bytes],[rendered mutableBytes]))return NO;
    [cache setObject:rendered forKey:key cost:rendered.length];pixels=rendered;
  }
  [NSGraphicsContext saveGraphicsState];
  if([view superview])NSRectClip([view convertRect:[[view superview] visibleRect] fromView:[view superview]]);
  BOOL result=paintLayer(context,pixels,allocation,w,h,3,density);
  [NSGraphicsContext restoreGraphicsState];return result;
}

static int paneSize(NSTabView *view)
{
  return MIN(2,MAX(0,(int)[view controlSize]));
}

static BOOL paneStandardFont(NSTabView *view)
{
  static const CGFloat points[]={13,11,9};
  NSFont *font=[view font];
  return [view nxsUsesDefaultPaneFont] ||
    [font isEqual:[NSFont systemFontOfSize:points[paneSize(view)]]];
}

// Courier at its regular point size uses fixed pitch label metrics. Other
// application fonts retain their native advances and glyph fallback.
static int paneTextStyle(NSTabView *view)
{
  if(paneStandardFont(view))return paneSize(view);
  NSFont *font=[view font];
  if(fabs([font pointSize]-12)<.001&&[[[font familyName] lowercaseString] isEqual:@"courier"]&&
     !([[NSFontManager sharedFontManager] traitsOfFont:font]&(NSBoldFontMask|NSItalicFontMask)))
    return NXT_PANE_FIXED_TEXT;
  return -1;
}

static NSFont *paneFont(NSTabView *view)
{
  static const CGFloat points[]={13,11,9};
  CGFloat size=points[paneSize(view)];
  return paneStandardFont(view)?([NSFont fontWithName:@"GoRegular" size:size]?:[NSFont systemFontOfSize:size]):
    ([view font]?:[NSFont systemFontOfSize:size]);
}

static CGFloat paneTitleWidth(NSTabView *view,NSString *title)
{
  title=title?:@"";
  int style=paneTextStyle(view);
  if(style>=0){
    double fitted=NXTTigerPaneCaptionWidth(style,[title UTF8String]);
    if(fitted>=0)return fitted;
  }
  return [paneFont(view) widthOfString:title]+4;
}

static NSUInteger panePrefix(NSString *title,NSUInteger count)
{
  NSUInteger end=0;
  while(count--&&end<[title length])end=NSMaxRange([title rangeOfComposedCharacterSequenceAtIndex:end]);
  return end;
}

static NSString *paneShortTitle(NSTabView *view,NSString *title,CGFloat width)
{
  title=title?:@"";
  CGFloat full=paneTitleWidth(view,title);
  if(full<=floor(width))return title;
  NSUInteger end=panePrefix(title,4);
  if(end==[title length])return title;
  NSString *best=[[title substringToIndex:end] stringByAppendingString:@"..."];
  for(NSUInteger next=end;next<[title length];){
    next=NSMaxRange([title rangeOfComposedCharacterSequenceAtIndex:next]);
    NSString *shorter=[[title substringToIndex:next] stringByAppendingString:@"..."];
    if(paneTitleWidth(view,shorter)>floor(width))break;
    best=shorter;
  }
  if(paneTitleWidth(view,best)>=full)return title;
  // A measured whole title and a fallback prefix can have different
  // bearings. Check the shortening in a single font before replacing
  // the suffix. The ellipsis can take more room than the letters it hides.
  int style=paneTextStyle(view);
  if(style>=0&&NXTTigerPaneCaptionWidth(style,[best UTF8String])<0){
    NSFont *font=paneFont(view);
    if([font widthOfString:best]>=[font widthOfString:title])return title;
  }
  return best;
}

static NSMutableData *paneTabMeasures(NSTabView *view)
{
  NSArray *items=[view tabViewItems];
  NSMutableData *data=[NSMutableData dataWithLength:items.count*NXT_PANE_TAB_FIELDS*sizeof(int)];
  int *tabs=[data mutableBytes];NSUInteger i=0;
  for(NSTabViewItem *item in items){
    NSString *title=[item label]?:@"";
    int *record=tabs+i++*NXT_PANE_TAB_FIELDS;
    record[NXT_PANE_FULL]=ceil(paneTitleWidth(view,title));
    record[NXT_PANE_MINIMUM]=[view allowsTruncatedLabels]?ceil(paneTitleWidth(view,paneShortTitle(view,title,0))):record[NXT_PANE_FULL];
    record[NXT_PANE_CAPTION]=-1;
    record[NXT_PANE_ENABLED]=[item _isTabEnabled];
  }
  return data;
}

static NSRect paneRect(NSTabView *view,NXTTigerPaneRect frame)
{
  NSRect bounds=[view bounds];
  return NSMakeRect(NSMinX(bounds)+frame.x,NSMinY(bounds)+frame.y,frame.width,frame.height);
}

static NSMutableData *paneLayout(NSTabView *view,NSMutableData *measures)
{
  NSRect bounds=[view bounds];NSInteger count=[view numberOfTabViewItems];
  NSMutableData *frames=[NSMutableData dataWithLength:count*sizeof(NXTTigerPaneSlot)];
  NXTTigerPaneSlot *slots=[frames mutableBytes];
  if(!NXTTigerPaneLayout(round(NSWidth(bounds)),round(NSHeight(bounds)),[view tabViewType],paneSize(view),
      [view allowsTruncatedLabels],(int)count,[measures bytes],slots))return nil;
  for(NSInteger i=0;i<count;i++)
    [[view tabViewItemAtIndex:i] nxsSetPaneTabRect:paneRect(view,slots[i].hit)];
  return frames;
}

- (id)paneThemeForView:(NSTabView *)view
{
  // A custom tab-view subclass can own its appearance and item geometry.
  return [view isKindOfClass:[NSTabView class]] &&
    [view methodForSelector:@selector(drawRect:)]==[NSTabView instanceMethodForSelector:@selector(drawRect:)] &&
    [view methodForSelector:@selector(contentRect)]==[NSTabView instanceMethodForSelector:@selector(contentRect)]?self:nil;
}

- (BOOL)paneEnhancedUserInterfaceEnabled
{
  return [accessibility enhancedUserInterfaceEnabled];
}

- (NSRect)paneContentRectForView:(NSTabView *)view
{
  NSRect bounds=[view bounds];
  return paneRect(view,NXTTigerPaneContent(round(NSWidth(bounds)),round(NSHeight(bounds)),
      [view tabViewType],paneSize(view)));
}

- (NSSize)paneMinimumSizeForView:(NSTabView *)view
{
  int width,height;NSMutableData *measures=paneTabMeasures(view);
  NXTTigerPaneMinimumSize([view tabViewType],paneSize(view),(int)[view numberOfTabViewItems],
      [measures bytes],&width,&height);
  return NSMakeSize(width,height);
}

- (NSSize)paneLabelSizeForItem:(NSTabViewItem *)item truncated:(BOOL)truncated inView:(NSTabView *)view
{
  NSString *title=[item label]?:@"";
  if(truncated&&[view allowsTruncatedLabels]){
    NSData *frames=paneLayout(view,paneTabMeasures(view));
    NSUInteger index=[[view tabViewItems] indexOfObjectIdenticalTo:item];
    if(frames&&index!=NSNotFound){
      NXTTigerPaneRect label=((const NXTTigerPaneSlot *)[frames bytes])[index].label;
      BOOL vertical=[view tabViewType]==NSLeftTabsBezelBorder||[view tabViewType]==NSRightTabsBezelBorder;
      title=paneShortTitle(view,title,vertical?label.height:label.width);
    }
  }
  return NSMakeSize(paneTitleWidth(view,title),NXTTigerPaneLabelHeight(paneSize(view)));
}

- (NSArray *)paneHitRectsForView:(NSTabView *)view
{
  NSData *frames=paneLayout(view,paneTabMeasures(view));
  NSMutableArray *rects=[NSMutableArray array];
  if(!frames)return rects;
  const NXTTigerPaneSlot *slots=[frames bytes];
  for(NSInteger i=0;i<[view numberOfTabViewItems];i++)
    [rects addObject:[NSValue valueWithRect:paneRect(view,slots[i].hit)]];
  return rects;
}

static int panePaperColor(NSTabView *view)
{
  NSView *content=[[view window] contentView];
  NSRect frame=[view convertRect:[view bounds] toView:content],bounds=[content bounds];
  CGFloat top=[content isFlipped]?NSMinY(frame)-NSMinY(bounds):NSMaxY(bounds)-NSMaxY(frame);
  int phase=(int)floor(top+2);
  return -1-((phase%4+4)%4);
}

static int paneIndex(NSTabView *view,NSTabViewItem *item)
{
  NSUInteger index=item?[[view tabViewItems] indexOfObjectIdenticalTo:item]:NSNotFound;
  return index==NSNotFound?-1:(int)index;
}

static void paintPaneFallbackCaption(NSTabView *view,NSString *title,NSRect label,BOOL enabled)
{
  if(!title.length||NSIsEmptyRect(label))return;
  NSTabViewType type=[view tabViewType];
  BOOL vertical=type==NSLeftTabsBezelBorder||type==NSRightTabsBezelBorder;
  [NSGraphicsContext saveGraphicsState];
  NSRectClip(label);
  if(vertical){
    NSAffineTransform *transform=[NSAffineTransform transform];
    if(type==NSLeftTabsBezelBorder){
      [transform translateXBy:NSMinX(label) yBy:NSMaxY(label)];
      [transform rotateByDegrees:-90];
    }else{
      [transform translateXBy:NSMaxX(label) yBy:NSMinY(label)];
      [transform rotateByDegrees:90];
    }
    [transform concat];
    label=NSMakeRect(0,0,NSHeight(label),NSWidth(label));
  }
  NSFont *font=paneFont(view);
  NSDictionary *attributes=@{NSFontAttributeName:font,
    NSForegroundColorAttributeName:rgb(enabled?0:.5,enabled?0:.5,enabled?0:.5,1)};
  NSRect text=NSMakeRect(NSMinX(label)+2,
    NSMinY(label)+MAX(0,(NSHeight(label)-[font defaultLineHeightForFont])/2),
    MAX(0,NSWidth(label)-4),NSHeight(label));
  [title drawInRect:text withAttributes:attributes];
  [NSGraphicsContext restoreGraphicsState];
}

/* A ticking transparent descendant can expose just part of a stock tab
 * pane. Outside the damage the backing store still holds the pane and
 * its children, not fresh parent paper. Reuse only unexposed samples of
 * the preceding parent draw. The renderer still keys every visible byte. */
static NSRect paneDamage(NSTabView *view,NSRect allocation)
{
  const NSRect *rects=NULL;NSInteger count=0;
  [view getRectsBeingDrawn:&rects count:&count];
  if(count!=1||!rects||NSIsEmptyRect(*rects))return allocation;
  /* Stock tabs draw a focus halo outside their bounds and opt out of
   * default clipping. Keep the halo on full draws. Bound interior damage
   * explicitly so a field redraw cannot paint over its sibling controls. */
  NSRect bounds=[view bounds];
  CGFloat left=NSMinX(*rects)<=NSMinX(bounds)?NSMinX(allocation):NSMinX(*rects);
  CGFloat right=NSMaxX(*rects)>=NSMaxX(bounds)?NSMaxX(allocation):NSMaxX(*rects);
  CGFloat bottom=NSMinY(*rects)<=NSMinY(bounds)?NSMinY(allocation):NSMinY(*rects);
  CGFloat top=NSMaxY(*rects)>=NSMaxY(bounds)?NSMaxY(allocation):NSMaxY(*rects);
  return NSIntersectionRect(allocation,NSMakeRect(left,bottom,right-left,top-bottom));
}

static NSData *paneBacking(NSGraphicsContext *context,NSTabView *view,NSRect allocation,
                           int width,int height,int w,int h,int ticks,CGFloat density,NSRect damage)
{
  NSMutableData *current=rgbLayerBacking(context,allocation,view,width,height,w,h,density);
  if(![context isDrawingToScreen]||!current||![view window])return current;
  static NSCache *paperCache;
  if(!paperCache){paperCache=[NSCache new];[paperCache setTotalCostLimit:6*1024*1024];}
  /* Bind only an identity token to the tab view. A cache entry may
   * outlive the window, and equality tests must never message it. */
  static char paneIdentity;
  id token=objc_getAssociatedObject(view,&paneIdentity);
  if(!token){
    token=[[[NSObject alloc] init] autorelease];
    objc_setAssociatedObject(view,&paneIdentity,token,OBJC_ASSOCIATION_RETAIN_NONATOMIC);
  }
  NSArray *identity=@[token,[NSValue valueWithRect:[view convertRect:allocation toView:nil]],
      @(width),@(height),@(ticks),@([view isFlipped])];
  NSData *prior=[paperCache objectForKey:identity];
  if(prior&&prior.length==current.length&&!NSEqualRects(damage,allocation)){
    CGFloat top=[view isFlipped]?NSMinY(damage)-NSMinY(allocation):NSMaxY(allocation)-NSMaxY(damage);
    CGFloat left=NSMinX(damage)-NSMinX(allocation);
    int x0=MAX(0,MIN(width,(int)ceil(left-.5))),x1=MAX(x0,MIN(width,(int)ceil(left+NSWidth(damage)-.5)));
    int y0=MAX(0,MIN(height,(int)ceil(top-.5))),y1=MAX(y0,MIN(height,(int)ceil(top+NSHeight(damage)-.5)));
    const uint8_t *back=[prior bytes];uint8_t *live=[current mutableBytes];
    size_t stride=3*(size_t)width;
    for(int y=0;y<height;y++){
      size_t start=y*stride;
      if(y<y0||y>=y1)memcpy(live+start,back+start,stride);
      else{
        memcpy(live+start,back+start,3*x0);
        memcpy(live+start+3*x1,back+start+3*x1,stride-3*x1);
      }
    }
    if([current isEqualToData:prior])return prior;
  }
  [paperCache setObject:current forKey:identity cost:current.length];
  return current;
}

- (BOOL)drawPane:(NSTabView *)view
{
  CGFloat density=[[view window] backingScaleFactor];
  if(!isfinite(density)||density<1||density>2)return NO;
  int p=(int)round(density*4),q=4;
  if(fabs((CGFloat)p/q-density)>.001)return NO;
  NSRect bounds=[view bounds];
  int width=(int)round(NSWidth(bounds)),height=(int)round(NSHeight(bounds));
  if(width<1||height<1||width>4096||height>4096)return NO;
  NSInteger count=[view numberOfTabViewItems];NSTabViewType type=[view tabViewType];
  if(count>2048)return NO;
  NSMutableData *measures=paneTabMeasures(view),*frames=paneLayout(view,measures);
  if(!frames)return NO;
  int *tabs=[measures mutableBytes];const NXTTigerPaneSlot *slots=[frames bytes];
  int captionStyle=paneTextStyle(view);
  int size=paneSize(view);
  BOOL hasTabs=type<=NSRightTabsBezelBorder,vertical=type==NSLeftTabsBezelBorder||type==NSRightTabsBezelBorder;
  NSMutableArray *titles=[NSMutableArray arrayWithCapacity:count],*toolTips=[NSMutableArray array];
  for(NSInteger i=0;i<count;i++){
    NSString *full=[[view tabViewItemAtIndex:i] label]?:@"",*title=full;
    if(hasTabs&&[view allowsTruncatedLabels]){
      title=paneShortTitle(view,title,vertical?slots[i].label.height:slots[i].label.width);
      NSRect titleRect=NSIntersectionRect(paneRect(view,slots[i].label),bounds);
      if(![full isEqualToString:title]&&!NSIsEmptyRect(titleRect))
        [toolTips addObject:@[[NSValue valueWithRect:titleRect],[[full copy] autorelease]]];
    }
    tabs[i*NXT_PANE_TAB_FIELDS+NXT_PANE_CAPTION]=NXTTigerPaneCaptionIndex(captionStyle,[title UTF8String]);
    [titles addObject:title];
  }
  [view nxsUpdatePaneToolTips:toolTips];
  int tint=[view controlTint],focusTint=[NSColor currentControlTint];
  BOOL activeControl=activeButtonWindow([view window]);
  int selected=paneIndex(view,[view selectedTabViewItem]),pressed=paneIndex(view,[view nxsPressedPaneItem]);
  int focused=[view nxsPaneHasKeyboardFocus]&&[view focusRingType]!=NSFocusRingTypeNone?
    paneIndex(view,[view nxsFocusedPaneItem]):-1;
  NSColor *paper=[[view selectedTabViewItem] color]?:[NSColor controlColor];
  int color=panePaperColor(view);
  int committedFrom=focused>=0?paneIndex(view,[view nxsPaneCommittedFrom]):-1;
  if(type==NSNoTabsLineBorder&&![paper isEqual:[NSColor controlColor]]){
    NSColor *rgbPaper=[paper colorUsingColorSpaceName:NSDeviceRGBColorSpace];
    if(!rgbPaper||[rgbPaper alphaComponent]!=1){
      [NSGraphicsContext saveGraphicsState];
      if(type==NSNoTabsLineBorder||[view drawsBackground]){[paper set];NSRectFill(bounds);}
      if(type==NSNoTabsLineBorder){[[NSColor blackColor] set];NSFrameRect(bounds);}
      [NSGraphicsContext restoreGraphicsState];return YES;
    }
    color=((int)round([rgbPaper redComponent]*255)<<16)|((int)round([rgbPaper greenComponent]*255)<<8)|
      (int)round([rgbPaper blueComponent]*255);
  }
  int padding=3,logicalWidth=width+2*padding,logicalHeight=height+2*padding;
  int w=(logicalWidth*p+q-1)/q,h=(logicalHeight*p+q-1)/q;
  if((size_t)w*h>8*1024*1024)return NO;
  NSGraphicsContext *context=[NSGraphicsContext currentContext];
  NSRect allocation=alignedLayer(context,NSInsetRect(bounds,-padding,-padding));
  NSRect damage=paneDamage(view,allocation);
  if(NSIsEmptyRect(damage))return YES;
  NSData *back=paneBacking(context,view,allocation,logicalWidth,logicalHeight,w,h,p,density,damage);
  NSData *windowPaper=nil;
  if(([[view window] styleMask]&NSTexturedBackgroundWindowMask)&&
      ((type==NSNoTabsLineBorder&&color<0)||(type==NSNoTabsNoBorder&&[view drawsBackground]))){
    // The material is a logical input, independent of the device phase
    // of the outer focus margin. Sample the actual window brush at 1:1.
    // Keep window coordinates so adjacent views share its pattern origin.
    NSView *content=[[view window] contentView];
    NSRect brush=[view convertRect:[content bounds] fromView:content];
    brush=NSOffsetRect(brush,-NSMinX(bounds)+padding,-NSMinY(bounds)+padding);
    NSRect sample=NSMakeRect(0,0,logicalWidth,logicalHeight);
    NSImage *surface=[[[NSImage alloc] initWithSize:sample.size] autorelease];
    [surface lockFocus];
    if([view isFlipped]){
      NSAffineTransform *orientation=[NSAffineTransform transform];
      [orientation translateXBy:0 yBy:logicalHeight];
      [orientation scaleXBy:1 yBy:-1];
      [orientation concat];
    }
    [[[view window] backgroundColor] drawSwatchInRect:brush];
    windowPaper=rgbLayerBacking([NSGraphicsContext currentContext],sample,view,
                                logicalWidth,logicalHeight,logicalWidth,logicalHeight,1);
    [surface unlockFocus];
  }
  static NSCache *cache;
  if(!cache){cache=[NSCache new];[cache setTotalCostLimit:12*1024*1024];}
  NSArray *layout=@[@(type),@(size),@(tint),@(focusTint),@(activeControl),@([view allowsTruncatedLabels]),
    @([view drawsBackground]),@(color),@(width),@(height),@(p),[NSData dataWithData:measures],back,windowPaper?:[NSNull null]];
  NSArray *key=@[layout,@(selected),@(pressed),@(focused),@(committedFrom)];
  NSData *pixels=[cache objectForKey:key];
  if(!pixels){
    NSMutableData *rendered=[NSMutableData dataWithLength:(NSUInteger)w*h*3];
    // A layout holds just the lookup key. NSCache owns the pixels and
    // can evict any layer. A miss falls through to the normal full draw.
    NSArray *earlier=[cache objectForKey:layout];
    NSData *prior=earlier?[cache objectForKey:earlier]:nil;
    if(!NXTTigerRasterPane(width,height,type,size,tint,focusTint,activeControl,[view allowsTruncatedLabels],[view drawsBackground],
         color,padding,selected,pressed,focused,(int)count,tabs,committedFrom,[windowPaper bytes],p,q,[back bytes],[prior bytes],[rendered mutableBytes]))return NO;
    [cache setObject:rendered forKey:key cost:rendered.length+back.length+windowPaper.length];
    if(type==NSTopTabsBezelBorder)[cache setObject:key forKey:layout cost:back.length];
    pixels=rendered;
  }
  [NSGraphicsContext saveGraphicsState];
  if([view superview])NSRectClip([view convertRect:[[view superview] visibleRect] fromView:[view superview]]);
  if(!NSEqualRects(damage,allocation))NSRectClip(damage);
  BOOL result=paintLayer(context,pixels,allocation,w,h,3,density);
  if(result&&hasTabs){
    [NSGraphicsContext saveGraphicsState];NSRectClip(bounds);
    for(NSInteger i=0;i<count;i++){
      if(tabs[i*NXT_PANE_TAB_FIELDS+NXT_PANE_CAPTION]>=0)continue;
      paintPaneFallbackCaption(view,titles[i],paneRect(view,slots[i].label),tabs[i*NXT_PANE_TAB_FIELDS+NXT_PANE_ENABLED]);
    }
    [NSGraphicsContext restoreGraphicsState];
  }
  [NSGraphicsContext restoreGraphicsState];
  if(result&&getenv("NEXTSPACE_TIGER_CONTROL_TRACE")){
    NSRect base=[view convertRect:bounds toView:nil];
    fprintf(stderr,"NXT_TIGER pane allocation %d %d %d %d %d %d %d %d %.2f base %.3f %.3f\n",
      width,height,type,size,tint,selected,pressed,focused,density,NSMinX(base),NSMinY(base));
  }
  return result;
}

- (id)segmentThemeForCell:(NSSegmentedCell *)cell
{
  if(![cell isKindOfClass:[NSSegmentedCell class]]||[cell controlSize]!=NSRegularControlSize)return nil;
  NSSegmentStyle style=[cell segmentStyle];
  return style==NSSegmentStyleAutomatic||style==NSSegmentStyleRounded?self:nil;
}

- (BOOL)drawSegments:(NSSegmentedCell *)cell frame:(NSRect)frame view:(NSView *)view frames:(NSArray *)frames
{
  CGFloat density=[[view window] backingScaleFactor];
  NSUInteger count=frames.count;
  if(!count||count>2048||density<1||density>2)return NO;
  int p=(int)round(density*4),q=4;
  if(fabs((CGFloat)p/q-density)>.001)return NO;
  NXTTigerSegment *segments=calloc(count,sizeof(*segments));
  if(!segments)return NO;
  int width=0;
  for(NSUInteger i=0;i<count;i++){
    NSRect rect=[frames[i] rectValue];
    segments[i].width=round(NSWidth(rect));width+=segments[i].width;
    if([cell isSelectedForSegment:i])segments[i].flags|=NXT_SEGMENT_SELECTED;
    if([cell nxsHighlightedSegment]==(NSInteger)i)segments[i].flags|=NXT_SEGMENT_HELD;
    if(![cell isEnabled]||![cell isEnabledForSegment:i])segments[i].flags|=NXT_SEGMENT_DISABLED;
    if(![cell imageForSegment:i]&&![cell menuForSegment:i])
      segments[i].caption=NXTTigerSegmentCaptionForTitle([[cell labelForSegment:i] UTF8String]);
  }
  if(width>4090||NSHeight(frame)<20){free(segments);return NO;}
  int logicalWidth=width+6,w=(logicalWidth*p+q-1)/q,h=(30*p+q-1)/q;
  NSGraphicsContext *context=[NSGraphicsContext currentContext];
  NSRect raw=NSMakeRect(NSMinX(frame),NSMidY(frame)-12,width,24);
  NSRect allocation=alignedLayer(context,NSInsetRect(raw,-3,-3));
  NSData *background=rgbLayerBacking(context,allocation,view,logicalWidth,30,w,h,density);
  BOOL active=activeButtonWindow([view window]);
  int focus=active&&[cell isEnabled]&&[[view window] firstResponder]==view&&
    [cell focusRingType]!=NSFocusRingTypeNone?(int)[cell nxsKeySegment]:-1;
  static NSCache *cache;
  if(!cache){cache=[NSCache new];[cache setTotalCostLimit:8*1024*1024];}
  NSData *model=[NSData dataWithBytes:segments length:count*sizeof(*segments)];
  NSArray *key=@[model,@(active),@(focus),@(p),background];
  NSData *pixels=[cache objectForKey:key];
  if(!pixels){
    NSMutableData *rendered=[NSMutableData dataWithLength:w*h*3];
    if(!NXTTigerRasterSegments(segments,count,active,focus,p,q,[background bytes],[rendered mutableBytes])){
      free(segments);return NO;
    }
    [cache setObject:rendered forKey:key cost:rendered.length];pixels=rendered;
  }
  [NSGraphicsContext saveGraphicsState];
  if([view superview])NSRectClip([view convertRect:[[view superview] visibleRect] fromView:[view superview]]);
  BOOL result=paintLayer(context,pixels,allocation,w,h,3,density);
  if(result)for(NSUInteger i=0;i<count;i++){
    NSRect rect=[frames[i] rectValue];rect.origin.y=NSMinY(raw);rect.size.height=24;
    NSImage *image=[cell imageForSegment:i];NSString *title=[cell labelForSegment:i];
    if(segments[i].caption)continue;
    BOOL enabled=!(segments[i].flags&NXT_SEGMENT_DISABLED);
    [NSGraphicsContext saveGraphicsState];NSRectClip(rect);
    if(image){
      NSSize size=[image size];NSRect dest=NSMakeRect(NSMidX(rect)-size.width/2,NSMidY(rect)-size.height/2,size.width,size.height);
      [image drawInRect:dest fromRect:NSZeroRect operation:NSCompositeSourceOver fraction:enabled?1:.5 respectFlipped:YES hints:nil];
    }else if(title.length){
      NSFont *font=[NSFont fontWithName:@"GoRegular" size:13]?:[cell font]?:[NSFont systemFontOfSize:13];
      NSDictionary *attrs=@{NSFontAttributeName:font,NSForegroundColorAttributeName:rgb(enabled?0:.5,enabled?0:.5,enabled?0:.5,1)};
      NSAttributedString *text=[[[NSAttributedString alloc] initWithString:title attributes:attrs] autorelease];
      NSSize size=[text size];[text drawInRect:NSMakeRect(NSMidX(rect)-size.width/2,NSMidY(rect)-size.height/2,size.width,size.height)];
    }
    if([cell menuForSegment:i]){
      NSBezierPath *arrow=[NSBezierPath bezierPath];CGFloat ax=NSMaxX(rect)-8,ay=NSMidY(rect);
      [arrow moveToPoint:NSMakePoint(ax-3,ay-1.5)];[arrow lineToPoint:NSMakePoint(ax+3,ay-1.5)];
      [arrow lineToPoint:NSMakePoint(ax,ay+([view isFlipped]?2:-2))];[arrow closePath];
      [rgb(enabled?0:.5,enabled?0:.5,enabled?0:.5,1) setFill];[arrow fill];
    }
    [NSGraphicsContext restoreGraphicsState];
  }
  [NSGraphicsContext restoreGraphicsState];free(segments);return result;
}

- (BOOL)supportsButton:(NSCell *)cell style:(NSInteger)style
{
  if (![cell isKindOfClass:[NSButtonCell class]] || ![cell isBordered] ||
      [cell isKindOfClass:[NSPopUpButtonCell class]]) return NO;
  NSButtonCell *button = (NSButtonCell *)cell;
  // Custom button layouts keep their own drawing and hit geometry.
  if ([button methodForSelector:@selector(drawBezelWithFrame:inView:)] !=
      [NSButtonCell instanceMethodForSelector:@selector(drawBezelWithFrame:inView:)] ||
      [button methodForSelector:@selector(drawInteriorWithFrame:inView:)] !=
      [NSButtonCell instanceMethodForSelector:@selector(drawInteriorWithFrame:inView:)]) return NO;
  if ([button isTransparent] || [button showsBorderOnlyWhileMouseInside] ||
      [button imagePosition] == NSImageOnly) return NO;
  NSInteger highlights = [button highlightsBy];
  NSInteger showsState = [button showsStateBy];
  // Older Gorm archives represent plain push buttons with the legacy
  // contents mask even when no alternate title or image was supplied.
  BOOL legacyPush = showsState == NSContentsCellMask &&
    highlights == (NSPushInCellMask | NSContentsCellMask) &&
    ![[button alternateTitle] length] && ![button alternateImage];
  if (showsState != NSNoCellMask && !legacyPush) return NO;
  return (style == 0 || style == NSRoundedBezelStyle || style == NSRegularSquareBezelStyle) &&
         (highlights == (NSPushInCellMask | NSChangeGrayCellMask) ||
          highlights == NSChangeBackgroundCellMask || legacyPush);
}

- (NSAttributedString *)buttonTitle:(NSAttributedString *)title cell:(NSButtonCell *)cell
{
  if (![title length]) return title;
  NSMutableAttributedString *result = [[title mutableCopy] autorelease];
  NSRange range = NSMakeRange(0,[result length]);
  NSFont *font = [cell font];
  NSFont *systemFont = [NSFont systemFontOfSize:[NSFont systemFontSize]];
  NSFont *controlFont = [NSFont controlContentFontOfSize:0];
  // AppKit lays out image-and-title cells using their supplied font
  // before the title drawing hook runs. Preserve that allocation.
  if (!suppliedButtonImage(cell) &&
      (([[font fontName] isEqual:[systemFont fontName]] &&
        fabs([font pointSize]-[systemFont pointSize])<.01) ||
       ([[font fontName] isEqual:[controlFont fontName]] &&
        fabs([font pointSize]-[controlFont pointSize])<.01))) {
    BOOL small = smallButton(cell);
    NSFont *replacement = small ? smallCaptionFont : regularCaptionFont;
    NSCharacterSet *unsupported = small ? smallUnsupportedCharacters : regularUnsupportedCharacters;
    if (replacement && unsupported &&
        [[result string] rangeOfCharacterFromSet:unsupported].location == NSNotFound) {
      [result addAttribute:NSFontAttributeName value:replacement range:range];
      // The medium face has a slightly heavier fill at this point size.
      // Keep the stock regular caption dark without overriding custom colors.
      if (!small && [cell isEnabled]) {
        NSRange colorRange;
        NSColor *color = [result attribute:NSForegroundColorAttributeName atIndex:0
                              effectiveRange:&colorRange];
        NSColor *deviceColor = [color colorUsingColorSpaceName:NSDeviceRGBColorSpace];
        if (NSEqualRanges(colorRange,range) &&
            (!color || (deviceColor && [deviceColor alphaComponent]>.99 &&
                         [deviceColor redComponent]<.01 && [deviceColor greenComponent]<.01 &&
                         [deviceColor blueComponent]<.01)))
          [result addAttribute:NSForegroundColorAttributeName value:rgb(0,0,0,.85) range:range];
      }
    }
  }
  if (![cell isEnabled]) [result addAttribute:NSForegroundColorAttributeName
    value:rgb(.50,.50,.50,1) range:range];
  if (fittedCaptionCell==cell) [result addAttribute:NSForegroundColorAttributeName
    value:[NSColor clearColor] range:range];
  return result;
}

- (NSSize)buttonSize:(NSButtonCell *)cell content:(NSSize)content
{
  NXTTigerButtonMetrics metrics = NXTTigerPushButtonMetrics(smallButton(cell));
  if ([cell imagePosition] == NSNoImage || returnImage(cell)) {
    content = [[self buttonTitle:[cell attributedTitle] cell:cell] size];
  }
  if (usesFittedCaption(cell)) content.width=42;
  return NSMakeSize(ceil(content.width)+2*metrics.horizontalInset,
                    MAX(metrics.height,ceil(content.height)+6));
}

- (NSRect)buttonContentRect:(NSButtonCell *)cell bounds:(NSRect)bounds
{
  NXTTigerButtonMetrics metrics = NXTTigerPushButtonMetrics(smallButton(cell));
  CGFloat width = [[self buttonTitle:[cell attributedTitle] cell:cell] size].width;
  BOOL suppliedImage = suppliedButtonImage(cell);
  if (suppliedImage) width += [cell image].size.width+12;
  // Explicitly constrained buttons still need enough space for their content.
  CGFloat inset = MIN(metrics.horizontalInset, MAX(5, (NSWidth(bounds)-width)/2-3));
  inset = MIN(inset, NSWidth(bounds)/2);
  NSRect content = NSInsetRect(bounds,inset,0);
  // AppKit centers the caption above the cell midpoint, with room below
  // the face for its contact shadow. Shift content in view coordinates.
  CGFloat lift = MIN(suppliedImage || smallButton(cell) ? 1 : 2,NSHeight(bounds)*.12);
  CGFloat opticalCenter = smallButton(cell) && !suppliedImage ? -.25 : 0;
  return NSOffsetRect(content,opticalCenter,[[cell controlView] isFlipped] ? -lift : lift);
}

- (NSRect)buttonHitRect:(NSButtonCell *)cell bounds:(NSRect)bounds flipped:(BOOL)flipped
{
  NXTTigerRect rect = NXTTigerPushButtonHitRect((NXTTigerRect){bounds.origin.x,bounds.origin.y,
               bounds.size.width,bounds.size.height});
  return fromTigerRect(rect,bounds,flipped);
}

- (void)pulse:(NSTimer *)timer
{
  for (NSView *view in [defaultViews allObjects]) {
    NSWindow *window = [view window];
    BOOL embedded = embeddedWindow(window);
    NSButtonCell *cell = [(NSButton *)view cell];
    NSButtonCell *defaultCell = [window defaultButtonCell];
    if (!window || (![window isVisible] && !embedded)) {
      [defaultViews removeObject:view];
    } else if (defaultCell != cell && (defaultCell || ![[cell keyEquivalent] isEqualToString:@"\r"])) {
      // The window can transfer its default role while the focused cell's
      // Return equivalent is temporarily disabled. Retire the old pulse
      // only after scheduling its ordinary (possibly focused) face.
      [defaultViews removeObject:view];
      [view setNeedsDisplay:YES];
    } else if (activeButtonWindow(window) &&
               (!trackingButton || [trackingButton window]!=window || trackingButton==view)) {
      [view setNeedsDisplay:YES];
    }
  }
  if (![defaultViews count]) {
    [timer invalidate];
    pulseTimer = nil;
  }
}

- (void)drawButton:(NSRect)frame in:(NSCell *)cell view:(NSView *)view
             style:(int)style state:(GSThemeControlState)state
{
  fittedCaptionCell=nil;
  NSWindow *window = [view window];
  BOOL enabled = [cell isEnabled];
  BOOL focused = enabled && activeButtonWindow(window) && (state == GSThemeFirstResponderState ||
      state == GSThemeHighlightedFirstResponderState || state == GSThemeSelectedFirstResponderState);
  BOOL held = enabled && [cell isHighlighted];
  NSButtonCell *defaultCell = [window defaultButtonCell];
  BOOL defaultRole = enabled && (defaultCell == cell ||
    (!defaultCell && [[(NSButtonCell *)cell keyEquivalent] isEqualToString:@"\r"]));
  BOOL isDefault = defaultRole && activeButtonWindow(window) &&
    (!trackingButton || [trackingButton window]!=window || trackingButton==view);
  if (NSIsEmptyRect(frame)) return;

  if (defaultRole && [view isKindOfClass:[NSButton class]]) {
    [defaultViews addObject:view];
    if (!pulseTimer) {
      pulseTimer = [NSTimer scheduledTimerWithTimeInterval:1.0/30 target:self
        selector:@selector(pulse:) userInfo:nil repeats:YES];
      [[NSRunLoop currentRunLoop] addTimer:pulseTimer forMode:NSModalPanelRunLoopMode];
    }
  }

  // Pointer-down selects the accent palette. The heartbeat stops while held.
  CGFloat tint = held ? 0 : .5+.5*sin([NSDate timeIntervalSinceReferenceDate]*4.0);
  NSButtonCell *button=(NSButtonCell *)cell;
  const NXTTigerRoundedModel *rounded=!suppliedButtonImage(button)&&plainRegularCaption(button)?
    NXTTigerRoundedForTitle([[button title] UTF8String]):NULL;
  if(rounded) {
    const char *name=!enabled?"disabled":focused?
      (held?"focused-held":isDefault?"focused-pulse":"focused-paused"):
      (held?"held":isDefault?"pulse":"paused");
    const NXTTigerRoundedVariant *variant=NXTTigerRoundedVariantNamed(rounded,name);
    int phase=(int)lround(tint*47);
    if(variant&&drawFittedRounded(rounded,variant,frame,view,phase,47)) {
      if(getenv("NEXTSPACE_TIGER_CONTROL_TRACE"))fprintf(stderr,"NXT_TIGER rounded %s %s %d/47\n",rounded->title,name,phase);
      fittedCaptionCell=button;
      return;
    }
  }
  if (getenv("NEXTSPACE_TIGER_CONTROL_TRACE") && usesFittedCaption(button))
    fprintf(stderr,"NXT_TIGER button draw %s %s\n",[NSStringFromClass([view class]) UTF8String],
        [[button title] UTF8String]);
  if (!isDefault && !(focused&&held) && usesFittedCaption(button) &&
      drawFittedCancel(frame,view,held,!enabled,focused)) {
    if (getenv("NEXTSPACE_TIGER_CONTROL_TRACE"))
      fprintf(stderr,"NXT_TIGER fitted Cancel held=%d\n",held);
    fittedCaptionCell=button;
    return;
  }
  if (getenv("NEXTSPACE_TIGER_CONTROL_TRACE") && usesFittedCaption(button))
    fprintf(stderr,"NXT_TIGER generic Cancel held=%d focused=%d default=%d\n",held,focused,isDefault);
  drawRasterButton(frame,view,smallButton(cell),enabled,isDefault || held,focused,tint);
}
@end
