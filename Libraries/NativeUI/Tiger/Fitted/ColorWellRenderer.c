#include "ColorWellRenderer.h"
#include "CapLayer.h"
#include "RectangleEffect.h"
#include "hidpi/LayerRaster.h"
#include "color_well_cap_parameters.h"
#include "level_marks_cap_parameters.h"
#include <math.h>
#include <pthread.h>
#include <stdlib.h>
#include <string.h>

/* The same four optical surfaces are used at every well allocation. */
typedef struct {
    const NXTTigerCapProfile *edges, *leading, *center, *trailing;
} WellMaterials;
#define MATERIALS(name) {&color_well_##name##_edge, &color_well_##name##_leading, \
    &color_well_##name##_center, &color_well_##name##_trailing}
static const WellMaterials materials[] = {
    MATERIALS(idle), MATERIALS(active), MATERIALS(disabled), MATERIALS(disabled_active)
};
#undef MATERIALS

/* Reuse each independently drawn immutable optical material across color
 * changes. The swatch can be updated continuously without refitting the
 * four border fields for every new RGBA value. */
static pthread_mutex_t materialLock=PTHREAD_MUTEX_INITIALIZER;
static uint8_t *materialSamples[4][4][9];

static const uint8_t *material_pixels(const NXTTigerCapProfile *profile, int scale)
{
    if (scale < 1 || scale > 8) return NULL;
    for (int state=0; state<4; state++) {
        const WellMaterials *parts=&materials[state];
        const NXTTigerCapProfile *profiles[]={parts->edges,parts->leading,parts->center,parts->trailing};
        for (int part=0; part<4; part++) if (profile==profiles[part]) {
            pthread_mutex_lock(&materialLock);
            uint8_t **slot=&materialSamples[state][part][scale];
            if (!*slot) {
                uint8_t *pixels=malloc((size_t)profile->width*profile->height*scale*scale*4);
                if (pixels && NXTTigerPaintCapRaw(profile,profile->width,scale,pixels)) *slot=pixels;
                else free(pixels);
            }
            const uint8_t *result=*slot;
            pthread_mutex_unlock(&materialLock);
            return result;
        }
    }
    return NULL;
}

typedef struct {
    int width, height, pad;
    bool bordered, enabled, active, focused, graphite, textured, drawSwatch, deviceMark;
    uint8_t color[4];
    const uint8_t *background;
} ColorWell;

int NXTTigerColorWellInset(bool bordered)
{
    return bordered ? 5 : 2;
}

int NXTTigerColorWellExterior(bool bordered, bool focused)
{
    return bordered && focused ? 4 : 0;
}

static void over(uint8_t *destination, const uint8_t *source)
{
    for (int channel = 0; channel < 3; channel++)
        destination[channel] = source[channel] + destination[channel] * (255 - source[3]) / 255;
}

static bool edge_rows(const WellMaterials *material, int width, int height, int scale,
                      uint8_t *rgb, int stride, int offset)
{
    int sourceWidth = material->edges->width * scale;
    int side = 3 * scale, top = 6 * scale, bottom = 4 * scale;
    int period = 20 * scale;
    const uint8_t *pixels = material_pixels(material->edges, scale);
    if (!pixels) return false;
    for (int row = 0; row < top + bottom; row++) {
        int y = row < top ? row : height - bottom + row - top;
        for (int x = 0; x < width; x++) {
            int sx = x < side ? x : x >= width - side ? x + sourceWidth - width : side + (x - side) % period;
            over(rgb + 3 * ((size_t)(offset + y) * stride + offset + x),
                 pixels + 4 * ((size_t)row * sourceWidth + sx));
        }
    }
    return true;
}

/* The stretch axes use the original low interpolation quality. The fixed
 * sampling phase selects the main and adjacent samples, then blends the
 * premultiplied channels by the dyadic weight for that phase. */
typedef struct { int main, neighbor, shift; } StretchSample;

static StretchSample stretch_sample(int fixed, int extent)
{
    int main = fixed >> 16, phase = (fixed >> 12) & 15;
    if (main >= extent) main = extent - 1;
    int neighbor = main + (phase < 7 ? -1 : phase > 8 ? 1 : 0);
    if (neighbor < 0) neighbor = 0;
    if (neighbor >= extent) neighbor = extent - 1;
    int distance = phase < 8 ? phase : 15 - phase;
    int shift = 1 + (distance + 1) / 2;
    return (StretchSample){main, neighbor, shift > 4 ? 4 : shift};
}

static unsigned stretch_blend(unsigned a, unsigned b, int shift)
{
    return a - (a >> shift) + (b >> shift);
}

static bool stretch(const NXTTigerCapProfile *material, int width, int height, int scale,
                    uint8_t *rgb, int stride, int x, int y)
{
    if (width <= 0 || height <= 0) return true;
    int sw = material->width * scale, sh = material->height * scale;
    const uint8_t *source = material_pixels(material, scale);
    if (!source) return false;
    double sx = (float)width / (float)sw, sy = (float)height / (float)sh;
    double determinant = 1. / (sx * sy);
    double ix = sy * determinant, iy = sx * determinant;
    int startX = (int)(ix * 32768), startY = (int)(iy * 32768);
    int stepX = (int)(ix * 65536 + 1. / width), stepY = (int)(iy * 65536 + 1. / height);
    for (int row = 0; row < height; row++) {
        int fixedY = startY + row * stepY;
        /* A two-axis reduction can place its first center just inside the
         * leading half-footprint due to fixed-point rounding. Sample the
         * original edge in that case, before advancing the regular phase. */
        if (!row && width < sw && height < sh && startY < stepY / 2) fixedY = 32768;
        StretchSample dy = stretch_sample(fixedY, sh);
        for (int col = 0; col < width; col++) {
            StretchSample dx = stretch_sample(startX + col * stepX, sw);
            uint8_t sample[4];
            for (int c = 0; c < 4; c++) {
                unsigned a = stretch_blend(source[4 * ((size_t)dy.main * sw + dx.main) + c],
                    source[4 * ((size_t)dy.neighbor * sw + dx.main) + c], dy.shift);
                unsigned b = stretch_blend(source[4 * ((size_t)dy.main * sw + dx.neighbor) + c],
                    source[4 * ((size_t)dy.neighbor * sw + dx.neighbor) + c], dy.shift);
                sample[c] = (uint8_t)stretch_blend(a, b, dx.shift);
            }
            over(rgb + 3 * ((size_t)(y + row) * stride + x + col), sample);
        }
    }
    return true;
}

/* A standard window uses the original one-point list box edge; the
 * brushed-metal window uses the Carbon two-point bezel. */
static void borderless(const ColorWell *well, int scale, uint8_t *rgb, int stride, int offset)
{
    int w = well->width * scale, h = well->height * scale;
    for (int py = 0; py < h; py++) for (int px = 0; px < w; px++) {
        int edge = (px < w - px - 1 ? px : w - px - 1) / scale;
        int row = py / scale, last = (h - py - 1) / scale;
        int gray = -1;
        if (!well->textured) {
            if (row == 0) gray = well->enabled ? 142 : 190;
            else if (last == 0 || edge == 0) gray = well->enabled ? 190 : 213;
            if (gray < 0) continue;
            memset(rgb + 3 * ((size_t)(offset + py) * stride + offset + px), gray, 3);
            continue;
        }
        if (row == 0) gray = edge == 0 ? 105 : edge == 1 ? 119 : 124;
        else if (last == 0) gray = edge == 0 ? 185 : edge == 1 ? 207 : 221;
        else if (row == 1) gray = edge == 0 ? 154 : edge == 1 ? 185 : 195;
        else if (edge == 0) gray = 195;
        else if (edge == 1) gray = 240;
        else if (last == 1) gray = 254;
        if (gray < 0) continue;
        if (!well->enabled) gray = (gray + 256) / 2;
        memset(rgb + 3 * ((size_t)(offset + py) * stride + offset + px), gray, 3);
    }
}

/* Integrate the upper-left triangle on a fixed-point edge grid.  The
 * horizontal and vertical intersections each use their own rounded slope.
 * A crossing produces a triangle or its complement, while two opposite
 * crossings enclose a trapezoid.  Work along the longer axis and retain the
 * original horizontal scan direction when choosing the crossing sides. */
enum { SwatchGrid = 4096, SwatchPixel = 2 * SwatchGrid * SwatchGrid };

static unsigned triangle_coverage(int x, int y, int width, int height, int rise, int run)
{
    bool steep = width < height;
    int u = steep ? height - 1 - y : x;
    int v = steep ? x : height - 1 - y;
    int left = u * rise, right = left + rise;
    int bottom = v * SwatchGrid, top = bottom + SwatchGrid;
    int leading = u * SwatchGrid, trailing = leading + SwatchGrid;
    int lower = v * run, upper = lower + run;
    int64_t area;
    if (steep ? right <= bottom : lower >= trailing)
        area = SwatchPixel;
    else if (steep ? left >= top : upper <= leading)
        area = 0;
    else if (steep ? left < bottom : lower >= leading)
        area = SwatchPixel - (int64_t)(right - bottom) * (trailing - lower);
    else if (steep ? right > top : upper <= trailing)
        area = (int64_t)(top - left) * (upper - leading);
    else
        area = (int64_t)(2 * SwatchGrid - (left + right - 2 * bottom)) * SwatchGrid;
    if (steep) area = SwatchPixel - area;
    if (area <= 0) return 0;
    if (area >= SwatchPixel) return 255;
    return (unsigned)(area / (SwatchPixel / 256));
}

/* Device colors have a gray corner triangle marked with a one-point dark
 * diagonal. Integrate the stroke across the pixel square along its 45-degree
 * normal; conserve its full width at the original device allocation. */
static double diagonal_area(double x)
{
    if (x <= -1.) return 0.;
    if (x >= 1.) return 1.;
    if (x < 0.) return (1. + x) * (1. + x) / 2.;
    return 1. - (1. - x) * (1. - x) / 2.;
}

static void mark_blend(uint8_t *pixel, unsigned gray, unsigned coverage)
{
    for (int c = 0; c < 3; c++)
        pixel[c] = (gray * coverage + pixel[c] * (255 - coverage)) / 255;
}

static void device_mark(uint8_t *pixel, int x, int y, int width, int size, int scale)
{
    if (y >= size) return;
    int diagonal = x - (width - size) - y;
    if (diagonal >= 0) mark_blend(pixel, 128, diagonal ? 255 : 128);
    int stroke = diagonal + scale;
    double half = floor(scale * sqrt(.5) * SwatchGrid) / SwatchGrid;
    if (fabs((double)stroke) >= half + 1.) return;
    unsigned coverage;
    if (scale == 1 && stroke == 0) {
        unsigned neighbor = (unsigned)floor(128. * half * half);
        coverage = (unsigned)floor(512. * half + .5) - 2 * neighbor;
    } else {
        double area = diagonal_area(stroke + half) - diagonal_area(stroke - half);
        coverage = (unsigned)fmin(255., floor(256. * area));
    }
    mark_blend(pixel, 85, coverage);
}

static void swatch(const ColorWell *well, int scale, uint8_t *rgb, int stride, int offset)
{
    int inset = NXTTigerColorWellInset(well->bordered) * scale;
    int w = well->width * scale - 2 * inset, h = well->height * scale - 2 * inset;
    if (w <= 0 || h <= 0) return;
    const uint8_t *ink = well->color;
    int longer = w > h ? w : h, shorter = w < h ? w : h;
    int rise = shorter * SwatchGrid / longer, run = longer * SwatchGrid / shorter;
    int badge = shorter / (3 * scale) * scale;
    for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) {
        uint8_t *pixel = rgb + 3 * ((size_t)(offset + inset + y) * stride + offset + inset + x);
        if (ink[3] == 255) memcpy(pixel, ink, 3);
        else {
            memset(pixel, 255 - triangle_coverage(x, y, w, h, rise, run), 3);
            over(pixel, ink);
        }
        if (well->deviceMark && badge) device_mark(pixel, x, y, w, badge, scale);
        if (well->bordered) {
            bool outer = x < scale || x >= w - scale || y < scale || y >= h - scale;
            bool inner = x < 2 * scale || x >= w - 2 * scale || y < 2 * scale;
            unsigned shade = outer ? 51 : inner ? 26 : 0;
            for (int c = 0; c < 3; c++) pixel[c] = pixel[c] * (255 - shade) / 255;
        }
    }
}

static bool draw_well(void *context, int scale, uint8_t *rgb)
{
    const ColorWell *well = context;
    int width = well->width * scale, height = well->height * scale;
    int pad = well->pad * scale, stride = width + 2 * pad, rows = height + 2 * pad;
    int logicalWidth = well->width + 2 * well->pad;
    for (int y = 0; y < rows; y++) for (int x = 0; x < stride; x++)
        memcpy(rgb + 3 * ((size_t)y * stride + x),
            well->background + 3 * ((size_t)(y / scale) * logicalWidth + x / scale), 3);
    if (well->bordered) {
        const WellMaterials *material = &materials[(!well->enabled) * 2 + well->active];
        int side = 3 * scale, top = 6 * scale, middle = height - 10 * scale;
        if (!edge_rows(material, width, height, scale, rgb, stride, pad) ||
            !stretch(material->leading, side, middle, scale, rgb, stride, pad, pad + top) ||
            !stretch(material->trailing, side, middle, scale, rgb, stride, pad + width - side, pad + top) ||
            !stretch(material->center, width - 2 * side, middle, scale, rgb, stride, pad + side, pad + top)) return false;
        if (well->focused) {
            const NXTTigerCapProfile *ring = well->graphite ? &level_marks_focus_graphite : &level_marks_focus_blue;
            if (!NXTTigerCompositeRectCorner(ring, scale, rgb, stride, rows, 0, 0, stride, rows, 0, 0, stride, rows)) return false;
        }
    } else borderless(well, scale, rgb, stride, pad);
    if (well->drawSwatch) swatch(well, scale, rgb, stride, pad);
    return true;
}

bool NXTTigerRasterColorWell(int width, int height, bool bordered, bool enabled,
    bool active, bool focused, bool graphite, bool textured, double red, double green, double blue,
    double alpha, bool drawSwatch, bool deviceMark, int p, int q, const uint8_t *background, uint8_t *rgb)
{
    if (width < (bordered ? 6 : 4) || height < (bordered ? 10 : 4) || width > 4088 || height > 4088 ||
        !background || !rgb || !isfinite(red) || !isfinite(green) || !isfinite(blue) || !isfinite(alpha) ||
        red < 0 || red > 255 || green < 0 || green > 255 || blue < 0 || blue > 255 || alpha < 0 || alpha > 255) return false;
    /* Quartz rounds the continuous premultiplied ink once. Keep the original
     * components until after premultiplication, including fractional colors. */
    float coverage=(float)(alpha/255.)*255.f;
    float ink[3]={(float)(red/255.)*coverage,(float)(green/255.)*coverage,(float)(blue/255.)*coverage};
    int pad = NXTTigerColorWellExterior(bordered, focused);
    ColorWell well = {width, height, pad, bordered, enabled, active, focused, graphite, textured, drawSwatch, deviceMark,
        {(uint8_t)floorf(ink[0]+.5f),(uint8_t)floorf(ink[1]+.5f),(uint8_t)floorf(ink[2]+.5f),(uint8_t)floorf(coverage+.5f)}, background};
    return NXTTigerRasterLayer(width + 2 * pad, height + 2 * pad, 3, p, q, draw_well, &well, rgb);
}
