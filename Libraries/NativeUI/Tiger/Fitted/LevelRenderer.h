#ifndef NXT_TIGER_LEVEL_RENDERER_H
#define NXT_TIGER_LEVEL_RENDERER_H
#include <stdbool.h>
#include <stdint.h>

int NXTTigerLevelHeight(int style);
int NXTTigerLevelTickSpace(int count,int major);
int NXTTigerLevelWidth(int style,double width,double minimum,double maximum,int rankWidth);
void NXTTigerLevelTick(int width,int height,int count,int major,bool above,int index,
                       int *x,int *y,int *w,int *h);
bool NXTTigerRasterLevel(int width,int height,int style,double minimum,double maximum,
    double value,double warning,double critical,int ticks,int major,bool above,bool highlighted,
    bool focused,bool graphite,int windowX,int rankWidth,int rankHeight,bool custom,
    int p,int q,const uint8_t *background,uint8_t *rgb);
#endif
