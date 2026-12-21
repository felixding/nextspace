/* i386 data and calling convention shared by the native Tiger translations. */
#include <math.h>
#include <setjmp.h>
#include <stdint.h>
#include <string.h>

typedef uint8_t U1; typedef int8_t S1;
typedef uint16_t U2; typedef int16_t S2;
typedef uint32_t U4; typedef int32_t S4;
typedef uint64_t U8; typedef int64_t S8;
typedef __uint128_t U16; typedef __int128_t S16;
#define ACCESS(N,TYPE) \
    static inline TYPE r##N(const U1 *p) { TYPE x=0; memcpy(&x,p,N); return x; } \
    static inline void w##N(U1 *p,TYPE x) { memcpy(p,&x,N); }
ACCESS(1,U1) ACCESS(2,U2) ACCESS(4,U4) ACCESS(8,U8) ACCESS(10,U16) ACCESS(16,U16)

static inline float fp4(U4 x) { float y; memcpy(&y,&x,4); return y; }
static inline double fp8(U8 x) { double y; memcpy(&y,&x,8); return y; }
static inline U4 bits4(float f) { U4 x; memcpy(&x,&f,4); return x; }
static inline U8 bits8(double f) { U8 x; memcpy(&x,&f,8); return x; }
/* The x87 values crossing the font ABI are promoted binary32/64 values. */
static inline U16 bits10(double value) {
    U16 sign=(U16)(signbit(value)!=0)<<79;
    if (value==0) return sign;
    if (!isfinite(value)) return sign | ((U16)0x7fff<<64) | ((U16)(isnan(value)?3:2)<<62);
    int exponent;
    double mantissa=frexp(fabs(value),&exponent);
    return sign | ((U16)(exponent+16382)<<64) | (U8)ldexp(mantissa,64);
}
static inline double fp10(U16 raw) {
    unsigned exp=(raw>>64)&0x7fff;
    U8 fraction=(U8)raw;
    double value = exp==0x7fff ? (fraction==(1ULL<<63) ? INFINITY : NAN)
                               : ldexp((double)fraction,(int)(exp?exp:1)-16383-63);
    return raw>>79 ? -value : value;
}

/* Only data is mapped here. All control flow is compiled into native functions. */
#ifdef TIGER_SCROLLER_RUNTIME
static _Thread_local U1 *mem, *regs;
static _Thread_local int (*service)(U4);
static _Thread_local jmp_buf *unwind;
static _Thread_local U4 missing;
static void dispatch(U4 address);
static void host(U4 address) {
    if (!service(address)) { missing=address; longjmp(*unwind,1); }
}
static U4 invoke(U4 address) {
    jmp_buf frame;
    jmp_buf *previous = unwind;
    unwind = &frame;
    U4 failure = 0;
    if (setjmp(frame))
        failure = missing;
    else
        dispatch(address);
    unwind = previous;
    return failure;
}
#else
#ifdef TIGER_CAPTION_RUNTIME
#define TIGER_RUNTIME_LINKAGE static
#else
#define TIGER_RUNTIME_LINKAGE
#endif
TIGER_RUNTIME_LINKAGE U1 *mem;
TIGER_RUNTIME_LINKAGE U1 regs[8192];
TIGER_RUNTIME_LINKAGE int (*service)(U4);
static jmp_buf unwind;
static U4 missing;
static void dispatch(U4 address);
static void host(U4 address) {
    if (!service(address)) { missing=address; longjmp(unwind,1); }
}
TIGER_RUNTIME_LINKAGE U4 invoke(U4 address) {
    if (setjmp(unwind)) return missing;
    dispatch(address);
    return 0;
}
#undef TIGER_RUNTIME_LINKAGE
#endif

#if defined(TIGER_SCROLLER_RUNTIME) || defined(TIGER_CAPTION_RUNTIME)
static
#endif
void push_real(double value) {
    memmove(regs+4368,regs+4352,7*16);
    w10(regs+4352,bits10(value));
}
