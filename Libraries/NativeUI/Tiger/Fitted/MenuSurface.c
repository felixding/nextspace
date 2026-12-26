#include "MenuSurface.h"
#include "PeriodicLayer.h"
#include "menu_periodic_layers.h"
#include "menu_caption_layers.h"
#include "token_context_caption_layers.h"
#include "CoverageTransfer.h"
#include "TranslucentSurface.h"
#include "menu_mark_coverage.h"
#include "hidpi/LayerRaster.h"
#include <math.h>
#include <stdlib.h>
#include <string.h>

static const NXTTigerCaptionModel *natural_caption(const char *title)
{
    for(size_t i=0;title&&i<sizeof(token_context_caption_models)/sizeof(token_context_caption_models[0]);i++)
        if(strcmp(token_context_caption_models[i].title,title)==0)return token_context_caption_models+i;
    return NULL;
}

int NXTTigerMenuNaturalCaptionWidth(const char *title)
{
    const NXTTigerCaptionModel *model=natural_caption(title);
    return model?model->width-2:0;
}

const NXTTigerCaptionModel *NXTTigerMenuCaption(const char *title)
{
    for(size_t i=0;title&&i<sizeof(menu_caption_models)/sizeof(menu_caption_models[0]);i++)
        if(strcmp(menu_caption_models[i].title,title)==0)return menu_caption_models+i;
    return natural_caption(title);
}

static int row_height(const NXTTigerMenuRow *row)
{
    return row->separator?NXTTigerMenuSeparatorHeight:NXTTigerMenuRowHeight;
}

int NXTTigerMenuHeight(const NXTTigerMenuRow *rows,size_t count)
{
    int height=2*NXTTigerMenuInset;
    for(size_t i=0;i<count;i++)height+=row_height(rows+i);
    return height;
}

typedef struct {
    int width,height;
    const NXTTigerMenuRow *rows;
    size_t count;
} MenuContext;

static bool paint_mask(uint8_t *surface,int width,int height,int scale,
                       const NXTTigerCaptionModel *model,int x,int y,
                       uint8_t red,uint8_t green,uint8_t blue,uint8_t opacity,
                       bool independentColor,const NXTTigerCoverageTransfer *transfer)
{
    if(!model)return true;
    uint8_t *mask=malloc((size_t)width*height);
    if(!mask)return false;
    memset(mask,255,(size_t)width*height);
    bool valid=NXTTigerDrawCaptionMask(mask,width,height,scale,x,y,model->outline,
                                     model->segment_count,model->ends,model->glyph_count,model->gamma);
    if(valid)for(size_t i=0;i<(size_t)width*height;i++) {
        uint8_t alpha=(uint8_t)((255-mask[i])*opacity/255);
        if(!alpha)continue;
        uint8_t *dest=surface+4*i;
        uint8_t color[4]={red,green,blue,255};
        for(int c=0;c<4;c++) {
            unsigned premul=transfer&&c<3?NXTTigerCoverageValue(transfer,alpha):color[c]*alpha/255;
            dest[c]=independentColor?(uint8_t)(dest[c]*(255-alpha)/255+premul):
                (uint8_t)((dest[c]*(255-alpha)+color[c]*alpha)/255);
        }
    }
    free(mask);
    return valid;
}

static bool draw(void *opaque,int scale,uint8_t *surface)
{
    MenuContext *m=opaque;
    int width=(m->width+2*NXTTigerMenuHorizontalShadow)*scale;
    int height=(m->height+NXTTigerMenuTopShadow+NXTTigerMenuBottomShadow)*scale;
    int left=NXTTigerMenuHorizontalShadow*scale,top=NXTTigerMenuTopShadow*scale;
    memset(surface,0,(size_t)width*height*4);
    for(int y=0;y<m->height*scale;y++) {
        double sy=(y+.5)/scale;
        uint8_t paper[4];NXTTigerPeriodicPixel(&menu_fill,m->height-sy,paper);
        for(int x=0;x<m->width*scale;x++)
            memcpy(surface+4*((size_t)(top+y)*width+left+x),paper,4);
    }
    int rowTop=NXTTigerMenuInset;
    const NXTTigerCaptionModel *mark=NXTTigerMenuCaption("\342\234\223");
    for(size_t i=0;i<m->count;i++) {
        const NXTTigerMenuRow *row=m->rows+i;
        int rh=row_height(row);
        int begin=top+rowTop*scale;
        for(int y=0;y<rh*scale;y++) {
            double yy=(y+.5)/scale;
            uint8_t overlay[4]={0,0,0,0};
            if(row->separator) {
                if(yy>=5&&yy<6)overlay[0]=overlay[1]=overlay[2]=overlay[3]=53;
                else if(yy>=6&&yy<7)overlay[3]=27;
            } else if(row->selected&&row->enabled)
                NXTTigerPeriodicPixel(&menu_selection,2-yy,overlay);
            for(int x=0;x<m->width*scale;x++) {
                uint8_t *dest=surface+4*((size_t)(begin+y)*width+left+x);
                if(row->selected&&row->enabled&&!row->separator)
                    for(int c=0;c<4;c++)dest[c]=overlay[c]+dest[c]*(255-overlay[3])/255;
                else NXTTigerCompositePixel(dest,overlay);
            }
        }
        if(!row->separator) {
            bool selected=row->selected&&row->enabled;
            uint8_t color=selected?255:0,opacity=row->enabled?255:102;
            if(!paint_mask(surface,width,height,scale,row->caption,NXTTigerMenuHorizontalShadow+20,
                           NXTTigerMenuTopShadow+rowTop,color,color,color,opacity,false,NULL))return false;
            if(row->checked) {
                uint8_t markGray=selected?255:89;
                if(!paint_mask(surface,width,height,scale,mark,NXTTigerMenuHorizontalShadow+5,
                               NXTTigerMenuTopShadow+rowTop+4,markGray,markGray,selected?255:90,
                               row->enabled?255:125,true,selected?&menu_mark_transfer:NULL))return false;
            }
        }
        rowTop+=rh;
    }
    return true;
}

bool NXTTigerRasterMenuPaper(int width,const NXTTigerMenuRow *rows,size_t count,int p,int q,uint8_t *rgba)
{
    if(width<1||!rows||!count||!rgba||count>1024)return false;
    MenuContext context={width,NXTTigerMenuHeight(rows,count),rows,count};
    int totalWidth=width+2*NXTTigerMenuHorizontalShadow;
    int totalHeight=context.height+NXTTigerMenuTopShadow+NXTTigerMenuBottomShadow;
    return NXTTigerRasterLayer(totalWidth,totalHeight,4,p,q,draw,&context,rgba);
}

/* A regular alpha-over fallback still includes the full geometric shadow
 * on backends without the combined compositor operation. */
bool NXTTigerRasterMenu(int width,const NXTTigerMenuRow *rows,size_t count,int p,int q,uint8_t *rgba)
{
    if(!NXTTigerRasterMenuPaper(width,rows,count,p,q,rgba))return false;
    int w=((width+2*NXTTigerMenuHorizontalShadow)*p+q-1)/q;
    int h=((NXTTigerMenuHeight(rows,count)+NXTTigerMenuTopShadow+NXTTigerMenuBottomShadow)*p+q-1)/q;
    size_t size=(size_t)w*h;
    uint8_t *alpha=malloc(size),*shadow=malloc(size);
    if(!alpha||!shadow){free(alpha);free(shadow);return false;}
    for(size_t i=0;i<size;i++)alpha[i]=rgba[4*i+3];
    NXTTigerShadowProfile profile={lround(16.*p/q),lround(8.*p/q),lround((double)p/q),800,64};
    bool valid=NXTTigerShadowMask(alpha,w,h,profile,shadow);
    if(valid)for(size_t i=0;i<size;i++)rgba[4*i+3]=alpha[i]+(shadow[i]*(255-alpha[i])+127)/255;
    free(alpha);free(shadow);return valid;
}
