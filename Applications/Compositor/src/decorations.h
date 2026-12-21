/* Negotiated server frames in logical coordinates. MIT license. */
#include <cairo.h>
#include <pango/pangocairo.h>
#include "title-text.h"
#include "title-font.h"
#include <wlr/interfaces/wlr_buffer.h>
#include "xdg-decoration-unstable-v1-server-protocol.h"
#include "title-controls.h"

enum decoration_part { DECORATION_NONE, DECORATION_TITLE, DECORATION_MINIMIZE,
  DECORATION_CLOSE, DECORATION_LEFT, DECORATION_RIGHT, DECORATION_BOTTOM,
  DECORATION_BOTTOM_LEFT, DECORATION_BOTTOM_RIGHT, DECORATION_TOP };

struct decoration_buffer {
  struct wlr_buffer base;
  cairo_surface_t *image;
  struct wl_list shadow_link;
  struct wl_list shadow_masks;
  size_t shadow_mask_bytes;
  int shadow_scale;
};

struct decoration_border {
  struct wlr_scene_buffer *node;
  int span, thickness, highlight;
};

struct nextspace_decoration {
  struct nextspace_toplevel *view;
  struct wlr_xdg_toplevel_decoration_v1 *protocol;
  struct wl_listener request, destroy, outputs_update, buffer_destroy;
  struct wlr_scene_buffer *content, *title;
  struct wlr_scene_buffer *shadow[9];
  int shadow_width, shadow_height, shadow_scale;
  bool shadow_visible;
  struct wlr_scene_tree *tree, *border_tree;
  struct wlr_scene_rect *left, *right, *bottom, *bottom_edge, *grooves[2], *selection[3];
  struct decoration_border borders[3];
  struct wl_event_source *idle;
  char *text;
  int width, height, scale;
  bool edited, selected;
  unsigned pressed, style, title_state;
  uint32_t title_revision;
};

static void window_shadow_drop_masks(struct decoration_buffer *buffer);

static void decoration_buffer_destroy(struct wlr_buffer *buffer)
{
  struct decoration_buffer *frame = wl_container_of(buffer, frame, base);
  if (frame->shadow_scale) {
    wl_list_remove(&frame->shadow_link);
    window_shadow_drop_masks(frame);
  }
  cairo_surface_destroy(frame->image);
  free(frame);
}

static bool decoration_buffer_access(struct wlr_buffer *buffer, uint32_t flags,
    void **data, uint32_t *format, size_t *stride)
{
  if (flags & WLR_BUFFER_DATA_PTR_ACCESS_WRITE) return false;
  struct decoration_buffer *frame = wl_container_of(buffer, frame, base);
  *data = cairo_image_surface_get_data(frame->image);
  *format = DRM_FORMAT_ARGB8888;
  *stride = cairo_image_surface_get_stride(frame->image);
  return true;
}

static void decoration_buffer_end(struct wlr_buffer *buffer) {}
static const struct wlr_buffer_impl decoration_buffer_impl = {
  .destroy = decoration_buffer_destroy,
  .begin_data_ptr_access = decoration_buffer_access,
  .end_data_ptr_access = decoration_buffer_end,
};

#include "window-shadow.h"

static void decoration_fill(cairo_t *cr, double gray, int x, int y, int width, int height)
{
  cairo_set_source_rgb(cr, gray, gray, gray);
  cairo_rectangle(cr, x, y, width, height);
  cairo_fill(cr);
}

static void decoration_fill_scaled(cairo_t *cr, double gray, int x, int y, int width, int height, int scale)
{
  int left = ns_scale_edge(x, scale), top = ns_scale_edge(y, scale);
  decoration_fill(cr, gray, left, top, ns_scale_edge(x + width, scale) - left,
    ns_scale_edge(y + height, scale) - top);
}

static bool decoration_paint_border(struct decoration_border *border, struct wlr_box box,
    int origin, float density, int thickness, bool vertical, bool trailing, bool selected)
{
  if (!border->node) return false;
  if (box.width <= 0 || box.height <= 0 || thickness <= 0 || density == floorf(density)) {
    wlr_scene_node_set_enabled(&border->node->node, false);
    return false;
  }
  /* Match the scene's output-relative endpoint rounding. The strip can paint
     into the inside of the frame while the logical input rectangles stay fixed. */
  int start = origin + (vertical ? box.x : box.y);
  int extent = vertical ? box.width : box.height;
  int span = roundf((start + extent) * density) - roundf(start * density);
  int pixels = MIN(span, ns_border_thickness(thickness, density));
  int highlight = selected ? MIN(pixels, ns_border_thickness(NS_FRAME_BORDER_WIDTH, density)) : 0;
  if (span <= 0) {
    wlr_scene_node_set_enabled(&border->node->node, false);
    return false;
  }
  if (span != border->span || pixels != border->thickness || highlight != border->highlight) {
    struct decoration_buffer *buffer = calloc(1, sizeof(*buffer));
    if (!buffer) {
      wlr_scene_node_set_enabled(&border->node->node, false);
      return false;
    }
    int width = vertical ? span : 1, height = vertical ? 1 : span;
    buffer->image = cairo_image_surface_create(CAIRO_FORMAT_ARGB32, width, height);
    if (cairo_surface_status(buffer->image) != CAIRO_STATUS_SUCCESS) {
      cairo_surface_destroy(buffer->image);
      free(buffer);
      wlr_scene_node_set_enabled(&border->node->node, false);
      return false;
    }
    cairo_t *cr = cairo_create(buffer->image);
    int offset = trailing ? span - pixels : 0;
    decoration_fill(cr, 0, vertical ? offset : 0, vertical ? 0 : offset,
      vertical ? pixels : 1, vertical ? 1 : pixels);
    if (highlight) {
      offset = trailing ? span - highlight : 0;
      decoration_fill(cr, 1, vertical ? offset : 0, vertical ? 0 : offset,
        vertical ? highlight : 1, vertical ? 1 : highlight);
    }
    cairo_destroy(cr);
    cairo_surface_flush(buffer->image);
    wlr_buffer_init(&buffer->base, &decoration_buffer_impl, width, height);
    wlr_scene_buffer_set_buffer(border->node, &buffer->base);
    wlr_buffer_drop(&buffer->base);
    border->span = span;
    border->thickness = pixels;
    border->highlight = highlight;
  }
  wlr_scene_buffer_set_dest_size(border->node, box.width, box.height);
  wlr_scene_node_set_position(&border->node->node, box.x, box.y);
  wlr_scene_node_set_enabled(&border->node->node, true);
  return true;
}

struct decoration_buttons {
  int size;
  bool minimize, close;
};

static struct decoration_buttons decoration_buttons(int width, int height, unsigned style)
{
  if (height < 20 || width <= height) return (struct decoration_buttons){0};
  /* Window Maker's square buttons span the logical title band inside the frame. */
  int size = height - NS_FRAME_BORDER_WIDTH;
  bool close = style & 2;
  return (struct decoration_buttons){
    .size = size,
    .minimize = (style & 4) && (!close || width >= 2 * size + 2),
    .close = close,
  };
}

struct decoration_title_colors {
  double face, light, dim, ink;
};

/* Window Maker's default solid textures and raised bevel use these intensities.
 * https://github.com/window-maker/wmaker/blob/wmaker-0.96.0/src/texture.c */
static const struct decoration_title_colors window_maker_title_colors[] = {
  [NEXTSPACE_WINDOW_V1_TITLE_STATE_KEY] = {0, 182. / 255, 97. / 255, 1},
  [NEXTSPACE_WINDOW_V1_TITLE_STATE_NORMAL] = {170. / 255, 1, 85. / 255, 0},
  [NEXTSPACE_WINDOW_V1_TITLE_STATE_MAIN] = {102. / 255, 163. / 255, 51. / 255, 1},
};

static struct wlr_box decoration_title_box(int x, int width, int height, int scale)
{
  const int y = NS_FRAME_BORDER_WIDTH;
  int top = ns_border_thickness(y, scale / (double)NS_SCALE_DENOMINATOR);
  int left = x == NS_FRAME_BORDER_WIDTH ? top : ns_scale_edge(x, scale);
  return (struct wlr_box){left, top, ns_scale_edge(x + width, scale) - left,
    ns_scale_edge(y + height, scale) - top};
}

static void decoration_draw_title_segment(cairo_t *cr, struct wlr_box box, int edge,
    const struct decoration_title_colors *colors)
{
  /* Both colored rims share one rounded width. The black fill supplies the outer edges. */
  int x = box.x, y = box.y, width = box.width, height = box.height;
  if (width < 2 * edge || height < 2 * edge) return;
  decoration_fill(cr, colors->light, x, y, width - edge, edge);
  decoration_fill(cr, colors->light, x, y + edge, edge, height - 2 * edge);
  if (width < 3 * edge || height < 3 * edge) return;
  decoration_fill(cr, colors->face, x + edge, y + edge, width - 3 * edge, height - 3 * edge);
  decoration_fill(cr, colors->dim, x + edge, y + height - 2 * edge, width - 2 * edge, edge);
  decoration_fill(cr, colors->dim, x + width - 2 * edge, y + edge, edge, height - 3 * edge);
}

static void decoration_draw_button(cairo_t *cr, int x, int size, const struct title_glyph *glyph,
    bool pressed, const struct decoration_title_colors *colors, int scale)
{
  struct wlr_box box = decoration_title_box(x, size, size, scale);
  int edge = ns_border_thickness(NS_FRAME_BORDER_WIDTH, scale / (double)NS_SCALE_DENOMINATOR);
  if (pressed) {
    decoration_fill(cr, 1, box.x + edge, box.y + edge, box.width - 2 * edge, box.height - 2 * edge);
  } else {
    decoration_draw_title_segment(cr, box, edge, colors);
  }
  double color = pressed ? 0 : colors->ink;
  cairo_set_source_rgb(cr, color, color, color);
  int offset = edge * (1 + pressed);
  struct ns_pixel_rect face = {box.x + offset, box.y + offset,
    box.width - 3 * edge, box.height - 3 * edge};
  int inset = (size - TITLE_GLYPH_SIZE) / 2 + pressed;
  decoration_draw_glyph(cr, glyph, x + inset, NS_FRAME_BORDER_WIDTH + inset, scale, &face);
}

static unsigned decoration_style(struct nextspace_toplevel *view)
{ return view->has_metadata ? view->style : 15; }

static uint32_t decoration_title_state(struct nextspace_toplevel *view)
{
  struct nextspace_toplevel *focused = view_for_surface(view->server,
    view->server->seat->keyboard_state.focused_surface);
  if (focused == view) return NEXTSPACE_WINDOW_V1_TITLE_STATE_KEY;
  if (focused && view->application_window &&
      view->application_window->title_state == NEXTSPACE_WINDOW_V1_TITLE_STATE_MAIN &&
      wl_resource_get_client(view_surface(focused)->resource) == wl_resource_get_client(view_surface(view)->resource))
    return NEXTSPACE_WINDOW_V1_TITLE_STATE_MAIN;
  return NEXTSPACE_WINDOW_V1_TITLE_STATE_NORMAL;
}

static struct decoration_buffer *decoration_render(struct nextspace_decoration *frame,
    int width, int logical_height, int scale, const char *text, uint32_t state, unsigned pressed,
    unsigned style, bool edited, bool selected)
{
  int pixels = ns_buffer_extent(width, scale);
  int height = ns_buffer_extent(logical_height, scale);
  if (!pixels || !height) return NULL;
  struct decoration_buffer *buffer = calloc(1, sizeof(*buffer));
  if (!buffer) return NULL;
  buffer->image = cairo_image_surface_create(CAIRO_FORMAT_ARGB32, pixels, height);
  if (cairo_surface_status(buffer->image) != CAIRO_STATUS_SUCCESS) {
    cairo_surface_destroy(buffer->image); free(buffer); return NULL;
  }
  cairo_t *cr = cairo_create(buffer->image);
  double density = scale / (double)NS_SCALE_DENOMINATOR;
  int rim = ns_border_thickness(NS_FRAME_BORDER_WIDTH, density);
  decoration_fill_scaled(cr, 0, 0, 0, width, logical_height, scale);
  if (selected) decoration_fill(cr, 1, 0, 0, pixels, rim);
  const struct decoration_title_colors *colors = &window_maker_title_colors[state];
  struct decoration_buttons buttons = decoration_buttons(width, logical_height, style);
  int title_left = NS_FRAME_BORDER_WIDTH + (buttons.minimize ? buttons.size : 0);
  int title_right = width - (buttons.close ? buttons.size : 0);
  int band_height = logical_height - NS_FRAME_BORDER_WIDTH;
  struct wlr_box title_box = decoration_title_box(title_left, title_right - title_left, band_height, scale);
  decoration_draw_title_segment(cr, title_box, rim, colors);
  if (buttons.minimize) decoration_draw_button(cr, NS_FRAME_BORDER_WIDTH, buttons.size, &window_maker_minimize,
    pressed == DECORATION_MINIMIZE, colors, scale);
  if (buttons.close) decoration_draw_button(cr, title_right, buttons.size,
    edited ? &window_maker_close_edited : &window_maker_close, pressed == DECORATION_CLOSE, colors, scale);

  cairo_scale(cr, density, density);
  int text_left = title_left + 6, text_right = title_right - 6;
  int available = text_right - text_left;
  if ((style & 1) && available > 0 && logical_height > 4) {
    cairo_rectangle(cr, text_left, 2, available, logical_height - 4);
    cairo_clip(cr);
    cairo_set_source_rgb(cr, colors->ink, colors->ink, colors->ink);
    struct nextspace_server *server = frame->view->server;
    PangoLayout *layout = title_text_layout(cr, text, available,
      server->title_font->description, server->title_font->antialiased, server->title_font->map, server->title_font->options);
    int text_width, text_height;
    title_text_size(layout, &text_width, &text_height);
    int x = server->title_justification == NEXTSPACE_SHELL_V1_TITLE_JUSTIFICATION_LEFT ? text_left :
      server->title_justification == NEXTSPACE_SHELL_V1_TITLE_JUSTIFICATION_RIGHT ? text_right - text_width :
      text_left + (available - text_width) / 2;
    /* Match the legacy titlebar's integer baseline inside its one-unit border. */
    cairo_move_to(cr, x, NS_FRAME_BORDER_WIDTH + (band_height - text_height) / 2);
    title_text_draw(cr, layout);
    g_object_unref(layout);
  }
  cairo_destroy(cr);
  cairo_surface_flush(buffer->image);
  wlr_buffer_init(&buffer->base, &decoration_buffer_impl, pixels, height);
  const char *directory = getenv("NEXTSPACE_COMPOSITOR_CAPTURE_DIR");
  if (directory) {
    char *path = NULL;
    if (asprintf(&path, "%s/frame-%u-%d.png", directory, frame->view->id, scale) >= 0) {
      cairo_surface_write_to_png(buffer->image, path);
      free(path);
    }
  }
  return buffer;
}

static void decoration_unwatch(struct nextspace_decoration *frame)
{
  if (!frame->content) return;
  wl_list_remove(&frame->outputs_update.link);
  wl_list_remove(&frame->buffer_destroy.link);
  frame->content = NULL;
}

static void decoration_content_destroy(struct wl_listener *listener, void *data)
{
  struct nextspace_decoration *frame = wl_container_of(listener, frame, buffer_destroy);
  decoration_unwatch(frame);
}

static void decoration_idle(void *data)
{
  struct nextspace_decoration *frame = data;
  frame->idle = NULL;
  decoration_update(frame->view);
}

static void decoration_outputs_update(struct wl_listener *listener, void *data)
{
  struct nextspace_decoration *frame = wl_container_of(listener, frame, outputs_update);
  if (!frame->idle) frame->idle = wl_event_loop_add_idle(
    wl_display_get_event_loop(frame->view->server->wl_display), decoration_idle, frame);
}

static unsigned decoration_part_at(struct nextspace_toplevel *view);

static unsigned decoration_pressed_button(struct nextspace_toplevel *view)
{
  struct nextspace_server *server = view->server;
  unsigned button = server->decoration_button;
  if (server->decoration_pressed != view ||
      (button != DECORATION_CLOSE && button != DECORATION_MINIMIZE) ||
      decoration_part_at(view) != button) return DECORATION_NONE;
  struct wlr_surface *surface = NULL;
  double sx, sy;
  struct nextspace_toplevel *target = desktop_toplevel_at(server,
    server->cursor->x, server->cursor->y, &surface, &sx, &sy);
  return target == view && !surface ? button : DECORATION_NONE;
}

/* GNUstep draws a complete decorated backing and gives Wayland an integral
 * source crop for its client area. At fractional output density the rounded
 * extent of that area can differ by one pixel when the window moves. Keep
 * physical pixels in the client interior one-to-one; the spare pixel is in
 * the backing's existing decoration margin. Other clients retain their own
 * viewport and sampling behavior. */
static void decoration_native_pixel_crop(struct nextspace_toplevel *view,
    struct nextspace_decoration *frame, int origin_x, int origin_y, int scale,
    int width, int height, bool inside_output)
{
  struct wlr_surface *surface = view_surface(view);
  struct wlr_scene_buffer *buffer = frame->content;
  if (!view->xdg_toplevel || !view->application_window || !buffer || !surface || !surface->buffer ||
      !surface->current.viewport.has_src || surface->current.scale != 1 ||
      surface->current.transform != WL_OUTPUT_TRANSFORM_NORMAL) return;
  struct ns_frame_extents insets = view->frame;
  struct wlr_box geometry = view->xdg_toplevel->base->geometry;
  if (geometry.x || geometry.y || geometry.width != surface->current.width ||
      geometry.height != surface->current.height) return;
  struct wlr_fbox source;
  wlr_surface_get_buffer_source_box(surface, &source);
  if (source.x <= 0 || source.y <= 0) return;
  if (!inside_output || source.x != ns_scale_edge(insets.left, scale) ||
      source.y != ns_scale_edge(insets.top, scale) ||
      source.width != ns_scale_edge(width-insets.right, scale)-source.x ||
      source.height != ns_scale_edge(height-insets.bottom, scale)-source.y ||
      surface->current.buffer_width != ns_buffer_extent(width, scale) ||
      surface->current.buffer_height != ns_buffer_extent(height, scale)) {
    wlr_scene_buffer_set_source_box(buffer,&source);
    return;
  }
  int pixels_w = ns_scale_edge(origin_x+width-insets.right,scale)-ns_scale_edge(origin_x+insets.left,scale);
  int pixels_h = ns_scale_edge(origin_y+height-insets.bottom,scale)-ns_scale_edge(origin_y+insets.top,scale);
  if (pixels_w <= 0 || pixels_h <= 0 || fabs(source.width-pixels_w)>1 || fabs(source.height-pixels_h)>1 ||
      source.x+pixels_w > surface->current.buffer_width ||
      source.y+pixels_h > surface->current.buffer_height) return;
  source.width=pixels_w;source.height=pixels_h;
  wlr_scene_buffer_set_source_box(buffer,&source);
}

static void decoration_update(struct nextspace_toplevel *view)
{
  struct nextspace_decoration *frame = view->decoration;
  if (!frame) return;
  bool visible = decoration_visible(view);
  wlr_scene_node_set_enabled(&frame->tree->node, visible);
  if (frame->border_tree) wlr_scene_node_set_enabled(&frame->border_tree->node, visible);
  wlr_scene_node_set_position(&view->content_tree->node,
    visible ? view->frame.left : 0, visible ? view->frame.top : 0);
  if (!visible) return;
  if (!frame->content && view->mapped && (frame->content = view_buffer(view))) {
    frame->outputs_update.notify = decoration_outputs_update;
    wl_signal_add(&frame->content->events.outputs_update, &frame->outputs_update);
    frame->buffer_destroy.notify = decoration_content_destroy;
    wl_signal_add(&frame->content->node.events.destroy, &frame->buffer_destroy);
  }
  struct wlr_box geometry;
  view_geometry(view, &geometry);
  int width = geometry.width, height = geometry.height;
  struct ns_frame_extents insets = view->frame;
  struct wlr_output *output = frame->content && frame->content->primary_output ?
    frame->content->primary_output->output : NULL;
  if (!output) {
    /* A browser may paint through subsurfaces while its root has no primary
       output. Its visible server frame still belongs to a physical output. */
    struct nextspace_output *head = policy_size_output(view, 0, NULL);
    if (head) output = head->wlr_output;
  }
  int scale = output ? lroundf(output->scale * NS_SCALE_DENOMINATOR) : NS_SCALE_DENOMINATOR;
  uint32_t state = decoration_title_state(view);
  unsigned style = decoration_style(view);
  const char *text = view_title(view);
  if (!text) text = "";
  wlr_scene_node_set_enabled(&frame->title->node, insets.top > 0);
  unsigned pressed = decoration_pressed_button(view);
  if (insets.top > 0 && (width != frame->width || insets.top != frame->height ||
      style != frame->style || scale != frame->scale || state != frame->title_state ||
      view->server->title_revision != frame->title_revision ||
      view->document_edited != frame->edited ||
      view->selected != frame->selected ||
      pressed != frame->pressed || !frame->text || strcmp(text, frame->text))) {
    struct decoration_buffer *buffer = decoration_render(frame, width, insets.top, scale, text,
      state, pressed, style, view->document_edited, view->selected);
    if (buffer) {
      wlr_scene_buffer_set_buffer(frame->title, &buffer->base);
      wlr_scene_buffer_set_dest_size(frame->title, width, insets.top);
      wlr_buffer_drop(&buffer->base);
      frame->width = width; frame->scale = scale; frame->title_state = state; frame->pressed = pressed;
      frame->height = insets.top; frame->style = style;
      frame->title_revision = view->server->title_revision;
      frame->edited = view->document_edited;
      frame->selected = view->selected;
      free(frame->text); frame->text = strdup(text);
    }
  }
  wlr_scene_rect_set_size(frame->left, insets.left, height - insets.top);
  wlr_scene_node_set_position(&frame->left->node, 0, insets.top);
  wlr_scene_rect_set_size(frame->right, insets.right, height - insets.top);
  wlr_scene_node_set_position(&frame->right->node, width - insets.right, insets.top);
  wlr_scene_rect_set_size(frame->bottom, width - insets.left - insets.right, insets.bottom);
  wlr_scene_node_set_position(&frame->bottom->node, insets.left, height - insets.bottom);
  wlr_scene_rect_set_size(frame->bottom_edge, width, 1);
  wlr_scene_node_set_position(&frame->bottom_edge->node, 0, height - 1);
  wlr_scene_node_set_enabled(&frame->bottom_edge->node, insets.bottom > 0 && !view->shaded);
  int visible_height = view->shaded ? insets.top : height;
  window_shadow_update(frame, width, visible_height, scale);
  struct wlr_box head = {0};
  if (output) wlr_output_layout_get_box(view->server->output_layout, output, &head);
  int origin_x = view->scene_tree->node.x - head.x, origin_y = view->scene_tree->node.y - head.y;
  float density = output ? output->scale : 1;
  decoration_native_pixel_crop(view,frame,origin_x,origin_y,scale,width,height,
    output && origin_x>=0 && origin_y>=0 && origin_x+width<=head.width && origin_y+height<=head.height);
  int left_span = MIN(insets.left + 1, width - insets.right);
  int right_span = MIN(insets.right + 1, width - insets.left);
  int bottom_span = MIN(2, height - insets.top);
  int body = view->shaded ? 0 : height - insets.top;
  const struct wlr_box border_boxes[] = {{0, insets.top, left_span, body},
    {width - right_span, insets.top, right_span, body}, {0, height - bottom_span, width, MIN(body, bottom_span)}};
  const int thicknesses[] = {insets.left, insets.right, insets.bottom > 0 ? NS_FRAME_BORDER_WIDTH : 0};
  for (int n = 0; n < 3; n++) {
    bool painted = decoration_paint_border(&frame->borders[n], border_boxes[n],
      n == 2 ? origin_y : origin_x, density, thicknesses[n], n != 2, n != 0, view->selected);
    wlr_scene_node_set_enabled(&frame->selection[n]->node, view->selected && !painted);
    wlr_scene_rect_set_size(frame->selection[n], n == 2 ? width : 1, n == 2 ? 1 : visible_height);
    wlr_scene_node_set_position(&frame->selection[n]->node, n == 1 ? width - 1 : 0,
      n == 2 ? visible_height - 1 : 0);
  }
  for (int n = 0; n < 2; n++) {
    wlr_scene_rect_set_size(frame->grooves[n], 1, insets.bottom);
    wlr_scene_node_set_position(&frame->grooves[n]->node, n ? width - 29 : 28, height - insets.bottom);
    wlr_scene_node_set_enabled(&frame->grooves[n]->node, width >= 58 && insets.bottom > 1 &&
      (style & 8) && !view->shaded);
  }
  wlr_scene_node_set_enabled(&frame->left->node, insets.left > 0 && !view->shaded);
  wlr_scene_node_set_enabled(&frame->right->node, insets.right > 0 && !view->shaded);
  wlr_scene_node_set_enabled(&frame->bottom->node, insets.bottom > 0 && !view->shaded);
}

static void decoration_update_all(struct nextspace_server *server)
{
  /* A main title depends on a sibling's focus, even if its client is stopped. */
  struct nextspace_toplevel *view;
  wl_list_for_each(view, &server->toplevels, link) decoration_update(view);
}

static void decoration_set_title_appearance(struct nextspace_server *server,
    const char *font, uint32_t antialiased, uint32_t justification)
{
  if (antialiased > 1 || justification > NEXTSPACE_SHELL_V1_TITLE_JUSTIFICATION_RIGHT) return;
  struct title_font *selected = title_font_create(font, antialiased);
  if (!selected) return;
  if (FcPatternEqual(selected->pattern, server->title_font->pattern) && justification == server->title_justification) {
    title_font_destroy(selected); return;
  }
  title_font_destroy(server->title_font);
  server->title_font = selected;
  server->title_justification = justification;
  server->title_revision++;
  decoration_update_all(server);
}

static struct nextspace_decoration *decoration_get(struct nextspace_toplevel *view)
{
  struct nextspace_decoration *frame = view->decoration;
  if (frame) return frame;
  frame = calloc(1, sizeof(*frame));
  if (!frame) { wl_client_post_no_memory(wl_resource_get_client(view_surface(view)->resource)); return NULL; }
  view->decoration = frame;
  frame->view = view;
  frame->tree = wlr_scene_tree_create(view->scene_tree);
  wlr_scene_node_lower_to_bottom(&frame->tree->node);
  for (int n = 0; n < 9; n++) {
    frame->shadow[n] = wlr_scene_buffer_create(frame->tree, NULL);
    frame->shadow[n]->point_accepts_input = window_shadow_accepts_input;
  }
  frame->title = wlr_scene_buffer_create(frame->tree, NULL);
  /* The title is rasterized at output density. Preserve its hard edges when
     fractional placement rounds the scene destination to a different size. */
  wlr_scene_buffer_set_filter_mode(frame->title, WLR_SCALE_FILTER_NEAREST);
  const float black[] = {0, 0, 0, 1}, gray[] = {.67, .67, .67, 1};
  frame->left = wlr_scene_rect_create(frame->tree, 1, 1, black);
  frame->right = wlr_scene_rect_create(frame->tree, 1, 1, black);
  frame->bottom = wlr_scene_rect_create(frame->tree, 1, 9, gray);
  frame->bottom_edge = wlr_scene_rect_create(frame->tree, 1, 1, black);
  for (int n = 0; n < 2; n++) frame->grooves[n] = wlr_scene_rect_create(frame->tree, 1, 9, black);
  const float white[] = {1, 1, 1, 1};
  for (int n = 0; n < 3; n++) frame->selection[n] = wlr_scene_rect_create(frame->tree, 1, 1, white);
  frame->border_tree = wlr_scene_tree_create(view->scene_tree);
  if (frame->border_tree) {
    wlr_scene_node_place_above(&frame->border_tree->node, &view->content_tree->node);
    for (int n = 0; n < 3; n++) {
      struct wlr_scene_buffer *node = wlr_scene_buffer_create(frame->border_tree, NULL);
      if (!node) continue;
      frame->borders[n].node = node;
      node->point_accepts_input = window_shadow_accepts_input;
      wlr_scene_buffer_set_filter_mode(node, WLR_SCALE_FILTER_NEAREST);
    }
    wlr_scene_node_set_enabled(&frame->border_tree->node, false);
  }
  wlr_scene_node_set_enabled(&frame->tree->node, false);
  return frame;
}

static void decoration_commit(struct nextspace_toplevel *view)
{
  struct nextspace_decoration *frame = view->decoration;
  bool legacy_enabled = false;
  if (!frame || !frame->protocol) {
    /* GTK3 negotiates the older protocol, sometimes before xdg-toplevel
       creation. Resolve the owned surface at commit and reuse the same frame. */
    struct wlr_server_decoration *decoration;
    wl_list_for_each(decoration, &view->server->legacy_decorations->decorations, link)
      if (decoration->surface == view_surface(view)) {
        legacy_enabled = decoration->mode == WLR_SERVER_DECORATION_MANAGER_MODE_SERVER;
        break;
      }
    if (legacy_enabled && !frame) frame = decoration_get(view);
  }
  if (!frame) return;
  bool enabled = frame->protocol ?
    frame->protocol->current.mode == WLR_XDG_TOPLEVEL_DECORATION_V1_MODE_SERVER_SIDE : legacy_enabled;
  if (enabled != view->server_decorated || view->frame_pending) {
    struct ns_frame_extents old = view->server_decorated ? view->frame : (struct ns_frame_extents){0};
    if (view->server->decoration_pressed == view) reset_cursor_mode(view->server);
    if (view->frame_pending) { view->frame = view->pending_frame; view->frame_pending = false; }
    struct ns_frame_extents next = enabled ? view->frame : (struct ns_frame_extents){0};
    if (view->normal_geometry.width > 0 && (view->maximized || view->fullscreen)) {
      view->normal_geometry.width += ns_frame_horizontal(next) - ns_frame_horizontal(old);
      view->normal_geometry.height += ns_frame_vertical(next) - ns_frame_vertical(old);
    }
    view->server_decorated = enabled;
    view->title_height = enabled ? view->frame.top : view->client_title_height;
    if (!enabled || !view->frame.top) view->shaded = false;
    wlr_scene_subsurface_tree_set_clip(&view->content_tree->node, NULL);
    wlr_scene_node_set_enabled(&view->content_tree->node, !view->shaded);
    policy_update_clip(view);
    policy_size_geometry(view);
  }
  if (enabled) {
    /* GTK can retain transparent resize margins around the window geometry
     * after requesting a server frame. Keep those pixels and their input
     * region out of the frame, including after a client geometry change. */
    struct wlr_box content;
    content = view_content_geometry(view);
    wlr_scene_subsurface_tree_set_clip(&view->content_tree->node,
      decoration_visible(view) ? &content : NULL);
  }
  decoration_update(view);
}

static void decoration_request(struct wl_listener *listener, void *data)
{
  struct nextspace_decoration *frame = wl_container_of(listener, frame, request);
  enum wlr_xdg_toplevel_decoration_v1_mode mode = frame->protocol->requested_mode;
  if (mode != WLR_XDG_TOPLEVEL_DECORATION_V1_MODE_NONE &&
      mode != WLR_XDG_TOPLEVEL_DECORATION_V1_MODE_CLIENT_SIDE &&
      mode != WLR_XDG_TOPLEVEL_DECORATION_V1_MODE_SERVER_SIDE) {
    wl_resource_post_error(frame->protocol->resource, ZXDG_TOPLEVEL_DECORATION_V1_ERROR_INVALID_MODE,
      "Invalid decoration mode"); return;
  }
  if (!frame->protocol->toplevel->base->initialized) return;
  wlr_xdg_toplevel_decoration_v1_set_mode(frame->protocol,
    mode == WLR_XDG_TOPLEVEL_DECORATION_V1_MODE_CLIENT_SIDE ? mode : WLR_XDG_TOPLEVEL_DECORATION_V1_MODE_SERVER_SIDE);
}

static void decoration_destroy(struct wl_listener *listener, void *data)
{
  struct nextspace_decoration *frame = wl_container_of(listener, frame, destroy);
  wl_list_remove(&frame->request.link);
  wl_list_remove(&frame->destroy.link);
  frame->protocol = NULL;
  /* The protocol removes the frame at the client's next surface commit. */
}

static void decoration_finish(struct nextspace_toplevel *view)
{
  struct nextspace_decoration *frame = view->decoration;
  if (!frame) return;
  if (view->server->decoration_pressed == view) {
    view->server->decoration_pressed = NULL;
    view->server->decoration_button = 0;
  }
  if (frame->idle) wl_event_source_remove(frame->idle);
  decoration_unwatch(frame);
  if (frame->protocol) decoration_destroy(&frame->destroy, NULL);
  free(frame->text);
  free(frame);
  view->decoration = NULL;
}

static void decoration_new(struct wl_listener *listener, void *data)
{
  struct wlr_xdg_toplevel_decoration_v1 *protocol = data;
  struct nextspace_server *server = wl_container_of(listener, server, new_decoration);
  struct nextspace_toplevel *view = view_for_surface(server, protocol->toplevel->base->surface);
  /* Unmapped toplevels have not joined the managed list yet. */
  if (!view && protocol->toplevel->base->data) {
    struct wlr_scene_tree *tree = protocol->toplevel->base->data;
    view = tree->node.data;
  }
  if (!view) return;
  struct nextspace_decoration *frame = decoration_get(view);
  if (!frame) return;
  frame->protocol = protocol;
  frame->request.notify = decoration_request;
  frame->destroy.notify = decoration_destroy;
  wl_signal_add(&protocol->events.request_mode, &frame->request);
  wl_signal_add(&protocol->events.destroy, &frame->destroy);
  decoration_request(&frame->request, NULL);
}

static unsigned decoration_part_at(struct nextspace_toplevel *view)
{
  if (!view || !decoration_visible(view)) return DECORATION_NONE;
  double x = view->server->cursor->x - view->scene_tree->node.x;
  double y = view->server->cursor->y - view->scene_tree->node.y;
  struct wlr_box box;
  view_geometry(view, &box);
  struct ns_frame_extents insets = view->frame;
  unsigned style = decoration_style(view);
  if (x < 0 || x >= box.width || y < 0 || y >= (view->shaded ? insets.top : box.height)) return DECORATION_NONE;
  if (y < insets.top) {
    if (x >= NS_FRAME_BORDER_WIDTH && x < box.width - NS_FRAME_BORDER_WIDTH && y >= NS_FRAME_BORDER_WIDTH) {
      struct decoration_buttons buttons = decoration_buttons(box.width, insets.top, style);
      if (buttons.minimize && x < NS_FRAME_BORDER_WIDTH + buttons.size) return DECORATION_MINIMIZE;
      if (buttons.close && x >= box.width - buttons.size) return DECORATION_CLOSE;
    }
    return y < 2 && !view->shaded && (style & 8) ? DECORATION_TOP : DECORATION_TITLE;
  }
  if (!(style & 8)) return DECORATION_NONE;
  if (y >= box.height - insets.bottom)
    return x < 29 ? DECORATION_BOTTOM_LEFT : x >= box.width - 29 ? DECORATION_BOTTOM_RIGHT : DECORATION_BOTTOM;
  return x < insets.left ? DECORATION_LEFT : x >= box.width - insets.right ? DECORATION_RIGHT : DECORATION_NONE;
}

static void decoration_pointer_motion(struct nextspace_server *server)
{
  struct nextspace_toplevel *view = server->decoration_pressed;
  if (view && view->decoration && view->decoration->pressed != decoration_pressed_button(view))
    decoration_update(view);
}

static const char *decoration_cursor_name(struct nextspace_toplevel *view)
{
  switch (decoration_part_at(view)) {
  case DECORATION_TOP: return "n-resize";
  case DECORATION_LEFT: return "w-resize";
  case DECORATION_RIGHT: return "e-resize";
  case DECORATION_BOTTOM: return "s-resize";
  case DECORATION_BOTTOM_LEFT: return "sw-resize";
  case DECORATION_BOTTOM_RIGHT: return "se-resize";
  default: return "default";
  }
}

static bool decoration_double_click(struct nextspace_toplevel *view, uint32_t button, uint32_t time)
{
  struct nextspace_server *server = view->server;
  bool paired = server->decoration_click_view == view->id && server->decoration_click_button == button &&
    time - server->decoration_click_time <= server->double_click_time &&
    fabs(server->cursor->x - server->decoration_click_x) < DECORATION_MOVE_THRESHOLD &&
    fabs(server->cursor->y - server->decoration_click_y) < DECORATION_MOVE_THRESHOLD;
  server->decoration_click_view = paired ? 0 : view->id;
  server->decoration_click_button = button;
  server->decoration_click_time = time;
  server->decoration_click_x = server->cursor->x;
  server->decoration_click_y = server->cursor->y;
  return paired;
}

static bool decoration_pointer_axis(struct nextspace_server *server, struct nextspace_toplevel *view,
    struct wlr_pointer_axis_event *event)
{
  if (decoration_part_at(view) != DECORATION_TITLE) return false;
  if (event->orientation == WL_POINTER_AXIS_VERTICAL_SCROLL && event->delta_discrete) {
    uint32_t button = event->delta_discrete < 0 ? 0x10000 : 0x10001;
    if (server->decoration_scroll_view != view->id ||
        (int64_t)server->decoration_scroll_remainder * event->delta_discrete < 0)
      server->decoration_scroll_remainder = 0;
    server->decoration_scroll_view = view->id;
    int64_t discrete = (int64_t)server->decoration_scroll_remainder + event->delta_discrete;
    int ticks = llabs(discrete) / WLR_POINTER_AXIS_DISCRETE_STEP;
    server->decoration_scroll_remainder = discrete % WLR_POINTER_AXIS_DISCRETE_STEP;
    for (int n = 0; n < ticks; n++)
      if (decoration_double_click(view, button, event->time_msec))
        policy_set_shaded(view, button == 0x10000);
  }
  return true;
}

static bool decoration_pointer_button(struct nextspace_server *server,
    struct nextspace_toplevel *view, uint32_t button, uint32_t state, uint32_t time)
{
  unsigned part = decoration_part_at(view);
  if (state == WL_POINTER_BUTTON_STATE_RELEASED && server->decoration_pressed &&
      server->decoration_press_button == button) {
    struct nextspace_toplevel *pressed = server->decoration_pressed;
    unsigned action = server->decoration_button;
    server->decoration_pressed = NULL; server->decoration_button = 0;
    finish_cursor_mode(server, false);
    if (view == pressed && action == part && button == 0x110) {
      if (action == DECORATION_TITLE && server->decoration_title_pair &&
          fabs(server->cursor->x - server->decoration_click_x) < DECORATION_MOVE_THRESHOLD &&
          fabs(server->cursor->y - server->decoration_click_y) < DECORATION_MOVE_THRESHOLD) {
        uint32_t mods = server->decoration_title_mods;
        unsigned axes = (mods & WLR_MODIFIER_CTRL ? MAXIMIZE_VERTICAL : 0) |
          (mods & WLR_MODIFIER_SHIFT ? MAXIMIZE_HORIZONTAL : 0);
        if (!mods) policy_set_shaded(view, !view->shaded);
        else if (axes && (decoration_style(view) & 8))
          policy_set_size_state(view, view->maximized ^ axes, false, NULL);
      }
      if (action == DECORATION_CLOSE) view_close(view);
      if (action == DECORATION_MINIMIZE) policy_set_minimized(view, true);
    }
    decoration_update(pressed);
    policy_refresh_pointer(server);
    return true;
  }
  if (state != WL_POINTER_BUTTON_STATE_PRESSED) return false;
  server->decoration_scroll_remainder = 0;
  if (!part || (part != DECORATION_TITLE && button != 0x110)) {
    server->decoration_click_view = 0;
    return false;
  }
  struct wlr_keyboard *keyboard = wlr_seat_get_keyboard(server->seat);
  uint32_t mods = keyboard ? wlr_keyboard_get_modifiers(keyboard) &
    (WLR_MODIFIER_CTRL | WLR_MODIFIER_SHIFT | WLR_MODIFIER_ALT | WLR_MODIFIER_LOGO) : 0;
  if (button == 0x110 && !(mods & (WLR_MODIFIER_ALT | WLR_MODIFIER_LOGO)))
    focus_toplevel(view, view_surface(view));
  server->decoration_pressed = view; server->decoration_button = part;
  server->decoration_press_button = button;
  bool paired = part == DECORATION_TITLE && decoration_double_click(view, button, time);
  server->decoration_title_pair = paired && button == 0x110;
  server->decoration_title_mods = mods;
  if (part != DECORATION_TITLE) server->decoration_click_view = 0;
  if (part == DECORATION_TITLE) {
    if (button == 0x110 && (mods & WLR_MODIFIER_SHIFT) && !(mods & WLR_MODIFIER_CTRL))
      view->selected = !view->selected;
    if (button == 0x112 && paired) view->selected = !view->selected; /* BTN_MIDDLE */
  }
  decoration_update(view);
  if (part == DECORATION_TITLE && button == 0x110 &&
      !((mods & WLR_MODIFIER_SHIFT) && !(mods & WLR_MODIFIER_CTRL)))
    begin_interactive(view, NEXTSPACE_CURSOR_MOVE, 0, true);
  uint32_t edges = part == DECORATION_TOP ? WLR_EDGE_TOP :
    part == DECORATION_LEFT ? WLR_EDGE_LEFT : part == DECORATION_RIGHT ? WLR_EDGE_RIGHT :
    part == DECORATION_BOTTOM ? WLR_EDGE_BOTTOM :
    part == DECORATION_BOTTOM_LEFT ? WLR_EDGE_BOTTOM | WLR_EDGE_LEFT :
    part == DECORATION_BOTTOM_RIGHT ? WLR_EDGE_BOTTOM | WLR_EDGE_RIGHT : 0;
  if (edges && button == 0x110) begin_interactive(view, NEXTSPACE_CURSOR_RESIZE, edges, true);
  return true;
}
