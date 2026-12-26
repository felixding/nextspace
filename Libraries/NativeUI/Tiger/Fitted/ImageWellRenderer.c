#include "ImageWellRenderer.h"
#include "CapComposition.h"
#include "RectangleEffect.h"
#include "hidpi/LayerRaster.h"
#include "image_well_cap_parameters.h"
#include "level_marks_cap_parameters.h"
#include <math.h>
#include <stdlib.h>
#include <string.h>

void NXTTigerImageWellMinimumSize(int style, int *width, int *height)
{
    static const int widths[]={0,6,18,4,4};
    static const int heights[]={0,6,21,4,4};
    if(style<0||style>4)style=0;
    *width=widths[style];*height=heights[style];
}

NXTTigerImageWellRect NXTTigerImageWellContentRect(NXTTigerImageWellRect frame,
                                                  int style, bool flipped)
{
    if(style==1){
        frame.x+=1;frame.y+=flipped?1:2;
        frame.width-=3;frame.height-=3;
    }else if(style>=2&&style<=4){
        double inset=style==2?8:2;
        frame.x+=inset;frame.y+=inset;
        frame.width-=2*inset;frame.height-=2*inset;
    }
    return frame;
}

NXTTigerImageWellRect NXTTigerImageWellImageRect(NXTTigerImageWellRect content,
    double imageWidth, double imageHeight, int scaling, int alignment, bool flipped)
{
    if(imageWidth<=0||imageHeight<=0||content.width<=0||content.height<=0)
        return (NXTTigerImageWellRect){content.x,content.y,0,0};
    if(scaling==1){
        imageWidth=content.width;imageHeight=content.height;
    }else if(scaling==0||scaling==3){
        double ratio=fmin(content.width/imageWidth,content.height/imageHeight);
        if(scaling==0)ratio=fmin(1,ratio);
        imageWidth*=ratio;imageHeight*=ratio;
    }
    double xFactor=.5,yFactor=.5;
    if(alignment==2||alignment==4||alignment==6)xFactor=0;
    if(alignment==3||alignment==7||alignment==8)xFactor=1;
    if(alignment==1||alignment==2||alignment==3)yFactor=1;
    if(alignment==5||alignment==6||alignment==7)yFactor=0;
    if(flipped)yFactor=1-yFactor;
    double x=floor(content.x+(content.width-imageWidth)*xFactor+.5);
    double y=content.y+(content.height-imageHeight)*yFactor;
    /* Tiger places its flipped image by the lower compositing point. */
    y=flipped?floor(y+imageHeight+.5)-imageHeight:floor(y+.5);
    return (NXTTigerImageWellRect){x,y,imageWidth,imageHeight};
}

typedef struct {
    int width,height,style,windowY;
    bool enabled,highlighted,focused,graphite,flipped;
    const uint8_t *background;
} ImageWell;

static int minimum(int a,int b){return a<b?a:b;}
static int maximum(int a,int b){return a>b?a:b;}

static void rectangle(uint8_t *rgb,int canvasWidth,int canvasHeight,int scale,
                      int x,int y,int width,int height,int color)
{
    int left=maximum(0,x*scale),right=minimum(canvasWidth,(x+width)*scale);
    int top=maximum(0,y*scale),bottom=minimum(canvasHeight,(y+height)*scale);
    if(right<=left||bottom<=top)return;
    for(int row=top;row<bottom;row++)
        memset(rgb+3*((size_t)row*canvasWidth+left),color,3*(size_t)(right-left));
}

static void control_pattern(const ImageWell *well,uint8_t *rgb,int cw,int ch,int scale,int pad,
                            int x,int y,int width,int height)
{
    /* Tiger's gradient-pattern control color is two logical rows of each
     * device gray, with the phase anchored at the upper window boundary. */
    for(int row=y;row<y+height;row++){
        int phase=(well->windowY+1-row)%4;
        if(phase<0)phase+=4;
        rectangle(rgb,cw,ch,scale,pad+x,pad+row,width,1,phase<2?236:240);
    }
}

static void paint_square(const ImageWell *well,uint8_t *rgb,int canvasWidth,int canvasHeight,int scale,int pad)
{
    int w=well->width,h=well->height;
    /* Aqua system shadow/highlight are independently specified from gray
     * 221 mixed by one third with black or white, with full dark/light ends. */
    const int shadow=147,highlight=232,fill=170;
    #define R(X,Y,W,H,C) rectangle(rgb,canvasWidth,canvasHeight,scale,pad+(X),pad+(Y),W,H,C)
    switch(well->style){
      case 1: /* Photo, a one-point outline and downward/right shadow. */
        control_pattern(well,rgb,canvasWidth,canvasHeight,scale,pad,0,0,w,h);
        R(2,2,w-2,h-2,shadow);
        R(0,0,w-1,h-1,shadow);
        R(1,1,w-2,h-2,0);
        control_pattern(well,rgb,canvasWidth,canvasHeight,scale,pad,1,1,w-3,h-3);
        break;
      case 3: /* Groove, two inset rectangular reliefs. */
        R(0,0,w,h,shadow);
        R(1,1,w-1,h-1,255);
        R(2,2,w-3,h-3,shadow);
        R(2,2,w-4,h-4,fill);
        break;
      case 4: /* Button, two raised edges. */
        if(w<4||h<4)break;
        R(0,h-1,w,1,0); R(w-1,0,1,h-1,0);
        R(0,0,w-1,1,255); R(0,1,1,h-2,255);
        R(1,h-2,w-2,1,shadow); R(w-2,1,1,h-3,shadow);
        R(1,1,w-3,1,highlight); R(1,2,1,h-4,highlight);
        R(2,2,w-4,h-4,fill);
        break;
      default:break;
    }
    #undef R
}

static void compose_strip(uint8_t *rgb,uint8_t *raw,int canvasWidth,int canvasHeight,
    const uint8_t *source,int sourceWidth,int sourceHeight,int sx,int sw,int phase,
    int x,int y,int height,int clipX,int clipY,int clipWidth,int clipHeight)
{
    int top=maximum(0,maximum(y,clipY));
    int bottom=minimum(canvasHeight,minimum(y+height,clipY+clipHeight));
    int left=maximum(0,maximum(x,clipX));
    int right=minimum(canvasWidth,minimum(x+sw,clipX+clipWidth));
    for(int row=top;row<bottom;row++)for(int col=left;col<right;col++){
        const uint8_t *src=source+4*((size_t)((row-y+phase)%sourceHeight)*sourceWidth+sx+col-x);
        size_t index=(size_t)row*canvasWidth+col;
        if(raw){
            uint8_t *dst=raw+4*index;
            for(int c=0;c<4;c++)dst[c]=src[c]+dst[c]*(255-src[3])/255;
        }else{
            uint8_t *dst=rgb+3*index;
            for(int c=0;c<3;c++)dst[c]=src[c]+dst[c]*(255-src[3])/255;
        }
    }
}

/* The width-independent top/bottom and side optical fields use the shared
 * asymmetric cap model. A short well retains the actual cap overlap order. */
static bool paint_strip(const NXTTigerCapProfile *profile,const ImageWell *well,
                        uint8_t *rgb,uint8_t *raw,int cw,int ch,int scale,int pad,int y,int height)
{
    if(height<=0)return true;
    int width=well->width,sourceWidth=maximum(width,18),sh=profile->height*scale;
    int sw=sourceWidth*scale,wp=width*scale,hp=well->height*scale,offset=pad*scale;
    // AppKit anchors a half-tile at the rectangle origin. In unflipped
    // coordinates that is the lower edge of the vertical repeat region.
    int phase=well->flipped?0:(sh-(height*scale)%sh)%sh;
    uint8_t *strip=malloc((size_t)sw*sh*4);
    if(!strip)return false;
    bool ok=NXTTigerPaintCapRaw(profile,sourceWidth,scale,strip);
    if(ok&&width>=18){
        compose_strip(rgb,raw,cw,ch,strip,sw,sh,0,wp,phase,offset,offset+y*scale,
            height*scale,offset,offset,wp,hp);
    }else if(ok){
        int cap=9*scale;
        compose_strip(rgb,raw,cw,ch,strip,sw,sh,0,cap,phase,offset,offset+y*scale,
            height*scale,offset,offset,wp,hp);
        compose_strip(rgb,raw,cw,ch,strip,sw,sh,sw-cap,cap,phase,offset+wp-cap,offset+y*scale,
            height*scale,offset,offset,wp,hp);
    }
    free(strip);return ok;
}

static bool paint_gray(const ImageWell *well,uint8_t *rgb,int cw,int ch,int scale,int pad)
{
    static const NXTTigerCapProfile *profiles[3][3]={
        {&image_well_normal_top,&image_well_normal_middle,&image_well_normal_bottom},
        {&image_well_highlighted_top,&image_well_highlighted_middle,&image_well_highlighted_bottom},
        {&image_well_disabled_top,&image_well_disabled_middle,&image_well_disabled_bottom}
    };
    int state=well->highlighted?1:well->enabled?0:2;
    const NXTTigerCapProfile **p=profiles[state];
    size_t count=(size_t)cw*ch;
    uint8_t *raw=well->focused?calloc(count,4):NULL;
    if(well->focused&&!raw)return false;
    bool ok=paint_strip(p[0],well,rgb,raw,cw,ch,scale,pad,0,13)&&
            paint_strip(p[2],well,rgb,raw,cw,ch,scale,pad,well->height-8,8)&&
            paint_strip(p[1],well,rgb,raw,cw,ch,scale,pad,13,well->height-21);
    if(ok&&raw){
        // The original focus style groups the four overlapping materials
        // before compositing the resulting layer and its exterior halo.
        for(size_t i=0;i<count;i++)for(int c=0;c<3;c++)
            rgb[3*i+c]=raw[4*i+c]+rgb[3*i+c]*(255-raw[4*i+3])/255;
        uint8_t *halo=malloc(count*4);
        const NXTTigerRoundedHalo *ring=well->graphite?&image_well_gray_focus_graphite_halo:&image_well_gray_focus_blue_halo;
        ok=halo&&NXTTigerRoundedHaloRaster(ring,raw,cw,ch,scale,halo);
        if(ok)for(size_t i=0;i<count;i++)for(int c=0;c<3;c++)
            rgb[3*i+c]=halo[4*i+c]+rgb[3*i+c]*(255-halo[4*i+3])/255;
        free(halo);
    }
    free(raw);return ok;
}

static bool draw(void *opaque,int scale,uint8_t *rgb)
{
    const ImageWell *well=opaque;
    int pad=well->focused?4:0;
    int width=well->width+2*pad,height=well->height+2*pad;
    int w=width*scale,h=height*scale;
    for(int y=0;y<h;y++)for(int x=0;x<w;x++)
        memcpy(rgb+3*((size_t)y*w+x),well->background+3*((size_t)(y/scale)*width+x/scale),3);
    if(well->style==2){
        if(!paint_gray(well,rgb,w,h,scale,pad))return false;
    }else paint_square(well,rgb,w,h,scale,pad);
    if(well->focused&&well->style!=2){
        const NXTTigerCapProfile *ring=well->graphite?&level_marks_focus_graphite:&level_marks_focus_blue;
        if(!NXTTigerCompositeRectCorner(ring,scale,rgb,w,h,0,0,w,h,0,0,w,h))return false;
    }
    return true;
}

bool NXTTigerRasterImageWell(int width,int height,int style,bool enabled,
                            bool highlighted,bool focused,bool graphite,bool flipped,int windowY,int p,int q,
                            const uint8_t *background,uint8_t *rgb)
{
    if(!background||!rgb||width<1||height<1||width>4088||height>4088||style<0||style>4)
        return false;
    ImageWell well={width,height,style,windowY,enabled,highlighted,focused,graphite,flipped,background};
    int padding=focused?8:0;
    return NXTTigerRasterLayer(width+padding,height+padding,3,p,q,draw,&well,rgb);
}
