#include "CaptionLayer.h"
#include "hidpi/LayerRaster.h"
#include <stdlib.h>
#include <string.h>
#include <caption_layers.h>

const NXTTigerCaptionModel *NXTTigerCaptionForTitle(const char *title)
{
    for(size_t i=0;title&&i<sizeof(caption_models)/sizeof(caption_models[0]);i++)
        if(strcmp(title,caption_models[i].title)==0)return caption_models+i;
    return NULL;
}

typedef struct {const NXTTigerCaptionModel *model;const uint8_t *background;} CaptionContext;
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
        output[i]=(unsigned)output[i]*context->background[(size_t)(y/scale)*model->width+x/scale]/255;
    }
    return true;
}

bool NXTTigerRasterCaption(const NXTTigerCaptionModel *model,int p,int q,
                          const uint8_t *background,uint8_t *output)
{
    if(!model||!background)return false;
    CaptionContext context={model,background};
    return NXTTigerRasterLayer(model->width,model->height,1,p,q,draw,&context,output);
}
