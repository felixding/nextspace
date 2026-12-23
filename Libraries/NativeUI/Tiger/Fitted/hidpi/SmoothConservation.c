/* Fit a smooth correction to the independent subpixel renderer while
 * preserving each logical cell's exact integral. */
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>

static double clamp(double v,double lo,double hi){return fmin(hi,fmax(lo,v));}


static void project_cell(double *v,int stride,int x,int y,int p,int target)
{
    double sum=0,lowest=INFINITY,highest=-INFINITY;
    int area=p*p;
    if(target==0||target==255*area){
        double fixed=target==0?0.:255.;
        for(int dy=0;dy<p;dy++)for(int dx=0;dx<p;dx++)
            v[(size_t)(y*p+dy)*stride+x*p+dx]=fixed;
        return;
    }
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

enum { conservation_passes=36, column_margin=conservation_passes+1 };

static bool solve_integrals(uint8_t *surface,int width,int height,int factor,const uint8_t *logical)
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
    double weights[256];
    for(int i=0;i<256;i++){double d=i/22.;weights[i]=1./(1+d*d);}
    for(int pass=0;pass<conservation_passes;pass++) {
        for(int ly=0;ly<height;ly++)for(int lx=0;lx<width;lx++){
            uint8_t target=logical[(size_t)ly*width+lx];
            if(target==0||target==255){
                for(int dy=0;dy<factor;dy++)for(int dx=0;dx<factor;dx++)
                    next[(size_t)(ly*factor+dy)*sw+lx*factor+dx]=target;
                continue;
            }
            for(int dy=0;dy<factor;dy++)for(int dx=0;dx<factor;dx++){
                int y=ly*factor+dy,x=lx*factor+dx;
                size_t i=(size_t)y*sw+x;double d=values[i]-prior[i],g=d;
                if(x>0)g+=stiffness*weights[abs((int)prior[i]-prior[i-1])]*(d-(values[i-1]-prior[i-1]));
                if(x+1<sw)g+=stiffness*weights[abs((int)prior[i]-prior[i+1])]*(d-(values[i+1]-prior[i+1]));
                if(y>0)g+=stiffness*weights[abs((int)prior[i]-prior[i-sw])]*(d-(values[i-sw]-prior[i-sw]));
                if(y+1<sh)g+=stiffness*weights[abs((int)prior[i]-prior[i+sw])]*(d-(values[i+sw]-prior[i+sw]));
                next[i]=values[i]-step*g;
            }
            project_cell(next,sw,lx,ly,factor,target*area);
        }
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

/* Each pass reads only the adjacent subpixel and projects within its logical
 * cell. Equal columns beyond that finite dependency radius therefore share
 * the same solution. Keep both boundary neighborhoods and one interior
 * representative, then expand only byte-identical interior columns. */
static bool identical_columns(const uint8_t *surface,const uint8_t *logical,
                              int width,int height,int factor,int a,int b)
{
    for(int y=0;y<height;y++)
        if(logical[(size_t)y*width+a]!=logical[(size_t)y*width+b])return false;
    int stride=width*factor;
    for(int y=0;y<height*factor;y++)
        if(memcmp(surface+(size_t)y*stride+a*factor,
                  surface+(size_t)y*stride+b*factor,(size_t)factor))return false;
    return true;
}

bool smooth_conserve_integrals(uint8_t *surface,int width,int height,int factor,const uint8_t *logical)
{
    if(!surface||!logical||width<=0||height<=0||factor<1||factor>8)return false;
    if(width<=2*column_margin+1)return solve_integrals(surface,width,height,factor,logical);
    int *map=malloc((size_t)width*sizeof(*map)),*sources=malloc((size_t)width*sizeof(*sources));
    if(!map||!sources){free(map);free(sources);return false;}
    int reduced=0;
    for(int start=0;start<width;){
        int end=start+1;
        while(end<width&&identical_columns(surface,logical,width,height,factor,start,end))end++;
        if(end-start>2*column_margin+1){
            int middle=start+column_margin,tail=end-column_margin;
            for(int x=start;x<middle;x++){map[x]=reduced;sources[reduced++]=x;}
            int representative=reduced;sources[reduced++]=middle;
            for(int x=middle;x<tail;x++)map[x]=representative;
            for(int x=tail;x<end;x++){map[x]=reduced;sources[reduced++]=x;}
        }else for(int x=start;x<end;x++){map[x]=reduced;sources[reduced++]=x;}
        start=end;
    }
    if(reduced==width){free(map);free(sources);return solve_integrals(surface,width,height,factor,logical);}
    int stride=width*factor,shortStride=reduced*factor,rows=height*factor;
    uint8_t *shortSurface=malloc((size_t)shortStride*rows),*shortLogical=malloc((size_t)reduced*height);
    if(!shortSurface||!shortLogical){free(map);free(sources);free(shortSurface);free(shortLogical);return false;}
    for(int y=0;y<height;y++)for(int x=0;x<reduced;x++)
        shortLogical[(size_t)y*reduced+x]=logical[(size_t)y*width+sources[x]];
    for(int y=0;y<rows;y++)for(int x=0;x<reduced;x++)
        memcpy(shortSurface+(size_t)y*shortStride+x*factor,
               surface+(size_t)y*stride+sources[x]*factor,(size_t)factor);
    bool ok=solve_integrals(shortSurface,reduced,height,factor,shortLogical);
    if(ok)for(int y=0;y<rows;y++)for(int x=0;x<width;x++)
        memcpy(surface+(size_t)y*stride+x*factor,
               shortSurface+(size_t)y*shortStride+map[x]*factor,(size_t)factor);
    free(map);free(sources);free(shortSurface);free(shortLogical);return ok;
}
