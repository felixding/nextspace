#ifndef NXT_TIGER_COMBO_RENDERER_H
#define NXT_TIGER_COMBO_RENDERER_H
#include <stdbool.h>
#include <stdint.h>

typedef struct {
    double text_width, text_top, text_height;
    double button_x, button_width, button_top, button_height;
} NXTTigerComboGeometry;

/* The original text bounds, independent of the arrow's image bounds. */
bool NXTTigerComboLayout(int size,double width,double height,NXTTigerComboGeometry *);
int NXTTigerComboNaturalHeight(int size);

/* The complete box, including the three-point focus drawing allowance. */
bool NXTTigerRasterComboBox(int width,int height,int size,int tint,int focusTint,
    bool enabled,bool editable,bool held,bool bordered,bool active,bool focused,bool flipped,
    int caret_x,int caret_y,int caret_height,int p,int q,const uint8_t *background,uint8_t *rgb);
#endif
