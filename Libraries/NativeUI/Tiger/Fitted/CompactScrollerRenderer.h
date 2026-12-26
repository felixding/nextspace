#ifndef NXT_TIGER_COMPACT_SCROLLER_RENDERER_H
#define NXT_TIGER_COMPACT_SCROLLER_RENDERER_H
#include "ScrollerRenderer.h"

/* The compact vertical stock scroller has an 11-point natural width. */
NXTTigerScrollerInterval NXTTigerCompactScrollerPart(int length,bool enabled,float value,float proportion,int part);
bool NXTTigerRasterCompactScroller(int length,bool enabled,bool active,int tint,float value,float proportion,
    int pressedPart,int p,int q,const uint8_t *background,uint8_t *rgb);
#endif
