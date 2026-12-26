#include "SegmentRenderer.h"
#include "CapComposition.h"
#include "segment_cap_parameters.h"
#include "segment_caption_layers.h"
#include <stdlib.h>
#include <string.h>

enum {IDLE,HELD,DISABLED,SELECTED,SELECTED_HELD,SELECTED_DISABLED};

#define PROFILES(region) {&segment_##region##_idle,&segment_##region##_held, \
    &segment_##region##_disabled,&segment_##region##_selected, \
    &segment_##region##_selected_held,&segment_##region##_selected_disabled}
static const NXTTigerCapProfile *left_profiles[]=PROFILES(left);
static const NXTTigerCapProfile *right_profiles[]=PROFILES(right);
static const NXTTigerCapProfile *fill_profiles[]=PROFILES(fill);
static const NXTTigerCapProfile *separator_profiles[]=PROFILES(separator);
#undef PROFILES

static const NXTTigerCapProfile *clear_profiles[4][2]={
    {&segment_clear_left_idle,&segment_clear_left_selected},
    {&segment_clear_right_idle,&segment_clear_right_selected},
    {&segment_clear_fill_idle,&segment_clear_fill_selected},
    {&segment_clear_separator_idle,&segment_clear_separator_selected}
};

static int state(unsigned flags)
{
    bool selected=flags&NXT_SEGMENT_SELECTED;
    if(flags&NXT_SEGMENT_DISABLED)return selected?SELECTED_DISABLED:DISABLED;
    if(flags&NXT_SEGMENT_HELD)return selected?SELECTED_HELD:HELD;
    return selected?SELECTED:IDLE;
}

static unsigned boundary(unsigned current,unsigned next)
{
    if(next&NXT_SEGMENT_SELECTED)return next;
    if(current&NXT_SEGMENT_SELECTED)return current;
    if(next&NXT_SEGMENT_HELD)return next;
    return current;
}

static const NXTTigerCapProfile *part(int region,unsigned flags,bool active)
{
    const NXTTigerCapProfile **profiles[]={left_profiles,right_profiles,fill_profiles,separator_profiles};
    if(!active&&!(flags&NXT_SEGMENT_DISABLED))
        return clear_profiles[region][!!(flags&NXT_SEGMENT_SELECTED)];
    return profiles[region][state(flags)];
}

const NXTTigerCaptionModel *NXTTigerSegmentCaptionForTitle(const char *title)
{
    for(size_t i=0;title&&i<sizeof(segment_caption_models)/sizeof(segment_caption_models[0]);i++)
        if(!strcmp(title,segment_caption_models[i].title))return segment_caption_models+i;
    return NULL;
}

bool NXTTigerRasterSegments(const NXTTigerSegment *segments,size_t count,bool active,int focus,
                            int p,int q,const uint8_t *background,uint8_t *rgb)
{
    if(!segments||count==0||count>2048||!background||!rgb)return false;
    NXTTigerCapPlacement *layers=calloc(count*3+1,sizeof(*layers));
    NXTTigerCapCaption *captions=calloc(count,sizeof(*captions));
    if(!layers||!captions){free(layers);free(captions);return false;}
    size_t layers_count=0,captions_count=0;int x=3,focus_x=0,focus_width=0;
    bool ok=true;
    for(size_t i=0;i<count;i++){
        int width=segments[i].width;
        int left=i==0?12:0,right=i+1==count?12:1;
        unsigned flags=segments[i].flags;
        if(width<left+right||x+width>4093){ok=false;break;}
        if(left)layers[layers_count++]=(NXTTigerCapPlacement){part(0,flags,active),x,3,left,NULL,0};
        if(width>left+right)layers[layers_count++]=(NXTTigerCapPlacement){part(2,flags,active),x+left,3,width-left-right,NULL,0};
        unsigned seam=i+1==count?flags:boundary(flags,segments[i+1].flags);
        layers[layers_count++]=(NXTTigerCapPlacement){part(i+1==count?1:3,seam,active),x+width-right,3,right,NULL,0};
        if(segments[i].caption){
            const NXTTigerCaptionModel *model=segments[i].caption;
            captions[captions_count++]=(NXTTigerCapCaption){model,x+(width-model->width)/2,0,
                flags&NXT_SEGMENT_DISABLED?128:0};
        }
        if((int)i==focus){focus_x=x-3-(i>0);focus_width=width+6+(i>0);}
        x+=width;
    }
    if(ok&&active&&focus>=0&&(size_t)focus<count&&focus_width){
        const NXTTigerCapProfile *halo=focus==0?&segment_focus_first:
            (size_t)focus+1==count?&segment_focus_last:&segment_focus_middle;
        layers[layers_count++]=(NXTTigerCapPlacement){halo,focus_x,0,focus_width,NULL,0};
    }
    if(ok)ok=NXTTigerRasterCapLayersWithCaptions(layers,layers_count,captions,captions_count,x+3,30,p,q,background,rgb);
    free(layers);free(captions);return ok;
}
