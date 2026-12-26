/* Independent rounded-switch geometry. Continuous coverage, shading and
 * fitted color fields are evaluated at device pixels; no image resources. */
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include <stdlib.h>
#include <math.h>
#include <string.h>
#include "hidpi/ScaleRatio.h"

#define CHECK_SIZE 18
#define CHECK_SAMPLES 6
#define CHECK_MODES 17
#define CHECK_KNOTS 18
#define CHECK_FINISH (CHECK_MODES*CHECK_MODES)
#define CHECK_FIELDS (CHECK_FINISH+8*CHECK_KNOTS)

static double clamp(double v,double lo,double hi){return fmin(hi,fmax(lo,v));}
static double distance(double x,double y,double cx,double cy,double hw,double hh,double radius)
{
    double qx=fabs(x-cx)-hw+radius,qy=fabs(y-cy)-hh+radius;
    return hypot(fmax(qx,0),fmax(qy,0))+fmin(fmax(qx,qy),0)-radius;
}
static double segment(double x,double y,double ax,double ay,double bx,double by)
{
    double dx=bx-ax,dy=by-ay;
    double t=clamp(((x-ax)*dx+(y-ay)*dy)/(dx*dx+dy*dy),0,1);
    return hypot(x-ax-t*dx,y-ay-t*dy);
}
static double coverage(double d,double edge){return clamp(.5-d/edge,0,1);}

static double indicator_distance(double x,double y,double cx,double cy,const double *p,int mark)
{
    if(mark>=2)return (hypot((x-cx)/p[0],(y-cy)/p[1])-1)*fmin(p[0],p[1]);
    return distance(x,y,cx,cy,p[0],p[1],p[2]);
}

/* Geometry parameters: face extents, border, shadow, and check strokes.
 * The same model serves unchecked, checked, pressed and disabled states. */
static void shape(double x,double y,const double *p,int mark,double *alpha,double *color,double *layers)
{
    double edge=indicator_distance(x,y,9,8.75,p,mark);
    double face=coverage(edge,p[3]);
    double inner=coverage(edge+p[4],p[3]);
    double shadow=p[5]*exp(-pow(fmax(0,indicator_distance(x,y,9,10.2,p,mark)),2)/p[6]);
    shadow*=1-face;
    double t=clamp((y-2.5)/12.5,0,1);
    double shine=pow(2*t-1,2);
    double fill=p[7]+p[8]*shine+p[9]*t;
    double border=p[10]+p[11]*t;
    double ink=0;
    if(mark==1) {
        double d=fmin(segment(x,y,5.7,7.1,8.3,11.2),segment(x,y,8.3,11.2,16.0,.8));
        ink=coverage(d-p[12],p[13]);
    } else if(mark<0) {
        ink=coverage(distance(x,y,9,9,4.2,1.15,.3),p[13]);
    } else if(mark==3) {
        ink=coverage(hypot(x-9,y-8.75)-p[12],p[13]);
    }
    *alpha=face+shadow+(1-face-shadow)*ink;
    *color=(inner*fill+(face-inner)*border)*(1-ink);
    layers[0]=inner*(1-ink);layers[1]=(face-inner)*(1-ink);
    layers[2]=shadow*(1-ink);layers[3]=ink;
}

/* Continuous frequency basis for the optical finish. At higher densities
 * the low-frequency terms preserve the procedural geometry and the fitted
 * logical integrals are conserved by the shared rasterizer. */
static void fields(double x,double y,double *out)
{
    const double pi=3.14159265358979323846;
    double fx[CHECK_MODES],fy[CHECK_MODES];
    for(int i=0;i<CHECK_MODES;i++) {
        fx[i]=cos(pi*i*x/CHECK_SIZE);
        fy[i]=cos(pi*i*y/CHECK_SIZE);
    }
    for(int j=0;j<CHECK_MODES;j++)for(int i=0;i<CHECK_MODES;i++)out[j*CHECK_MODES+i]=fx[i]*fy[j];
}

static void layer_fields(double x,double y,const double *layers,double *out)
{
    double position=clamp(y-.5,0,CHECK_KNOTS-1);
    int j=(int)floor(position);
    int k=j+1<CHECK_KNOTS?j+1:j;
    for(int i=0;i<4;i++) {
        out[i*CHECK_KNOTS+j]+=layers[i]*(1-(position-j));
        out[i*CHECK_KNOTS+k]+=layers[i]*(position-j);
        out[(i+4)*CHECK_KNOTS+j]+=layers[i]*(1-(position-j))*(x-9)/9;
        out[(i+4)*CHECK_KNOTS+k]+=layers[i]*(position-j)*(x-9)/9;
    }
}

static void logical_fields(const double *p,int mark,const uint8_t *background,double *base,double *basis)
{
    for(int y=0;y<CHECK_SIZE;y++)for(int x=0;x<CHECK_SIZE;x++) {
        size_t index=(size_t)y*CHECK_SIZE+x;
        double a=0,c=0;
        double optical[8*CHECK_KNOTS]={0};
        for(int sy=0;sy<CHECK_SAMPLES;sy++)for(int sx=0;sx<CHECK_SAMPLES;sx++) {
            double sa,sc,layers[4];
            double yy=y+(sy+.5)/CHECK_SAMPLES;
            shape(x+(sx+.5)/CHECK_SAMPLES,yy,p,mark,&sa,&sc,layers);
            a+=sa;c+=sc;layer_fields(x+(sx+.5)/CHECK_SAMPLES,yy,layers,optical);
        }
        const double n=CHECK_SAMPLES*CHECK_SAMPLES;
        base[index]=c/n+background[index]*(1-a/n);
        fields(x+.5,y+.5,basis+index*CHECK_FIELDS);
        for(int i=0;i<8*CHECK_KNOTS;i++)basis[index*CHECK_FIELDS+CHECK_FINISH+i]=optical[i]/n;
    }
}

int checkbox_fit_fields(const double *p,int mark,const uint8_t *background,double *base,double *basis)
{
    logical_fields(p,mark,background,base,basis);
    return CHECK_FIELDS;
}

bool smooth_conserve_integrals(uint8_t *,int,int,int,const uint8_t *);

static uint8_t shade(const uint8_t *background,int x,int y,int p,int q)
{
    unsigned sum=0;
    for(int iy=y*q/p;iy<=((y+1)*q-1)/p;iy++)for(int ix=x*q/p;ix<=((x+1)*q-1)/p;ix++) {
        int wx=fmin((ix+1)*p,(x+1)*q)-fmax(ix*p,x*q);
        int wy=fmin((iy+1)*p,(y+1)*q)-fmax(iy*p,y*q);
        sum+=wx*wy*background[(size_t)(iy<CHECK_SIZE?iy:CHECK_SIZE-1)*CHECK_SIZE+(ix<CHECK_SIZE?ix:CHECK_SIZE-1)];
    }
    return (uint8_t)((2*sum+q*q)/(2*q*q));
}

static void raster(const double *geometry,const double *finish,int mark,int p,int q,
                   const uint8_t *background,int w,int h,uint8_t *output)
{
    const double scale=(double)p/q;
    for(int y=0;y<h;y++)for(int x=0;x<w;x++) {
        double a=0,c=0;
        double optical[8*CHECK_KNOTS]={0};
        for(int sy=0;sy<CHECK_SAMPLES;sy++)for(int sx=0;sx<CHECK_SAMPLES;sx++) {
            double sa,sc,layers[4];
            double yy=(y+(sy+.5)/CHECK_SAMPLES)/scale;
            shape((x+(sx+.5)/CHECK_SAMPLES)/scale,yy,geometry,mark,&sa,&sc,layers);
            a+=sa;c+=sc;layer_fields((x+(sx+.5)/CHECK_SAMPLES)/scale,yy,layers,optical);
        }
        double b[CHECK_FIELDS];fields((x+.5)/scale,(y+.5)/scale,b);
        double n=CHECK_SAMPLES*CHECK_SAMPLES;
        double value=c/n+shade(background,x,y,p,q)*(1-a/n);
        for(int channel=0;channel<3;channel++) {
            double v=value;
            for(int j=0;j<CHECK_MODES;j++)for(int i=0;i<CHECK_MODES;i++) {
                double attenuation=1.;
                int k=j*CHECK_MODES+i;
                v+=b[k]*finish[channel*CHECK_FIELDS+k]*attenuation;
            }
            for(int k=0;k<8*CHECK_KNOTS;k++)v+=optical[k]/n*finish[channel*CHECK_FIELDS+CHECK_FINISH+k];
            output[((size_t)y*w+x)*3+channel]=(uint8_t)lround(clamp(v,0,255));
        }
    }
}

bool checkbox_render(const double *geometry,const double *finish,const double *visual,int mark,int p,int q,
                     const uint8_t *background,int w,int h,uint8_t *output)
{
    if(!geometry||!finish||!visual||!background||!output||q<1||p<q||p>8*q||
       w!=(CHECK_SIZE*p+q-1)/q||h!=(CHECK_SIZE*p+q-1)/q)return false;
    if(p==q) {raster(geometry,finish,mark,1,1,background,w,h,output);return true;}
    /* Equivalent fractional scales must use the same device sampling grid. */
    NXTTigerReduceScale(&p,&q);
    int side=CHECK_SIZE*p;
    size_t count=(size_t)side*side;
    uint8_t logical[CHECK_SIZE*CHECK_SIZE*3],a[CHECK_SIZE*CHECK_SIZE];
    uint8_t *samples=malloc(count*3),*channel=malloc(count);
    if(!samples||!channel){free(samples);free(channel);return false;}
    raster(geometry,finish,mark,1,1,background,CHECK_SIZE,CHECK_SIZE,logical);
    raster(geometry,visual,mark,p,1,background,side,side,samples);
    for(int c=0;c<3;c++) {
        for(size_t i=0;i<sizeof(a);i++)a[i]=logical[3*i+c];
        for(size_t i=0;i<count;i++)channel[i]=samples[3*i+c];
        if(!smooth_conserve_integrals(channel,CHECK_SIZE,CHECK_SIZE,p,a)){free(samples);free(channel);return false;}
        for(size_t i=0;i<count;i++)samples[3*i+c]=channel[i];
    }
    for(int y=0;y<h;y++)for(int x=0;x<w;x++)for(int c=0;c<3;c++) {
        unsigned value=0;
        for(int dy=0;dy<q;dy++)for(int dx=0;dx<q;dx++) {
            int sy=y*q+dy,sx=x*q+dx;
            value+=samples[3*((size_t)(sy<side?sy:side-1)*side+(sx<side?sx:side-1))+c];
        }
        uint8_t v=(uint8_t)((2*value+q*q)/(2*q*q));
        if(q>1&&(v==0||v==255)) {
            bool solid=true;
            for(int ay=y*q/p;ay<=fmin(CHECK_SIZE-1,((y+1)*q-1)/p);ay++)
                for(int ax=x*q/p;ax<=fmin(CHECK_SIZE-1,((x+1)*q-1)/p);ax++)
                    if(logical[3*(ay*CHECK_SIZE+ax)+c]!=v)solid=false;
            if(!solid)v=v==0?1:254;
        }
        output[3*((size_t)y*w+x)+c]=v;
    }
    free(samples);free(channel);return true;
}
