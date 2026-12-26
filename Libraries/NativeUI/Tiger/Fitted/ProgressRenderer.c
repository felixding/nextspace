#include "ProgressRenderer.h"
#include "CapComposition.h"
#include "progress_cap_parameters.h"
#include <math.h>

int NXTTigerProgressHeight(int control_size)
{
    return control_size==1?12:20;
}

int NXTTigerProgressPhase(bool busy,unsigned centiseconds)
{
    return (centiseconds%50)*(busy?32:16)/50;
}

float NXTTigerProgressFraction(double minimum,double maximum,double value)
{
    float lo=minimum,hi=maximum,current=value;
    return hi>lo&&current>=lo&&current<=hi?(current-lo)/(hi-lo):1.f;
}

static const NXTTigerCapProfile *const tracks[2][2]={
    {&progress_regular_track_inactive,&progress_regular_track_active},
    {&progress_small_track_inactive,&progress_small_track_active}
};

#define FILLS(size,tint) {&progress_##size##_##tint##_partial,                          &progress_##size##_##tint##_full,                          &progress_##size##_##tint##_busy}
static const NXTTigerCapProfile *const fills[2][3][3]={
    {FILLS(regular,blue),FILLS(regular,gray),FILLS(regular,graphite)},
    {FILLS(small,blue),FILLS(small,gray),FILLS(small,graphite)}
};
#undef FILLS

bool NXTTigerRasterProgress(int width,int size,bool active,bool graphite,bool busy,
                            double fraction,int phase,int p,int q,
                            const uint8_t *background,uint8_t *rgb)
{
    if(size<0||size>2||width<8||!isfinite(fraction)||fraction<0||fraction>1||phase<0)return false;
    bool small=size==1;
    int height=NXTTigerProgressHeight(size),inset=small?1:2;
    int interior=width-2*inset;
    int appearance=!active?1:graphite?2:0;
    float extent=busy?interior:interior*(float)fraction;
    int span=(int)floorf(extent);
    int coverage=(int)((extent-span)*256.f)-1;
    if(coverage>0)span++;
    else coverage=0;
    int kind=busy?2:extent==interior?1:0;
    int offset=busy?32-phase%32:phase%16;
    NXTTigerCapPlacement layers[]={
        {tracks[small][active],0,0,width,NULL,0},
        {fills[small][appearance][kind],inset,0,span,NULL,0,true,offset,coverage}
    };
    return NXTTigerRasterCapLayers(layers,span?2:1,width,height,p,q,background,rgb);
}
