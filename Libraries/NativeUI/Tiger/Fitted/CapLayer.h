#ifndef NXT_TIGER_CAP_LAYER_H
#define NXT_TIGER_CAP_LAYER_H
#include "CaptionLayer.h"

/* Independent asymmetric cap and periodic fill geometry. Coefficients are
 * continuous optical fields, evaluated locally at the requested density. */
#define NXT_CAP_GEOMETRY 15
typedef struct {
    int width, height, left, tile, right;
    double geometry[NXT_CAP_GEOMETRY];
    const double *finish[3]; /* left, repeating fill, right; four RGBA channels */
    bool smooth_uniform_fill; /* verified uniform optical material between caps */
} NXTTigerCapProfile;

bool NXTTigerCapBase(const double *geometry,int width,int height,int left,int tile,int right,double *output);
/* Integer-grid premultiplied output for compositing multiple optical layers. */
bool NXTTigerPaintCapRaw(const NXTTigerCapProfile *,int width,int scale,uint8_t *rgba);
bool NXTTigerRasterCap(const NXTTigerCapProfile *,int width,int p,int q,
                       const uint8_t *background,const NXTTigerCaptionModel *caption,
                       int caption_x,int caption_y,uint8_t ink,uint8_t *rgb);
#endif
