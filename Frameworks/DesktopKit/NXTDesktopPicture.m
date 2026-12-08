#import "NXTDesktopPicture.h"
#import <SystemKit/OSESessionSettings.h>
#include <gdk/gdk.h>
#include <math.h>
#include <sys/stat.h>

NSString *const NXTDesktopPictures = @"Desktop Pictures";
NSString *const NXTDesktopColors = @"Solid Colors";

NSString *NXTDesktopPictureDirectory(NSString *source)
{
  if ([source isEqual:NXTDesktopPictures]) {
    NSString *directory = [[NSBundle mainBundle] pathForResource:@"DesktopPictures" ofType:nil];
    if (directory) return directory;
    return OSERequestSessionSettings(@{@"action":@"wallpaper-library"})[@"directory"];
  }
  return [source isAbsolutePath] ? source : nil;
}

static BOOL regularPicture(NSString *path)
{
  struct stat info;
  return stat([path fileSystemRepresentation], &info) == 0 && S_ISREG(info.st_mode);
}

NSArray *NXTDesktopPictureFiles(NSString *source)
{
  NSString *directory = NXTDesktopPictureDirectory(source);
  if (!directory) return @[];
  NSFileManager *fm = [NSFileManager defaultManager];
  NSMutableArray *files = [NSMutableArray array];
  NSSet *types = [NSSet setWithObjects:@"jpg", @"jpeg", @"png", @"tif", @"tiff", @"bmp", @"gif", @"webp", nil];
  for (NSString *name in [fm contentsOfDirectoryAtPath:directory error:NULL]) {
    if ([name hasPrefix:@"."] || ![types containsObject:[[name pathExtension] lowercaseString]]) continue;
    if (regularPicture([directory stringByAppendingPathComponent:name]))
      [files addObject:name];
  }
  return [files sortedArrayUsingSelector:@selector(localizedCaseInsensitiveCompare:)];
}

NSArray *NXTDesktopPlacements(void)
{ return @[@"Fill Screen", @"Fit to Screen", @"Stretch to Fill Screen", @"Center", @"Tile"]; }

NSArray *NXTDesktopIntervals(void)
{ return @[@(-1), @(-2), @5, @60, @300, @900, @1800, @3600, @86400]; }

static NSArray *desktopSwatches(void)
{
  return @[@[@"535374", @"Slate"],       @[@"336699", @"Aqua Blue"], @[@"517888", @"Steel Blue"],
           @[@"819c92", @"Sea Green"],   @[@"90a98b", @"Mint"],      @[@"69846c", @"Sage"],
           @[@"b8ac96", @"Sand"],        @[@"cca76d", @"Ochre"],     @[@"ac715a", @"Terra Cotta"],
           @[@"915e66", @"Rose"],        @[@"886c8c", @"Mauve"],     @[@"6a648d", @"Lavender"],
           @[@"ffffff", @"White"],       @[@"c3c3c3", @"Light Gray"], @[@"898989", @"Gray"],
           @[@"555555", @"Graphite"],    @[@"303030", @"Charcoal"],   @[@"000000", @"Black"]];
}

NSArray *NXTDesktopPalette(void)
{
  NSMutableArray *colors = [NSMutableArray array];
  for (NSArray *swatch in desktopSwatches()) [colors addObject:swatch[0]];
  return colors;
}

NSString *NXTDesktopColorName(NSString *hex)
{
  NSString *value = [hex lowercaseString];
  for (NSArray *swatch in desktopSwatches())
    if ([value isEqual:swatch[0]]) return [@"Solid " stringByAppendingString:swatch[1]];
  return [NSString stringWithFormat:@"Custom Color (#%@)", [hex uppercaseString]];
}

NSColor *NXTDesktopColor(NSString *hex)
{
  unsigned value = 0x535374;
  if ([hex length] == 6) [[NSScanner scannerWithString:hex] scanHexInt:&value];
  return [NSColor colorWithDeviceRed:((value >> 16) & 255) / 255.0 green:((value >> 8) & 255) / 255.0
                                blue:(value & 255) / 255.0 alpha:1];
}

NSString *NXTDesktopHex(NSColor *color)
{
  color = [color colorUsingColorSpaceName:NSDeviceRGBColorSpace];
  return [NSString stringWithFormat:@"%02x%02x%02x", (unsigned)lround([color redComponent] * 255),
          (unsigned)lround([color greenComponent] * 255), (unsigned)lround([color blueComponent] * 255)];
}

BOOL NXTDrawDesktopPicture(NSString *path, NSString *placement, NSString *color,
                           unsigned char *pixels, int width, int height, NSSize screenSize)
{
  if (!pixels || width < 1 || height < 1 || screenSize.width < 1 || screenSize.height < 1) return NO;
  cairo_surface_t *surface = cairo_image_surface_create_for_data(pixels, CAIRO_FORMAT_RGB24, width, height, width * 4);
  cairo_t *cr = cairo_create(surface);
  NSColor *back = NXTDesktopColor(color);
  cairo_set_source_rgb(cr, [back redComponent], [back greenComponent], [back blueComponent]);
  cairo_paint(cr);
  BOOL ok = YES;
  if (path) {
    int w, h;
    const char *file = [path fileSystemRepresentation];
    if (!regularPicture(path) || !gdk_pixbuf_get_file_info(file, &w, &h) || w < 1 || h < 1) {
      ok = NO;
    } else {
      /* Decode a screen-sized copy. Keep native detail when centering or tiling
         a larger source, whose visible fragment may only cover part of it. */
      BOOL natural = [placement isEqual:@"Center"] || [placement isEqual:@"Tile"];
      double ratio = natural ? MAX(width / screenSize.width, height / screenSize.height)
                             : MAX((double)width / w, (double)height / h);
      ratio = MIN(1.0, MIN(ratio, MIN(8192.0 / MAX(w, h), sqrt(32000000.0 / w / h))));
      GdkPixbuf *raw = gdk_pixbuf_new_from_file_at_scale(file, MAX(1, (int)ceil(w * ratio)),
                                                        MAX(1, (int)ceil(h * ratio)), TRUE, NULL);
      GdkPixbuf *pic = raw ? gdk_pixbuf_apply_embedded_orientation(raw) : NULL;
      if (raw) {
        const char *orientation = gdk_pixbuf_get_option(raw, "orientation");
        if (orientation && atoi(orientation) >= 5 && atoi(orientation) <= 8) { int swap = w; w = h; h = swap; }
        g_object_unref(raw);
      }
      ok = pic != NULL;
      if (pic) {
        double sx = screenSize.width / w, sy = screenSize.height / h;
        if ([placement isEqual:@"Fill Screen"]) sx = sy = MAX(sx, sy);
        else if ([placement isEqual:@"Fit to Screen"]) sx = sy = MIN(sx, sy);
        else if (natural) sx = sy = 1;
        double dw = w * sx * width / screenSize.width, dh = h * sy * height / screenSize.height;
        BOOL tile = [placement isEqual:@"Tile"];
        if (!tile) {
          cairo_translate(cr, (width - dw) / 2, (height - dh) / 2);
          cairo_rectangle(cr, 0, 0, dw, dh);
          cairo_clip(cr);
        }
        cairo_scale(cr, dw / gdk_pixbuf_get_width(pic), dh / gdk_pixbuf_get_height(pic));
        gdk_cairo_set_source_pixbuf(cr, pic, 0, 0);
        cairo_pattern_set_extend(cairo_get_source(cr), tile ? CAIRO_EXTEND_REPEAT : CAIRO_EXTEND_PAD);
        cairo_paint(cr);
        g_object_unref(pic);
      }
    }
  }
  cairo_surface_flush(surface);
  ok = ok && cairo_status(cr) == CAIRO_STATUS_SUCCESS && cairo_surface_status(surface) == CAIRO_STATUS_SUCCESS;
  cairo_destroy(cr);
  cairo_surface_destroy(surface);
  return ok;
}

NSImage *NXTDesktopPicturePreview(NSString *path, NSString *placement, NSString *color, NSSize size, NSSize screenSize)
{
  int w = (int)size.width, h = (int)size.height;
  if (w < 1 || h < 1 || w > 1024 || h > 1024) return nil;
  NSMutableData *data = [NSMutableData dataWithLength:(NSUInteger)w * h * 4];
  if (!NXTDrawDesktopPicture(path, placement, color, [data mutableBytes], w, h, screenSize)) return nil;
  NSBitmapImageRep *rep = [[[NSBitmapImageRep alloc] initWithBitmapDataPlanes:NULL pixelsWide:w pixelsHigh:h
    bitsPerSample:8 samplesPerPixel:3 hasAlpha:NO isPlanar:NO colorSpaceName:NSDeviceRGBColorSpace
    bytesPerRow:w * 3 bitsPerPixel:24] autorelease];
  if (!rep) return nil;
  const uint32_t *src = [data bytes];
  unsigned char *dest = [rep bitmapData];
  for (int i = 0; i < w * h; i++) {
    uint32_t pixel = src[i];
    *dest++ = pixel >> 16; *dest++ = pixel >> 8; *dest++ = pixel;
  }
  NSImage *image = [[[NSImage alloc] initWithSize:size] autorelease];
  [image addRepresentation:rep];
  return image;
}
