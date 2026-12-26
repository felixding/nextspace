#ifndef NXT_TIGER_SQUARE_BEZEL_H
#define NXT_TIGER_SQUARE_BEZEL_H

#include <stdbool.h>
#include <stdint.h>

enum { NXTTigerSquareBezelPad = 4 };

/* Draw a Carbon-style square border over a caller-owned backing.  The
 * allocation includes four logical points on every edge for the focus ring.
 * Body dimensions can be fractional independently of the device density. */
bool NXTTigerRasterSquareBezel(double width, double height, bool editable,
    bool bezeled, bool bordered, bool focused, bool graphite, bool drawsBackground,
    int red, int green, int blue, int p, int q, const uint8_t *background, uint8_t *rgb);

#endif
