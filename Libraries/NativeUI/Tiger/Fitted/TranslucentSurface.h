#ifndef NXT_TIGER_TRANSLUCENT_SURFACE_H
#define NXT_TIGER_TRANSLUCENT_SURFACE_H
#include <stdbool.h>
#include <stdint.h>

/* All dimensions and origins are device pixels. Opacity is in thousandths. */
typedef struct {
    int radius, offset, rim, opacity, threshold;
} NXTTigerShadowProfile;

bool NXTTigerShadowMask(const uint8_t *alpha,int width,int height,
                        NXTTigerShadowProfile profile,uint8_t *shadow);
uint8_t NXTTigerCompositeChannel(uint8_t source,uint8_t alpha,uint8_t shadow,
                                 uint8_t background,uint8_t rank);
uint8_t NXTTigerDitherRank(int x,int y);
#endif
