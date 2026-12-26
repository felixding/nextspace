#include "TabViewRenderer.h"
#include "CapLayer.h"
#include "QuantizedHalo.h"
#include "OrderedCaption.h"
#include "hidpi/LayerRaster.h"
#include "hidpi/ScaleRatio.h"
#include "tab_view_cap_parameters.h"
#include "tab_view_caption_layers.h"
#include "tab_view_caption_metrics.h"
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include <limits.h>

typedef struct {
    int thickness,end,overlap,labelHeight,baseline;
    int outer[4],content[4],box[4];
} PaneMetrics;

static const PaneMetrics metrics[]={
    {24,9,4,17,14,{5,4,4,4},{33,32,31,31},{14,12,13,14}},
    {20,8,3,14,11,{3,3,3,3},{25,26,25,25},{10,9,10,11}},
    {15,7,2,12,9, {2,2,2,2},{19,19,19,19},{8,7,5,6}},
};

static int minimum(int a,int b){return a<b?a:b;}
static int maximum(int a,int b){return a>b?a:b;}
static bool vertical(int type){return type==NXT_PANE_LEFT||type==NXT_PANE_RIGHT;}
static const PaneMetrics *pane_metrics(int size)
{
    return metrics+(size>=0&&size<=NXT_PANE_MINI?size:NXT_PANE_REGULAR);
}

int NXTTigerPaneLabelHeight(int size){return pane_metrics(size)->labelHeight;}
int NXTTigerPaneLabelBaseline(int size){return pane_metrics(size)->baseline;}

static NXTTigerPaneRect inset(int width,int height,int left,int top,int right,int bottom)
{
    return (NXTTigerPaneRect){left,top,maximum(0,width-left-right),maximum(0,height-top-bottom)};
}

NXTTigerPaneRect NXTTigerPaneContent(int width,int height,int type,int size)
{
    if(type==NXT_PANE_LINE)return inset(width,height,1,1,1,1);
    if(type==NXT_PANE_BORDERLESS)return inset(width,height,0,0,0,0);
    if(type==NXT_PANE_BEZEL)return inset(width,height,10,7,10,13);
    if(type<NXT_PANE_TOP||type>NXT_PANE_RIGHT)return (NXTTigerPaneRect){0};
    int edge=pane_metrics(size)->content[type];
    return inset(width,height,type==NXT_PANE_LEFT?edge:10,
        type==NXT_PANE_TOP?edge:7,type==NXT_PANE_RIGHT?edge:10,type==NXT_PANE_BOTTOM?edge:13);
}

NXTTigerPaneRect NXTTigerPaneBorder(int width,int height,int type,int size)
{
    if(type>=NXT_PANE_BEZEL)return inset(width,height,0,0,0,0);
    if(type<NXT_PANE_TOP)return (NXTTigerPaneRect){0};
    int edge=pane_metrics(size)->box[type];
    return inset(width,height,type==NXT_PANE_LEFT?edge:4,
        type==NXT_PANE_TOP?edge:2,type==NXT_PANE_RIGHT?edge:4,type==NXT_PANE_BOTTOM?edge:6);
}

void NXTTigerPaneMinimumSize(int type,int size,int count,const int *tabs,int *width,int *height)
{
    int across=0,along=0;
    if(type==NXT_PANE_BEZEL)across=along=12;
    else if(type==NXT_PANE_LINE)across=along=2;
    else if(type>=NXT_PANE_TOP&&type<=NXT_PANE_RIGHT){
        const PaneMetrics *m=pane_metrics(size);
        along=2*m->end+2;across=m->thickness+12;
        for(int i=0;i<count;i++)along+=maximum(0,tabs[i*NXT_PANE_TAB_FIELDS+NXT_PANE_MINIMUM])+2*m->end;
    }
    *width=vertical(type)?across:along;
    *height=vertical(type)?along:across;
}

static int tab_length(const int *tab,const PaneMetrics *m,int ceiling)
{
    int high=maximum(0,tab[NXT_PANE_FULL]),low=maximum(0,minimum(high,tab[NXT_PANE_MINIMUM]));
    return maximum(low+2*m->end,minimum(high+2*m->end,ceiling));
}

/* Original AppKit evens the widest labels before reducing a narrower
 * neighbour. Indivisible points are removed in item order. */
static int reduced_total(const int *tabs,int count,const PaneMetrics *m,int limit)
{
    int total=0;
    for(int i=0;i<count;i++)total+=tab_length(tabs+i*NXT_PANE_TAB_FIELDS,m,limit);
    return total;
}
static NXTTigerPaneRect axis_rect(bool v,int along,int across,int extent,int thickness)
{
    return v?(NXTTigerPaneRect){across,along,thickness,extent}:
             (NXTTigerPaneRect){along,across,extent,thickness};
}

bool NXTTigerPaneLayout(int width,int height,int type,int size,bool truncated,
                        int count,const int *tabs,NXTTigerPaneSlot *slots)
{
    if(width<0||height<0||count<0||count>2048||type<0||type>NXT_PANE_BORDERLESS||
       (count&&(!tabs||!slots)))return false;
    if(!count)return true;
    memset(slots,0,(size_t)count*sizeof(*slots));
    if(type>=NXT_PANE_BEZEL)return true;
    const PaneMetrics *m=pane_metrics(size);
    bool v=vertical(type),far=type==NXT_PANE_RIGHT||type==NXT_PANE_BOTTOM;
    int length=v?height:width,across=v?width:height;
    int rail=far?across-m->outer[type]-m->thickness:m->outer[type];
    int total=0,largest=0;
    for(int i=0;i<count;i++){
        int n=maximum(0,tabs[i*NXT_PANE_TAB_FIELDS+NXT_PANE_FULL]);
        if(n>16384)return false;
        n+=2*m->end;total+=n;largest=maximum(largest,n);
    }
    int extra=length-22-total,limit=largest,remain=0;
    if(truncated&&extra<0){
        int capacity=maximum(0,length-22),low=0,high=largest;
        while(low<high){
            int mid=low+(high-low)/2;
            if(reduced_total(tabs,count,m,mid)<capacity)low=mid+1;
            else high=mid;
        }
        limit=high;remain=reduced_total(tabs,count,m,limit)-capacity;
    }
    int position=(v?10:11)+maximum(0,extra)/2;
    for(int i=0;i<count;i++){
        const int *tab=tabs+i*NXT_PANE_TAB_FIELDS;
        int extent=tab_length(tab,m,limit);
        int minExtent=maximum(0,minimum(tab[NXT_PANE_FULL],tab[NXT_PANE_MINIMUM]))+2*m->end;
        if(remain>0&&extent==limit&&extent>minExtent){extent--;remain--;}
        int before=i==0?m->overlap:0,after=i>0&&i==count-1?m->overlap:0;
        slots[i].hit=axis_rect(v,position-before,rail,extent+before+after,m->thickness);
        int labelInset=type==NXT_PANE_RIGHT&&size==NXT_PANE_REGULAR?4:2;
        slots[i].label=axis_rect(v,position+m->end,rail+labelInset,
                                extent-2*m->end,m->labelHeight);
        position+=extent;
    }
    return true;
}

int NXTTigerPaneCaptionIndex(int size,const char *title)
{
    if(!title||size<0||size>NXT_PANE_FIXED_TEXT)return -1;
    for(size_t i=0;i<sizeof(tab_view_caption_models)/sizeof(*tab_view_caption_models);i++){
        const char *name=tab_view_caption_models[i].title;
        if(size==NXT_PANE_FIXED_TEXT){
            if(!strncmp(name,"mono:",5)&&!strcmp(name+5,title))return (int)i;
        }else if(name[0]=='0'+size&&name[1]==':'&&!strcmp(name+2,title))return (int)i;
    }
    return -1;
}

double NXTTigerPaneCaptionWidth(int size,const char *title)
{
    if(!title||!*title)return 4.;
    for(size_t i=0;i<sizeof(tab_view_caption_metrics)/sizeof(*tab_view_caption_metrics);i++)
        if(tab_view_caption_metrics[i].size==size&&!strcmp(tab_view_caption_metrics[i].title,title))
            return tab_view_caption_metrics[i].width;
    return -1.;
}

typedef struct { const NXTTigerCapProfile *main,*seam; } TabMaterial;
enum { TAB_NORMAL,TAB_BLUE,TAB_INACTIVE,TAB_PRESSED,TAB_GRAPHITE,TAB_CLEAR };
#define MATERIALS(size,axis) { \
    {&tab_view_##size##_##axis##_normal,&tab_view_##size##_##axis##_normal_seam}, \
    {&tab_view_##size##_##axis##_aqua,&tab_view_##size##_##axis##_aqua_seam}, \
    {&tab_view_##size##_##axis##_inactive,&tab_view_##size##_##axis##_inactive_seam}, \
    {&tab_view_##size##_##axis##_pressed,&tab_view_##size##_##axis##_pressed_seam}, \
    {&tab_view_##size##_##axis##_graphite,&tab_view_##size##_##axis##_graphite_seam}, \
    {&tab_view_##size##_##axis##_clear,&tab_view_##size##_##axis##_clear_seam}}
static const TabMaterial tab_materials[3][2][6]={
    {MATERIALS(regular,h),MATERIALS(regular,v)},
    {MATERIALS(small,h),MATERIALS(small,v)},
    {MATERIALS(mini,h),MATERIALS(mini,v)}
};
#undef MATERIALS

typedef struct {
    const NXTTigerCapProfile *profile;
    uint8_t *pixels;
} Material;
typedef struct {
    Material entries[64];
    int count,scale;
} PaintCache;

static const uint8_t *material(PaintCache *cache,const NXTTigerCapProfile *profile)
{
    for(int i=0;i<cache->count;i++)
        if(cache->entries[i].profile==profile)return cache->entries[i].pixels;
    if(cache->count==(int)(sizeof(cache->entries)/sizeof(cache->entries[0])))return NULL;
    int scale=cache->scale,w=profile->width*scale,h=profile->height*scale;
    uint8_t *pixels=malloc((size_t)w*h*4);
    if(!pixels)return NULL;
    if(!NXTTigerPaintCapRaw(profile,profile->width,scale,pixels)){free(pixels);return NULL;}
    cache->entries[cache->count++]=(Material){profile,pixels};
    return pixels;
}

static void free_cache(PaintCache *cache)
{
    for(int i=0;i<cache->count;i++)free(cache->entries[i].pixels);
}

static void over(uint8_t *destination,const uint8_t *source,int channels)
{
    if(!source[3])return;
    for(int c=0;c<channels;c++)destination[c]=source[c]+destination[c]*(255-source[3])/255;
}

/* The centre and edges only repeat within their declared dimensions.
 * Source patches are evaluated from continuous fitted optical fields. */
static bool paint_box_strip(PaintCache *cache,const NXTTigerCapProfile *profile,
    uint8_t *rgb,int width,int height,int x,int y,int extent,int rows,int originY)
{
    if(extent<=0||rows<=0)return true;
    int scale=cache->scale,w=profile->width*scale,h=profile->height*scale;
    const uint8_t *source=material(cache,profile);
    if(!source)return false;
    int leading=profile->left*scale,trailing=profile->right*scale,tile=profile->tile*scale;
    for(int j=maximum(0,y);j<minimum(height,y+rows);j++)for(int i=maximum(0,x);i<minimum(width,x+extent);i++){
        int u=i-x,v=(j-y)%h;
        int sx=u<leading?u:u>=extent-trailing?w-(extent-u):leading+(u-leading)%tile;
        sx=maximum(0,minimum(w-1,sx));
        // The translucent paper is quantized in window coordinates.
        // Keep the physical period stable as the pane height changes and
        // subdivide point coverage before fractional filtering.
        if(profile==&tab_view_box_middle&&u>=leading&&u<extent-trailing){
            int column=(u-leading)/scale,row=(j-originY)/scale;
            int dither=(column%8==0&&(row+1)%8==0);
            const uint8_t wash[4]={0,0,0,(uint8_t)(8+dither)};
            over(rgb+3*((size_t)j*width+i),wash,3);
        }else over(rgb+3*((size_t)j*width+i),source+4*((size_t)v*w+sx),3);
    }
    return true;
}

typedef struct {
    int width,height,type,size,tint,focusTint,padding,selected,pressed,focused,count,color,committedFrom;
    bool active,truncated,drawsBackground;
    const int *tabs;
    NXTTigerPaneSlot *slots;
    const uint8_t *background,*windowPaper;
} Pane;

static bool paint_border(const Pane *pane,PaintCache *cache,uint8_t *rgb,int width,int height)
{
    int s=cache->scale,ox=pane->padding*s,oy=ox;
    NXTTigerPaneRect box=NXTTigerPaneBorder(pane->width,pane->height,pane->type,pane->size);
    if(pane->type>=NXT_PANE_LINE){
        if(pane->type==NXT_PANE_BORDERLESS&&!pane->drawsBackground)return true;
        int w=pane->width*s,h=pane->height*s;
        for(int y=0;y<h;y++)for(int x=0;x<w;x++){
            uint8_t *dst=rgb+3*((size_t)(oy+y)*width+ox+x);
            if(pane->type==NXT_PANE_LINE&&(x<s||y<s||x>=w-s||y>=h-s))memset(dst,0,3);
            else if(pane->windowPaper&&(pane->color<0||pane->type==NXT_PANE_BORDERLESS)){
                int stride=pane->width+2*pane->padding;
                memcpy(dst,pane->windowPaper+3*((size_t)((oy+y)/s)*stride+(ox+x)/s),3);
            }else if(pane->color<0||pane->type==NXT_PANE_BORDERLESS){
                int phase=pane->color<0?-pane->color-1:2;
                int shade=((y/s+phase)&3)<2?240:236;
                memset(dst,shade,3);
            }else{
                dst[0]=(uint8_t)(pane->color>>16);dst[1]=(uint8_t)(pane->color>>8);dst[2]=(uint8_t)pane->color;
            }
        }
        return true;
    }
    if(!box.width||!box.height)return true;
    int x=ox+box.x*s,y=oy+box.y*s,w=box.width*s,h=box.height*s;
    int top=minimum(11*s,h),bottom=minimum(11*s,h-top);
    return paint_box_strip(cache,&tab_view_box_top,rgb,width,height,x,y,w,top,oy)&&
        paint_box_strip(cache,&tab_view_box_bottom,rgb,width,height,x,y+h-bottom,w,bottom,oy)&&
        paint_box_strip(cache,&tab_view_box_middle,rgb,width,height,x,y+top,w,h-top-bottom,oy);
}

static int tab_state(const Pane *pane,int index)
{
    if(index==pane->selected){
        if(!pane->active)return TAB_INACTIVE;
        int tint=pane->tint?pane->tint:pane->focusTint;
        if(tint==7)return TAB_CLEAR;
        return tint==6?TAB_GRAPHITE:TAB_BLUE;
    }
    return index==pane->pressed?TAB_PRESSED:TAB_NORMAL;
}

/* Place a cap, seam or reflowing fill on the selected material axis.
 * Vertical art was measured on that axis, so rows are transposed on paint. */
static bool tab_piece(PaintCache *cache,const NXTTigerCapProfile *profile,
    int source_start,int period,int along,int extent,int crossStart,int crossExtent,
    bool v,uint8_t *rgba,int width,int height,int pad)
{
    if(extent<=0)return true;
    const uint8_t *pixels=material(cache,profile);
    if(!pixels)return false;
    int s=cache->scale,sourceWidth=profile->width*s,thickness=profile->height*s;
    int start=source_start*s,repeat=period*s,offset=along*s,span=extent*s;
    int crossOffset=crossStart*s,crossSpan=crossExtent*s;
    for(int u=0;u<span;u++)for(int r=0;r<crossSpan;r++){
        int x=pad+(v?crossOffset+r:offset+u),y=pad+(v?offset+u:crossOffset+r);
        if(x<0||x>=width||y<0||y>=height)continue;
        const uint8_t *src=pixels+4*((size_t)(r%thickness)*sourceWidth+start+u%repeat);
        over(rgba+4*((size_t)y*width+x),src,4);
    }
    return true;
}

static void blend_layer(uint8_t *rgb,int width,int height,const uint8_t *rgba,
                        int w,int h,int x,int y,int clipX,int clipY,int clipWidth,int clipHeight)
{
    int left=maximum(0,clipX),top=maximum(0,clipY);
    int right=minimum(width,clipX+clipWidth),bottom=minimum(height,clipY+clipHeight);
    for(int row=maximum(0,top-y);row<minimum(h,bottom-y);row++)
        for(int col=maximum(0,left-x);col<minimum(w,right-x);col++)
            over(rgb+3*((size_t)(y+row)*width+x+col),rgba+4*((size_t)row*w+col),3);
}

static bool paint_tab(const Pane *pane,PaintCache *cache,uint8_t *rgb,int width,int height,int index)
{
    NXTTigerPaneRect rect=pane->slots[index].hit;
    if(rect.width<=0||rect.height<=0||rect.x>=pane->width||rect.y>=pane->height||
       rect.x+rect.width<=0||rect.y+rect.height<=0)return true;
    bool v=vertical(pane->type),focused=pane->active&&index==pane->focused;
    int s=cache->scale,pad=focused?3*s:0;
    const TabMaterial *row=tab_materials[pane->size][v]+tab_state(pane,index);
    const TabMaterial *seam=row;
    if(index+(v?-1:1)==pane->selected)seam=tab_materials[pane->size][v]+tab_state(pane,pane->selected);
    int along=v?rect.height:rect.width;
    int before=index==0?row->main->left:v?seam->seam->width:0;
    int after=index==pane->count-1?row->main->right:v?0:seam->seam->width;
    int w=rect.width*s+2*pad,h=rect.height*s+2*pad;
    uint8_t *raw=calloc((size_t)w*h,4);
    if(!raw)return false;
    const NXTTigerCapProfile *leading=index==0?row->main:seam->seam;
    const NXTTigerCapProfile *trailing=index==pane->count-1?row->main:seam->seam;
    int afterStart=index==pane->count-1?row->main->left+row->main->tile:0;
    /* The original three-section image uses the tallest available cap as
       the body thickness. A shorter cap is aligned to its lower edge. */
    int leadingHeight=before?leading->height:0,trailingHeight=after?trailing->height:0;
    int bodyHeight=maximum(leadingHeight,trailingHeight);
    if(!bodyHeight)bodyHeight=row->main->height;
    int crossStart=((v?rect.width:rect.height)-bodyHeight)/2;
    bool ok=tab_piece(cache,leading,0,maximum(1,before),0,before,crossStart+bodyHeight-leadingHeight,
                     leadingHeight,v,raw,w,h,pad)&&
        tab_piece(cache,trailing,afterStart,maximum(1,after),along-after,after,
                  crossStart+bodyHeight-trailingHeight,trailingHeight,v,raw,w,h,pad)&&
        tab_piece(cache,row->main,row->main->left,row->main->tile,before,along-before-after,
                  crossStart,bodyHeight,v,raw,w,h,pad);
    int x=(rect.x+pane->padding)*s-pad,y=(rect.y+pane->padding)*s-pad;
    if(ok)blend_layer(rgb,width,height,raw,w,h,x,y,pane->padding*s,pane->padding*s,
        pane->width*s,pane->height*s);
    if(ok&&focused){
        uint8_t *halo=malloc((size_t)w*h*4);
        NXTTigerRoundedHalo appearance=tab_view_focus_aqua_halo;
        // The original global appearance selects the focus color independently
        // of an individual tab view's control tint; the optical kernel is shared.
        if(pane->focusTint==6){appearance.color[0]=124;appearance.color[1]=137;appearance.color[2]=151;}
        ok=halo&&NXTTigerRasterQuantizedFocusHalo(&appearance,raw,w,h,s,halo);
        if(ok&&pane->committedFrom>=0&&pane->committedFrom!=index&&pane->selected==index){
            /* Keyboard selection redraws the bezel under the focused ring.
             * The previous tab repaints its shared edge. In the other
             * margins the first exposure survives outside the seam. */
            blend_layer(rgb,width,height,halo,w,h,x,y,x,y,w,pad);
            blend_layer(rgb,width,height,halo,w,h,x,y,x,y+h-pad,w,pad);
            if(index&&pane->committedFrom!=index-1)
                blend_layer(rgb,width,height,halo,w,h,x,y,x,y+pad,pad-s,h-2*pad);
            if(pane->committedFrom!=index+1)
                blend_layer(rgb,width,height,halo,w,h,x,y,x+w-pad,y+pad,pad,h-2*pad);
        }
        if(ok)blend_layer(rgb,width,height,halo,w,h,x,y,0,0,width,height);
        free(halo);
    }
    free(raw);return ok;
}

/* A rotated text run uses a different optical baseline. The far rail
 * accumulates fractional advances after compression. Pick the dense
 * bearing only after the first reduced slot, keeping 1x and scaled
 * layout on the same glyph origin. */
static const NXTTigerCaptionModel *oriented_caption(const Pane *pane,int index,int caption)
{
    const NXTTigerCaptionModel *base=tab_view_caption_models+caption;
    if(!vertical(pane->type))return base;
    bool right=pane->type==NXT_PANE_RIGHT,compact=false;
    for(int k=0;right&&k<index;k++)
        if(pane->slots[k].label.height<pane->tabs[k*NXT_PANE_TAB_FIELDS+NXT_PANE_FULL]){
            compact=true;break;
        }
    const NXTTigerCaptionModel *fallback=base;
    NXTTigerPaneRect slot=pane->slots[index].label;
    int visible=minimum(slot.height,pane->height-slot.y);
    for(size_t k=0;k<sizeof(tab_view_caption_models)/sizeof(*tab_view_caption_models);k++){
        const NXTTigerCaptionModel *model=tab_view_caption_models+k;
        const char *separator=strchr(model->title,':');
        if(!separator||strcmp(separator+1,base->title))continue;
        // A partially visible run only describes the exposed allocation.
        // Use the complete orientation when a resize reveals more letters.
        if(model->width<visible&&model->width<base->width)continue;
        if(!right&&!strncmp(model->title,"left:",5))return model;
        if(right&&compact&&!strncmp(model->title,"right-tight:",12))return model;
        if(right&&index>0&&!strncmp(model->title,"right-continuation:",19))return model;
        if(right&&!strncmp(model->title,"right:",6))fallback=model;
    }
    return fallback;
}

static bool paint_caption(const Pane *pane,uint8_t *rgb,int width,int height,int scale,int index)
{
    const int *tab=pane->tabs+index*NXT_PANE_TAB_FIELDS;
    int caption=tab[NXT_PANE_CAPTION];
    if(caption<0)return true;
    if((size_t)caption>=sizeof(tab_view_caption_models)/sizeof(*tab_view_caption_models))return false;
    NXTTigerPaneRect slot=pane->slots[index].label;
    NXTTigerCaptionRect label={slot.x+pane->padding,slot.y+pane->padding,slot.width,slot.height};
    NXTTigerCaptionRect clip={pane->padding,pane->padding,pane->width,pane->height};
    int orientation=pane->type==NXT_PANE_LEFT?NXT_CAPTION_ROTATE_LEFT:
        pane->type==NXT_PANE_RIGHT?NXT_CAPTION_ROTATE_RIGHT:NXT_CAPTION_HORIZONTAL;
    return NXTTigerPaintOrderedCaption(oriented_caption(pane,index,caption),rgb,width,height,scale,label,clip,
                                      orientation,tab[NXT_PANE_ENABLED]!=0);
}

static bool draw(void *opaque,int scale,uint8_t *rgb)
{
    const Pane *pane=opaque;
    int logicalWidth=pane->width+2*pane->padding,logicalHeight=pane->height+2*pane->padding;
    int width=logicalWidth*scale,height=logicalHeight*scale;
    for(int y=0;y<height;y++)for(int x=0;x<width;x++)
        memcpy(rgb+3*((size_t)y*width+x),pane->background+3*((size_t)(y/scale)*logicalWidth+x/scale),3);
    PaintCache cache={.scale=scale};
    bool ok=paint_border(pane,&cache,rgb,width,height);
    int focus=pane->active?pane->focused:-1;
    if(pane->type<NXT_PANE_BEZEL)
        for(int n=pane->count+1;ok&&n>=0;n--){
            int i=n>1?n-2:n==1?pane->selected:focus;
            if(i<0||i>=pane->count||(n&&i==focus)||(n>1&&i==pane->selected))continue;
            if(pane->slots[i].hit.x>=pane->width||pane->slots[i].hit.y>=pane->height)continue;
            ok=paint_tab(pane,&cache,rgb,width,height,i)&&paint_caption(pane,rgb,width,height,scale,i);
        }
    free_cache(&cache);return ok;
}

bool NXTTigerRasterPane(int width,int height,int type,int size,int tint,int focusTint,bool active,
                        bool truncated,bool drawsBackground,int color,int padding,
                        int selected,int pressed,int focused,int count,const int *tabs,
                        int committedFrom,const uint8_t *windowPaper,
                        int p,int q,const uint8_t *background,const uint8_t *previous,uint8_t *rgb)
{
    if(width<1||height<1||width>4096||height>4096||padding<0||padding>3||
       size<0||size>2||count<0||count>2048||!background||!rgb)return false;
    NXTTigerPaneSlot *slots=count?calloc((size_t)count,sizeof(*slots)):NULL;
    if(count&&!slots)return false;
    bool ok=NXTTigerPaneLayout(width,height,type,size,truncated,count,tabs,slots);
    Pane pane={width,height,type,size,tint,focusTint,padding,selected,pressed,focused,count,color,
               committedFrom,active,truncated,drawsBackground,tabs,slots,background,windowPaper};
    int cellWidth=width+2*padding,cellHeight=height+2*padding;
    int keep=cellHeight;
    if(ok&&previous&&type==NXT_PANE_TOP&&count>0&&q>0&&p>=q){
        /* A state change is confined to the rail. Each conservation step
         * reaches one more logical cell. Preserve that dependency radius on
         * both sides of the splice, the halo and the lower bezel cap. */
        enum { radius=36 };
        int bottom=0;
        for(int i=0;i<count;i++)bottom=maximum(bottom,slots[i].hit.y+slots[i].hit.height);
        int seam=padding+bottom+3+radius+1;
        int region=seam+radius+12;
        if(region<cellHeight){
            keep=seam;
            pane.height=region-2*padding;
        }
    }
    /* The side caps repeat every 11 points, the paper every 8. On
     * repeating window backgrounds we need only one common period beyond
     * the influence of the rail and the bottom cap. Preserve the phase of
     * device sampling too. A nonperiodic backing uses the full path. */
    enum { period=8*11, margin=37 };
    int omit=0,split=0;
    if(ok&&keep==cellHeight&&type==NXT_PANE_TOP&&q>0&&p>q){
        NXTTigerReduceScale(&p,&q);
        NXTTigerPaneRect box=NXTTigerPaneBorder(width,height,type,size);
        int start=padding+box.y+tab_view_box_top.height;
        for(int i=0;i<count;i++)start=maximum(start,padding+slots[i].hit.y+slots[i].hit.height+5);
        int end=padding+box.y+box.height-tab_view_box_bottom.height;
        int available=end-start-2*margin-period;
        size_t stride=(size_t)cellWidth*3;
        if(available>=period&&period%q==0&&
           !memcmp(background+start*stride,background+(start+period)*stride,(cellHeight-start-period)*stride)){
            omit=available/period*period;
            split=start+margin+period;
            pane.height-=omit;
        }
    }
    if(ok)ok=NXTTigerRasterLayer(cellWidth,pane.height+2*padding,3,p,q,draw,&pane,rgb);
    if(ok&&omit){
        size_t stride=(size_t)((cellWidth*p+q-1)/q)*3;
        int cut=(split*p+q-1)/q,rows=(cellHeight*p+q-1)/q;
        int repeat=period*p/q,missing=omit*p/q;
        memmove(rgb+(cut+missing)*stride,rgb+cut*stride,(rows-cut-missing)*stride);
        for(int y=cut;y<cut+missing;y+=repeat)
            memcpy(rgb+y*stride,rgb+(cut-repeat)*stride,repeat*stride);
    }
    if(ok&&keep<cellHeight){
        NXTTigerReduceScale(&p,&q);
        int rows=(keep*p+q-1)/q,total=(cellHeight*p+q-1)/q;
        size_t stride=(size_t)((cellWidth*p+q-1)/q)*3;
        memcpy(rgb+rows*stride,previous+rows*stride,(total-rows)*stride);
    }
    free(slots);return ok;
}
