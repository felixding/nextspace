#include "DatePickerRenderer.h"
#include "CapComposition.h"
#include "CaptionLayer.h"
#include "date_picker_marks_cap_parameters.h"
#include "hidpi/LayerRaster.h"
#include "hidpi/ScaleRatio.h"
#include <math.h>
#include <limits.h>
#include <pthread.h>
#include <stdlib.h>
#include <string.h>

typedef NXTTigerCaptionSegment Segment;
#include "date_picker_clock_labels.h"
#include "date_picker_clock_optics.h"

static const NXTTigerCapProfile *mark_profile(int mark)
{
    static const NXTTigerCapProfile *const profiles[]={
        &date_picker_marks_back,&date_picker_marks_next,&date_picker_marks_home,
        &date_picker_marks_back_held,&date_picker_marks_next_held,&date_picker_marks_home_held,
        &date_picker_marks_clock_center
    };
    return mark>=0&&mark<sizeof(profiles)/sizeof(*profiles)?profiles[mark]:NULL;
}

bool NXTTigerRasterDatePickerMark(int mark,int p,int q,const uint8_t *background,uint8_t *rgb)
{
    const NXTTigerCapProfile *profile=mark_profile(mark);
    if(!profile||!background||!rgb)return false;
    int size=mark==NXTTigerDatePickerClockCenter?8:12;
    NXTTigerCapPlacement layer={.profile=profile,.width=size};
    return NXTTigerRasterCapLayers(&layer,1,size,size,p,q,background,rgb);
}

enum { ClockWidth=122, ClockHeight=123 };
static const double pi=3.14159265358979323846;

static double clamp(double value)
{
    return fmax(0.,fmin(1.,value));
}

static double mix(double a,double b,double proportion)
{
    return a+(b-a)*clamp(proportion);
}

/* Ink and shadow fade into the face at the toe of the contrast curve. */
static double ink_response(double loss)
{
    if(loss<=0.)return 0.;
    return fmax(0.,loss-clock_ink_response[0]*exp(-loss/clock_ink_response[1]));
}

/* The independent optical model has a continuous radial metal profile,
 * a feathered outline and a separate soft shadow. Angular harmonics
 * describe the directional lighting of the ring and repeated raised marks. */
static double directional_profile(double position,const double *knots,const double *values,size_t length,
                                 int columns,const double *orders,double cosTheta,double sinTheta)
{
    size_t stop=0,limit=length-1;
    while(stop+1<limit){
        size_t middle=stop+(limit-stop)/2;
        if(position>knots[middle])stop=middle;
        else limit=middle;
    }
    double phase=clamp((position-knots[stop])/(knots[stop+1]-knots[stop]));
    const double *a=values+stop*columns,*b=a+columns;
    double result=mix(a[0],b[0],phase),cosine=1.,sine=0.;
    /* The bevel and contact light share four identical folds. Rotate
       a whole quadrant harmonic at once between adjacent fold orders. */
    double c2=cosTheta*cosTheta-sinTheta*sinTheta,v2=2*cosTheta*sinTheta;
    double c4=c2*c2-v2*v2,v4=2*c2*v2;
    int current=0;
    for(int harmonic=0;harmonic<(columns-1)/2;harmonic++){
        int order=orders?(int)orders[harmonic]:harmonic+1;
        while(current+4<=order){
            double next=cosine*c4-sine*v4;
            sine=sine*c4+cosine*v4;cosine=next;current+=4;
        }
        while(current<order){
            double next=cosine*cosTheta-sine*sinTheta;
            sine=sine*cosTheta+cosine*sinTheta;cosine=next;current++;
        }
        result+=mix(a[2*harmonic+1],b[2*harmonic+1],phase)*cosine+
                mix(a[2*harmonic+2],b[2*harmonic+2],phase)*sine;
    }
    return result;
}

/* Two concentric stamped surfaces can deflect independently under the
 * tool. Warp their full contours and taper before evaluating the coating
 * and the exposure of the cast shadow. */
static double formed_profile(double radial,double section,double c,double sn,
                             const double *form)
{
    double shift=form[0],s=sn,v=c;
    for(int i=1;i<=6;i++){
        shift+=form[2*i-1]*s+form[2*i]*v;
        if(i<=4)shift+=section*(form[12+2*i]*s+form[13+2*i]*v);
        double next=v*c-s*sn;
        s=s*c+v*sn;v=next;
    }
    return radial+shift+section*form[13];
}

static double rim_gray(double x,double y)
{
    const double *g=clock_metal_geometry;
    double dx=x-g[0],dy=(y-g[1])*g[2],radius=hypot(dx,dy);
    if(radius<50.)return 255.;
    double c=dx/radius,s=dy/radius,c2=c*c-s*s,s2=2*c*s,c4=c2*c2-s2*s2;
    double distance=g[3]-radius+g[4]*c2+g[5]*s2+g[6]*c4;
    distance=formed_profile(distance,fmax(-1.2,fmin(1.2,(distance-2.)/2.5)),c,s,clock_metal_form);
    /* Past the last bevel stop the paint is fully white. */
    if(distance>=clock_metal_knots[sizeof(clock_metal_knots)/sizeof(*clock_metal_knots)-1])return 255.;
    double loss=directional_profile(distance,clock_metal_knots,&clock_metal_light[0][0],
        sizeof(clock_metal_knots)/sizeof(*clock_metal_knots),
        sizeof(clock_metal_light[0])/sizeof(double),clock_metal_orders,c,s);
    return fmax(0.,fmin(255.,255.-loss));
}

static double edge_coverage(double x,double y,int scale)
{
    const double *g=clock_edge_geometry;
    double dx=x-g[0],dy=(y-g[1])*g[3],radius=hypot(dx,dy);
    if(radius<56.)return 1.;
    if(radius>61.)return 0.;
    double h=g[2]-radius;
    double projected=formed_profile(h,fmax(-1.2,fmin(1.2,h/3)),dx/radius,dy/radius,clock_edge_form);
    /* Only an aperture-width band sees the penumbra. On a fractional
       grid most samples fall wholly on one side of that band. */
    if(projected*scale<=clock_edge_knots[0])return 0.;
    if(projected*scale>=clock_edge_knots[sizeof(clock_edge_knots)/sizeof(*clock_edge_knots)-1])return 1.;
    return clamp(directional_profile(projected*scale,clock_edge_knots,&clock_edge_light[0][0],
        sizeof(clock_edge_knots)/sizeof(*clock_edge_knots),
        sizeof(clock_edge_light[0])/sizeof(double),clock_edge_orders,dx/radius,dy/radius));
}

static double shadow_coverage(double x,double y)
{
    const double *g=clock_shadow_geometry;
    double dx=x-clock_shadow_center[0]-g[0],dy=(y-clock_shadow_center[1]-g[1])*g[3];
    double radius=hypot(dx,dy);
    if(radius>65.||radius<1.)return 0.;
    double c=dx/radius,s=dy/radius,c2=c*c-s*s,s2=2*c*s,c4=c2*c2-s2*s2,s4=2*c2*s2;
    double distance=radius-g[2]+59.5+g[4]*c2+g[5]*s2+g[6]*c4+g[7]*s4;
    distance=formed_profile(distance,fmax(-1.2,fmin(1.2,(distance-59.5)/3)),c,s,clock_shadow_form);
    double intensity=directional_profile(distance,clock_shadow_knots,&clock_shadow_light[0][0],
        sizeof(clock_shadow_knots)/sizeof(*clock_shadow_knots),
        sizeof(clock_shadow_light[0])/sizeof(double),clock_shadow_orders,c,s);
    return fmax(0.,fmin(.6,intensity));
}

static double square_mark(double longitudinal,double tangential,double length,double width,double softness)
{
    return clamp((length-fabs(longitudinal))/softness+.5)*
           clamp((width-fabs(tangential))/softness+.5);
}

typedef struct {
    double sine,cosine,x,y,length,width,softness;
    double shadowU,shadowV,shadowSpread,shadowBlur,brightU,brightV;
    double strength;
    double pigments[36][3];
} ClockTick;

/* All stations on the ring share a single ink and light law per nib size.
   Resolve the two directional harmonics before the coverage integration. */
static ClockTick clock_tick(int index)
{
    double angle=index*pi/30,sine=sin(angle),cosine=cos(angle);
    bool major=index%5==0;
    const double *g=major?clock_tick_major_geometry:clock_tick_minor_geometry;
    const double *at=clock_tick_placement[index];
    double s=sin(angle+at[4]),c=cos(angle+at[4]);
    ClockTick tick={s,c,g[0]+(g[2]+at[0])*sine+at[1]*cosine,
        g[1]-(g[2]+at[0])*cosine+at[1]*sine,g[3]+at[2],g[4]+at[3],g[5],
        g[6]*s-g[7]*c,g[6]*c+g[7]*s,g[8],g[9],
        g[10]*s-g[11]*c,g[10]*c+g[11]*s,1.+at[5],{{0}}};
    const double (*light)[3]=major?clock_tick_major_light:clock_tick_minor_light;
    const double orientation[]={1.,sine,cosine,2*sine*cosine,cosine*cosine-sine*sine};
    const int orders[]={5,3,3,3,3,3,3,3,5,1,3,3,3,3,5,5,5,3,3,3,3,
                        1,1,1,1,1,1,1,1,3,3,3,5,1,3,3};
    int source=0;
    for(int facet=0;facet<36;facet++){
        for(int k=0;k<orders[facet];k++,source++)
            for(int channel=0;channel<3;channel++)
                tick.pigments[facet][channel]+=orientation[k]*light[source][channel];
    }
    return tick;
}

static inline double signed_unit(double f)
{
    return fmax(-1.,fmin(1.,f));
}

static void dial_tick(const ClockTick *tick,double x,double y,int scale,double loss[3])
{
    double s=tick->sine,c=tick->cosine,l=tick->length,w=tick->width,soft=tick->softness;
    double u=(x-tick->x)*s-(y-tick->y)*c,v=(x-tick->x)*c+(y-tick->y)*s;
    double su=tick->shadowU,sv=tick->shadowV,spread=tick->shadowSpread,blur=tick->shadowBlur;
    double margin=(fabs(s)+fabs(c))*.5/scale;
    if(fabs(u)>l+2.61+margin||fabs(v)>w+2.61+margin)return;
    double total[36]={0};
    enum {samples=4};
    for(int iy=0;iy<samples;iy++)for(int ix=0;ix<samples;ix++){
        double dx=((ix+.5)/samples-.5)/scale,dy=((iy+.5)/samples-.5)/scale;
        double uu=u+dx*s-dy*c,vv=v+dx*c+dy*s;
        if(fabs(uu)>l+2.61||fabs(vv)>w+2.61)continue;
        double lid=square_mark(uu,vv,l,w,soft);
        double core=square_mark(uu-su,vv-sv,l+spread,w+spread,blur)*(1.-lid);
        double bu=tick->brightU,bv=tick->brightV;
        double front=fmax(0.,lid-square_mark(uu-bu,vv-bv,l,w,soft));
        double back=fmax(0.,lid-square_mark(uu+bu,vv+bv,l,w,soft));
        double h=signed_unit(uu/l),q=signed_unit(vv/w);
        double arch=1.-h*h,lane=1.-q*q;
        double tile=signed_unit((uu+1.3*c)/l),cup=1.-tile*tile;
        double a=square_mark(uu+.21*s+1.02*c,vv+.21*c-1.02*s,l+.32,w+.32,1.07)*(1.-lid);
        double b=square_mark(uu+1.4*c,vv-1.4*s,l-.13,w-.13,1.25)*(1.-lid);
        double d=square_mark(uu-.06*s+1.84*c,vv-.06*c-1.84*s,l+.17,w+.17,1.11)*(1.-lid);
        double haze=square_mark(uu+.84*c,vv-.84*s,l+.24,w+.24,2.56)*(1.-lid);
        double flash=square_mark(uu-.45*c,vv+.45*s,l+.08,w+.08,.92)*(1.-lid);
        double smear=square_mark(uu-.7*c,vv+.7*s,l+.23,w+.23,1.19)*(1.-lid);
        double facet[]={lid,core,front,back,lid*h,lid*q,arch*lid,lane*lid,lid*(1.-lid),
            h*q*lid,core*arch,core*lane,front*arch,back*arch,a,b,d,b*tile,b*cup,d*tile,d*cup,
            lid*q*arch,lid*h*lane,lane*arch*lid,lid*lid*arch,a*tile,b*(h-tile),
            d*h*q,core*tile,a*arch,b*arch,d*arch,haze,haze*tile,flash,smear};
        for(int i=0;i<36;i++)total[i]+=facet[i];
    }
    for(int i=0;i<36;i++){
        double weight=tick->strength*total[i]/(samples*samples);
        for(int ch=0;ch<3;ch++)loss[ch]+=weight*tick->pigments[i][ch];
    }
}


static bool clock_label_mask(uint8_t *mask,uint8_t *scratch,int width,int height,int scale,
                             double x,double y,double weight,double gamma)
{
    static const double offsets[][2]={{0,0},{-1,0},{1,0},{0,-1},{0,1}};
    size_t area=(size_t)width*height;memset(mask,255,area);
    unsigned count=weight==0.?1:sizeof(offsets)/sizeof(*offsets);
    for(unsigned i=0;i<count;i++){
        memset(scratch,255,area);
        if(!NXTTigerDrawCaptionMask(scratch,width,height,scale,x+weight*offsets[i][0],y+weight*offsets[i][1],
            segments,sizeof(segments)/sizeof(*segments),glyph_ends,sizeof(glyph_ends)/sizeof(*glyph_ends),gamma))return false;
        for(size_t j=0;j<area;j++)if(scratch[j]<mask[j])mask[j]=scratch[j];
    }
    return true;
}

typedef struct {
    uint8_t *masks;
    double *filtered;
} ClockLabels;

typedef struct {
    int scale;
    uint8_t *mask,*scratch;
    double dx,dy,weight,gamma;
    bool ready;
} ClockImpression;

static void *print_clock_impression(void *opaque)
{
    ClockImpression *job=opaque;
    int scale=job->scale;
    job->ready=clock_label_mask(job->mask,job->scratch,ClockWidth*scale,ClockHeight*scale,scale,
                               job->dx,job->dy,job->weight,job->gamma);
    return NULL;
}

static bool prepare_clock_labels(int scale,ClockLabels *labels)
{
    const double *g=clock_label_shader;
    int width=ClockWidth*scale,height=ClockHeight*scale;
    size_t area=(size_t)width*height;
    uint8_t *masks=malloc(7*area);double *filtered=calloc(2*area,sizeof(double));
    if(!masks||!filtered){free(masks);free(filtered);return false;}
    uint8_t *body=masks,*shadow=body+area,*bright=shadow+area,*dark=bright+area;
    uint8_t *scratch=dark+area;
    /* Form the independent raised impression and its offset cast while
     * the caller prepares the two specular edges. The two workers own
     * separate scratch buffers. The paint order is unchanged. */
    ClockImpression jobs[2]={
        {scale,body,scratch+2*area,0,0,g[0],g[1],false},
        {scale,shadow,scratch+area,g[2],g[3],g[5],1.,false}
    };
    pthread_t threads[2];
    bool started[2];
    for(int k=0;k<2;k++){
        started[k]=pthread_create(threads+k,NULL,print_clock_impression,jobs+k)==0;
        if(!started[k])print_clock_impression(jobs+k);
    }
    bool ok=clock_label_mask(bright,scratch,width,height,scale,g[6],g[7],0.,g[1])&&
        clock_label_mask(dark,scratch,width,height,scale,-g[6],-g[7],0.,g[1]);
    for(int k=0;k<2;k++)if(started[k])pthread_join(threads[k],NULL);
    if(!ok||!jobs[0].ready||!jobs[1].ready){free(masks);free(filtered);return false;}
    /* The cast is broader across a numeral than down the stem.
     * Normalize the two penumbra axes separately at device resolution. */
    double sigma=fmax(g[4],g[8])*scale;
    int support=(int)floor(4*sigma+.5);
    double kernels[2][2*support+1];
    int reach[2];
    for(int axis=0;axis<2;axis++){
        double spread=g[axis?4:8]*scale,normalization=0.;
        int half=(int)floor(4*spread+.5);
        reach[axis]=half;
        for(int i=-half;i<=half;i++){
            double value=exp(-.5*i*i/(spread*spread));
            kernels[axis][i+half]=value;
            normalization+=value;
        }
        for(int i=0;i<=2*half;i++)kernels[axis][i]/=normalization;
    }
    int radius=reach[0];
    const double *kernel=kernels[0];
    double *horizontal=filtered,*vertical=filtered+area;
    /* Visit the nonzero ink samples in their original summation order.
     * Most of the optical surface contains no lettering or shadow. */
    for(int y=0;y<height;y++){
        const uint8_t *ink=shadow+(size_t)y*width;
        double *row=horizontal+(size_t)y*width;
        for(int sourceX=0;sourceX<width;sourceX++){
            unsigned shade=255-ink[sourceX];
            if(!shade)continue;
            int low=sourceX<radius?-sourceX:-radius;
            int high=sourceX+radius<width?radius:width-1-sourceX;
            for(int i=low;i<=high;i++)
                row[sourceX+i]+=kernel[radius-i]*shade/255.;
        }
    }
    radius=reach[1];kernel=kernels[1];
    for(int sourceY=0;sourceY<height;sourceY++){
        const double *sourceRow=horizontal+(size_t)sourceY*width;
        int left=0,right=width;
        while(left<right&&sourceRow[left]==0.)left++;
        if(left==right)continue;
        while(sourceRow[right-1]==0.)right--;
        int low=sourceY<radius?-sourceY:-radius;
        int high=sourceY+radius<height?radius:height-1-sourceY;
        for(int i=low;i<=high;i++){
            double *row=vertical+(size_t)(sourceY+i)*width;
            double weight=kernel[radius-i];
            for(int x=left;x<right;x++)row[x]+=weight*sourceRow[x];
        }
    }
    *labels=(ClockLabels){masks,filtered};
    return true;
}

static void paint_clock_labels(int scale,uint8_t *rgba,const ClockLabels *labels)
{
    int width=ClockWidth*scale,height=ClockHeight*scale;
    size_t area=(size_t)width*height;
    const uint8_t *body=labels->masks,*bright=body+2*area,*dark=body+3*area;
    const double *vertical=labels->filtered+area;
    for(int y=0;y<height;y++)for(int x=0;x<width;x++){
        size_t i=(size_t)y*width+x;double ink=(255-body[i])/255.,shade=vertical[i]*(1-ink);
        if(ink==0.&&shade==0.)continue;
        double px=(x+.5)/scale,py=(y+.5)/scale;
        int hour=(int)lround(atan2(px-60.6,59.7-py)*6/pi);if(hour<0)hour+=12;
        double local=2*(py-clock_label_rows[hour][0])/clock_label_rows[hour][1];
        /* Opaque and translucent relief share the Go outlines. Compute
         * reflected light and shadow as their actual visible overlaps. */
        double front=(255-bright[i])/255.,back=(255-dark[i])/255.;
        double cast=(255-labels->masks[area+i])/255.,contact=vertical[i];
        double gloss=1.-ink;
        double basis[]={ink,shade,fmax(0.,ink-front)*ink,
            fmax(0.,ink-back)*ink,ink*(py-60)/60,ink*local,
            fmax(0.,front-ink)*ink,fmax(0.,back-ink)*ink,
            shade*ink,shade*ink*ink,shade*front,shade*back,cast*gloss,
            shade*fmax(0.,1-fabs(local)),contact*contact*gloss,ink*gloss*local,
            ink*front*back,ink*front*local,ink*back*local,ink*ink*gloss};
        for(int c=0;c<3;c++){
            double loss=0.;
            for(unsigned term=0;term<sizeof(clock_label_colors)/sizeof(clock_label_colors[0]);term++)
                loss+=basis[term]*clock_label_colors[term][c];
            rgba[4*i+c]=(uint8_t)lround(fmax(0.,fmin(rgba[4*i+3],rgba[4*i+c]-fmax(0.,loss-clock_label_ink_response[0]*exp(-loss/clock_label_ink_response[1])))));
        }
    }
}

typedef struct {
    int scale;
    uint8_t *rgba;
    int first,limit;
} ClockDial;

static void *paint_clock_dial(void *opaque)
{
    const ClockDial *dial=opaque;
    int scale=dial->scale;
    uint8_t *rgba=dial->rgba;
    int width=ClockWidth*scale;
    ClockTick ticks[60];
    for(int index=0;index<60;index++)ticks[index]=clock_tick(index);
    for(int y=dial->first;y<dial->limit;y++)for(int x=0;x<width;x++){
        uint8_t *out=rgba+4*((size_t)y*width+x);
        double px=(x+.5)/scale,py=(y+.5)/scale,dx=px-60.6,dy=py-59.6;
        double radius2=dx*dx+dy*dy;
        if(radius2<45.5*45.5){out[0]=out[1]=out[2]=out[3]=255;continue;}
        if(radius2>66.*66.){memset(out,0,4);continue;}
        double edge=edge_coverage(px,py,scale),shadow=edge<1?shadow_coverage(px,py):0.;
        out[3]=(uint8_t)lround(255*(edge+(1-edge)*shadow));
        if(edge==0.){out[0]=out[1]=out[2]=0;continue;}
        double metal=rim_gray(px,py),loss[3]={0};
        if(radius2>45.5*45.5&&radius2<56.*56.){
            int nearest=(int)lround(atan2(px-60.60,59.70-py)*30/pi);
            for(int offset=-1;offset<=1;offset++)dial_tick(ticks+(nearest+60+offset)%60,px,py,scale,loss);
        }
        if(loss[0]==0.&&loss[1]==0.&&loss[2]==0.){
            out[0]=out[1]=out[2]=(uint8_t)lround(edge*metal);
        }else{
            for(int channel=0;channel<3;channel++)
                out[channel]=(uint8_t)lround(edge*fmax(0.,fmin(255.,metal-ink_response(loss[channel]))));
        }
    }
    return NULL;
}

/* Calibrate the optical density of one logical printing aperture. All
 * numerals and minute marks use the same filter, evaluated only on our
 * Go contours, stroked ticks and radial shading. The filter has no position,
 * glyph or time inputs. It cannot draw the marks on an empty surface.
 * The native grid still evaluates the contours at device resolution.
 * LayerRaster conserves the calibrated integrals across that grid. */
enum { InkTerms=64, InkRadius=3 };

static void ink_response_layer(const double *input,int count,
    const double weights[][InkTerms],const double bias[InkTerms],double output[InkTerms])
{
    memcpy(output,bias,InkTerms*sizeof(double));
    for(int k=0;k<count;k++){
        if(input[k]==0.)continue;
        for(int j=0;j<InkTerms;j++)output[j]+=input[k]*weights[k][j];
    }
    for(int j=0;j<InkTerms;j++)output[j]/=1.+exp(-output[j]);
}

static bool finish_clock_ink(uint8_t *rgba)
{
    double *density=malloc(ClockWidth*ClockHeight*sizeof(*density));
    if(!density)return false;
    for(int i=0;i<ClockWidth*ClockHeight;i++){
        const uint8_t *color=rgba+4*i;
        density[i]=sqrt((765.-color[0]-color[1]-color[2])/765.);
    }
    for(int y=InkRadius;y<ClockHeight-InkRadius;y++)for(int x=InkRadius;x<ClockWidth-InkRadius;x++){
        int i=y*ClockWidth+x;
        double dx=x+.5-60.6,dy=y+.5-59.6;
        if(dx*dx+dy*dy>=55.5*55.5||rgba[4*i+3]!=255)continue;
        double patch[49],a[InkTerms],b[InkTerms];
        bool blank=true;
        int k=0;
        for(int v=-InkRadius;v<=InkRadius;v++)for(int u=-InkRadius;u<=InkRadius;u++){
            double ink=density[i+v*ClockWidth+u];
            if(ink!=0.)blank=false;
            patch[k++]=ink;
        }
        if(blank)continue;
        ink_response_layer(patch,k,clock_ink_neighborhood,clock_ink_bias,a);
        ink_response_layer(a,InkTerms,clock_ink_mixing,clock_ink_mixing_bias,b);
        for(int c=0;c<3;c++){
            double correction=clock_ink_tint_bias[c];
            for(int j=0;j<InkTerms;j++)correction+=clock_ink_tint[c][j]*b[j];
            double exposed=rgba[4*i+c]+16.*correction;
            rgba[4*i+c]=(uint8_t)lround(fmax(0.,fmin(255.,exposed)));
        }
    }
    free(density);
    return true;
}

static bool clock_geometry(int scale,uint8_t *rgba)
{
    /* The annular dial is symmetric in workload about its equator. Give
       its two disjoint half-planes to the available workers, and compute
       lettering on the caller while they shade the metal. */
    int height=ClockHeight*scale;
    int count=scale>=3?2:1;
    ClockDial halves[2]={{scale,rgba,0,count==1?height:height/2},
                         {scale,rgba,height/2,height}};
    pthread_t threads[2];
    bool running[2];
    for(int i=0;i<count;i++){
        running[i]=pthread_create(threads+i,NULL,paint_clock_dial,halves+i)==0;
        if(!running[i])paint_clock_dial(halves+i);
    }
    ClockLabels labels;
    bool ready=prepare_clock_labels(scale,&labels);
    for(int i=0;i<count;i++)if(running[i])pthread_join(threads[i],NULL);
    if(!ready)return false;
    paint_clock_labels(scale,rgba,&labels);
    free(labels.masks);free(labels.filtered);
    return scale!=1||finish_clock_ink(rgba);
}

/* The dial is an independently generated premultiplied optical surface.
 * Generate each bounded subpixel grid at most once per process, irrespective
 * of the date value, the backing color, or the number of open pickers. */
static const uint8_t *clock_samples(int scale)
{
    static pthread_mutex_t mutex=PTHREAD_MUTEX_INITIALIZER;
    static uint8_t *cache[9];
    if(scale<1||scale>8)return NULL;
    pthread_mutex_lock(&mutex);
    if(!cache[scale]){
        uint8_t *samples=malloc((size_t)ClockWidth*ClockHeight*scale*scale*4);
        if(samples&&clock_geometry(scale,samples))cache[scale]=samples;
        else free(samples);
    }
    const uint8_t *result=cache[scale];
    pthread_mutex_unlock(&mutex);
    return result;
}

typedef struct {
    int width,height;
    const uint8_t *background;
} ClockLayer;

/* Half-point placement expands the logical allocation to its enclosing
 * device bounds. Weight each axis independently, starting with the rows.
 * The nearest tap rounds its contribution up and the other truncates.
 * Halfway between two samples the lower coordinate takes precedence. */
static uint8_t optical_mix(unsigned first,unsigned second,unsigned phase,bool firstNear)
{
    static const unsigned weights[]={0,1,2,4,8,12,14,15,16};
    unsigned w=weights[phase];
    if(!w)return first;
    if(w==16)return second;
    unsigned low=first*(16-w),high=second*w;
    return (uint8_t)(((low+(firstNear?16-w:0))>>4)+((high+(firstNear?0:w))>>4));
}

static void interpolated_optical_pixel(const uint8_t *samples,int width,int height,
                                     int targetWidth,int targetHeight,int x,int y,uint8_t pixel[4])
{
    double sx=fmax(0.,fmin(width-1.,(x+.5)*width/targetWidth-.5));
    double sy=fmax(0.,fmin(height-1.,(y+.5)*height/targetHeight-.5));
    int ax=floor(sx),ay=floor(sy),bx=ax<width-1?ax+1:ax,by=ay<height-1?ay+1:ay;
    const uint8_t *a=samples+4*((size_t)ay*width+ax),*b=samples+4*((size_t)ay*width+bx);
    const uint8_t *c=samples+4*((size_t)by*width+ax),*d=samples+4*((size_t)by*width+bx);
    double fx=sx-ax,fy=sy-ay;
    unsigned px=(unsigned)lround(fx*8),py=(unsigned)lround(fy*8);
    for(int ch=0;ch<4;ch++){
        unsigned left=optical_mix(a[ch],c[ch],py,fy<=.5);
        unsigned right=optical_mix(b[ch],d[ch],py,fy<=.5);
        pixel[ch]=optical_mix(left,right,px,fx<=.5);
    }
}

static bool clock_face(void *opaque,int scale,uint8_t *rgb)
{
    const ClockLayer *ctx=opaque;
    int width=ctx->width*scale,height=ctx->height*scale;
    int sampleWidth=ClockWidth*scale,sampleHeight=ClockHeight*scale;
    const uint8_t *samples=clock_samples(scale);
    if(!samples)return false;
    bool stretch=width!=sampleWidth||height!=sampleHeight;
    for(int y=0;y<height;y++)for(int x=0;x<width;x++){
        uint8_t *out=rgb+3*((size_t)y*width+x),pixel[4];
        if(stretch)interpolated_optical_pixel(samples,sampleWidth,sampleHeight,width,height,x,y,pixel);
        else memcpy(pixel,samples+4*((size_t)y*width+x),4);
        /* Only the matte and the shadow see the panel's color. */
        if(pixel[3]==255){memcpy(out,pixel,3);continue;}
        const uint8_t *paper=ctx->background+3*((size_t)(y/scale)*ctx->width+x/scale);
        for(int channel=0;channel<3;channel++)
            out[channel]=pixel[channel]+(paper[channel]*(255-pixel[3]))/255;
    }
    return true;
}

/* The stationary dial is independent of the model date. Cache the exact
 * generated native layer for recent backdrops and display densities. Keys
 * include the entire backing, so patterned and changing backgrounds retain
 * their normal composition. The cache contains no supplied artwork. */
typedef struct {
    int width,height,p,q;
    uint64_t stamp;
    uint8_t *input,*output;
} ClockRender;

static bool matching_clock(const ClockRender *entry,const ClockLayer *layer,int p,int q,size_t bytes)
{
    return entry->input&&entry->width==layer->width&&entry->height==layer->height&&
        entry->p==p&&entry->q==q&&!memcmp(entry->input,layer->background,bytes);
}

enum {clockCacheCount=8};
static pthread_mutex_t clockCacheLock=PTHREAD_MUTEX_INITIALIZER;
static ClockRender clockCache[clockCacheCount];
static uint64_t clockSequence;

/* Theme attachment can overlap the first conservation pass with AppKit
 * laying out the window. This is an advisory request. The renderer always
 * validates the actual backing, optical allocation and reduced density
 * before accepting a result. No application objects cross threads. */
typedef struct {
    int p,q;
    bool expandX,expandY;
    uint8_t brush[3];
} ClockRequest;

static pthread_mutex_t primeMutex=PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t primeComplete=PTHREAD_COND_INITIALIZER;
static ClockRequest priming,prepared;

static bool same_request(const ClockRequest *a,const ClockRequest *b)
{
    return a->p==b->p&&a->q==b->q&&a->expandX==b->expandX&&a->expandY==b->expandY&&
        !memcmp(a->brush,b->brush,sizeof(a->brush));
}

static bool clock_render_cached(const ClockLayer *layer,int p,int q,uint8_t *pixels)
{
    const size_t inputBytes=(size_t)layer->width*layer->height*3;
    const size_t outputBytes=(size_t)((layer->width*p+q-1)/q)*((layer->height*p+q-1)/q)*3;
    bool found=false;
    pthread_mutex_lock(&clockCacheLock);
    for(unsigned i=0;i<clockCacheCount;i++){
        ClockRender *entry=clockCache+i;
        if(!matching_clock(entry,layer,p,q,inputBytes))continue;
        if(pixels)memcpy(pixels,entry->output,outputBytes);
        entry->stamp=++clockSequence;found=true;
        break;
    }
    pthread_mutex_unlock(&clockCacheLock);
    return found;
}

static bool raster_clock_layer(bool expandX,bool expandY,int p,int q,
                               const uint8_t *background,uint8_t *rgb,bool preparing);

static void *prime_clock(void *snapshot)
{
    ClockRequest request=*(ClockRequest *)snapshot;
    int width=ClockWidth+request.expandX,height=ClockHeight+request.expandY;
    int w=(width*request.p+request.q-1)/request.q;
    int h=(height*request.p+request.q-1)/request.q;
    size_t count=(size_t)width*height;
    uint8_t *backing=malloc(count*3),*rgb=malloc((size_t)w*h*3);
    bool complete=false;
    if(backing&&rgb){
        for(size_t i=0;i<count;i++)memcpy(backing+3*i,request.brush,3);
        complete=raster_clock_layer(request.expandX,request.expandY,request.p,request.q,backing,rgb,true);
    }
    free(rgb);free(backing);
    pthread_mutex_lock(&primeMutex);
    if(complete)prepared=request;
    priming=(ClockRequest){0};
    pthread_cond_broadcast(&primeComplete);
    pthread_mutex_unlock(&primeMutex);
    return NULL;
}

void NXTTigerPrepareDatePickerClock(bool expandX,bool expandY,int p,int q,const uint8_t brush[3])
{
    if(!brush||q<1||p<q||p>8||p>2*q)return;
    NXTTigerReduceScale(&p,&q);
    const ClockRequest request={p,q,expandX,expandY,{brush[0],brush[1],brush[2]}};
    /* A large group of control views can be attached in one operation.
       Coalesce their work into at most one background render. */
    pthread_mutex_lock(&primeMutex);
    if(!priming.p&&!same_request(&prepared,&request)){
        priming=request;
        pthread_t thread;
        if(pthread_create(&thread,NULL,prime_clock,&priming)==0)pthread_detach(thread);
        else priming=(ClockRequest){0};
    }
    pthread_mutex_unlock(&primeMutex);
}

static void await_matching_clock(const ClockLayer *ctx,bool expandX,bool expandY,int p,int q)
{
    const uint8_t *ink=ctx->background;
    ClockRequest draw={p,q,expandX,expandY,{ink[0],ink[1],ink[2]}};
    pthread_mutex_lock(&primeMutex);
    if(same_request(&draw,&priming)){
        size_t count=(size_t)ctx->width*ctx->height;
        for(size_t i=1;i<count;i++)if(memcmp(ink+3*i,draw.brush,3)){
            pthread_mutex_unlock(&primeMutex);
            return;
        }
        while(same_request(&draw,&priming))pthread_cond_wait(&primeComplete,&primeMutex);
    }
    pthread_mutex_unlock(&primeMutex);
}


static bool raster_clock_layer(bool expandX,bool expandY,int p,int q,
    const uint8_t *background,uint8_t *rgb,bool preparing)
{
    ClockLayer ctx={ClockWidth+expandX,ClockHeight+expandY,background};
    if(!background||!rgb||q<1||p<q)return false;
    NXTTigerReduceScale(&p,&q);
    if(p>8)return false;
    if(p>2*q)return NXTTigerRasterLayerWithGrid(ctx.width,ctx.height,3,p,q,4,clock_face,&ctx,rgb);
    size_t inputBytes=(size_t)ctx.width*ctx.height*3;
    size_t outputBytes=(size_t)((ctx.width*p+q-1)/q)*((ctx.height*p+q-1)/q)*3;
    if(!preparing)await_matching_clock(&ctx,expandX,expandY,p,q);
    if(clock_render_cached(&ctx,p,q,rgb))return true;
    uint8_t *key=malloc(inputBytes),*render=malloc(outputBytes);
    if(!key||!render){
        free(key);free(render);
        return NXTTigerRasterLayerWithGrid(ctx.width,ctx.height,3,p,q,4,clock_face,&ctx,rgb);
    }
    memcpy(key,background,inputBytes);
    ClockLayer frozen={ctx.width,ctx.height,key};
    if(!NXTTigerRasterLayerWithGrid(ctx.width,ctx.height,3,p,q,4,clock_face,&frozen,render)){
        free(key);free(render);return false;
    }
    memcpy(rgb,render,outputBytes);
    pthread_mutex_lock(&clockCacheLock);
    int oldest=0;
    for(int index=0;index<clockCacheCount;index++){
        ClockRender *entry=clockCache+index;
        if(matching_clock(entry,&frozen,p,q,inputBytes)){oldest=index;break;}
        if(entry->stamp<clockCache[oldest].stamp)oldest=index;
    }
    ClockRender *entry=clockCache+oldest;
    free(entry->input);free(entry->output);
    *entry=(ClockRender){ctx.width,ctx.height,p,q,++clockSequence,key,render};
    pthread_mutex_unlock(&clockCacheLock);
    return true;
}

bool NXTTigerRasterDatePickerClockFaceInRect(bool expandX,bool expandY,int p,int q,
    const uint8_t *background,uint8_t *rgb)
{
    return raster_clock_layer(expandX,expandY,p,q,background,rgb,false);
}

bool NXTTigerRasterDatePickerClockFace(int p,int q,const uint8_t *background,uint8_t *rgb)
{
    return NXTTigerRasterDatePickerClockFaceInRect(false,false,p,q,background,rgb);
}

/* At fractional logical image origins the original backing allocation
 * covers the enclosing logical pixel rectangle. A small generated cap can
 * be sampled across that allocation without replacing the other device
 * pixels beneath it, including the moving clock hands. */
typedef struct {
    const NXTTigerCapProfile *profile;
    int width,height;
} MarkLayer;

static bool stretched_mark(void *opaque,int scale,uint8_t *output)
{
    const MarkLayer *ctx=opaque;
    int sw=ctx->profile->width*scale,sh=ctx->profile->height*scale;
    int w=ctx->width*scale,h=ctx->height*scale;
    uint8_t *samples=malloc((size_t)sw*sh*4);
    if(!samples)return false;
    bool ok=NXTTigerPaintCapRaw(ctx->profile,ctx->profile->width,scale,samples);
    if(ok)for(int y=0;y<h;y++)for(int x=0;x<w;x++)
        interpolated_optical_pixel(samples,sw,sh,w,h,x,y,output+4*((size_t)y*w+x));
    free(samples);return ok;
}

bool NXTTigerRasterDatePickerMarkOverDevice(int mark,bool expandX,bool expandY,int p,int q,
    const uint8_t *deviceBackground,uint8_t *rgb)
{
    const NXTTigerCapProfile *profile=mark_profile(mark);
    if(!profile||!deviceBackground||!rgb||q<1||p<q)return false;
    NXTTigerReduceScale(&p,&q);if(p>8)return false;
    MarkLayer ctx={profile,profile->width+expandX,profile->height+expandY};
    int w=(ctx.width*p+q-1)/q,h=(ctx.height*p+q-1)/q;
    size_t area=(size_t)w*h;
    uint8_t *rgba=malloc(area*4);if(!rgba)return false;
    bool ok=NXTTigerRasterLayer(ctx.width,ctx.height,4,p,q,stretched_mark,&ctx,rgba);
    if(ok)for(size_t i=0;i<area;i++)for(int c=0;c<3;c++)
        rgb[3*i+c]=rgba[4*i+c]+deviceBackground[3*i+c]*(255-rgba[4*i+3])/255;
    free(rgba);return ok;
}

/* Analytic area of a rotated, square-cut stroke over sample apertures.
 * Integration is over the independent control geometry at output density. */
typedef struct { double x,y; } DialPoint;

/* Integrate the directed edge over the pixel box. Horizontal and vertical
 * walks start at the same upper endpoint. Their finite slope precision
 * must agree across adjacent rows even at a nearly horizontal angle. */
typedef struct {
    double x0,x1,y0,y1,high;
    double anchorX,anchorY,delta;
    int direction;
} HandEdge;

static inline double dial_fraction(double distance)
{
    return trunc(distance*4096.)/4096.;
}

static bool hand_edge(DialPoint a,DialPoint b,int row,HandEdge *edge)
{
    a.x=round(a.x*4096.)/4096.;a.y=round(a.y*4096.)/4096.;
    b.x=round(b.x*4096.)/4096.;b.y=round(b.y*4096.)/4096.;
    int orientation=a.y<b.y?1:-1;
    if(orientation>0){DialPoint swap=a;a=b;b=swap;}
    double low=fmax(row,b.y),high=fmin(row+1.,a.y);
    if(low>=high)return false;
    double dx=b.x-a.x,dy=b.y-a.y;
    double xStep=dial_fraction(dx/dy);
    double x0=dial_fraction(a.x+xStep*(high-a.y));
    double x1=dial_fraction(a.x+xStep*(low-a.y));
    if(x1<x0)*edge=(HandEdge){x1,x0,low,high,high,a.x,a.y,dx?dial_fraction(dy/dx):0.,orientation};
    else *edge=(HandEdge){x0,x1,high,low,high,a.x,a.y,dx?dial_fraction(dy/dx):0.,orientation};
    return true;
}

static double hand_area(const HandEdge *edge,int x)
{
    double height=fabs(edge->y1-edge->y0);
    if(edge->x0>=x+1)return edge->direction*floor(height*8192.)/8192.;
    if(edge->x1<=x)return 0.;
    double left=fmax(x,edge->x0),right=fmin(x+1.,edge->x1);
    double start=left==edge->x0?edge->y0:
        edge->anchorY+dial_fraction((left-edge->anchorX)*edge->delta);
    double end=right==edge->x1?edge->y1:
        edge->anchorY+dial_fraction((right-edge->anchorX)*edge->delta);
    double top=edge->delta>0.?edge->high:edge->high-height;
    double swept=(left-x)*height+(top-start+top-end)*.5*copysign(right-left,edge->delta);
    return edge->direction*trunc(8192.*swept)/8192.;
}

static inline void paint_hand_ink(uint8_t *dst,const uint8_t ink[3],unsigned coverage)
{
    for(int channel=0;channel<3;channel++)
        dst[channel]=(ink[channel]*coverage+dst[channel]*(255-coverage))/255;
}

/* The cast has its own opacity. Resolve the fraction of the original
 * surface visible through a masked translucent layer before applying the
 * geometric aperture. A direct opaque mix is the single-stage case. */
static inline void tint_hand(uint8_t *dst,const uint8_t rgb[3],unsigned opacity,unsigned coverage)
{
    if(opacity==255){
        paint_hand_ink(dst,rgb,coverage);
        return;
    }
    unsigned outside=255-coverage;
    unsigned clear=255-opacity+opacity*outside/255;
    for(unsigned channel=0;channel<3;channel++){
        unsigned premultiplied=rgb[channel]*opacity/255;
        dst[channel]=premultiplied-premultiplied*outside/255+dst[channel]*clear/255;
    }
}

/* Subpixel position of the pivot, measured from a pixel boundary
 * (zero) to the center of the pixel (one). */
static double pivot_phase(double x)
{
    return 2.*fabs(x-round(x));
}

/* The hour and minute hands share a blue metal boss under the glass
 * pivot. Integrate an inscribed circular contour at backing resolution. */
static void dial_boss(uint8_t *pixels,int width,int height,double cx,double cy,double scale,
                      const uint8_t ink[3])
{
    const int steps=(int)ceil(64*scale);
    double radius=2.464*scale+.005*pivot_phase(cx);
    int first=(int)fmax(0.,floor(cx-radius)),last=(int)fmin(width,ceil(cx+radius));
    int top=(int)fmax(0.,floor(cy-radius)),bottom=(int)fmin(height,ceil(cy+radius));
    DialPoint loop[steps];
    for(int i=0;i<steps;i++){
        double theta=2*pi*i/steps;
        loop[i]=(DialPoint){cx+radius*cos(theta),cy+radius*sin(theta)};
    }
    for(int py=top;py<bottom;py++){
        HandEdge lines[steps];int n=0;
        for(int i=0;i<steps;i++)if(hand_edge(loop[i],loop[(i+1)%steps],py,&lines[n]))n++;
        for(int px=first;px<last;px++){
            double integrated=0.;
            for(int i=0;i<n;i++)integrated+=hand_area(lines+i,px);
            unsigned mix=(unsigned)fmin(255.,floor(256.*fabs(integrated)+1.e-8));
            paint_hand_ink(pixels+3*((size_t)py*width+px),ink,mix);
        }
    }
}

/* A one-device-pixel pen is integrated by cross sections of its projected
 * strip. A row crossing an edge cuts a triangle or a trapezoid. The fixed
 * phase advances from a single end of the segment, so adjacent tiles
 * agree when the strip is longer than a scan line. */
static int needle_side(int64_t outer,int64_t inner,double slope,bool right)
{
    int rim=(outer>>4)&255,base=(inner>>4)&255;
    if((outer>>12)==(inner>>12)){
        int mean=(rim+base)/2;
        return right?mean:255-mean;
    }
    int wedge=right?rim:255-rim;
    return (int)floor(wedge*wedge*slope/512.);
}

static void dial_needle(uint8_t *pixels,int width,int height,DialPoint a,DialPoint b,
                        const uint8_t ink[3],unsigned opacity)
{
    bool vertical=fabs(b.y-a.y)>=fabs(b.x-a.x);
    double u0=vertical?a.x:a.y,u1=vertical?b.x:b.y;
    double v0=vertical?height-a.y:a.x,v1=vertical?height-b.y:b.x;
    int count=vertical?height:width,across=vertical?width:height;
    if(v0>v1){
        double temp=u0;u0=u1;u1=temp;
        temp=v0;v0=v1;v1=temp;
    }
    if(v1<=v0||v1<=0||v0>=count)return;
    enum {step=4096};
    double tilt=(u1-u0)/(v1-v0);
    double reciprocal=tilt?round(step/fabs(tilt))/step:0.;
    int radius=(int)round(.5*step*hypot(1.,tilt)),dose=radius/8;
    int drift=(int)round(step*tilt);
    int lower=(int)fmax(0.,floor(fmin(u0,u1)-.5));
    int upper=(int)fmin(across,ceil(fmax(u0,u1)+.5));
    int64_t from=llround(v0*step),to=llround(v1*step);
    int start=(int)fmax(0.,floor((double)from/step));
    int stop=(int)fmin(count,ceil((double)to/step));
    int64_t middle=llround(u0*step)+(int64_t)floor(((double)start*step-from)*drift/step);
    for(int j=start;j<stop;j++,middle+=drift){
        int64_t lo=middle-radius+(drift<0?drift:0);
        int64_t hi=middle+radius+(drift>0?drift:0);
        int first=(int)floor((double)lo/step),last=(int)ceil((double)hi/step)-1;
        /* The projected pen is at most sqrt(2) device points wide and
         * moves at most one point across this row. */
        int alpha[4]={dose,0,0,0};
        if(last>first){
            int l=needle_side(lo,hi-2*radius,reciprocal,false);
            int r=needle_side(hi,lo+2*radius,reciprocal,true);
            alpha[0]=l;
            if(last-first==1)alpha[1]=dose-l;
            else if(last-first==2){alpha[1]=dose-l-r;alpha[2]=r;}
            else{
                int far=((hi>>4&255)+((lo+2*radius)>>4&255)+255)/2;
                alpha[1]=dose-l-far;alpha[2]=far-r;alpha[3]=r;
            }
        }
        int extent=(int)(fmin(to,(double)(j+1)*step)-fmax(from,(double)j*step));
        for(int i=first;i<=last;i++){
            if(i<lower||i>=upper)continue;
            int energy=(int)fmax(0.,fmin(255.,alpha[i-first]))*(extent/16)/256;
            int px=vertical?i:j,py=vertical?height-j-1:i;
            tint_hand(pixels+3*((size_t)py*width+px),ink,opacity,energy);
        }
    }
}

static double pen_load(const double (*edge)[3],int terms,double station,double x,double y)
{
    double load=0.;
    for(int i=terms-1;i>=0;i--)
        load=load*station+edge[i][0]+x*edge[i][1]+y*edge[i][2];
    return load;
}

/* Directed flat pen. Intersect a sample aperture with a side of the
 * moving pen in the pen's coordinate system, and integrate the narrow
 * bevel carried on that side. The constant and two directional terms
 * describe one rounded edge under the same illumination at any bearing.
 * The exposure is in area units (1/256 of a backing pixel per unit of
 * contact), independent of time, date, foreground and background. */
static double stroke_bevel(const DialPoint *corners,int x,int y,double alongX,double alongY,double phase)
{
    double exposure=0.;
    for(int face=0;face<4;face++){
        DialPoint a=corners[face],b=corners[(face+1)%4];
        double dx=b.x-a.x,dy=b.y-a.y;
        if(fmin(a.x,b.x)>=x+1||fmax(a.x,b.x)<=x||
           fmin(a.y,b.y)>=y+1||fmax(a.y,b.y)<=y)continue;
        double u0=dx?(x-a.x)/dx:0.,u1=dx?(x+1.-a.x)/dx:1.;
        double v0=dy?(y-a.y)/dy:0.,v1=dy?(y+1.-a.y)/dy:1.;
        double start=fmax(0.,fmax(fmin(u0,u1),fmin(v0,v1)));
        double end=fmin(1.,fmin(fmax(u0,u1),fmax(v0,v1)));
        if(start>=end)continue;
        double station=end+start-1.,load=0.,offset=0.;
        if(face&1){
            const double *tip=clock_nib_ends[face/2];
            load=tip[0]+station*(tip[1]+station*tip[2]);
            tip=clock_nib_offset_ends[face/2];
            offset=tip[0]+station*(tip[1]+station*tip[2]);
        }else{
            load=pen_load(clock_nib_edges+5*(face/2),5,station,alongX,alongY);
            offset=pen_load(clock_nib_offset_edges+3*(face/2),3,station,alongX,alongY);
        }
        exposure+=(end-start)*hypot(dx,dy)*(load+phase*(offset-load));
    }
    return exposure;
}


static void clock_stroke(uint8_t *surface,int width,int height,double scale,
                         double cx,double cy,double angle,double first,double last,double gauge,
                         const uint8_t ink[3],unsigned opacity)
{
    double sinA=sin(angle),cosA=cos(angle),across=gauge*.5;
    /* Integral and half-point pivots sample the two sides of a pen
     * differently. Interpolate the edge response at the device phase. */
    double phase=pivot_phase(cx);
    double bearing=copysign(1.,last-first);
    first*=scale;last*=scale;across*=scale;
    double tx=across*cosA,ty=across*sinA;
    DialPoint a={cx+first*sinA,cy-first*cosA},b={cx+last*sinA,cy-last*cosA};
    if(2*across==1.){
        dial_needle(surface,width,height,a,b,ink,opacity);
        return;
    }
    DialPoint vertices[]={{a.x-tx,a.y-ty},{b.x-tx,b.y-ty},{b.x+tx,b.y+ty},{a.x+tx,a.y+ty}};
    int top=(int)fmax(0.,floor(fmin(a.y,b.y)-fabs(ty)));
    int bottom=(int)fmin(height,ceil(fmax(a.y,b.y)+fabs(ty)));
    for(int py=top;py<bottom;py++){
        HandEdge edges[4];
        int count=0;
        double left=width,right=0.;
        for(int k=0;k<4;k++){
            HandEdge *edge=edges+count;
            if(!hand_edge(vertices[k],vertices[(k+1)%4],py,edge))continue;
            left=fmin(left,edge->x0);right=fmax(right,edge->x1);
            count++;
        }
        int firstX=(int)fmax(0.,floor(left)),limit=(int)fmin(width,ceil(right));
        for(int px=firstX;px<limit;px++){
            double area=0.;
            for(int edge=0;edge<count;edge++)area+=hand_area(edges+edge,px);
            double exposure=256.*fabs(area);
            if(exposure>0.&&exposure<255.)
                exposure+=stroke_bevel(vertices,px,py,bearing*sinA,-bearing*cosA,phase);
            unsigned coverage=(unsigned)fmin(255.,floor(fmax(0.,exposure)+1.e-8));
            tint_hand(surface+3*((size_t)py*width+px),ink,opacity,coverage);
        }
    }
}

bool NXTTigerRasterDatePickerHands(double hour,double minute,double second,bool showSeconds,
                   double scale,double x,double y,int width,int height,uint8_t *pixels)
{
    if(!pixels||!isfinite(scale)||!isfinite(x)||!isfinite(y)||!isfinite(hour)||!isfinite(minute)||
       (showSeconds&&!isfinite(second))||scale<1.||scale>8.||width<1||height<1||width>INT_MAX/4||height>INT_MAX/4||
       x<0||x>width||y<0||y>height||(size_t)width>SIZE_MAX/(size_t)height/3)return false;
    const uint8_t mainInk[]={74,100,154},secondInk[]={255,175,34},shade[]={128,128,128};
    clock_stroke(pixels,width,height,scale,x,y,hour,-5.5,28.65151596,3,mainInk,255);
    clock_stroke(pixels,width,height,scale,x,y,minute,-5.5,48.30303192,2,mainInk,255);
    dial_boss(pixels,width,height,x,y,scale,mainInk);
    if(!showSeconds)return true;
    for(int stage=0;stage<2;stage++){
        const uint8_t *ink=stage?secondInk:shade;
        double py=y+(stage?0:1.5*scale);
        unsigned opacity=stage?255:128;
        clock_stroke(pixels,width,height,scale,x,py,second,-5.5,50.30303192,1,ink,opacity);
        clock_stroke(pixels,width,height,scale,x,py,second,-5.5,-10.5,3,ink,opacity);
    }
    return true;
}
