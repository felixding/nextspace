#ifndef NXT_TIGER_DISCLOSURE_RENDERER_H
#define NXT_TIGER_DISCLOSURE_RENDERER_H
#include <stdbool.h>
#include <stdint.h>

/* AppKit's two stock bezel styles and its internal outline marker. */
enum { NXT_TIGER_OUTLINE_DISCLOSURE=0, NXT_TIGER_DISCLOSURE=5,
       NXT_TIGER_ROUNDED_DISCLOSURE=14 };

typedef struct { double x,y,width,height; } NXTTigerDisclosureRect;
typedef struct {
    NXTTigerDisclosureRect indicator, content;
} NXTTigerOutlineGeometry;

bool NXTTigerDisclosureNaturalSize(int style,int size,int *width,int *height);
bool NXTTigerOutlineLayout(double columnX,double columnWidth,double rowY,double extent,
    double spacingX,double spacingY,int level,double indentation,bool follows,NXTTigerOutlineGeometry *geometry);
/* The button bezel raster includes three logical points of exterior focus
 * damage on every side. The outline indicator uses its actual row cell. */
bool NXTTigerRasterDisclosure(int style,int width,int height,int size,int tint,int cell_tint,
    bool enabled,bool active,bool expanded,bool held,bool focused,int p,int q,
    const uint8_t *background,uint8_t *rgb);
#endif
