#include "RoundedLayer.h"
#include "hidpi/ScaleRatio.h"
#include <math.h>
#include <stdlib.h>
#include <string.h>

bool smooth_conserve_integrals(uint8_t *,int,int,int,const uint8_t *);
struct NXTTigerRoundedFrame {
    int w,h,p,q,pw,ph;
    uint8_t *paper,*mask,*raw[2],*device[2],*anchor;
    uint8_t *halo;
    double caption_gray;
};
static double clamp(double v,double lo,double hi){return fmin(hi,fmax(lo,v));}
static uint8_t caption_color(unsigned value,unsigned mask,double gray)
{
    if(value>255)value=255;
    if(!gray)return (uint8_t)(value*mask/255);
    return (uint8_t)(value+(gray-value)*(255-mask)/255.);
}
static unsigned with_halo(unsigned value,const uint8_t *halo,size_t i,int c)
{
    return halo?halo[i*4+c]+value*(255-halo[i*4+3])/255:value;
}

static bool covered(const uint8_t *raw,int w,int h,int x,int y)
{
    return x>=0&&x<w&&y>=0&&y<h&&raw[4*((size_t)y*w+x)+3]>=128;
}

static double halo_weight(const NXTTigerRoundedHalo *halo,double x,double y)
{
    x=fabs(x);y+=2;
    if(x>2||y<0||y>4)return 0;
    int ix=(int)floor(x),iy=(int)floor(y);
    int jx=ix<2?ix+1:ix,jy=iy<4?iy+1:iy;
    double fx=x-ix,fy=y-iy;
    return (1-fy)*((1-fx)*halo->kernel[iy][ix]+fx*halo->kernel[iy][jx])+
           fy*((1-fx)*halo->kernel[jy][ix]+fx*halo->kernel[jy][jx]);
}

bool NXTTigerRoundedHaloRaster(const NXTTigerRoundedHalo *halo,const uint8_t *raw,
                               int w,int h,double scale,uint8_t *output)
{
    if(!halo||!raw||!output||w<=0||h<=0||scale<1)return false;
    size_t n=(size_t)w*h;
    uint8_t *edge=calloc(n,1);
    if(!edge)return false;
    int spread=(int)lround(scale),radius=(int)floor(2*scale);
    for(int y=0;y<h;y++)for(int x=0;x<w;x++)
        edge[(size_t)y*w+x]=!covered(raw,w,h,x,y)&&
            (covered(raw,w,h,x-spread,y)||covered(raw,w,h,x+spread,y)||
             covered(raw,w,h,x,y-spread)||covered(raw,w,h,x,y+spread));
    for(int y=0;y<h;y++)for(int x=0;x<w;x++) {
        double sum=0;
        for(int dy=-radius;dy<=radius;dy++)for(int dx=-radius;dx<=radius;dx++) {
            int sx=x-dx,sy=y-dy;
            if(sx>=0&&sx<w&&sy>=0&&sy<h&&edge[(size_t)sy*w+sx])
                sum+=halo_weight(halo,dx/scale,dy/scale);
        }
        unsigned mask=(unsigned)(3*lround(clamp(sum/(scale*scale)+(sum>0?halo->bias:0),0,85)));
        size_t i=((size_t)y*w+x)*4;
        for(int c=0;c<4;c++)output[i+c]=(uint8_t)((mask*halo->color[c]+254)/255);
    }
    free(edge);return true;
}
static uint8_t blend(uint8_t a,uint8_t b,int phase,int steps)
{
    unsigned n=(unsigned)a*(steps-phase)+(unsigned)b*phase;
    unsigned q=n/(unsigned)steps,r=n%(unsigned)steps;
    /* The original binary rounds the premultiplied pulse before compositing. */
    return (uint8_t)(q+(2*r>(unsigned)steps||(2*r==(unsigned)steps&&(q&1))));
}
static void logical_frame(NXTTigerRoundedFrame *f,int phase,int steps,uint8_t *rgb)
{
    size_t n=(size_t)f->w*f->h;
    for(size_t i=0;i<n;i++) {
        unsigned alpha=blend(f->raw[0][4*i+3],f->raw[1][4*i+3],phase,steps);
        for(int c=0;c<3;c++) {
            unsigned color=blend(f->raw[0][4*i+c],f->raw[1][4*i+c],phase,steps);
            unsigned value=color+(unsigned)f->paper[i]*(255-alpha)/255;
            rgb[3*i+c]=caption_color(with_halo(value,f->halo,i,c),f->mask[i],f->caption_gray);
        }
    }
}
static bool caption_mask(const NXTTigerRoundedModel *model,const NXTTigerRoundedVariant *variant,
                         int width,int height,double scale,int w,int h,uint8_t *mask)
{
    const NXTTigerCaptionModel *caption=variant->caption;
    memset(mask,255,(size_t)w*h);
    return !caption||NXTTigerDrawCaptionMask(mask,w,h,scale,(width-model->width)/2.,(height-model->height)/2.,
        caption->outline,caption->segment_count,caption->ends,caption->glyph_count,caption->gamma);
}
static uint8_t physical_background(const NXTTigerRoundedFrame *f,int x,int y)
{
    int p=f->p,q=f->q,w=f->w,h=f->h;
    unsigned sum=0;
    for(int iy=y*q/p;iy<=((y+1)*q-1)/p;iy++)for(int ix=x*q/p;ix<=((x+1)*q-1)/p;ix++) {
        int wx=fmin((ix+1)*p,(x+1)*q)-fmax(ix*p,x*q);
        int wy=fmin((iy+1)*p,(y+1)*q)-fmax(iy*p,y*q);
        sum+=wx*wy*f->paper[(size_t)(iy<h?iy:h-1)*w+(ix<w?ix:w-1)];
    }
    return (uint8_t)((2*sum+q*q)/(2*q*q));
}
static void composite(const uint8_t *raw,const uint8_t *mask,const uint8_t *paper,
                      const uint8_t *halo,double gray,size_t n,uint8_t *rgb)
{
    for(size_t i=0;i<n;i++)for(int c=0;c<3;c++) {
        unsigned value=raw[4*i+c]+(unsigned)paper[i]*(255-raw[4*i+3])/255;
        rgb[3*i+c]=caption_color(with_halo(value,halo,i,c),mask[i],gray);
    }
}
static bool device_profile(NXTTigerRoundedFrame *f,const NXTTigerRoundedModel *model,
                           const NXTTigerRoundedVariant *variant,const NXTTigerRoundedProfile *profile,
                           int width,int height,int endpoint)
{
    int w=f->w,h=f->h,p=f->p,q=f->q,pw=f->pw,ph=f->ph;
    size_t n=(size_t)w*h,m=(size_t)pw*ph;
    uint8_t *anchor=malloc(n*3),*raw=malloc(m*4),*mask=malloc(m),*paper=malloc(m);
    uint8_t *base=malloc(n*3),*base_raw=malloc(n*4),*plane=malloc(m),*logical=malloc(n);
    uint8_t *device_halo=variant->halo?malloc(m*4):NULL,*base_halo=variant->halo?malloc(n*4):NULL;
    bool ok=anchor&&raw&&mask&&paper&&base&&base_raw&&plane&&logical&&(!variant->halo||(device_halo&&base_halo));
    double scale=(double)p/q;
    if(ok) {
        composite(f->raw[endpoint],f->mask,f->paper,f->halo,f->caption_gray,n,anchor);
        for(int y=0;y<ph;y++)for(int x=0;x<pw;x++)paper[(size_t)y*pw+x]=physical_background(f,x,y);
        ok=NXTTigerRoundedProfileRaster(profile,width,height,model->width,scale,pw,ph,true,raw)&&
           caption_mask(model,variant,width,height,scale,pw,ph,mask);
    }
    if(ok&&variant->halo)ok=NXTTigerRoundedHaloRaster(variant->halo,raw,pw,ph,scale,device_halo);
    if(ok)composite(raw,mask,paper,device_halo,f->caption_gray,m,f->device[endpoint]);
    if(ok&&q==1)for(int c=0;c<3&&ok;c++) {
        for(size_t i=0;i<n;i++)logical[i]=anchor[3*i+c];
        for(size_t i=0;i<m;i++)plane[i]=f->device[endpoint][3*i+c];
        ok=smooth_conserve_integrals(plane,w,h,p,logical);
        for(size_t i=0;i<m;i++)f->device[endpoint][3*i+c]=plane[i];
    } else if(ok) {
        ok=NXTTigerRoundedProfileRaster(profile,width,height,model->width,1,w,h,true,base_raw);
        if(ok&&variant->halo)ok=NXTTigerRoundedHaloRaster(variant->halo,base_raw,w,h,1,base_halo);
        if(ok)composite(base_raw,f->mask,f->paper,base_halo,f->caption_gray,n,base);
        /* The independent native optical prior carries the geometric edge.
         * Apply only the continuous, edge-weighted logical correction. */
        if(ok)for(int y=0;y<ph;y++)for(int x=0;x<pw;x++)for(int c=0;c<3;c++) {
            size_t i=((size_t)y*pw+x)*3+c;
            uint8_t value=f->device[endpoint][i];
            double lx=clamp((x+.5)*q/p-.5,0,w-1),ly=clamp((y+.5)*q/p-.5,0,h-1);
            int x0=(int)floor(lx),y0=(int)floor(ly),x1=x0+1<w?x0+1:x0,y1=y0+1<h?y0+1:y0;
            double tx=lx-x0,ty=ly-y0;
            size_t samples[]={((size_t)y0*w+x0)*3+c,((size_t)y0*w+x1)*3+c,
                              ((size_t)y1*w+x0)*3+c,((size_t)y1*w+x1)*3+c};
            double weights[]={(1-tx)*(1-ty),tx*(1-ty),(1-tx)*ty,tx*ty};
            double delta=0,sum=0;
            for(int k=0;k<4;k++) {
                size_t j=samples[k];double distance=(base[j]-value)/32.;
                double weight=weights[k]/(1+distance*distance);
                delta+=weight*(anchor[j]-base[j]);sum+=weight;
            }
            f->device[endpoint][i]=(uint8_t)lround(clamp(value+(sum>0?delta/sum:0),0,255));
        }
    }
    free(anchor);free(raw);free(mask);free(paper);free(base);free(base_raw);free(plane);free(logical);
    free(device_halo);free(base_halo);return ok;
}

void NXTTigerReleaseRoundedFrame(NXTTigerRoundedFrame *f)
{
    if(!f)return;
    free(f->paper);free(f->mask);free(f->raw[0]);free(f->raw[1]);free(f->device[0]);free(f->device[1]);
    free(f->anchor);free(f->halo);free(f);
}
NXTTigerRoundedFrame *NXTTigerPrepareRoundedFrame(const NXTTigerRoundedModel *model,const NXTTigerRoundedVariant *variant,
                                                int width,int height,int p,int q,const uint8_t *background)
{
    if(!model||!variant||!background||q<=0||p<q||width<40||height<24||width>4096||height>4096)return NULL;
    NXTTigerReduceScale(&p,&q);
    if(p>128||p>8*q)return NULL;
    NXTTigerRoundedFrame *f=calloc(1,sizeof(*f));if(!f)return NULL;
    f->w=width+6;f->h=height+6;f->p=p;f->q=q;f->pw=(f->w*p+q-1)/q;f->ph=(f->h*p+q-1)/q;
    size_t n=(size_t)f->w*f->h,m=(size_t)f->pw*f->ph;
    if(m>8*1024*1024){NXTTigerReleaseRoundedFrame(f);return NULL;}
    f->paper=malloc(n);f->mask=malloc(n);f->anchor=malloc(n*3);
    f->caption_gray=variant->caption_gray;
    if(variant->halo)f->halo=malloc(n*4);
    const NXTTigerRoundedProfile *profiles[]={variant->low,variant->high?variant->high:variant->low};
    bool ok=f->paper&&f->mask&&f->anchor&&(!variant->halo||f->halo);
    if(ok){memcpy(f->paper,background,n);ok=caption_mask(model,variant,width,height,1,f->w,f->h,f->mask);}
    for(int k=0;k<2&&ok;k++) {
        f->raw[k]=malloc(n*4);f->device[k]=p==q?NULL:malloc(m*3);
        ok=f->raw[k]&&(p==q||f->device[k]);
        if(ok&&k==1&&profiles[1]==profiles[0]) {
            memcpy(f->raw[1],f->raw[0],n*4);
            if(p!=q)memcpy(f->device[1],f->device[0],m*3);
        } else if(ok) {
            ok=NXTTigerRoundedProfileRaster(profiles[k],width,height,model->width,1,f->w,f->h,false,f->raw[k]);
            if(ok&&k==0&&variant->halo)ok=NXTTigerRoundedHaloRaster(variant->halo,f->raw[k],f->w,f->h,1,f->halo);
            if(ok&&p!=q)ok=device_profile(f,model,variant,profiles[k],width,height,k);
        }
    }
    if(!ok){NXTTigerReleaseRoundedFrame(f);return NULL;}
    return f;
}

/* Interpolation of two conserved frames can leave a one-byte rounding
 * residual. Correct the integral locally without blurring their optical edges. */
static void correct_integrals(NXTTigerRoundedFrame *f,uint8_t *rgb)
{
    int p=f->p,w=f->w,h=f->h,pw=f->pw,area=p*p;
    for(int y=0;y<h;y++)for(int x=0;x<w;x++)for(int c=0;c<3;c++) {
        int target=f->anchor[3*((size_t)y*w+x)+c]*area,sum=0;
        for(int j=0;j<p;j++)for(int i=0;i<p;i++)sum+=rgb[3*((size_t)(y*p+j)*pw+x*p+i)+c];
        int remaining=target-sum;
        while(remaining)for(int j=0;j<p&&remaining;j++)for(int i=0;i<p&&remaining;i++) {
            uint8_t *v=rgb+3*((size_t)(y*p+j)*pw+x*p+i)+c;
            int change=remaining>0?1:-1;
            if((change>0&&*v<255)||(change<0&&*v>0)){*v+=change;remaining-=change;}
        }
    }
}

bool NXTTigerDrawRoundedFrame(NXTTigerRoundedFrame *f,int phase,int steps,uint8_t *rgb)
{
    if(!f||!rgb||steps<1||steps>1024||phase<0||phase>steps)return false;
    if(f->p==f->q){logical_frame(f,phase,steps,rgb);return true;}
    logical_frame(f,phase,steps,f->anchor);
    size_t n=(size_t)f->pw*f->ph*3;
    for(size_t i=0;i<n;i++)rgb[i]=blend(f->device[0][i],f->device[1][i],phase,steps);
    if(f->q==1)correct_integrals(f,rgb);
    else for(int y=0;y<f->ph;y++)for(int x=0;x<f->pw;x++)for(int c=0;c<3;c++) {
        uint8_t *v=rgb+3*((size_t)y*f->pw+x)+c;
        if(*v!=0&&*v!=255)continue;
        bool solid=true;
        for(int ay=y*f->q/f->p;ay<f->h&&ay<=((y+1)*f->q-1)/f->p;ay++)
            for(int ax=x*f->q/f->p;ax<f->w&&ax<=((x+1)*f->q-1)/f->p;ax++)
                if(f->anchor[3*((size_t)ay*f->w+ax)+c]!=*v)solid=false;
        if(!solid)*v=*v==0?1:254;
    }
    return true;
}
