#include "SpinnerRenderer.h"
#include "CapComposition.h"
#include "ResizedCap.h"
#include "spinner_cap_parameters.h"

#define PHASES(size,activity) {     &spinner_##size##_##activity##_0,&spinner_##size##_##activity##_1,     &spinner_##size##_##activity##_2,&spinner_##size##_##activity##_3,     &spinner_##size##_##activity##_4,&spinner_##size##_##activity##_5,     &spinner_##size##_##activity##_6,&spinner_##size##_##activity##_7,     &spinner_##size##_##activity##_8,&spinner_##size##_##activity##_9,     &spinner_##size##_##activity##_10,&spinner_##size##_##activity##_11}
static const NXTTigerCapProfile *const profiles[4][2][12]={
    {PHASES(regular,inactive),PHASES(regular,active)},
    {PHASES(small,inactive),PHASES(small,active)},
    {PHASES(regular18,inactive),PHASES(regular18,active)},
    {PHASES(small18,inactive),PHASES(small18,active)}
};
#undef PHASES

int NXTTigerSpinnerSize(int size)
{
    return size==0?32:16;
}

int NXTTigerSpinnerPhase(unsigned centiseconds)
{
    return (centiseconds%50/4)%12;
}

bool NXTTigerRasterSpinner(int width,int height,int size,bool active,int phase,int p,int q,
                           const uint8_t *background,uint8_t *rgb)
{
    if(size<0||size>2||phase<0)return false;
    bool measured_resize=width==18&&height==18;
    int dimension=measured_resize?18:NXTTigerSpinnerSize(size);
    int profile_index=(size!=0)+(measured_resize?2:0);
    const NXTTigerCapProfile *profile=profiles[profile_index][active][phase%12];
    if(width!=dimension||height!=dimension)
        return NXTTigerRasterResizedCap(profile,width,height,p,q,background,rgb);
    NXTTigerCapPlacement optical={profile,0,0,width,NULL,0};
    return NXTTigerRasterCapLayers(&optical,1,width,height,p,q,background,rgb);
}
