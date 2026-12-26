#ifndef NXT_TIGER_SEGMENT_RENDERER_H
#define NXT_TIGER_SEGMENT_RENDERER_H
#include "CaptionLayer.h"
enum {NXT_SEGMENT_SELECTED=1,NXT_SEGMENT_HELD=2,NXT_SEGMENT_DISABLED=4};
typedef struct {
    int width;
    unsigned flags;
    const NXTTigerCaptionModel *caption;
} NXTTigerSegment;
const NXTTigerCaptionModel *NXTTigerSegmentCaptionForTitle(const char *title);
bool NXTTigerRasterSegments(const NXTTigerSegment *,size_t count,bool active,int focus,
                            int p,int q,const uint8_t *background,uint8_t *rgb);
#endif
