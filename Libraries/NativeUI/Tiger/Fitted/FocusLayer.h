#ifndef NXT_TIGER_FOCUS_LAYER_H
#define NXT_TIGER_FOCUS_LAYER_H
#include "hidpi/LayerRaster.h"
#define NXT_FOCUS_MODES 24
#define NXT_FOCUS_FIELDS (NXT_FOCUS_MODES*NXT_FOCUS_MODES)
typedef struct {
    int width,height,inset_x,inset_y,core_width,core_height;
    double geometry[8]; /* center, half extents, corner radius, glow spread, strength, vertical offset */
    double colors[3];
    const double *finish,*visual;
} NXTTigerFocusModel;
/* The core draws into its own logical allocation at the requested integer grid. */
bool NXTTigerRasterFocus(const NXTTigerFocusModel *,NXTTigerLayerDraw,void *,int,int,const uint8_t *,uint8_t *);
int NXTTigerFocusFields(const NXTTigerFocusModel *,const uint8_t *,double *,double *);
#endif
