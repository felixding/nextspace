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
/* Extend the center row and column of an independently blurred rectangular
 * panel. The signed offset is measured in the top-down device coordinates. */
bool NXTTigerRectangularShadowMask(const uint8_t *alpha,int width,int height,
                                   NXTTigerShadowProfile profile,uint8_t *shadow);
uint8_t NXTTigerCompositeChannel(uint8_t source,uint8_t alpha,uint8_t shadow,
                                 uint8_t background,uint8_t rank);
/* Faded rectangular shadows retain the device-aligned four-pixel bands of
 * the shadow layer. The right edge is exclusive; an empty span draws nothing. */
typedef struct { int left, right, phase_x; } NXTTigerFadeSpan;
bool NXTTigerFadedShadowSpans(const uint8_t *alpha,const uint8_t *shadow,
                              int width,int height,int radius,NXTTigerFadeSpan *spans);
/* Window opacity is Q16, with 65536 representing unity. */
uint8_t NXTTigerCompositeFadedChannel(uint8_t source,uint8_t alpha,uint8_t shadow,
                                      uint8_t background,uint8_t rank,uint32_t opacity);
uint8_t NXTTigerDitherRank(int x,int y);
#endif
