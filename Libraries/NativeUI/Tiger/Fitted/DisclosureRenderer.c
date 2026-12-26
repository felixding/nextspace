#include "DisclosureRenderer.h"
#include "CapComposition.h"
#include "disclosure_cap_parameters.h"
#include <math.h>

bool NXTTigerDisclosureNaturalSize(int style,int size,int *width,int *height)
{
    if(size<0||size>2||!width||!height)return false;
    switch(style){
      case NXT_TIGER_DISCLOSURE: *width=*height=13;return true;
      case NXT_TIGER_ROUNDED_DISCLOSURE: *width=29;*height=26;return true;
      default:return false;
    }
}

bool NXTTigerOutlineLayout(double columnX,double columnWidth,double rowY,double extent,
    double spacingX,double spacingY,int level,double indentation,bool follows,NXTTigerOutlineGeometry *geometry)
{
    if(!geometry||!isfinite(columnX)||!isfinite(columnWidth)||!isfinite(rowY)||!isfinite(extent)||
       !isfinite(spacingX)||!isfinite(spacingY)||!isfinite(indentation)||level<0||columnWidth<=0||extent<=0)return false;
    double advance=trunc(fmax(indentation,0))*(level+1),marker=fmin(columnWidth,12);
    double height=fmax(0,extent-spacingY),top=rowY+floor(spacingY/2);
    double contentWidth=columnWidth-advance;
    geometry->content=(NXTTigerDisclosureRect){columnX+advance+(contentWidth>0?floor(spacingX/2):0),
        contentWidth>0?top:rowY,contentWidth,contentWidth>0?height:extent};
    geometry->indicator=(NXTTigerDisclosureRect){0,0,0,0};
    if(!follows||advance<=columnWidth)
        geometry->indicator=(NXTTigerDisclosureRect){columnX+2+(follows?advance-marker:0),top,marker,height};
    return true;
}

static const NXTTigerCapProfile *triangle_face(bool expanded,bool enabled,bool held)
{
    if(!enabled)return &disclosure_triangle_disabled;
    if(held)return &disclosure_triangle_pressed;
    return expanded?&disclosure_triangle_open:&disclosure_triangle_closed;
}

static const NXTTigerCapProfile *triangle_focus(bool expanded,bool held,int tint)
{
    if(tint==6){
        if(held)return &disclosure_triangle_pressed_focus_graphite;
        return expanded?&disclosure_triangle_open_focus_graphite:&disclosure_triangle_closed_focus_graphite;
    }
    if(held)return &disclosure_triangle_pressed_focus_blue;
    return expanded?&disclosure_triangle_open_focus_blue:&disclosure_triangle_closed_focus_blue;
}

static const NXTTigerCapProfile *rounded_face(int tint,bool enabled,bool held)
{
    if(!enabled)return &disclosure_rounded_inactive_disabled;
    switch(tint){
      case 1:return held?&disclosure_rounded_blue_held:&disclosure_rounded_blue_idle;
      case 6:return held?&disclosure_rounded_graphite_held:&disclosure_rounded_graphite_idle;
      default:return held?&disclosure_rounded_inactive_held:&disclosure_rounded_inactive_idle;
    }
}

/* The enabled faces share a contour, including graphite, clear tint
 * and held state. Narrow allocations can bring the two caps within the
 * focus kernel's extent. Each of those contours has a measured small kernel. */
static const NXTTigerRoundedHalo *rounded_focus(int tint,int width)
{
    static const NXTTigerRoundedHalo *const compact[2][5]={
        {&disclosure_rounded_focus_blue_13,&disclosure_rounded_focus_blue_14,
         &disclosure_rounded_focus_blue_15,&disclosure_rounded_focus_blue_16,
         &disclosure_rounded_focus_blue_17},
        {&disclosure_rounded_focus_graphite_13,&disclosure_rounded_focus_graphite_14,
         &disclosure_rounded_focus_graphite_15,&disclosure_rounded_focus_graphite_16,
         &disclosure_rounded_focus_graphite_17}
    };
    if(width>=13&&width<=17)return compact[tint==6][width-13];
    return tint==6?&disclosure_rounded_focus_graphite:&disclosure_rounded_focus_blue;
}

bool NXTTigerRasterDisclosure(int style,int width,int height,int size,int tint,int cell_tint,
    bool enabled,bool active,bool expanded,bool held,bool focused,int p,int q,const uint8_t *background,uint8_t *rgb)
{
    if(width<=0||height<=0||width>4090||height>4090||size<0||size>2)return false;
    NXTTigerCapPlacement layers[3]={0};size_t count=0;
    if(style==NXT_TIGER_OUTLINE_DISCLOSURE){
        const NXTTigerCapProfile *marker=expanded?
            (held?&disclosure_triangle_open_held:&disclosure_triangle_open):
            (held?&disclosure_triangle_closed_held:&disclosure_triangle_closed);
        int x=(int)ceil((width-13)/2.);
        int y=height>=13?(int)ceil((height-13)/2.):(int)floor((height-13)/2.);
        layers[count++]=(NXTTigerCapPlacement){.profile=marker,.x=x,.y=y,.width=13};
        return NXTTigerRasterCapLayers(layers,count,width,height,p,q,background,rgb);
    }
    const int pad=3;
    focused=focused&&enabled&&active;
    if(style==NXT_TIGER_DISCLOSURE){
        const NXTTigerCapProfile *face=triangle_face(expanded,enabled,held);
        int x=(int)floor((width-13)/2.),y=(int)floor((height-13)/2.);
        layers[count++]=(NXTTigerCapPlacement){.profile=face,.x=x+pad,.y=y+pad,.width=13};
        if(focused){
            const NXTTigerCapProfile *ring=triangle_focus(expanded,held,tint);
            layers[count++]=(NXTTigerCapPlacement){.profile=ring,.x=x,.y=y,.width=19};
        }
    }else if(style==NXT_TIGER_ROUNDED_DISCLOSURE){
        int faceTint=enabled&&active?(cell_tint?cell_tint:tint):7;
        const NXTTigerCapProfile *face=rounded_face(faceTint,enabled,held);
        const NXTTigerRoundedHalo *halo=focused?rounded_focus(tint,width):NULL;
        int y=(int)floor((height-26)/2.)+pad;
        layers[count++]=(NXTTigerCapPlacement){.profile=face,.x=pad,.y=y,.width=width,.halo=halo,
            .halo_inset=halo?pad:0};
        const NXTTigerCapProfile *glyph=expanded?
            (enabled?&disclosure_arrow_up:&disclosure_arrow_up_disabled):
            (enabled?&disclosure_arrow_down:&disclosure_arrow_down_disabled);
        int ax=(int)floor((width-9)/2.)+pad;
        int ay=(int)ceil((height-6)/2.)-1+pad;
        layers[count++]=(NXTTigerCapPlacement){.profile=glyph,.x=ax,.y=ay,.width=9};
    }else return false;
    return NXTTigerRasterCapLayers(layers,count,width+2*pad,height+2*pad,p,q,background,rgb);
}
