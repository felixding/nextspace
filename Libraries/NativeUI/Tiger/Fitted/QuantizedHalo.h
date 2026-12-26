#ifndef NXT_TIGER_QUANTIZED_HALO_H
#define NXT_TIGER_QUANTIZED_HALO_H
#include "RoundedLayer.h"

/* At the logical grid, the focus outline uses a quantized separable triangle.
   At higher resolutions, use the continuous rounded-halo model. */
bool NXTTigerRasterQuantizedFocusHalo(const NXTTigerRoundedHalo *,
                                    const uint8_t *,int,int,double,uint8_t *);
#endif
