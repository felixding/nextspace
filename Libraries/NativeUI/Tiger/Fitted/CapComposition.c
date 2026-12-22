#include "CapComposition.h"
#include "hidpi/LayerRaster.h"
#include <stdlib.h>
#include <string.h>

typedef struct {
    const NXTTigerCapPlacement *layers;
    size_t count;
    const NXTTigerCapCaption *captions;
    size_t caption_count;
    int width,height;
    const uint8_t *background;
} Composition;

static void composite(uint8_t *rgb,int width,int height,const uint8_t *rgba,
                      int x,int y,int w,int h)
{
    for(int j=0;j<h;j++)for(int i=0;i<w;i++){
        if(x+i<0||x+i>=width||y+j<0||y+j>=height)continue;
        uint8_t *dst=rgb+3*((size_t)(y+j)*width+x+i);
        const uint8_t *src=rgba+4*((size_t)j*w+i);
        for(int c=0;c<3;c++)dst[c]=src[c]+dst[c]*(255-src[3])/255;
    }
}

static bool draw(void *opaque,int scale,uint8_t *rgb)
{
    const Composition *ctx=opaque;
    int w=ctx->width*scale,h=ctx->height*scale;
    for(int y=0;y<h;y++)for(int x=0;x<w;x++)
        memcpy(rgb+3*((size_t)y*w+x),ctx->background+3*((size_t)(y/scale)*ctx->width+x/scale),3);
    for(size_t i=0;i<ctx->count;i++){
        const NXTTigerCapPlacement *layer=ctx->layers+i;
        int lw=layer->width*scale,lh=layer->profile->height*scale;
        uint8_t *face=malloc((size_t)lw*lh*4);
        if(!face)return false;
        bool ok=NXTTigerPaintCapRaw(layer->profile,layer->width,scale,face);
        if(ok)composite(rgb,w,h,face,layer->x*scale,layer->y*scale,lw,lh);
        if(ok&&layer->halo){
            int inset=layer->halo_inset*scale,hw=lw+2*inset,hh=lh+2*inset;
            uint8_t *padded=calloc((size_t)hw*hh,4),*halo=malloc((size_t)hw*hh*4);
            ok=padded&&halo;
            if(ok){
                for(int y=0;y<lh;y++)
                    memcpy(padded+4*((size_t)(y+inset)*hw+inset),face+4*(size_t)y*lw,(size_t)lw*4);
                ok=NXTTigerRoundedHaloRaster(layer->halo,padded,hw,hh,scale,halo);
                if(ok)composite(rgb,w,h,halo,layer->x*scale-inset,layer->y*scale-inset,hw,hh);
            }
            free(padded);free(halo);
        }
        free(face);
        if(!ok)return false;
    }
    for(size_t i=0;i<ctx->caption_count;i++){
        const NXTTigerCapCaption *entry=ctx->captions+i;
        const NXTTigerCaptionModel *model=entry->model;
        int cw=model->width*scale,ch=model->height*scale;
        uint8_t *mask=malloc((size_t)cw*ch);
        if(!mask)return false;
        memset(mask,255,(size_t)cw*ch);
        bool ok=NXTTigerDrawCaptionMask(mask,cw,ch,scale,0,0,model->outline,
            model->segment_count,model->ends,model->glyph_count,model->gamma);
        if(ok)for(int y=0;y<ch;y++)for(int x=0;x<cw;x++){
            int dx=x+entry->x*scale,dy=y+entry->y*scale;
            if(dx<0||dx>=w||dy<0||dy>=h)continue;
            uint8_t *dst=rgb+3*((size_t)dy*w+dx);
            unsigned coverage=mask[(size_t)y*cw+x];
            for(int c=0;c<3;c++)dst[c]=(coverage*dst[c]+(255-coverage)*entry->ink)/255;
        }
        free(mask);
        if(!ok)return false;
    }
    return true;
}

bool NXTTigerRasterCapLayersWithCaptions(const NXTTigerCapPlacement *layers,size_t count,
                             const NXTTigerCapCaption *captions,size_t caption_count,
                             int width,int height,int p,int q,
                             const uint8_t *background,uint8_t *rgb)
{
    if(!layers||!count||!background||width<1||height<1)return false;
    for(size_t i=0;i<count;i++)
        if(!layers[i].profile||layers[i].width<1||layers[i].halo_inset<0)return false;
    for(size_t i=0;i<caption_count;i++)
        if(!captions||!captions[i].model)return false;
    Composition ctx={layers,count,captions,caption_count,width,height,background};
    return NXTTigerRasterLayer(width,height,3,p,q,draw,&ctx,rgb);
}


bool NXTTigerRasterCapLayers(const NXTTigerCapPlacement *layers,size_t count,
                             int width,int height,int p,int q,
                             const uint8_t *background,uint8_t *rgb)
{
    return NXTTigerRasterCapLayersWithCaptions(layers,count,NULL,0,width,height,p,q,background,rgb);
}
