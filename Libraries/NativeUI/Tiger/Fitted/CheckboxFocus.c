#include "CheckboxFocus.h"
#include "CheckboxRenderer.h"
#include "FocusLayer.h"
#include "focus_layers.h"
#include "radio_focus_layers.h"
#include <string.h>

typedef struct {int state;bool radio;uint8_t background[18*18];} Core;
static bool draw(void *opaque,int scale,uint8_t *output)
{
    Core *core=opaque;
    if(core->radio)return NXTTigerRasterRadio(core->state,false,true,true,true,scale,1,core->background,18*scale,18*scale,output);
    return NXTTigerRasterCheckbox(core->state,false,true,true,scale,1,core->background,18*scale,18*scale,output);
}
static bool rasterChoiceFocus(int state,bool radio,int p,int q,const uint8_t *background,uint8_t *rgb)
{
    if(state<0||!background||!rgb)return false;
    Core core={.state=state,.radio=radio};
    for(int y=0;y<18;y++)memcpy(core.background+y*18,background+(y+3)*24+3,18);
    const NXTTigerFocusModel *models=radio?radio_focus_models:focus_models;
    if(radio&&NXTTigerChoiceLightBacking(background,24*24))models+=2;
    return NXTTigerRasterFocus(models+(state?1:0),draw,&core,p,q,background,rgb);
}

bool NXTTigerRasterCheckboxFocus(int state,int p,int q,const uint8_t *background,uint8_t *rgb)
{
    return rasterChoiceFocus(state,false,p,q,background,rgb);
}
bool NXTTigerRasterRadioFocus(int state,int p,int q,const uint8_t *background,uint8_t *rgb)
{
    return rasterChoiceFocus(state,true,p,q,background,rgb);
}
