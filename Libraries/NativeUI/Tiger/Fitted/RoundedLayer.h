#ifndef NXT_TIGER_ROUNDED_LAYER_H
#define NXT_TIGER_ROUNDED_LAYER_H
#include "CaptionLayer.h"
#define NXT_ROUNDED_EXACT_FIELDS 1077
#define NXT_ROUNDED_VISUAL_FIELDS 36

typedef struct {
    const double *exact;  /* four normalized premultiplied RGBA fields */
    const double *visual;
} NXTTigerRoundedProfile;

typedef struct {
    double kernel[5][3]; /* horizontally symmetric, logical-space convolution */
    double bias;
    uint8_t color[4];    /* premultiplied color at full coverage */
} NXTTigerRoundedHalo;

typedef struct {
    const char *name;
    const NXTTigerRoundedProfile *low,*high;
    const NXTTigerCaptionModel *caption;
    double caption_gray;
    const NXTTigerRoundedHalo *halo;
} NXTTigerRoundedVariant;

typedef struct {
    const char *title;
    int width,height;
    size_t variant_count;
    const NXTTigerRoundedVariant *variants;
} NXTTigerRoundedModel;

typedef struct NXTTigerRoundedFrame NXTTigerRoundedFrame;

/* Shared continuous geometry and premultiplied fitting endpoint. */
int NXTTigerRoundedFields(int width,int height,double *base,double *basis,double *visual);
bool NXTTigerRoundedProfileRaster(const NXTTigerRoundedProfile *,int,int,int,double,int,int,bool,uint8_t *);
bool NXTTigerRoundedHaloRaster(const NXTTigerRoundedHalo *,const uint8_t *,int,int,double,uint8_t *);

const NXTTigerRoundedModel *NXTTigerRoundedForTitle(const char *title);
const NXTTigerRoundedVariant *NXTTigerRoundedVariantNamed(const NXTTigerRoundedModel *,const char *name);
NXTTigerRoundedFrame *NXTTigerPrepareRoundedFrame(const NXTTigerRoundedModel *,const NXTTigerRoundedVariant *,
                                                int width,int height,int p,int q,const uint8_t *background);
bool NXTTigerDrawRoundedFrame(NXTTigerRoundedFrame *,int phase,int steps,uint8_t *rgb);
void NXTTigerReleaseRoundedFrame(NXTTigerRoundedFrame *);
#endif
