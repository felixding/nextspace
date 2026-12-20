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

static void dock_buffer_place(struct wlr_scene_buffer *buffer, struct wlr_box box)
{
  wlr_scene_node_set_position(&buffer->node, box.x, box.y);
  wlr_scene_buffer_set_dest_size(buffer, box.width, box.height);
}

static struct wlr_box dock_preview_geometry(int size, int source_width, int source_height,
    double *scale)
{
  /* Match the tile's six-point inset and leave room below for its app badge. */
  int inset = size * 6 / 64, badge = size * 20 / 64;
  int area_width = size - 2 * inset, area_height = size - inset - badge;
  double fit = fmin((double)area_width / source_width, (double)area_height / source_height);
  int width = MAX(1, lround(source_width * fit)), height = MAX(1, lround(source_height * fit));
  if (scale) *scale = fit;
  return (struct wlr_box){(size - width) / 2, inset + (area_height - height) / 2, width, height};
}

static void dock_preview_place(struct nextspace_toplevel *tile)
{
  if (!tile->dock_preview || !tile->dock_preview_width || !tile->dock_preview_height) return;
  dock_buffer_place(tile->dock_preview, dock_preview_geometry(tile->dock_tile_size,
    tile->dock_preview_width, tile->dock_preview_height, NULL));
}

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
  tile->dock_preview_width = tile->dock_preview_height = 0;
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

  /* Render at the final size throughout reflow, and scale the same buffer
     with the tile instead of reallocating its swapchain on every frame. */
  int size = tile->dock_tile_motion.active ? tile->dock_tile_motion.target.width : tile->dock_tile_size;
  double scale;
  struct wlr_box geometry = dock_preview_geometry(size, box.width, box.height, &scale);
  int pixel_width = MAX(1, lround(geometry.width * output_scale));
  int pixel_height = MAX(1, lround(geometry.height * output_scale));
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
      tile->dock_preview_width = box.width;
      tile->dock_preview_height = box.height;
      dock_preview_place(tile);
      wlr_scene_buffer_set_buffer(tile->dock_preview, buffer);
      wlr_scene_buffer_set_opacity(tile->dock_preview,
        source->dock_animation.snapshot && source->dock_animation.target_tile == tile->id ? 0.f : 1.f);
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
      tile->dock_preview_width = tile->dock_preview_height = 0;
      wlr_scene_node_set_enabled(&tile->dock_preview->node, false);
      wlr_scene_buffer_set_buffer(tile->dock_preview, NULL);
    }
  }
}

enum { DOCK_ANIMATION_DURATION_MS = 150, MINIMIZE_TILE_WAIT_MS = 300 };

static void dock_schedule_frames(struct nextspace_server *server)
{
  struct nextspace_output *output;
  wl_list_for_each(output, &server->outputs, link)
    if (output->wlr_output->enabled) wlr_output_schedule_frame(output->wlr_output);
}

static double dock_ease_out(double t)
{
  t = CLAMP(t, 0., 1.);
  return t * (3 - t * t) / 2;
}

static struct wlr_box dock_interpolate_box(struct wlr_box from, struct wlr_box to, double progress)
{
  return (struct wlr_box){
    lround(from.x + (to.x - from.x) * progress),
    lround(from.y + (to.y - from.y) * progress),
    MAX(1, lround(from.width + (to.width - from.width) * progress)),
    MAX(1, lround(from.height + (to.height - from.height) * progress)),
  };
}

static struct wlr_scene_buffer *dock_capture_snapshot(struct nextspace_toplevel *view,
    struct wlr_box frame, struct wlr_scene_tree *parent)
{
  struct nextspace_server *server = view->server;
  struct nextspace_output *output = policy_size_output(view, 0, NULL);
  if (!output) return NULL;
  float scale = fminf(output->wlr_output->scale, 4096.f / MAX(frame.width, frame.height));
  struct wlr_buffer *buffer = scene_capture_buffer(server,
    MAX(1, lround(frame.width * scale)), MAX(1, lround(frame.height * scale)));
  if (!buffer) return NULL;
  struct wlr_scene_buffer *snapshot = NULL;
  struct scene_color_render render = {.server = server, .scale = scale, .output_x = frame.x, .output_y = frame.y};
  if (scene_color_begin(&render, buffer, true)) {
    bool drawn = dock_preview_draw_view(&render, view);
    if (scene_color_finish(&render) && drawn)
      snapshot = wlr_scene_buffer_create(parent, buffer);
  }
  wlr_buffer_drop(buffer);
  if (snapshot) snapshot->point_accepts_input = dock_preview_accepts_input;
  return snapshot;
}

static void dock_tile_apply(struct nextspace_toplevel *view, struct wlr_box box)
{
  wlr_scene_node_set_position(&view->scene_tree->node, box.x, box.y);
  if (view->dock_tile_size != (uint32_t)box.width) {
    view->dock_tile_size = box.width;
    apply_dock_tile_size(view);
    dock_preview_place(view);
  }
}

static void dock_tile_stop(struct nextspace_toplevel *view)
{
  if (!view->dock_tile_motion.active) return;
  bool resized = view->dock_tile_size != (uint32_t)view->dock_tile_motion.target.width;
  view->dock_tile_motion = (struct dock_tile_motion){0};
  if (resized && view->dock_preview_source) dock_preview_schedule(view);
  application_position(view);
}

static void dock_tile_place(struct nextspace_toplevel *view, int x, int y, uint32_t size)
{
  uint32_t previous = view->dock_tile_size;
  view->dock_tile_size = size;
  constrain_position(view, &x, &y);
  view->dock_tile_size = previous;
  struct wlr_box target = {x, y, size, size};
  struct dock_tile_motion *motion = &view->dock_tile_motion;
  if (motion->active && wlr_box_equal(&motion->target, &target)) return;
  uint32_t previous_target = motion->active ? (uint32_t)motion->target.width : previous;
  struct wlr_box from = {view->scene_tree->node.x, view->scene_tree->node.y, previous, previous};
  bool first = !previous;
  if (first) {
    int initial = MAX(1, size * 3 / 4);
    from = (struct wlr_box){x + size - initial, y + (size - initial) / 2, initial, initial};
  }
  view->automatically_placed = false;
  if (view->server->locked || (!first && !policy_visible(view)) || wlr_box_equal(&from, &target)) {
    *motion = (struct dock_tile_motion){0};
    dock_tile_apply(view, target);
  } else {
    *motion = (struct dock_tile_motion){.from = from, .target = target, .active = true};
    dock_tile_apply(view, from);
    dock_schedule_frames(view->server);
  }
  if (size != previous_target && view->dock_preview_source) dock_preview_schedule(view);
  if (first && (view->style & 128)) policy_apply_visibility(view);
  application_position(view);
  policy_refresh_pointer(view->server);
}

static bool dock_tile_step(struct nextspace_toplevel *view, int64_t now)
{
  struct dock_tile_motion *motion = &view->dock_tile_motion;
  if (!motion->active) return false;
  if (!motion->started_at) motion->started_at = now;
  double t = (now - motion->started_at) / (double)(DOCK_ANIMATION_DURATION_MS * G_TIME_SPAN_MILLISECOND);
  if (t >= 1 || view->server->locked || !view->server->shell_resource || !policy_visible(view)) {
    dock_tile_apply(view, motion->target);
    dock_tile_stop(view);
    return false;
  }
  dock_tile_apply(view, dock_interpolate_box(motion->from, motion->target, dock_ease_out(t)));
  return true;
}

struct dock_departure {
  struct wlr_scene_buffer *snapshot;
  struct wlr_box frame;
  uint32_t tile_id;
  int64_t started_at;
};

static void dock_departure_clear(void *data)
{
  struct dock_departure *departure = data;
  wlr_scene_node_destroy(&departure->snapshot->node);
}

static void dock_tile_depart(struct nextspace_toplevel *view)
{
  struct nextspace_server *server = view->server;
  if (!view->dock_tile_size || !view->mapped || !policy_visible(view) ||
      server->locked || !server->shell_resource || !view_buffer(view)) return;
  struct nextspace_toplevel *source = shell_view(server, view->dock_preview_source);
  /* The restoring window itself replaces its thumbnail. */
  if (source && !source->minimized) return;
  struct wlr_box frame;
  if (!window_capture_bounds(view, &frame, false) || wlr_box_empty(&frame)) return;
  struct wlr_scene_buffer *snapshot = dock_capture_snapshot(view, frame, view->scene_tree->node.parent);
  if (!snapshot) return;
  dock_buffer_place(snapshot, frame);
  if (!server->dock_departures) {
    server->dock_departures = g_array_new(false, false, sizeof(struct dock_departure));
    g_array_set_clear_func(server->dock_departures, dock_departure_clear);
  }
  struct dock_departure departure = {.snapshot = snapshot, .frame = frame, .tile_id = view->id};
  g_array_append_val(server->dock_departures, departure);
  dock_schedule_frames(server);
}

static bool dock_departures_step(struct nextspace_server *server, int64_t now)
{
  if (!server->dock_departures) return false;
  if (server->locked || !server->shell_resource) {
    g_clear_pointer(&server->dock_departures, g_array_unref);
    return false;
  }
  for (unsigned i = 0; i < server->dock_departures->len;) {
    struct dock_departure *departure = &g_array_index(server->dock_departures, struct dock_departure, i);
    if (!departure->started_at) departure->started_at = now;
    double t = (now - departure->started_at) / (double)(DOCK_ANIMATION_DURATION_MS * G_TIME_SPAN_MILLISECOND);
    struct nextspace_toplevel *tile = shell_view(server, departure->tile_id);
    if (t >= 1 || (tile && policy_visible(tile))) {
      g_array_remove_index_fast(server->dock_departures, i);
      continue;
    }
    double progress = dock_ease_out(t);
    struct wlr_box frame = departure->frame;
    struct wlr_box target = {frame.x + frame.width, frame.y + frame.height / 2, 1, 1};
    dock_buffer_place(departure->snapshot, dock_interpolate_box(frame, target, progress));
    wlr_scene_buffer_set_opacity(departure->snapshot, 1 - progress);
    i++;
  }
  if (!server->dock_departures->len) g_clear_pointer(&server->dock_departures, g_array_unref);
  return server->dock_departures != NULL;
}

/* Return true if the snapshot was replacing the real window. */
static bool dock_animation_finish(struct nextspace_toplevel *view)
{
  struct dock_animation *animation = &view->dock_animation;
  if (!animation->snapshot) return false;
  bool restoring = animation->restoring;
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

static struct nextspace_toplevel *dock_animation_tile(struct nextspace_toplevel *view,
    struct nextspace_output *output, struct wlr_box *box)
{
  struct wlr_box bounds;
  if (output) wlr_output_layout_get_box(view->server->output_layout, output->wlr_output, &bounds);
  struct nextspace_toplevel *tile;
  wl_list_for_each(tile, &view->server->toplevels, link)
    if (tile->dock_preview_source == view->id && policy_visible(tile) &&
        dock_animation_buffer_bounds(tile->dock_preview, box) && (!output ||
          wlr_box_contains_point(&bounds, box->x + box->width / 2, box->y + box->height / 2)))
      return tile;
  return NULL;
}

static bool dock_visible_on_output(struct nextspace_output *output)
{
  if (!output) return false;
  struct nextspace_toplevel *tile;
  wl_list_for_each(tile, &output->server->toplevels, link)
    if ((tile->style & 64) && tile->dock_tile_size && policy_visible(tile) &&
        policy_size_output(tile, 0, NULL) == output) return true;
  return false;
}

static bool dock_animation_restore_origin(struct nextspace_toplevel *view,
    struct nextspace_output *output, struct wlr_box *origin)
{
  if (!view->minimized) return false;
  const struct dock_animation *animation = &view->dock_animation;
  struct nextspace_output *source = policy_size_output(view, 0, NULL);
  struct wlr_box tile_bounds;
  struct nextspace_toplevel *tile = dock_animation_tile(view, output ?: source, &tile_bounds);
  if (!tile && !output) tile = dock_animation_tile(view, NULL, &tile_bounds);
  if (!animation->snapshot || (output && (!tile || tile->id != animation->target_tile))) {
    if (!tile) return false;
    *origin = tile_bounds;
    return true;
  }

  /* Reverse from the current bounds if the window is already moving. */
  if (dock_animation_buffer_bounds(animation->snapshot, origin) &&
      !wlr_box_equal(origin, &animation->frame)) return true;
  if (!tile) return false;
  *origin = tile_bounds;
  return true;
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
  struct wlr_box target = {lround(x), lround(y), MAX(1, lround(width)), MAX(1, lround(height))};
  dock_buffer_place(animation->snapshot, dock_interpolate_box(*frame, target, progress));
}

static bool dock_animation_step(struct nextspace_toplevel *view, int64_t now)
{
  struct dock_animation *animation = &view->dock_animation;
  if (!animation->snapshot) return false;
  if (view->server->locked || !view->server->shell_resource) goto finish;

  if (animation->restoring) {
    struct wlr_box frame;
    if (!window_capture_bounds(view, &frame, true) || !wlr_box_equal(&frame, &animation->frame))
      goto finish;
  } else {
    struct wlr_box dock;
    struct nextspace_toplevel *tile;
    if (animation->target_tile) {
      tile = shell_view(view->server, animation->target_tile);
      if (!tile || tile->dock_preview_source != view->id || !policy_visible(tile) ||
          !dock_animation_buffer_bounds(tile->dock_preview, &dock)) goto finish;
    } else {
      struct nextspace_output *source = policy_size_output(view, 0, NULL);
      bool timeout = now - animation->started_at >= MINIMIZE_TILE_WAIT_MS * G_TIME_SPAN_MILLISECOND;
      tile = dock_animation_tile(view, source, &dock);
      /* A local thumbnail may take one frame longer than a replica. */
      if (!tile && (!dock_visible_on_output(source) || timeout))
        tile = dock_animation_tile(view, NULL, &dock);
      if (!tile) {
        if (timeout) goto finish;
        return true;
      }
      animation->target_tile = tile->id;
      animation->started_at = now;
      wlr_scene_buffer_set_opacity(tile->dock_preview, 0.f);
    }
    animation->dock = dock;
  }

  if (!wlr_box_empty(&animation->dock)) {
    double t = (now - animation->started_at) / (double)(DOCK_ANIMATION_DURATION_MS * G_TIME_SPAN_MILLISECOND);
    if (t >= 1) goto finish;
    /* Ease out in the direction of travel. */
    double progress = dock_ease_out(t);
    dock_animation_place(animation, &animation->dock, animation->restoring ? 1 - progress : progress);
  }

  return true;

finish:
  if (dock_animation_finish(view)) policy_apply_visibility(view);
  return false;
}

static void dock_animation_start(struct nextspace_toplevel *view, const struct wlr_box *restore_from)
{
  struct nextspace_server *server = view->server;
  if (server->locked || !server->shell_resource || (view->style & (64 | 128)) ||
      !policy_can_focus(view) || wl_resource_get_version(server->shell_resource) <
      NEXTSPACE_SHELL_V1_SET_DOCK_PREVIEW_SINCE_VERSION) return;

  struct wlr_box frame;
  if (!window_capture_bounds(view, &frame, false) || wlr_box_empty(&frame)) return;

  /* Animate a snapshot while focus and minimized state follow the real window. */
  struct wlr_scene_buffer *snapshot = dock_capture_snapshot(view, frame, server->desktop_tree);
  if (!snapshot) return;

  struct dock_animation *animation = &view->dock_animation;
  *animation = (struct dock_animation){.snapshot = snapshot, .frame = frame,
    .started_at = g_get_monotonic_time(), .desktop = server->desktop, .restoring = restore_from != NULL};
  if (restore_from) animation->dock = *restore_from;
  dock_animation_place(animation, restore_from ? restore_from : &frame, restore_from ? 1 : 0);
  if (restore_from) policy_apply_visibility(view);
  dock_schedule_frames(server);
}

static void dock_frame_update(struct nextspace_server *server, struct wlr_scene_output *output)
{
  int64_t now = g_get_monotonic_time();
  bool active = dock_departures_step(server, now);
  bool moved = false;
  struct nextspace_toplevel *view, *next;
  wl_list_for_each_safe(view, next, &server->toplevels, link) {
    moved |= view->dock_tile_motion.active;
    active |= dock_tile_step(view, now);
  }
  if (moved) policy_refresh_pointer(server);
  dock_previews_update(server, output);
  wl_list_for_each_safe(view, next, &server->toplevels, link)
    active |= dock_animation_step(view, now);
  if (active && output) wlr_output_schedule_frame(output->output);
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
