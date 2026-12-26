#ifndef NXT_TIGER_CHECKBOX_FOCUS_H
#define NXT_TIGER_CHECKBOX_FOCUS_H
#include <stdbool.h>
#include <stdint.h>
/* The regular switch's exterior has three logical pixels of drawing space. */
bool NXTTigerRasterCheckboxFocus(int state,int p,int q,const uint8_t *background,uint8_t *rgb);
bool NXTTigerRasterRadioFocus(int state,int p,int q,const uint8_t *background,uint8_t *rgb);
#endif
