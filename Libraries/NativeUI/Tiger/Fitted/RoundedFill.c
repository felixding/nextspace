#include "RoundedFill.h"
#include "hidpi/LayerRaster.h"
#include "hidpi/ScaleRatio.h"
#include <math.h>
#include <stdlib.h>
#include <string.h>

typedef struct {double x,y;} FillPoint;
typedef struct {
    double x,y,width,height,radius,left,right;
    int widthPixels,heightPixels;
    uint8_t ink[3];
    const uint8_t *background;
} RoundedFill;

static double clamp(double value,double low,double high)
{
    return fmax(low,fmin(high,value));
}

static double primitive(double value,double width)
{
    double bounded=clamp(value,0.,width);
    return .5*bounded*bounded+width*fmax(0.,value-width);
}

/* Flatten the circular cubic arcs to a bounded device-space sagitta. This
 * also specifies the subpixel coverage and its integer quantization. */
static int rounded_vertices(const RoundedFill *fill,int scale,FillPoint vertices[260])
{
    double x=fill->x*scale,y=fill->y*scale,w=fill->width*scale,h=fill->height*scale;
    double r=fmin(fill->radius*scale,fmin(w,h)/2);
    int count=0,segments=1;
    const double pi=3.14159265358979323846,k=.5522847498307936;
    while(segments<64&&r*(1.-cos(pi/(4*segments)))>.1)segments*=2;
    FillPoint centers[]={{x+w-r,y+r},{x+w-r,y+h-r},{x+r,y+h-r},{x+r,y+r}};
    static const FillPoint directions[]={{0,-1},{1,0},{0,1},{-1,0},{0,-1}};
    for(int corner=0;corner<4;corner++){
        FillPoint center=centers[corner],a=directions[corner],b=directions[corner+1];
        FillPoint tangentA={-a.y,a.x},tangentB={-b.y,b.x};
        FillPoint p0={center.x+r*a.x,center.y+r*a.y};
        FillPoint p1={center.x+r*(a.x+k*tangentA.x),center.y+r*(a.y+k*tangentA.y)};
        FillPoint p2={center.x+r*(b.x-k*tangentB.x),center.y+r*(b.y-k*tangentB.y)};
        FillPoint p3={center.x+r*b.x,center.y+r*b.y};
        for(int i=0;i<=segments;i++){
            double t=(double)i/segments,s=1.-t;
            vertices[count++]=(FillPoint){s*s*s*p0.x+3*s*s*t*p1.x+3*s*t*t*p2.x+t*t*t*p3.x,
                s*s*s*p0.y+3*s*s*t*p1.y+3*s*t*t*p2.y+t*t*t*p3.y};
        }
    }
    return count;
}

static bool draw_mask(void *opaque,int scale,uint8_t *alpha)
{
    const RoundedFill *fill=opaque;
    int width=fill->widthPixels*scale,height=fill->heightPixels*scale;
    FillPoint vertices[260];int count=rounded_vertices(fill,scale,vertices);
    double clipLeft=fill->left*scale,clipRight=fill->right*scale;
    memset(alpha,0,(size_t)width*height);
    int firstY=(int)fmax(0.,floor(fill->y*scale)),lastY=(int)fmin(height,ceil((fill->y+fill->height)*scale));
    int firstX=(int)fmax(0.,floor(fmax(fill->x*scale,clipLeft))),
        lastX=(int)fmin(width,ceil(fmin((fill->x+fill->width)*scale,clipRight)));
    typedef struct {double a,b,height;} RowEdge;
    RowEdge rows[260];
    for(int y=firstY;y<lastY;y++){
        int n=0;
        for(int i=0;i<count;i++){
            FillPoint a=vertices[i],b=vertices[(i+1)%count];
            if(y+1<=fmin(a.y,b.y)||y>=fmax(a.y,b.y))continue;
            double dx=b.x-a.x,dy=b.y-a.y;
            if(fabs(dy)<=1e-10)continue;
            double t0=(y-a.y)/dy,t1=(y+1-a.y)/dy;
            double lo=clamp(fmin(t0,t1),0.,1.),hi=clamp(fmax(t0,t1),0.,1.);
            rows[n++]=(RowEdge){a.x+dx*lo,a.x+dx*hi,dy*(hi-lo)};
        }
        for(int x=firstX;x<lastX;x++){
            double left=fmax(x,clipLeft),right=fmin(x+1,clipRight),span=right-left;
            if(span<=0.)continue;
            double area=0.;
            for(int i=0;i<n;i++){
                double a=rows[i].a-left,b=rows[i].b-left,delta=b-a;
                double avg=fabs(delta)>1e-7?(primitive(b,span)-primitive(a,span))/delta:
                    clamp((a+b)*.5,0.,span);
                area+=rows[i].height*avg;
            }
            alpha[(size_t)y*width+x]=(uint8_t)fmin(255.,floor(256*fabs(area)+1e-8));
        }
    }
    return true;
}

static bool draw_rgb(void *opaque,int scale,uint8_t *rgb)
{
    const RoundedFill *fill=opaque;
    int width=fill->widthPixels*scale,height=fill->heightPixels*scale;
    size_t area=(size_t)width*height;
    uint8_t *alpha=malloc(area);if(!alpha)return false;
    bool ok=draw_mask(opaque,scale,alpha);
    if(ok)for(int y=0;y<height;y++)for(int x=0;x<width;x++){
        size_t i=(size_t)y*width+x;
        const uint8_t *paper=fill->background+3*((size_t)(y/scale)*fill->widthPixels+x/scale);
        unsigned coverage=alpha[i];
        for(int c=0;c<3;c++)rgb[3*i+c]=(fill->ink[c]*coverage+paper[c]*(255-coverage))/255;
    }
    free(alpha);return ok;
}

static bool valid_fill(const RoundedFill *fill,int p,int q)
{
    return isfinite(fill->x)&&isfinite(fill->y)&&isfinite(fill->width)&&isfinite(fill->height)&&
        isfinite(fill->radius)&&isfinite(fill->left)&&isfinite(fill->right)&&fill->width>0&&fill->height>0&&
        fill->radius>=0&&fill->left<fill->right&&fill->widthPixels>0&&fill->heightPixels>0&&q>=1&&p>=q;
}

bool NXTTigerRasterRoundedFillOverDevice(double x,double y,double width,double height,double radius,
    double clipLeft,double clipRight,int allocationWidth,int allocationHeight,int p,int q,
    const uint8_t ink[3],const uint8_t *deviceBackground,uint8_t *rgb)
{
    if(!ink||!deviceBackground||!rgb)return false;
    RoundedFill fill={x,y,width,height,radius,clipLeft,clipRight,allocationWidth,allocationHeight,{ink[0],ink[1],ink[2]},NULL};
    if(!valid_fill(&fill,p,q))return false;
    NXTTigerReduceScale(&p,&q);if(p>8)return false;
    size_t area=(size_t)((allocationWidth*p+q-1)/q)*((allocationHeight*p+q-1)/q);
    uint8_t *alpha=malloc(area);if(!alpha)return false;
    bool ok=NXTTigerRasterLayer(allocationWidth,allocationHeight,1,p,q,draw_mask,&fill,alpha);
    if(ok)for(size_t i=0;i<area;i++){
        unsigned coverage=alpha[i];
        for(int c=0;c<3;c++)rgb[3*i+c]=(ink[c]*coverage+deviceBackground[3*i+c]*(255-coverage))/255;
    }
    free(alpha);return ok;
}

bool NXTTigerRasterRoundedFill(double x,double y,double width,double height,double radius,
    double clipLeft,double clipRight,int red,int green,int blue,int allocationWidth,int allocationHeight,
    int p,int q,const uint8_t *background,uint8_t *rgb)
{
    if(!background||!rgb||red<0||red>255||green<0||green>255||blue<0||blue>255)return false;
    RoundedFill fill={x,y,width,height,radius,clipLeft,clipRight,allocationWidth,allocationHeight,{red,green,blue},background};
    return valid_fill(&fill,p,q)&&NXTTigerRasterLayer(allocationWidth,allocationHeight,3,p,q,draw_rgb,&fill,rgb);
}
