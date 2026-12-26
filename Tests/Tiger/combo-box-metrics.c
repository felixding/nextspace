#include "../../Libraries/NativeUI/Tiger/Fitted/ComboRenderer.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>

static void expect(double actual,double expected)
{
    assert(fabs(actual-expected)<1e-10);
}

int main(void)
{
    const int width[]={17,16,15},margin[]={3,2,0},top[]={2,1,1};
    const int inset[]={4,3,3},height[]={26,22,18},arrow[]={23,19,15};
    const double allocations[]={25,62,72.125,119.49,119.5,119.75,120,197,279,290};
    const double heights[]={16,18,21,22,25,26,33,42.5};
    NXTTigerComboGeometry g;
    int cases=0;
    for(int size=0;size<3;size++){
        assert(NXTTigerComboNaturalHeight(size)==height[size]);
        for(size_t i=0;i<sizeof(allocations)/sizeof(*allocations);i++)
            for(size_t j=0;j<sizeof(heights)/sizeof(*heights);j++){
                double w=allocations[i],h=heights[j],split=w-width[size]-margin[size];
                assert(NXTTigerComboLayout(size,w,h,&g));
                expect(g.text_width,floor(split+.5));expect(g.text_top,top[size]);expect(g.text_height,h-inset[size]);
                expect(g.button_x,split);expect(g.button_width,width[size]);expect(g.button_top,top[size]);expect(g.button_height,arrow[size]);
                cases++;
            }
    }
    assert(!NXTTigerComboLayout(-1,120,26,&g));assert(!NXTTigerComboLayout(3,120,26,&g));
    assert(!NXTTigerComboLayout(0,NAN,26,&g));assert(!NXTTigerComboLayout(0,120,INFINITY,&g));
    assert(!NXTTigerComboLayout(0,120,26,NULL));assert(!NXTTigerComboNaturalHeight(-1));assert(!NXTTigerComboNaturalHeight(3));
    printf("%d stock combo geometry allocations matched, including fractional text and arrow boundaries\n",cases);
}
