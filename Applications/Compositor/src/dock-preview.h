/* Render minimized windows into their Workspace tiles. MIT license. */
static void dock_preview_schedule(struct nextspace_toplevel *tile)
{
  if (tile->dock_preview_dirty) return;
  tile->dock_preview_dirty = true;
  if (tile->server->locked || !policy_visible(tile)) return;
  struct wlr_scene_buffer *buffer = view_buffer(tile);
  if (buffer && buffer->primary_output) wlr_output_schedule_frame(buffer->primary_output->output);
}

static void dock_preview_changed(struct nextspace_toplevel *view)
{
  struct nextspace_toplevel *tile;
  wl_list_for_each(tile, &view->server->toplevels, link) {
    if (!tile->dock_preview_source) continue;
    if (tile == view || tile->dock_preview_source == view->id || tile->dock_preview_dialog == view->id ||
        (policy_parent(view) && policy_descendant(view, shell_view(view->server, tile->dock_preview_source))))
      dock_preview_schedule(tile);
  }
}

/* Video can be a desynchronized subsurface with its own commits and callbacks. */
struct dock_preview_surface {
  struct wlr_surface *surface;
  struct wl_listener commit, unmap, destroy;
};

static void dock_preview_surface_changed(struct wlr_surface *surface)
{
  struct wlr_surface *root = wlr_surface_get_root_surface(surface);
  struct wlr_xdg_toplevel *xdg = root ? wlr_xdg_toplevel_try_from_wlr_surface(root) : NULL;
  struct wlr_scene_tree *tree = xdg ? xdg->base->data : NULL;
  struct nextspace_toplevel *view = tree ? tree->node.data : NULL;
  if (view && (view->minimized || policy_parent(view))) dock_preview_changed(view);
}

static void dock_preview_surface_commit(struct wl_listener *listener, void *data)
{ dock_preview_surface_changed(data); }

static void dock_preview_surface_unmap(struct wl_listener *listener, void *data)
{
  struct dock_preview_surface *watch = wl_container_of(listener, watch, unmap);
  dock_preview_surface_changed(watch->surface);
}

static void dock_preview_surface_destroy(struct wl_listener *listener, void *data)
{
  struct dock_preview_surface *watch = wl_container_of(listener, watch, destroy);
  wl_list_remove(&watch->commit.link);
  wl_list_remove(&watch->unmap.link);
  wl_list_remove(&watch->destroy.link);
  free(watch);
}

static void dock_preview_new_surface(struct wl_listener *listener, void *data)
{
  struct wlr_surface *surface = data;
  struct dock_preview_surface *watch = calloc(1, sizeof(*watch));
  if (!watch) return;
  watch->surface = surface;
  watch->commit.notify = dock_preview_surface_commit;
  watch->unmap.notify = dock_preview_surface_unmap;
  watch->destroy.notify = dock_preview_surface_destroy;
  wl_signal_add(&surface->events.commit, &watch->commit);
  wl_signal_add(&surface->events.unmap, &watch->unmap);
  wl_signal_add(&surface->events.destroy, &watch->destroy);
}

static bool dock_preview_accepts_input(struct wlr_scene_buffer *buffer, double *sx, double *sy)
{ return false; }

static void dock_preview_send_frame(struct wlr_surface *surface, int x, int y, void *data)
{ wlr_surface_send_frame_done(surface, data); }

static void dock_preview_frame_done(struct wl_listener *listener, void *data)
{
  struct nextspace_toplevel *tile = wl_container_of(listener, tile, dock_preview_frame_done);
  struct wlr_scene_frame_done_event *event = data;
  if (tile->server->locked || !tile->server->shell_resource) return;
  struct nextspace_toplevel *source = shell_view(tile->server, tile->dock_preview_source);
  if (!source || !source->minimized) return;
  wlr_surface_for_each_surface(view_surface(source), dock_preview_send_frame, &event->when);
  struct nextspace_toplevel *dialog = shell_view(tile->server, tile->dock_preview_dialog);
  if (dialog) wlr_surface_for_each_surface(view_surface(dialog), dock_preview_send_frame, &event->when);
}

static void dock_preview_set_source(struct nextspace_toplevel *tile, uint32_t source)
{
  if (tile->dock_preview_source == source) return;
  if (tile->dock_preview) {
    wl_list_remove(&tile->dock_preview_frame_done.link);
    wlr_scene_node_destroy(&tile->dock_preview->node);
    wlr_swapchain_destroy(tile->dock_preview_swapchain);
    tile->dock_preview_swapchain = NULL;
  }
  tile->dock_preview = source ? wlr_scene_buffer_create(tile->scene_tree, NULL) : NULL;
  tile->dock_preview_source = tile->dock_preview ? source : 0;
  tile->dock_preview_dialog = 0;
  tile->dock_preview_dirty = false;
  if (!tile->dock_preview) return;
  tile->dock_preview->point_accepts_input = dock_preview_accepts_input;
  tile->dock_preview_frame_done.notify = dock_preview_frame_done;
  wl_signal_add(&tile->dock_preview->events.frame_done, &tile->dock_preview_frame_done);
  wlr_scene_node_set_enabled(&tile->dock_preview->node, false);
  dock_preview_schedule(tile);
}

static bool dock_preview_draw_view(struct scene_color_render *render, struct nextspace_toplevel *view)
{
  render->include_hidden = &view->scene_tree->node;
  render->omit_shadow = view->decoration;
  return scene_color_node(render, &view->scene_tree->node, 0, 0);
}

static void dock_preview_draw(struct nextspace_toplevel *tile, struct nextspace_toplevel *source,
    float output_scale)
{
  struct wlr_box box;
  if (!window_capture_bounds(source, &box, true) || wlr_box_empty(&box)) return;
  struct nextspace_toplevel *dialog = NULL, *view;
  wl_list_for_each(view, &source->server->toplevels, link) {
    struct wlr_box child;
    if (view == source || view->minimized || view->shell_hidden || view->client_hidden || view->lock_panel ||
        !policy_descendant(view, source) || !window_capture_bounds(view, &child, true) ||
        wlr_box_empty(&child)) continue;
    int right = MAX(box.x + box.width, child.x + child.width);
    int bottom = MAX(box.y + box.height, child.y + child.height);
    box.x = MIN(box.x, child.x);
    box.y = MIN(box.y, child.y);
    box.width = right - box.x;
    box.height = bottom - box.y;
    dialog = view;
    break;
  }

  /* Match the tile's six-point inset and leave room below for its app badge. */
  int size = tile->dock_tile_size;
  int inset = size * 6 / 64, badge = size * 20 / 64;
  int area_width = size - 2 * inset, area_height = size - inset - badge;
  double scale = fmin((double)area_width / box.width, (double)area_height / box.height);
  int width = MAX(1, lround(box.width * scale)), height = MAX(1, lround(box.height * scale));
  int pixel_width = MAX(1, lround(width * output_scale));
  int pixel_height = MAX(1, lround(height * output_scale));
  struct wlr_swapchain *swapchain = tile->dock_preview_swapchain;
  if (!swapchain || swapchain->width != pixel_width || swapchain->height != pixel_height) {
    swapchain = wlr_swapchain_create(tile->server->allocator, pixel_width, pixel_height, &scene_capture_format);
    if (!swapchain) return;
    wlr_swapchain_destroy(tile->dock_preview_swapchain);
    tile->dock_preview_swapchain = swapchain;
  }
  struct wlr_buffer *buffer = wlr_swapchain_acquire(swapchain);
  if (!buffer) return;
  struct scene_color_render render = {.server = tile->server, .scale = scale * output_scale,
    .output_x = box.x, .output_y = box.y};
  if (scene_color_begin(&render, buffer, true)) {
    bool ok = dock_preview_draw_view(&render, source) && (!dialog || dock_preview_draw_view(&render, dialog));
    if (scene_color_finish(&render) && ok) {
      tile->dock_preview_dialog = dialog ? dialog->id : 0;
      wlr_scene_buffer_set_dest_size(tile->dock_preview, width, height);
      wlr_scene_node_set_position(&tile->dock_preview->node,
        (size - width) / 2, inset + (area_height - height) / 2);
      wlr_scene_buffer_set_buffer(tile->dock_preview, buffer);
      wlr_scene_node_set_enabled(&tile->dock_preview->node, true);
    }
  }
  wlr_buffer_unlock(buffer);
}

static void dock_previews_update(struct nextspace_server *server, struct wlr_scene_output *output)
{
  if (server->locked || !server->shell_resource || !output) return;
  float scale = output->output->scale;
  struct nextspace_toplevel *tile;
  wl_list_for_each(tile, &server->toplevels, link) {
    if (!tile->dock_preview_source || !tile->dock_tile_size || !policy_visible(tile) ||
        (!tile->dock_preview_dirty && scale == tile->dock_preview_scale)) continue;
    struct wlr_scene_buffer *buffer = view_buffer(tile);
    if (!buffer || buffer->primary_output != output) continue;
    tile->dock_preview_dirty = false;
    tile->dock_preview_scale = scale;
    struct nextspace_toplevel *source = shell_view(server, tile->dock_preview_source);
    if (source && source->minimized) {
      dock_preview_draw(tile, source, scale);
    } else {
      tile->dock_preview_dialog = 0;
      wlr_scene_node_set_enabled(&tile->dock_preview->node, false);
      wlr_scene_buffer_set_buffer(tile->dock_preview, NULL);
    }
  }
}
