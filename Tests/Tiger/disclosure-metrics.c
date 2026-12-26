#include "../../Libraries/NativeUI/Tiger/Fitted/DisclosureRenderer.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static void equal_rect(NXTTigerDisclosureRect actual,NXTTigerDisclosureRect expected)
{
    assert(fabs(actual.x-expected.x)<1e-8);
    assert(fabs(actual.y-expected.y)<1e-8);
    assert(fabs(actual.width-expected.width)<1e-8);
    assert(fabs(actual.height-expected.height)<1e-8);
}

int main(void)
{
    for(int size=0;size<3;size++){
        int w,h;
        assert(NXTTigerDisclosureNaturalSize(NXT_TIGER_DISCLOSURE,size,&w,&h)&&w==13&&h==13);
        assert(NXTTigerDisclosureNaturalSize(NXT_TIGER_ROUNDED_DISCLOSURE,size,&w,&h)&&w==29&&h==26);
        assert(!NXTTigerDisclosureNaturalSize(0,size,&w,&h));
    }
    NXTTigerOutlineGeometry g;
    const double heights[]={17.,22.,17.,10.};
    const double spacing[]={2.,0.,3.,1.};
    const double widths[]={130.,130.,10.,19.};
    const double indentation[]={12.,16.,26.};
    int geometries=0;
    for(int i=0;i<3;i++)for(int level=0;level<3;level++)
        for(int follows=0;follows<2;follows++)for(int j=0;j<4;j++){
            double advance=(level+1)*indentation[i],extent=heights[j]+spacing[j];
            double marker=fmin(widths[j],12.),top=extent+floor(spacing[j]/2);
            assert(NXTTigerOutlineLayout(40,widths[j],extent,extent,3,spacing[j],
                level,indentation[i],follows,&g));
            NXTTigerDisclosureRect indicator={40+2+(follows?advance-marker:0),top,marker,heights[j]};
            if(follows&&advance>widths[j])indicator=(NXTTigerDisclosureRect){0,0,0,0};
            equal_rect(g.indicator,indicator);
            double remaining=widths[j]-advance;
            NXTTigerDisclosureRect content={40+advance+(remaining>0),remaining>0?top:extent,
                remaining,remaining>0?heights[j]:extent};
            equal_rect(g.content,content);
            geometries++;
        }
    assert(NXTTigerOutlineLayout(0,100,0,19,3,2,1,16.9,true,&g));
    equal_rect(g.indicator,(NXTTigerDisclosureRect){22,1,12,17});
    assert(NXTTigerOutlineLayout(0,100,0,19,3,2,1,-3,false,&g));
    equal_rect(g.indicator,(NXTTigerDisclosureRect){2,1,12,17});
    assert(!NXTTigerOutlineLayout(0,100,0,19,3,2,-1,16,true,&g));
    assert(!NXTTigerOutlineLayout(0,100,0,19,3,2,0,NAN,true,&g));
    const int styles[]={0,5,14},ws[]={12,13,29},hs[]={17,13,26};
    for(int style=0;style<3;style++){
        int w=ws[style],h=hs[style],pad=styles[style]?3:0,lw=w+2*pad,lh=h+2*pad;
        size_t logical=(size_t)lw*lh*3,maxBytes=logical*4;
        uint8_t *background=malloc(logical),*one=malloc(maxBytes),*two=malloc(maxBytes);
        assert(background&&one&&two);
        for(size_t i=0;i<logical;i++)background[i]=(uint8_t)(112+i%103);
        for(int p=4;p<=8;p++){
            size_t device=(size_t)((lw*p+3)/4)*((lh*p+3)/4)*3;
            assert(NXTTigerRasterDisclosure(styles[style],w,h,0,1,0,true,true,true,true,true,p,4,background,one));
            assert(NXTTigerRasterDisclosure(styles[style],w,h,0,1,0,true,true,true,true,true,p*4,16,background,two));
            assert(memcmp(one,two,device)==0);
        }
        free(two);free(one);free(background);
    }
    printf("Six stock natural sizes, %d original outline layouts, narrow/fractional geometry and equivalent device scales passed.\n",geometries);
    return 0;
}
