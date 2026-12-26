#include "QuantizedHalo.h"
#include <stdlib.h>

static bool covered(const uint8_t *rgba,int w,int h,int x,int y)
{
    return x>=0&&x<w&&y>=0&&y<h&&rgba[4*((size_t)y*w+x)+3]>=127;
}

static unsigned pixel(const uint8_t *image,int w,int h,int x,int y)
{
    return x>=0&&x<w&&y>=0&&y<h?image[(size_t)y*w+x]:0;
}

/* The independently measured triangle has weights .11, .67/3, 1/3,
   .67/3, .11. Round each contribution to quarters, including the two
   symmetric halves of the central contribution, then round the sum. */
static unsigned triangle(unsigned a,unsigned b,unsigned c,unsigned d,unsigned e)
{
    unsigned sum=(11*a+12)/25+(67*b+37)/75+2*((2*c+1)/3)+(67*d+37)/75+(11*e+12)/25;
    unsigned value=(sum+2)/4;
    return value>255?255:value;
}

bool NXTTigerRasterQuantizedFocusHalo(const NXTTigerRoundedHalo *halo,
                                    const uint8_t *rgba,int w,int h,double scale,
                                    uint8_t *output)
{
    if(scale!=1)return NXTTigerRoundedHaloRaster(halo,rgba,w,h,scale,output);
    if(!halo||!rgba||!output||w<=0||h<=0||(size_t)w>SIZE_MAX/(size_t)h/4)return false;
    size_t n=(size_t)w*h;
    uint8_t *buffers=malloc(2*n);
    if(!buffers)return false;
    uint8_t *edge=buffers,*horizontal=buffers+n;
    for(int y=0;y<h;y++)for(int x=0;x<w;x++){
        bool exterior=!covered(rgba,w,h,x,y)&&
            (covered(rgba,w,h,x-1,y)||covered(rgba,w,h,x+1,y)||
             covered(rgba,w,h,x,y-1)||covered(rgba,w,h,x,y+1));
        edge[(size_t)y*w+x]=exterior?255:0;
    }
    for(int y=0;y<h;y++)for(int x=0;x<w;x++){
        horizontal[(size_t)y*w+x]=(uint8_t)triangle(pixel(edge,w,h,x-2,y),
            pixel(edge,w,h,x-1,y),pixel(edge,w,h,x,y),pixel(edge,w,h,x+1,y),
            pixel(edge,w,h,x+2,y));
    }
    for(int y=0;y<h;y++)for(int x=0;x<w;x++){
        unsigned value=3*triangle(pixel(horizontal,w,h,x,y-2),pixel(horizontal,w,h,x,y-1),
            pixel(horizontal,w,h,x,y),pixel(horizontal,w,h,x,y+1),pixel(horizontal,w,h,x,y+2));
        unsigned mask=value>255?255:value;
        size_t i=4*((size_t)y*w+x);
        for(int c=0;c<4;c++)output[i+c]=(uint8_t)((mask*halo->color[c]+254)/255);
    }
    free(buffers);
    return true;
}
