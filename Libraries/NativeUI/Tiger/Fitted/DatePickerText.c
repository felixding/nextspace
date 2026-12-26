/* Dynamic date captions use independently fitted, licensed vector glyphs.
 * The date cell supplies the actual string and layout. */
#include "DatePickerRenderer.h"
#include "CaptionLayer.h"
#include "hidpi/LayerRaster.h"
#include "hidpi/ScaleRatio.h"
#include <math.h>
#include <pthread.h>
#include <stdlib.h>
#include <string.h>

#include "date_picker_glyphs_r13_layers.h"
#include "date_picker_glyphs_r11_layers.h"
#include "date_picker_glyphs_r9_layers.h"
#include "date_picker_glyphs_b11_layers.h"

typedef struct {
    unsigned code;
    double advance;
    size_t first;
} DateGlyphMetric;

typedef struct {
    int size;
    bool bold;
    unsigned phases;
    double space;
    const DateGlyphMetric *metrics;
    size_t metricCount;
    const NXTTigerCaptionModel *models;
} DateTextFace;

#include "date_picker_glyph_metrics.h"

static const DateTextFace *text_face(int size,bool bold)
{
    for(size_t i=0;i<sizeof(date_text_faces)/sizeof(*date_text_faces);i++)
        if(date_text_faces[i].size==size&&date_text_faces[i].bold==bold)
            return date_text_faces+i;
    return NULL;
}

static const DateGlyphMetric *glyph_metric(const DateTextFace *face,unsigned code)
{
    for(size_t i=0;i<face->metricCount;i++)
        if(face->metrics[i].code==code)return face->metrics+i;
    return NULL;
}

bool NXTTigerDatePickerTextAdvance(const char *text,int size,bool bold,double *width)
{
    const DateTextFace *face=text_face(size,bold);
    if(!face||!width||!text)return false;
    double total=0;
    for(const unsigned char *ch=(const unsigned char *)text;*ch;ch++){
        if(*ch==' '){total+=face->space;continue;}
        const DateGlyphMetric *metric=glyph_metric(face,*ch);
        if(!metric)return false;
        total+=metric->advance;
    }
    *width=total;
    return true;
}

typedef struct {
    const NXTTigerCaptionModel *model;
    double x,y;
} DateGlyphPlacement;

typedef struct {
    int width,height;
    DateGlyphPlacement placement;
} DateGlyphLayer;

static bool draw_glyph(void *opaque,int scale,uint8_t *mask)
{
    const DateGlyphLayer *ctx=opaque;
    int width=ctx->width*scale,height=ctx->height*scale;
    const DateGlyphPlacement *placement=&ctx->placement;
    const NXTTigerCaptionModel *model=placement->model;
    memset(mask,255,(size_t)width*height);
    return NXTTigerDrawCaptionMask(mask,width,height,scale,placement->x,placement->y,
        model->outline,model->segment_count,model->ends,model->glyph_count,model->gamma);
}

/* Keep phase, scale, and entire device allocation in the key. Reusing
 * geometry leaves glyph overlap and backdrop compositing in drawing order. */
static bool glyph_mask(DateGlyphLayer *layer,int p,int q,size_t area,uint8_t *mask)
{
    enum {slots=128,maxMask=8192};
    typedef struct {
        DateGlyphLayer layer;
        int p,q;
        uint64_t stamp;
        uint8_t mask[maxMask];
    } Raster;
    static pthread_mutex_t mutex=PTHREAD_MUTEX_INITIALIZER;
    static Raster cached[slots];
    static uint64_t stamp;
    if(area>maxMask)return NXTTigerRasterLayer(layer->width,layer->height,1,p,q,draw_glyph,layer,mask);
    pthread_mutex_lock(&mutex);
    for(int index=0;index<slots;index++){
        Raster *entry=cached+index;
        if(!entry->stamp||entry->p!=p||entry->q!=q||entry->layer.width!=layer->width||
           entry->layer.height!=layer->height||entry->layer.placement.model!=layer->placement.model||
           entry->layer.placement.x!=layer->placement.x||entry->layer.placement.y!=layer->placement.y)continue;
        memcpy(mask,entry->mask,area);entry->stamp=++stamp;
        pthread_mutex_unlock(&mutex);return true;
    }
    pthread_mutex_unlock(&mutex);
    if(!NXTTigerRasterLayer(layer->width,layer->height,1,p,q,draw_glyph,layer,mask))return false;
    pthread_mutex_lock(&mutex);
    int oldest=0;
    for(int index=1;index<slots;index++)if(cached[index].stamp<cached[oldest].stamp)oldest=index;
    Raster *entry=cached+oldest;
    entry->layer=*layer;entry->p=p;entry->q=q;entry->stamp=++stamp;
    memcpy(entry->mask,mask,area);
    pthread_mutex_unlock(&mutex);return true;
}

bool NXTTigerRasterDatePickerText(const char *text,int size,bool bold,
    double origin,double baseline,bool roundAdvance,int width,int height,
    const uint8_t ink[3],int p,int q,const uint8_t *background,uint8_t *rgb)
{
    const DateTextFace *face=text_face(size,bold);
    if(!text||!face||!ink||!background||!rgb||width<1||height<1||
       !isfinite(origin)||!isfinite(baseline))return false;
    size_t count=strlen(text);
    DateGlyphPlacement *placements=malloc((count?count:1)*sizeof(*placements));
    if(!placements)return false;
    float at=(float)origin;
    size_t used=0;
    for(const unsigned char *ch=(const unsigned char *)text;*ch;ch++){
        double advance;
        if(*ch==' ')advance=face->space;
        else{
            const DateGlyphMetric *metric=glyph_metric(face,*ch);
            if(!metric){free(placements);return false;}
            float left=floorf(at);
            unsigned phase=(unsigned)((at-left)*face->phases);
            if(phase>=face->phases){phase=0;left+=1;}
            placements[used++]=(DateGlyphPlacement){
                face->models+metric->first+phase,left-2,baseline-13};
            advance=metric->advance;
        }
        if(roundAdvance)advance=round(advance*face->phases)/face->phases;
        at=(float)(at+advance);
    }
    if(q<1||p<q){free(placements);return false;}
    NXTTigerReduceScale(&p,&q);if(p>8){free(placements);return false;}
    size_t area=(size_t)((width*p+q-1)/q)*((height*p+q-1)/q);
    uint8_t *mask=malloc(area);
    if(!mask){free(placements);return false;}
    if(rgb!=background)memcpy(rgb,background,area*3);
    bool ok=true;
    for(size_t glyph=0;glyph<used;glyph++){
        DateGlyphLayer layer={width,height,placements[glyph]};
        if(!glyph_mask(&layer,p,q,area,mask)){
            ok=false;break;
        }
        for(size_t i=0;i<area;i++){
            unsigned paper=mask[i];
            if(paper==255)continue;
            for(int ch=0;ch<3;ch++)
                rgb[3*i+ch]=(uint8_t)((paper*rgb[3*i+ch]+(255-paper)*ink[ch])/255);
        }
    }
    free(mask);free(placements);
    return ok;
}
