#include "CompactScrollerRenderer.h"
#include "CapComposition.h"
#include "compact_scroller_cap_parameters.h"
#include <math.h>
#include <stdlib.h>
#include <string.h>

NXTTigerScrollerInterval NXTTigerCompactScrollerPart(int length,bool enabled,float value,float proportion,int part)
{
    if(length<11)return (NXTTigerScrollerInterval){0,0};
    if(!enabled||length<44)return part==6?(NXTTigerScrollerInterval){0,length}:(NXTTigerScrollerInterval){0,0};
    int track=length-26;
    if(part==4)return (NXTTigerScrollerInterval){length-23,11};
    if(part==5)return (NXTTigerScrollerInterval){length-12,12};
    if(part==6)return (NXTTigerScrollerInterval){3,track};
    if(length<47)return (NXTTigerScrollerInterval){0,0};
    int knob=(int)floorf(track*fmaxf(0,fminf(proportion,1)));
    if(knob<20)knob=20;
    if(knob>track)knob=track;
    int start=3+(int)floorf((track-knob)*fmaxf(0,fminf(value,1)));
    switch(part){
    case 1:return (NXTTigerScrollerInterval){3,start-3};
    case 2:return (NXTTigerScrollerInterval){start,knob};
    case 3:return (NXTTigerScrollerInterval){start+knob,3+track-start-knob};
    default:return (NXTTigerScrollerInterval){0,0};
    }
}

#define COMPACT_THUMBS(color) { \
    &compact_scroller_thumb_##color##_00,&compact_scroller_thumb_##color##_01, \
    &compact_scroller_thumb_##color##_02,&compact_scroller_thumb_##color##_03, \
    &compact_scroller_thumb_##color##_04,&compact_scroller_thumb_##color##_05, \
    &compact_scroller_thumb_##color##_06,&compact_scroller_thumb_##color##_07, \
    &compact_scroller_thumb_##color##_08,&compact_scroller_thumb_##color##_09, \
    &compact_scroller_thumb_##color##_10,&compact_scroller_thumb_##color##_11 }

static const NXTTigerCapProfile *const blue_thumbs[12]=COMPACT_THUMBS(blue);
static const NXTTigerCapProfile *const graphite_thumbs[12]=COMPACT_THUMBS(graphite);

static bool compact_lane(int length,bool enabled,bool active,int tint,float value,float proportion,
    int pressed,int p,int q,const uint8_t *background,uint8_t *rgb)
{
    if(!enabled||length<44){
        NXTTigerCapPlacement layer={&compact_scroller_disabled,0,0,length,NULL,0};
        return NXTTigerRasterCapLayers(&layer,1,length,11,p,q,background,rgb);
    }
    const NXTTigerCapProfile *end=&compact_scroller_end_0;
    if(!active)end=&compact_scroller_end_3;
    else if(pressed==4)end=tint==6?&compact_scroller_end_graphite_4:&compact_scroller_end_4;
    else if(pressed==5)end=tint==6?&compact_scroller_end_graphite_1:&compact_scroller_end_1;
    NXTTigerScrollerInterval slot=NXTTigerCompactScrollerPart(length,true,value,proportion,6);
    NXTTigerScrollerInterval knob=NXTTigerCompactScrollerPart(length,true,value,proportion,2);
    const NXTTigerCapProfile *thumb=active?(tint==6?graphite_thumbs:blue_thumbs)[knob.start%12]:
        &compact_scroller_thumb_inactive;
    NXTTigerCapPlacement layers[]={
        {&compact_scroller_track,slot.start,0,slot.length,NULL,0},
        {&compact_scroller_start,0,0,14,NULL,0},
        {end,length-34,0,34,NULL,0},
        {thumb,knob.start,0,knob.length,NULL,0}
    };
    return NXTTigerRasterCapLayers(layers,knob.length?4:3,length,11,p,q,background,rgb);
}

bool NXTTigerRasterCompactScroller(int length,bool enabled,bool active,int tint,float value,float proportion,
    int pressedPart,int p,int q,const uint8_t *background,uint8_t *rgb)
{
    if(length<11||length>4096||p<1||q<1||!background||!rgb)return false;
    int w=(length*p+q-1)/q,h=(11*p+q-1)/q;
    uint8_t *paper=malloc((size_t)length*11*3),*pixels=malloc((size_t)w*h*3);
    if(!paper||!pixels){free(paper);free(pixels);return false;}
    for(int y=0;y<length;y++)for(int x=0;x<11;x++)
        memcpy(paper+3*((size_t)x*length+y),background+3*((size_t)y*11+x),3);
    bool ok=compact_lane(length,enabled,active,tint,value,proportion,pressedPart,p,q,paper,pixels);
    if(ok)for(int y=0;y<w;y++)for(int x=0;x<h;x++)
        memcpy(rgb+3*((size_t)y*h+x),pixels+3*((size_t)x*w+y),3);
    free(paper);free(pixels);return ok;
}
