#ifndef NXT_TIGER_COVERAGE_TRANSFER_H
#define NXT_TIGER_COVERAGE_TRANSFER_H
#include <stdbool.h>
#include <stdint.h>

typedef struct {
    int degree;
    const double *coefficients;
} NXTTigerCoverageTransfer;

uint8_t NXTTigerCoverageValue(const NXTTigerCoverageTransfer *,uint8_t);
bool NXTTigerRasterCoverage(const NXTTigerCoverageTransfer *,int,int,int,int,
                           const uint8_t *,const uint8_t *,uint8_t *);
#endif
