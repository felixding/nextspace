#include "LayerRaster.h"
#include "ScaleRatio.h"
#include <stdlib.h>
#include <stddef.h>
#include <pthread.h>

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

typedef struct {
    const uint8_t *logical;
    uint8_t *samples;
    size_t logical_count,sample_count;
    int width,height,factor,channels,channel;
    bool ok;
} ChannelConservation;

static void *conserve_channel(void *opaque)
{
    ChannelConservation *task=opaque;
    size_t n=task->logical_count,m=task->sample_count;
    int channels=task->channels,c=task->channel;
    uint8_t *anchor=malloc(n),*plane=malloc(m);
    task->ok=anchor&&plane;
    if(task->ok){
        for(size_t i=0;i<n;i++)anchor[i]=task->logical[i*channels+c];
        for(size_t i=0;i<m;i++)plane[i]=task->samples[i*channels+c];
        task->ok=smooth_conserve_integrals(plane,task->width,task->height,task->factor,anchor);
        if(task->ok)for(size_t i=0;i<m;i++)task->samples[i*channels+c]=plane[i];
    }
    free(anchor);free(plane);return NULL;
}

static bool same_channel(const uint8_t *pixels,size_t count,int channels,int a,int b)
{
    for(size_t i=0;i<count;i++)
        if(pixels[i*channels+a]!=pixels[i*channels+b])return false;
    return true;
}

static bool conserve_channels(const uint8_t *logical,uint8_t *samples,
                              int width,int height,int factor,int channels)
{
    size_t n=(size_t)width*height,m=n*factor*factor;
    /* Equal input and target planes have an equal deterministic solution.
     * Share that work for neutral colors before premultiplied color repair. */
    if(channels<=4){
        int source[4],unique=0;
        for(int c=0;c<channels;c++){
            source[c]=c;
            for(int a=0;a<c;a++)if(source[a]==a&&
                same_channel(logical,n,channels,c,a)&&same_channel(samples,m,channels,c,a)){
                source[c]=a;break;
            }
            if(source[c]==c)unique++;
        }
        /* Large panes can share the same channel workers as small wells.
         * Cap the parallel working set at 27M samples across the planes. */
        bool parallel=unique>1&&m>=2048&&m<=27000000u/unique;
        ChannelConservation tasks[4];pthread_t threads[4];bool launched[4]={false};
        int remaining=unique;
        for(int c=0;c<channels;c++)if(source[c]==c){
            tasks[c]=(ChannelConservation){logical,samples,n,m,width,height,factor,channels,c,false};
            remaining--;
            if(parallel&&remaining)launched[c]=pthread_create(&threads[c],NULL,conserve_channel,&tasks[c])==0;
            if(!launched[c])conserve_channel(&tasks[c]);
        }
        bool ok=true;
        for(int c=0;c<channels;c++)if(source[c]==c){
            if(launched[c])pthread_join(threads[c],NULL);
            ok=ok&&tasks[c].ok;
        }
        if(ok)for(int c=0;c<channels;c++)if(source[c]!=c){
            for(size_t i=0;i<m;i++)samples[i*channels+c]=samples[i*channels+source[c]];
        }
        return ok;
    }
    for(int c=0;c<channels;c++){
        ChannelConservation task={logical,samples,n,m,width,height,factor,channels,c,false};
        conserve_channel(&task);
        if(!task.ok)return false;
    }
    return true;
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
    bool ok=logical&&samples&&draw(context,1,logical)&&draw(context,p,samples);
    if(ok)ok=conserve_channels(logical,samples,width,height,p,channels);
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
    free(logical);free(samples);return ok;
}

/* A large continuous optical surface can use a bounded independent sample
 * grid. The grid is generated from its geometry and its logical-cell
 * integrals are conserved before integrating each native footprint. */
bool NXTTigerRasterLayerWithGrid(int width,int height,int channels,int p,int q,int maximum,
                                NXTTigerLayerDraw draw,void *context,uint8_t *output)
{
    if(width<=0||height<=0||channels<=0||!output||!draw||q<1||p<q||maximum<2||maximum>8)return false;
    NXTTigerReduceScale(&p,&q);
    if(p>8)return false;
    if(q==1||p<=maximum)return NXTTigerRasterLayer(width,height,channels,p,q,draw,context,output);
    int factor=maximum,sw=width*factor,sh=height*factor;
    int w=(width*p+q-1)/q,h=(height*p+q-1)/q;
    size_t n=(size_t)width*height,m=(size_t)sw*sh;
    uint8_t *logical=malloc(n*channels),*samples=malloc(m*channels);
    bool ok=logical&&samples&&draw(context,1,logical)&&draw(context,factor,samples);
    if(ok)ok=conserve_channels(logical,samples,width,height,factor,channels);
    if(ok&&channels==4)conserve_premultiplied(samples,width,height,factor);
    int side=q*factor,area=side*side;
    if(ok)for(int y=0;y<h;y++)for(int x=0;x<w;x++)for(int c=0;c<channels;c++){
        unsigned sum=0;
        int left=x*side,right=(x+1)*side,top=y*side,bottom=(y+1)*side;
        for(int sy=top/p;sy<=(bottom-1)/p;sy++){
            int wy=((sy+1)*p<bottom?(sy+1)*p:bottom)-(sy*p>top?sy*p:top);
            for(int sx=left/p;sx<=(right-1)/p;sx++){
                int wx=((sx+1)*p<right?(sx+1)*p:right)-(sx*p>left?sx*p:left);
                sum+=wx*wy*samples[((size_t)(sy<sh?sy:sh-1)*sw+(sx<sw?sx:sw-1))*channels+c];
            }
        }
        uint8_t value=(2*sum+area)/(2*area);
        if(value==0||value==255){
            bool solid=true;
            for(int ay=y*q/p;ay<height&&ay<=((y+1)*q-1)/p;ay++)
                for(int ax=x*q/p;ax<width&&ax<=((x+1)*q-1)/p;ax++)
                    if(logical[((size_t)ay*width+ax)*channels+c]!=value)solid=false;
            if(!solid)value=value==0?1:254;
        }
        output[((size_t)y*w+x)*channels+c]=value;
    }
    free(logical);free(samples);return ok;
}
