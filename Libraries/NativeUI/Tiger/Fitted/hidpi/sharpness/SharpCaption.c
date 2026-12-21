/* Independent vector caption proof of concept. Outlines originate from the
 * licensed Go typeface and are fitted through continuous control points.
 * The renderer integrates oriented polygon edges over device pixels. */
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <math.h>
#include <stdlib.h>

typedef struct { double x,y; } Point;
typedef struct { Point a,b,c; bool line; } Segment;
#include "../refinement/refined_caption_parameters.h"
#include "../refinement/type_metrics.h"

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
typedef struct { double x,baseline,xheight,ascender,gamma; } Hint;
static double blend(double a,double b,double t){t=clamp(t,0,1);t=t*t*(3-2*t);return a+(b-a)*t;}
static Point point_at(const Segment *s,double t,double scale,double offset_x,double offset_y,Hint hint)
{
    double r=1-t;
    double x=s->line?r*s->a.x+t*s->c.x:r*r*s->a.x+2*r*t*s->b.x+t*t*s->c.x;
    double y=s->line?r*s->a.y+t*s->c.y:r*r*s->a.y+2*r*t*s->b.y+t*t*s->c.y;
    double shift=y<type_xheight?blend(hint.ascender,hint.xheight,(y-type_ascender)/(type_xheight-type_ascender)):
        blend(hint.xheight,hint.baseline,(y-type_xheight)/(type_baseline-type_xheight));
    return (Point){(x+offset_x)*scale+hint.x,(y+offset_y)*scale+shift};
}

typedef struct { Point a,b; } Edge;
typedef struct { size_t first,last; double left,right,top,bottom; } Glyph;

static bool render_visual_caption_impl(uint8_t *gray,double *precise,int width,int height,double scale,double offset_x,double offset_y,Hint hint)
{
    if((!gray&&!precise)||width<=0||height<=0||!isfinite(scale)||scale<=0||scale>8)return false;
    enum { subdivisions=32, glyph_count=sizeof(glyph_ends)/sizeof(glyph_ends[0]) };
    Edge *edges=malloc(sizeof(Edge)*(sizeof(segments)/sizeof(segments[0]))*subdivisions);
    if(!edges)return false;
    Glyph glyphs[glyph_count];
    size_t count=0;
    for(size_t glyph=0;glyph<glyph_count;glyph++) {
        Glyph *g=glyphs+glyph;
        *g=(Glyph){count,count,INFINITY,-INFINITY,INFINITY,-INFINITY};
        size_t first=glyph?glyph_ends[glyph-1]:0,last=glyph_ends[glyph];
        for(size_t k=first;k<last;k++) {
            const Segment *s=segments+k;
            int n=s->line?1:subdivisions;
            Point a=point_at(s,0,scale,offset_x,offset_y,hint);
            for(int i=1;i<=n;i++) {
                Point b=point_at(s,(double)i/n,scale,offset_x,offset_y,hint);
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
        double ink=pow(clamp(1-outside,0,1),hint.gamma);
        /* Optical edge contrast is progressively restored on denser grids.
         * Preserve fully covered and uncovered samples and the contour position. */
        double contrast=clamp((scale-1.)*.35,0.,.35);
        ink=clamp(ink+contrast*ink*(1-ink)*(2*ink-1),0,1);
        size_t i=(size_t)py*width+px;
        if(gray)gray[i]=(uint8_t)lround(gray[i]*(1-ink));
        else precise[i]*=1-ink;
    }
    free(edges);
    return true;
}

/* Candidate entry point for native optical-phase calibration. */
bool render_hint_caption(uint8_t *gray,int width,int height,double scale,double offset_x,double offset_y,double phase,double baseline,double xheight,double ascender,double gamma)
{
    Hint h={phase,baseline,xheight,ascender,gamma};
    return render_visual_caption_impl(gray,NULL,width,height,scale,offset_x,offset_y,h);
}

#include "sharp_hint_profile.h"

static Hint choose_hint(double scale,double offset_x,double offset_y)
{
    (void)offset_x;(void)offset_y;
    int count=sizeof(hint_scales)/sizeof(hint_scales[0]);
    if(scale<=1.)return hint_profiles[0];
    if(scale>=2.) {
        Hint h=hint_profiles[count-1];double fade=clamp(3.-scale,0,1);
        h.x*=fade;h.baseline*=fade;h.xheight*=fade;h.ascender*=fade;h.gamma=1-(1-h.gamma)*fade;return h;
    }
    int i=0;while(i+1<count-1&&scale>hint_scales[i+1])i++;
    double t=(scale-hint_scales[i])/(hint_scales[i+1]-hint_scales[i]);Hint a=hint_profiles[i],b=hint_profiles[i+1];
    return (Hint){a.x+(b.x-a.x)*t,a.baseline+(b.baseline-a.baseline)*t,a.xheight+(b.xheight-a.xheight)*t,a.ascender+(b.ascender-a.ascender)*t,a.gamma+(b.gamma-a.gamma)*t};
}

bool render_visual_caption_gray(uint8_t *gray,int width,int height,double scale,double offset_x,double offset_y)
{
    return render_visual_caption_impl(gray,NULL,width,height,scale,offset_x,offset_y,choose_hint(scale,offset_x,offset_y));
}

bool render_visual_caption_precise(double *gray,int width,int height,double scale,double offset_x,double offset_y)
{
    return render_visual_caption_impl(NULL,gray,width,height,scale,offset_x,offset_y,choose_hint(scale,offset_x,offset_y));
}
