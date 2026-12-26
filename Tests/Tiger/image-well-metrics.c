#include "../../Libraries/NativeUI/Tiger/Fitted/ImageWellRenderer.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>

static void equal_rect(NXTTigerImageWellRect actual,NXTTigerImageWellRect expected)
{
    assert(fabs(actual.x-expected.x)<1e-8);
    assert(fabs(actual.y-expected.y)<1e-8);
    assert(fabs(actual.width-expected.width)<1e-8);
    assert(fabs(actual.height-expected.height)<1e-8);
}

int main(void)
{
    const int minimum[5][2]={{0,0},{6,6},{18,21},{4,4},{4,4}};
    const int inset[5][4]={{0,0,0,0},{1,2,2,1},{8,8,8,8},{2,2,2,2},{2,2,2,2}};
    const double horizontal[9]={.5,.5,0,1,0,.5,0,1,1};
    const double vertical[9]={.5,1,1,1,.5,0,0,0,.5};
    const double images[2][2]={{23,17},{103,67}};
    NXTTigerImageWellRect frame={7,11,72,52};
    for(int style=0;style<5;style++){
        int w,h;NXTTigerImageWellMinimumSize(style,&w,&h);
        assert(w==minimum[style][0]&&h==minimum[style][1]);
        for(int flip=0;flip<2;flip++){
            int left=inset[style][0],bottom=inset[style][flip?3:1];
            NXTTigerImageWellRect content={frame.x+left,frame.y+bottom,
                frame.width-left-inset[style][2],frame.height-inset[style][1]-inset[style][3]};
            equal_rect(NXTTigerImageWellContentRect(frame,style,flip),content);
            for(int mode=0;mode<3;mode++)for(int align=0;align<9;align++)for(int image=0;image<2;image++){
                double iw=images[image][0],ih=images[image][1];
                if(mode==0){double ratio=fmin(1.,fmin(content.width/iw,content.height/ih));iw*=ratio;ih*=ratio;}
                if(mode==1){iw=content.width;ih=content.height;}
                double x=content.x+horizontal[align]*(content.width-iw);
                double y=content.y+(flip?1-vertical[align]:vertical[align])*(content.height-ih);
                NXTTigerImageWellRect expected={floor(x+.5),flip?floor(y+ih+.5)-ih:floor(y+.5),iw,ih};
                equal_rect(NXTTigerImageWellImageRect(content,images[image][0],images[image][1],mode,align,flip),expected);
            }
        }
    }
    puts("Verified image-well minimum, content and image placement across five frames, nine alignments and three Tiger scaling modes.");
    return 0;
}
