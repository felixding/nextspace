#ifndef AQUA_APPKIT_CAPTION_LAYOUT_H
#define AQUA_APPKIT_CAPTION_LAYOUT_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define TIGER_CAPTION_LENGTH 256

typedef struct {
    float rect[4];
    float points, padding;
    unsigned alignment, line_break, typesetter;
    bool flipped, measure, baseline_mode, leading, screen_font, scrollable;
} TigerCaptionLayout;

typedef struct {
    float rect[4];
    unsigned count;
    uint16_t glyphs[TIGER_CAPTION_LENGTH];
    float advances[TIGER_CAPTION_LENGTH][2];
} TigerCaptionRun;

/* Returns 1 for a completed run, 0 when AppKit declines the fast path, and -1
 * when a host service is unavailable. The output is written on success only. */
int tiger_appkit_caption(const uint16_t *text, size_t length, const TigerCaptionLayout *layout,
                        TigerCaptionRun *run);
bool tiger_appkit_container_origin(const float rect[4], const float used[4], const float container[2],
                                  const float inset[2], float origin[2]);
void tiger_appkit_caption_ink_bounds(float points, float bounds[2]);
unsigned tiger_appkit_caption_word_break(const uint32_t *text, unsigned length);
unsigned tiger_lucida_menu_glyph(unsigned character, unsigned *advance);
const uint16_t *tiger_menu_modifiers(unsigned carbon_flags, int *adjustment);

#endif
