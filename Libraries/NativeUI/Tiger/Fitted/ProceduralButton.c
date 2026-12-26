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
#include "flat_parameters.h"
#include "held_parameters.h"
#include "held_visual_parameters.h"
#include "disabled_parameters.h"
#include "focus_parameters.h"
#include "focus_visual_parameters.h"

enum { CAP=20, TILE=8, ART_HEIGHT=24, SAMPLES=4, BASIS_COUNT=617, HELD_BASIS_COUNT=997 };

static double clamp(double v,double lo,double hi)
{
    return v<lo?lo:v>hi?hi:v;
}

/* Keep the fitted cap coordinates fixed while the central fill reflows.
 * The optical correction uses reference coordinates, including the phase
 * of the curved-edge coverage terms. The physical outline uses the caller's
 * actual allocation. */
static double fitted_x(double x,int width,int reference_width)
{
    if(width==reference_width||x<=CAP)return x;
    if(x>=width-CAP)return x+reference_width-width;
    return CAP+(x-CAP)*(reference_width-2*CAP)/(width-2*CAP);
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
static int correction_basis(double x,double y,int width,double *basis)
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

static void corrections(double x,double y,int width,double *p,double *a,int flat)
{
    double basis[BASIS_COUNT];
    if(correction_basis(fitted_x(x,width,96),y,96,basis)!=BASIS_COUNT)return;
    const double *p_coeff=flat==168?flat168_premul_coeff:flat==170?flat_premul_coeff:premul_coeff;
    const double *a_coeff=flat==168?flat168_alpha_coeff:flat==170?flat_alpha_coeff:alpha_coeff;
    for(int i=0;i<BASIS_COUNT;i++) {
        *p+=basis[i]*p_coeff[i];
        *a+=basis[i]*a_coeff[i];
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

/* The held gel uses the same coverage geometry with separate continuous
 * cap reflection and upper/lower color ramps. Each fitted coefficient
 * multiplies a logical spline or polynomial, independent of device scale. */
static void held_basis(double x,double y,int width,double basis[HELD_BASIS_COUNT])
{
    int k=correction_basis(x,y,width,basis);
    double capx=fmin(x,width-x),fade=clamp((20-capx)/3,0,1);
    for(double cx=3;cx<21;cx+=1.25) {
        double bx=cubic((capx-cx)/1.25)*fade;
        for(double cy=2;cy<31;cy+=1.25)
            basis[k++]=bx*cubic((y-cy)/1.25);
    }
    for(int band=0;band<2;band++) {
        double lo=band?14:4,hi=band?30:14;
        double u=clamp(2*(y-lo)/(hi-lo)-1,-1,1);
        double weight=y>=lo&&y<hi?1-fade:0;
        double a=1,b=u;
        basis[k++]=a*weight;basis[k++]=b*weight;
        for(int degree=2;degree<10;degree++) {
            double next=2*u*b-a;
            basis[k++]=next*weight;a=b;b=next;
        }
    }
}

bool render_held_visual_face(int,int,double,int,int,int,int,uint8_t *,double *);
bool render_focus_visual_face(int,int,double,int,int,int,int,uint8_t *,double *);

static bool render_state_face(int width,int height,double scale,int pw,int ph,int shade,int channel,
                              uint8_t *raw,double *precise,int state)
{
    const double *const profiles[2][3]={
        {held_170_red,held_170_green,held_170_blue},
        {held_168_red,held_168_green,held_168_blue}
    };
    const double *const disabledProfiles[]={disabled_170,disabled_168};
    const double *const focusProfiles[2][3]={
        {focus_170_red,focus_170_green,focus_170_blue},
        {focus_168_red,focus_168_green,focus_168_blue}
    };
    if((shade!=170&&shade!=168)||channel< -1||channel>2||(!raw&&!precise)||
       width<2*CAP||height<ART_HEIGHT||!isfinite(scale)||scale<1||scale>8||
       pw!=(int)ceil((width+6)*scale)||ph!=(int)ceil((height+6)*scale))return false;
    if(scale!=1&&state==0)return render_held_visual_face(width,height,scale,pw,ph,shade,channel,raw,precise);
    if(scale!=1&&state==2)return render_focus_visual_face(width,height,scale,pw,ph,shade,channel,raw,precise);
    int channels=channel<0?3:1;
    double vertical=(height-34)/2.;
    for(int y=0;y<ph;y++)for(int x=0;x<pw;x++) {
        double p=0,a=0;
        for(int sy=0;sy<SAMPLES;sy++)for(int sx=0;sx<SAMPLES;sx++) {
            double sa,sp;
            sample((x+(sx+.5)/SAMPLES)/scale-3,(y+(sy+.5)/SAMPLES)/scale-3-vertical,width,&sa,&sp);
            p+=sp;a+=sa;
        }
        double basis[HELD_BASIS_COUNT];
        held_basis(fitted_x((x+.5)/scale-3,width,96),(y+.5)/scale-3-vertical,96,basis);
        double base=p*255/(SAMPLES*SAMPLES)+shade*(1-a/(SAMPLES*SAMPLES));
        for(int c=0;c<channels;c++) {
            const double *coefficients=state==1?disabledProfiles[shade==168]:
              (state==2?focusProfiles:profiles)[shade==168][channel<0?c:channel];
            double value=base;
            for(int i=0;i<HELD_BASIS_COUNT;i++)value+=basis[i]*coefficients[i]*255;
            size_t i=((size_t)y*pw+x)*channels+c;
            value=clamp(value,0,255);
            if(raw)raw[i]=(uint8_t)lround(value);
            if(precise)precise[i]=value;
        }
    }
    return true;
}

bool render_held_face(int width,int height,double scale,int pw,int ph,int shade,int channel,
                      uint8_t *raw,double *precise)
{
    return render_state_face(width,height,scale,pw,ph,shade,channel,raw,precise,0);
}

#include "hidpi/sharpness/SharpGeometry.inc"

enum { HELD_VISUAL_COUNT=36 };

static void held_visual_ramps(double y,double ramps[12])
{
    double transition=visual_smoothstep((y-13.5)/1.);
    const int binomial[]={1,5,10,10,5,1};
    for(int band=0;band<2;band++) {
        double t=clamp(band?(y-14.5)/9.:(y-6.)/8.,0,1);
        double weight=band?transition:1-transition;
        double forward[6]={1},backward[6]={1};
        for(int i=1;i<6;i++){forward[i]=forward[i-1]*t;backward[i]=backward[i-1]*(1-t);}
        for(int i=0;i<6;i++)ramps[band*6+i]=weight*binomial[i]*forward[i]*backward[5-i];
    }
}

static void held_visual_fields(double x,double y,int width,double *alpha,double *fields)
{
    double premul,coverage,ramps[12];
    refined_visual_sample_parts(x,y,width,alpha,&premul,&coverage);
    held_visual_ramps(y,ramps);
    double strength[3]={coverage,premul,coverage>0?premul*premul/coverage:0};
    int k=0;
    for(int band=0;band<2;band++)for(int term=0;term<3;term++)for(int i=0;i<6;i++)
        fields[k++]=strength[term]*ramps[band*6+i];
}

/* Development fitting endpoint for the smooth colored high-density prior. */
int render_held_visual_fields(double *alpha,double *basis)
{
    for(int y=0;y<40;y++)for(int x=0;x<102;x++) {
        size_t index=(size_t)y*102+x;
        double *b=basis+index*HELD_VISUAL_COUNT;
        memset(b,0,HELD_VISUAL_COUNT*sizeof(double));alpha[index]=0;
        for(int sy=0;sy<SAMPLES;sy++)for(int sx=0;sx<SAMPLES;sx++) {
            double a,fields[HELD_VISUAL_COUNT];
            held_visual_fields(x+(sx+.5)/SAMPLES-3,y+(sy+.5)/SAMPLES-3,96,&a,fields);
            alpha[index]+=a/(SAMPLES*SAMPLES);
            for(int i=0;i<HELD_VISUAL_COUNT;i++)b[i]+=fields[i]/(SAMPLES*SAMPLES);
        }
    }
    return HELD_VISUAL_COUNT;
}

bool render_held_visual_face(int width,int height,double scale,int pw,int ph,int shade,int channel,
                             uint8_t *raw,double *precise)
{
    const double *const coefficients[]={held_visual_red,held_visual_green,held_visual_blue};
    double vertical=(height-34)/2.;
    int channels=channel<0?3:1;
    for(int y=0;y<ph;y++) {
      // Vertical palette terms are constant across each scanline sample.
      double palette[SAMPLES][3][3]={0};
      for(int sy=0;sy<SAMPLES;sy++) {
        double ramps[12];
        held_visual_ramps((y+(sy+.5)/SAMPLES)/scale-3-vertical,ramps);
        for(int c=0;c<channels;c++)for(int term=0;term<3;term++)
          for(int band=0;band<2;band++)for(int i=0;i<6;i++)
            palette[sy][c][term]+=ramps[band*6+i]*coefficients[channel<0?c:channel][band*18+term*6+i];
      }
      for(int x=0;x<pw;x++) {
        double values[3]={0};
        for(int sy=0;sy<SAMPLES;sy++)for(int sx=0;sx<SAMPLES;sx++) {
            double a,premul,coverage;
            refined_visual_sample_parts((x+(sx+.5)/SAMPLES)/scale-3,
                (y+(sy+.5)/SAMPLES)/scale-3-vertical,width,&a,&premul,&coverage);
            double strength[]={coverage,premul,coverage>0?premul*premul/coverage:0};
            for(int c=0;c<channels;c++) {
                double p=0;
                for(int i=0;i<3;i++)p+=strength[i]*palette[sy][c][i];
                values[c]+=clamp(p,0,a)*255+shade*(1-a);
            }
        }
        for(int c=0;c<channels;c++) {
            size_t i=((size_t)y*pw+x)*channels+c;
            double value=clamp(values[c]/(SAMPLES*SAMPLES),0,255);
            if(raw)raw[i]=(uint8_t)lround(value);
            if(precise)precise[i]=value;
        }
      }
    }
    return true;
}

bool render_disabled_visual_face(int width,int height,double scale,int pw,int ph,int shade,
                                uint8_t *raw,double *precise)
{
    double vertical=(height-34)/2.;
    for(int y=0;y<ph;y++)for(int x=0;x<pw;x++) {
        double value=0;
        for(int sy=0;sy<SAMPLES;sy++)for(int sx=0;sx<SAMPLES;sx++) {
            double a,p;
            refined_visual_sample((x+(sx+.5)/SAMPLES)/scale-3,
                (y+(sy+.5)/SAMPLES)/scale-3-vertical,width,&a,&p);
            value+=p*127.5+shade*(1-a*.5);
        }
        size_t i=(size_t)y*pw+x;
        value=clamp(value/(SAMPLES*SAMPLES),0,255);
        if(raw)raw[i]=(uint8_t)lround(value);
        if(precise)precise[i]=value;
    }
    return true;
}

bool render_disabled_face(int width,int height,double scale,int pw,int ph,int shade,
                         uint8_t *raw,double *precise)
{
    if(scale==1)return render_state_face(width,height,scale,pw,ph,shade,0,raw,precise,1);
    return render_disabled_visual_face(width,height,scale,pw,ph,shade,raw,precise);
}

enum { FOCUS_VISUAL_COUNT=30 };

static void focus_visual_fields(double x,double y,int width,int shade,double *base,double *fields)
{
    double a,p;
    refined_visual_sample(x,y,width,&a,&p);
    *base=p+shade/255.*(1-a);
    const double *g=refined_geometry;
    double cx=fmin(x,width-x);
    double distance=refined_distance(cx,y,g);
    double side=visual_smoothstep((g[0]-cx)/g[2]);
    double top=visual_smoothstep((g[1]-y+1.5)/3.);
    double weights[]={side,(1-side)*top,(1-side)*(1-top)};
    int k=0;
    for(int band=0;band<3;band++)for(int i=0;i<5;i++) {
        double location=-3+i*1.5;
        double ring=weights[band]*exp(-.5*pow((distance-location)/.95,2));
        fields[k++]=ring;fields[k++]=ring*(*base);
    }
}

int render_focus_visual_fields(int shade,double *base,double *fields)
{
    for(int y=0;y<40;y++)for(int x=0;x<102;x++) {
        size_t at=(size_t)y*102+x;
        double *row=fields+at*FOCUS_VISUAL_COUNT;
        base[at]=0;memset(row,0,FOCUS_VISUAL_COUNT*sizeof(double));
        for(int sy=0;sy<SAMPLES;sy++)for(int sx=0;sx<SAMPLES;sx++) {
            double b,current[FOCUS_VISUAL_COUNT];
            focus_visual_fields(x+(sx+.5)/SAMPLES-3,y+(sy+.5)/SAMPLES-3,96,shade,&b,current);
            base[at]+=b/(SAMPLES*SAMPLES);
            for(int i=0;i<FOCUS_VISUAL_COUNT;i++)row[i]+=current[i]/(SAMPLES*SAMPLES);
        }
    }
    return FOCUS_VISUAL_COUNT;
}

bool render_focus_visual_face(int width,int height,double scale,int pw,int ph,int shade,int channel,
                              uint8_t *raw,double *precise)
{
    const double *const coefficients[]={focus_visual_red,focus_visual_green,focus_visual_blue};
    int channels=channel<0?3:1;
    double vertical=(height-34)/2.;
    for(int y=0;y<ph;y++)for(int x=0;x<pw;x++) {
        double values[3]={0};
        for(int sy=0;sy<SAMPLES;sy++)for(int sx=0;sx<SAMPLES;sx++) {
            double base,fields[FOCUS_VISUAL_COUNT];
            focus_visual_fields((x+(sx+.5)/SAMPLES)/scale-3,
                (y+(sy+.5)/SAMPLES)/scale-3-vertical,width,shade,&base,fields);
            for(int c=0;c<channels;c++) {
                double color=base;
                for(int i=0;i<FOCUS_VISUAL_COUNT;i++)color+=fields[i]*coefficients[channel<0?c:channel][i];
                values[c]+=clamp(color,0,1);
            }
        }
        for(int c=0;c<channels;c++) {
            size_t i=((size_t)y*pw+x)*channels+c;
            double value=values[c]*255/(SAMPLES*SAMPLES);
            if(raw)raw[i]=(uint8_t)lround(value);
            if(precise)precise[i]=value;
        }
    }
    return true;
}

bool render_focus_face(int width,int height,double scale,int pw,int ph,int shade,int channel,
                       uint8_t *raw,double *precise)
{
    return render_state_face(width,height,scale,pw,ph,shade,channel,raw,precise,2);
}

static bool render_button_impl(int width,int height,double scale,int pw,int ph,uint8_t *rgba,bool visual,int flat,double *raw_p,double *raw_a)
{
    if(width<2*CAP||height<ART_HEIGHT||(!rgba&&(!raw_p||!raw_a))||!isfinite(scale)||scale<.25||scale>8||
       pw!=(int)ceil((width+6)*scale)||ph!=(int)ceil((height+6)*scale))return false;
    const double vertical=(height-34)/2.;
    for(int y=0;y<ph;y++)for(int x=0;x<pw;x++) {
        double p=0,a=0;
        for(int sy=0;sy<SAMPLES;sy++)for(int sx=0;sx<SAMPLES;sx++) {
            double sa,sp,xx=(x+(sx+.5)/SAMPLES)/scale-3,yy=(y+(sy+.5)/SAMPLES)/scale-3-vertical;
            if(visual)refined_visual_sample(xx,yy,width,&sa,&sp);
            else sample(xx,yy,width,&sa,&sp);
            p+=sp;a+=sa;
        }
        p/=SAMPLES*SAMPLES;a/=SAMPLES*SAMPLES;
        if(!visual)corrections((x+.5)/scale-3,(y+.5)/scale-3-vertical,width,&p,&a,flat);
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
    return render_button_impl(width,height,scale,pw,ph,rgba,scale!=1.,false,NULL,NULL);
}

bool render_flat_button(int width,int height,int pw,int ph,int gray,uint8_t *rgba)
{
    return render_button_impl(width,height,1.,pw,ph,rgba,false,gray,NULL,NULL);
}

bool render_visual_button(int width,int height,double scale,int pw,int ph,uint8_t *rgba)
{
    return render_button_impl(width,height,scale,pw,ph,rgba,true,false,NULL,NULL);
}

bool render_visual_layer_precise(int width,int height,double scale,int pw,int ph,double *premul,double *alpha)
{
    return render_button_impl(width,height,scale,pw,ph,NULL,true,false,premul,alpha);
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
        if(correction_basis(x+.5-3,y+.5-3,96,basis+(size_t)i*BASIS_COUNT)!=BASIS_COUNT)return 0;
    }
    return BASIS_COUNT;
}

/* Shared premultiplied layer fields for independent rounded-control models.
 * Color and coverage are fitted separately so the same control can be
 * composited exactly over another neutral backing. */
#include "RoundedLayer.h"

static void rounded_exact_basis(double x,double y,int width,double *fields)
{
    held_basis(x,y,width,fields);
    /* Ordered compositor quantization is periodic along the fill. The
     * narrow rim and contact-shadow bands carry its independent phases. */
    const double centers[]={3.5,5.5,8.5,23.5,26.5};
    const double pi=3.14159265358979323846;
    int k=HELD_BASIS_COUNT;
    for(int b=0;b<5;b++) {
        double weight=exp(-.5*pow((y-centers[b])/.55,2));
        fields[k++]=weight;
        for(int n=1;n<8;n++) {
            double phase=2*pi*n*x/16;
            fields[k++]=weight*cos(phase);fields[k++]=weight*sin(phase);
        }
        fields[k++]=weight*sin(pi*x);
    }
}

int NXTTigerRoundedFields(int width,int height,double *base,double *basis,double *visual)
{
    if(width<2*CAP||height<ART_HEIGHT||!base||!basis||!visual)return 0;
    const int w=width+6,h=height+6;
    double vertical=(height-34)/2.;
    for(int y=0;y<h;y++)for(int x=0;x<w;x++) {
        size_t i=(size_t)y*w+x;
        double a=0,p=0,*row=visual+i*HELD_VISUAL_COUNT;
        memset(row,0,HELD_VISUAL_COUNT*sizeof(double));
        for(int sy=0;sy<SAMPLES;sy++)for(int sx=0;sx<SAMPLES;sx++) {
            double xx=x+(sx+.5)/SAMPLES-3,yy=y+(sy+.5)/SAMPLES-3-vertical;
            double sa,sp,fields[HELD_VISUAL_COUNT];
            sample(xx,yy,width,&sa,&sp);a+=sa;p+=sp;
            held_visual_fields(xx,yy,width,&sa,fields);
            for(int k=0;k<HELD_VISUAL_COUNT;k++)row[k]+=fields[k]/(SAMPLES*SAMPLES);
        }
        base[2*i]=p*255/(SAMPLES*SAMPLES);base[2*i+1]=a*255/(SAMPLES*SAMPLES);
        rounded_exact_basis(x+.5-3,y+.5-3-vertical,width,basis+i*NXT_ROUNDED_EXACT_FIELDS);
    }
    return NXT_ROUNDED_EXACT_FIELDS;
}

bool NXTTigerRoundedProfileRaster(const NXTTigerRoundedProfile *profile,int width,int height,int reference_width,
                                   double scale,int w,int h,bool visual,uint8_t *raw)
{
    if(!profile||!raw||width<2*CAP||height<ART_HEIGHT||!isfinite(scale)||scale<1||scale>8||
       w!=(int)ceil((width+6)*scale)||h!=(int)ceil((height+6)*scale))return false;
    double vertical=(height-34)/2.;
    for(int y=0;y<h;y++)for(int x=0;x<w;x++) {
        double v[4]={0};
        if(visual) {
            double fields[HELD_VISUAL_COUNT]={0};
            for(int sy=0;sy<SAMPLES;sy++)for(int sx=0;sx<SAMPLES;sx++) {
                double a,b[HELD_VISUAL_COUNT];
                held_visual_fields((x+(sx+.5)/SAMPLES)/scale-3,(y+(sy+.5)/SAMPLES)/scale-3-vertical,width,&a,b);
                for(int k=0;k<HELD_VISUAL_COUNT;k++)fields[k]+=b[k]/(SAMPLES*SAMPLES);
            }
            for(int c=0;c<4;c++)for(int k=0;k<HELD_VISUAL_COUNT;k++)v[c]+=fields[k]*profile->visual[c*HELD_VISUAL_COUNT+k];
        } else {
            double a=0,p=0,fields[NXT_ROUNDED_EXACT_FIELDS];
            for(int sy=0;sy<SAMPLES;sy++)for(int sx=0;sx<SAMPLES;sx++) {
                double sa,sp;
                sample((x+(sx+.5)/SAMPLES)/scale-3,(y+(sy+.5)/SAMPLES)/scale-3-vertical,width,&sa,&sp);
                a+=sa;p+=sp;
            }
            rounded_exact_basis(fitted_x((x+.5)/scale-3,width,reference_width),
                                (y+.5)/scale-3-vertical,reference_width,fields);
            for(int c=0;c<4;c++) {
                v[c]=(c==3?a:p)/(SAMPLES*SAMPLES);
                for(int k=0;k<NXT_ROUNDED_EXACT_FIELDS;k++)v[c]+=fields[k]*profile->exact[c*NXT_ROUNDED_EXACT_FIELDS+k];
            }
        }
        size_t i=((size_t)y*w+x)*4;
        raw[i+3]=(uint8_t)lround(clamp(v[3],0,1)*255);
        for(int c=0;c<3;c++)raw[i+c]=(uint8_t)lround(clamp(v[c],0,clamp(v[3],0,1))*255);
    }
    return true;
}
