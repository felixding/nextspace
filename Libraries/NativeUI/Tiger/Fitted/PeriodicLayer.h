#ifndef NXT_TIGER_PERIODIC_LAYER_H
#define NXT_TIGER_PERIODIC_LAYER_H
#include <stdbool.h>
#include <stdint.h>
typedef struct {
    int period;
    const double *coefficients;
} NXTTigerPeriodicLayer;
void NXTTigerPeriodicPixel(const NXTTigerPeriodicLayer *,double,uint8_t *);
bool NXTTigerRasterPeriodic(const NXTTigerPeriodicLayer *,int,int,int,int,const uint8_t *,uint8_t *);
void NXTTigerCompositePixel(uint8_t *,const uint8_t *);
#endif
