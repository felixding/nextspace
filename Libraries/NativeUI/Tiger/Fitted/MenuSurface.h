#ifndef NXT_TIGER_MENU_SURFACE_H
#define NXT_TIGER_MENU_SURFACE_H
#include "CaptionLayer.h"
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

enum { NXTTigerMenuHorizontalShadow = 16, NXTTigerMenuTopShadow = 8,
       NXTTigerMenuBottomShadow = 24, NXTTigerMenuInset = 4,
       NXTTigerMenuRowHeight = 19, NXTTigerMenuSeparatorHeight = 12 };
typedef struct {
    const NXTTigerCaptionModel *caption;
    bool selected,checked,enabled,separator;
} NXTTigerMenuRow;
const NXTTigerCaptionModel *NXTTigerMenuCaption(const char *);
int NXTTigerMenuNaturalCaptionWidth(const char *);
int NXTTigerMenuHeight(const NXTTigerMenuRow *,size_t);
bool NXTTigerRasterMenuPaper(int,const NXTTigerMenuRow *,size_t,int,int,uint8_t *);
bool NXTTigerRasterMenu(int,const NXTTigerMenuRow *,size_t,int,int,uint8_t *);
#endif
