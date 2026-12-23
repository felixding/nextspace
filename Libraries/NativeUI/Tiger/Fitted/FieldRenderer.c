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
