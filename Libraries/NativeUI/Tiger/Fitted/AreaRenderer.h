#ifndef NXT_TIGER_AREA_RENDERER_H
#define NXT_TIGER_AREA_RENDERER_H
#include <stdbool.h>
#include <stdint.h>

bool NXTTigerRasterTextArea(int width,int height,bool track,int caretX,int caretY,
    int p,int q,const uint8_t *background,uint8_t *rgb);
#endif
