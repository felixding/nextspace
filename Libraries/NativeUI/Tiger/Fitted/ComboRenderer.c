#include "ComboRenderer.h"
#include "CapComposition.h"
#include "hidpi/LayerRaster.h"
#include <string.h>
#include "combo_cap_parameters.h"
#include <math.h>
#include <stdlib.h>

static const int button_widths[]={17,16,15};
static const int trailing[]={3,2,0};
static const int top[]={2,1,1};
static const int vertical[]={4,3,3};
static const int natural_height[]={26,22,18};
static const int arrow_height[]={23,19,15};
static const int unbordered_x[]={4,3,-3};
static const int unbordered_y[]={4,4,0};

bool NXTTigerComboLayout(int size,double width,double height,NXTTigerComboGeometry *geometry)
{
    if(!geometry||size<0||size>2||!isfinite(width)||!isfinite(height))return false;
    double split=width-button_widths[size]-trailing[size];
    *geometry=(NXTTigerComboGeometry){floor(split+.5),top[size],height-vertical[size],
                                    split,button_widths[size],top[size],arrow_height[size]};
    return true;
}

int NXTTigerComboNaturalHeight(int size)
{
    return size>=0&&size<=2?natural_height[size]:0;
}

typedef struct {
    const NXTTigerCapProfile *top,*middle,*bottom;
} VerticalCaps;

static const VerticalCaps fields[]={
    {&combo_field_normal_top,&combo_field_normal_middle,&combo_field_normal_bottom},
    {&combo_field_dim_top,&combo_field_dim_middle,&combo_field_dim_bottom}
};
static const VerticalCaps focus[]={
    {&combo_focus_blue_top,&combo_focus_blue_middle,&combo_focus_blue_bottom},
    {&combo_focus_graphite_top,&combo_focus_graphite_middle,&combo_focus_graphite_bottom}
};

typedef struct {
    const NXTTigerCapProfile *idle,*held,*disabled,*inactive,*inactive_held;
    const NXTTigerCapProfile *graphite,*graphite_held,*borderless,*borderless_disabled;
} Arrows;

static const Arrows arrows[]={
    {&combo_regular_idle,&combo_regular_held,&combo_regular_disabled,&combo_regular_inactive,&combo_regular_inactive_held,
     &combo_regular_graphite,&combo_regular_graphite_held,&combo_regular_borderless,&combo_regular_borderless_disabled},
    {&combo_small_idle,&combo_small_held,&combo_small_disabled,&combo_small_inactive,&combo_small_inactive_held,
     &combo_small_graphite,&combo_small_graphite_held,&combo_small_borderless,&combo_small_borderless_disabled},
    {&combo_mini_idle,&combo_mini_held,&combo_mini_disabled,&combo_mini_inactive,&combo_mini_inactive_held,
     &combo_mini_graphite,&combo_mini_graphite_held,&combo_mini_borderless,&combo_mini_borderless_disabled}
};

static void place_rect(NXTTigerCapPlacement *layers,size_t *count,const VerticalCaps *shape,
                       int x,int y,int width,int height)
{
    int first=shape->top->height,last=shape->bottom->height;
    layers[(*count)++]=(NXTTigerCapPlacement){.profile=shape->top,.x=x,.y=y,.width=width};
    for(int row=first;row<height-last;row++)
        layers[(*count)++]=(NXTTigerCapPlacement){.profile=shape->middle,.x=x,.y=y+row,.width=width};
    layers[(*count)++]=(NXTTigerCapPlacement){.profile=shape->bottom,.x=x,.y=y+height-last,.width=width};
}

/* An undersized native view clips its button image at the view edge, while
   its keyboard focus ring may still extend outside. Keep that clipping on
   the same integer optical grid used by the shared rational-scale raster. */
typedef struct {
    const NXTTigerCapPlacement *layers;
    size_t count,face_count,editor_index;
    int width,height;
    bool clip_face,cover_arrow;
    int text_width,text_height,field_y;
    const uint8_t *background;
} ClippedCombo;

static bool paint_clipped_combo(void *opaque,int scale,uint8_t *rgb)
{
    const ClippedCombo *combo=opaque;
    int w=combo->width*scale,h=combo->height*scale;
    for(int y=0;y<h;y++)for(int x=0;x<w;x++)
        memcpy(rgb+3*((size_t)y*w+x),combo->background+3*((size_t)(y/scale)*combo->width+x/scale),3);
    for(size_t index=0;index<=combo->count;index++){
        if(combo->cover_arrow&&index==combo->editor_index){
            /* The original mini borderless editor paints its white backing
               above the part of the button image that enters its frame. */
            for(int y=(combo->field_y+5)*scale;y<(combo->field_y+combo->text_height+1)*scale;y++)
                memset(rgb+3*((size_t)y*w+5*scale),255,3*(size_t)(combo->text_width-4)*scale);
        }
        if(index==combo->count)break;
        const NXTTigerCapPlacement *layer=combo->layers+index;
        int lw=layer->width*scale,lh=layer->profile->height*scale;
        uint8_t *face=malloc((size_t)lw*lh*4);
        if(!face)return false;
        bool ok=NXTTigerPaintCapRaw(layer->profile,layer->width,scale,face);
        int ox=layer->x*scale,oy=layer->y*scale;
        int inset=combo->clip_face&&index<combo->face_count?3*scale:0;
        if(ok)for(int y=0;y<lh;y++)for(int x=0;x<lw;x++){
            int dx=ox+x,dy=oy+y;
            if(dx<inset||dy<inset||dx>=w-inset||dy>=h-inset)continue;
            const uint8_t *src=face+4*((size_t)y*lw+x);
            uint8_t *dst=rgb+3*((size_t)dy*w+dx);
            for(int c=0;c<3;c++)dst[c]=src[c]+dst[c]*(255-src[3])/255;
        }
        free(face);if(!ok)return false;
    }
    return true;
}

bool NXTTigerRasterComboBox(int width,int height,int size,int tint,int focusTint,
    bool enabled,bool editable,bool held,bool bordered,bool active,bool focused,bool flipped,
    int caret_x,int caret_y,int caret_height,int p,int q,const uint8_t *background,uint8_t *rgb)
{
    NXTTigerComboGeometry geometry;
    if(!NXTTigerComboLayout(size,width,height,&geometry)||width>4090||height>4090||
       geometry.text_width<5||geometry.text_height<6||caret_height<0||caret_height>height)return false;
    int w=(int)geometry.text_width,h=(int)geometry.text_height;
    int field_y=flipped?top[size]:vertical[size]-top[size];
    if(focused&&h<5)return false;
    /* Top and lower caps are fixed. The interior uses the exact same
       optical row as the original rectangular field at every height. */
    size_t capacity=(size_t)3*height+12,count=0;
    NXTTigerCapPlacement *layers=calloc(capacity,sizeof(*layers));
    if(!layers)return false;
    place_rect(layers,&count,fields+(!enabled||!editable),3,field_y+3,w,h);
    const Arrows *materials=arrows+size;
    const NXTTigerCapProfile *arrow;
    if(!bordered)arrow=enabled?materials->borderless:materials->borderless_disabled;
    else if(!enabled)arrow=materials->disabled;
    else if(!active)arrow=held?materials->inactive_held:materials->inactive;
    else if(tint==6)arrow=held?materials->graphite_held:materials->graphite;
    else arrow=held?materials->held:materials->idle;
    int arrow_x=w+3+(bordered?0:unbordered_x[size]);
    int arrow_y=3+top[size]+(bordered?0:unbordered_y[size]);
    layers[count++]=(NXTTigerCapPlacement){.profile=arrow,.x=arrow_x,.y=arrow_y,.width=arrow->width};
    size_t face_count=count;
    bool clipped=arrow_x<3||arrow_y<3||arrow_x+arrow->width>width+3||arrow_y+arrow->height>height+3;
    if(focused){
        int ring_w=w+(bordered?button_widths[size]-(size!=0):0);
        place_rect(layers,&count,focus+(focusTint==6),0,field_y,ring_w+6,h+6);
    }
    size_t editor_index=count;
    bool cover_arrow=focused&&editable&&!bordered&&size==2;
    if(caret_x>=5&&caret_x<w+1&&caret_y>=0&&caret_y+caret_height<=height+6){
        for(int row=0;row<caret_height;row++)
            layers[count++]=(NXTTigerCapPlacement){.profile=&combo_caret,.x=caret_x,.y=caret_y+row,.width=1};
    }
    bool okay;
    if(clipped||cover_arrow){
        ClippedCombo context={layers,count,face_count,editor_index,width+6,height+6,clipped,cover_arrow,w,h,field_y,background};
        okay=NXTTigerRasterLayer(width+6,height+6,3,p,q,paint_clipped_combo,&context,rgb);
    }else okay=NXTTigerRasterCapLayers(layers,count,width+6,height+6,p,q,background,rgb);
    free(layers);
    return okay;
}

