#include "geometry_parameters.h"

static double visual_smoothstep(double x)
{
    x=clamp(x,0,1);return x*x*(3-2*x);
}

/* The distance follows the fitted superelliptic cap in normal coordinates.
 * A distance measured normal to the contour gives the rim a consistent width. */
static double refined_distance(double x,double y,const double *g)
{
    double ry=y<g[1]?g[3]:g[4],nx=fmax(0,g[0]-x)/g[2],ny=fabs(y-g[1])/ry;
    double power=g[5],norm=pow(pow(nx,power)+pow(ny,power)+1e-12,1/power);
    double dx=pow(fmax(nx,1e-6),power-1)/g[2],dy=pow(fmax(ny,1e-6),power-1)/ry;
    double grad=hypot(dx,dy)/pow(fmax(norm,1e-6),power-1);
    return clamp((1-norm)/fmax(grad,.08),-40,15);
}

static void refined_visual_sample(double x,double y,int width,double *alpha,double *premul)
{
    const double *g=refined_geometry,*l=refined_appearance;
    double cx=fmin(x,width-x),nx=fmax(0,g[0]-cx)/g[2];
    double d=refined_distance(cx,y,g),sd=refined_distance(cx,y-g[7],g);
    double upper=visual_smoothstep((g[1]-y)/g[3]),bottom=visual_smoothstep((y-g[1])/g[4]);
    double cap_phase=clamp(nx/.9,0,1),edge=g[6]+cap_phase*(g[16]*upper+g[17]*(1-upper-bottom));
    double face=visual_smoothstep(.5+d/edge);
    double spread=g[8]+(g[9]-g[8])*bottom,gap=fmax(0,-sd);
    double gate=g[12]*upper+g[13]*(1-upper-bottom)+bottom;
    double shadow=g[11]*gate*((1-g[14])*exp(-.5*pow(gap/spread,g[10]))+g[14]*exp(-.5*pow(gap/(spread*g[15]),2)));
    *alpha=clamp(face+(1-face)*shadow,0,1);
    double cap=clamp(nx/.98,0,1),topgate=visual_smoothstep((g[1]-y+1.)/l[5]);
    double rimfade=l[4]+(1-l[4])*topgate,rim=(1-visual_smoothstep((d-l[0]+l[1]*.5)/l[1]))*rimfade;
    double rimcolor=l[2]+(l[3]-l[2])*cap*(1-upper);
    double topfill=bernstein(clamp((y-6.5)/7.,0,1),refined_upper,5);
    double lowerfill=bernstein(clamp((y-14.5)/9.,0,1),refined_lower,5);
    double transition=visual_smoothstep((y-l[13]+l[14]*.5)/l[14]);
    double fill=topfill+(lowerfill-topfill)*transition;
    double bevel=l[9]*upper+l[10]*(1-upper-bottom)+l[11]*bottom;
    double shade=clamp(fill-bevel*pow(cap,l[12]),0,1);
    double glow=l[8]*exp(-.5*pow((d-l[6])/l[7],2))*topgate;
    shade+= (1-shade)*glow;
    shade+=(rimcolor-shade)*rim;
    *premul=clamp(face*shade,0,*alpha);
}
