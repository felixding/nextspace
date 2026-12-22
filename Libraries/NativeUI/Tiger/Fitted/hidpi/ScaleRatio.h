/* Canonical rational density for deterministic native control rasterizers. */
#ifndef NXT_TIGER_SCALE_RATIO_H
#define NXT_TIGER_SCALE_RATIO_H
static inline void NXTTigerReduceScale(int *numerator,int *denominator)
{
    int a=*numerator,b=*denominator;
    while(b){int remainder=a%b;a=b;b=remainder;}
    if(a>0){*numerator/=a;*denominator/=a;}
}
#endif
