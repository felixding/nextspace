#include "LevelRenderer.h"
#include "RectangleEffect.h"
#include "hidpi/LayerRaster.h"
#include "level_marks_cap_parameters.h"
#include <math.h>
#include <stdlib.h>
#include <string.h>

static int minimum_int(int a,int b){return a<b?a:b;}
static int maximum_int(int a,int b){return a>b?a:b;}
static double clamp(double n,double a,double b){return fmin(b,fmax(a,n));}
static int divisions(double minimum,double maximum)
{
    return (int)clamp(floor(maximum-minimum+.5),0,4096);
}

int NXTTigerLevelHeight(int style)
{
    static const int heights[]={12,16,18,13};
    return style>=0&&style<4?heights[style]:0;
}

int NXTTigerLevelTickSpace(int count,int major)
{
    return count>0?(major>0?7:4):0;
}

int NXTTigerLevelWidth(int style,double width,double minimum,double maximum,int rankWidth)
{
    int count=divisions(minimum,maximum);
    if(style==2&&count>0){
        int block=(int)floor((width-(count-1))/count+.5);
        return maximum_int(0,count*block+count-1);
    }
    if(style==3)return count*rankWidth;
    return (int)lround(width);
}

void NXTTigerLevelTick(int width,int height,int count,int major,bool above,int index,
                       int *x,int *y,int *w,int *h)
{
    major=minimum_int(major,count);
    bool large;
    if(count==1){
        large=major==1;
        *x=(int)floor(width/2.-(large?3:2)+.5);
    }else{
        float group=(float)index*(major-1)/(count-1);
        large=major>0&&group==floorf(group);
        float spacing=(float)(width-(major>1?3:1))/(count-1);
        *x=(int)floorf(index*spacing+.5f);
    }
    *w=large?3:1;*h=large?7:4;
    *y=major>0&&!large&&count>1?3:0;
    if(!above)*y=height-*y-*h;
}

typedef struct {
    int width,height,style,ticks,major,windowX,rankWidth,rankHeight;
    bool above,highlighted,focused,graphite,custom;
    double minimum,maximum,value,warning,critical;
    const uint8_t *background;
} Level;

static int palette_for_value(const Level *ctx)
{
    double v=ctx->value,w=ctx->warning,c=ctx->critical;
    if((w<c&&v>=c)||(c<w&&v<=c))return 3;
    if((w<=v&&v<c)||(c<v&&v<=w))return 2;
    return 1;
}

static void capacity_row(double t,int palette,uint8_t *rgb)
{
    static const double palettes[4][3]={
        {0.,.82,.12},{.255,.78,.18},{.139,.87,.18},{0.,.87,.18}
    };
    const double pi=3.14159265358979323846;
    static const int offsets[]={5,3,1};
    t=floor(t*4096.)/4096.;
    double angle=(t-.07)*2*pi;
    double saturation=palette?-.4*sin(1.5*angle)*exp(-1.6*t)+.5+.14*t:0.;
    double brightness=palettes[palette][1]+palettes[palette][2]*sin(1.45*angle)*exp(-1.5*t)+.07*t;
    if(t<.07||t>.93)brightness-=.075;
    for(int c=0;c<3;c++){
        double sector=fmod(palettes[palette][0]*6.+offsets[c],6.);
        double intensity=clamp(fmin(sector,4.-sector),0.,1.);
        rgb[c]=(uint8_t)lround(255.*clamp(brightness*(1.-saturation*intensity),0.,1.));
    }
}

/* The original raster measurements at different heights identify a fixed
 * point scanner with a rounded-up reciprocal and a bottom-origin phase.
 * Keep that quantization independent of the gradient's color calculation. */
static double capacity_position(int row,int height)
{
    const int units=1<<21;
    int step=(units+height-1)/height;
    int start=units/(2*height);
    int position=units-(height-1-row)*step-start+4;
    position=maximum_int(0,minimum_int(units,position));
    return (position>>9)/4096.;
}

static unsigned fractional_coverage(double extent,int x)
{
    double c=extent-x;
    if(c>=1.)return 255;
    if(c<=0.)return 0;
    return (unsigned)maximum_int(0,(int)(c*256.)-1);
}

static void solid_rect(uint8_t *rgb,int w,int h,int x,int y,int rw,int rh,uint8_t ink)
{
    for(int py=maximum_int(y,0);py<minimum_int(y+rh,h);py++)
        for(int px=maximum_int(x,0);px<minimum_int(x+rw,w);px++)
            memset(rgb+3*((size_t)py*w+px),ink,3);
}

static void draw_relevance(const Level *ctx,uint8_t *rgb,int stride,int scale,int x,int y,int h,double fraction)
{
    double limit=ctx->width*scale*fraction;
    for(int py=0;py<h;py++)for(int px=0;px<ctx->width*scale;px++){
        unsigned coverage=fractional_coverage(limit,px);
        unsigned alpha=(((ctx->windowX+px/scale)&1)?72:119)*coverage/255;
        uint8_t *dst=rgb+3*((size_t)(y+py)*stride+x+px);
        for(int c=0;c<3;c++)dst[c]=(uint8_t)((unsigned)dst[c]*(256-alpha)>>8);
    }
}

static void draw_continuous(const Level *ctx,uint8_t *rgb,int stride,int scale,int x,int y,int h,double fraction,int palette)
{
    double limit=ctx->width*scale*fraction;
    for(int py=0;py<h;py++){
        uint8_t empty[3],filled[3];
        double t=capacity_position(py,h);
        capacity_row(t,0,empty);capacity_row(t,palette,filled);
        for(int px=0;px<ctx->width*scale;px++){
            unsigned a=fractional_coverage(limit,px);
            uint8_t *dst=rgb+3*((size_t)(y+py)*stride+x+px);
            for(int c=0;c<3;c++)dst[c]=(filled[c]*a+254)/255+empty[c]*(255-a)/255;
        }
    }
}

static bool draw_discrete(const Level *ctx,uint8_t *rgb,int stride,int canvasHeight,int scale,
                          int x,int y,int h,int palette)
{
    double interval=ctx->maximum-ctx->minimum;
    int segments=divisions(ctx->minimum,ctx->maximum);
    if(segments<1||interval<=0)return true;
    int block=(int)floor((ctx->width-(segments-1))/interval);
    int bh=h-2*scale;
    if(block<1||bh<1)return true;
    int bw=block*scale;
    int filled=(int)floor(clamp(ctx->value-ctx->minimum,0.,interval)+.5);
    for(int i=0;i<segments;i++){
        int left=x+i*(bw+scale);
        if(left>=x+ctx->width*scale)break;
        if(!NXTTigerCompositeRectCorner(&level_marks_block_shadow,scale,rgb,stride,canvasHeight,
            left-2*scale,y,bw+4*scale,bh+4*scale,x,y,ctx->width*scale,h))return false;
        for(int py=0;py<bh;py++){
            uint8_t color[3];capacity_row(capacity_position(py,bh),i<filled?palette:0,color);
            for(int px=0;px<bw&&left+px<x+ctx->width*scale;px++){
                bool rim=px<scale||px>=bw-scale||py<scale||py>=bh-scale;
                uint8_t *dst=rgb+3*((size_t)(y+py)*stride+left+px);
                for(int c=0;c<3;c++)dst[c]=rim?color[c]*194/255:color[c];
            }
        }
    }
    return true;
}

static bool draw_rating(const Level *ctx,uint8_t *rgb,int stride,int scale,int x,int y,int h)
{
    int count=divisions(ctx->minimum,ctx->maximum);
    int filled=minimum_int(count,(int)floor(clamp(ctx->value-ctx->minimum,0.,ctx->maximum-ctx->minimum)+.5));
    int rank=ctx->rankWidth*scale,mark=13*scale;
    int top=y+((int)floor((h/(double)scale-ctx->rankHeight)/2.)+ctx->rankHeight-13)*scale;
    if(rank<1)return true;
    uint8_t *star=malloc((size_t)mark*mark*4),*dot=malloc((size_t)mark*mark*4);
    bool ok=star&&dot&&NXTTigerPaintCapRaw(&level_marks_star,13,scale,star)&&NXTTigerPaintCapRaw(&level_marks_dot,13,scale,dot);
    if(ok)for(int i=0;i<count;i++){
        if(i>=filled&&!ctx->highlighted)break;
        if(i<filled&&ctx->custom)continue;
        const uint8_t *mask=i<filled?star:dot;
        int left=x+i*rank;
        unsigned ink=ctx->highlighted?170:128;
        for(int py=0;py<mark;py++)for(int px=0;px<mark;px++){
            int dx=left+px,dy=top+py;
            if(dx<x||dx>=x+ctx->width*scale||dy<y||dy>=y+h)continue;
            unsigned alpha=mask[4*((size_t)py*mark+px)+3];
            uint8_t *dst=rgb+3*((size_t)dy*stride+dx);
            for(int c=0;c<3;c++)dst[c]=(ink*alpha+dst[c]*(255-alpha))/255;
        }
    }
    free(star);free(dot);return ok;
}

static bool draw_level(void *opaque,int scale,uint8_t *rgb)
{
    const Level *ctx=opaque;
    int pad=ctx->focused?4:0;
    int w=(ctx->width+2*pad)*scale,h=(ctx->height+2*pad)*scale;
    int logicalWidth=ctx->width+2*pad,x=pad*scale,y=pad*scale;
    for(int py=0;py<h;py++)for(int px=0;px<w;px++)
        memcpy(rgb+3*((size_t)py*w+px),ctx->background+3*((size_t)(py/scale)*logicalWidth+px/scale),3);
    int space=NXTTigerLevelTickSpace(ctx->ticks,ctx->major);
    int body=ctx->height-space;
    if(body<=0)return true;
    if(ctx->above)y+=space*scale;
    double fraction=ctx->maximum>ctx->minimum?clamp((ctx->value-ctx->minimum)/(ctx->maximum-ctx->minimum),0.,1.):0.;
    int palette=palette_for_value(ctx),bodyHeight=body*scale;
    switch(ctx->style){
      case 0:draw_relevance(ctx,rgb,w,scale,x,y,bodyHeight,fraction);break;
      case 1:draw_continuous(ctx,rgb,w,scale,x,y,bodyHeight,fraction,palette);break;
      case 2:if(!draw_discrete(ctx,rgb,w,h,scale,x,y,bodyHeight,palette))return false;break;
      case 3:if(!draw_rating(ctx,rgb,w,scale,x,y,bodyHeight))return false;break;
    }
    if(ctx->focused){
        const NXTTigerCapProfile *corner=ctx->graphite?&level_marks_focus_graphite:&level_marks_focus_blue;
        if(!NXTTigerCompositeRectCorner(corner,scale,rgb,w,h,x-4*scale,y-4*scale,(ctx->width+8)*scale,
             (body+8)*scale,0,0,w,h))return false;
    }
    for(int i=0;i<ctx->ticks;i++){
        int tx,ty,tw,th;NXTTigerLevelTick(ctx->width,ctx->height,ctx->ticks,ctx->major,ctx->above,i,&tx,&ty,&tw,&th);
        solid_rect(rgb,w,h,(pad+tx)*scale,(pad+ty)*scale,tw*scale,th*scale,170);
    }
    return true;
}

bool NXTTigerRasterLevel(int width,int height,int style,double minimum,double maximum,
    double value,double warning,double critical,int ticks,int major,bool above,bool highlighted,
    bool focused,bool graphite,int windowX,int rankWidth,int rankHeight,bool custom,
    int p,int q,const uint8_t *background,uint8_t *rgb)
{
    if(width<1||height<1||width>4088||height>4088||style<0||style>3||!background||!rgb||
        !isfinite(minimum)||!isfinite(maximum)||!isfinite(value)||!isfinite(warning)||!isfinite(critical)||
        maximum<minimum||ticks<0||ticks>4096||major<0||rankWidth<1||rankHeight<1)return false;
    Level ctx={width,height,style,ticks,major,windowX,rankWidth,rankHeight,above,highlighted,focused,graphite,custom,
      minimum,maximum,value,warning,critical,background};
    int extra=focused?8:0;
    return NXTTigerRasterLayer(width+extra,height+extra,3,p,q,draw_level,&ctx,rgb);
}
