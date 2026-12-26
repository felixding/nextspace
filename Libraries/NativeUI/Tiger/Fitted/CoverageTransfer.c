#include "CoverageTransfer.h"
#include "hidpi/LayerRaster.h"
#include <math.h>
#include <stddef.h>

uint8_t NXTTigerCoverageValue(const NXTTigerCoverageTransfer *model,uint8_t coverage)
{
    double x=coverage/255.,value=0,power=x;
    for(int i=0;i<model->degree;i++){value+=model->coefficients[i]*power;power*=x;}
    return (uint8_t)lround(fmin(coverage,fmax(0,value)));
}

typedef struct {
    const NXTTigerCoverageTransfer *transfer;
    int width,height;
    const uint8_t *coverage,*paper;
} CoverageContext;

static bool draw(void *opaque,int scale,uint8_t *rgb)
{
    CoverageContext *context=opaque;
    int w=context->width*scale,h=context->height*scale;
    for(int y=0;y<h;y++)for(int x=0;x<w;x++){
        size_t index=(size_t)(y/scale)*context->width+x/scale;
        unsigned alpha=context->coverage[index];
        unsigned light=NXTTigerCoverageValue(context->transfer,alpha);
        for(int c=0;c<3;c++)rgb[3*((size_t)y*w+x)+c]=
            (uint8_t)(light+(context->paper[3*index+c]*(255-alpha)+127)/255);
    }
    return true;
}

bool NXTTigerRasterCoverage(const NXTTigerCoverageTransfer *transfer,int w,int h,int p,int q,
                           const uint8_t *coverage,const uint8_t *paper,uint8_t *rgb)
{
    if(!transfer||!coverage||!paper||!rgb)return false;
    CoverageContext context={transfer,w,h,coverage,paper};
    return NXTTigerRasterLayer(w,h,3,p,q,draw,&context,rgb);
}
