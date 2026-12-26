#include "SliderRenderer.h"
#include "CapComposition.h"
#include "slider_cap_parameters.h"

bool NXTTigerRasterSlider(int track_width,int thumb_position,bool enabled,bool held,
                          bool active,bool focused,int p,int q,const uint8_t *background,uint8_t *rgb)
{
    if(track_width<21||thumb_position<0||thumb_position>track_width-21)return false;
    const NXTTigerCapProfile *rail=enabled?&slider_rail:&slider_rail_disabled;
    const NXTTigerCapProfile *thumb=!enabled?&slider_thumb_disabled:!active?&slider_thumb_inactive:
        held?&slider_thumb_held:&slider_thumb_idle;
    /* The original ring is painted above the thumb and track. */
    const NXTTigerRoundedHalo *halo=enabled&&active&&focused?&slider_thumb_idle_halo:NULL;
    NXTTigerCapPlacement layers[]={
        {rail,5,10,track_width-4,NULL,0},
        {thumb,thumb_position+3,3,21,halo,halo?3:0}
    };
    return NXTTigerRasterCapLayers(layers,2,track_width+6,27,p,q,background,rgb);
}
