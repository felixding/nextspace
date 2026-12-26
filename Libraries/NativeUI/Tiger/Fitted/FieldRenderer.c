#include "FieldRenderer.h"
#include "CapComposition.h"
#include "field_cap_parameters.h"

bool NXTTigerRasterField(int width,bool enabled,bool editable,bool focused,int caretX,
                         int p,int q,const uint8_t *background,uint8_t *rgb)
{
    if(width<12||width>4090)return false;
    const NXTTigerCapProfile *profile=enabled&&editable?
        (focused?&field_focus:&field_normal):&field_dim;
    NXTTigerCapPlacement layers[]={{profile,0,0,width+6,NULL,0},{&field_caret,caretX,6,1,NULL,0}};
    return NXTTigerRasterCapLayers(layers,caretX>=0?2:1,width+6,28,p,q,background,rgb);
}

#include "secure_field_cap_parameters.h"
#include "search_cap_parameters.h"
#include <math.h>
#include "hidpi/LayerRaster.h"
#include <stdlib.h>
#include <string.h>

/* The regular secure field uses the ordinary square-field bezel and the
 * 13-point stock echo advance. The native editor uses this same metric. */
enum { FieldMargin=3, FieldOriginalHeight=28, FieldEndRows=7,
       SecureAdvanceNumerator=3731, SecureAdvanceDenominator=512 };

double NXTTigerSecureBulletAdvance(void)
{
    return (double)SecureAdvanceNumerator / SecureAdvanceDenominator;
}

typedef struct {
    const NXTTigerCapProfile *bezel;
    int width,height,caretX,count,scroll,capsX;
    bool enabled,active,selected,echo;
    const uint8_t *background;
    int points,edge,alignment,ink,fill;
    bool focused,graphite;
} FieldComposition;

static const NXTTigerCapProfile *bezel_for(bool enabled,bool editable,bool focused,bool graphite)
{
    if(!enabled||!editable)return &field_dim;
    if(!focused)return &field_normal;
    return graphite?&secure_field_graphite:&field_focus;
}

static int minimum(int a,int b){return a<b?a:b;}
static int maximum(int a,int b){return a>b?a:b;}

static void fill_rect(uint8_t *rgb,int width,int scale,int x,int y,int w,int h,
                      const uint8_t color[3])
{
    for(int row=y*scale;row<(y+h)*scale;row++)
        for(int column=x*scale;column<(x+w)*scale;column++)
            memcpy(rgb+3*((size_t)row*width+column),color,3);
}

static void paint_symbol(uint8_t *rgb,int width,int scale,const uint8_t *glyph,
                         int logicalWidth,int logicalHeight,int x,int y,
                         int clipLeft,int clipRight,int clipBottom,int ink)
{
    int glyphWidth=logicalWidth*scale,glyphHeight=logicalHeight*scale;
    int first=maximum(0,(clipLeft-x)*scale),last=minimum(glyphWidth,(clipRight-x)*scale);
    int height=minimum(glyphHeight,(clipBottom-y)*scale);
    if(first>=last||height<=0)return;
    for(int row=0;row<height;row++)for(int col=first;col<last;col++){
        const uint8_t *source=glyph+4*((size_t)row*glyphWidth+col);
        uint8_t *dest=rgb+3*((size_t)(y*scale+row)*width+x*scale+col);
        for(int c=0;c<3;c++){
            int tone=(ink>>(16-8*c))&255;
            dest[c]=source[c]+(tone*source[3]+dest[c]*(255-source[3]))/255;
        }
    }
}

/* Echoes are positioned in the same logical units used by the layout manager.
 * All strikes come from the common optical fitter, with no font dependency. */
typedef struct {
    int width, height, dx, dy, phases, baseline, lineHeight;
    const NXTTigerCapProfile *profile[4];
} EchoMetrics;

static const EchoMetrics regularEcho = {6,5,1,6,3,14,17,
    {&secure_field_bullet_normal_0,&secure_field_bullet_normal_1,&secure_field_bullet_normal_2}};
static const EchoMetrics dimEcho = {6,5,1,6,3,14,17,
    {&secure_field_bullet_dim_0,&secure_field_bullet_dim_1,&secure_field_bullet_dim_2}};
static const EchoMetrics smallEcho = {6,5,1,6,4,11,14,
    {&secure_field_bullet_11_0,&secure_field_bullet_11_1,&secure_field_bullet_11_2,&secure_field_bullet_11_3}};
static const EchoMetrics miniEcho = {5,4,0,5,4,9,11,
    {&secure_field_bullet_9_0,&secure_field_bullet_9_1,&secure_field_bullet_9_2,&secure_field_bullet_9_3}};
static const EchoMetrics largeEcho = {8,7,1,8,2,17,21,
    {&secure_field_bullet_17_0,&secure_field_bullet_17_1}};

static const EchoMetrics *echo_metrics(int size,bool enabled)
{
    switch(size){
        case 9: return &miniEcho;
        case 11:return &smallEcho;
        case 17:return &largeEcho;
        default:return enabled?&regularEcho:&dimEcho;
    }
}

static void fill_paper(uint8_t *rgb,int width,int scale,int inset,int y,
                       int w,int height,int color)
{
    if(w<=0||height<=0||color<0)return;
    const uint8_t ink[3]={color>>16,color>>8,color};
    fill_rect(rgb,width,scale,inset,y,w,height,ink);
}

// Both rounded text cell types use the same optical ends and graphite ring.
static bool rounded_face(const FieldComposition *field,int scale,uint8_t *rgb)
{
    int w=field->width,h=field->height,faceWidth=w+6,faceHeight=h+6;
    int deviceWidth=faceWidth*scale;
    bool regular=field->points==13;
    int originalHeight=regular?22:19;
    int top=(int)floor((h-originalHeight)/2.);
    const NXTTigerCapProfile *profile=regular?&search_bezel_regular_normal:&search_bezel_small_normal;
    const NXTTigerCapProfile *focus=regular?
        (field->graphite?&search_focus_regular_graphite:&search_focus_regular_aqua):
        (field->graphite?&search_focus_small_graphite:&search_focus_small_aqua);
    // In a mini frame, the underlying small rounded bezel overhangs the
    // editing bounds. Clip its outline before the blur, leaving both ends.
    if(!regular&&h==16)
        focus=field->graphite?&secure_field_round_mini_graphite:&secure_field_round_mini_aqua;
    size_t rowSize=(size_t)(w+8)*scale*4;
    uint8_t *layer=malloc((originalHeight+8)*scale*rowSize);
    if(!layer)return false;
    bool valid=NXTTigerPaintCapRaw(profile,w,scale,layer);
    if(valid){
        for(int row=0;row<faceHeight*scale;row++)for(int col=0;col<deviceWidth;col++){
            int x=col/scale,y=row/scale;
            uint8_t *dest=rgb+3*((size_t)row*deviceWidth+col);
            const uint8_t *paper=field->background+3*((size_t)y*faceWidth+x);
            int src=row-(FieldMargin+top)*scale;
            if(x<3||x>=w+3||y<3||y>=h+3||src<0||src>=originalHeight*scale)
                memcpy(dest,paper,3);
            else{
                const uint8_t *cap=layer+4*((size_t)src*w*scale+col-3*scale);
                for(int c=0;c<3;c++)dest[c]=cap[c]+paper[c]*(255-cap[3])/255;
            }
        }
        int dx=regular?10:9,dy=regular?2:3;
        fill_paper(rgb,deviceWidth,scale,FieldMargin+dx,FieldMargin+dy,w-2*dx,h-dy-2,0xffffff);
    }
    if(valid&&field->focused){
        valid=NXTTigerPaintCapRaw(focus,w+8,scale,layer);
        if(valid)for(int y=0;y<faceHeight*scale;y++){
            int row=y+(1-top)*scale;
            if(row<0||row>=(originalHeight+8)*scale)continue;
            for(int x=0;x<deviceWidth;x++){
                uint8_t *dest=rgb+3*((size_t)y*deviceWidth+x);
                const uint8_t *src=layer+row*rowSize+(x+scale)*4;
                for(int c=0;c<3;c++)dest[c]=src[c]+dest[c]*(255-src[3])/255;
            }
        }
    }
    free(layer);
    return valid;
}

static bool field_face(const FieldComposition *field,int scale,uint8_t *rgb)
{
    int w=field->width,h=field->height;
    int width=(w+2*FieldMargin)*scale,height=(h+2*FieldMargin)*scale;
    if(field->edge==NXTFieldRounded)return rounded_face(field,scale,rgb);
    if(field->edge!=NXTFieldSquare){
        for(int y=0;y<height;y++)for(int x=0;x<width;x++)
            memcpy(rgb+3*((size_t)y*width+x),field->background+3*((size_t)(y/scale)*(width/scale)+x/scale),3);
        if(field->edge==NXTFieldLine)fill_paper(rgb,width,scale,3,3,w,h,0);
        if(field->edge!=NXTFieldTransparent){
            int inset=field->edge==NXTFieldLine;
            fill_paper(rgb,width,scale,3+inset,3+inset,w-2*inset,h-2*inset,0xffffff);
        }
        // The opaque, borderless appearance has no key-view outline.
        if(!field->focused||field->edge==NXTFieldPlain)return true;
    }
    uint8_t *face=malloc((size_t)width*FieldOriginalHeight*scale*4);
    if(!face)return false;
    const NXTTigerCapProfile *profile=field->bezel;
    if(field->edge==NXTFieldLine)profile=&secure_field_line_focus;
    if(field->edge==NXTFieldTransparent)profile=&secure_field_paper_focus;
    if(!NXTTigerPaintCapRaw(profile,width/scale,scale,face)){
        free(face);return false;
    }
    int fixedRows=FieldEndRows*scale,originalHeight=FieldOriginalHeight*scale;
    for(int row=0;row<height;row++){
        int sourceRow=row;
        if(height!=originalHeight){
            if(row>=height-fixedRows)sourceRow=row+originalHeight-height;
            else if(row>=fixedRows)sourceRow=13*scale+row%scale;
        }
        for(int x=0;x<width;x++){
            const uint8_t *source=face+4*((size_t)sourceRow*width+x);
            const uint8_t *paper=field->background+3*((size_t)(row/scale)*(width/scale)+x/scale);
            uint8_t *dest=rgb+3*((size_t)row*width+x);
            for(int c=0;c<3;c++)dest[c]=source[c]+paper[c]*(255-source[3])/255;
        }
    }
    free(face);
    if(field->edge==NXTFieldLine)fill_paper(rgb,width,scale,5,5,w-4,h-4,0xffffff);
    fill_paper(rgb,width,scale,5,5,w-4,h-4,field->fill);
    return true;
}

static bool compose_field(void *opaque,int scale,uint8_t *rgb)
{
    const FieldComposition *field=opaque;
    if(!field_face(field,scale,rgb))return false;
    int width=(field->width+2*FieldMargin)*scale;
    int inset=2,padding=2,dy=field->height==21||field->height<=16?2:3;
    switch(field->edge){
        case NXTFieldRounded:inset=field->points==13?10:9;dy=field->height==19?3:2;break;
        case NXTFieldLine:inset=1;dy=field->selected?2:1;break;
        case NXTFieldPlain:case NXTFieldTransparent:inset=0;dy=0;break;
    }
    const EchoMetrics *metrics=echo_metrics(field->points,field->enabled);
    int top=FieldMargin+dy;
    int bottom=minimum(top+metrics->lineHeight,FieldMargin+field->height-(inset?2:0));
    int left=FieldMargin+inset,right=FieldMargin+field->width-inset;
    int64_t step=field->points*287,advance=field->echo?step:0;
    int64_t length=(int64_t)maximum(field->count,0)*advance;
    // An active line border adds a single title inset in the native editor.
    int caretInset=field->edge==NXTFieldLine && field->selected;
    int64_t spare=(int64_t)(right-left-padding*2)*SecureAdvanceDenominator-length;
    int64_t start=((int64_t)left+padding+caretInset)*SecureAdvanceDenominator;
    // A scrollable GNUstep editor aligns its line in an unbounded text
    // container. For a line that fits, align in the actual cell viewport.
    if(spare>0)start+=spare*field->alignment/2;
    else start-=(int64_t)field->scroll*SecureAdvanceDenominator;
    if(field->selected&&length){
        int64_t end=(start+length+SecureAdvanceDenominator-1)/SecureAdvanceDenominator;
        int first=maximum(left,(int)(start/SecureAdvanceDenominator));
        int last=(int)(end<right?end:right);
        const uint8_t selection[3]={field->active?181:212,field->active?213:212,field->active?255:212};
        if(first<last)fill_rect(rgb,width,scale,first,top,last-first,bottom-top,selection);
    }
    if(field->echo&&field->count>0){
        size_t size=(size_t)metrics->width*metrics->height*scale*scale*4;
        uint8_t *glyphs=malloc(metrics->phases*size);
        if(!glyphs)return false;
        for(int phase=0;phase<metrics->phases;phase++){
            uint8_t *glyph=glyphs+phase*size;
            if(!NXTTigerPaintCapRaw(metrics->profile[phase],metrics->width,scale,glyph)){
                free(glyphs);return false;
            }
        }
        // Keep advances in rational units. Quantize each placement only once.
        int64_t skipped=((int64_t)left-8)*SecureAdvanceDenominator-start;
        int64_t i=skipped>0?skipped/step:0;
        for(;i<field->count;i++){
            int64_t position=start+i*advance;
            int64_t x=position/SecureAdvanceDenominator+metrics->dx;
            if(x>=right)break;
            int phase=(int)((position%SecureAdvanceDenominator)*metrics->phases/SecureAdvanceDenominator);
            if(phase<0)continue;
            int y=top+metrics->baseline-metrics->dy;
            paint_symbol(rgb,width,scale,glyphs+phase*size,metrics->width,metrics->height,
                         (int)x,y,left,right,bottom,field->ink);
        }
        free(glyphs);
    }
    int64_t caret=(start+length+SecureAdvanceDenominator/2)/SecureAdvanceDenominator;
    if(field->caretX>=0&&caret>=left&&caret<right){
        const uint8_t black[3]={0,0,0};
        fill_rect(rgb,width,scale,(int)caret,top,1,bottom-top,black);
    }
    if(field->active&&field->capsX>=0){
        uint8_t *badge=malloc((size_t)17*17*scale*scale*4);
        if(!badge)return false;
        bool painted=NXTTigerPaintCapRaw(&secure_field_caps_lock,17,scale,badge);
        if(painted)paint_symbol(rgb,width,scale,badge,17,17,field->capsX,top,left,right,bottom,0);
        free(badge);
        if(!painted)return false;
    }
    return true;
}

static bool raster_sized(FieldComposition *field,int p,int q,uint8_t *rgb)
{
    return field->width>=12&&field->width<=4090&&field->height>=14&&field->height<=64&&field->background&&rgb&&
        NXTTigerRasterLayer(field->width+2*FieldMargin,field->height+2*FieldMargin,3,p,q,compose_field,field,rgb);
}

bool NXTTigerRasterSecureField(int width,int height,bool enabled,bool editable,
    bool focused,bool graphite,bool active,bool selected,bool caret,int count,
    bool echo,int scroll,int capsX,int points,int edge,int alignment,int ink,int fill,
    int p,int q,const uint8_t *background,uint8_t *rgb)
{
    if(count<0||scroll<0||edge<NXTFieldSquare||edge>NXTFieldTransparent||alignment<0||alignment>2)return false;
    if(points!=9&&points!=11&&points!=13&&points!=17)return false;
    if(edge==NXTFieldRounded && (width<38||height<14||height>22))return false;
    FieldComposition field={bezel_for(enabled,editable,focused,graphite),width,height,
        caret?0:-1,count,scroll,capsX,enabled,active,selected,echo,background,
        points,edge,alignment,ink,fill,focused&&enabled&&editable,graphite};
    return raster_sized(&field,p,q,rgb);
}

bool NXTTigerRasterSizedField(int width,int height,bool enabled,bool editable,
    bool focused,bool graphite,int caretX,int p,int q,const uint8_t *background,uint8_t *rgb)
{
    FieldComposition field={bezel_for(enabled,editable,focused,graphite),width,height,
        caretX,0,0,-1,enabled,false,false,false,background,
        13,NXTFieldSquare,0,0,-1,false,false};
    return raster_sized(&field,p,q,rgb);
}
