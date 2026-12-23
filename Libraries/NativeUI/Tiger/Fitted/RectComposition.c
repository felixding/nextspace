#include "RectComposition.h"
#include "hidpi/ScaleRatio.h"
#include <stdlib.h>
#include <string.h>

/* Profiles are sampled only along the optical axis. The other axis is
 * constant, so a large scroll or content area requires no 2D optimization. */
static bool sample_profile(const NXTTigerPeriodicLayer *profile,int length,
                           int factor,uint8_t *rgb)
{
    for(int x=0;x<length;x++){
        uint8_t anchor[4],values[8][4];
        NXTTigerPeriodicPixel(profile,x+.5,anchor);
        if(anchor[3]!=255)return false;
        for(int j=0;j<factor;j++){
            NXTTigerPeriodicPixel(profile,x+(j+.5)/factor,values[j]);
            if(values[j][3]!=255)return false;
        }
        for(int c=0;c<3;c++){
            int sum=0;
            for(int j=0;j<factor;j++)sum+=values[j][c];
            int remainder=factor*anchor[c]-sum;
            while(remainder){
                int changed=0;
                for(int j=0;j<factor&&remainder;j++){
                    if(remainder>0&&values[j][c]<255){values[j][c]++;remainder--;changed++;}
                    else if(remainder<0&&values[j][c]>0){values[j][c]--;remainder++;changed++;}
                }
                if(!changed)return false;
            }
        }
        for(int j=0;j<factor;j++)memcpy(rgb+3*((size_t)x*factor+j),values[j],3);
    }
    return true;
}

bool NXTTigerRasterRectLayers(const NXTTigerRectPlacement *layers,size_t count,
    int width,int height,int p,int q,const uint8_t *background,uint8_t *rgb)
{
    if(!layers||!count||!background||!rgb||width<1||height<1||width>4096||height>4096||q<1||p<q)return false;
    NXTTigerReduceScale(&p,&q);
    if(p>8)return false;
    int sw=width*p,sh=height*p,w=(sw+q-1)/q,h=(sh+q-1)/q;
    uint8_t *rows=malloc((size_t)sw*q*3);
    uint8_t **profiles=calloc(count,sizeof(*profiles));
    if(!rows||!profiles){free(rows);free(profiles);return false;}
    bool ok=true;
    for(size_t i=0;ok&&i<count;i++){
        const NXTTigerRectPlacement *r=layers+i;
        if(!r->profile||!r->profile->coefficients||r->profile->period<1||r->width<1||r->height<1||
           r->width>4096||r->height>4096){ok=false;break;}
        int length=r->vertical?r->height:r->width;
        profiles[i]=malloc((size_t)length*p*3);
        ok=profiles[i]&&sample_profile(r->profile,length,p,profiles[i]);
    }
    for(int y=0;ok&&y<h;y++){
        for(int j=0;j<q;j++){
            int sy=y*q+j;
            if(sy>=sh)sy=sh-1;
            uint8_t *row=rows+3*(size_t)j*sw;
            const uint8_t *paper=background+3*(size_t)(sy/p)*width;
            for(int x=0;x<sw;x++)memcpy(row+3*x,paper+3*(x/p),3);
            for(size_t i=0;i<count;i++){
                const NXTTigerRectPlacement *r=layers+i;
                int dy=sy-r->y*p;
                if(dy<0||dy>=r->height*p)continue;
                int start=r->x*p,end=start+r->width*p;
                int left=start<0?0:start,right=end>sw?sw:end;
                if(left>=right)continue;
                if(r->vertical){
                    const uint8_t *ink=profiles[i]+3*dy;
                    for(int x=left;x<right;x++)memcpy(row+3*x,ink,3);
                }else memcpy(row+3*left,profiles[i]+3*(left-start),3*(size_t)(right-left));
            }
        }
        for(int x=0;x<w;x++)for(int c=0;c<3;c++){
            unsigned sum=0;
            for(int j=0;j<q;j++)for(int i=0;i<q;i++){
                int sx=x*q+i;if(sx>=sw)sx=sw-1;
                sum+=rows[3*((size_t)j*sw+sx)+c];
            }
            rgb[3*((size_t)y*w+x)+c]=(2*sum+q*q)/(2*q*q);
        }
    }
    for(size_t i=0;i<count;i++)free(profiles[i]);
    free(profiles);free(rows);
    return ok;
}
