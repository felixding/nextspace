/* Development renderer for a fitted RGB cap, fill and independent caption.
 * Reuse the shared procedural geometry, basis and optical prior. */
#include "ProceduralButton.c"
#include "hidpi/ScaleRatio.h"
#include "color_parameters.h"
#include <stdlib.h>

bool render_color_caption(uint8_t *,int,int,double);
bool smooth_conserve_integrals(uint8_t *,int,int,int,const uint8_t *);

int color_fit_fields(int width,int height,const uint8_t *backdrop,
                     double *base,double *alpha,double *basis)
{
    const int w=width+6,h=height+6;
    double vertical=(height-34)/2.;
    for(int y=0;y<h;y++)for(int x=0;x<w;x++) {
        double p=0,a=0;
        for(int sy=0;sy<SAMPLES;sy++)for(int sx=0;sx<SAMPLES;sx++) {
            double sa,sp;
            sample(x+(sx+.5)/SAMPLES-3,y+(sy+.5)/SAMPLES-3-vertical,width,&sa,&sp);
            p+=sp;a+=sa;
        }
        size_t i=(size_t)y*w+x;
        a/=SAMPLES*SAMPLES;p/=SAMPLES*SAMPLES;
        alpha[i]=a;base[i]=p*255+backdrop[i]*(1-a);
        held_basis(x+.5-3,y+.5-3-vertical,width,basis+i*HELD_BASIS_COUNT);
    }
    return HELD_BASIS_COUNT;
}

int color_visual_fields(int width,int height,double *alpha,double *basis)
{
    double vertical=(height-34)/2.;
    for(int y=0;y<height+6;y++)for(int x=0;x<width+6;x++) {
        size_t i=(size_t)y*(width+6)+x;
        double *row=basis+i*HELD_VISUAL_COUNT;
        memset(row,0,HELD_VISUAL_COUNT*sizeof(double));alpha[i]=0;
        for(int sy=0;sy<SAMPLES;sy++)for(int sx=0;sx<SAMPLES;sx++) {
            double a,fields[HELD_VISUAL_COUNT];
            held_visual_fields(x+(sx+.5)/SAMPLES-3,y+(sy+.5)/SAMPLES-3-vertical,width,&a,fields);
            alpha[i]+=a/(SAMPLES*SAMPLES);
            for(int k=0;k<HELD_VISUAL_COUNT;k++)row[k]+=fields[k]/(SAMPLES*SAMPLES);
        }
    }
    return HELD_VISUAL_COUNT;
}

bool color_render(int width,int height,double scale,int w,int h,
                  const uint8_t *background,uint8_t *output,int visual)
{
    if(!background||!output||width<2*CAP||height<ART_HEIGHT||scale<1||scale>8||
       w!=(int)ceil((width+6)*scale)||h!=(int)ceil((height+6)*scale))return false;
    size_t count=(size_t)w*h;
    uint8_t *ink=malloc(count);
    if(!ink)return false;
    memset(ink,255,count);
    if(!render_color_caption(ink,w,h,scale)){free(ink);return false;}
    double vertical=(height-34)/2.;
    for(int y=0;y<h;y++)for(int x=0;x<w;x++) {
        size_t i=(size_t)y*w+x;
        double v[3]={0};
        for(int sy=0;sy<SAMPLES;sy++)for(int sx=0;sx<SAMPLES;sx++) {
            double xx=(x+(sx+.5)/SAMPLES)/scale-3,yy=(y+(sy+.5)/SAMPLES)/scale-3-vertical;
            double a,p;
            if(visual) {
                double fields[HELD_VISUAL_COUNT];
                held_visual_fields(xx,yy,width,&a,fields);
                for(int c=0;c<3;c++) {
                    p=0;for(int k=0;k<HELD_VISUAL_COUNT;k++)p+=fields[k]*visual_color[c][k];
                    v[c]+=clamp(p,0,a)*255+background[i]*(1-a);
                }
            } else {
                sample(xx,yy,width,&a,&p);
                for(int c=0;c<3;c++)v[c]+=p*255+background[i]*(1-a);
            }
        }
        if(!visual) {
            double fields[HELD_BASIS_COUNT];
            held_basis((x+.5)/scale-3,(y+.5)/scale-3-vertical,width,fields);
            for(int c=0;c<3;c++)for(int k=0;k<HELD_BASIS_COUNT;k++)
                v[c]+=fields[k]*exact_color[c][k]*255*SAMPLES*SAMPLES;
        }
        for(int c=0;c<3;c++)output[3*i+c]=(uint8_t)((unsigned)lround(clamp(v[c]/(SAMPLES*SAMPLES),0,255))*ink[i]/255);
    }
    free(ink);return true;
}

static uint8_t physical_background(const uint8_t *logical,int w,int h,int x,int y,int p,int q)
{
    unsigned sum=0;
    for(int iy=y*q/p;iy<=((y+1)*q-1)/p;iy++)for(int ix=x*q/p;ix<=((x+1)*q-1)/p;ix++) {
        int wx=fmin((ix+1)*p,(x+1)*q)-fmax(ix*p,x*q);
        int wy=fmin((iy+1)*p,(y+1)*q)-fmax(iy*p,y*q);
        sum+=wx*wy*logical[(size_t)(iy<h?iy:h-1)*w+(ix<w?ix:w-1)];
    }
    return (uint8_t)((2*sum+q*q)/(2*q*q));
}

/* Reuse the integral-preserving native rendering method for RGB controls.
 * The caller supplies the logical backdrop. Neither the reference image nor
 * the fitted development-time arrays are required. */
bool color_render_native(int width,int height,int p,int q,const uint8_t *backdrop,
                         int pw,int ph,uint8_t *pixels)
{
    int w=width+6,h=height+6;
    if(!backdrop||!pixels||p<q||q<1||p>128||w<46||h<38||
       pw!=(w*p+q-1)/q||ph!=(h*p+q-1)/q)return false;
    NXTTigerReduceScale(&p,&q);
    size_t logical=(size_t)w*h,physical=(size_t)pw*ph;
    if(p==q)return color_render(width,height,1.,w,h,backdrop,pixels,0);
    uint8_t *anchor=malloc(logical*3),*background=malloc(physical);
    if(!anchor||!background){free(anchor);free(background);return false;}
    for(int y=0;y<ph;y++)for(int x=0;x<pw;x++)
        background[(size_t)y*pw+x]=physical_background(backdrop,w,h,x,y,p,q);
    bool ok=color_render(width,height,1.,w,h,backdrop,anchor,0)&&
        color_render(width,height,(double)p/q,pw,ph,background,pixels,1);
    if(ok&&q==1) {
        uint8_t *a=malloc(logical),*b=malloc(physical);
        ok=a&&b;
        for(int c=0;c<3&&ok;c++) {
            for(size_t i=0;i<logical;i++)a[i]=anchor[3*i+c];
            for(size_t i=0;i<physical;i++)b[i]=pixels[3*i+c];
            ok=smooth_conserve_integrals(b,w,h,p,a);
            if(ok)for(size_t i=0;i<physical;i++)pixels[3*i+c]=b[i];
        }
        free(a);free(b);
    } else if(ok) {
        uint8_t *base=malloc(logical*3);
        ok=base&&color_render(width,height,1.,w,h,backdrop,base,1);
        if(ok)for(int y=0;y<ph;y++)for(int x=0;x<pw;x++)for(int c=0;c<3;c++) {
            size_t i=((size_t)y*pw+x)*3+c;
            double lx=fmin(w-1,fmax(0,(x+.5)*q/p-.5));
            double ly=fmin(h-1,fmax(0,(y+.5)*q/p-.5));
            int x0=(int)floor(lx),y0=(int)floor(ly),x1=x0+1<w?x0+1:x0,y1=y0+1<h?y0+1:y0;
            double tx=lx-x0,ty=ly-y0;
            size_t samples[]={((size_t)y0*w+x0)*3+c,((size_t)y0*w+x1)*3+c,
                              ((size_t)y1*w+x0)*3+c,((size_t)y1*w+x1)*3+c};
            double weights[]={(1-tx)*(1-ty),tx*(1-ty),(1-tx)*ty,tx*ty};
            double delta=0,sum=0;
            for(int k=0;k<4;k++) {
                size_t j=samples[k];double distance=(base[j]-pixels[i])/32.;
                double weight=weights[k]/(1+distance*distance);
                delta+=weight*(anchor[j]-base[j]);sum+=weight;
            }
            pixels[i]=(uint8_t)lround(clamp(pixels[i]+(sum>0?delta/sum:0),0,255));
            if(pixels[i]!=0&&pixels[i]!=255)continue;
            bool solid=true;
            for(int ay=y*q/p;ay<=fmin(h-1,((y+1)*q-1)/p);ay++)
                for(int ax=x*q/p;ax<=fmin(w-1,((x+1)*q-1)/p);ax++)
                    if(anchor[((size_t)ay*w+ax)*3+c]!=pixels[i])solid=false;
            if(!solid)pixels[i]=pixels[i]==0?1:254;
        }
        free(base);
    }
    free(anchor);free(background);return ok;
}
