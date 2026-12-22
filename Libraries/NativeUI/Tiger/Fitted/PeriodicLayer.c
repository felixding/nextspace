#include "PeriodicLayer.h"
#include "hidpi/LayerRaster.h"
#include <math.h>
#include <stddef.h>
#include <string.h>

void NXTTigerPeriodicPixel(const NXTTigerPeriodicLayer *model,double y,uint8_t *rgba)
{
    const double pi=3.14159265358979323846;
    double phase=fmod(y,model->period);
    if(phase<0)phase+=model->period;
    for(int c=0;c<4;c++) {
        double value=0;
        for(int i=0;i<model->period;i++)
            value+=model->coefficients[c*model->period+i]*cos(pi*i*phase/model->period);
        rgba[c]=(uint8_t)lround(fmin(255,fmax(0,value)));
    }
    for(int c=0;c<3;c++)if(rgba[c]>rgba[3])rgba[c]=rgba[3];
}

void NXTTigerCompositePixel(uint8_t *dest,const uint8_t *source)
{
    for(int c=0;c<4;c++)
        dest[c]=(uint8_t)(source[c]+(dest[c]*(255-source[3])+127)/255);
}

typedef struct {
    const NXTTigerPeriodicLayer *model;
    const uint8_t *paper;
    int width,height;
} PeriodicContext;

static bool draw(void *opaque,int scale,uint8_t *rgb)
{
    PeriodicContext *context=opaque;
    int width=context->width*scale,height=context->height*scale;
    for(int y=0;y<height;y++) {
        uint8_t source[4];
        NXTTigerPeriodicPixel(context->model,(y+.5)/scale,source);
        for(int x=0;x<width;x++) {
            uint8_t dest[4]={0,0,0,255};
            memcpy(dest,context->paper+3*((size_t)(y/scale)*context->width+x/scale),3);
            NXTTigerCompositePixel(dest,source);
            memcpy(rgb+3*((size_t)y*width+x),dest,3);
        }
    }
    return true;
}

bool NXTTigerRasterPeriodic(const NXTTigerPeriodicLayer *model,int width,int height,int p,int q,
                           const uint8_t *paper,uint8_t *rgb)
{
    if(!model||!model->coefficients||model->period<1||!paper)return false;
    PeriodicContext context={model,paper,width,height};
    return NXTTigerRasterLayer(width,height,3,p,q,draw,&context,rgb);
}
