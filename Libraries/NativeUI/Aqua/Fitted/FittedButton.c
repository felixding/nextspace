/* Compose the independently fitted face and caption for the AppKit theme.
 * GPL-2.0-or-later. */
#include "../TigerPushButton.h"
#include <math.h>
#include <stdlib.h>
#include <string.h>

bool render_hidpi_button_gray(int,int,int,int,const uint8_t *,int,int,uint8_t *);
bool render_button(int,int,double,int,int,uint8_t *);
bool render_caption_gray(uint8_t *,int,int,double,double,double);
bool render_visual_caption_gray(uint8_t *,int,int,double,double,double);
bool render_held_face(int,int,double,int,int,int,int,uint8_t *,double *);
bool render_held_visual_face(int,int,double,int,int,int,int,uint8_t *,double *);
bool render_disabled_face(int,int,double,int,int,int,uint8_t *,double *);
bool render_disabled_visual_face(int,int,double,int,int,int,uint8_t *,double *);
bool render_focus_face(int,int,double,int,int,int,int,uint8_t *,double *);
bool render_focus_visual_face(int,int,double,int,int,int,int,uint8_t *,double *);
bool render_held_caption_remaining(uint8_t *,int,int,double,double,double);
bool render_visual_caption_precise(double *,int,int,double,double,double);
bool smooth_conserve_integrals(uint8_t *,int,int,int,const uint8_t *);

bool NXTTigerRasterFittedCancel(int width,int height,int numerator,int denominator,
                               const uint8_t *logicalBackground,
                               int pixelWidth,int pixelHeight,uint8_t *rgba)
{
  if (!rgba || numerator<=0 || denominator<=0 || pixelWidth<=0 || pixelHeight<=0 ||
      width<40 || height<32 || pixelWidth>8192 || pixelHeight>8192 ||
      (size_t)pixelWidth*pixelHeight>8*1024*1024) return false;
  size_t count=(size_t)pixelWidth*pixelHeight;
  uint8_t *gray=malloc(count);
  if (!gray) return false;
  bool ok=false;
  if (logicalBackground && render_hidpi_button_gray(width,height,numerator,denominator,
        logicalBackground,pixelWidth,pixelHeight,gray)) {
    for (size_t i=0;i<count;i++) {
      rgba[4*i]=rgba[4*i+1]=rgba[4*i+2]=gray[i];
      rgba[4*i+3]=255;
    }
    ok=true;
  } else {
    // Transparent destinations (including foreign toolkit render targets)
    // retain their application-owned background.
    double scale=(double)numerator/denominator;
    memset(gray,255,count);
    ok=render_button(width,height,scale,pixelWidth,pixelHeight,rgba) &&
       (scale==1 ? render_caption_gray : render_visual_caption_gray)(gray,pixelWidth,pixelHeight,
             scale,(width-96)/2.,(height-34)/2.);
    if (ok) for (size_t i=0;i<count;i++) {
      unsigned remaining=gray[i];
      unsigned p=(rgba[4*i]*remaining+127)/255;
      unsigned a=255-((255-rgba[4*i+3])*remaining+127)/255;
      rgba[4*i]=rgba[4*i+1]=rgba[4*i+2]=p;
      rgba[4*i+3]=a;
    }
  }
  free(gray);
  return ok;
}

static bool state_channel(int width,int height,double scale,int pw,int ph,int shade,int channel,
                          uint8_t *pixels,int state)
{
  size_t count=(size_t)pw*ph;
  uint8_t *remaining=malloc(count);
  if (!remaining) return false;
  memset(remaining,255,count);
  bool disabled=state==1;
  bool ok=(disabled?render_disabled_face(width,height,scale,pw,ph,shade,pixels,NULL):
          (state==2?render_focus_face:render_held_face)(width,height,scale,pw,ph,shade,channel,pixels,NULL)) &&
    (scale==1 ? render_held_caption_remaining : render_visual_caption_gray)(remaining,pw,ph,scale,
        (width-96)/2.,(height-34)/2.);
  int channels=disabled||channel>=0?1:3;
  if (ok) for (size_t i=0;i<count;i++)for(int c=0;c<channels;c++) {
    size_t index=i*channels+c;
    if(disabled) {
      double tint=.500023*255;
      pixels[index]=(uint8_t)(pixels[index]+(tint-pixels[index])*(255-remaining[i])/255.);
    } else pixels[index]=(uint8_t)((unsigned)pixels[index]*remaining[i]/255);
  }
  free(remaining);
  return ok;
}

/* At a fractional boundary one physical sample can contribute to several
 * logical samples. Keep one byte of headroom when any of those logical
 * samples is below full coverage, so a saturated prior cannot hide it. */
static bool state_visual_prior(int width,int height,int p,int q,int pw,int ph,int shade,int channel,
                               const uint8_t *anchor,uint8_t *prior,int state)
{
  if(!state_channel(width,height,(double)p/q,pw,ph,shade,channel,prior,state))return false;
  bool disabled=state==1;
  int w=width+6,h=height+6;
  int channels=disabled||channel>=0?1:3;
  size_t logicalCount=(size_t)w*h;
  double *base=malloc(logicalCount*channels*sizeof(double)),*remaining=malloc(logicalCount*sizeof(double));
  if(!base||!remaining){free(base);free(remaining);return false;}
  for(size_t i=0;i<logicalCount;i++)remaining[i]=255;
  bool ok=(disabled?render_disabled_visual_face(width,height,1.,w,h,shade,NULL,base):
          (state==2?render_focus_visual_face:render_held_visual_face)(width,height,1.,w,h,shade,channel,NULL,base))&&
    render_visual_caption_precise(remaining,w,h,1.,(width-96)/2.,(height-34)/2.);
  if(!ok){free(base);free(remaining);return false;}
  for(size_t i=0;i<logicalCount;i++)for(int c=0;c<channels;c++) {
    size_t index=i*channels+c;
    base[index]*=remaining[i]/255.;
    if(disabled)base[index]+=.500023*(255-remaining[i]);
  }
  free(remaining);
  // Interpolate only the calibrated lighting residual. The higher-density
  // outline, gel and caption are evaluated directly on the device grid.
  for(int y=0;y<ph;y++)for(int x=0;x<pw;x++)for(int c=0;c<channels;c++) {
    size_t i=((size_t)y*pw+x)*channels+c;
    double lx=fmin(w-1,fmax(0,(x+.5)*q/p-.5));
    double ly=fmin(h-1,fmax(0,(y+.5)*q/p-.5));
    int x0=(int)floor(lx),y0=(int)floor(ly);
    int x1=x0+1<w?x0+1:x0,y1=y0+1<h?y0+1:y0;
    double tx=lx-x0,ty=ly-y0;
    const size_t samples[]={(size_t)y0*w+x0,(size_t)y0*w+x1,(size_t)y1*w+x0,(size_t)y1*w+x1};
    double weights[]={(1-tx)*(1-ty),tx*(1-ty),(1-tx)*ty,tx*ty};
    double delta=0,sum=0;
    for(int k=0;k<4;k++) {
      size_t sample=samples[k]*channels+c;
      double distance=(base[sample]-prior[i])/32.;
      double weight=weights[k]/(1+distance*distance);
      delta+=weight*(anchor[sample]-base[sample]);
      sum+=weight;
    }
    prior[i]=(uint8_t)lround(fmin(255,fmax(0,prior[i]+(sum>0?delta/sum:0))));
    if(prior[i]!=0&&prior[i]!=255)continue;
    int lastX=((x+1)*q-1)/p,lastY=((y+1)*q-1)/p;
    if(lastX>=w)lastX=w-1;
    if(lastY>=h)lastY=h-1;
    bool solid=true;
    for(int ay=y*q/p;ay<=lastY;ay++)for(int ax=x*q/p;ax<=lastX;ax++)
      if(anchor[((size_t)ay*w+ax)*channels+c]!=prior[i])solid=false;
    if(!solid)prior[i]=prior[i]==0?1:254;
  }
  free(base);
  return true;
}

bool nxs_held_visual_prior(int width,int height,int p,int q,int pw,int ph,int shade,int channel,
                          const uint8_t *anchor,uint8_t *prior)
{
  return state_visual_prior(width,height,p,q,pw,ph,shade,channel,anchor,prior,0);
}

bool nxs_disabled_visual_prior(int width,int height,int p,int q,int pw,int ph,int shade,int channel,
                              const uint8_t *anchor,uint8_t *prior)
{
  return state_visual_prior(width,height,p,q,pw,ph,shade,channel,anchor,prior,1);
}

bool nxs_focus_visual_prior(int width,int height,int p,int q,int pw,int ph,int shade,int channel,
                           const uint8_t *anchor,uint8_t *prior)
{
  return state_visual_prior(width,height,p,q,pw,ph,shade,channel,anchor,prior,2);
}

static bool raster_state_cancel(int width,int height,int numerator,int denominator,
                                const uint8_t *background,int pw,int ph,uint8_t *rgba,int state)
{
  if (!background||!rgba||width<40||width>4096||height<32||height>4096||
      denominator<=0||numerator<denominator||numerator>128||
      pw<=0||ph<=0||pw>8192||ph>8192||(size_t)pw*ph>8*1024*1024) return false;
  int w=width+6,h=height+6;
  if (pw!=(w*numerator+denominator-1)/denominator||ph!=(h*numerator+denominator-1)/denominator) return false;
  size_t logicalCount=(size_t)w*h,count=(size_t)pw*ph;
  int shade=background[0];
  if (shade!=168&&shade!=170)return false;
  for (size_t i=0;i<logicalCount;i++)if(background[i]!=shade)return false;
  int a=numerator,b=denominator;
  while (b) {int rest=a%b;a=b;b=rest;}
  int p=numerator/a,q=denominator/a;
  bool disabled=state==1;
  int channels=disabled?1:3;
  uint8_t *anchor=malloc(logicalCount*channels),*pixels=malloc(count*channels);
  if(!anchor||!pixels) {
    free(anchor);free(pixels);return false;
  }
  bool ok=state_channel(width,height,1.,w,h,shade,-1,anchor,state);
  if(p==q)memcpy(pixels,anchor,logicalCount*channels);
  else if(ok&&q==1) {
    uint8_t *logicalPlane=malloc(logicalCount),*physicalPlane=malloc(count);
    ok=logicalPlane&&physicalPlane&&state_channel(width,height,(double)p/q,pw,ph,shade,-1,pixels,state);
    for(int c=0;c<channels&&ok;c++) {
      for(size_t i=0;i<logicalCount;i++)logicalPlane[i]=anchor[channels*i+c];
      for(size_t i=0;i<count;i++)physicalPlane[i]=pixels[channels*i+c];
      ok=smooth_conserve_integrals(physicalPlane,w,h,p,logicalPlane);
      if(ok)for(size_t i=0;i<count;i++)pixels[channels*i+c]=physicalPlane[i];
    }
    free(logicalPlane);free(physicalPlane);
  } else if(ok) {
    // The fractional prior already contains the exact logical calibration
    // residual, including endpoint headroom for neighboring logical cells.
    ok=state_visual_prior(width,height,p,q,pw,ph,shade,-1,anchor,pixels,state);
  }
  if(ok)for(size_t i=0;i<count;i++) {
    if(disabled)rgba[4*i]=rgba[4*i+1]=rgba[4*i+2]=pixels[i];
    else memcpy(rgba+4*i,pixels+3*i,3);
    rgba[4*i+3]=255;
  }
  free(anchor);free(pixels);
  return ok;
}

bool NXTTigerRasterHeldCancel(int width,int height,int numerator,int denominator,
                             const uint8_t *background,int pw,int ph,uint8_t *rgba)
{
  return raster_state_cancel(width,height,numerator,denominator,background,pw,ph,rgba,0);
}

bool NXTTigerRasterDisabledCancel(int width,int height,int numerator,int denominator,
                                 const uint8_t *background,int pw,int ph,uint8_t *rgba)
{
  return raster_state_cancel(width,height,numerator,denominator,background,pw,ph,rgba,1);
}

bool NXTTigerRasterFocusedCancel(int width,int height,int numerator,int denominator,
                                const uint8_t *background,int pw,int ph,uint8_t *rgba)
{
  return raster_state_cancel(width,height,numerator,denominator,background,pw,ph,rgba,2);
}
