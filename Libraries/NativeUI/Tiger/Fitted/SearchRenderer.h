#ifndef NXT_TIGER_SEARCH_RENDERER_H
#define NXT_TIGER_SEARCH_RENDERER_H
#include <stdbool.h>
#include <stdint.h>

typedef struct { double x, y, width, height; } NXTTigerSearchRect;
typedef struct { double width, height; } NXTTigerSearchSize;

/* Layout is expressed in field-local, top-origin AppKit points. The
 * embedded button cells and field editor use these same rectangles. */
int NXTTigerSearchExterior(int height);
NXTTigerSearchRect NXTTigerSearchButtonRect(double width, double height, bool clear);
NXTTigerSearchRect NXTTigerSearchTextRect(double width, double height, double textHeight,
                                        bool search, bool clear, bool menu);
NXTTigerSearchSize NXTTigerSearchPreferred(double height, double textWidth, double textHeight,
                                          bool search, bool clear, bool menu);

/* Independently fitted bezel and button materials, composited at the native
 * rational backing scale. The ordinary AppKit editor supplies text and caret. */
bool NXTTigerRasterSearchField(int width, int height, int textHeight,
                               bool enabled, bool editable, bool menu,
                               bool search, bool clear, bool nonempty, bool pressed,
                               bool focused, bool graphite,
                               int p, int q, const uint8_t *background, uint8_t *rgb);
#endif
