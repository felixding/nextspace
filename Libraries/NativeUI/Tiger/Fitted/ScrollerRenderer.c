#include "ScrollerRenderer.h"
#include "CapComposition.h"
#include "scroller_cap_parameters.h"
#include <math.h>
#include <stdlib.h>
#include <string.h>

NXTTigerScrollerInterval NXTTigerScrollerPart(int length,bool enabled,float value,float proportion,int part)
{
    if(length<8)return (NXTTigerScrollerInterval){0,0};
    if(!enabled)return part==6?(NXTTigerScrollerInterval){0,length}:(NXTTigerScrollerInterval){0,0};
    if(length<60)return (NXTTigerScrollerInterval){0,0};
    int track=length-34;
    int knob=(int)floorf(track*fmaxf(0,fminf(proportion,1)));
    if(knob<26)knob=26;
    if(knob>track)knob=track;
    int start=4+(int)floorf((track-knob)*fmaxf(0,fminf(value,1)));
    switch(part){
    case 1:return (NXTTigerScrollerInterval){4,start-4};
    case 2:return (NXTTigerScrollerInterval){start,knob};
    case 3:return (NXTTigerScrollerInterval){start+knob,4+track-start-knob};
    case 4:return (NXTTigerScrollerInterval){length-30,14};
    case 5:return (NXTTigerScrollerInterval){length-16,16};
    case 6:return (NXTTigerScrollerInterval){4,track};
    default:return (NXTTigerScrollerInterval){0,0};
    }
}

#define THUMB_PHASES(axis) { \
    &scroller_##axis##_thumb_00,&scroller_##axis##_thumb_01,&scroller_##axis##_thumb_02,&scroller_##axis##_thumb_03, \
    &scroller_##axis##_thumb_04,&scroller_##axis##_thumb_05,&scroller_##axis##_thumb_06,&scroller_##axis##_thumb_07, \
    &scroller_##axis##_thumb_08,&scroller_##axis##_thumb_09,&scroller_##axis##_thumb_10,&scroller_##axis##_thumb_11, \
    &scroller_##axis##_thumb_12,&scroller_##axis##_thumb_13,&scroller_##axis##_thumb_14,&scroller_##axis##_thumb_15 }

static const NXTTigerCapProfile *const vertical_thumbs[16]=THUMB_PHASES(v);
static const NXTTigerCapProfile *const horizontal_thumbs[16]=THUMB_PHASES(h);

static bool render(int length,bool horizontal,bool enabled,bool active,float value,float proportion,int pressedPart,
                   int p,int q,const uint8_t *background,uint8_t *rgb)
{
    const NXTTigerCapProfile *disabled=horizontal?&scroller_h_disabled:&scroller_v_disabled;
    if(!enabled){
        NXTTigerCapPlacement layer={disabled,0,0,length,NULL,0};
        return NXTTigerRasterCapLayers(&layer,1,length,15,p,q,background,rgb);
    }
    const NXTTigerCapProfile *track=horizontal?&scroller_h_track:&scroller_v_track;
    const NXTTigerCapProfile *start=horizontal?&scroller_h_start:&scroller_v_start;
    const NXTTigerCapProfile *end=horizontal?&scroller_h_end_0:&scroller_v_end_0;
    if(!active)end=horizontal?&scroller_h_end_3:&scroller_v_end_3;
    else if(pressedPart==4)end=horizontal?&scroller_h_end_4:&scroller_v_end_4;
    else if(pressedPart==5)end=horizontal?&scroller_h_end_1:&scroller_v_end_1;
    NXTTigerScrollerInterval slot=NXTTigerScrollerPart(length,true,value,proportion,6);
    NXTTigerScrollerInterval knob=NXTTigerScrollerPart(length,true,value,proportion,2);
    const NXTTigerCapProfile *thumb=active?(horizontal?horizontal_thumbs:vertical_thumbs)[knob.start%16]:
        (horizontal?&scroller_h_thumb_inactive:&scroller_v_thumb_inactive);
    NXTTigerCapPlacement layers[]={
        {track,slot.start,0,slot.length,NULL,0},
        {start,0,0,18,NULL,0},
        {end,length-44,0,44,NULL,0},
        {thumb,knob.start,0,knob.length,NULL,0}
    };
    return NXTTigerRasterCapLayers(layers,sizeof(layers)/sizeof(layers[0]),length,15,p,q,background,rgb);
}

bool NXTTigerRasterScroller(int length,bool horizontal,bool enabled,bool active,float value,float proportion,
    int pressedPart,int p,int q,const uint8_t *background,uint8_t *rgb)
{
    if(length<(enabled?60:8)||length>4096||p<1||q<1||!background||!rgb)return false;
    if(horizontal)return render(length,true,enabled,active,value,proportion,pressedPart,p,q,background,rgb);
    int w=(length*p+q-1)/q,h=(15*p+q-1)/q;
    uint8_t *paper=malloc((size_t)length*15*3),*pixels=malloc((size_t)w*h*3);
    if(!paper||!pixels){free(paper);free(pixels);return false;}
    for(int y=0;y<length;y++)for(int x=0;x<15;x++)
        memcpy(paper+3*((size_t)x*length+y),background+3*((size_t)y*15+x),3);
    bool ok=render(length,false,enabled,active,value,proportion,pressedPart,p,q,paper,pixels);
    if(ok)for(int y=0;y<w;y++)for(int x=0;x<h;x++)
        memcpy(rgb+3*((size_t)y*h+x),pixels+3*((size_t)x*w+y),3);
    free(paper);free(pixels);return ok;
}
