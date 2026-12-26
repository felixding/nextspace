#ifndef NXT_TIGER_RESIZED_CAP_H
#define NXT_TIGER_RESIZED_CAP_H
#include "CapLayer.h"

/* Fit a fixed independent optical primitive into a different logical
 * allocation, preserving rational device densities and premultiplied color. */
bool NXTTigerRasterResizedCap(const NXTTigerCapProfile *,int width,int height,
                             int p,int q,const uint8_t *background,uint8_t *rgb);
#endif
