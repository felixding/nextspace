#ifndef NXT_TIGER_FIELD_RENDERER_H
#define NXT_TIGER_FIELD_RENDERER_H
#include <stdbool.h>
#include <stdint.h>

bool NXTTigerRasterField(int width,bool enabled,bool editable,bool focused,int caretX,
                         int numerator,int denominator,const uint8_t *background,uint8_t *rgb);

/* The native secure editor supplies only echo length, selection and viewport.
 * The renderer has no access to the text of a credential. */
enum { NXTFieldSquare, NXTFieldRounded, NXTFieldLine, NXTFieldPlain, NXTFieldTransparent };
double NXTTigerSecureBulletAdvance(void);
bool NXTTigerRasterSecureField(int width,int height,bool enabled,bool editable,
    bool focused,bool graphite,bool active,bool selected,bool caret,int count,
    bool echo,int scroll,int capsX,int points,int edge,int alignment,int ink,int fill,
    int numerator,int denominator,const uint8_t *background,uint8_t *rgb);
bool NXTTigerRasterSizedField(int width,int height,bool enabled,bool editable,
    bool focused,bool graphite,int caretX,int numerator,int denominator,
    const uint8_t *background,uint8_t *rgb);
#endif
