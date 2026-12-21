/* Fit a smooth correction to the independent subpixel renderer while
 * preserving each logical cell's exact integral. */
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>

static double clamp(double v,double lo,double hi){return fmin(hi,fmax(lo,v));}
static double edge_weight(int a,int b){double d=(a-b)/22.;return 1./(1+d*d);}

static void project_cell(double *v,int stride,int x,int y,int p,int target)
{
    double sum=0,lowest=INFINITY,highest=-INFINITY;
    int area=p*p;
    for(int dy=0;dy<p;dy++)for(int dx=0;dx<p;dx++) {
        double z=v[(size_t)(y*p+dy)*stride+x*p+dx];sum+=z;lowest=fmin(lowest,z);highest=fmax(highest,z);
    }
    double shift=(target-sum)/area;
    if(lowest+shift<0||highest+shift>255) {
        double lo=-highest,hi=255-lowest;
        if(target==0)shift=lo;
        else if(target==255*area)shift=hi;
        else {
            for(int i=0;i<24;i++) {
                double mid=(lo+hi)*.5,total=0;
                for(int dy=0;dy<p;dy++)for(int dx=0;dx<p;dx++)total+=clamp(v[(size_t)(y*p+dy)*stride+x*p+dx]+mid,0,255);
                if(total<target)lo=mid;else hi=mid;
            }
            shift=(lo+hi)*.5;
        }
    }
    for(int dy=0;dy<p;dy++)for(int dx=0;dx<p;dx++) {
        size_t i=(size_t)(y*p+dy)*stride+x*p+dx;v[i]=clamp(v[i]+shift,0,255);
    }
}

bool smooth_conserve_integrals(uint8_t *surface,int width,int height,int factor,const uint8_t *logical)
{
    if(!surface||!logical||width<=0||height<=0||factor<1||factor>8)return false;
    int sw=width*factor,sh=height*factor,area=factor*factor;size_t n=(size_t)sw*sh;
    uint8_t *prior=malloc(n);double *values=malloc(n*sizeof(double)),*next=malloc(n*sizeof(double));
    if(!prior||!values||!next){free(prior);free(values);free(next);return false;}
    memcpy(prior,surface,n);for(size_t i=0;i<n;i++)values[i]=prior[i];
    for(int y=0;y<height;y++)for(int x=0;x<width;x++)project_cell(values,sw,x,y,factor,logical[(size_t)y*width+x]*area);
    /* Edge-aware variation penalty discourages visible logical-cell seams in
     * the correction field, while keeping the original procedural edges. */
    const double stiffness=2.0,step=.05;
    for(int pass=0;pass<36;pass++) {
        for(int y=0;y<sh;y++)for(int x=0;x<sw;x++) {
            size_t i=(size_t)y*sw+x;double d=values[i]-prior[i],g=d;
            if(x>0)g+=stiffness*edge_weight(prior[i],prior[i-1])*(d-(values[i-1]-prior[i-1]));
            if(x+1<sw)g+=stiffness*edge_weight(prior[i],prior[i+1])*(d-(values[i+1]-prior[i+1]));
            if(y>0)g+=stiffness*edge_weight(prior[i],prior[i-sw])*(d-(values[i-sw]-prior[i-sw]));
            if(y+1<sh)g+=stiffness*edge_weight(prior[i],prior[i+sw])*(d-(values[i+sw]-prior[i+sw]));
            next[i]=values[i]-step*g;
        }
        for(int y=0;y<height;y++)for(int x=0;x<width;x++)project_cell(next,sw,x,y,factor,logical[(size_t)y*width+x]*area);
        double *old=values;values=next;next=old;
    }
    for(int y=0;y<height;y++)for(int x=0;x<width;x++) {
        int sum=0,target=logical[(size_t)y*width+x]*area;double fractions[64];size_t offsets[64];
        int k=0;
        for(int dy=0;dy<factor;dy++)for(int dx=0;dx<factor;dx++) {
            size_t i=(size_t)(y*factor+dy)*sw+x*factor+dx;double value=clamp(values[i],0,255);int v=(int)floor(value);
            offsets[k]=i;fractions[k++]=value-v;surface[i]=(uint8_t)v;sum+=v;
        }
        while(sum<target) {
            int best=-1;
            for(int z=0;z<area;z++)if(surface[offsets[z]]<255&&(best<0||fractions[z]>fractions[best]))best=z;
            if(best<0)break;surface[offsets[best]]++;fractions[best]-=1;sum++;
        }
        while(sum>target) {
            int best=-1;
            for(int z=0;z<area;z++)if(surface[offsets[z]]>0&&(best<0||fractions[z]<fractions[best]))best=z;
            if(best<0)break;surface[offsets[best]]--;fractions[best]+=1;sum--;
        }
    }
    free(prior);free(values);free(next);return true;
}
