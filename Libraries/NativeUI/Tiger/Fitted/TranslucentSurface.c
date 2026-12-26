#include "TranslucentSurface.h"
#include <stddef.h>
#include <stdlib.h>
#include <string.h>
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
        if(y+offset<0||y+offset>=height)continue;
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
       profile.offset<-height||profile.offset>height||profile.rim<0||profile.rim>8||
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

bool NXTTigerRectangularShadowMask(const uint8_t *alpha,int width,int height,
                                   NXTTigerShadowProfile profile,uint8_t *shadow)
{
    if(!alpha||!shadow||width<=0||height<=0||profile.radius<1||profile.radius>64||
       (size_t)height>SIZE_MAX/(size_t)width)return false;
    int left=width,top=height,right=-1,bottom=-1;
    for(int y=0;y<height;y++)for(int x=0;x<width;x++) {
        if(!alpha[(size_t)y*width+x])continue;
        left=minimum(left,x);right=maximum(right,x);
        top=minimum(top,y);bottom=maximum(bottom,y);
    }
    if(right<left){memset(shadow,0,(size_t)width*height);return true;}
    int radius=profile.radius;
    int removed_width=maximum(0,right-left-2*radius);
    int removed_height=maximum(0,bottom-top-2*radius);
    if(!removed_width&&!removed_height)return NXTTigerShadowMask(alpha,width,height,profile,shadow);
    int compact_width=width-removed_width,compact_height=height-removed_height;
    int center_x=left+radius,center_y=top+radius;
    size_t size=(size_t)compact_width*compact_height;
    uint8_t *paper=malloc(size),*blurred=malloc(size);
    if(!paper||!blurred){free(paper);free(blurred);return false;}
    /* The blur is evaluated on the two radius-wide caps and their shared
     * center sample. Retain the original outer margins and boundary alpha. */
    for(int y=0;y<compact_height;y++)for(int x=0;x<compact_width;x++) {
        int sx=x+(x>center_x?removed_width:0);
        int sy=y+(y>center_y?removed_height:0);
        paper[(size_t)y*compact_width+x]=alpha[(size_t)sy*width+sx];
    }
    bool valid=NXTTigerShadowMask(paper,compact_width,compact_height,profile,blurred);
    if(valid)for(int y=0;y<height;y++)for(int x=0;x<width;x++) {
        int sx=x<=center_x?x:maximum(center_x,x-removed_width);
        int sy=y<=center_y?y:maximum(center_y,y-removed_height);
        shadow[(size_t)y*width+x]=blurred[(size_t)sy*compact_width+sx];
    }
    free(paper);free(blurred);return valid;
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

/* The non-unit window-opacity path blends scaled channel integers at
 * 13-bit precision and quantizes to ten bits before the final ordered dither.
 * Derive both conversions arithmetically; no color table is required. */
static unsigned expandChannel(uint8_t component)
{
    return (component*8192u+127u)/255u;
}

uint8_t NXTTigerCompositeFadedChannel(uint8_t source,uint8_t alpha,uint8_t shadow,
                                      uint8_t background,uint8_t rank,uint32_t opacity)
{
    if(opacity==0)return background;
    if(opacity>65536)opacity=65536;
    unsigned sourceValue=(expandChannel(source)*opacity)>>16;
    unsigned sourceAlpha=(expandChannel(alpha)*opacity)>>16;
    unsigned shadowAlpha=(expandChannel(shadow)*opacity)>>16;
    unsigned retained=(expandChannel(background)*(8192u-shadowAlpha))>>13;
    unsigned value=sourceValue+((retained*(8192u-sourceAlpha))>>13);
    unsigned packed=(value>>3)*255u/4u;
    return (uint8_t)minimum((packed+rank)>>8,255);
}

static void fadeSpan(const uint8_t *alpha,const uint8_t *shadow,int width,
                     int first,int last,int baseLeft,int baseRight,NXTTigerFadeSpan *spans)
{
    int firstPixel=width,lastPixel=-1,firstRow=last,lastRow=-1;
    for(int y=first;y<last;y++)for(int x=0;x<width;x++) {
        size_t i=(size_t)y*width+x;
        if(!alpha[i]&&!shadow[i])continue;
        firstPixel=minimum(firstPixel,x);lastPixel=maximum(lastPixel,x);
        firstRow=minimum(firstRow,y);lastRow=maximum(lastRow,y);
    }
    if(lastPixel<firstPixel)return;
    /* The outer shadow remains allocated at whole four-pixel band boundaries.
     * The dither's x phase is retained from the undisplaced layer origin. */
    int left=maximum(0,baseLeft+maximum(0,firstPixel-baseLeft)/4*4);
    int right=minimum(width,baseRight-maximum(0,baseRight-1-lastPixel)/4*4);
    for(int y=firstRow;y<=lastRow;y++)spans[y]=(NXTTigerFadeSpan){left,right,baseLeft-left};
}

bool NXTTigerFadedShadowSpans(const uint8_t *alpha,const uint8_t *shadow,
                              int width,int height,int radius,NXTTigerFadeSpan *spans)
{
    if(!alpha||!shadow||!spans||width<=0||height<=0||radius<1||radius>64)return false;
    memset(spans,0,(size_t)height*sizeof(*spans));
    int left=width,right=-1,top=height,bottom=-1;
    for(int y=0;y<height;y++)for(int x=0;x<width;x++)if(alpha[(size_t)y*width+x]) {
        left=minimum(left,x);right=maximum(right,x);
        top=minimum(top,y);bottom=maximum(bottom,y);
    }
    if(right<left)return true;
    int baseLeft=left-radius,baseRight=right+1+radius;
    fadeSpan(alpha,shadow,width,top,bottom+1,baseLeft,baseRight,spans);
    for(int y=top;y>0;y-=4)
        fadeSpan(alpha,shadow,width,maximum(0,y-4),y,baseLeft,baseRight,spans);
    for(int y=bottom+1;y<height;y+=4)
        fadeSpan(alpha,shadow,width,y,minimum(height,y+4),baseLeft,baseRight,spans);
    return true;
}

uint8_t NXTTigerDitherRank(int x,int y)
{
    return compositor_dither_ranks[(y&15)*16+(x&15)];
}
