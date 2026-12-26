/* Fit a smooth correction to independent subpixel samples, preserving the
 * exact integral of every logical cell. */
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include <limits.h>

static double clamp(double v,double lo,double hi){return fmin(hi,fmax(lo,v));}

enum { conservation_passes=36, column_margin=conservation_passes+1 };

/* The clipped integral is monotone in the shift. Estimate the root of
 * its piecewise-linear profile, then reconstruct and verify the original
 * 24-step bisection bracket. Both endpoint comparisons use the original
 * accumulation order. A failed estimate uses the original bisection. */
static inline __attribute__((always_inline)) double clipped_total(const double *v,int area,double shift)
{
    double total=0;
    for(int i=0;i<area;i++)total+=clamp(v[i]+shift,0,255);
    return total;
}

static inline __attribute__((always_inline)) double clipped_shift(const double *v,int area,int target,double lo,double hi,double guess)
{
    for(int pass=0;pass<4;pass++){
        double total=0;int freeSamples=0;
        for(int i=0;i<area;i++){
            double z=v[i]+guess;
            total+=clamp(z,0,255);
            freeSamples+=(z>0&&z<255);
        }
        if(!freeSamples||fabs(total-target)<1e-9)break;
        guess=clamp(guess+(target-total)/freeSamples,lo,hi);
    }
    /* The 24 bisections partition the same interval into dyadic bins.
     * Verify both sums at the predicted bracket. Roundoff at a boundary
     * takes the original ordered bisection path below. */
    double step=(hi-lo)*0x1p-24;
    double index=clamp(floor((guess-lo)/step),0,0xffffff);
    double a=lo+index*step,b=a+step;
    if(clipped_total(v,area,a)<target&&clipped_total(v,area,b)>=target)
        return (a+b)*.5;
    for(int i=0;i<24;i++){
        double mid=(lo+hi)*.5;
        if(clipped_total(v,area,mid)<target)lo=mid;else hi=mid;
    }
    return (lo+hi)*.5;
}

static inline __attribute__((always_inline)) void project_cell(double *v,int area,int target)
{
    double sum=0,lowest=INFINITY,highest=-INFINITY;
    if(target==0||target==255*area){
        double value=target==0?0.:255.;
        for(int i=0;i<area;i++)v[i]=value;
        return;
    }
    for(int i=0;i<area;i++){
        double z=v[i];sum+=z;lowest=fmin(lowest,z);highest=fmax(highest,z);
    }
    double shift=(target-sum)/area;
    if(lowest+shift<0||highest+shift>255) {
        shift=clipped_shift(v,area,target,-highest,255-lowest,shift);
    }
    for(int i=0;i<area;i++)v[i]=clamp(v[i]+shift,0,255);
}

typedef struct {
    size_t center,left,right,above,below;
} Neighborhood;

/* Equal cell IDs represent equal raw samples and equal projected samples.
 * Each update reads only these five logical cells; matching neighborhoods
 * can evaluate the entire independent update once and share the result. */
static Neighborhood neighborhood(const size_t *classes,size_t cell,int width,int height)
{
    int x=(int)(cell%width),y=(int)(cell/width);
    return (Neighborhood){classes[cell],x>0?classes[cell-1]:SIZE_MAX,
        x+1<width?classes[cell+1]:SIZE_MAX,y>0?classes[cell-width]:SIZE_MAX,
        y+1<height?classes[cell+width]:SIZE_MAX};
}

static size_t hash_id(size_t hash,size_t value)
{
    return (hash^value)*UINT64_C(1099511628211);
}

static size_t hash_neighborhood(Neighborhood key)
{
    size_t hash=hash_id(0,key.center);
    hash=hash_id(hash,key.left);
    hash=hash_id(hash,key.right);
    hash=hash_id(hash,key.above);
    return hash_id(hash,key.below);
}

static bool same_neighborhood(Neighborhood a,Neighborhood b)
{
    return a.center==b.center&&a.left==b.left&&a.right==b.right&&
           a.above==b.above&&a.below==b.below;
}

/* Cache the static edge differences once. The four planes contain one
 * entry per sample, in the same left/right/above/below contribution order. */
static inline void edge_differences(uint8_t *edges,const uint8_t *surface,int width,int height,int p,size_t cell)
{
    int stride=width*p,rows=height*p,area=p*p;
    int cy=cell/width,cx=cell%width;
    uint8_t *left=edges+cell*4*area,*right=left+area,*above=right+area,*below=above+area;
    for(int y=0;y<p;y++)for(int x=0;x<p;x++){
        int sx=cx*p+x,sy=cy*p+y,k=y*p+x;
        size_t i=(size_t)sy*stride+sx;
        left[k]=sx?abs((int)surface[i]-surface[i-1]):0;
        right[k]=sx+1<stride?abs((int)surface[i]-surface[i+1]):0;
        above[k]=sy?abs((int)surface[i]-surface[i-stride]):0;
        below[k]=sy+1<rows?abs((int)surface[i]-surface[i+stride]):0;
    }
}

static inline __attribute__((always_inline)) void update_cell(double *restrict out,Neighborhood key,const uint8_t *prior,
                        const double *values,int p,const double *weights,const uint8_t *edges)
{
    int area=p*p,stride=p+2;
    const uint8_t *raw=prior+key.center*area;
    const double *v=values+key.center*area;
    double padded[100];
    double *delta=padded+stride+1;
    for(int y=0;y<p;y++)for(int x=0;x<p;x++){
        int i=y*p+x;delta[y*stride+x]=v[i]-raw[i];
    }
    for(int y=0;y<p;y++){
        int i=y*p,j=y*stride;
        delta[j-1]=key.left==SIZE_MAX?delta[j]:
            values[key.left*area+i+p-1]-prior[key.left*area+i+p-1];
        delta[j+p]=key.right==SIZE_MAX?delta[j+p-1]:
            values[key.right*area+i]-prior[key.right*area+i];
    }
    for(int x=0;x<p;x++){
        delta[x-stride]=key.above==SIZE_MAX?delta[x]:
            values[key.above*area+area-p+x]-prior[key.above*area+area-p+x];
        delta[p*stride+x]=key.below==SIZE_MAX?delta[(p-1)*stride+x]:
            values[key.below*area+x]-prior[key.below*area+x];
    }
    const double step=.05;
    for(int y=0;y<p;y++){
        const double *row=delta+y*stride;
        for(int x=0;x<p;x++){
            int i=y*p+x;double d=row[x],g=d;
            g+=weights[edges[i]]*(d-row[x-1]);
            g+=weights[edges[area+i]]*(d-row[x+1]);
            g+=weights[edges[2*area+i]]*(d-row[x-stride]);
            g+=weights[edges[3*area+i]]*(d-row[x+stride]);
            out[i]=v[i]-step*g;
        }
    }
}

static void quantize_cell(uint8_t *out,const double *values,int area,int target)
{
    int sum=0;double fractions[64];
    for(int i=0;i<area;i++){
        double value=clamp(values[i],0,255);int v=(int)floor(value);
        fractions[i]=value-v;out[i]=(uint8_t)v;sum+=v;
    }
    while(sum<target){
        int best=-1;
        for(int i=0;i<area;i++)if(out[i]<255&&(best<0||fractions[i]>fractions[best]))best=i;
        if(best<0)break;out[best]++;fractions[best]-=1;sum++;
    }
    while(sum>target){
        int best=-1;
        for(int i=0;i<area;i++)if(out[i]>0&&(best<0||fractions[i]<fractions[best]))best=i;
        if(best<0)break;out[best]--;fractions[best]+=1;sum--;
    }
}

static inline __attribute__((always_inline)) bool solve_factor(uint8_t *surface,int width,int height,int p,const uint8_t *logical)
{
    if(!surface||!logical||width<=0||height<=0||p<1||p>8)return false;
    int stride=width*p,area=p*p;
    size_t cell_count=(size_t)width*height,n=cell_count*area,slots=1;
    if(cell_count>SIZE_MAX/sizeof(Neighborhood)||cell_count>SIZE_MAX/sizeof(double)/area-256)return false;
    while(slots<cell_count*2)slots*=2;
    /* Reserve one immutable class for each constant intensity. Its
     * correction is zero. Keep the original intensity in the key since
     * edge weights still depend on it. */
    uint8_t *edges=malloc(4*n),*ready=calloc(cell_count,1);
    n+=256*area;
    uint8_t *prior=malloc(n);
    double *values=malloc(n*sizeof(*values)),*next=malloc(n*sizeof(*next));
    size_t *classes=malloc(cell_count*sizeof(*classes)),*nextClasses=malloc(cell_count*sizeof(*nextClasses));
    size_t *table=calloc(slots,sizeof(*table));
    size_t *active=malloc(cell_count*sizeof(*active));
    size_t active_count=0;
    Neighborhood *keys=malloc(cell_count*sizeof(*keys));
    if(!ready||!prior||!edges||!values||!next||!classes||!nextClasses||!active||!table||!keys){
        free(ready);free(prior);free(edges);free(values);free(next);free(classes);free(nextClasses);free(table);free(keys);free(active);return false;
    }
    uint8_t initialized[256]={0};
    for(unsigned shade=0;shade<256;shade++){
        size_t offset=(cell_count+shade)*area;
        memset(prior+offset,shade,area);
    }
    /* Store each logical sample block contiguously. The initial IDs share
     * projections only for identical subpixel inputs and logical targets. */
    for(int y=0;y<height;y++)for(int x=0;x<width;x++){
        size_t cell=(size_t)y*width+x;
        uint8_t *raw=prior+cell*area;
        for(int dy=0;dy<p;dy++)
            memcpy(raw+dy*p,surface+(size_t)(y*p+dy)*stride+x*p,(size_t)p);
        size_t flat=cell_count+logical[cell];
        if(!memcmp(raw,prior+flat*area,area)){
            if(!initialized[logical[cell]]){
                for(int i=0;i<area;i++)values[flat*area+i]=next[flat*area+i]=logical[cell];
                initialized[logical[cell]]=1;
            }
            classes[cell]=nextClasses[cell]=flat;
            if(logical[cell]!=0&&logical[cell]!=255)active[active_count++]=cell;
            continue;
        }
        size_t hash=logical[cell];
        for(int k=0;k<area;k++)hash=hash_id(hash,raw[k]);
        size_t slot=hash&(slots-1);
        while(table[slot]){
            size_t rep=table[slot]-1;
            if(logical[rep]==logical[cell]&&!memcmp(raw,prior+rep*area,(size_t)area))break;
            slot=(slot+1)&(slots-1);
        }
        if(!table[slot]){
            table[slot]=cell+1;
            double *v=values+cell*area;
            for(int i=0;i<area;i++)v[i]=raw[i];
            project_cell(v,area,logical[cell]*area);
            if(logical[cell]==0||logical[cell]==255)memcpy(next+cell*area,v,(size_t)area*sizeof(*v));
        }
        classes[cell]=table[slot]-1;
        /* A saturated integral has only one feasible solution. Keep
         * these samples available as fixed neighbors in both buffers. */
        if(logical[cell]==0||logical[cell]==255)nextClasses[cell]=classes[cell];
        else active[active_count++]=cell;
    }

    const double stiffness=2.0;
    double weights[256];
    for(int i=0;i<256;i++){double d=i/22.;weights[i]=stiffness*(1./(1+d*d));}
    for(int pass=0;pass<conservation_passes;pass++){
        memset(table,0,slots*sizeof(*table));
        for(size_t ordinal=0;ordinal<active_count;ordinal++){
            size_t cell=active[ordinal];
            uint8_t target=logical[cell];
            Neighborhood key=neighborhood(classes,cell,width,height);
            /* No correction can reach a constant cell on this pass
             * when its four neighbors also have zero correction. The
             * sentinel for a missing neighbor replicates the center. */
            if(key.center>=cell_count&&key.left>=cell_count&&key.right>=cell_count&&
               key.above>=cell_count&&key.below>=cell_count){
                nextClasses[cell]=key.center;
                continue;
            }
            size_t slot=hash_neighborhood(key)&(slots-1);
            while(table[slot]&&!same_neighborhood(key,keys[table[slot]-1]))
                slot=(slot+1)&(slots-1);
            if(!table[slot]){
                table[slot]=cell+1;keys[cell]=key;
                double *v=next+cell*area;
                if(!ready[cell]){
                    edge_differences(edges,surface,width,height,p,cell);
                    ready[cell]=1;
                }
                update_cell(v,key,prior,values,p,weights,edges+cell*4*area);
                project_cell(v,area,target*area);
                if(key.center>=cell_count){
                    int i=0;
                    while(i<area&&v[i]==target)i++;
                    if(i==area){nextClasses[cell]=key.center;continue;}
                }
                nextClasses[cell]=cell;
            }else nextClasses[cell]=nextClasses[table[slot]-1];
        }
        double *old=values;values=next;next=old;
        size_t *oldClasses=classes;classes=nextClasses;nextClasses=oldClasses;
    }
    /* All cells in a final class share the same projection and rounding. */
    for(size_t cell=0;cell<cell_count;cell++)if(classes[cell]==cell)
        quantize_cell(prior+cell*area,values+cell*area,area,logical[cell]*area);
    for(int y=0;y<height;y++)for(int x=0;x<width;x++){
        size_t cell=(size_t)y*width+x;
        const uint8_t *raw=prior+classes[cell]*area;
        for(int dy=0;dy<p;dy++)
            memcpy(surface+(size_t)(y*p+dy)*stride+x*p,raw+dy*p,(size_t)p);
    }
    free(ready);free(prior);free(edges);free(values);free(next);free(classes);free(nextClasses);free(table);free(keys);free(active);return true;
}


static bool solve_integrals(uint8_t *surface,int width,int height,int p,const uint8_t *logical)
{
    /* The supported sample factors are small. Specialize the loop bounds,
     * keeping the same update and projection arithmetic for every factor. */
    switch(p){
        case 1:return solve_factor(surface,width,height,1,logical);
        case 2:return solve_factor(surface,width,height,2,logical);
        case 3:return solve_factor(surface,width,height,3,logical);
        case 4:return solve_factor(surface,width,height,4,logical);
        case 5:return solve_factor(surface,width,height,5,logical);
        case 6:return solve_factor(surface,width,height,6,logical);
        case 7:return solve_factor(surface,width,height,7,logical);
        case 8:return solve_factor(surface,width,height,8,logical);
        default:return false;
    }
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
    if(!surface||!logical||width<=0||height<=0||factor<1||factor>8||
       width>INT_MAX/factor||height>INT_MAX/factor)return false;
    size_t sampleRows=(size_t)height*factor;
    if((size_t)width*factor>SIZE_MAX/sampleRows)return false;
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
