/* Host services used by the original AppKit single-line drawing routine. */
#include "caption-layout.h"

static unsigned caption_line_category(uint32_t code)
{
    unsigned index = code >> 5;
    if (code > 0xffff) {
        const unsigned lead = (code >> 10) - 0x2840;
        const unsigned fold = caption_line_trie[4 * caption_line_trie[lead >> 5] + (lead & 31)];
        if (!fold)
            return caption_line_trie[CAPTION_LINE_TRIE_INITIAL];
        index = fold + ((code & 1023) >> 5);
    }
    return caption_line_trie[4 * caption_line_trie[index] + (code & 31)] & ~0x4000u;
}

/* CarbonCore requests the preceding line boundary in the prefix ending with
 * the overflowing cluster. The DVD table has no lookahead or dictionary rules. */
unsigned tiger_appkit_caption_word_break(const uint32_t *text, unsigned length)
{
    unsigned start = 0;
    while (start < length) {
        unsigned next = start + 1;
        unsigned state = 1;
        for (unsigned i = start; i < length && state; ++i) {
            state = caption_line_states[state][1 + caption_line_category(text[i])];
            if (caption_line_states[state][0])
                next = i + 1;
        }
        if (next == length)
            break;
        start = next;
    }
    return start;
}

unsigned tiger_lucida_menu_glyph(unsigned character, unsigned *advance)
{
    /* menu_cmap is emitted from the pinned Lucida Grande Unicode subtable. */
    size_t first = 0, end = sizeof(menu_cmap) / sizeof(*menu_cmap);
    while (first < end) {
        const size_t index = first + (end - first) / 2;
        if (menu_cmap[index][0] == character) {
            const unsigned glyph = menu_cmap[index][1];
            *advance = font_advances[glyph];
            return glyph;
        }
        if (menu_cmap[index][0] < character)
            first = index + 1;
        else
            end = index;
    }
    *advance = 0;
    return 0;
}

#if defined(TIGER_MENU_MODIFIERS)
const uint16_t *tiger_menu_modifiers(unsigned carbon_flags, int *adjustment)
{
    const unsigned index = carbon_flags & 15;
    *adjustment = menu_modifier_adjustments[index];
    return menu_modifier_strings[index];
}
#endif
#include <pthread.h>

enum {
    eax = 0, esp = 16,
    attrs = 0x1100100, font, color, paragraph, string, context,
    text_data = 0x1101000, glyph_map = 0x1101800, keys = 0x1101a00,
    measured = 0x1101a40, stack = 0x1110000,
};

static pthread_mutex_t text_lock = PTHREAD_MUTEX_INITIALIZER;
static const TigerCaptionLayout *request;
static TigerCaptionRun *result;
static size_t text_length;

static int reply(U4 sp, U4 value, bool structure)
{
    w4(regs + eax, value);
    w4(regs + esp, sp + (structure ? 8 : 4));
    return 1;
}

static int real_reply(U4 sp, double value)
{
    push_real(value);
    return reply(sp, 0, false);
}

static float scaled(int units)
{
    return units * (double)request->points / FONT_EM;
}

static int font_measure(U4 sp, U4 glyphs, U4 count, U4 out)
{
    if (count > TIGER_CAPTION_LENGTH)
        return 0;
    unsigned units = 0;
    for (U4 i = 0; i < count; ++i) {
        unsigned glyph = r2(mem + glyphs + 2 * i);
        if (glyph >= sizeof(font_advances) / sizeof(*font_advances))
            return 0;
        units += font_advances[glyph];
        if (out) {
            w4(mem + out + 8 * i, bits4(scaled(font_advances[glyph])));
            w4(mem + out + 8 * i + 4, 0);
        }
    }
    return out ? reply(sp, 0, false) : real_reply(sp, scaled(units));
}

static int message(U4 sp, bool structure)
{
    const U1 *args = mem + sp + (structure ? 8 : 4);
    U4 selector = r4(args + 4), a = r4(args + 8), b = r4(args + 12);
    if (structure) {
        if (selector != FONT_BOUNDS)
            return 0;
        U4 out = r4(mem + sp + 4);
        for (unsigned i = 0; i < 4; ++i)
            w4(mem + out + 4 * i, bits4(scaled(font_bounds[i])));
        return reply(sp, out, true);
    }

    switch (selector) {
    case ATTRIBUTE:
        return reply(sp, a == keys ? font : a == keys + 8 ? color : 0, false);
    case SCREEN_FONT:
    case SYSTEM_FONT:
        return reply(sp, font, false);
    case POINT_SIZE:
        return real_reply(sp, request->points);
    case SUITABLE_PARAGRAPH:
        w4(mem + a, request->alignment);
        return reply(sp, 1, false);
    case ATTRIBUTES_COUNT:
        return reply(sp, 3, false);
    case LATIN1_MAPPING:
        w1(mem + a, 0);
        return reply(sp, glyph_map, false);
    case BASELINE_HEIGHT:
        return real_reply(sp, floor(scaled(FONT_ASCENT) + .5) + floor(-scaled(FONT_DESCENT) + .5) +
                          (a ? floor(scaled(FONT_LEADING) + .5) : 0));
    case ASCENDER:
        return real_reply(sp, scaled(FONT_ASCENT));
    case DESCENDER:
        return real_reply(sp, scaled(FONT_DESCENT));
    case LEADING:
        return real_reply(sp, scaled(FONT_LEADING));
    case ASCENDER_DELTA:
        return real_reply(sp, 0);
    case GRAPHICS_PORT:
        return reply(sp, context, false);
    case IS_FLIPPED:
        return reply(sp, request->flipped, false);
    case TOTAL_ADVANCES:
        return font_measure(sp, a, b, 0);
    case GLYPH_ADVANCES: {
        U4 bytes = r4(args + 16);
        return bytes % 2 == 0 && font_measure(sp, b, bytes / 2, a);
    }
    case IS_HIRAGINO:
    case SET_COLOR:
    case SET_IN_CONTEXT:
        return reply(sp, 0, false);
    default:
        return 0;
    }
}

static int text_service(U4 site)
{
    U4 sp = r4(regs + esp);
    const U1 *args = mem + sp + 4;
    switch (site) {
    case OBJC_SEND:
    case OBJC_SEND_REAL:
        return message(sp, false);
    case OBJC_SEND_STRUCT:
        return message(sp, true);
    case FLOOR_F:
        return real_reply(sp, floorf(fp4(r4(args))));
    case CEIL_F:
        return real_reply(sp, ceilf(fp4(r4(args))));
    case FLOOR_D:
        return real_reply(sp, floor(fp8(r8(args))));
    case CEIL_D:
        return real_reply(sp, ceil(fp8(r8(args))));
    case CHARACTERS_PTR:
        return reply(sp, text_data, false);
    case CHARACTERS_COPY: {
        size_t start = r4(args + 4), length = r4(args + 8);
        if (start > text_length || length > text_length - start)
            return 0;
        memcpy(mem + r4(args + 12), mem + text_data + 2 * start, 2 * length);
        return reply(sp, 0, false);
    }
    case CHARACTER_SPACING:
        return fp4(r4(args + 4)) == 0 && reply(sp, 0, false);
    case TEXT_POSITION:
        result->rect[0] = fp4(r4(args + 4));
        result->rect[1] = fp4(r4(args + 8));
        return reply(sp, 0, false);
    case SHOW_GLYPHS: {
        U4 glyphs = r4(args + 4), advances = r4(args + 8), count = r4(args + 12);
        if (count > TIGER_CAPTION_LENGTH)
            return 0;
        result->count = count;
        memcpy(result->glyphs, mem + glyphs, count * sizeof(*result->glyphs));
        memcpy(result->advances, mem + advances, count * sizeof(*result->advances));
        return reply(sp, 0, false);
    }
    default:
        return 0;
    }
}

static bool setup_text(void)
{
    if (mem)
        return true;
    if (!map_control_image(attrs, 2 * (stack - attrs)))
        return false;
    w1(mem + DEFAULTS_READ, 1);
    for (unsigned i = 0; i < sizeof(attribute_slots) / sizeof(*attribute_slots); ++i) {
        w4(mem + attribute_slots[i], keys + 4 * i);
        w4(mem + keys + 4 * i, keys + 4 * i);
    }
    memcpy(mem + glyph_map, latin1_map, sizeof(latin1_map));
    service = text_service;
    return true;
}

int tiger_appkit_caption(const uint16_t *text, size_t length, const TigerCaptionLayout *layout,
                        TigerCaptionRun *run)
{
    if (!text || !layout || !run || !(layout->points > 0 && isfinite(layout->points)))
        return -1;
    if (!length || length > TIGER_CAPTION_LENGTH)
        return 0;
    pthread_mutex_lock(&text_lock);
    if (!setup_text()) {
        pthread_mutex_unlock(&text_lock);
        return -1;
    }

    TigerCaptionRun candidate = {0};
    request = layout;
    result = &candidate;
    text_length = length;
    memcpy(mem + text_data, text, 2 * length);
    w2(mem + text_data + 2 * length, 0);
    memset(regs, 0, sizeof(regs));
    const U4 args[] = {0, 1, 0, string, attrs, (U4)length,
        bits4(layout->rect[0]), bits4(layout->rect[1]), bits4(layout->rect[2]), bits4(layout->rect[3]),
        layout->measure ? 0 : context, layout->baseline_mode, layout->leading, layout->screen_font,
        layout->typesetter, paragraph, layout->line_break, layout->measure ? measured : 0,
        bits4(layout->padding), layout->scrollable};
    memcpy(mem + stack, args, sizeof(args));
    w4(regs + esp, stack);
    int status = -1;
    if (invoke(FAST_DRAW) == 0 && r4(regs + esp) == stack + 4)
        status = (r4(regs + eax) & 0xff) != 0;
    if (status > 0) {
        if (layout->measure)
            memcpy(candidate.rect, mem + measured, sizeof(candidate.rect));
        *run = candidate;
    }
    result = NULL;
    request = NULL;
    pthread_mutex_unlock(&text_lock);
    return status;
}

bool tiger_appkit_container_origin(const float rect[4], const float used[4], const float container[2],
                                  const float inset[2], float origin[2])
{
    pthread_mutex_lock(&text_lock);
    bool ok = false;
    if (setup_text()) {
        w4(mem + stack, 0);
        memcpy(mem + stack + 4, rect, 4 * sizeof(float));
        memcpy(mem + stack + 20, used, 4 * sizeof(float));
        memcpy(mem + stack + 36, container, 2 * sizeof(float));
        memcpy(mem + stack + 44, inset, 2 * sizeof(float));
        memset(regs, 0, sizeof(regs));
        w4(regs + esp, stack);
        ok = invoke(CONTAINER_ORIGIN) == 0 && r4(regs + esp) == stack + 4;
        if (ok) {
            origin[0] = fp4(r4(regs + eax));
            origin[1] = fp4(r4(regs + 8));  /* EDX */
        }
    }
    pthread_mutex_unlock(&text_lock);
    return ok;
}

void tiger_appkit_caption_ink_bounds(float points, float bounds[2])
{
    bounds[0] = floorf(font_bounds[1] * (points / FONT_EM));
    bounds[1] = ceilf((font_bounds[1] + font_bounds[3]) * (points / FONT_EM));
}
