#include "TranslucentSurface.h"
#include <stddef.h>
#include <stdlib.h>
#include "compositor_dither.h"

static int minimum(int a,int b){return a<b?a:b;}
static int maximum(int a,int b){return a>b?a:b;}

/* Separable triangular convolution. Keep the intermediate quantizer explicit
 * so a flat mask and a partially covered mask share the same rounding. */
static void tent(const uint8_t *source,uint8_t *dest,int width,int height,
                 int radius,int opacity,bool vertical,int offset)
{
    unsigned area=radius*radius,shift=0;
    for(unsigned n=area;n>=4;n>>=1)shift++;
    unsigned unit=1u<<shift;
    unsigned denominator=area*1000;
    int extent=vertical?height:width,step=vertical?width:1;
    for(int y=0;y<height;y++)for(int x=0;x<width;x++) {
        if(y+offset>=height)continue;
        int center=vertical?y:x;
        const uint8_t *pixel=source+(size_t)y*width+x;
        unsigned sum=0;
        for(int tap=maximum(1-radius,-center);tap<minimum(radius,extent-center);tap++)
            sum+=pixel[tap*step]*(radius-abs(tap));
        unsigned scaled=(sum>>shift)*unit*(unsigned)opacity;
        dest[(size_t)(y+offset)*width+x]=(uint8_t)((scaled+denominator/2)/denominator);
    }
}

bool NXTTigerShadowMask(const uint8_t *alpha,int width,int height,
                        NXTTigerShadowProfile profile,uint8_t *shadow)
{
    if(!alpha||!shadow||width<=0||height<=0||profile.radius<1||profile.radius>64||
       profile.offset<0||profile.offset>height||profile.rim<0||profile.rim>8||
       profile.opacity<0||profile.opacity>1000||profile.threshold<0||profile.threshold>255)return false;
    size_t size=(size_t)width*height;
    uint8_t *horizontal=calloc(size,1);
    if(!horizontal)return false;
    tent(alpha,horizontal,width,height,profile.radius,profile.opacity,false,profile.offset);
    tent(horizontal,shadow,width,height,profile.radius,1000,true,0);
    free(horizontal);
    for(int y=0;y<height;y++)for(int x=0;x<width;x++) {
        size_t i=(size_t)y*width+x;
        unsigned rim=0;
        for(int yy=maximum(0,y-profile.rim);yy<=minimum(height-1,y+profile.rim);yy++)
            for(int xx=maximum(0,x-profile.rim);xx<=minimum(width-1,x+profile.rim);xx++)
                rim=maximum(rim,alpha[(size_t)yy*width+xx]);
        int attenuation=maximum(alpha[i]-profile.threshold,0);
        shadow[i]=(uint8_t)maximum(0,maximum(shadow[i],rim/4)-attenuation);
    }
    return true;
}

uint8_t NXTTigerCompositeChannel(uint8_t source,uint8_t alpha,uint8_t shadow,
                                 uint8_t background,uint8_t rank)
{
    if(alpha==255)return source;
    unsigned product=(256u-shadow)*(255u-alpha);
    unsigned keep=(product+(product>>8)+1)>>8;
    unsigned value=source+((background*keep+rank)>>8);
    return (uint8_t)minimum(value,255);
}

uint8_t NXTTigerDitherRank(int x,int y)
{
    return compositor_dither_ranks[(y&15)*16+(x&15)];
}
