#ifndef NXT_TIGER_FIELD_RENDERER_H
#define NXT_TIGER_FIELD_RENDERER_H
#include <stdbool.h>
#include <stdint.h>

bool NXTTigerRasterField(int width,bool enabled,bool editable,bool focused,int caretX,
                         int numerator,int denominator,const uint8_t *background,uint8_t *rgb);
#endif
