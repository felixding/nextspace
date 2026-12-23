/* Tiger push-button drawing and session theme state. GPL-2.0-or-later. */
#import <AppKit/AppKit.h>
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
#import "Fitted/FieldRenderer.h"
#import "Fitted/AreaRenderer.h"
#import "Fitted/ScrollerRenderer.h"
#import "Fitted/MenuSurface.h"
#import "Fitted/CheckboxFocus.h"
#import "Fitted/CaptionLayer.h"
#import "Fitted/RoundedLayer.h"
#import "NXTTigerAccessibility.h"
#include <math.h>
#include <string.h>

@interface NSTextView (NXTTigerFieldCaret)
- (NSInteger)nxsTigerCaretXInField:(NSView *)field;
- (NSRect)nxsTigerCaretRectInTextArea:(NSView *)area;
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
- (BOOL)supportsPopup:(NSCell *)cell;
- (id)fieldThemeForCell:(NSTextFieldCell *)cell;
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
  if ([view isKindOfClass:[NSButton class]]) {
    NSButtonCell *cell = [(NSButton *)view cell];
    if ([theme supportsButton:cell style:[cell bezelStyle]] || [theme supportsCheckbox:cell] || [theme supportsPopup:cell]) {
      [view setNeedsDisplay:YES];
      if ([view respondsToSelector:@selector(invalidateIntrinsicContentSize)])
        [view performSelector:@selector(invalidateIntrinsicContentSize)];
    }
  }
  if ([view isKindOfClass:[NSMatrix class]]) {
    for (NSCell *cell in [(NSMatrix *)view cells])
      if ([theme supportsCheckbox:cell]) { [view setNeedsDisplay:YES]; break; }
  }
  if([view isKindOfClass:[NSSlider class]]||[view isKindOfClass:[NSSegmentedControl class]]||
     ([view isKindOfClass:[NSTextField class]]&&[theme fieldThemeForCell:[(NSTextField *)view cell]])){
    [view setNeedsDisplay:YES];
    if([view superview])[[view superview] setNeedsDisplayInRect:
      [view convertRect:NSInsetRect([view bounds],-4,-4) toView:[view superview]]];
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
  for(int i=0;i<width*height;i++) {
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
  neutralRows(context,indicator,density,NSMinX(indicator)-5,NAN,gray,background,18,18);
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
  if(exterior) neutralRows(context,allocation,density,NSMinX(indicator)-5,NAN,gray,outside,24,24);
  NSData *substrate=[NSData dataWithBytes:exterior?outside:background length:exterior?sizeof(outside):sizeof(background)];
  NSArray *key=@[@(state),@([cell isHighlighted]),@([cell isEnabled]),@(focused),@(p),@(radio),@(active),substrate];
  NSData *pixels=[switchRasters objectForKey:key];
  if(!pixels) {
    NSMutableData *rendered=[NSMutableData dataWithLength:side*side*3];
    BOOL ok;
    if (radio) ok=exterior?NXTTigerRasterRadioFocus(state,p,q,outside,[rendered mutableBytes]):
      NXTTigerRasterRadio(state,[cell isHighlighted],[cell isEnabled],focused,active,p,q,background,side,side,[rendered mutableBytes]);
    else ok=exterior?NXTTigerRasterCheckboxFocus(state,p,q,outside,[rendered mutableBytes]):
      NXTTigerRasterCheckbox(state,[cell isHighlighted],[cell isEnabled],focused,p,q,background,side,side,[rendered mutableBytes]);
    if(!ok)return NO;
    [switchRasters setObject:rendered forKey:key cost:rendered.length];pixels=rendered;
    if([cell isEnabled] && ![cell isHighlighted] && !focused && !radio) {
      NSArray *heldKey=@[@(state),@YES,@YES,@NO,@(p),@NO,@(active),substrate];
      if(![switchRasters objectForKey:heldKey]) {
        NSMutableData *heldPixels=[NSMutableData dataWithLength:side*side*3];
        if(NXTTigerRasterCheckbox(state,YES,YES,NO,p,q,background,side,side,[heldPixels mutableBytes]))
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
  BOOL drawn=paintLayer(context,pixels,allocation,side,side,3,density);
  [NSGraphicsContext restoreGraphicsState];
  if(!drawn)return NO;
  if ([cell imagePosition]!=NSImageOnly && NSWidth(frame)>20) {
    NSRect caption=NSMakeRect(NSMinX(frame)+20,NSMinY(frame),NSWidth(frame)-20,NSHeight(frame));
    NSAttributedString *title=[self checkboxTitle:cell];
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
  NSMenuItem *item=[popup selectedItem];
  NSImage *image=[item image];
  return ![popup pullsDown] && (!image || image==[popup _currentArrowImage]) && ![item attributedTitle];
}

- (id)popupThemeForCell:(NSCell *)cell
{
  return [self supportsPopup:cell]?self:nil;
}

- (CGFloat)popupMenuTitleWidth:(NSMenuItem *)item
{
  NSFont *font=[NSFont fontWithName:@"GoRegular" size:14]?:[NSFont menuFontOfSize:14];
  CGFloat width=[font widthOfString:[item title]?:@""];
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
static NSMutableData *rgbLayerBacking(NSGraphicsContext *context,NSRect allocation,NSView *view,
                                     int logicalWidth,int logicalHeight,int w,int h,CGFloat density)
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
      memcpy(back+3*((size_t)y*logicalWidth+x),source+4*((size_t)py*bw+px),3);
    }
  }else{
    NSColor *paper=[[[view window] backgroundColor] colorUsingColorSpaceName:NSDeviceRGBColorSpace];
    uint8_t color[3]={236,236,236};
    if(paper){color[0]=lround([paper redComponent]*255);color[1]=lround([paper greenComponent]*255);color[2]=lround([paper blueComponent]*255);}
    for(int i=0;i<logicalWidth*logicalHeight;i++)memcpy(back+3*i,color,3);
  }
  return background;
}

- (id)fieldThemeForCell:(NSTextFieldCell *)cell
{
  if([cell class]!=[NSTextFieldCell class]||![cell isBezeled]||![cell drawsBackground]||
     [cell bezelStyle]!=NSTextFieldSquareBezel||[cell controlSize]!=NSRegularControlSize)return nil;
  NSColor *color=[[cell backgroundColor] colorUsingColorSpaceName:NSDeviceRGBColorSpace];
  if(!color||[color alphaComponent]!=1||[color redComponent]<.99||[color greenComponent]<.99||[color blueComponent]<.99)return nil;
  NSView *view=[cell controlView];
  return !view||[view isKindOfClass:[NSTextField class]]?self:nil;
}

- (BOOL)drawField:(NSTextFieldCell *)cell frame:(NSRect)frame view:(NSView *)view
{
  CGFloat density=[[view window] backingScaleFactor];
  int width=(int)round(NSWidth(frame)),p=(int)round(density*4),q=4;
  if(width<12||width>4090||NSHeight(frame)<21||NSHeight(frame)>26||density<1||density>2||
     fabs((CGFloat)p/q-density)>.001)return NO;
  NSRect face=NSMakeRect(NSMinX(frame),NSMidY(frame)-11,width,22);
  NSGraphicsContext *context=[NSGraphicsContext currentContext];
  NSRect allocation=alignedLayer(context,NSInsetRect(face,-3,-3));
  int logicalWidth=width+6,w=(logicalWidth*p+q-1)/q,h=(28*p+q-1)/q;
  NSData *background=rgbLayerBacking(context,allocation,view,logicalWidth,28,w,h,density);
  BOOL enabled=[cell isEnabled],editable=[cell isEditable];
  NSTextView *editor=(NSTextView *)[(NSTextField *)view currentEditor];
  BOOL editing=enabled&&editable&&activeButtonWindow([view window])&&editor!=nil;
  BOOL focused=editing&&[cell focusRingType]!=NSFocusRingTypeNone;
  NSInteger caret=editing&&[editor respondsToSelector:@selector(nxsTigerCaretXInField:)]?
    [editor nxsTigerCaretXInField:view]:-1;
  static NSCache *cache;
  if(!cache){cache=[NSCache new];[cache setTotalCostLimit:8*1024*1024];}
  NSArray *key=@[@(width),@(p),@(enabled),@(editable),@(focused),@(caret),background];
  NSData *pixels=[cache objectForKey:key];
  if(!pixels){
    NSMutableData *rendered=[NSMutableData dataWithLength:w*h*3];
    if(!NXTTigerRasterField(width,enabled,editable,focused,(int)caret,p,q,[background bytes],[rendered mutableBytes]))return NO;
    [cache setObject:rendered forKey:key cost:rendered.length];pixels=rendered;
  }
  [NSGraphicsContext saveGraphicsState];
  if([view superview])NSRectClip([view convertRect:[[view superview] visibleRect] fromView:[view superview]]);
  BOOL result=paintLayer(context,pixels,allocation,w,h,3,density);
  [NSGraphicsContext restoreGraphicsState];return result;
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
  return [view controlSize]==NSRegularControlSize&&[view arrowsPosition]!=NSScrollerArrowsNone&&
    MAX(size.width,size.height)>=60&&MIN(size.width,size.height)<=24?self:nil;
}

- (NSRect)scrollerRectForPart:(NSScrollerPart)part view:(NSScroller *)view
{
  NSSize size=[view bounds].size;BOOL horizontal=size.width>size.height;
  int length=(int)round(horizontal?size.width:size.height);
  NXTTigerScrollerInterval segment=NXTTigerScrollerPart(length,[view isEnabled],[view floatValue],[view knobProportion],(int)part);
  if(!segment.length)return NSZeroRect;
  return horizontal?NSMakeRect(segment.start,0,segment.length,15):NSMakeRect(0,segment.start,15,segment.length);
}

- (BOOL)drawScroller:(NSScroller *)view pressedPart:(NSScrollerPart)pressedPart
{
  NSRect frame=[view bounds];BOOL horizontal=NSWidth(frame)>NSHeight(frame);
  int length=(int)round(horizontal?NSWidth(frame):NSHeight(frame));
  int logicalWidth=horizontal?length:15,logicalHeight=horizontal?15:length;
  CGFloat density=[[view window] backingScaleFactor];int p=(int)round(density*4),q=4;
  if(length<60||length>4096||fabs(MIN(NSWidth(frame),NSHeight(frame))-15)>.01||density<1||density>2||fabs((CGFloat)p/q-density)>.001)return NO;
  NSGraphicsContext *context=[NSGraphicsContext currentContext];NSRect allocation=alignedLayer(context,frame);
  int w=(logicalWidth*p+q-1)/q,h=(logicalHeight*p+q-1)/q;
  NSData *background=rgbLayerBacking(context,allocation,view,logicalWidth,logicalHeight,w,h,density);
  BOOL enabled=[view isEnabled],key=activeButtonWindow([view window]);
  float value=[view floatValue],proportion=[view knobProportion];
  NXTTigerScrollerInterval knob=NXTTigerScrollerPart(length,enabled,value,proportion,NSScrollerKnob);
  int pressed=(pressedPart==NSScrollerDecrementLine||pressedPart==NSScrollerIncrementLine)?(int)pressedPart:0;
  static NSCache *cache;
  if(!cache){cache=[NSCache new];[cache setTotalCostLimit:8*1024*1024];}
  NSArray *cacheKey=@[@(horizontal),@(length),@(p),@(enabled),@(key),@(knob.start),@(knob.length),@(pressed),background];
  NSData *pixels=[cache objectForKey:cacheKey];
  if(!pixels){
    NSMutableData *rendered=[NSMutableData dataWithLength:(NSUInteger)w*h*3];
    if(!NXTTigerRasterScroller(length,horizontal,enabled,key,value,proportion,pressed,p,q,[background bytes],[rendered mutableBytes]))return NO;
    [cache setObject:rendered forKey:cacheKey cost:rendered.length];pixels=rendered;
  }
  [NSGraphicsContext saveGraphicsState];
  if([view superview])NSRectClip([view convertRect:[[view superview] visibleRect] fromView:[view superview]]);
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
