#ifndef NXT_TIGER_TOKEN_RENDERER_H
#define NXT_TIGER_TOKEN_RENDERER_H
#include <stdbool.h>
#include <stdint.h>
#include "CaptionLayer.h"

/* Heights are stock attachment points (17 regular, 14 small, 11 mini).
 * The join mask contains a round left end (1) and round right end (2). */
/* Independently fitted stock caption at this attachment height, if available. */
const NXTTigerCaptionModel *NXTTigerTokenCaptionModel(const char *title,int height);
bool NXTTigerRasterTokenAttachmentWithCaption(int width,int height,int state,int joined,bool menu,
    const NXTTigerCaptionModel *caption,int p,int q,const uint8_t *background,uint8_t *rgb);
bool NXTTigerRasterTokenAttachment(int width,int height,int state,int joined,bool menu,
    int p,int q,const uint8_t *background,uint8_t *rgb);
bool NXTTigerRasterTokenField(int width,int height,bool enabled,bool editable,int tint,
    int caretX,int caretY,int caretHeight,int p,int q,const uint8_t *background,uint8_t *rgb);

/* Common offline/installed registration entry point for either allocation. */
bool NXTTigerRasterTokenControl(int mode,int width,int height,int state,int joined,bool menu,
    bool enabled,bool editable,int tint,int caretX,int caretY,int caretHeight,
    const char *caption,int p,int q,const uint8_t *background,uint8_t *rgb);
#endif
