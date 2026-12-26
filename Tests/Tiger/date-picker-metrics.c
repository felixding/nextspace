/* Native density and repeatability checks for the independent date picker layers. */
#include "../../Libraries/NativeUI/Tiger/Fitted/DatePickerRenderer.h"
#include "../../Libraries/NativeUI/Tiger/Fitted/SquareBezel.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

static double milliseconds(void)
{
    struct timespec now;clock_gettime(CLOCK_MONOTONIC,&now);
    return now.tv_sec*1000.+now.tv_nsec/1000000.;
}

static void backdrop(uint8_t *target,int width,int height)
{
    for(int y=0;y<height;y++)for(int x=0;x<width;x++){
        size_t i=3*((size_t)y*width+x);
        target[i]=(uint8_t)(96+(x*3+y*5)%140);
        target[i+1]=(uint8_t)(113+(x+y*3)%120);
        target[i+2]=(uint8_t)(142+(x*7+y)%105);
    }
}

int main(void)
{
    const int ratios[][2]={{1,1},{5,4},{3,2},{7,4},{2,1},{1,1}};
    for(size_t index=0;index<sizeof(ratios)/sizeof(*ratios);index++){
        int p=ratios[index][0],q=ratios[index][1];
        double started=milliseconds();
        for(int mark=0;mark<=NXTTigerDatePickerClockCenter;mark++){
            int side=mark==NXTTigerDatePickerClockCenter?8:12;
            uint8_t background[12*12*3],first[24*24*3],second[24*24*3];
            backdrop(background,side,side);
            int device=(side*p+q-1)/q;
            assert(NXTTigerRasterDatePickerMark(mark,p,q,background,first));
            assert(NXTTigerRasterDatePickerMark(mark,p*2,q*2,background,second));
            assert(!memcmp(first,second,(size_t)device*device*3));
        }
        double marks=milliseconds()-started;started=milliseconds();
        const double sizes[][2]={{77,17},{144,21},{138.5,148},{123.25,20.5}};
        for(size_t i=0;i<sizeof(sizes)/sizeof(*sizes);i++){
            double width=sizes[i][0],height=sizes[i][1];
            int bw=ceil(width)+8,bh=ceil(height)+8,w=(bw*p+q-1)/q,h=(bh*p+q-1)/q;
            size_t bytes=(size_t)w*h*3;
            uint8_t *background=malloc((size_t)bw*bh*3),*first=malloc(bytes),*second=malloc(bytes);
            assert(background&&first&&second);backdrop(background,bw,bh);
            assert(NXTTigerRasterSquareBezel(width,height,true,true,false,i==0,false,true,255,255,255,p,q,background,first));
            assert(NXTTigerRasterSquareBezel(width,height,true,true,false,i==0,false,true,255,255,255,p*2,q*2,background,second));
            assert(!memcmp(first,second,bytes));free(background);free(first);free(second);
        }
        double bezels=milliseconds()-started;started=milliseconds();
        int w=(122*p+q-1)/q,h=(123*p+q-1)/q;
        size_t bytes=(size_t)w*h*3;
        uint8_t clock_background[122*123*3],*first=malloc(bytes),*second=malloc(bytes);
        assert(first&&second);backdrop(clock_background,122,123);
        assert(NXTTigerRasterDatePickerClockFace(p,q,clock_background,first));
        double firstClock=milliseconds()-started;
        assert(NXTTigerRasterDatePickerClockFace(p*2,q*2,clock_background,second));
        assert(!memcmp(first,second,bytes));
        enum {repeats=40};
        started=milliseconds();
        for(int repeat=0;repeat<repeats;repeat++)
            assert(NXTTigerRasterDatePickerClockFace(p,q,clock_background,second));
        double repeatClock=(milliseconds()-started)/repeats;
        assert(!memcmp(first,second,bytes));
        /* Move the hands on the existing dial. A different angle must
         * affect the device backing at every supported density. */

        const double scale=(double)p/q;
        memcpy(second,first,bytes);
        assert(NXTTigerRasterDatePickerHands(0.,0.,0.,false,scale,61*scale,61.5*scale,w,h,second));
        assert(memcmp(second,first,bytes)!=0);
        assert(!memcmp(first,second,3*w));
        memcpy(first,second,bytes);
        assert(NXTTigerRasterDatePickerHands(0.,0.,3.141592653589793,true,scale,61*scale,61.5*scale,w,h,second));
        assert(memcmp(second,first,bytes)!=0);
        assert(!NXTTigerRasterDatePickerHands(0.,NAN,0.,false,scale,61*scale,61.5*scale,w,h,second));
        /* All bearings, cardinal directions and butt ends. A repaint at the
         * same angle must reproduce the device result over a fresh face. */
        assert(NXTTigerRasterDatePickerClockFace(p,q,clock_background,first));
        uint8_t *check=malloc(bytes);assert(check);
        for(int tick=0;tick<60;tick++){
            const double angle=tick*(2.*3.141592653589793/60.);
            const double minute=angle/60.+3.141592653589793;
            const double hour=minute/12.;
            memcpy(check,first,bytes);memcpy(second,first,bytes);
            assert(NXTTigerRasterDatePickerHands(hour,minute,angle,true,scale,61.*scale,61.5*scale,w,h,second));
            assert(NXTTigerRasterDatePickerHands(hour,minute,angle,true,scale,61.*scale,61.5*scale,w,h,check));
            assert(!memcmp(second,check,bytes));
            assert(memcmp(second,first,bytes));
        }
        free(check);
        free(first);free(second);
        printf("%d%% %s marks=%.3f ms (14), bezels=%.3f ms (8), clock first=%.3f ms, repeat=%.4f ms, deterministic\n",
               100*p/q,index==5?"return":"",marks,bezels,firstClock,repeatClock);
    }
    return 0;
}
