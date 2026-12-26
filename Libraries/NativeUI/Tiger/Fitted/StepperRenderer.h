#ifndef NXT_TIGER_STEPPER_RENDERER_H
#define NXT_TIGER_STEPPER_RENDERER_H
#include <stdbool.h>
#include <stdint.h>

int NXTTigerStepperWidth(int size);
int NXTTigerStepperHeight(int size);
/* Size: regular, small or mini. State: idle, increment, decrement, disabled. */
bool NXTTigerRasterStepper(int size,bool graphite,int state,int p,int q,
                           const uint8_t *background,uint8_t *rgb);
#endif
