#ifndef NXT_TIGER_ROUNDED_FILL_H
#define NXT_TIGER_ROUNDED_FILL_H
#include <stdbool.h>
#include <stdint.h>

/* Independent AppKit-style rounded fill and an optional horizontal clip.
 * Geometry is in the allocation's top-left logical coordinate system. Both
 * RGB buffers contain the requested native device allocation. */
bool NXTTigerRasterRoundedFillOverDevice(double x,double y,double width,double height,double radius,
    double clipLeft,double clipRight,int allocationWidth,int allocationHeight,int p,int q,
    const uint8_t ink[3],const uint8_t *deviceBackground,uint8_t *rgb);

/* The same fill over a logical RGB substrate, for registered material fitting. */
bool NXTTigerRasterRoundedFill(double x,double y,double width,double height,double radius,
    double clipLeft,double clipRight,int red,int green,int blue,int allocationWidth,int allocationHeight,
    int p,int q,const uint8_t *background,uint8_t *rgb);

#endif
