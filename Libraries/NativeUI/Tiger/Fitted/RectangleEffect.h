#ifndef NXT_TIGER_RECTANGLE_EFFECT_H
#define NXT_TIGER_RECTANGLE_EFFECT_H
#include "CapLayer.h"

/* A fitted optical corner extended along the straight sides of a rectangle. */
bool NXTTigerCompositeRectCorner(const NXTTigerCapProfile *,int scale,
    uint8_t *rgb,int canvasWidth,int canvasHeight,int x,int y,int width,int height,
    int clipX,int clipY,int clipWidth,int clipHeight);
#endif
