/* Shared Tiger push-button measurements. GPL-2.0-or-later. */
#ifndef NXT_TIGER_PUSH_BUTTON_H
#define NXT_TIGER_PUSH_BUTTON_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

typedef struct {
  double x, y, width, height;
} NXTTigerRect;

typedef struct {
  double height, horizontalInset, faceHeight;
} NXTTigerButtonMetrics;

NXTTigerButtonMetrics NXTTigerPushButtonMetrics(bool small);
NXTTigerRect NXTTigerPushButtonFace(NXTTigerRect bounds, bool small);
NXTTigerRect NXTTigerPushButtonHitRect(NXTTigerRect bounds);

/* The cell is in logical points relative to the top-left pixel of the
 * destination. The image contains premultiplied RGBA in top-to-bottom order. */
typedef struct {
  NXTTigerRect cell;
  double scaleX, scaleY;
  bool small, enabled, accent, focused;
  double pulse;
} NXTTigerButtonRaster;

bool NXTTigerRasterPushButton(const NXTTigerButtonRaster *button,
                              size_t width, size_t height,
                              size_t stride, uint8_t *pixels);

/* Independently fitted ordinary Cancel face and vector caption. The output
 * includes three logical pixels of surrounding backing on every side. */
bool NXTTigerRasterFittedCancel(int width, int height, int numerator, int denominator,
                               const uint8_t *logicalBackground,
                               int pixelWidth, int pixelHeight, uint8_t *rgba);
bool NXTTigerRasterHeldCancel(int width, int height, int numerator, int denominator,
                             const uint8_t *logicalBackground,
                             int pixelWidth, int pixelHeight, uint8_t *rgba);
bool NXTTigerRasterDisabledCancel(int width, int height, int numerator, int denominator,
                                 const uint8_t *logicalBackground,
                                 int pixelWidth, int pixelHeight, uint8_t *rgba);
bool NXTTigerRasterFocusedCancel(int width, int height, int numerator, int denominator,
                                const uint8_t *logicalBackground,
                                int pixelWidth, int pixelHeight, uint8_t *rgba);
#endif
