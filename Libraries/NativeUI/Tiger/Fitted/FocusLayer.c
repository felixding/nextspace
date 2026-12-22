#include "FocusLayer.h"
#include <math.h>
#include <stdlib.h>
#include <stddef.h>
#include <string.h>

static double clamp(double v,double lo,double hi){return fmin(hi,fmax(lo,v));}
static double distance(double x,double y,const double *g)
{
    double dx=fabs(x-g[0])-g[2]+g[4],dy=fabs(y-g[1]-g[7])-g[3]+g[4];
    return hypot(fmax(dx,0),fmax(dy,0))+fmin(fmax(dx,dy),0)-g[4];
}
static double opacity(double x,double y,const double *g)
{
    double d=fmax(0,distance(x,y,g));
    return clamp(g[6]*exp(-d*d/g[5]),0,1);
}
static void field(const NXTTigerFocusModel *m,double x,double y,double *values)
{
    const double pi=3.14159265358979323846;
    double fx[NXT_FOCUS_MODES],fy[NXT_FOCUS_MODES];
    for(int i=0;i<NXT_FOCUS_MODES;i++) {
        fx[i]=cos(pi*i*x/m->width);fy[i]=cos(pi*i*y/m->height);
    }
    for(int j=0;j<NXT_FOCUS_MODES;j++)for(int i=0;i<NXT_FOCUS_MODES;i++)
        values[j*NXT_FOCUS_MODES+i]=fx[i]*fy[j];
}
static bool inside(const NXTTigerFocusModel *m,int x,int y)
{
    return x>=m->inset_x&&x<m->inset_x+m->core_width&&y>=m->inset_y&&y<m->inset_y+m->core_height;
}
static double sampled_opacity(const NXTTigerFocusModel *m,int x,int y,int scale)
{
    double alpha=0;
    for(int sy=0;sy<4;sy++)for(int sx=0;sx<4;sx++)
        alpha+=opacity((x+(sx+.5)/4)/scale,(y+(sy+.5)/4)/scale,m->geometry);
    return alpha/16;
}
int NXTTigerFocusFields(const NXTTigerFocusModel *m,const uint8_t *paper,double *base,double *basis)
{
    int row=0;
    for(int y=0;y<m->height;y++)for(int x=0;x<m->width;x++) {
        if(inside(m,x,y))continue;
        double alpha=sampled_opacity(m,x,y,1);
        for(int c=0;c<3;c++)base[3*row+c]=paper[y*m->width+x]*(1-alpha)+m->colors[c]*alpha;
        field(m,x+.5,y+.5,basis+row*NXT_FOCUS_FIELDS);row++;
    }
    return row;
}
typedef struct {const NXTTigerFocusModel *model;NXTTigerLayerDraw core;void *context;const uint8_t *paper;} FocusContext;
static bool draw(void *opaque,int scale,uint8_t *output)
{
    FocusContext *ctx=opaque;const NXTTigerFocusModel *m=ctx->model;
    int w=m->width*scale,h=m->height*scale,cw=m->core_width*scale,ch=m->core_height*scale;
    uint8_t *core=malloc((size_t)cw*ch*3);
    if(!core||!ctx->core(ctx->context,scale,core)){free(core);return false;}
    const double *coefs=scale==1?m->finish:m->visual;
    for(int y=0;y<h;y++)for(int x=0;x<w;x++) {
        size_t i=((size_t)y*w+x)*3;
        if(inside(m,x/scale,y/scale)) {
            memcpy(output+i,core+3*((size_t)(y-m->inset_y*scale)*cw+x-m->inset_x*scale),3);continue;
        }
        double alpha=sampled_opacity(m,x,y,scale),v[NXT_FOCUS_FIELDS];
        field(m,(x+.5)/scale,(y+.5)/scale,v);
        double paper=ctx->paper[(y/scale)*m->width+x/scale];
        for(int c=0;c<3;c++) {
            double raw=paper*(1-alpha)+m->colors[c]*alpha;
            for(int k=0;k<NXT_FOCUS_FIELDS;k++)raw+=v[k]*coefs[c*NXT_FOCUS_FIELDS+k];
            output[i+c]=(uint8_t)lround(clamp(raw,0,255));
        }
    }
    free(core);return true;
}
bool NXTTigerRasterFocus(const NXTTigerFocusModel *model,NXTTigerLayerDraw core,void *context,
                        int p,int q,const uint8_t *paper,uint8_t *output)
{
    if(!model||!core||!paper)return false;
    FocusContext layer={model,core,context,paper};
    return NXTTigerRasterLayer(model->width,model->height,3,p,q,draw,&layer,output);
}
