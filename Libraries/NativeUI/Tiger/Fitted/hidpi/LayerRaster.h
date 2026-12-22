#ifndef NXT_TIGER_LAYER_RASTER_H
#define NXT_TIGER_LAYER_RASTER_H
#include <stdbool.h>
#include <stdint.h>
/* Generate a device-density layer from independently evaluated integer grids. */
typedef bool (*NXTTigerLayerDraw)(void *, int, uint8_t *);
bool NXTTigerRasterLayer(int width, int height, int channels, int p, int q,
                        NXTTigerLayerDraw draw, void *context, uint8_t *output);
#endif
