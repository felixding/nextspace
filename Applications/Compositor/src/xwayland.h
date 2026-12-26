/* Rootless X11 surfaces use the same window policy and decorations as xdg toplevels. */
#include "xdg-output-server-protocol.h"

struct nextspace_x11_window {
  struct nextspace_toplevel view;
  struct wl_list link;
  struct wl_listener associate, dissociate, configure, geometry, decorations;
  struct wl_listener override_redirect, activate;
  bool managed;
};

static bool xwayland_accept_input(struct wlr_scene_buffer *buffer,double *x,double *y)
{
  struct wlr_scene_surface *surface=wlr_scene_surface_try_from_buffer(buffer);
  if (!surface || buffer->dst_width<=0 || buffer->dst_height<=0) return false;
  *x *= (double)surface->surface->current.width/buffer->dst_width;
  *y *= (double)surface->surface->current.height/buffer->dst_height;
  return wlr_surface_point_accepts_input(surface->surface,*x,*y);
}

static void xwayland_update_buffer(struct nextspace_toplevel *view)
{
  if (!view->scene_tree) return;
  struct wlr_scene_buffer *buffer=view_buffer(view);
  struct wlr_box content=view_content_geometry(view);
  if (!buffer || content.width<=0 || content.height<=0 || view->shaded) return;
  wlr_scene_buffer_set_dest_size(buffer,content.width,content.height);
  buffer->point_accepts_input=xwayland_accept_input;
  pixman_region32_t opaque;
  pixman_region32_init(&opaque);
  wlr_scene_buffer_set_opaque_region(buffer,&opaque);
  pixman_region32_fini(&opaque);
}

/* X11 coordinates are device pixels. Wayland clients retain the compositor's
   logical output layout; Xwayland alone receives the physical extent so its
   root window and pointer are never clipped at the scaled logical boundary. */
static void xwayland_output_details(void *data)
{
  struct nextspace_server *server=data;
  server->xwayland_output_idle=NULL;
  if (!server->xwayland || !server->xdg_output_manager || !server->xwayland->server->client) return;
  struct wl_client *client=server->xwayland->server->client;
  struct wlr_xdg_output_v1 *output;
  wl_list_for_each(output,&server->xdg_output_manager->outputs,link) {
    struct wlr_output_layout_output *layout=output->layout_output;
    int width,height;
    wlr_output_transformed_resolution(layout->output,&width,&height);
    struct wl_resource *resource;
    wl_resource_for_each(resource,&output->resources) {
      if (wl_resource_get_client(resource)!=client) continue;
      zxdg_output_v1_send_logical_position(resource,xwayland_device(server,layout->x),xwayland_device(server,layout->y));
      zxdg_output_v1_send_logical_size(resource,width,height);
      if (wl_resource_get_version(resource)<3) zxdg_output_v1_send_done(resource);
      else wlr_output_schedule_done(layout->output);
    }
  }
}

static void xwayland_work_area(struct nextspace_server *server)
{
  if (!server->xwayland || !server->xwayland->xwm) return;
  struct nextspace_output *output = output_by_id(server, server->primary_output_id);
  if (!output) return;
  unsigned scale=lround(output->wlr_output->scale*120);
  unsigned previous=server->x11_scale120?server->x11_scale120:120;
  xcb_connection_t *xwm=wlr_xwayland_get_xwm_connection(server->xwayland);
  if (server->x11_scale_atom && xwm) {
    xcb_screen_t *screen=xcb_setup_roots_iterator(xcb_get_setup(xwm)).data;
    if (screen) xcb_change_property(xwm,XCB_PROP_MODE_REPLACE,screen->root,server->x11_scale_atom,
      XCB_ATOM_CARDINAL,32,1,&scale);
    xcb_flush(xwm);
  }
  if (scale && scale!=previous) {
    struct nextspace_x11_window *window;
    wl_list_for_each(window,&server->xwayland_windows,link) {
      struct nextspace_toplevel *view=&window->view;
      if (!view->mapped || !window->managed) continue;
      struct wlr_box content=view_content_geometry(view);
      server->x11_scale120=scale;
      xwayland_configure_view(view,content.width,content.height);
      server->x11_scale120=previous;
    }
  }
  server->x11_scale120=scale;
  struct wlr_box work;
  output_work_area(output, &work);
  work.x=xwayland_device(server,work.x);work.y=xwayland_device(server,work.y);
  work.width=xwayland_device(server,work.width);work.height=xwayland_device(server,work.height);
  wlr_xwayland_set_workareas(server->xwayland, &work, 1);
  /* Run after the ordinary layout listeners have sent logical details. */
  if (!server->xwayland_output_idle)
    server->xwayland_output_idle=wl_event_loop_add_idle(wl_display_get_event_loop(server->wl_display),xwayland_output_details,server);
}

static void xwayland_update_popups(struct nextspace_server *server)
{
  if (!server->xwayland) return;
  struct nextspace_toplevel *focus = view_for_surface(server, server->seat->keyboard_state.focused_surface);
  struct nextspace_x11_window *window;
  wl_list_for_each(window, &server->xwayland_windows, link) {
    struct nextspace_toplevel *view = &window->view;
    if (window->managed || !view->scene_tree) continue;
    struct nextspace_toplevel *parent = policy_parent(view);
    bool visible = view->xsurface->surface->mapped && focus && focus->xsurface &&
      (!parent || policy_visible(parent)) &&
      (!view_pid(view) || !view_pid(focus) || view_pid(view) == view_pid(focus));
    wlr_scene_node_set_enabled(&view->scene_tree->node, visible);
  }
}

static void xwayland_frame_extents(struct nextspace_toplevel *view)
{
  struct nextspace_server *server = view->server;
  xcb_connection_t *xwm = wlr_xwayland_get_xwm_connection(server->xwayland);
  if (!xwm || !server->x11_frame_extents) return;
  struct ns_frame_extents frame = decoration_visible(view) ? view->frame : (struct ns_frame_extents){0};
  uint32_t extents[] = {xwayland_device(server,frame.left),xwayland_device(server,frame.right),
    xwayland_device(server,frame.top),xwayland_device(server,frame.bottom)};
  xcb_change_property(xwm, XCB_PROP_MODE_REPLACE, view->xsurface->window_id,
    server->x11_frame_extents, XCB_ATOM_CARDINAL, 32, 4, extents);
  xcb_flush(xwm);
}

static void xwayland_update_decoration(struct nextspace_toplevel *view)
{
  struct wlr_xwayland_surface *xs = view->xsurface;
  bool enabled = xs->decorations == WLR_XWAYLAND_SURFACE_DECORATIONS_ALL &&
    !wlr_xwayland_surface_has_window_type(xs, WLR_XWAYLAND_NET_WM_WINDOW_TYPE_SPLASH);
  if (enabled && !decoration_get(view)) return;
  if (view->server_decorated != enabled) {
    struct ns_frame_extents old = view->server_decorated ? view->frame : (struct ns_frame_extents){0};
    struct ns_frame_extents next = enabled ? view->frame : (struct ns_frame_extents){0};
    view->server_decorated = enabled;
    view->title_height = next.top;
    if (!enabled && view->shaded) policy_set_shaded(view, false);
    if (view->mapped && !view->fullscreen && !view->maximized)
      view_move(view, view->scene_tree->node.x + old.left - next.left,
                      view->scene_tree->node.y + old.top - next.top);
  }
  decoration_update(view);
  xwayland_frame_extents(view);
}

static char *xwayland_menu_property(xcb_connection_t *xwm, xcb_window_t window,
    xcb_atom_t property, unsigned limit)
{
  if (!property) return NULL;
  xcb_get_property_cookie_t cookie = xcb_get_property(xwm, false, window, property,
    XCB_GET_PROPERTY_TYPE_ANY, 0, (limit + 3) / 4);
  xcb_get_property_reply_t *reply = xcb_get_property_reply(xwm, cookie, NULL);
  char *value = NULL;
  if (reply && reply->format == 8 && !reply->bytes_after) {
    int length = xcb_get_property_value_length(reply);
    const char *bytes = xcb_get_property_value(reply);
    if (length > 0 && length <= (int)limit && !memchr(bytes, '\0', length))
      value = strndup(bytes, length);
  }
  free(reply);
  return value;
}

static void xwayland_read_menu(struct nextspace_toplevel *view)
{
  struct nextspace_server *server = view->server;
  xcb_connection_t *xwm = wlr_xwayland_get_xwm_connection(server->xwayland);
  if (!xwm) return;
  xcb_window_t xid = view->xsurface->window_id;
  char *service = xwayland_menu_property(xwm, xid, server->x11_menu_service, 255);
  char *path = xwayland_menu_property(xwm, xid, server->x11_menu_path, 4096);
  free(view->x11_menu_service);
  free(view->x11_menu_path);
  view->x11_menu_service = service;
  view->x11_menu_path = path;
  view->shell_state.valid = false;
  shell_window_changed(view);
}

static bool xwayland_handle_event(struct wlr_xwayland *xwayland, xcb_generic_event_t *event)
{
  if ((event->response_type & 0x7f) != XCB_PROPERTY_NOTIFY) return false;
  struct nextspace_server *server = xwayland->data;
  const xcb_property_notify_event_t *property = (const xcb_property_notify_event_t *)event;
  bool menu = property->atom == server->x11_menu_service || property->atom == server->x11_menu_path;
  if (!menu) return false;
  struct nextspace_x11_window *window;
  wl_list_for_each(window, &server->xwayland_windows, link) {
    struct nextspace_toplevel *view = &window->view;
    if (view->xsurface->window_id == property->window && window->managed && view->mapped) {
      xwayland_read_menu(view);
      break;
    }
  }
  return menu;
}

static unsigned xwayland_maximize_axes(struct wlr_xwayland_surface *xs)
{
  return (xs->maximized_horz ? MAXIMIZE_HORIZONTAL : 0) |
    (xs->maximized_vert ? MAXIMIZE_VERTICAL : 0);
}

static void xwayland_map(struct wl_listener *listener, void *data)
{
  struct nextspace_toplevel *view = wl_container_of(listener, view, map);
  struct nextspace_x11_window *window = wl_container_of(view, window, view);
  struct wlr_xwayland_surface *xs = view->xsurface;
  xwayland_update_buffer(view);
  if (!window->managed) {
    wlr_scene_node_set_position(&view->scene_tree->node,xwayland_logical(view->server,xs->x),
      xwayland_logical(view->server,xs->y));
    wlr_scene_node_raise_to_top(&view->scene_tree->node);
    xwayland_update_popups(view->server);
    policy_refresh_pointer(view->server);
    return;
  }
  view->desktop = view->server->desktop;
  view->minimized = false;
  xwayland_update_decoration(view);
  xwayland_read_menu(view);
  map_toplevel(view);
  unsigned maximized = xwayland_maximize_axes(xs);
  if (maximized || xs->fullscreen) policy_set_size_state(view, maximized, xs->fullscreen, NULL);
  if (xs->minimized) policy_set_minimized(view, true);
}

static void xwayland_unmap(struct wl_listener *listener, void *data)
{
  struct nextspace_toplevel *view = wl_container_of(listener, view, unmap);
  struct nextspace_x11_window *window = wl_container_of(view, window, view);
  wlr_scene_node_set_enabled(&view->scene_tree->node, false);
  if (window->managed) unmap_toplevel(view);
  else policy_refresh_pointer(view->server);
}

static void xwayland_commit(struct wl_listener *listener, void *data)
{
  struct nextspace_toplevel *view = wl_container_of(listener, view, commit);
  xwayland_update_buffer(view);
  if (!view->mapped) return;
  policy_center_fullscreen(view);
  contain_foreign_dialog(view);
  decoration_update(view);
  shell_window_changed(view);
}

static void xwayland_associate(struct wl_listener *listener, void *data)
{
  struct nextspace_x11_window *window = wl_container_of(listener, window, associate);
  struct nextspace_toplevel *view = &window->view;
  struct wlr_xwayland_surface *xs = view->xsurface;
  window->managed = !xs->override_redirect;
  struct wlr_scene_tree *layer = window->managed ? policy_view_layer(view, 0) :
    policy_layer(view->server, MODAL_PANEL_LEVEL + 1);
  if (!layer) return;
  view->scene_tree = wlr_scene_tree_create(layer);
  if (!view->scene_tree) return;
  view->content_tree = wlr_scene_tree_create(view->scene_tree);
  if (!view->content_tree || !wlr_scene_subsurface_tree_create(view->content_tree, xs->surface)) {
    wlr_scene_node_destroy(&view->scene_tree->node);
    view->scene_tree = view->content_tree = NULL;
    return;
  }
  wlr_scene_node_set_enabled(&view->scene_tree->node, false);
  if (window->managed) view->scene_tree->node.data = view;
  view->map.notify = xwayland_map;
  wl_signal_add(&xs->surface->events.map, &view->map);
  view->unmap.notify = xwayland_unmap;
  wl_signal_add(&xs->surface->events.unmap, &view->unmap);
  view->commit.notify = xwayland_commit;
  wl_signal_add(&xs->surface->events.commit, &view->commit);
  if (xs->surface->mapped) xwayland_map(&view->map, NULL);
}

static void xwayland_dissociate(struct wl_listener *listener, void *data)
{
  struct nextspace_x11_window *window = wl_container_of(listener, window, dissociate);
  struct nextspace_toplevel *view = &window->view;
  if (!view->scene_tree) return;
  xwayland_unmap(&view->unmap, NULL);
  wl_list_remove(&view->map.link);
  wl_list_remove(&view->unmap.link);
  wl_list_remove(&view->commit.link);
  decoration_finish(view);
  wlr_scene_node_destroy(&view->scene_tree->node);
  view->scene_tree = view->content_tree = NULL;
}

static void xwayland_override_redirect(struct wl_listener *listener, void *data)
{
  struct nextspace_x11_window *window = wl_container_of(listener, window, override_redirect);
  if (!window->view.xsurface->surface) return;
  xwayland_dissociate(&window->dissociate, NULL);
  xwayland_associate(&window->associate, NULL);
}

static void xwayland_geometry(struct wl_listener *listener, void *data)
{
  struct nextspace_x11_window *window = wl_container_of(listener, window, geometry);
  struct nextspace_toplevel *view = &window->view;
  if (!window->managed && view->scene_tree)
    wlr_scene_node_set_position(&view->scene_tree->node,
      xwayland_logical(view->server,view->xsurface->x),xwayland_logical(view->server,view->xsurface->y));
}

static void xwayland_decorations(struct wl_listener *listener, void *data)
{
  struct nextspace_x11_window *window = wl_container_of(listener, window, decorations);
  if (window->managed && window->view.scene_tree) xwayland_update_decoration(&window->view);
}

static void xwayland_request_configure(struct wl_listener *listener, void *data)
{
  struct nextspace_x11_window *window = wl_container_of(listener, window, configure);
  struct nextspace_toplevel *view = &window->view;
  struct wlr_xwayland_surface_configure_event *event = data;
  struct wlr_xwayland_surface *xs = view->xsurface;
  int x = event->mask & XCB_CONFIG_WINDOW_X ? event->x : xs->x;
  int y = event->mask & XCB_CONFIG_WINDOW_Y ? event->y : xs->y;
  int width = event->mask & XCB_CONFIG_WINDOW_WIDTH ? event->width : xs->width;
  int height = event->mask & XCB_CONFIG_WINDOW_HEIGHT ? event->height : xs->height;
  if (!view->mapped || xs->override_redirect) {
    wlr_xwayland_surface_configure(xs, x, y, width, height);
    return;
  }
  x=xwayland_logical(view->server,x);y=xwayland_logical(view->server,y);
  width=xwayland_logical(view->server,width);height=xwayland_logical(view->server,height);
  struct ns_frame_extents frame = decoration_visible(view) ? view->frame : (struct ns_frame_extents){0};
  if (!view->maximized && !view->fullscreen && view != view->server->grabbed_toplevel) {
    /* The X request moves the content origin. Keep placement policy and
       decoration offsets in frame coordinates. */
    x -= frame.left;
    y -= frame.top;
    if (x != view->scene_tree->node.x || y != view->scene_tree->node.y) {
      view->automatically_placed = false;
      constrain_position(view, &x, &y);
      view_move(view, x, y);
    }
    view_resize(view, width + ns_frame_horizontal(frame), height + ns_frame_vertical(frame));
  }
  /* ICCCM requires a synthetic ConfigureNotify for denied requests too. */
  if (view->maximized || view->fullscreen || view == view->server->grabbed_toplevel ||
      (width == xs->width && height == xs->height && x + frame.left != xs->x))
    wlr_xwayland_surface_configure(xs, xs->x, xs->y, xs->width, xs->height);
}

static void xwayland_request_move(struct wl_listener *listener, void *data)
{
  struct nextspace_toplevel *view = wl_container_of(listener, view, request_move);
  begin_interactive(view, NEXTSPACE_CURSOR_MOVE, 0, false);
}

static void xwayland_request_resize(struct wl_listener *listener, void *data)
{
  struct nextspace_toplevel *view = wl_container_of(listener, view, request_resize);
  struct wlr_xwayland_resize_event *event = data;
  begin_interactive(view, NEXTSPACE_CURSOR_RESIZE, event->edges, false);
}

static void xwayland_request_minimize(struct wl_listener *listener, void *data)
{
  struct nextspace_toplevel *view = wl_container_of(listener, view, request_minimize);
  struct wlr_xwayland_minimize_event *event = data;
  if (view->mapped) policy_set_minimized(view, event->minimize);
}

static void xwayland_request_maximize(struct wl_listener *listener, void *data)
{
  struct nextspace_toplevel *view = wl_container_of(listener, view, request_maximize);
  if (view->mapped)
    policy_set_size_state(view, xwayland_maximize_axes(view->xsurface), view->fullscreen, NULL);
}

static void xwayland_request_fullscreen(struct wl_listener *listener, void *data)
{
  struct nextspace_toplevel *view = wl_container_of(listener, view, request_fullscreen);
  if (view->mapped) policy_set_fullscreen(view, view->xsurface->fullscreen, NULL);
}

static void xwayland_request_activate(struct wl_listener *listener, void *data)
{
  struct nextspace_x11_window *window = wl_container_of(listener, window, activate);
  struct nextspace_toplevel *view = &window->view;
  if (!view->mapped || view->server->locked || view->desktop != view->server->desktop) return;
  policy_set_minimized(view, false);
  activate_toplevel(view);
}

static void xwayland_destroy(struct wl_listener *listener, void *data)
{
  struct nextspace_toplevel *view = wl_container_of(listener, view, destroy);
  struct nextspace_x11_window *window = wl_container_of(view, window, view);
  xwayland_dissociate(&window->dissociate, NULL);
  struct wl_listener *listeners[] = {&view->destroy, &view->set_title, &view->set_app_id, &view->set_parent,
    &view->request_move, &view->request_resize, &view->request_minimize, &view->request_maximize,
    &view->request_fullscreen, &window->associate, &window->dissociate, &window->configure,
    &window->geometry, &window->decorations, &window->override_redirect, &window->activate};
  for (size_t i = 0; i < sizeof(listeners) / sizeof(*listeners); i++) wl_list_remove(&listeners[i]->link);
  view->xsurface->data = NULL;
  wl_list_remove(&window->link);
  free(view->shell_state.app_id);
  free(view->shell_state.title);
  free(view->x11_menu_service);
  free(view->x11_menu_path);
  free(window);
}

static void xwayland_new_surface(struct wl_listener *listener, void *data)
{
  struct nextspace_server *server = wl_container_of(listener, server, xwayland_new_surface);
  struct wlr_xwayland_surface *xs = data;
  struct nextspace_x11_window *window = calloc(1, sizeof(*window));
  if (!window) return;
  struct nextspace_toplevel *view = &window->view;
  view->id = ++server->next_window_id;
  view->xsurface = xs;
  view->server = server;
  view->frame = (struct ns_frame_extents){DECORATION_BORDER_WIDTH, DECORATION_TITLE_HEIGHT,
    DECORATION_BORDER_WIDTH, DECORATION_RESIZE_HEIGHT};
  wl_list_init(&view->geometry_observers);
  wl_list_insert(&server->xwayland_windows, &window->link);
  xs->data = view;
  struct {
    struct wl_signal *signal;
    struct wl_listener *listener;
    wl_notify_func_t notify;
  } bindings[] = {
    {&xs->events.associate, &window->associate, xwayland_associate},
    {&xs->events.dissociate, &window->dissociate, xwayland_dissociate},
    {&xs->events.destroy, &view->destroy, xwayland_destroy},
    {&xs->events.set_override_redirect, &window->override_redirect, xwayland_override_redirect},
    {&xs->events.set_geometry, &window->geometry, xwayland_geometry},
    {&xs->events.set_decorations, &window->decorations, xwayland_decorations},
    {&xs->events.set_title, &view->set_title, shell_metadata_changed},
    {&xs->events.set_class, &view->set_app_id, shell_app_id_changed},
    {&xs->events.set_parent, &view->set_parent, shell_parent_changed},
    {&xs->events.request_configure, &window->configure, xwayland_request_configure},
    {&xs->events.request_move, &view->request_move, xwayland_request_move},
    {&xs->events.request_resize, &view->request_resize, xwayland_request_resize},
    {&xs->events.request_minimize, &view->request_minimize, xwayland_request_minimize},
    {&xs->events.request_maximize, &view->request_maximize, xwayland_request_maximize},
    {&xs->events.request_fullscreen, &view->request_fullscreen, xwayland_request_fullscreen},
    {&xs->events.request_activate, &window->activate, xwayland_request_activate},
  };
  for (size_t i = 0; i < sizeof(bindings) / sizeof(*bindings); i++) {
    bindings[i].listener->notify = bindings[i].notify;
    wl_signal_add(bindings[i].signal, bindings[i].listener);
  }
}

static void xwayland_ready(struct wl_listener *listener, void *data)
{
  struct nextspace_server *server = wl_container_of(listener, server, xwayland_ready);
  xcb_connection_t *xwm = wlr_xwayland_get_xwm_connection(server->xwayland);
  if (!xwm || xcb_connection_has_error(xwm)) return;
  const struct { const char *name; xcb_atom_t *value; } atoms[] = {
    {"_KDE_NET_WM_APPMENU_SERVICE_NAME", &server->x11_menu_service},
    {"_KDE_NET_WM_APPMENU_OBJECT_PATH", &server->x11_menu_path},
    {"_NET_FRAME_EXTENTS", &server->x11_frame_extents},
    {"_NEXTSPACE_UI_SCALE120", &server->x11_scale_atom},
  };
  xcb_intern_atom_cookie_t cookies[sizeof(atoms) / sizeof(*atoms)];
  for (size_t i = 0; i < sizeof(atoms) / sizeof(*atoms); i++)
    cookies[i] = xcb_intern_atom(xwm, false, strlen(atoms[i].name), atoms[i].name);
  for (size_t i = 0; i < sizeof(atoms) / sizeof(*atoms); i++) {
    xcb_intern_atom_reply_t *reply = xcb_intern_atom_reply(xwm, cookies[i], NULL);
    *atoms[i].value = reply ? reply->atom : XCB_ATOM_NONE;
    free(reply);
  }
  xwayland_work_area(server);
  /* The atom round trip follows the XWM's WM_S0 claim, which opens the
     listening sockets to ordinary clients. Publish only for initial startup. */
  bool replied = server->x11_menu_service || server->x11_menu_path || server->x11_frame_extents;
  if (server->xwayland_published || !replied || xcb_flush(xwm) <= 0 ||
      xcb_connection_has_error(xwm)) return;
  if (setenv("DISPLAY", server->xwayland->display_name, 1) < 0) {
    wlr_log_errno(WLR_ERROR, "Unable to set the Xwayland display");
    return;
  }
  server->xwayland_published = true;
  printf("DISPLAY=%s\n", server->xwayland->display_name);
  fflush(stdout);
}

static bool xwayland_start(struct nextspace_server *server)
{
  const char *enabled = getenv("NEXTSPACE_XWAYLAND");
  unsetenv("DISPLAY");
  if (!enabled || strcmp(enabled, "1")) return true;
  server->xwayland = wlr_xwayland_create(server->wl_display, server->compositor, false);
  if (!server->xwayland) {
    wlr_log(WLR_ERROR, "Unable to initialize Xwayland");
    return false;
  }
  wl_list_init(&server->xwayland_windows);
  server->xwayland->data = server;
  server->xwayland->user_event_handler = xwayland_handle_event;
  server->xwayland_new_surface.notify = xwayland_new_surface;
  wl_signal_add(&server->xwayland->events.new_surface, &server->xwayland_new_surface);
  server->xwayland_ready.notify = xwayland_ready;
  wl_signal_add(&server->xwayland->events.ready, &server->xwayland_ready);
  wlr_xwayland_set_seat(server->xwayland, server->seat);
  return true;
}

static void xwayland_finish(struct nextspace_server *server)
{
  if (!server->xwayland) return;
  if (server->xwayland_output_idle) {
    wl_event_source_remove(server->xwayland_output_idle);
    server->xwayland_output_idle=NULL;
  }
  wl_list_remove(&server->xwayland_ready.link);
  wl_list_remove(&server->xwayland_new_surface.link);
  wlr_xwayland_destroy(server->xwayland);
  server->xwayland = NULL;
}
