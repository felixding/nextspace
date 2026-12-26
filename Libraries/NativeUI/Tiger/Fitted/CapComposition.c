#include "CapComposition.h"
#include "hidpi/LayerRaster.h"
#include <stdlib.h>
#include <string.h>
#include <pthread.h>

typedef struct {
    const NXTTigerCapPlacement *layers;
    size_t count;
    const NXTTigerCapCaption *captions;
    size_t caption_count;
    int width,height;
    const uint8_t *background;
} Composition;

static void composite(uint8_t *rgb,int width,int height,const uint8_t *rgba,
                      int x,int y,int w,int h,const uint8_t *ink)
{
    for(int j=0;j<h;j++)for(int i=0;i<w;i++){
        if(x+i<0||x+i>=width||y+j<0||y+j>=height)continue;
        uint8_t *dst=rgb+3*((size_t)(y+j)*width+x+i);
        const uint8_t *src=rgba+4*((size_t)j*w+i);
        for(int c=0;c<3;c++)
            dst[c]=ink?(ink[c]*src[3]+dst[c]*(255-src[3]))/255:
                       src[c]+dst[c]*(255-src[3])/255;
    }
}

/* Evaluate one period and reuse its continuous samples. The second period
 * also gives the cap painter its ordinary periodic smoothing boundary. */
static bool repeat_tile(uint8_t *rgb,int w,int h,const NXTTigerCapPlacement *layer,int scale)
{
    int period=layer->profile->tile,tw=period*scale,th=layer->profile->height*scale;
    uint8_t *tile=malloc((size_t)(2*tw)*th*4);
    if(!tile)return false;
    bool ok=NXTTigerPaintCapRaw(layer->profile,2*period,scale,tile);
    if(ok){
        int offset=(layer->phase%period+period)%period*scale;
        int lw=layer->width*scale,ox=layer->x*scale,oy=layer->y*scale;
        for(int y=0;y<th;y++)for(int x=0;x<lw;x++){
            int dx=ox+x,dy=oy+y;
            if(dx<0||dx>=w||dy<0||dy>=h)continue;
            const uint8_t *src=tile+4*((size_t)y*2*tw+(x+offset)%tw);
            uint8_t *dst=rgb+3*((size_t)dy*w+dx);
            int coverage=255;
            if(layer->end_coverage&&x>=lw-scale){
                coverage=(layer->end_coverage+1)*scale-256*(x-(lw-scale))-1;
                if(coverage<0)coverage=0;
                else if(coverage>255)coverage=255;
            }
            unsigned alpha=(src[3]*coverage+254)/255;
            for(int c=0;c<3;c++)
                dst[c]=layer->straight_ink?(layer->ink[c]*alpha+dst[c]*(255-alpha))/255:
                    (src[c]*coverage+254)/255+dst[c]*(255-alpha)/255;
        }
    }
    free(tile);return ok;
}

/* The optical caps retain their outer edges when the original three-part
 * control is narrower than their combined width. Select the two outer slices
 * on the same continuous sampling grid before composing subsequent layers. */
static bool paint_cap(const NXTTigerCapProfile *profile,int width,int scale,uint8_t *pixels)
{
    int full=profile->left+profile->right;
    if(width>=full)return NXTTigerPaintCapRaw(profile,width,scale,pixels);
    int left=(width+1)/2;
    if(left>profile->left)left=profile->left;
    if(width-left>profile->right)left=width-profile->right;
    int right=width-left,source=full*scale,output=width*scale;
    size_t rows=(size_t)profile->height*scale;
    uint8_t *uncropped=malloc(rows*source*4);
    if(!uncropped)return false;
    bool ok=NXTTigerPaintCapRaw(profile,full,scale,uncropped);
    if(ok)for(size_t y=0;y<rows;y++){
        memcpy(pixels+y*output*4,uncropped+y*source*4,(size_t)left*scale*4);
        memcpy(pixels+(y*output+left*scale)*4,
               uncropped+(y*source+(full-right)*scale)*4,(size_t)right*scale*4);
    }
    free(uncropped);
    return ok;
}

typedef struct {
    const NXTTigerCapPlacement *layer;
    int scale;
    uint8_t *face;
    bool ok;
} CapPaint;

static void *paint_face(void *opaque)
{
    CapPaint *task=opaque;
    const NXTTigerCapPlacement *layer=task->layer;
    int w=layer->width*task->scale,h=layer->profile->height*task->scale;
    task->face=malloc((size_t)w*h*4);
    task->ok=task->face&&paint_cap(layer->profile,layer->width,task->scale,task->face);
    return NULL;
}

/* Material evaluation does not depend on the destination or on the other
 * layers. Prepare small stacks concurrently, then retain the normal
 * compositing order and integer alpha arithmetic. */
static void paint_faces(const Composition *ctx,int scale,CapPaint faces[5])
{
    pthread_t threads[5];bool launched[5]={false};
    int workers=0;
    for(size_t i=0;i<ctx->count;i++){
        const NXTTigerCapPlacement *layer=ctx->layers+i;
        if(layer->repeat_tile)continue;
        faces[i]=(CapPaint){layer,scale,NULL,false};
        if(i+1<ctx->count&&workers<3)
            launched[i]=pthread_create(threads+i,NULL,paint_face,faces+i)==0;
        if(launched[i])workers++;
        else paint_face(faces+i);
    }
    for(size_t i=0;i<ctx->count;i++)
        if(launched[i])pthread_join(threads[i],NULL);
}

static bool draw(void *opaque,int scale,uint8_t *rgb)
{
    const Composition *ctx=opaque;
    int w=ctx->width*scale,h=ctx->height*scale;
    for(int y=0;y<h;y++)for(int x=0;x<w;x++)
        memcpy(rgb+3*((size_t)y*w+x),ctx->background+3*((size_t)(y/scale)*ctx->width+x/scale),3);
    CapPaint faces[5]={0};
    bool parallel=scale>=3&&ctx->count>1&&ctx->count<=5&&(size_t)w*h>=32768&&(size_t)w*h<=1000000;
    if(parallel)paint_faces(ctx,scale,faces);
    bool valid=true;
    for(size_t i=0;valid&&i<ctx->count;i++){
        const NXTTigerCapPlacement *layer=ctx->layers+i;
        if(layer->repeat_tile){
            valid=repeat_tile(rgb,w,h,layer,scale);
            continue;
        }
        int lw=layer->width*scale,lh=layer->profile->height*scale;
        CapPaint task={layer,scale,NULL,false};
        if(parallel)task=faces[i];
        else paint_face(&task);
        uint8_t *face=task.face;
        bool ok=task.ok;
        if(ok)composite(rgb,w,h,face,layer->x*scale,layer->y*scale,lw,lh,layer->straight_ink?layer->ink:NULL);
        if(ok&&layer->halo){
            int inset=layer->halo_inset*scale,hw=lw+2*inset,hh=lh+2*inset;
            uint8_t *padded=calloc((size_t)hw*hh,4),*halo=malloc((size_t)hw*hh*4);
            ok=padded&&halo;
            if(ok){
                for(int y=0;y<lh;y++)
                    memcpy(padded+4*((size_t)(y+inset)*hw+inset),face+4*(size_t)y*lw,(size_t)lw*4);
                ok=NXTTigerRoundedHaloRaster(layer->halo,padded,hw,hh,scale,halo);
                if(ok)composite(rgb,w,h,halo,layer->x*scale-inset,layer->y*scale-inset,hw,hh,NULL);
            }
            free(padded);free(halo);
        }
        if(!parallel)free(face);
        valid=ok;
    }
    if(parallel)for(size_t i=0;i<ctx->count;i++)free(faces[i].face);
    if(!valid)return false;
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
    if((count&&!layers)||(!count&&!caption_count)||!background||width<1||height<1)return false;
    for(size_t i=0;i<count;i++)
        if(!layers[i].profile||layers[i].width<1||layers[i].halo_inset<0||
           layers[i].end_coverage<0||layers[i].end_coverage>254||
           (layers[i].end_coverage&&!layers[i].repeat_tile)||
           (layers[i].repeat_tile&&(layers[i].profile->left||layers[i].profile->right||
             layers[i].profile->tile<1||layers[i].halo)))return false;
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
