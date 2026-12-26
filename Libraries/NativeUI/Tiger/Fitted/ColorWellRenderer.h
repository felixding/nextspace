#ifndef NXT_TIGER_COLOR_WELL_RENDERER_H
#define NXT_TIGER_COLOR_WELL_RENDERER_H
#include <stdbool.h>
#include <stdint.h>

int NXTTigerColorWellInset(bool bordered);
int NXTTigerColorWellExterior(bool bordered, bool focused);
bool NXTTigerRasterColorWell(int width, int height, bool bordered, bool enabled,
    bool active, bool focused, bool graphite, bool textured, double red, double green, double blue,
    double alpha, bool drawSwatch, bool deviceMark, int p, int q, const uint8_t *background, uint8_t *rgb);
#endif
