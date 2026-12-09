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
      wlr_scene_buffer_set_opacity(tile->dock_preview, source->dock_animation.snapshot ? 0.f : 1.f);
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

enum { DOCK_ANIMATION_DURATION_MS = 150, MINIMIZE_TILE_WAIT_MS = 300 };

/* Return true if the snapshot was replacing the real window. */
static bool dock_animation_finish(struct nextspace_toplevel *view)
{
  struct dock_animation *animation = &view->dock_animation;
  if (!animation->snapshot) return false;
  bool restoring = animation->restoring;
  g_clear_pointer(&animation->timer, wl_event_source_remove);
  wlr_scene_node_destroy(&animation->snapshot->node);
  *animation = (struct dock_animation){0};
  if (restoring) return true;

  struct nextspace_toplevel *tile;
  wl_list_for_each(tile, &view->server->toplevels, link)
    if (tile->dock_preview && tile->dock_preview_source == view->id)
      wlr_scene_buffer_set_opacity(tile->dock_preview, 1.f);
  return false;
}

static bool dock_animation_buffer_bounds(struct wlr_scene_buffer *buffer, struct wlr_box *box)
{
  if (!buffer || !wlr_scene_node_coords(&buffer->node, &box->x, &box->y)) return false;
  box->width = buffer->dst_width;
  box->height = buffer->dst_height;
  return !wlr_box_empty(box);
}

static bool dock_animation_tile_bounds(struct nextspace_toplevel *view, struct wlr_box *box)
{
  struct nextspace_toplevel *tile;
  wl_list_for_each(tile, &view->server->toplevels, link)
    if (tile->dock_preview_source == view->id && dock_animation_buffer_bounds(tile->dock_preview, box))
      return true;
  return false;
}

static bool dock_animation_restore_origin(struct nextspace_toplevel *view, struct wlr_box *origin)
{
  if (!view->minimized) return false;
  const struct dock_animation *animation = &view->dock_animation;
  if (!animation->snapshot) return dock_animation_tile_bounds(view, origin);

  /* Reverse from the current bounds if the window is already moving. */
  return dock_animation_buffer_bounds(animation->snapshot, origin) &&
    !wlr_box_equal(origin, &animation->frame);
}

static void dock_animation_place(const struct dock_animation *animation, const struct wlr_box *tile,
    double progress)
{
  const struct wlr_box *frame = &animation->frame;
  /* An attached dialog can give the live thumbnail a different aspect ratio. */
  double scale = fmin((double)tile->width / frame->width, (double)tile->height / frame->height);
  double width = frame->width * scale, height = frame->height * scale;
  double x = tile->x + (tile->width - width) / 2;
  double y = tile->y + (tile->height - height) / 2;
  wlr_scene_node_set_position(&animation->snapshot->node,
    lround(frame->x * (1 - progress) + x * progress), lround(frame->y * (1 - progress) + y * progress));
  wlr_scene_buffer_set_dest_size(animation->snapshot,
    MAX(1, lround(frame->width * (1 - progress) + width * progress)),
    MAX(1, lround(frame->height * (1 - progress) + height * progress)));
}

static int dock_animation_tick(void *data)
{
  struct nextspace_toplevel *view = data;
  struct dock_animation *animation = &view->dock_animation;
  if (view->server->locked || !view->server->shell_resource) goto finish;

  gint64 now = g_get_monotonic_time();
  if (animation->restoring) {
    struct wlr_box frame;
    if (!window_capture_bounds(view, &frame, true) || !wlr_box_equal(&frame, &animation->frame))
      goto finish;
  } else {
    struct wlr_box dock;
    bool waiting = wlr_box_empty(&animation->dock);
    if (dock_animation_tile_bounds(view, &dock)) {
      /* Start the movement once Workspace has placed the thumbnail. */
      if (waiting) animation->started_at = now;
      animation->dock = dock;
    } else if (!waiting || now - animation->started_at >= MINIMIZE_TILE_WAIT_MS * G_TIME_SPAN_MILLISECOND) {
      goto finish;
    }
  }

  if (!wlr_box_empty(&animation->dock)) {
    double t = (now - animation->started_at) / (double)(DOCK_ANIMATION_DURATION_MS * G_TIME_SPAN_MILLISECOND);
    if (t >= 1) goto finish;
    /* Ease out in the direction of travel. */
    double progress = t * (3 - t * t) / 2;
    dock_animation_place(animation, &animation->dock, animation->restoring ? 1 - progress : progress);
  }

  if (wl_event_source_timer_update(animation->timer, 16) == 0) return 0;

finish:
  if (dock_animation_finish(view)) policy_apply_visibility(view);
  return 0;
}

static void dock_animation_start(struct nextspace_toplevel *view, const struct wlr_box *restore_from)
{
  struct nextspace_server *server = view->server;
  if (server->locked || !server->shell_resource || (view->style & (64 | 128)) ||
      !policy_can_focus(view) || wl_resource_get_version(server->shell_resource) <
      NEXTSPACE_SHELL_V1_SET_DOCK_PREVIEW_SINCE_VERSION) return;

  struct wlr_box frame;
  if (!window_capture_bounds(view, &frame, false) || wlr_box_empty(&frame)) return;
  struct nextspace_output *output = policy_size_output(view, 0, NULL);
  if (!output) return;
  float scale = fminf(output->wlr_output->scale, 4096.f / MAX(frame.width, frame.height));
  struct wlr_buffer *buffer = scene_capture_buffer(server,
    MAX(1, lround(frame.width * scale)), MAX(1, lround(frame.height * scale)));
  if (!buffer) return;

  /* Animate a snapshot while focus and minimized state follow the real window. */
  struct wlr_scene_buffer *snapshot = NULL;
  struct scene_color_render render = {.server = server, .scale = scale, .output_x = frame.x, .output_y = frame.y};
  if (scene_color_begin(&render, buffer, true)) {
    bool drawn = dock_preview_draw_view(&render, view);
    if (scene_color_finish(&render) && drawn)
      snapshot = wlr_scene_buffer_create(server->desktop_tree, buffer);
  }
  wlr_buffer_drop(buffer);
  if (!snapshot) return;

  snapshot->point_accepts_input = dock_preview_accepts_input;
  struct wl_event_loop *loop = wl_display_get_event_loop(server->wl_display);
  struct dock_animation *animation = &view->dock_animation;
  *animation = (struct dock_animation){.snapshot = snapshot, .frame = frame,
    .timer = wl_event_loop_add_timer(loop, dock_animation_tick, view),
    .started_at = g_get_monotonic_time(), .desktop = server->desktop, .restoring = restore_from != NULL};
  if (!animation->timer || wl_event_source_timer_update(animation->timer, 16) < 0) {
    dock_animation_finish(view);
    return;
  }
  if (restore_from) animation->dock = *restore_from;
  dock_animation_place(animation, restore_from ? restore_from : &frame, restore_from ? 1 : 0);
  if (restore_from) policy_apply_visibility(view);
}

static void dock_restore_pointer_input(struct nextspace_server *server)
{
  struct nextspace_toplevel *view;
  wl_list_for_each(view, &server->toplevels, link) {
    if (view->dock_animation.restoring && wlr_box_contains_point(&view->dock_animation.frame,
        server->cursor->x, server->cursor->y)) {
      dock_animation_finish(view);
      policy_apply_visibility(view);
    }
  }
}
