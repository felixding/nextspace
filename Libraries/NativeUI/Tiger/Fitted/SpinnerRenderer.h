#ifndef NXT_TIGER_SPINNER_RENDERER_H
#define NXT_TIGER_SPINNER_RENDERER_H
#include <stdbool.h>
#include <stdint.h>

int NXTTigerSpinnerSize(int control_size);
int NXTTigerSpinnerPhase(unsigned centiseconds);
bool NXTTigerRasterSpinner(int width,int height,int size,bool active,int phase,int p,int q,
                           const uint8_t *background,uint8_t *rgb);
#endif
