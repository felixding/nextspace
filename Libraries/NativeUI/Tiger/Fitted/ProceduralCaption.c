/* Independent vector caption proof of concept. Outlines originate from the
 * licensed Go typeface and are fitted through continuous control points.
 * The renderer integrates oriented polygon edges over device pixels. */
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <math.h>
#include <stdlib.h>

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
static double edge_area(Point a,Point b,int px,int py)
{
    double vx=b.x-a.x,vy=b.y-a.y;
    if(fabs(vy)<=1e-10)return 0;
    double t0=(py-a.y)/vy,t1=(py+1-a.y)/vy;
    double lo=clamp(fmin(t0,t1),0,1),hi=clamp(fmax(t0,t1),0,1);
    double xa=a.x+vx*lo-px,xb=a.x+vx*hi-px,step=xb-xa;
    double avg=fabs(step)>1e-7?(primitive(xb)-primitive(xa))/step:clamp((xa+xb)*.5,0,1);
    return vy*(hi-lo)*avg;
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
    for(int py=0;py<height;py++)for(int px=0;px<width;px++) {
        double outside=1;
        for(size_t glyph=0;glyph<glyph_count;glyph++) {
            const Glyph *g=glyphs+glyph;
            if(px+1<=g->left||px>=g->right||py+1<=g->top||py>=g->bottom)continue;
            double area=0;
            for(size_t k=g->first;k<g->last;k++) {
                const Edge *e=edges+k;
                if(py+1<=fmin(e->a.y,e->b.y)||py>=fmax(e->a.y,e->b.y))continue;
                area+=edge_area(e->a,e->b,px,py);
            }
            outside*=1-clamp(fabs(area),0,1);
        }
        double ink=pow(clamp(1-outside,0,1),gamma);
        size_t i=(size_t)py*width+px;
        gray[i]=(uint8_t)lround(gray[i]*(1-ink));
    }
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
