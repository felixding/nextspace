#include "SquareBezel.h"
#include "RectangleEffect.h"
#include "hidpi/LayerRaster.h"
#include "hidpi/ScaleRatio.h"
#include "level_marks_cap_parameters.h"
#include <math.h>
#include <stdlib.h>
#include <string.h>

typedef struct {
    double width, height;
    int canvasWidth, canvasHeight;
    bool editable, bezeled, bordered, focused, graphite, drawsBackground;
    uint8_t color[3];
    const uint8_t *background;
} SquareBezel;

typedef struct { double x, y, width, height; } SquareRect;

static void fill_rect(uint8_t *rgb,int width,int height,int scale,SquareRect rect,const uint8_t color[3],bool single)
{
    double x0=rect.x*scale,y0=rect.y*scale;
    double x1=(rect.x+rect.width)*scale,y1=(rect.y+rect.height)*scale;
    int left=(int)fmax(0,floor(x0)),top=(int)fmax(0,floor(y0));
    int right=(int)fmin(width,ceil(x1)),bottom=(int)fmin(height,ceil(y1));
    for(int y=top;y<bottom;y++)for(int x=left;x<right;x++){
        double vertical=fmin(y+1.,y1)-fmax(y,y0);
        double horizontal=fmin(x+1.,x1)-fmax(x,x0);
        /* AppKit's one-rectangle fast path and the batched path quantize
         * fractional edges differently. An exact pixel is opaque in both. */
        unsigned alpha=(unsigned)fmin(255.,floor(vertical*horizontal*(single?255.:256.)));
        uint8_t *pixel=rgb+3*((size_t)y*width+x);
        if(alpha==0)continue;
        if(alpha==255){
            memcpy(pixel,color,3);
            continue;
        }
        /* Preserve the separate fixed-point products until addition. Each
         * byte product gets its own reciprocal correction before the shift. */
        for(int c=0;c<3;c++){
            unsigned source=color[c]*alpha,destination=pixel[c]*(255-alpha);
            pixel[c]=(uint8_t)((source+(source>>8)+destination+(destination>>8)+2)>>8);
        }
    }
}

static bool draw_bezel(void *opaque,int scale,uint8_t *rgb)
{
    const SquareBezel *ctx=opaque;
    const double pad=NXTTigerSquareBezelPad;
    int width=ctx->canvasWidth*scale,height=ctx->canvasHeight*scale;
    double w=ctx->width,h=ctx->height;
    for(int y=0;y<height;y++)for(int x=0;x<width;x++)
        memcpy(rgb+3*((size_t)y*width+x),ctx->background+3*((size_t)(y/scale)*ctx->canvasWidth+x/scale),3);
    if(ctx->focused){
        const NXTTigerCapProfile *corner=ctx->graphite?&level_marks_focus_graphite:&level_marks_focus_blue;
        if(!NXTTigerCompositeRectCorner(corner,scale,rgb,width,height,0,0,width,height,0,0,width,height))return false;
    }
    if(ctx->drawsBackground)fill_rect(rgb,width,height,scale,(SquareRect){pad,pad,w,h},ctx->color,true);
    if(ctx->bordered){
        static const uint8_t black[3]={0,0,0};
        SquareRect edges[]={{0,0,w,1},{0,1,1,h-2},{w-1,1,1,h-2},{0,h-1,w,1}};
        for(size_t i=0;i<sizeof(edges)/sizeof(*edges);i++){
            edges[i].x+=pad;edges[i].y+=pad;
            fill_rect(rgb,width,height,scale,edges[i],black,false);
        }
    }else if(ctx->bezeled){
        /* The original square bezel submits ten flat shades in this order.
         * The center is transparent: the date picker chooses its own fill. */
        static const uint8_t palette[2][10]={
            {180,187,190,205,220,225,231,238,248,255},
            {105,119,124,154,185,195,207,221,240,254}
        };
        const uint8_t *gray=palette[ctx->editable?1:0];
        SquareRect boxes[]={
            {0,0,1,1},{w-1,0,1,1},
            {1,0,1,1},{w-2,0,1,1},
            {2,0,w-4,1},
            {0,1,1,1},{w-1,1,1,1},
            {1,1,1,1},{w-2,1,1,1},{0,h-1,1,1},{w-1,h-1,1,1},
            {2,1,w-4,1},{0,2,1,h-3},{w-1,2,1,h-3},
            {1,h-1,1,1},{w-2,h-1,1,1},
            {2,h-1,w-4,1},
            {1,2,1,h-3},{w-2,2,1,h-3},
            {2,h-2,w-4,1}
        };
        static const unsigned index[]={0,0,1,1,2,3,3,4,4,4,4,5,5,5,6,6,7,8,8,9};
        static const bool single[]={false,false,true,false,false,false,false,true,false,true};
        for(size_t i=0;i<sizeof(boxes)/sizeof(*boxes);i++){
            uint8_t value=gray[index[i]],color[3]={value,value,value};
            boxes[i].x+=pad;boxes[i].y+=pad;
            fill_rect(rgb,width,height,scale,boxes[i],color,single[index[i]]);
        }
    }
    return true;
}

/* Match the visible native allocation. The conservation pass can move a
 * one-byte correction into a logical padding pixel, even though the view
 * clips an unfocused bezel at its device-aligned body. */
static void restore_padding(const SquareBezel *ctx,int p,int q,uint8_t *rgb)
{
    int width=ctx->canvasWidth,height=ctx->canvasHeight;
    int w=(width*p+q-1)/q,h=(height*p+q-1)/q;
    int start=NXTTigerSquareBezelPad*p/q;
    int right=(int)ceil((NXTTigerSquareBezelPad+ctx->width)*p/q);
    int bottom=(int)ceil((NXTTigerSquareBezelPad+ctx->height)*p/q);
    for(int y=0;y<h;y++)for(int x=0;x<w;x++){
        if(x>=start&&x<right&&y>=start&&y<bottom)continue;
        uint8_t *out=rgb+3*((size_t)y*w+x);
        unsigned sum[3]={0},minimum[3]={255,255,255},maximum[3]={0,0,0};
        for(int j=0;j<q;j++)for(int i=0;i<q;i++){
            int row=(y*q+j)/p,col=(x*q+i)/p;
            if(row>=height)row=height-1;
            if(col>=width)col=width-1;
            const uint8_t *ink=ctx->background+3*((size_t)row*width+col);
            for(int c=0;c<3;c++){
                sum[c]+=ink[c];
                if(ink[c]<minimum[c])minimum[c]=ink[c];
                if(ink[c]>maximum[c])maximum[c]=ink[c];
            }
        }
        for(int c=0;c<3;c++){
            unsigned value=(2*sum[c]+q*q)/(2*q*q);
            if(q>1&&value==0&&maximum[c]!=0)value=1;
            if(q>1&&value==255&&minimum[c]!=255)value=254;
            out[c]=(uint8_t)value;
        }
    }
}

bool NXTTigerRasterSquareBezel(double width,double height,bool editable,
    bool bezeled,bool bordered,bool focused,bool graphite,bool drawsBackground,
    int red,int green,int blue,int p,int q,const uint8_t *background,uint8_t *rgb)
{
    if(!background||!rgb||!isfinite(width)||!isfinite(height)||width<4||height<4||width>4088||height>4088||
        red<0||red>255||green<0||green>255||blue<0||blue>255||q<1||p<q)return false;
    NXTTigerReduceScale(&p,&q);
    if(p>8)return false;
    int w=(int)ceil(width)+2*NXTTigerSquareBezelPad,h=(int)ceil(height)+2*NXTTigerSquareBezelPad;
    uint8_t *copy=NULL;
    if(background==rgb&&!focused&&q>1){
        size_t bytes=(size_t)w*h*3;
        copy=malloc(bytes);
        if(!copy)return false;
        memcpy(copy,background,bytes);background=copy;
    }
    SquareBezel ctx={width,height,w,h,editable,bezeled,bordered,focused,graphite,drawsBackground,
        {(uint8_t)red,(uint8_t)green,(uint8_t)blue},background};
    bool ok=NXTTigerRasterLayer(w,h,3,p,q,draw_bezel,&ctx,rgb);
    if(ok&&!focused&&q>1)restore_padding(&ctx,p,q,rgb);
    free(copy);return ok;
}
