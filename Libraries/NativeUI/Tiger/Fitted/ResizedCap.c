#include "ResizedCap.h"
#include "hidpi/LayerRaster.h"
#include <stdlib.h>

typedef struct {
    const NXTTigerCapProfile *profile;
    int width,height;
    const uint8_t *background;
} ResizeContext;

static int min_int(int a,int b){return a<b?a:b;}
static int max_int(int a,int b){return a>b?a:b;}

static bool draw_resized(void *opaque,int scale,uint8_t *rgb)
{
    const ResizeContext *ctx=opaque;
    int sw=ctx->profile->width*scale,sh=ctx->profile->height*scale;
    int dw=ctx->width*scale,dh=ctx->height*scale;
    uint8_t *source=malloc((size_t)sw*sh*4);
    if(!source)return false;
    if(!NXTTigerPaintCapRaw(ctx->profile,ctx->profile->width,scale,source)){
        free(source);return false;
    }
    // Exact separable box footprints over the independently generated field.
    // The complete premultiplied sample is integrated before source-over.
    uint64_t area=(uint64_t)sw*sh;
    for(int y=0;y<dh;y++){
        int y0=y*sh,y1=y0+sh;
        for(int x=0;x<dw;x++){
            int x0=x*sw,x1=x0+sw;
            uint64_t sums[4]={0,0,0,0};
            for(int sy=y0/dh;sy<=(y1-1)/dh;sy++){
                int wy=min_int(y1,(sy+1)*dh)-max_int(y0,sy*dh);
                for(int sx=x0/dw;sx<=(x1-1)/dw;sx++){
                    int wx=min_int(x1,(sx+1)*dw)-max_int(x0,sx*dw);
                    uint64_t weight=(uint64_t)wx*wy;
                    const uint8_t *pixel=source+4*((size_t)sy*sw+sx);
                    for(int c=0;c<4;c++)sums[c]+=weight*pixel[c];
                }
            }
            unsigned alpha=(unsigned)((sums[3]+area/2)/area);
            const uint8_t *paper=ctx->background+3*((size_t)(y/scale)*ctx->width+x/scale);
            uint8_t *pixel=rgb+3*((size_t)y*dw+x);
            for(int c=0;c<3;c++){
                unsigned color=(unsigned)((sums[c]+area/2)/area);
                pixel[c]=(uint8_t)(color+paper[c]*(255-alpha)/255);
            }
        }
    }
    free(source);return true;
}

bool NXTTigerRasterResizedCap(const NXTTigerCapProfile *profile,int width,int height,
                             int p,int q,const uint8_t *background,uint8_t *rgb)
{
    if(!profile||!background||!rgb||width<=0||height<=0||width>4096||height>4096)return false;
    ResizeContext context={profile,width,height,background};
    return NXTTigerRasterLayer(width,height,3,p,q,draw_resized,&context,rgb);
}
