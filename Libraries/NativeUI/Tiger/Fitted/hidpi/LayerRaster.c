#include "LayerRaster.h"
#include "ScaleRatio.h"
#include <stdlib.h>
#include <stddef.h>

bool smooth_conserve_integrals(uint8_t *,int,int,int,const uint8_t *);

/* Correct independently conserved premultiplied channels without losing
 * their logical-cell integrals. Every color sample must fit its alpha. */
static void conserve_premultiplied(uint8_t *samples,int width,int height,int factor)
{
    int stride=width*factor;
    for(int y=0;y<height;y++)for(int x=0;x<width;x++)for(int c=0;c<3;c++) {
        unsigned excess=0;
        for(int dy=0;dy<factor;dy++)for(int dx=0;dx<factor;dx++) {
            uint8_t *pixel=samples+4*((size_t)(y*factor+dy)*stride+x*factor+dx);
            if(pixel[c]>pixel[3]){excess+=pixel[c]-pixel[3];pixel[c]=pixel[3];}
        }
        for(int dy=0;excess&&dy<factor;dy++)for(int dx=0;excess&&dx<factor;dx++) {
            uint8_t *pixel=samples+4*((size_t)(y*factor+dy)*stride+x*factor+dx);
            unsigned room=pixel[3]-pixel[c],addition=room<excess?room:excess;
            pixel[c]+=addition;excess-=addition;
        }
    }
}

bool NXTTigerRasterLayer(int width,int height,int channels,int p,int q,
                        NXTTigerLayerDraw draw,void *context,uint8_t *output)
{
    if(width<=0||height<=0||channels<=0||!output||!draw||q<1||p<q)return false;
    NXTTigerReduceScale(&p,&q);
    if(p>8)return false;
    if(p==q)return draw(context,1,output);
    int sw=width*p,sh=height*p,w=(sw+q-1)/q,h=(sh+q-1)/q;
    size_t n=(size_t)width*height,m=(size_t)sw*sh;
    uint8_t *logical=malloc(n*channels),*samples=malloc(m*channels);
    uint8_t *anchor=malloc(n),*plane=malloc(m);
    bool ok=logical&&samples&&anchor&&plane&&draw(context,1,logical)&&draw(context,p,samples);
    for(int c=0;ok&&c<channels;c++) {
        for(size_t i=0;i<n;i++)anchor[i]=logical[i*channels+c];
        for(size_t i=0;i<m;i++)plane[i]=samples[i*channels+c];
        ok=smooth_conserve_integrals(plane,width,height,p,anchor);
        for(size_t i=0;i<m;i++)samples[i*channels+c]=plane[i];
    }
    if(ok&&channels==4)conserve_premultiplied(samples,width,height,p);
    if(ok)for(int y=0;y<h;y++)for(int x=0;x<w;x++)for(int c=0;c<channels;c++) {
        unsigned sum=0;
        for(int j=0;j<q;j++)for(int i=0;i<q;i++) {
            int sy=y*q+j,sx=x*q+i;
            sum+=samples[((size_t)(sy<sh?sy:sh-1)*sw+(sx<sw?sx:sw-1))*channels+c];
        }
        uint8_t value=(2*sum+q*q)/(2*q*q);
        if(q>1&&(value==0||value==255)) {
            bool solid=true;
            for(int ay=y*q/p;ay<height&&ay<=((y+1)*q-1)/p;ay++)
                for(int ax=x*q/p;ax<width&&ax<=((x+1)*q-1)/p;ax++)
                    if(logical[((size_t)ay*width+ax)*channels+c]!=value)solid=false;
            if(!solid)value=value==0?1:254;
        }
        output[((size_t)y*w+x)*channels+c]=value;
    }
    free(logical);free(samples);free(anchor);free(plane);return ok;
}
