#ifndef NXT_TIGER_ORDERED_CAPTION_H
#define NXT_TIGER_ORDERED_CAPTION_H
#include "CaptionLayer.h"

typedef struct { int x,y,width,height; } NXTTigerCaptionRect;
enum { NXT_CAPTION_HORIZONTAL, NXT_CAPTION_ROTATE_LEFT, NXT_CAPTION_ROTATE_RIGHT };

/* Paint individually quantized glyphs in their measured drawing order. */
bool NXTTigerPaintOrderedCaption(const NXTTigerCaptionModel *,uint8_t *,int,int,int,
                                 NXTTigerCaptionRect,NXTTigerCaptionRect,int,bool);
bool NXTTigerRasterOrderedCaption(const NXTTigerCaptionModel *,int,int,const uint8_t *,uint8_t *);
#endif
