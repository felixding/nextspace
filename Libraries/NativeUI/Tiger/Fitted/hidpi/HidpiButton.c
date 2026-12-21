/* Native-density pilot entry point. Both the logical anchor and the directly
 * rasterized device surface are produced from the independent C renderer. */
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <limits.h>

bool render_button(int width,int height,double scale,int pw,int ph,uint8_t *rgba);
bool render_flat_button(int width,int height,int pw,int ph,int gray,uint8_t *rgba);
bool render_visual_button(int width,int height,double scale,int pw,int ph,uint8_t *rgba);
bool render_visual_layer_precise(int width,int height,double scale,int pw,int ph,double *premul,double *alpha);
bool render_caption_gray(uint8_t *gray,int width,int height,double scale,double offset_x,double offset_y);
bool render_visual_caption_gray(uint8_t *gray,int width,int height,double scale,double offset_x,double offset_y);
bool render_visual_caption_precise(double *gray,int width,int height,double scale,double offset_x,double offset_y);
bool smooth_conserve_integrals(uint8_t *surface,int width,int height,int factor,const uint8_t *logical);

static int min_int(int a,int b){return a<b?a:b;}
static int max_int(int a,int b){return a>b?a:b;}

static bool render_on_background(int width,int height,double scale,int pw,int ph,const uint8_t *background,uint8_t *gray)
{
    size_t count=(size_t)pw*ph;
    uint8_t *rgba=malloc(count*4);if(!rgba)return false;
    int shade=background[0];
    bool flat=scale==1. && (shade==170 || shade==168);
    for(size_t i=0;i<count && flat;i++)flat=background[i]==shade;
    /* The standard neutral NEXTSPACE backdrop has its own measured
     * compositing quantization. The same geometry and basis are evaluated
     * with the calibrated coefficients before the HiDPI anchor is formed. */
    if(!(flat?render_flat_button(width,height,pw,ph,shade,rgba):render_button(width,height,scale,pw,ph,rgba))){free(rgba);return false;}
    for(size_t i=0;i<count;i++)gray[i]=(uint8_t)(rgba[4*i]+(background[i]*(255-rgba[4*i+3])+127)/255);
    free(rgba);
    return scale==1.?render_caption_gray(gray,pw,ph,scale,(width-96)/2.,(height-34)/2.):render_visual_caption_gray(gray,pw,ph,scale,(width-96)/2.,(height-34)/2.);
}

static bool render_visual_on_background(int width,int height,double scale,int pw,int ph,const uint8_t *background,uint8_t *gray)
{
    size_t count=(size_t)pw*ph;
    uint8_t *rgba=malloc(count*4);if(!rgba)return false;
    if(!render_visual_button(width,height,scale,pw,ph,rgba)){free(rgba);return false;}
    for(size_t i=0;i<count;i++)gray[i]=(uint8_t)(rgba[4*i]+(background[i]*(255-rgba[4*i+3])+127)/255);
    free(rgba);
    return render_visual_caption_gray(gray,pw,ph,scale,(width-96)/2.,(height-34)/2.);
}

/* Integrate the caller's logical backing over each physical pixel. The final
 * partial physical cell is extended with the last logical background sample. */
static void scale_background(const uint8_t *logical,int w,int h,uint8_t *physical,int pw,int ph,int p,int q)
{
    int denom=q*q;
    for(int y=0;y<ph;y++)for(int x=0;x<pw;x++) {
        int sum=0;
        for(int i=y*q/p;i<((y+1)*q+p-1)/p;i++) {
            int wy=min_int((y+1)*q,(i+1)*p)-max_int(y*q,i*p);
            for(int j=x*q/p;j<((x+1)*q+p-1)/p;j++) {
                int wx=min_int((x+1)*q,(j+1)*p)-max_int(x*q,j*p);
                sum+=wx*wy*logical[(size_t)min_int(i,h-1)*w+min_int(j,w-1)];
            }
        }
        physical[(size_t)y*pw+x]=(uint8_t)((2*sum+denom)/(2*denom));
    }
}

/* A shared subpixel grid partitions both logical and physical pixels exactly.
 * Preserve each logical pixel's unrounded integral while retaining the shape
 * detail of the independently rasterized procedural surface. */
static int gcd_int(int a,int b){while(b){int r=a%b;a=b;b=r;}return a;}

bool render_shared_button_surface_gray(int width,int height,int numerator,int denominator,const uint8_t *logical_background,int shared_width,int shared_height,uint8_t *surface)
{
    if(!logical_background||!surface||width<40||height<32||width>4096||height>4096||denominator<=0||numerator<denominator||numerator>128)return false;
    int gcd=gcd_int(numerator,denominator),p=numerator/gcd;
    int w=width+6,h=height+6;
    if(p>8||shared_width!=w*p||shared_height!=h*p)return false;
    if(p==1)return render_on_background(width,height,1.,w,h,logical_background,surface);
    uint8_t *anchor=malloc((size_t)w*h),*back=malloc((size_t)shared_width*shared_height);
    if(!anchor||!back){free(anchor);free(back);return false;}
    /* Every shared-grid subpixel of the backing belongs to exactly one
     * logical pixel. The complete control is rendered before conservation. */
    scale_background(logical_background,w,h,back,shared_width,shared_height,p,1);
    bool ok=render_on_background(width,height,1.,w,h,logical_background,anchor)&&
        render_on_background(width,height,(double)p,shared_width,shared_height,back,surface);
    if(ok)ok=smooth_conserve_integrals(surface,w,h,p,anchor);
    free(anchor);free(back);return ok;
}

bool sample_shared_surface_gray(const uint8_t *surface,int sw,int sh,int cell_width,int pw,int ph,uint8_t *output)
{
    if(!surface||!output||sw<=0||sh<=0||cell_width<=0||cell_width>128||pw!=(sw+cell_width-1)/cell_width||ph!=(sh+cell_width-1)/cell_width)return false;
    int area=cell_width*cell_width;
    for(int y=0;y<ph;y++)for(int x=0;x<pw;x++) {
        int sum=0;
        for(int dy=0;dy<cell_width;dy++)for(int dx=0;dx<cell_width;dx++) {
            int sy=min_int(y*cell_width+dy,sh-1),sx=min_int(x*cell_width+dx,sw-1);
            sum+=surface[(size_t)sy*sw+sx];
        }
        output[(size_t)y*pw+x]=(uint8_t)((2*sum+area)/(2*area));
    }
    return true;
}

bool render_shared_hidpi_button_gray(int width,int height,int numerator,int denominator,const uint8_t *logical_background,int pw,int ph,uint8_t *output)
{
    if(!logical_background||!output||width<40||height<32||width>4096||height>4096||denominator<=0||numerator<denominator||numerator>128)return false;
    int gcd=gcd_int(numerator,denominator),p=numerator/gcd,q=denominator/gcd;
    if(p>8)return false;
    int sw=(width+6)*p,sh=(height+6)*p;
    if(pw!=(sw+q-1)/q||ph!=(sh+q-1)/q)return false;
    uint8_t *surface=malloc((size_t)sw*sh);if(!surface)return false;
    bool ok=render_shared_button_surface_gray(width,height,p,q,logical_background,sw,sh,surface)&&
        sample_shared_surface_gray(surface,sw,sh,q,pw,ph,output);
    free(surface);return ok;
}

bool preserve_reconstructed_residual_gray(uint8_t *pixels,const uint8_t *target,const uint8_t *native_prior,const double *logical_prior,int width,int height,int dw,int dh,int p,int q);

/* Export the independently drawn visual prior for evaluation of the logical
 * calibration residual. It never uses the Tiger reference screenshot. */
bool render_visual_prior_gray(int width,int height,int numerator,int denominator,const uint8_t *logical_background,int pw,int ph,uint8_t *output)
{
    if(!logical_background||!output||width<40||height<32||width>4096||height>4096||denominator<=0||numerator<denominator||numerator>128)return false;
    int w=width+6,h=height+6;if(pw!=(w*numerator+denominator-1)/denominator||ph!=(h*numerator+denominator-1)/denominator)return false;
    if(numerator==denominator)return render_visual_on_background(width,height,1.,w,h,logical_background,output);
    uint8_t *back=malloc((size_t)pw*ph);if(!back)return false;
    scale_background(logical_background,w,h,back,pw,ph,numerator,denominator);bool ok=render_visual_on_background(width,height,(double)numerator/denominator,pw,ph,back,output);
    free(back);return ok;
}

/* The logical smooth baseline is integrated in floating point before the
 * device quantizer. This avoids asking saturated white pixels to carry a
 * residual introduced only by rounding the baseline itself. */
bool render_visual_logical_precise(int width,int height,const uint8_t *background,int w,int h,double *gray)
{
    if(!background||!gray||w!=width+6||h!=height+6)return false;
    size_t n=(size_t)w*h;
    double *p=malloc(n*sizeof(double)),*a=malloc(n*sizeof(double));
    if(!p||!a){free(p);free(a);return false;}
    bool ok=render_visual_layer_precise(width,height,1.,w,h,p,a);
    if(ok) {
        for(size_t i=0;i<n;i++)gray[i]=p[i]*255+background[i]*(1-a[i]);
        ok=render_visual_caption_precise(gray,w,h,1.,(width-96)/2.,(height-34)/2.);
    }
    free(p);free(a);return ok;
}

bool render_reconstructed_hidpi_button_gray(int width,int height,int numerator,int denominator,const uint8_t *logical_background,int pw,int ph,uint8_t *output)
{
    if(denominator<=0||numerator<denominator)return false;
    int gcd=gcd_int(numerator,denominator),p=numerator/gcd,q=denominator/gcd;
    if(q==1)return render_shared_hidpi_button_gray(width,height,p,q,logical_background,pw,ph,output);
    int w=width+6,h=height+6;
    if(!render_visual_prior_gray(width,height,p,q,logical_background,pw,ph,output))return false;
    size_t count=(size_t)pw*ph;
    uint8_t *anchor=malloc((size_t)w*h),*native_prior=malloc(count);double *logical_prior=malloc((size_t)w*h*sizeof(double));
    if(!anchor||!logical_prior||!native_prior){free(anchor);free(logical_prior);free(native_prior);return false;}
    memcpy(native_prior,output,count);
    bool ok=render_on_background(width,height,1.,w,h,logical_background,anchor)&&
        render_visual_logical_precise(width,height,logical_background,w,h,logical_prior)&&
        preserve_reconstructed_residual_gray(output,anchor,native_prior,logical_prior,w,h,pw,ph,p,q);
    free(anchor);free(logical_prior);free(native_prior);return ok;
}

/* The public pilot entry point uses the smooth device-resolution path. */
bool render_hidpi_button_gray(int width,int height,int numerator,int denominator,const uint8_t *logical_background,int pw,int ph,uint8_t *output)
{
    return render_reconstructed_hidpi_button_gray(width,height,numerator,denominator,logical_background,pw,ph,output);
}
