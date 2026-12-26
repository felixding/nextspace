#ifndef NXT_TIGER_IMAGE_WELL_RENDERER_H
#define NXT_TIGER_IMAGE_WELL_RENDERER_H

#include <stdbool.h>
#include <stdint.h>

typedef struct { double x, y, width, height; } NXTTigerImageWellRect;

/* NSImageFrameStyle, NSImageScaling and NSImageAlignment use the stock
 * AppKit enumeration values. The returned image rect is clipped separately
 * to the content rect by the image cell's ordinary drawing route. */
NXTTigerImageWellRect NXTTigerImageWellContentRect(NXTTigerImageWellRect frame,
                                                  int style, bool flipped);
NXTTigerImageWellRect NXTTigerImageWellImageRect(NXTTigerImageWellRect content,
    double imageWidth, double imageHeight, int scaling, int alignment, bool flipped);
void NXTTigerImageWellMinimumSize(int style, int *width, int *height);

/* Draw only the stock frame and its exterior focus ring. Arbitrary supplied
 * NSImages retain the normal AppKit image representation and compositing. */
bool NXTTigerRasterImageWell(int width, int height, int style, bool enabled,
    bool highlighted, bool focused, bool graphite, bool flipped, int windowY, int p, int q,
    const uint8_t *background, uint8_t *rgb);

#endif
