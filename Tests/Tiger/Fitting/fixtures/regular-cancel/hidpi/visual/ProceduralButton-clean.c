/* Procedural regular rounded button, using AquaOS's cap-and-fill mapping,
 * geometric profile and source-over pipeline with independently fitted
 * continuous lighting and correction surfaces. No artwork resources.
 */
#include <math.h>
#include <stddef.h>
#include <stdint.h>
#include <stdbool.h>
#include <string.h>
#include "parameters.h"
#include "visual_parameters.h"

enum { CAP=20, TILE=8, ART_HEIGHT=32, SAMPLES=4, BASIS_COUNT=617 };

static double clamp(double v,double lo,double hi)
{
    return v<lo?lo:v>hi?hi:v;
}

static double bernstein(double t,const double *values,int n)
{
    double work[8];
    memcpy(work,values,(size_t)n*sizeof(double));
    for (int level=n-1;level>0;level--)
        for (int i=0;i<level;i++)
            work[i]=work[i]*(1-t)+work[i+1]*t;
    return work[0];
}

static double inset(double x,double y)
{
    double dx=fmax(0,geometry[0]-x)/geometry[2];
    double ry=y<geometry[1]?geometry[3]:geometry[4];
    double dy=fabs(y-geometry[1])/ry;
    return (1-pow(pow(dx,geometry[11])+pow(dy,geometry[11])+1e-12,1/geometry[11]))*ry;
}

static double cubic(double v)
{
    double z=fabs(v);
    if(z<1)return (4-6*z*z+3*z*z*z)/6;
    if(z<2)return (2-z)*(2-z)*(2-z)/6;
    return 0;
}

/* A compact analytic spline basis defined in logical coordinates. The center
 * modulation uses the original eight-point repeat period. */
static int correction_basis(double x,double y,int width,double *basis,bool smooth_only)
{
    double capx=fmin(x,width-x),fade=clamp((20-capx)/3,0,1);
    double sign=x<width*.5?-1:1;
    int k=0;
    for(int cy=3;cy<30;cy+=2) {
        double by=cubic((y-cy)/2);
        for(int cx=4;cx<21;cx+=2)
            basis[k++]=by*cubic((capx-cx)/2)*fade;
    }
    for(int cy=4;cy<29;cy+=4) {
        double by=cubic((y-cy)/4);
        for(int cx=6;cx<=18;cx+=4)
            basis[k++]=by*cubic((capx-cx)/4)*fade*sign;
    }
    for(double cy=3;cy<30;cy+=1.5)
        basis[k++]=cubic((y-cy)/1.5)*(1-fade);
    const double bands[]={5.5,25.5,27.,28.5};
    const double period=6.28318530717958647692*x/TILE;
    const double waves[]={sin(period),cos(period),sin(2*period),cos(2*period)};
    for(int row=0;row<4;row++) {
        double distance=(y-bands[row])/.8;
        double weight=exp(-.5*distance*distance)*(1-fade);
        for(int i=0;i<4;i++)basis[k++]=weight*waves[i];
    }
    const double normal=inset(capx,y);
    for(int ty=4;ty<29;ty+=2) {
        double tangent=cubic((y-ty)/2);
        for(int nn=-2;nn<=2;nn++)
            basis[k++]=tangent*cubic((normal-nn)/.9)*fade;
    }
    double seam=exp(-.5*pow((y-14)/2.3,2))*fade;
    for(int half=0;half<2;half++)
        for(int sx=6;sx<=18;sx+=3)
            basis[k++]=cubic((capx-sx)/2.5)*seam*(half==0?y<14:y>=14);
    if(smooth_only)return k;
    for(double ty=5;ty<27;ty+=1.5) {
        double tangent=cubic((y-ty)/1.5);
        for(double nn=-1.5;nn<=1.5;nn+=1)
            basis[k++]=tangent*cubic((normal-nn)/.65)*fade;
    }
    const double high_waves[]={sin(3*period),cos(3*period),sin(4*period)};
    for(int row=0;row<4;row++) {
        double distance=(y-bands[row])/.8;
        double weight=exp(-.5*distance*distance)*(1-fade);
        for(int i=0;i<3;i++)basis[k++]=weight*high_waves[i];
    }
    /* Separate cap antialiasing and angular reflection corrections. The
     * side-dependent contour terms address coverage phase at the two ends.
     * Arc coordinates keep the reflection smooth through the flat shoulder. */
    for(int ty=4;ty<29;ty+=2) {
        double tangent=cubic((y-ty)/2);
        for(double nn=-1.5;nn<=1.5;nn+=1)
            basis[k++]=tangent*cubic((normal-nn)/.65)*fade*sign;
    }
    const double rx=geometry[2], ry=y<geometry[1]?geometry[3]:geometry[4];
    double angle=atan2((y-geometry[1])/ry,fmax(0,geometry[0]-capx)/rx);
    const double pi=3.14159265358979323846;
    for(int i=0;i<13;i++) {
        double theta=-pi*.5+i*pi/12;
        double tangent=cubic((angle-theta)/(pi/12));
        for(int nn=-1;nn<=1;nn++)
            basis[k++]=tangent*cubic((normal-nn)/.7)*fade;
    }
    for(int i=0;i<7;i++) {
        double theta=-pi*.5+i*pi/6;
        double tangent=cubic((angle-theta)/(pi/6));
        for(double nn=2;nn<=4;nn+=1)
            basis[k++]=tangent*cubic((normal-nn)/1.2)*fade;
    }
    /* Subpixel coverage quantization around the curved rim is expressed
     * through a bounded, periodic dither, shared by all button sizes. */
    const double sx=sin(pi*x),sy=sin(pi*y),hx=sin(pi*x/2),hy=sin(pi*y/2);
    const double dither[]={sx,sy,sx*sy,hx,cos(pi*x/2),hy,cos(pi*y/2),hx*hy};
    for(int nn=-1;nn<=2;nn++) {
        double edge=exp(-.5*pow((normal-nn)/.75,2))*fade;
        for(int i=0;i<8;i++)basis[k++]=edge*dither[i];
        for(int i=0;i<8;i++)basis[k++]=edge*dither[i]*sign;
    }
    const double shadow_band=exp(-.5*pow((y-25.5)/.45,2))*(1-fade);
    for(int i=0;i<4;i++)basis[k++]=shadow_band*waves[i];
    for(int i=0;i<3;i++)basis[k++]=shadow_band*high_waves[i];
    /* A narrow vertical shadow stop and a second coverage phase handle
     * quantized curved-edge antialiasing without an image or pixel lookup. */
    basis[k++]=shadow_band;
    const double phase3=2*pi/3;
    const double phase[]={sin(phase3*x),cos(phase3*x),sin(phase3*y),
                          cos(phase3*y),sin(phase3*(x+y)),cos(phase3*(x+y))};
    for(double nn=-.5;nn<=2.5;nn+=1) {
        double edge=exp(-.5*pow((normal-nn)/.6,2))*fade;
        for(int i=0;i<6;i++)basis[k++]=edge*phase[i];
        for(int i=0;i<3;i++)basis[k++]=edge*phase[i]*sign;
    }
    /* The low-coverage outer shadow, the lower reflected cap lighting,
     * and the screen-quantization phase of the horizontal shadow are
     * independent continuous components. */
    double outer=exp(-.5*pow((normal+2.0)/.55,2))*fade*clamp((geometry[1]-y)/3,0,1);
    basis[k++]=outer;
    basis[k++]=outer*cos(angle);
    basis[k++]=outer*sin(2*angle);
    basis[k++]=outer*sign;
    for(double nn=5;nn<=8;nn+=3) {
        double reflection=exp(-.5*pow((normal-nn)/1.5,2))*fade*clamp((y-14)/3,0,1);
        basis[k++]=reflection;
        for(int i=0;i<8;i++)basis[k++]=reflection*dither[i];
        for(int i=0;i<6;i++)basis[k++]=reflection*phase[i];
    }
    const double shadow_phase=pi*x/8;
    for(int harmonic=1;harmonic<=7;harmonic+=2) {
        basis[k++]=shadow_band*sin(harmonic*shadow_phase);
        basis[k++]=shadow_band*cos(harmonic*shadow_phase);
    }
    /* A contour-relative lower reflection has its own smooth tangential
     * and normal profiles rather than sharing the outer-rim coverage. */
    for(double ty=15;ty<=21;ty+=1.5) {
        double tangent=cubic((y-ty)/1.4);
        for(double nn=5;nn<=9.5;nn+=1.5)
            basis[k++]=tangent*cubic((normal-nn)/1.2)*fade;
    }
    return k;
}

static void corrections(double x,double y,int width,double *p,double *a)
{
    double basis[BASIS_COUNT];
    if(correction_basis(x,y,width,basis,false)!=BASIS_COUNT)return;
    for(int i=0;i<BASIS_COUNT;i++) {
        *p+=basis[i]*premul_coeff[i];
        *a+=basis[i]*alpha_coeff[i];
    }
}

/* Higher-density pixels integrate the smooth underlying illumination. The
 * integer-grid dither fitted at 1x remains confined to the 1x rasterization. */
static void visual_corrections(double x,double y,int width,double *p,double *a)
{
    double basis[BASIS_COUNT];
    if(correction_basis(x,y,width,basis,true)!=263)return;
    int n=0;
    for(int i=0;i<263;i++) {
        if((i>=126&&i<154)||(i>=172&&i<188))continue;
        *p+=basis[i]*visual_premul[n];
        *a+=basis[i]*visual_alpha[n++];
    }

}

static void sample(double x,double y,int width,double *alpha,double *premul)
{
    const double cx=fmin(x,width-x);
    const double above=clamp((geometry[1]-y)/geometry[3],0,1);
    const double below=clamp((y-geometry[1])/geometry[4],0,1);
    const double d=inset(cx,y);
    const double aa=geometry[5]*(1-below)+geometry[6]*below;
    const double face=clamp(.5+d/aa,0,1);
    const double sd=inset(cx,y-geometry[7]);
    const double position=clamp(geometry[10]-sd/(geometry[8]+geometry[9]*below),0,5);
    const double stops[]={1,lighting[5],lighting[6],lighting[7],lighting[8],0};
    const int seg=(int)fmin(4,floor(position));
    const double shadow=stops[seg]+(position-seg)*(stops[seg+1]-stops[seg]);
    const double end=clamp((geometry[0]-cx)/geometry[2],0,1.5);
    const double rim_fade=clamp((geometry[1]-y)/3,0,1);
    const double top_rim=clamp(.5+(lighting[11]*above*above+lighting[10]-d)/lighting[9],0,1)*rim_fade;
    const double outer_cap=clamp((.86-d)/lighting[13],0,1)*clamp((end-.54)/.26,0,1)*clamp((.6-below)/.4,0,1);
    const double inner_cap=clamp((2.6-d)/lighting[12],0,1)*clamp(end/.53,0,1)*rim_fade;
    const double rim=fmax(top_rim,fmax(outer_cap,inner_cap*lighting[4]));
    const double fill=clamp(y<14?bernstein(clamp((y-6.5)/7,0,1),upper_ramp,7):
             bernstein(clamp((y-14.5)/9,0,1),lower_ramp,8),0,1);
    const double bevel=lighting[1]*above+lighting[2]*(1-above-below)+lighting[3]*below;
    const double shade=clamp(fill-clamp(end/.9,0,1)*bevel,0,1);
    const double outline=(lighting[0]*(1-below)+lighting[15]*below)*(1-lighting[14]*outer_cap);
    *premul=face*(shade+rim*(outline-shade));
    *alpha=face+(1-face)*shadow;
}

static bool render_button_impl(int width,int height,double scale,int pw,int ph,uint8_t *rgba,bool visual,double *raw_p,double *raw_a)
{
    if(width<2*CAP||height<ART_HEIGHT||(!rgba&&(!raw_p||!raw_a))||!isfinite(scale)||scale<.25||scale>8||
       pw!=(int)ceil((width+6)*scale)||ph!=(int)ceil((height+6)*scale))return false;
    const double vertical=(height-34)/2.;
    for(int y=0;y<ph;y++)for(int x=0;x<pw;x++) {
        double p=0,a=0;
        for(int sy=0;sy<SAMPLES;sy++)for(int sx=0;sx<SAMPLES;sx++) {
            double sa,sp,xx=(x+(sx+.5)/SAMPLES)/scale-3,yy=(y+(sy+.5)/SAMPLES)/scale-3-vertical;
            sample(xx,yy,width,&sa,&sp);
            if(visual) {
                visual_corrections(xx,yy,width,&sp,&sa);
                sa=clamp(sa,0,1);sp=clamp(sp,0,sa);
            }
            p+=sp;a+=sa;
        }
        p/=SAMPLES*SAMPLES;a/=SAMPLES*SAMPLES;
        if(!visual)corrections((x+.5)/scale-3,(y+.5)/scale-3-vertical,width,&p,&a);
        a=clamp(a,0,1);p=clamp(p,0,a);
        size_t i=((size_t)y*pw+x)*4;
        if(rgba) {
            rgba[i]=rgba[i+1]=rgba[i+2]=(uint8_t)lround(p*255);
            rgba[i+3]=(uint8_t)lround(a*255);
        } else {
            raw_p[i/4]=p;raw_a[i/4]=a;
        }
    }
    return true;
}

bool render_button(int width,int height,double scale,int pw,int ph,uint8_t *rgba)
{
    return render_button_impl(width,height,scale,pw,ph,rgba,scale!=1.,NULL,NULL);
}

bool render_visual_button(int width,int height,double scale,int pw,int ph,uint8_t *rgba)
{
    return render_button_impl(width,height,scale,pw,ph,rgba,true,NULL,NULL);
}

bool render_visual_layer_precise(int width,int height,double scale,int pw,int ph,double *premul,double *alpha)
{
    return render_button_impl(width,height,scale,pw,ph,NULL,true,premul,alpha);
}

/* Development-only endpoint for exact numerical parameter refinement. */
int render_button_fields(double *pbase,double *abase,double *basis)
{
    for (int y=0;y<40;y++)for(int x=0;x<102;x++) {
        double p=0,a=0;
        for(int sy=0;sy<SAMPLES;sy++)for(int sx=0;sx<SAMPLES;sx++) {
            double sa,sp;
            sample(x+(sx+.5)/SAMPLES-3,y+(sy+.5)/SAMPLES-3,96,&sa,&sp);
            p+=sp;a+=sa;
        }
        int i=y*102+x;
        pbase[i]=p/(SAMPLES*SAMPLES);abase[i]=a/(SAMPLES*SAMPLES);
        if(correction_basis(x+.5-3,y+.5-3,96,basis+(size_t)i*BASIS_COUNT,false)!=BASIS_COUNT)return 0;
    }
    return BASIS_COUNT;
}
