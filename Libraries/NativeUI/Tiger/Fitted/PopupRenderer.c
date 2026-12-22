#include "PopupRenderer.h"
#include "CheckboxRenderer.h"
#include "popup_cap_parameters.h"
#include "popup_caption_layers.h"
#include <string.h>

const NXTTigerCaptionModel *NXTTigerPopupCaptionForTitle(const char *title)
{
    for(size_t i=0;title&&i<sizeof(popup_caption_models)/sizeof(popup_caption_models[0]);i++)
        if(strcmp(title,popup_caption_models[i].title)==0)return popup_caption_models+i;
    return NULL;
}

bool NXTTigerRasterPopupProfile(int profile,int width,int p,int q,const uint8_t *background,
                                const char *title,uint8_t ink,uint8_t *rgb)
{
    if(profile<0||(size_t)profile>=sizeof(popup_cap_profiles)/sizeof(popup_cap_profiles[0]))return false;
    const NXTTigerCaptionModel *caption=NXTTigerPopupCaptionForTitle(title);
    return NXTTigerRasterCap(popup_cap_profiles+profile,width,p,q,background,caption,13,7,ink,rgb);
}

bool NXTTigerRasterPopup(bool held,bool enabled,bool focused,bool active,int width,int p,int q,
                         const uint8_t *background,const char *title,uint8_t ink,uint8_t *rgb)
{
    if(!background)return false;
    int profile=enabled?(active?(focused?(held?6:5):(held?1:0)):(held?3:2)):4;
    if(NXTTigerChoiceLightBacking(background,width*32)){
        if(profile==0)profile=7;
        else if(profile==2)profile=8;
        else if(profile==5)profile=9;
        else if(profile==6)profile=10;
    }
    return NXTTigerRasterPopupProfile(profile,width,p,q,background,title,ink,rgb);
}
