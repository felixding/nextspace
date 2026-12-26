#include "CapLayer.h"
#include "hidpi/LayerRaster.h"
#include <math.h>
#include <stdlib.h>
#include <string.h>

static double clamp(double x,double lo,double hi){return fmin(hi,fmax(lo,x));}

static void optical(const double *g,int w,int h,double x,double y,double *rgba)
{
    double hw=fmax(.5,w/2.-g[0]),hh=fmax(.5,(h-g[1]-g[2])/2.);
    double cy=(h+g[1]-g[2])/2.,r=g[3],edge=fmax(.1,g[4]);
    double dx=fabs(x-w/2.)-hw+r,dy=fabs(y-cy)-hh+r;
    double d=hypot(fmax(dx,0),fmax(dy,0))+fmin(fmax(dx,dy),0)-r;
    double body=clamp(.5-d/edge,0,1);
    double halo=g[5]*exp(-pow(fmax(d,0),2)/fmax(.1,g[6]))*(1-body);
    double rim=body-clamp(.5-(d+g[7])/edge,0,1);
    double t=clamp((y-g[1])/(h-g[1]-g[2]),0,1);
    double gloss=(2*t-1)*(2*t-1),accent=clamp((x-(w-g[8]))*1.5+.5,0,1);
    double gray=clamp(g[9]+g[10]*gloss,0,1);
    double color[3]={g[11],g[12],g[13]};
    for(int c=0;c<3;c++) {
        double value=(1-accent)*gray+accent*clamp(color[c]+g[10]*gloss,0,1);
        rgba[c]=(body-rim)*value+rim*g[14]+halo*(c==2?.65:c==1?.48:.3);
    }
    rgba[3]=body+halo;
}

bool NXTTigerCapBase(const double *geometry,int width,int height,int left,int tile,int right,double *output)
{
    if(!geometry||!output||width<1||height<1)return false;
    for(int y=0;y<height;y++)for(int x=0;x<width;x++){
        double sample=x+.5;
        if(x>=left&&x<width-right)sample=left+fmod(sample-left,tile);
        optical(geometry,width,height,sample,y+.5,output+4*((size_t)y*width+x));
    }
    return true;
}

/* Horizontal optical coordinates and cosine terms are independent of the
 * output row. Repeated center samples can also share the quantized source
 * pixel when their coordinates and edge blend agree exactly. */
typedef struct {
    double local, sample, blend;
    size_t basis;
    int region, source;
} CapColumn;

static double *prepare_columns(const NXTTigerCapProfile *m,int width,int scale,
                               bool smooth,CapColumn *columns,const int sizes[3])
{
    const double pi=3.14159265358979323846;
    int w=width*scale,period=m->tile*scale;
    int *previous=malloc((size_t)period*sizeof(*previous));
    if(!previous)return NULL;
    for(int i=0;i<period;i++)previous[i]=-1;
    size_t count=0;
    for(int x=0;x<w;x++) {
        double xx=(x+.5)/scale,local;
        int region;
        if(xx>=width-m->right){region=2;local=xx-(width-m->right);}
        else if(xx<m->left){region=0;local=xx;}
        else {region=1;local=fmod(xx-m->left,m->tile);}
        double sample=region==0?local:region==1?m->left+local:m->width-m->right+local;
        double blend=0;
        if(region==1&&smooth)blend=clamp(fmin(xx-m->left,width-m->right-xx),0,1);
        int source=x;
        if(region==1){
            int phase=x%period,last=previous[phase];
            if(last>=0&&columns[last].local==local&&columns[last].blend==blend)
                source=columns[last].source;
            previous[phase]=x;
        }
        columns[x]=(CapColumn){local,sample,blend,count,region,source};
        if(source==x)count+=sizes[region];
    }
    free(previous);
    double *basis=malloc(count*sizeof(*basis));
    if(!basis)return NULL;
    for(int x=0;x<w;x++)if(columns[x].source==x){
        const CapColumn *column=columns+x;int n=sizes[column->region];
        for(int i=0;i<n;i++)basis[column->basis+i]=cos(pi*i*column->local/n);
    }
    return basis;
}

typedef struct {
    const NXTTigerCapProfile *profile;
    int width,caption_x,caption_y;
    const uint8_t *background;
    const NXTTigerCaptionModel *caption;
    uint8_t ink;
} CapContext;

static bool cap_samples(const NXTTigerCapProfile *m,int width,int scale,
                        const uint8_t *background,uint8_t *output)
{
    if(!m||!output||scale<1||m->left<0||m->right<0||width<m->left+m->right||m->tile<1)return false;
    int height=m->height,w=width*scale,h=height*scale;
    /* A nearly uniform repeated optical field must remain smooth between
     * logical sample centers. Repeated variations greater than one channel
     * level are actual texture and retain their continuous model. */
    if(scale>1&&m->left==0&&m->right==0&&width>m->tile){
        int tile=m->tile;uint8_t *logical=malloc((size_t)tile*height*4);
        if(!logical)return false;
        bool uniform=cap_samples(m,tile,1,NULL,logical);
        for(int y=0;uniform&&y<height;y++)for(int c=0;c<4;c++){
            unsigned lo=255,hi=0;
            for(int x=0;x<tile;x++){
                unsigned v=logical[4*((size_t)y*tile+x)+c];if(v<lo)lo=v;if(v>hi)hi=v;
            }
            if(hi-lo>1)uniform=false;
        }
        if(uniform){
            for(int y=0;y<h;y++)for(int x=0;x<w;x++){
                double yy=clamp((y+.5)/scale-.5,0,height-1),xx=(x+.5)/scale-.5;
                int y0=(int)floor(yy),y1=y0+1<height?y0+1:y0;
                int xi=(int)floor(xx),x0=(xi%tile+tile)%tile,x1=(x0+1)%tile;
                double yt=yy-y0,xt=xx-xi;unsigned rgba[4];
                for(int c=0;c<4;c++){
                    double a=logical[4*((size_t)y0*tile+x0)+c]*(1-xt)+logical[4*((size_t)y0*tile+x1)+c]*xt;
                    double b=logical[4*((size_t)y1*tile+x0)+c]*(1-xt)+logical[4*((size_t)y1*tile+x1)+c]*xt;
                    rgba[c]=(unsigned)lround(a*(1-yt)+b*yt);
                }
                size_t i=(size_t)y*w+x;
                if(background){
                    unsigned paper=background[(size_t)(y/scale)*width+x/scale];
                    for(int c=0;c<3;c++)output[3*i+c]=(uint8_t)(rgba[c]+paper*(255-rgba[3])/255);
                }else for(int c=0;c<4;c++)output[4*i+c]=(uint8_t)rgba[c];
            }
            free(logical);return true;
        }
        free(logical);
    }
    uint8_t *uniformTile=NULL;
    if(scale>1&&m->smooth_uniform_fill&&(m->left||m->right)&&width>m->left+m->tile+m->right){
        int sampleWidth=m->left+m->tile+m->right;
        uint8_t *logical=malloc((size_t)sampleWidth*height*4);
        if(!logical)return false;
        bool uniform=cap_samples(m,sampleWidth,1,NULL,logical);
        for(int y=0;uniform&&y<height;y++)for(int c=0;c<4;c++){
            unsigned lo=255,hi=0;
            for(int x=0;x<m->tile;x++){
                unsigned v=logical[4*((size_t)y*sampleWidth+m->left+x)+c];
                if(v<lo)lo=v;if(v>hi)hi=v;
            }
            if(hi-lo>1)uniform=false;
        }
        if(uniform){
            uniformTile=malloc((size_t)m->tile*height*4);
            if(!uniformTile){free(logical);return false;}
            for(int y=0;y<height;y++)
                memcpy(uniformTile+4*(size_t)y*m->tile,
                       logical+4*((size_t)y*sampleWidth+m->left),4*(size_t)m->tile);
        }
        free(logical);
    }
    int sizes[]={m->left,m->tile,m->right};
    CapColumn *columns=malloc((size_t)w*sizeof(*columns));
    double *basis=columns?prepare_columns(m,width,scale,uniformTile!=NULL,columns,sizes):NULL;
    double *horizontal[3]={NULL,NULL,NULL},*attenuation[3]={NULL,NULL,NULL};
    double *vertical=malloc((size_t)height*sizeof(*vertical));
    uint8_t *rowBuffer=background?malloc((size_t)w*4):NULL;
    bool valid=basis&&vertical&&(!background||rowBuffer);
    for(int region=0;valid&&region<3;region++){
        int n=sizes[region];
        if(!n)continue;
        horizontal[region]=malloc((size_t)n*4*sizeof(double));
        valid=horizontal[region]!=NULL;
        if(valid&&scale>1){
            /* The high-frequency attenuation depends only on the two
             * coefficients, independently of row and color channel. */
            attenuation[region]=malloc((size_t)n*height*sizeof(double));
            valid=attenuation[region]!=NULL;
            if(valid)for(int j=0;j<height;j++)for(int i=0;i<n;i++)
                attenuation[region][(size_t)j*n+i]=exp(-.75*pow((double)j/height,4)-.75*pow((double)i/n,4));
        }
    }
    const double pi=3.14159265358979323846;
    for(int y=0;valid&&y<h;y++){
        double yy=(y+.5)/scale;
        for(int j=0;j<height;j++)vertical[j]=cos(pi*j*yy/height);
        for(int region=0;region<3;region++){
            int n=sizes[region];
            if(!n)continue;
            const double *f=m->finish[region],*weights=attenuation[region];
            double *sums=horizontal[region];
            memset(sums,0,(size_t)n*4*sizeof(*sums));
            /* Accumulate each coefficient in the original vertical order,
             * while reading neighboring coefficients contiguously. */
            for(int c=0;c<4;c++)for(int j=0;j<height;j++){
                const double *terms=f+((size_t)c*height+j)*n;
                if(weights){
                    const double *row=weights+(size_t)j*n;
                    for(int i=0;i<n;i++)sums[c*n+i]+=terms[i]*vertical[j]*row[i];
                }else{
                    for(int i=0;i<n;i++){
                        double term=terms[i]*vertical[j];
                        sums[c*n+i]+=term;
                    }
                }
            }
        }
        uint8_t *row=background?rowBuffer:output+4*(size_t)y*w;
        for(int x=0;x<w;x++){
            const CapColumn *column=columns+x;
            uint8_t *rgba=row+4*(size_t)x;
            if(column->source!=x){
                memcpy(rgba,row+4*(size_t)column->source,4);
                continue;
            }
            int region=column->region,n=sizes[region];
            double pixel[4]={0};
            /* Inside a verified uniform fill the independent interpolation
             * supplies the entire sample. The optical field matters at
             * the two joins and throughout the caps. */
            if(region!=1||!uniformTile||column->blend!=1.){
                optical(m->geometry,m->width,height,column->sample,yy,pixel);
                double v[4]={0};
                for(int i=0;i<n;i++){
                    double term=basis[column->basis+i];
                    for(int c=0;c<4;c++)v[c]+=horizontal[region][c*n+i]*term;
                }
                for(int c=0;c<4;c++)pixel[c]+=v[c];
            }
            if(region==1&&uniformTile){
                int tile=m->tile;
                double ty=clamp(yy-.5,0,height-1),tx=column->local-.5;
                int y0=(int)floor(ty),y1=y0+1<height?y0+1:y0;
                int xi=(int)floor(tx),x0=(xi%tile+tile)%tile,x1=(x0+1)%tile;
                double yt=ty-y0,xt=tx-xi,blend=column->blend;
                for(int c=0;c<4;c++){
                    double a=uniformTile[4*((size_t)y0*tile+x0)+c]*(1-xt)+uniformTile[4*((size_t)y0*tile+x1)+c]*xt;
                    double b=uniformTile[4*((size_t)y1*tile+x0)+c]*(1-xt)+uniformTile[4*((size_t)y1*tile+x1)+c]*xt;
                    double smooth=(a*(1-yt)+b*yt)/255.;
                    pixel[c]=pixel[c]*(1-blend)+smooth*blend;
                }
            }
            unsigned alpha=(unsigned)lround(clamp(pixel[3],0,1)*255);
            for(int c=0;c<3;c++)rgba[c]=(uint8_t)lround(clamp(pixel[c],0,alpha/255.)*255);
            rgba[3]=(uint8_t)alpha;
        }
        if(background)for(int x=0;x<w;x++){
            const uint8_t *rgba=row+4*(size_t)x;
            unsigned paper=background[(size_t)(y/scale)*width+x/scale];
            size_t index=(size_t)y*w+x;
            for(int c=0;c<3;c++)output[3*index+c]=(uint8_t)(rgba[c]+paper*(255-rgba[3])/255);
        }
    }
    for(int k=0;k<3;k++){free(horizontal[k]);free(attenuation[k]);}
    free(rowBuffer);free(basis);free(columns);free(vertical);free(uniformTile);
    return valid;
}

bool NXTTigerPaintCapRaw(const NXTTigerCapProfile *model,int width,int scale,uint8_t *rgba)
{
    return cap_samples(model,width,scale,NULL,rgba);
}

static bool draw_cap(void *opaque,int scale,uint8_t *rgb)
{
    CapContext *context=opaque;
    const NXTTigerCapProfile *m=context->profile;
    int width=context->width,w=width*scale,h=m->height*scale;
    bool valid=cap_samples(m,width,scale,context->background,rgb);
    if(!valid)return false;
    if(context->caption){
        const NXTTigerCaptionModel *caption=context->caption;
        uint8_t *mask=malloc((size_t)w*h);
        if(!mask)return false;
        memset(mask,255,(size_t)w*h);
        valid=NXTTigerDrawCaptionMask(mask,w,h,scale,context->caption_x,context->caption_y,
            caption->outline,caption->segment_count,caption->ends,caption->glyph_count,caption->gamma);
        if(valid)for(int y=0;y<h;y++)for(int x=0;x<(width-m->right)*scale;x++)for(int c=0;c<3;c++) {
            size_t i=(size_t)y*w+x;
            rgb[3*i+c]=(mask[i]*rgb[3*i+c]+(255-mask[i])*context->ink)/255;
        }
        free(mask);
    }
    return valid;
}

bool NXTTigerRasterCap(const NXTTigerCapProfile *model,int width,int p,int q,
                       const uint8_t *background,const NXTTigerCaptionModel *caption,
                       int caption_x,int caption_y,uint8_t ink,uint8_t *rgb)
{
    if(!model||!background||width<=model->right||model->tile<1)return false;
    CapContext context={model,width,caption_x,caption_y,background,caption,ink};
    return NXTTigerRasterLayer(width,model->height,3,p,q,draw_cap,&context,rgb);
}
