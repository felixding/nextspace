/* Layout and repeated native raster assertions for the shared stock search field. */
#include "../../Libraries/NativeUI/Tiger/Fitted/SearchRenderer.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

static double milliseconds(void)
{
    struct timespec now;
    clock_gettime(CLOCK_MONOTONIC, &now);
    return now.tv_sec * 1000. + now.tv_nsec / 1000000.;
}

int main(void)
{
    /* Original Intel AppKit layout replay covers these same dimensions,
     * text measurements, slot visibility and menu settings. */
    const double frames[][5] = {{12,8,21,15,3},{15,8,21,15,3},{15.25,9,24,19,3},
        {19,9,24,19,3},{19.5,10,25,22,4},{20,10,25,22,4},{21,10,25,22,4},{22,10,25,22,4},{28,10,25,22,4}};
    const double text[][2] = {{43.25,11},{42.875,11.25},{58.75,14},{66.125,15.25},{71.5,17}};
    const double widths[] = {12,38,120,175.5};
    int layouts=0;
    for(size_t i=0;i<sizeof(frames)/sizeof(*frames);i++){
        double height=frames[i][0],inset=frames[i][1],sw=frames[i][2],cw=frames[i][3],gap=frames[i][4];
        NXTTigerSearchRect find=NXTTigerSearchButtonRect(120,height,false),clear=NXTTigerSearchButtonRect(120,height,true);
        assert(find.x==0&&find.width==sw&&find.height==cw&&find.y==ceil((height-cw)/2));
        assert(clear.x==120-cw&&clear.width==cw&&clear.y==find.y&&clear.height==cw);
        for(size_t t=0;t<sizeof(text)/sizeof(*text);t++)for(size_t j=0;j<sizeof(widths)/sizeof(*widths);j++)
        for(int menu=0;menu<2;menu++)for(int slots=0;slots<4;slots++)for(int visible=0;visible<2;visible++){
            double tw=text[t][0],th=text[t][1],width=widths[j],center=(height-th)/2;
            double left=slots&1?sw-3+(menu?gap:-gap):inset,right=slots&2?cw-3:inset;
            NXTTigerSearchRect rect=NXTTigerSearchTextRect(width,height,th,slots&1,slots&2,menu);
            if(width-left-right<0)assert(rect.x==0&&rect.y==0&&rect.width==0&&rect.height==0);
            else assert(rect.x==left&&rect.y==((int)th&1?floor(center):ceil(center))&&rect.width==width-left-right&&rect.height==th);
            double naturalInset=th<=11?8:th<=15?9:10,naturalHeight=th<=11?15:th<=15?19:22;
            double expected=ceil(tw+4)+naturalInset+3;
            if(slots&1)expected+=fmax(0,sw-inset-3)+(menu?gap:0);
            if(slots&2)expected+=fmax(0,cw-inset-3);
            NXTTigerSearchSize size=NXTTigerSearchPreferred(height,tw,th,slots&1,slots&2,menu);
            assert(size.width==expected&&size.height==naturalHeight);layouts++;
        }
    }
    assert(layouts==2880);
    printf("%d stock search geometry cases agree with the replay contract.\n",layouts);
    static const int ratios[][2]={{1,1},{5,4},{3,2},{7,4},{2,1}};
    const int width=120,height=22,margin=NXTTigerSearchExterior(height),w=width+2*margin,h=height+2*margin;
    uint8_t *paper=malloc(w*h*3);assert(paper);memset(paper,237,w*h*3);
    for(size_t i=0;i<sizeof(ratios)/sizeof(*ratios);i++){
        int p=ratios[i][0],q=ratios[i][1],dw=(w*p+q-1)/q,dh=(h*p+q-1)/q;
        size_t bytes=(size_t)dw*dh*3;
        uint8_t *first=malloc(bytes),*next=malloc(bytes);assert(first&&next);
        assert(NXTTigerRasterSearchField(width,height,17,true,true,false,true,true,true,false,true,false,p,q,paper,first));
        double start=milliseconds();
        for(int pass=0;pass<8;pass++){
            assert(NXTTigerRasterSearchField(width,height,17,true,true,false,true,true,true,false,true,false,p,q,paper,next));
            assert(!memcmp(first,next,bytes));
        }
        assert(NXTTigerRasterSearchField(width,height,17,true,true,false,true,true,true,false,true,false,p*4,q*4,paper,next));
        assert(!memcmp(first,next,bytes));
        printf("%d%% native %dx%d, repeat and equivalent ratio identical, %.3f ms per uncached raster\n",100*p/q,dw,dh,(milliseconds()-start)/9);
        free(first);free(next);
    }
    free(paper);
    return 0;
}
