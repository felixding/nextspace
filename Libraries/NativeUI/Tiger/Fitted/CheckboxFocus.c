#include "CheckboxFocus.h"
#include "CheckboxRenderer.h"
#include "FocusLayer.h"
#include "focus_layers.h"
#include <string.h>

typedef struct {int state;uint8_t background[18*18];} Core;
static bool draw(void *opaque,int scale,uint8_t *output)
{
    Core *core=opaque;
    return NXTTigerRasterCheckbox(core->state,false,true,true,scale,1,core->background,18*scale,18*scale,output);
}
bool NXTTigerRasterCheckboxFocus(int state,int p,int q,const uint8_t *background,uint8_t *rgb)
{
    if(state<0||!background||!rgb)return false;
    Core core={.state=state};
    for(int y=0;y<18;y++)memcpy(core.background+y*18,background+(y+3)*24+3,18);
    return NXTTigerRasterFocus(focus_models+(state?1:0),draw,&core,p,q,background,rgb);
}
