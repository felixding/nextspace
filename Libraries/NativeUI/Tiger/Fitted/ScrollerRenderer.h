#ifndef NXT_TIGER_SCROLLER_RENDERER_H
#define NXT_TIGER_SCROLLER_RENDERER_H
#include <stdbool.h>
#include <stdint.h>

typedef struct {int start,length;} NXTTigerScrollerInterval;

/* The regular 15-point scroller uses the original AppKit part numbering. */
NXTTigerScrollerInterval NXTTigerScrollerPart(int length,bool enabled,float value,float proportion,int part);
bool NXTTigerRasterScroller(int length,bool horizontal,bool enabled,bool active,
    float value,float proportion,int pressedPart,int p,int q,const uint8_t *background,uint8_t *rgb);
#endif
