#include "SearchRenderer.h"
#include "CapComposition.h"
#include "search_cap_parameters.h"
#include <math.h>

/* The native search/cancel hit geometry is selected by the field height,
 * independently of the control's font and its own controlSize property. */
typedef struct {
    int buttonHeight, searchWidth, clearWidth, inset, menuGap;
} SearchGeometry;

static const SearchGeometry geometry[] = {
    {15, 21, 15, 8, 3}, {19, 24, 19, 9, 3}, {22, 25, 22, 10, 4}
};

static int size_index(double height)
{
    return height <= 15 ? 0 : height <= 19 ? 1 : 2;
}

static int bezel_height(double height)
{
    return height <= 15 ? 15 : height <= 19 ? 19 : height <= 20 ? 20 : 22;
}

int NXTTigerSearchExterior(int height)
{
    /* Only the shortest nonintrinsic allocations need more room for the
     * centered bezel and its three-point focus exterior. */
    return bezel_height(height) - height > 2 ? 6 : 4;
}

NXTTigerSearchRect NXTTigerSearchButtonRect(double width, double height, bool clear)
{
    const SearchGeometry *g = &geometry[size_index(height)];
    double buttonWidth = clear ? g->clearWidth : g->searchWidth;
    return (NXTTigerSearchRect){clear ? width - buttonWidth : 0,
        ceil((height - g->buttonHeight) / 2), buttonWidth, g->buttonHeight};
}

NXTTigerSearchRect NXTTigerSearchTextRect(double width, double height, double textHeight,
                                        bool search, bool clear, bool menu)
{
    const SearchGeometry *g = &geometry[size_index(height)];
    double leading = search ? g->searchWidth - 3 + (menu ? g->menuGap : -g->menuGap) : g->inset;
    double trailing = clear ? g->clearWidth - 3 : g->inset;
    double middle = (height - textHeight) / 2;
    if (width < leading + trailing) return (NXTTigerSearchRect){0, 0, 0, 0};
    return (NXTTigerSearchRect){leading, ((int)textHeight & 1) ? floor(middle) : ceil(middle),
        width - leading - trailing, textHeight};
}

NXTTigerSearchSize NXTTigerSearchPreferred(double height, double textWidth, double textHeight,
                                          bool search, bool clear, bool menu)
{
    const SearchGeometry *g = &geometry[size_index(height)];
    const SearchGeometry *natural = &geometry[textHeight <= 11 ? 0 : textHeight <= 15 ? 1 : 2];
    double width = ceil(textWidth + 4) + natural->inset + 3;
    if (search) width += fmax(0, g->searchWidth - g->inset - 3) + (menu ? g->menuGap : 0);
    if (clear) width += fmax(0, g->clearWidth - g->inset - 3);
    return (NXTTigerSearchSize){width, natural->buttonHeight};
}

#define BEZEL(name) {&search_bezel_##name##_normal, &search_bezel_##name##_dim, \
                     &search_focus_##name##_aqua, &search_focus_##name##_graphite}
static const NXTTigerCapProfile *const bezels[][4] = {
    BEZEL(mini), BEZEL(small), BEZEL(medium), BEZEL(regular)
};
#undef BEZEL
#define BUTTONS(name) {&search_find_##name, &search_find_##name##_menu, \
                       &search_find_##name##_dim, &search_find_##name##_menu_dim, \
                       &search_cancel_##name, &search_cancel_##name##_pressed, &search_cancel_##name##_dim}
static const NXTTigerCapProfile *const buttons[][7] = {
    BUTTONS(mini), BUTTONS(small), BUTTONS(regular)
};
#undef BUTTONS

static void place(NXTTigerCapPlacement *layer, const NXTTigerCapProfile *profile,
                  int x, int y, int width)
{
    *layer = (NXTTigerCapPlacement){.profile = profile, .x = x, .y = y, .width = width};
}

bool NXTTigerRasterSearchField(int width, int height, int textHeight,
                               bool enabled, bool editable, bool menu,
                               bool search, bool clear, bool nonempty, bool pressed,
                               bool focused, bool graphite,
                               int p, int q, const uint8_t *background, uint8_t *rgb)
{
    if (width < 24 || width > 4080 || height < 12 || height > 64 ||
        textHeight < 1 || textHeight > 64 || !background || !rgb) return false;
    int bh = bezel_height(height), margin = NXTTigerSearchExterior(height);
    int bi = bh == 15 ? 0 : bh == 19 ? 1 : bh == 20 ? 2 : 3;
    int si = size_index(height), by = margin + (int)floor((height - bh) / 2.);
    int w = width + 2 * margin, h = height + 2 * margin;
    bool ring = focused && enabled && editable;
    NXTTigerCapPlacement layers[5];
    size_t count = 0;
    place(layers + count++, bezels[bi][!(enabled && editable)], margin, by, width);
    if (ring) place(layers + count++, bezels[bi][graphite ? 3 : 2], margin - 4, by - 4, width + 8);

    /* A text background is a solid independent rectangle. At these
     * measured heights use the same fitted layer included in qualification.
     * Other application fonts can retain their exact measured line height. */
    const NXTTigerCapProfile *paper = NULL;
    double whiteFinish[4 * 64] = {0};
    NXTTigerCapProfile solid = {1, textHeight, 0, 1, 0,
        {0, 0, 0, 0, .1, 0, 1, 0, 0, 1, 0, 1, 1, 1, 1},
        {whiteFinish, whiteFinish, whiteFinish}, true};
    switch (textHeight) {
        case 11: paper = &search_paper_11; break;
        case 12: paper = &search_paper_12; break;
        case 14: paper = &search_paper_14; break;
        case 16: paper = &search_paper_16; break;
        case 17: paper = &search_paper_17; break;
        default: paper = &solid; break;
    }
    NXTTigerSearchRect text = NXTTigerSearchTextRect(width, height, textHeight, search, clear, menu);
    if (!ring && text.width > 0)
        place(layers + count++, paper, margin + (int)text.x, margin + (int)text.y, (int)text.width);
    if (search) {
        NXTTigerSearchRect rect = NXTTigerSearchButtonRect(width, height, false);
        place(layers + count++, buttons[si][(enabled ? 0 : 2) + menu], margin + (int)rect.x,
              margin + (int)rect.y, (int)rect.width);
    }
    if (clear && nonempty) {
        NXTTigerSearchRect rect = NXTTigerSearchButtonRect(width, height, true);
        place(layers + count++, buttons[si][!enabled ? 6 : pressed ? 5 : 4], margin + (int)rect.x,
              margin + (int)rect.y, (int)rect.width);
    }
    if (ring && text.width > 0)
        place(layers + count++, paper, margin + (int)text.x, margin + (int)text.y, (int)text.width);
    return NXTTigerRasterCapLayers(layers, count, w, h, p, q, background, rgb);
}
