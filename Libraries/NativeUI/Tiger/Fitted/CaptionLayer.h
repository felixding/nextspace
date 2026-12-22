#ifndef NXT_TIGER_CAPTION_LAYER_H
#define NXT_TIGER_CAPTION_LAYER_H
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
typedef struct {double x,y;} NXTTigerCaptionPoint;
typedef struct {NXTTigerCaptionPoint a,b,c;bool line;} NXTTigerCaptionSegment;
typedef struct {
    const char *title;
    int width,height;
    const NXTTigerCaptionSegment *outline;
    size_t segment_count;
    const size_t *ends;
    size_t glyph_count;
    double gamma;
} NXTTigerCaptionModel;
const NXTTigerCaptionModel *NXTTigerCaptionForTitle(const char *title);
bool NXTTigerRasterCaption(const NXTTigerCaptionModel *model,int p,int q,
                          const uint8_t *background,uint8_t *output);
bool NXTTigerRasterCaptionTint(const NXTTigerCaptionModel *model,int p,int q,
                              const uint8_t *background,uint8_t ink,uint8_t *output);
bool NXTTigerDrawCaptionMask(uint8_t *,int,int,double,double,double,
                            const NXTTigerCaptionSegment *,size_t,const size_t *,size_t,double);
#endif
