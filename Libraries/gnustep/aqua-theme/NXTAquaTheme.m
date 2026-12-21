/* Tiger push-button drawing and local session state. GPL-2.0-or-later. */
#import <AppKit/AppKit.h>
#import <GNUstepGUI/GSTheme.h>
#import <GNUstepGUI/GSDisplayServer.h>
#import <GNUstepGUI/GSFontInfo.h>
#import <GNUstepGUI/GSPasteboardServer.h>
#include <dlfcn.h>
#include <fontconfig/fontconfig.h>
#import "TigerPushButton.h"
#import "NXTAquaAccessibility.h"
#include <math.h>
#include <string.h>

@interface NXTAquaTheme : GSTheme
{
  BOOL active;
  BOOL didReadMode;
  BOOL workspaceOwner;
  NSTimer *modeTimer;
  NSString *modeMarkerPath;
  NSString *modeMarker;
  NSTimeInterval nextModeRetry;
  NSTimer *pulseTimer;
  NSHashTable *defaultViews;
  NSButton *trackingButton;
  NSFont *regularCaptionFont;
  NSFont *smallCaptionFont;
  NSCharacterSet *regularUnsupportedCharacters;
  NSCharacterSet *smallUnsupportedCharacters;
  NSButtonCell *fittedCaptionCell;
  NXTAquaAccessibility *accessibility;
}
- (BOOL)active;
- (void)readInitialMode;
- (BOOL)setActive:(BOOL)value;
- (void)refresh;
- (BOOL)supportsButton:(NSCell *)cell style:(NSInteger)style;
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

@interface NSCell (NXTAquaCaptionAttributes)
- (NSDictionary *)_nonAutoreleasedTypingAttributes;
@end

static BOOL embeddedWindow(NSWindow *window)
{
  return [window respondsToSelector:@selector(nxsAquaButtonWindowActive)];
}

static BOOL activeButtonWindow(NSWindow *window)
{
  return embeddedWindow(window) ? [window nxsAquaButtonWindowActive] : [window isKeyWindow];
}

static NSString *sessionModeMarkerPath(void)
{
  NSDictionary *environment = [[NSProcessInfo processInfo] environment];
  NSString *runtime = [environment objectForKey:@"XDG_RUNTIME_DIR"];
  NSString *session = [environment objectForKey:@"NEXTSPACE_SESSION_ID"];
  if (![runtime isAbsolutePath] || ![session length] || ![session isEqual:[session lastPathComponent]]) return nil;
  return [runtime stringByAppendingPathComponent:[@"nextspace-shell-mode-" stringByAppendingString:session]];
}

/* SystemKit is built after the toolkit themes. Resolve the same session
 * settings API when the desktop runtime is present, including embedded hosts. */
static NSDictionary *requestMode(void)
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
  return request ? request(@{@"action":@"shell-mode"}) : nil;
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

static BOOL usesFittedCaption(NSButtonCell *cell)
{
  if (smallButton(cell) || suppliedButtonImage(cell) || ![[cell title] isEqualToString:@"Cancel"] ||
      fabs([[cell font] pointSize]-[NSFont systemFontSize])>=.01 ||
      ![[[cell font] fontName] isEqual:[[NSFont systemFontOfSize:[NSFont systemFontSize]] fontName]]) return NO;
  // The fitted caption is only for a stock title. Applications can supply
  // attributed captions, in which case the normal AppKit text path owns it.
  NSDictionary *attributes=[cell _nonAutoreleasedTypingAttributes];
  NSAttributedString *plain=[[[NSAttributedString alloc] initWithString:[cell title] attributes:attributes] autorelease];
  [attributes release];
  return [[cell attributedTitle] isEqualToAttributedString:plain];
}

static NSRect fromTigerRect(NXTTigerRect rect, NSRect bounds, BOOL flipped)
{
  CGFloat y = flipped ? rect.y : NSMaxY(bounds)-(rect.y-NSMinY(bounds))-rect.height;
  return NSMakeRect(rect.x, y, rect.width, rect.height);
}

static void invalidateButtons(NSView *view, NXTAquaTheme *theme)
{
  if ([view isKindOfClass:[NSButton class]]) {
    NSButtonCell *cell = [(NSButton *)view cell];
    if ([theme supportsButton:cell style:[cell bezelStyle]]) {
      [view setNeedsDisplay:YES];
      if ([view respondsToSelector:@selector(invalidateIntrinsicContentSize)])
        [view performSelector:@selector(invalidateIntrinsicContentSize)];
    }
  }
  for (NSView *child in [view subviews]) invalidateButtons(child, theme);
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

static BOOL drawFittedCancel(NSRect frame, NSView *view, BOOL held, BOOL disabled, BOOL focused)
{
  NSGraphicsContext *context = [NSGraphicsContext currentContext];
  id target = [[context attributes] objectForKey:NSGraphicsContextDestinationAttributeName];
  NSWindow *window = [target isKindOfClass:[NSWindow class]] ? target : [view window];
  CGFloat density = window ? [window backingScaleFactor] : 1;
  int width = (int)round(NSWidth(frame)), height = (int)round(NSHeight(frame));
  if (!isfinite(density) || density<1 || density>2 || width<40 || height<32 ||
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
  return YES;
}

/* Allocate the image on the destination's physical pixel grid. A control at
 * a fractional window coordinate occupies the intersecting backing pixels;
 * the rasterizer samples the original cell within that allocation. */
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

@implementation NXTAquaTheme

- (id)initWithBundle:(NSBundle *)bundle
{
  if ((self = [super initWithBundle:bundle])) {
    defaultViews = [[NSHashTable weakObjectsHashTable] retain];
    accessibility=[NXTAquaAccessibility new];
    workspaceOwner = [[[NSProcessInfo processInfo] processName] isEqualToString:@"Workspace"];
    modeMarkerPath = [sessionModeMarkerPath() copy];
    if (!workspaceOwner && modeMarkerPath) {
      // A session generation marker wakes clients that missed the distributed
      // notification. The actual selection is always obtained from Workspace.
      modeTimer = [NSTimer scheduledTimerWithTimeInterval:.15 target:self
        selector:@selector(checkModeMarker:) userInfo:nil repeats:YES];
      [[NSRunLoop currentRunLoop] addTimer:modeTimer forMode:NSModalPanelRunLoopMode];
    }
    [[NSDistributedNotificationCenter defaultCenter] addObserver:self
      selector:@selector(modeChanged:) name:@"NXTShellModeDidChange"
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
  [modeTimer invalidate];
  [modeMarkerPath release];
  [modeMarker release];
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
  if (active) invalidateButtons([[note object] contentView],self);
}

- (void)modeChanged:(NSNotification *)note
{
  [NSObject cancelPreviousPerformRequestsWithTarget:self selector:@selector(refresh) object:nil];
  [self performSelector:@selector(refresh) withObject:nil afterDelay:0];
}

- (void)checkModeMarker:(NSTimer *)timer
{
  if ([[NSProcessInfo processInfo] systemUptime] < nextModeRetry) return;
  NSString *marker = [NSString stringWithContentsOfFile:modeMarkerPath encoding:NSUTF8StringEncoding error:NULL];
  if (marker && ![marker isEqual:modeMarker]) [self refresh];
}

- (void)refresh
{
  NSString *marker = modeMarkerPath ?
    [NSString stringWithContentsOfFile:modeMarkerPath encoding:NSUTF8StringEncoding error:NULL] : nil;
  NSDictionary *result = requestMode();
  NSString *mode = [result objectForKey:@"mode"];
  if (![mode isEqual:@"nextstep"] && !([mode isEqual:@"aqua"] && [[result objectForKey:@"theme"] isEqual:@"tiger"])) {
    nextModeRetry = [[NSProcessInfo processInfo] systemUptime] + 2;
    return;
  }
  [modeMarker release];
  modeMarker = [marker copy];
  nextModeRetry = 0;
  didReadMode = YES;
  [self setActive:[[result objectForKey:@"mode"] isEqual:@"aqua"] &&
                  [[result objectForKey:@"theme"] isEqual:@"tiger"]];
}

- (void)readInitialMode
{
  if (didReadMode) return;
  didReadMode = YES;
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
        NSLog(@"Aqua caption font unavailable: %@", name);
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
  if (workspaceOwner && modeMarkerPath) {
    NSString *marker = [[NSProcessInfo processInfo] globallyUniqueString];
    if (![marker writeToFile:modeMarkerPath atomically:YES encoding:NSUTF8StringEncoding error:NULL]) return NO;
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
  [[NSNotificationCenter defaultCenter] postNotificationName:@"NXTAquaButtonAppearanceDidChange" object:nil];
  for (NSWindow *window in [NSApp windows]) invalidateButtons([window contentView],self);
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

- (BOOL)supportsButton:(NSCell *)cell style:(NSInteger)style
{
  if (![cell isKindOfClass:[NSButtonCell class]] || ![cell isBordered] ||
      [cell isKindOfClass:[NSPopUpButtonCell class]]) return NO;
  NSButtonCell *button = (NSButtonCell *)cell;
  // Custom button cells keep their own bezel, tracking and text paths.
  if ([button methodForSelector:@selector(drawBezelWithFrame:inView:)] !=
      [NSButtonCell instanceMethodForSelector:@selector(drawBezelWithFrame:inView:)]) return NO;
  if ([button isTransparent] || [button imagePosition] == NSImageOnly) return NO;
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
    if (!window || (![window isVisible] && !embedded) ||
        (defaultCell != cell && (defaultCell || ![[cell keyEquivalent] isEqualToString:@"\r"]))) {
      [defaultViews removeObject:view];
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
  if (getenv("NEXTSPACE_AQUA_CONTROL_TRACE") && usesFittedCaption(button))
    fprintf(stderr,"NXT_AQUA button draw %s %s\n",[NSStringFromClass([view class]) UTF8String],
        [[button title] UTF8String]);
  if (!isDefault && !(focused&&held) && usesFittedCaption(button) &&
      drawFittedCancel(frame,view,held,!enabled,focused)) {
    if (getenv("NEXTSPACE_AQUA_CONTROL_TRACE"))
      fprintf(stderr,"NXT_AQUA fitted Cancel held=%d\n",held);
    fittedCaptionCell=button;
    return;
  }
  if (getenv("NEXTSPACE_AQUA_CONTROL_TRACE") && usesFittedCaption(button))
    fprintf(stderr,"NXT_AQUA generic Cancel held=%d focused=%d default=%d\n",held,focused,isDefault);
  drawRasterButton(frame,view,smallButton(cell),enabled,isDefault || held,focused,tint);
}
@end
