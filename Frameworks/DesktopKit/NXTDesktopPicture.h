/* Desktop picture sources and rendering shared by Preferences and Workspace. */
#import <AppKit/AppKit.h>

extern NSString *const NXTDesktopPictures;
extern NSString *const NXTDesktopColors;
NSString *NXTDesktopPictureDirectory(NSString *source);
NSArray *NXTDesktopPictureFiles(NSString *source);
NSArray *NXTDesktopPlacements(void);
NSArray *NXTDesktopIntervals(void);
NSArray *NXTDesktopPalette(void);
NSString *NXTDesktopColorName(NSString *hex);
NSColor *NXTDesktopColor(NSString *hex);
NSString *NXTDesktopHex(NSColor *color);

/* Draw opaque native-endian XRGB pixels. screenSize is the output size in pixels,
   including when drawing a reduced preview of centered or tiled artwork. */
BOOL NXTDrawDesktopPicture(NSString *path, NSString *placement, NSString *color,
                           unsigned char *pixels, int width, int height, NSSize screenSize);
NSImage *NXTDesktopPicturePreview(NSString *path, NSString *placement, NSString *color,
                                  NSSize size, NSSize screenSize);
