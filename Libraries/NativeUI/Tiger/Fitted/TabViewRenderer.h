#ifndef NXT_TIGER_TAB_VIEW_RENDERER_H
#define NXT_TIGER_TAB_VIEW_RENDERER_H

#include <stdbool.h>
#include <stdint.h>

typedef struct { int x,y,width,height; } NXTTigerPaneRect;
typedef struct { NXTTigerPaneRect hit,label; } NXTTigerPaneSlot;

enum { NXT_PANE_REGULAR, NXT_PANE_SMALL, NXT_PANE_MINI };
enum { NXT_PANE_TOP, NXT_PANE_LEFT, NXT_PANE_BOTTOM, NXT_PANE_RIGHT,
       NXT_PANE_BEZEL, NXT_PANE_LINE, NXT_PANE_BORDERLESS };

/*
 * The caller supplies each caption's measured full and minimum logical
 * width (including the cell's four-point text padding), fitted caption
 * index, and enabled state. These four integers are also the declarative
 * fixture input. The renderer and stock view use the same slot allocation.
 */
enum { NXT_PANE_FULL, NXT_PANE_MINIMUM, NXT_PANE_CAPTION, NXT_PANE_ENABLED,
       NXT_PANE_TAB_FIELDS };

int NXTTigerPaneLabelHeight(int size);
int NXTTigerPaneLabelBaseline(int size);
NXTTigerPaneRect NXTTigerPaneContent(int width,int height,int type,int size);
NXTTigerPaneRect NXTTigerPaneBorder(int width,int height,int type,int size);
void NXTTigerPaneMinimumSize(int type,int size,int count,const int *tabs,
                            int *width,int *height);
bool NXTTigerPaneLayout(int width,int height,int type,int size,bool truncated,
                        int count,const int *tabs,NXTTigerPaneSlot *slots);
enum { NXT_PANE_FIXED_TEXT=3 };
int NXTTigerPaneCaptionIndex(int style,const char *title);
double NXTTigerPaneCaptionWidth(int size,const char *title);

/* Draw the complete stock bezel, selectors and numeric-fitted captions in
 * the actual AppKit order over the supplied parent backing. Arbitrary page
 * content and app-owned caption fonts are painted by the native views. */
/* A negative paper color encodes the first logical row's pattern phase as
 * -(phase + 1). Nonnegative colors are application-supplied 24-bit RGB. */
/* committedFrom is the previously selected index on a keyboard commit or -1.
 * windowPaper is the optional, independently painted window background at
 * the same logical allocation as background, including its padding.
 * previous is optional. Supply a complete device frame only for a change
 * of press, selection or focus with the same layout, scale and backing. */
bool NXTTigerRasterPane(int width,int height,int type,int size,int tint,int focusTint,bool active,
                        bool truncated,bool drawsBackground,int color,int padding,
                        int selected,int pressed,int focused,int count,const int *tabs,
                        int committedFrom,const uint8_t *windowPaper,
                        int p,int q,const uint8_t *background,const uint8_t *previous,uint8_t *rgb);
#endif
