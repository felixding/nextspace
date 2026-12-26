#include "StepperRenderer.h"
#include "CapComposition.h"
#include "stepper_cap_parameters.h"

static const int widths[]={19,15,13},heights[]={27,22,15};

int NXTTigerStepperWidth(int size)
{
    return size>=0&&size<3?widths[size]:0;
}

int NXTTigerStepperHeight(int size)
{
    return size>=0&&size<3?heights[size]:0;
}

#define STEPPER(size) { \
    {&stepper_##size##_idle,&stepper_##size##_up,&stepper_##size##_down,&stepper_##size##_disabled}, \
    {&stepper_##size##_idle,&stepper_##size##_graphite_up,&stepper_##size##_graphite_down,&stepper_##size##_disabled}}
static const NXTTigerCapProfile *const profiles[3][2][4]={
    STEPPER(regular),STEPPER(small),STEPPER(mini)
};
#undef STEPPER

bool NXTTigerRasterStepper(int size,bool graphite,int state,int p,int q,
                           const uint8_t *background,uint8_t *rgb)
{
    int width=NXTTigerStepperWidth(size),height=NXTTigerStepperHeight(size);
    if(!width||state<0||state>3)return false;
    NXTTigerCapPlacement face={profiles[size][graphite][state],0,0,width,NULL,0};
    return NXTTigerRasterCapLayers(&face,1,width,height,p,q,background,rgb);
}
