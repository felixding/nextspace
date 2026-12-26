#ifndef NXT_TIGER_PROGRESS_RENDERER_H
#define NXT_TIGER_PROGRESS_RENDERER_H
#include <stdbool.h>
#include <stdint.h>

int NXTTigerProgressHeight(int control_size);
int NXTTigerProgressPhase(bool busy, unsigned centiseconds);
float NXTTigerProgressFraction(double minimum,double maximum,double value);
bool NXTTigerRasterProgress(int width,int size,bool active,bool graphite,bool busy,
                            double fraction,int phase,int p,int q,
                            const uint8_t *background,uint8_t *rgb);
#endif
