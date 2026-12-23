#ifndef NXT_TIGER_RECT_COMPOSITION_H
#define NXT_TIGER_RECT_COMPOSITION_H
#include "PeriodicLayer.h"
#include <stddef.h>

typedef struct {
    const NXTTigerPeriodicLayer *profile;
    int x,y,width,height;
    bool vertical;
} NXTTigerRectPlacement;

/* Ordered opaque rectangles with independently fitted one-dimensional color
 * fields. The subpixel profile conserves the original logical-cell colors. */
bool NXTTigerRasterRectLayers(const NXTTigerRectPlacement *,size_t count,
    int width,int height,int p,int q,const uint8_t *background,uint8_t *rgb);
#endif
