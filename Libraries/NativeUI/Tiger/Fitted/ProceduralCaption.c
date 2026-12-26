/* Independent vector caption proof of concept. Outlines originate from the
 * licensed Go typeface and are fitted through continuous control points.
 * The renderer integrates oriented polygon edges over device pixels. */
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>

#include "CaptionLayer.h"
typedef NXTTigerCaptionPoint Point;
typedef NXTTigerCaptionSegment Segment;
#include "caption_parameters.h"
#include "held_caption_parameters.h"

static double clamp(double x,double lo,double hi)
{
    return x<lo?lo:x>hi?hi:x;
}
static double primitive(double t)
{
    double v=clamp(t,0,1);
    return .5*v*v+fmax(0,t-1);
}
static Point point_at(const Segment *s,double t,double scale,double offset_x,double offset_y)
{
    double r=1-t;
    double x=s->line?r*s->a.x+t*s->c.x:r*r*s->a.x+2*r*t*s->b.x+t*t*s->c.x;
    double y=s->line?r*s->a.y+t*s->c.y:r*r*s->a.y+2*r*t*s->b.y+t*t*s->c.y;
    return (Point){(x+offset_x)*scale,(y+offset_y)*scale};
}

typedef struct { Point a,b; } Edge;
typedef struct { size_t first,last; double left,right,top,bottom; } Glyph;

static bool render_caption(uint8_t *gray,int width,int height,double scale,double offset_x,double offset_y,
                           const Segment *outline,size_t segment_count,const size_t *ends,size_t glyph_count,
                           double gamma)
{
    if(!gray||width<=0||height<=0||!isfinite(scale)||scale<=0||scale>8)return false;
    enum { subdivisions=32 };
    Edge *edges=malloc(sizeof(Edge)*segment_count*subdivisions);
    if(!edges)return false;
    Glyph glyphs[glyph_count];
    size_t count=0;
    for(size_t glyph=0;glyph<glyph_count;glyph++) {
        Glyph *g=glyphs+glyph;
        *g=(Glyph){count,count,INFINITY,-INFINITY,INFINITY,-INFINITY};
        size_t first=glyph?ends[glyph-1]:0,last=ends[glyph];
        for(size_t k=first;k<last;k++) {
            const Segment *s=outline+k;
            int n=s->line?1:subdivisions;
            Point a=point_at(s,0,scale,offset_x,offset_y);
            for(int i=1;i<=n;i++) {
                Point b=point_at(s,(double)i/n,scale,offset_x,offset_y);
                edges[count++]=(Edge){a,b};
                g->left=fmin(g->left,fmin(a.x,b.x));g->right=fmax(g->right,fmax(a.x,b.x));
                g->top=fmin(g->top,fmin(a.y,b.y));g->bottom=fmax(g->bottom,fmax(a.y,b.y));a=b;
            }
        }
        g->last=count;
    }
    /* Bin each oriented segment into the rows that it crosses. Each
     * sample sees exactly the same ordered edges and ink multiplication.
     * Keep the edge intersection storage local to one glyph, even on a wide surface. */
    typedef struct { double a,b,height; } RowEdge;
    size_t *rows=malloc(((size_t)height+1)*sizeof(*rows));
    double *area=malloc((size_t)width*sizeof(*area));
    RowEdge *spans=NULL;size_t capacity=0;
    size_t needed=(size_t)height*width;
    if((needed/width)!=(size_t)height||needed>SIZE_MAX/sizeof(double)){
        free(rows);free(area);free(edges);return false;
    }
    double *outside=malloc(needed*sizeof(*outside));
    if(!outside||!rows||!area){free(edges);free(rows);free(outside);free(area);return false;}
    for(size_t i=0;i<needed;i++)outside[i]=1.;
    for(size_t glyph=0;glyph<glyph_count;glyph++){
        const Glyph *g=glyphs+glyph;
        int first=(int)clamp(floor(g->left),0,width),last=(int)clamp(ceil(g->right),0,width);
        int top=(int)clamp(floor(g->top),0,height),bottom=(int)clamp(ceil(g->bottom),0,height);
        if(first>=last||top>=bottom)continue;
        memset(rows+top,0,(size_t)(bottom-top)*sizeof(*rows));
        for(size_t k=g->first;k<g->last;k++){
            const Edge *e=edges+k;
            if(fabs(e->b.y-e->a.y)<=1e-10)continue;
            int lo=(int)clamp(floor(fmin(e->a.y,e->b.y)),top,bottom);
            int hi=(int)clamp(ceil(fmax(e->a.y,e->b.y)),lo,bottom);
            for(int y=lo;y<hi;y++)rows[y]++;
        }
        size_t total=0;
        for(int y=top;y<bottom;y++){
            size_t length=rows[y];
            rows[y]=total;total+=length;
        }
        if(total>capacity){
            if(total>SIZE_MAX/sizeof(*spans)){
                free(spans);free(area);free(outside);free(rows);free(edges);
                return false;
            }
            RowEdge *grown=realloc(spans,total*sizeof(*spans));
            if(!grown){
                free(spans);free(area);free(outside);free(rows);free(edges);
                return false;
            }
            capacity=total;spans=grown;
        }
        for(size_t k=g->first;k<g->last;k++){
            const Edge *e=edges+k;
            double vx=e->b.x-e->a.x,vy=e->b.y-e->a.y;
            if(fabs(vy)<=1e-10)continue;
            int low=(int)clamp(floor(fmin(e->a.y,e->b.y)),top,bottom);
            int high=(int)clamp(ceil(fmax(e->a.y,e->b.y)),low,bottom);
            for(int y=low;y<high;y++){
                double t0=(y-e->a.y)/vy,t1=(y+1-e->a.y)/vy;
                double lo=clamp(fmin(t0,t1),0,1),hi=clamp(fmax(t0,t1),0,1);
                spans[rows[y]++]=(RowEdge){e->a.x+vx*lo,e->a.x+vx*hi,vy*(hi-lo)};
            }
        }
        for(int py=top;py<bottom;py++){
            for(int px=first;px<last;px++)area[px]=0.;
            size_t begin=py==top?0:rows[py-1];
            for(size_t i=begin;i<rows[py];i++){
                RowEdge edge=spans[i];
                int limit=(int)clamp(ceil(fmax(edge.a,edge.b)),first,last);
                for(int px=first;px<limit;px++){
                    double xa=edge.a-px,xb=edge.b-px,step=xb-xa;
                    double avg=fabs(step)>1e-7?(primitive(xb)-primitive(xa))/step:clamp((xa+xb)*.5,0,1);
                    area[px]+=edge.height*avg;
                }
            }
            for(int px=first;px<last;px++)
                outside[(size_t)py*width+px]*=1-clamp(fabs(area[px]),0,1);
        }
    }
    for(int py=0;py<height;py++){
        for(int px=0;px<width;px++){
            size_t i=(size_t)py*width+px;
            if(outside[i]==1.&&gamma>0.)continue;
            double ink=pow(clamp(1-outside[i],0,1),gamma);
            gray[i]=(uint8_t)lround(gray[i]*(1-ink));
        }
    }
    free(outside);free(area);free(rows);free(spans);
    free(edges);
    return true;
}

bool NXTTigerDrawCaptionMask(uint8_t *gray,int width,int height,double scale,double x,double y,
                            const Segment *outline,size_t count,const size_t *ends,size_t glyphs,double gamma)
{
    return render_caption(gray,width,height,scale,x,y,outline,count,ends,glyphs,gamma);
}

bool render_caption_gray(uint8_t *gray,int width,int height,double scale,double offset_x,double offset_y)
{
    return render_caption(gray,width,height,scale,offset_x,offset_y,segments,
        sizeof(segments)/sizeof(segments[0]),glyph_ends,sizeof(glyph_ends)/sizeof(glyph_ends[0]),caption_gamma);
}

bool render_held_caption_remaining(uint8_t *remaining,int width,int height,double scale,double offset_x,double offset_y)
{
    return render_caption(remaining,width,height,scale,offset_x,offset_y,held_segments,
        sizeof(held_segments)/sizeof(held_segments[0]),held_glyph_ends,
        sizeof(held_glyph_ends)/sizeof(held_glyph_ends[0]),held_caption_gamma);
}
