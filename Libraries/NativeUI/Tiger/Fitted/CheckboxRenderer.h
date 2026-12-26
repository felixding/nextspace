#ifndef NXT_TIGER_CHECKBOX_RENDERER_H
#define NXT_TIGER_CHECKBOX_RENDERER_H
#include <stdbool.h>
#include <stdint.h>

bool NXTTigerRasterCheckbox(int state, bool held, bool enabled, bool focused, int p, int q,
                            const uint8_t *background, int width, int height, uint8_t *rgb);
bool NXTTigerChoiceLightBacking(const uint8_t *background,int count);
bool NXTTigerRasterRadioProfile(int profile,int state,int p,int q,const uint8_t *background,
                               int width,int height,uint8_t *rgb);
bool NXTTigerRasterRadio(int state,bool held,bool enabled,bool focused,bool active,int p,int q,
                        const uint8_t *background,int width,int height,uint8_t *rgb);
#endif
