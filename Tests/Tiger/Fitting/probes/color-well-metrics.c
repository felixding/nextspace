#include "../../../../Libraries/NativeUI/Tiger/Fitted/ColorWellRenderer.h"
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

static double elapsed_seconds(struct timespec start, struct timespec end)
{
    return end.tv_sec-start.tv_sec+(end.tv_nsec-start.tv_nsec)/1.e9;
}

int main(void)
{
    enum { width=44, height=23, iterations=40 };
    uint8_t background[width*height*3];memset(background,237,sizeof(background));
    uint8_t expected[4*width*height*3],actual[sizeof(expected)];
    int ratios[][2]={{1,1},{5,4},{3,2},{7,4},{2,1}};
    assert(NXTTigerColorWellInset(true)==5 && NXTTigerColorWellInset(false)==2);
    assert(NXTTigerColorWellExterior(true,true)==4 && NXTTigerColorWellExterior(false,true)==0);
    for(unsigned i=0;i<sizeof(ratios)/sizeof(ratios[0]);i++){
        int p=ratios[i][0],q=ratios[i][1];int w=(width*p+q-1)/q,h=(height*p+q-1)/q;
        size_t length=(size_t)w*h*3;
        assert(NXTTigerRasterColorWell(width,height,true,true,false,false,false,false,0,0,0,255,true,true,p,q,background,expected));
        assert(NXTTigerRasterColorWell(width,height,true,true,false,false,false,false,0,0,0,255,true,true,p*2,q*2,background,actual));
        assert(!memcmp(expected,actual,length));
        struct timespec start,end;clock_gettime(CLOCK_MONOTONIC,&start);
        for(int j=0;j<iterations;j++)
            assert(NXTTigerRasterColorWell(width,height,true,true,false,false,false,false,0,0,0,255,true,true,p,q,background,actual));
        clock_gettime(CLOCK_MONOTONIC,&end);
        assert(!memcmp(expected,actual,length));
        printf("%d/%d %dx%d: %.3f ms/draw over %d identical renderer draws\n",p,q,w,h,
            1000*elapsed_seconds(start,end)/iterations,iterations);
    }
    return 0;
}
