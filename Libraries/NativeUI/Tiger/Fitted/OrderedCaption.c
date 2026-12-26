#include "OrderedCaption.h"
#include "hidpi/LayerRaster.h"
#include <stdlib.h>
#include <string.h>

bool NXTTigerPaintOrderedCaption(const NXTTigerCaptionModel *model,uint8_t *rgb,int width,int height,int scale,
                                 NXTTigerCaptionRect label,NXTTigerCaptionRect clip,int orientation,bool enabled)
{
    if(!model||!rgb||width<1||height<1||scale<1||orientation<0||orientation>NXT_CAPTION_ROTATE_RIGHT)return false;
    if(model->width<1||model->height<1||label.width<1||label.height<1)return true;
    int w=model->width*scale,h=model->height*scale;
    int available=(orientation==NXT_CAPTION_HORIZONTAL?label.width:label.height)*scale;
    int limit=w<available?w:available;
    uint8_t *mask=malloc((size_t)w*h);
    if(!mask)return false;
    bool ok=true;
    size_t start=0;
    for(size_t glyph=0;ok&&glyph<model->glyph_count;glyph++){
        size_t end=model->ends[glyph];
        if(end<=start||end>model->segment_count){ok=false;break;}
        size_t segments=end-start;
        memset(mask,255,(size_t)w*h);
        ok=NXTTigerDrawCaptionMask(mask,w,h,scale,0,0,model->outline+start,segments,&segments,1,model->gamma);
        start=end;
        if(!ok)break;
        for(int y=0;y<h;y++)for(int x=0;x<limit;x++){
            int dx=x,dy=y;
            if(orientation==NXT_CAPTION_ROTATE_LEFT){dx=y;dy=label.height*scale-1-x;}
            else if(orientation==NXT_CAPTION_ROTATE_RIGHT){dx=label.width*scale-1-y;dy=x;}
            dx+=label.x*scale;dy+=label.y*scale;
            if(dx<0||dx>=width||dy<0||dy>=height||dx<clip.x*scale||dx>=(clip.x+clip.width)*scale||
               dy<clip.y*scale||dy>=(clip.y+clip.height)*scale)continue;
            unsigned remaining=mask[(size_t)y*w+x];
            uint8_t *dst=rgb+3*((size_t)dy*width+dx);
            for(int c=0;c<3;c++){
                unsigned retained=dst[c]*remaining;
                if(enabled)dst[c]=(uint8_t)(retained/255);
                else{
                    unsigned added=128*(255-remaining);
                    dst[c]=(uint8_t)((retained+(retained>>8)+added+(added>>8)+2)>>8);
                }
            }
        }
    }
    free(mask);return ok;
}

typedef struct {const NXTTigerCaptionModel *model;const uint8_t *background;} CaptionContext;
static bool draw(void *opaque,int scale,uint8_t *rgb)
{
    const CaptionContext *context=opaque;
    const NXTTigerCaptionModel *model=context->model;
    int w=model->width*scale,h=model->height*scale;
    for(int y=0;y<h;y++)for(int x=0;x<w;x++){
        uint8_t shade=context->background[(size_t)(y/scale)*model->width+x/scale];
        memset(rgb+3*((size_t)y*w+x),shade,3);
    }
    NXTTigerCaptionRect frame={0,0,model->width,model->height};
    return NXTTigerPaintOrderedCaption(model,rgb,w,h,scale,frame,frame,NXT_CAPTION_HORIZONTAL,true);
}

bool NXTTigerRasterOrderedCaption(const NXTTigerCaptionModel *model,int p,int q,const uint8_t *background,uint8_t *pixels)
{
    if(!model||!background||!pixels)return false;
    CaptionContext context={model,background};
    return NXTTigerRasterLayer(model->width,model->height,3,p,q,draw,&context,pixels);
}
