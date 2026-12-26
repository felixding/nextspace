#include "TokenRenderer.h"
#include "CapComposition.h"
#include "token_cap_parameters.h"
#include "token_caption_layers.h"
#include <stdlib.h>
#include <string.h>

typedef struct {
    const NXTTigerCapProfile *square,*round,*left,*right;
} Stroke;

typedef struct {
    Stroke outer,inner;
} TokenMaterials;

#define TOKEN_STROKE(height,part) { &token_token_##height##_##part##_square, \
    &token_token_##height##_##part##_round, &token_token_##height##_##part##_left, \
    &token_token_##height##_##part##_right }
static const TokenMaterials materials[]={
    {TOKEN_STROKE(17,outer),TOKEN_STROKE(17,inner)},
    {TOKEN_STROKE(14,outer),TOKEN_STROKE(14,inner)},
    {TOKEN_STROKE(11,outer),TOKEN_STROKE(11,inner)}
};
#undef TOKEN_STROKE

/* One uniform color per original stroke. The fitted profiles contain only
 * area coverage, so geometry is shared by the normal, hover and selection inks. */
static const uint8_t outer_ink[][3]={{164,189,236},{109,149,224},{89,139,236}};
static const uint8_t inner_ink[][3]={{222,231,248},{187,206,241}};

static NXTTigerCapPlacement colored_stroke(const NXTTigerCapProfile *profile,int width,
    const uint8_t ink[3])
{
    return (NXTTigerCapPlacement){.profile=profile,.width=width,.straight_ink=true,
        .ink={ink[0],ink[1],ink[2]}};
}

static void place_stroke(NXTTigerCapPlacement *layers,size_t *count,const Stroke *stroke,
    int width,int joined,const uint8_t ink[3])
{
    layers[(*count)++]=colored_stroke(joined?stroke->round:stroke->square,width,ink);
    if(joined==1||joined==2)
        layers[(*count)++]=colored_stroke(joined==1?stroke->right:stroke->left,width,ink);
}

const NXTTigerCaptionModel *NXTTigerTokenCaptionModel(const char *title,int height)
{
    for(size_t i=0;title&&i<sizeof(token_caption_models)/sizeof(*token_caption_models);i++)
        if(token_caption_models[i].height==height&&!strcmp(token_caption_models[i].title,title))
            return token_caption_models+i;
    return NULL;
}

bool NXTTigerRasterTokenAttachmentWithCaption(int width,int height,int state,int joined,bool menu,
    const NXTTigerCaptionModel *caption,int p,int q,const uint8_t *background,uint8_t *rgb)
{
    int size=height==17?0:height==14?1:height==11?2:-1;
    if(size<0||width<33||width>4090||state<0||state>2||joined<0||joined>3)return false;
    const TokenMaterials *m=&materials[size];
    NXTTigerCapPlacement layers[5];
    size_t count=0;
    place_stroke(layers,&count,&m->outer,width,joined,outer_ink[state]);
    if(state!=2)place_stroke(layers,&count,&m->inner,width,joined,inner_ink[state]);
    if(menu&&state&&joined==3)
        layers[count++]=(NXTTigerCapPlacement){.profile=height==14?&token_token_menu_arrow_small:&token_token_menu_arrow,
            .x=width-15,.y=height==14?5:(height-2)/2,.width=9};
    NXTTigerCapCaption placement={.model=caption,.x=18,.y=height==17?1:0,.ink=state==2?255:0};
    return NXTTigerRasterCapLayersWithCaptions(layers,count,caption?&placement:NULL,
        caption?1:0,width,height,p,q,background,rgb);
}

bool NXTTigerRasterTokenAttachment(int width,int height,int state,int joined,bool menu,
    int p,int q,const uint8_t *background,uint8_t *rgb)
{
    return NXTTigerRasterTokenAttachmentWithCaption(width,height,state,joined,menu,NULL,p,q,background,rgb);
}

typedef struct {
    const NXTTigerCapProfile *top,*middle,*bottom;
} RectangleCaps;

static const RectangleCaps field[]={
    {&token_field_normal_top,&token_field_normal_middle,&token_field_normal_bottom},
    {&token_field_dim_top,&token_field_dim_middle,&token_field_dim_bottom}
};
static const RectangleCaps focus[]={
    {&token_field_focus_blue_top,&token_field_focus_blue_middle,&token_field_focus_blue_bottom},
    {&token_field_focus_graphite_top,&token_field_focus_graphite_middle,&token_field_focus_graphite_bottom}
};

static void place_rect(NXTTigerCapPlacement *layers,size_t *count,const RectangleCaps *shape,
                       int x,int y,int width,int height)
{
    int first=shape->top->height,last=shape->bottom->height;
    layers[(*count)++]=(NXTTigerCapPlacement){.profile=shape->top,.x=x,.y=y,.width=width};
    for(int row=first;row<height-last;row++)
        layers[(*count)++]=(NXTTigerCapPlacement){.profile=shape->middle,.x=x,.y=y+row,.width=width};
    layers[(*count)++]=(NXTTigerCapPlacement){.profile=shape->bottom,.x=x,.y=y+height-last,.width=width};
}

bool NXTTigerRasterTokenField(int width,int height,bool enabled,bool editable,int tint,
    int caretX,int caretY,int caretHeight,int p,int q,const uint8_t *background,uint8_t *rgb)
{
    if(width<6||height<6||width>4090||height>4090||caretHeight<0||caretHeight>height)return false;
    size_t capacity=(size_t)3*height+12,count=0;
    NXTTigerCapPlacement *layers=calloc(capacity,sizeof(*layers));
    if(!layers)return false;
    place_rect(layers,&count,&field[!enabled||!editable],3,3,width,height);
    if(tint)place_rect(layers,&count,&focus[tint==6],0,0,width+6,height+6);
    if(caretHeight&&caretX>=3&&caretX<width+3&&caretY>=3&&caretY+caretHeight<=height+3)
        for(int row=0;row<caretHeight;row++)
            layers[count++]=(NXTTigerCapPlacement){.profile=&token_field_caret,.x=caretX,.y=caretY+row,.width=1};
    bool result=NXTTigerRasterCapLayers(layers,count,width+6,height+6,p,q,background,rgb);
    free(layers);
    return result;
}

bool NXTTigerRasterTokenControl(int mode,int width,int height,int state,int joined,bool menu,
    bool enabled,bool editable,int tint,int caretX,int caretY,int caretHeight,
    const char *caption,int p,int q,const uint8_t *background,uint8_t *rgb)
{
    if(mode==1)return NXTTigerRasterTokenAttachment(width,height,state,joined,menu,p,q,background,rgb);
    if(mode==2){
        const NXTTigerCaptionModel *model=NXTTigerTokenCaptionModel(caption,height);
        return model&&model->width+32==width&&NXTTigerRasterTokenAttachmentWithCaption(width,height,
            state,joined,menu,model,p,q,background,rgb);
    }
    if(mode==0)return NXTTigerRasterTokenField(width,height,enabled,editable,tint,caretX,caretY,caretHeight,p,q,background,rgb);
    return false;
}
