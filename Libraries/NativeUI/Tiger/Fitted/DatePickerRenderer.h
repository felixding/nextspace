#ifndef NXT_TIGER_DATE_PICKER_RENDERER_H
#define NXT_TIGER_DATE_PICKER_RENDERER_H

#include <stdbool.h>
#include <stdint.h>

typedef enum {
    NXTTigerDatePickerBack, NXTTigerDatePickerNext, NXTTigerDatePickerHome,
    NXTTigerDatePickerBackHeld, NXTTigerDatePickerNextHeld, NXTTigerDatePickerHomeHeld,
    NXTTigerDatePickerClockCenter
} NXTTigerDatePickerMark;

bool NXTTigerRasterDatePickerMark(int mark, int p, int q,
    const uint8_t *background, uint8_t *rgb);
/* Predict the stationary layer from opaque control geometry; actual drawings always check the full backdrop. */
void NXTTigerPrepareDatePickerClock(bool expandX,bool expandY,int p,int q,const uint8_t brush[3]);
bool NXTTigerRasterDatePickerClockFace(int p, int q,
    const uint8_t *background, uint8_t *rgb);
bool NXTTigerRasterDatePickerClockFaceInRect(bool expandX,bool expandY,int p,int q,
    const uint8_t *background,uint8_t *rgb);
/* Integrate clockwise angles in radians into an existing RGB device layer.
 * The origin is its upper left and the pivot uses native pixel coordinates. */
bool NXTTigerRasterDatePickerHands(double hour,double minute,double second,bool showSeconds,
    double scale,double x,double y,int width,int height,uint8_t *pixels);
bool NXTTigerRasterDatePickerMarkOverDevice(int mark,bool expandX,bool expandY,int p,int q,
    const uint8_t *deviceBackground,uint8_t *rgb);

bool NXTTigerDatePickerTextAdvance(const char *text,int size,bool bold,double *width);
/* Both RGB buffers contain width-by-height density-adjusted device pixels. */
bool NXTTigerRasterDatePickerText(const char *text,int size,bool bold,
    double origin,double baseline,bool roundAdvance,int width,int height,
    const uint8_t ink[3],int p,int q,const uint8_t *background,uint8_t *rgb);

#endif
