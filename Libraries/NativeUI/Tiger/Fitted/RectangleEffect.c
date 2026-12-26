#include "RectangleEffect.h"
#include <stdlib.h>

static int minimum(int a,int b){return a<b?a:b;}
static int maximum(int a,int b){return a>b?a:b;}

bool NXTTigerCompositeRectCorner(const NXTTigerCapProfile *profile,int scale,
    uint8_t *rgb,int canvasWidth,int canvasHeight,int x,int y,int width,int height,
    int clipX,int clipY,int clipWidth,int clipHeight)
{
    if(!profile||!rgb||scale<1||width<1||height<1)return false;
    int cw=profile->width*scale,ch=profile->height*scale;
    uint8_t *corner=malloc((size_t)cw*ch*4);
    if(!corner)return false;
    bool ok=NXTTigerPaintCapRaw(profile,profile->width,scale,corner);
    if(ok){
        int left=maximum(0,maximum(x,clipX)),top=maximum(0,maximum(y,clipY));
        int right=minimum(canvasWidth,minimum(x+width,clipX+clipWidth));
        int bottom=minimum(canvasHeight,minimum(y+height,clipY+clipHeight));
        for(int py=top;py<bottom;py++){
            int cy=minimum(ch-1,minimum(py-y,y+height-1-py));
            for(int px=left;px<right;px++){
                int cx=minimum(cw-1,minimum(px-x,x+width-1-px));
                const uint8_t *src=corner+4*((size_t)cy*cw+cx);
                uint8_t *dst=rgb+3*((size_t)py*canvasWidth+px);
                for(int c=0;c<3;c++)dst[c]=src[c]+dst[c]*(255-src[3])/255;
            }
        }
    }
    free(corner);return ok;
}
