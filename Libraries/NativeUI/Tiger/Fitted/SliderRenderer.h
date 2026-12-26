#ifndef NXT_TIGER_SLIDER_RENDERER_H
#define NXT_TIGER_SLIDER_RENDERER_H
#include <stdbool.h>
#include <stdint.h>
bool NXTTigerRasterSlider(int track_width,int thumb_position,bool enabled,bool held,
                          bool active,bool focused,int p,int q,const uint8_t *background,uint8_t *rgb);
#endif
