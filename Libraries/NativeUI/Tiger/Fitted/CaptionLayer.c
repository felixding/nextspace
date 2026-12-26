#include "CaptionLayer.h"
#include "hidpi/LayerRaster.h"
#include <stdlib.h>
#include <string.h>
#include <caption_layers.h>
#if __has_include(<radio_caption_layers.h>)
#include <radio_caption_layers.h>
#endif

const NXTTigerCaptionModel *NXTTigerCaptionForTitle(const char *title)
{
    for(size_t i=0;title&&i<sizeof(caption_models)/sizeof(caption_models[0]);i++)
        if(strcmp(title,caption_models[i].title)==0)return caption_models+i;
#if __has_include(<radio_caption_layers.h>)
    for(size_t i=0;title&&i<sizeof(radio_caption_models)/sizeof(radio_caption_models[0]);i++)
        if(strcmp(title,radio_caption_models[i].title)==0)return radio_caption_models+i;
#endif
    return NULL;
}

typedef struct {const NXTTigerCaptionModel *model;const uint8_t *background;uint8_t ink;} CaptionContext;
static bool draw(void *opaque,int scale,uint8_t *output)
{
    CaptionContext *context=opaque;
    const NXTTigerCaptionModel *model=context->model;
    int w=model->width*scale,h=model->height*scale;
    memset(output,255,(size_t)w*h);
    if(!NXTTigerDrawCaptionMask(output,w,h,scale,0,0,model->outline,model->segment_count,
                               model->ends,model->glyph_count,model->gamma))return false;
    for(int y=0;y<h;y++)for(int x=0;x<w;x++) {
        size_t i=(size_t)y*w+x;
        unsigned coverage=output[i];
        unsigned paper=context->background[(size_t)(y/scale)*model->width+x/scale];
        output[i]=(coverage*paper+(255-coverage)*context->ink)/255;
    }
    return true;
}

bool NXTTigerRasterCaptionTint(const NXTTigerCaptionModel *model,int p,int q,
                              const uint8_t *background,uint8_t ink,uint8_t *output)
{
    if(!model||!background)return false;
    CaptionContext context={model,background,ink};
    return NXTTigerRasterLayer(model->width,model->height,1,p,q,draw,&context,output);
}

bool NXTTigerRasterCaption(const NXTTigerCaptionModel *model,int p,int q,
                          const uint8_t *background,uint8_t *output)
{
    return NXTTigerRasterCaptionTint(model,p,q,background,0,output);
}
