#include "AreaRenderer.h"
#include "RectComposition.h"
#include "area_rect_parameters.h"

bool NXTTigerRasterTextArea(int width,int height,bool track,int caretX,int caretY,
    int p,int q,const uint8_t *background,uint8_t *rgb)
{
    if(width<18||height<3)return false;
    NXTTigerRectPlacement layers[]={
        {&area_paper,0,0,width,height,false},
        {&area_top,0,0,width,1,false},
        {&area_edge,0,1,1,height-1,false},
        {&area_edge,width-1,1,1,height-1,false},
        {&area_edge,1,height-1,width-2,1,false},
        {&area_track,width-16,1,15,height-2,false},
        {&area_caret,caretX,caretY,1,16,false}
    };
    size_t count=5;
    if(track)count++;
    if(caretX>=1&&caretX<width-(track?16:1)&&caretY>=1&&caretY<height-1){
        if(caretY+16>height-1)layers[6].height=height-1-caretY;
        if(!track)layers[5]=layers[6];
        count++;
    }
    return NXTTigerRasterRectLayers(layers,count,width,height,p,q,background,rgb);
}
