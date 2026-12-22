#ifndef NXT_TIGER_POPUP_RENDERER_H
#define NXT_TIGER_POPUP_RENDERER_H
#include "CapLayer.h"
const NXTTigerCaptionModel *NXTTigerPopupCaptionForTitle(const char *title);
bool NXTTigerRasterPopupProfile(int profile,int width,int p,int q,const uint8_t *background,
                                const char *title,uint8_t ink,uint8_t *rgb);
bool NXTTigerRasterPopup(bool held,bool enabled,bool focused,bool active,int width,int p,int q,
                         const uint8_t *background,const char *title,uint8_t ink,uint8_t *rgb);
#endif
