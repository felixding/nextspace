/* The generated, continuous color parameters are shared across native views. */
#include "CheckboxRenderer.h"
#include "checkbox_parameters.h"
#include "radio_parameters.h"
#include <stddef.h>
#include <math.h>

bool checkbox_render(const double *, const double *, const double *, int, int, int,
                     const uint8_t *, int, int, uint8_t *);

bool NXTTigerRasterCheckbox(int state,bool held,bool enabled,bool focused,int p,int q,
                            const uint8_t *background,int width,int height,uint8_t *rgb)
{
    unsigned profile;
    if(!enabled&&state<0)profile=6;
    else if(!enabled&&state==1)profile=7;
    else if(focused&&!held&&state>=0)profile=state?9:8;
    else if(state<0)profile=held?5:4;
    else profile=(state==1?1:0)+(held&&enabled?2:0);
    if(!checkbox_render(checkbox_geometry[profile],&checkbox_finish[profile][0][0],&checkbox_visual[profile][0][0],state,p,q,
                        background,width,height,rgb))return false;
    if(!enabled&&state==0) {
        for(int y=0;y<height;y++)for(int x=0;x<width;x++) {
            int lx=x*q/p,ly=y*q/p;
            unsigned paper=background[(size_t)(ly<18?ly:17)*18+(lx<18?lx:17)];
            for(int c=0;c<3;c++) {
                size_t i=((size_t)y*width+x)*3+c;
                rgb[i]=(uint8_t)lround(.50*rgb[i]+.50*paper);
            }
        }
    }
    return true;
}

/* The same analytic indicator painter renders both square and circular choices. */
bool NXTTigerRasterRadioProfile(int profile,int state,int p,int q,
                               const uint8_t *background,int width,int height,uint8_t *rgb)
{
    if(profile<0 || profile>=sizeof(radio_geometry)/sizeof(radio_geometry[0]))return false;
    return checkbox_render(radio_geometry[profile],&radio_finish[profile][0][0],
                           &radio_visual[profile][0][0],2+(state!=0),p,q,background,width,height,rgb);
}

/* Choose the closest calibrated substrate palette for this indicator. */
bool NXTTigerChoiceLightBacking(const uint8_t *background,int count)
{
    unsigned total=0;
    for(int i=0;i<count;i++)total+=background[i];
    return total>=204u*(unsigned)count;
}

bool NXTTigerRasterRadio(int state,bool held,bool enabled,bool focused,bool active,int p,int q,
                        const uint8_t *background,int width,int height,uint8_t *rgb)
{
    int profile=(state!=0);
    if(!enabled)profile+=4;
    else if(!active)profile+=6;
    else if(held)profile+=2;
    else if(focused)profile+=8;
    if(enabled&&NXTTigerChoiceLightBacking(background,18*18)) {
        if(profile<4)profile+=10;
        else if(profile>=6)profile+=8;
    }
    return NXTTigerRasterRadioProfile(profile,state,p,q,background,width,height,rgb);
}
