#include "RoundedLayer.h"
#include <string.h>
#include <rounded_models.h>

const NXTTigerRoundedModel *NXTTigerRoundedForTitle(const char *title)
{
    for(size_t i=0;title&&i<sizeof(rounded_models)/sizeof(*rounded_models);i++)
        if(strcmp(title,rounded_models[i].title)==0)return rounded_models+i;
    return NULL;
}
const NXTTigerRoundedVariant *NXTTigerRoundedVariantNamed(const NXTTigerRoundedModel *model,const char *name)
{
    for(size_t i=0;model&&name&&i<model->variant_count;i++)
        if(strcmp(name,model->variants[i].name)==0)return model->variants+i;
    return NULL;
}
