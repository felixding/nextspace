#ifndef NXT_TIGER_CAP_COMPOSITION_H
#define NXT_TIGER_CAP_COMPOSITION_H
#include "CapLayer.h"
#include "RoundedLayer.h"

typedef struct {
    const NXTTigerCapProfile *profile;
    int x, y, width;
    const NXTTigerRoundedHalo *halo;
    int halo_inset;
    bool repeat_tile; /* Cap-free continuous tile, shifted by logical phase. */
    int phase;
    int end_coverage; /* Partial coverage of the final repeated column (1–254). */
    bool straight_ink; /* Uniform ink blended with one division per channel. */
    uint8_t ink[3];
} NXTTigerCapPlacement;

typedef struct {
    const NXTTigerCaptionModel *model;
    int x,y;
    uint8_t ink;
} NXTTigerCapCaption;

bool NXTTigerRasterCapLayersWithCaptions(const NXTTigerCapPlacement *,size_t count,
                             const NXTTigerCapCaption *,size_t caption_count,
                             int width,int height,int p,int q,
                             const uint8_t *background,uint8_t *rgb);

/* Composite independent optical primitives onto a full RGB logical backing.
 * Layer order is the caller's own paint order. */
bool NXTTigerRasterCapLayers(const NXTTigerCapPlacement *,size_t count,
                             int width,int height,int p,int q,
                             const uint8_t *background,uint8_t *rgb);
#endif
