/* Reuse the independent vector caption rasterizer for another caption. */
#include "ProceduralCaption.c"
#define caption_gamma color_gamma
#define segments color_segments
#define glyph_ends color_glyph_ends
#include "color_caption.h"
#undef caption_gamma
#undef segments
#undef glyph_ends

bool render_color_caption(uint8_t *remaining,int width,int height,double scale)
{
    return render_caption(remaining,width,height,scale,0,0,color_segments,
        sizeof(color_segments)/sizeof(color_segments[0]),color_glyph_ends,
        sizeof(color_glyph_ends)/sizeof(color_glyph_ends[0]),color_gamma);
}

/* Development-time comparison of a candidate independent vector outline.
 * The normal generated renderer uses the frozen color_caption.h above. */
bool color_compare_outline(uint8_t *remaining,int width,int height,double gamma,
                           const double *values,int segment_count,const int *limits,int glyph_count)
{
    if(segment_count<=0||glyph_count<=0||!values||!limits)return false;
    Segment *outline=malloc((size_t)segment_count*sizeof(*outline));
    size_t *ends=malloc((size_t)glyph_count*sizeof(*ends));
    if(!outline||!ends){free(outline);free(ends);return false;}
    for(int i=0;i<segment_count;i++) {
        const double *v=values+7*i;
        outline[i]=(Segment){{v[0],v[1]},{v[2],v[3]},{v[4],v[5]},v[6]!=0};
    }
    for(int i=0;i<glyph_count;i++)ends[i]=limits[i];
    bool ok=render_caption(remaining,width,height,1.,0,0,outline,segment_count,ends,glyph_count,gamma);
    free(outline);free(ends);return ok;
}
