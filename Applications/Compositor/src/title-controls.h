/* Title glyphs rendered from geometry at the output scale. MIT license. */
#include <cairo.h>
#include "nextspace-geometry.h"

enum { TITLE_GLYPH_SIZE = 12 };

struct title_glyph {
  cairo_path_t path;
  double side, rim, heading;
};

#include "frame-controls.h"

static void decoration_draw_glyph(cairo_t *cr, const struct title_glyph *glyph,
    int x, int y, int scale, const struct ns_pixel_rect *face)
{
  double density = scale / (double)NS_SCALE_DENOMINATOR;
  cairo_save(cr);
  cairo_identity_matrix(cr);
  cairo_set_antialias(cr, CAIRO_ANTIALIAS_NONE);
  if (glyph->side) {
    int canvas = ns_buffer_extent(TITLE_GLYPH_SIZE, scale);
    struct ns_pixel_rect box = face ? *face : (struct ns_pixel_rect){
      ns_scale_edge(x, scale), ns_scale_edge(y, scale), canvas, canvas};
    int width = ns_scale_edge(glyph->side, scale);
    if (scale % NS_SCALE_DENOMINATOR) {
      int margin = lround((box.width - glyph->side * density) / 2);
      width = box.width - 2 * margin;
    }
    int left = box.x + (box.width - width + 1) / 2;
    int top = box.y + (box.height - width + 1) / 2;
    int rim = ns_border_thickness(glyph->rim, density);
    int heading = ns_scale_edge(glyph->heading, scale);
    cairo_set_fill_rule(cr, CAIRO_FILL_RULE_EVEN_ODD);
    cairo_rectangle(cr, left, top, width, width);
    cairo_rectangle(cr, left + rim, top + heading, width - 2 * rim, width - heading - rim);
  } else {
    cairo_translate(cr, ns_scale_edge(x, scale), ns_scale_edge(y, scale));
    cairo_scale(cr, density, density);
    cairo_append_path(cr, &glyph->path);
  }
  cairo_fill(cr);
  cairo_restore(cr);
}
