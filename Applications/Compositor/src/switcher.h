/* Desktop app switching and its compositor-owned overlay. SPDX-License-Identifier: MIT */
#include <SystemKit/Linux/OSEDesktopIcon.h>
#include "switcher-icon.h"

struct running_application {
  struct nextspace_server *server;
  uint32_t id;
  char *app_id, *identity, *name, *resources;
  GDesktopAppInfo *desktop;
  cairo_surface_t *icon;
  int icon_scale;
  gint64 last_active;
  GPtrArray *clients;
};

struct running_client {
  struct running_application *app;
  struct wl_client *client;
  pid_t pid;
  struct wl_listener destroy;
};

struct switcher_app {
  struct running_application *application;
  struct wlr_scene_buffer *icon;
  bool quit_requested;
  double center, reflow_from;
};

struct switcher_departure {
  struct wlr_scene_buffer *icon;
  double x, y;
  int size;
  gint64 started;
};

enum {
  SWITCHER_INSET = 19,
  SWITCHER_CAPTION_HEIGHT = 19,
  SWITCHER_CAPTION_PADDING = 24,
  SWITCHER_REVEAL_DELAY_MS = 85,
  SWITCHER_QUIT_MS = 180,
  SWITCHER_QUIT_GRACE_MS = 350,
};

struct nextspace_switcher {
  struct nextspace_keyboard *keyboard;
  struct wl_event_source *reveal, *quit_timer;
  struct wlr_scene_tree *tree, *content, *thumbnails;
  struct wlr_scene_buffer *background[3], *selection, *label;
  int background_height, background_scale, selection_width, selection_height, selection_scale;
  bool background_solid;
  char *label_text;
  int label_width, label_content_width, label_scale, thumbnail_step, thumbnail_height;
  unsigned thumbnail_first, thumbnail_visible;
  GArray *apps, *windows, *departures;
  unsigned app, window;
  uint32_t command, output;
  struct wlr_box panel, caption;
  unsigned first, visible;
  int step, icon_size, reflow_width;
  double icon_center_y;
  gint64 dismiss_at, reflow_started;
  bool enlarged, commit_on_release;
};

static bool switcher_document(struct nextspace_toplevel *view)
{
  return view->mapped && !view->lock_panel && !policy_parent(view) &&
    (!view->application_window || view->application_window->accepts_focus);
}

static bool switcher_menu(struct nextspace_toplevel *view)
{
  return view->mapped && !view->lock_panel && view->application_window && view->application_window->activation_fallback;
}

static bool switcher_same_app(struct nextspace_toplevel *a, struct nextspace_toplevel *b)
{
  if (a == b) return true;
  if (a->running_app && b->running_app) return a->running_app == b->running_app;
  pid_t pid = view_pid(a);
  return pid > 0 && pid == view_pid(b);
}

static void running_application_clear(void *data)
{
  struct running_application *app = data;
  g_free(app->app_id);
  g_free(app->identity);
  g_free(app->name);
  g_free(app->resources);
  g_clear_object(&app->desktop);
  g_clear_pointer(&app->icon, cairo_surface_destroy);
  g_ptr_array_unref(app->clients);
  free(app);
}

static void switcher_app_clear(void *data)
{
  struct switcher_app *app = data;
  if (app->icon) wlr_scene_node_destroy(&app->icon->node);
}

static void switcher_departure_clear(void *data)
{
  struct switcher_departure *departure = data;
  wlr_scene_node_destroy(&departure->icon->node);
}

static GDesktopAppInfo *switcher_desktop_info(struct nextspace_toplevel *view, char **resources)
{
  const char *id = view_app_id(view);
  const char *native = g_str_has_prefix(id, "org.nextspace.") ? id + strlen("org.nextspace.") : NULL;
  if (native && *native && strspn(native, "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-") == strlen(native)) {
    const char *roots[] = {"/Applications", "/usr/NextSpace/Apps"};
    g_autofree char *bundle = g_strconcat(native, ".app", NULL);
    g_autofree char *file = g_strconcat(native, ".desktop", NULL);
    for (size_t i = 0; i < G_N_ELEMENTS(roots); ++i) {
      g_autofree char *directory = g_build_filename(roots[i], bundle, "Resources", NULL);
      g_autofree char *path = g_build_filename(directory, file, NULL);
      if (!g_file_test(path, G_FILE_TEST_IS_REGULAR)) continue;
      *resources = g_steal_pointer(&directory);
      return g_desktop_app_info_new_from_filename(path);
    }
  }
  GList *installed = g_app_info_get_all();
  OSEDesktopAppIndex index;
  OSEBuildDesktopAppIndex(&index, installed);
  const char *desktop_id = OSEDesktopAppID(&index, id);
  if (!desktop_id) {
    g_autofree char *proc = g_strdup_printf("/proc/%d/exe", (int)view_pid(view));
    g_autofree char *executable = g_file_read_link(proc, NULL);
    g_autofree char *base = executable ? g_path_get_basename(executable) : NULL;
    desktop_id = OSEDesktopAppID(&index, base);
  }
  GDesktopAppInfo *info = desktop_id ? g_desktop_app_info_new(desktop_id) : NULL;
  OSEClearDesktopAppIndex(&index);
  g_list_free_full(installed, g_object_unref);
  return info;
}

static void switcher_app_info(struct running_application *app, struct nextspace_toplevel *view)
{
  const char *id = view_app_id(view);
  GDesktopAppInfo *info = app->desktop;
  const char *short_id = app->resources ? strrchr(id, '.') + 1 : id;
  g_autofree char *native_name = app->resources && info ? g_desktop_app_info_get_locale_string(info, "Name") : NULL;
  const char *name = !app->resources && info ? g_app_info_get_display_name(G_APP_INFO(info)) : native_name;
  if (!name || !*name) name = *short_id ? short_id : view_title(view);
  app->name = g_utf8_make_valid(name ?: "Application", -1);
}

static cairo_surface_t *switcher_load_icon(const char *path, int pixels)
{
  const char *suffix = strrchr(path, '.');
  if (suffix && (!g_ascii_strcasecmp(suffix, ".tif") || !g_ascii_strcasecmp(suffix, ".tiff"))) {
    cairo_surface_t *image = switcher_tiff_image(path, pixels);
    if (image) return image;
  }
  g_autoptr(GdkPixbuf) pixbuf = gdk_pixbuf_new_from_file_at_scale(path, pixels, pixels, true, NULL);
  return switcher_pixbuf_image(pixbuf);
}

static cairo_surface_t *switcher_load_app_icon(const struct running_application *app, int pixels, int scale)
{
  GDesktopAppInfo *info = app->desktop;
  if (!info) return NULL;
  if (app->resources) {
    g_autofree char *icon = g_desktop_app_info_get_string(info, "Icon");
    if (icon) {
      g_autofree char *filename = g_path_get_basename(icon);
      g_autofree char *installed = g_build_filename(app->resources, filename, NULL);
      g_autofree char *localized = g_build_filename(app->resources, "English.lproj", filename, NULL);
      const char *paths[] = {icon, installed, localized};
      for (size_t p = 0; p < G_N_ELEMENTS(paths); ++p) {
        if (!g_path_is_absolute(paths[p]) || !g_file_test(paths[p], G_FILE_TEST_IS_REGULAR)) continue;
        cairo_surface_t *image = switcher_load_icon(paths[p], pixels);
        if (image) return image;
      }
    }
  }
  GIcon *icon = g_app_info_get_icon(G_APP_INFO(info));
  if (icon && G_IS_FILE_ICON(icon)) {
    g_autofree char *path = g_file_get_path(g_file_icon_get_file(G_FILE_ICON(icon)));
    return path ? switcher_load_icon(path, pixels) : NULL;
  }
  /* GTK groups HiDPI theme assets by integer scale. Preserve the actual
     pixel request even when the output's scale is fractional. */
  int theme_scale = (scale + 119) / 120;
  int theme_size = (pixels + theme_scale - 1) / theme_scale;
  static OSEDesktopIconThemes icon_themes;
  g_autoptr(GtkIconInfo) match = OSELookupDesktopIcon(&icon_themes, info, theme_size, theme_scale, 0);
  if (!match) return NULL;
  g_autoptr(GdkPixbuf) pixbuf = OSELoadDesktopIcon(match, pixels);
  return switcher_pixbuf_image(pixbuf);
}

static void switcher_application_terminated(struct nextspace_server *server,
    struct running_application *application);

static uint32_t running_application_id(struct nextspace_toplevel *view)
{
  while (policy_parent(view)) view = policy_parent(view);
  if (view->running_app) return view->running_app->id;
  /* Native icon and menu surfaces can belong to a tracked client without
     being switcher documents themselves. */
  if (!view->server->running_apps || switcher_document(view) || switcher_menu(view)) return 0;
  struct wl_client *client = wl_resource_get_client(view_surface(view)->resource);
  uint32_t match = 0;
  bool ambiguous = false;
  for (unsigned i = 0; i < view->server->running_apps->len; ++i) {
    struct running_application *app = g_ptr_array_index(view->server->running_apps, i);
    for (unsigned j = 0; j < app->clients->len; ++j) {
      struct running_client *member = g_ptr_array_index(app->clients, j);
      if (member->client != client) continue;
      if (app->app_id && !strcmp(app->app_id, view_app_id(view))) return app->id;
      if (match && match != app->id) ambiguous = true;
      match = app->id;
    }
  }
  return ambiguous ? 0 : match;
}

static bool running_application_send(struct running_application *app)
{
  struct wl_resource *resource = app->server->shell_resource;
  if (!resource || wl_resource_get_version(resource) < NEXTSPACE_SHELL_V1_RUNNING_APPLICATION_SINCE_VERSION ||
      !app->clients->len) return false;
  struct running_client *member = g_ptr_array_index(app->clients, 0);
  nextspace_shell_v1_send_running_application(resource, app->id, app->app_id ?: "",
    app->identity ?: "", app->name ?: "", member->pid);
  return true;
}

static void running_applications_snapshot(struct nextspace_server *server)
{
  if (!server->running_apps) return;
  for (unsigned i = 0; i < server->running_apps->len; ++i)
    running_application_send(g_ptr_array_index(server->running_apps, i));
}

static void running_client_destroy(struct wl_listener *listener, void *data)
{
  struct running_client *member = wl_container_of(listener, member, destroy);
  struct running_application *app = member->app;
  struct nextspace_server *server = app->server;
  pid_t representative = ((struct running_client *)g_ptr_array_index(app->clients, 0))->pid;
  wl_list_remove(&member->destroy.link);
  g_ptr_array_remove_fast(app->clients, member);
  free(member);
  struct wl_resource *resource = server->shell_resource;
  bool publish = resource && wl_resource_get_version(resource) >= NEXTSPACE_SHELL_V1_RUNNING_APPLICATION_SINCE_VERSION;
  if (app->clients->len) {
    struct running_client *first = g_ptr_array_index(app->clients, 0);
    if (first->pid != representative && running_application_send(app))
      nextspace_shell_v1_send_done(resource);
    return;
  }
  if (publish) {
    nextspace_shell_v1_send_application_closed(resource, app->id);
    nextspace_shell_v1_send_done(resource);
  }
  if (server->active_application == app) server->active_application = NULL;
  switcher_application_terminated(server, app);
  g_ptr_array_remove_fast(server->running_apps, app);
}

static void switcher_track(struct nextspace_toplevel *view)
{
  if (view->running_app || (!switcher_document(view) && !switcher_menu(view))) return;
  struct nextspace_server *server = view->server;
  if (!server->running_apps)
    server->running_apps = g_ptr_array_new_with_free_func(running_application_clear);
  struct wl_client *client = wl_resource_get_client(view_surface(view)->resource);
  pid_t pid = view_pid(view);
  g_autofree char *resources = NULL;
  g_autoptr(GDesktopAppInfo) desktop = switcher_desktop_info(view, &resources);
  const char *identity = resources ? view_app_id(view) :
    desktop ? g_app_info_get_id(G_APP_INFO(desktop)) : NULL;
  struct running_application *app = NULL, *fallback = NULL;
  for (unsigned i = 0; i < server->running_apps->len; ++i) {
    struct running_application *candidate = g_ptr_array_index(server->running_apps, i);
    if (identity && candidate->identity) {
      if (!strcmp(identity, candidate->identity)) { app = candidate; break; }
      continue;
    }
    if (fallback) continue;
    for (unsigned j = 0; j < candidate->clients->len; ++j) {
      struct running_client *member = g_ptr_array_index(candidate->clients, j);
      if (member->client == client || (pid > 0 && member->pid == pid)) {
        fallback = candidate;
        break;
      }
    }
  }
  if (!app) app = fallback;
  if (!app) {
    app = calloc(1, sizeof(*app));
    if (!app) return;
    app->server = server;
    app->id = view->id;
    app->clients = g_ptr_array_new();
    g_ptr_array_add(server->running_apps, app);
  }
  bool identity_changed = !app->name || (!app->identity && identity);
  if (identity_changed) {
    g_free(app->app_id);
    g_free(app->identity);
    g_free(app->resources);
    g_free(app->name);
    g_clear_object(&app->desktop);
    g_clear_pointer(&app->icon, cairo_surface_destroy);
    app->app_id = g_strdup(view_app_id(view));
    app->identity = g_strdup(identity);
    app->resources = g_steal_pointer(&resources);
    app->desktop = g_steal_pointer(&desktop);
    switcher_app_info(app, view);
  }
  for (unsigned i = 0; i < app->clients->len; ++i) {
    struct running_client *member = g_ptr_array_index(app->clients, i);
    if (member->client == client) {
      view->running_app = app;
      if (identity_changed) shell_publish_windows(server, running_application_send(app));
      else shell_window_changed(view);
      return;
    }
  }
  struct running_client *member = calloc(1, sizeof(*member));
  if (!member) {
    if (!app->clients->len) g_ptr_array_remove_fast(server->running_apps, app);
    return;
  }
  member->app = app;
  member->client = client;
  member->pid = pid;
  member->destroy.notify = running_client_destroy;
  /* Toplevel destruction can move focus to another window of the same client.
   * Keep its application registered until all of its resources are gone. */
  wl_client_add_destroy_late_listener(client, &member->destroy);
  g_ptr_array_add(app->clients, member);
  view->running_app = app;
  bool published = (app->clients->len == 1 || identity_changed) && running_application_send(app);
  shell_publish_windows(server, published);
}

static void switcher_focus(struct nextspace_toplevel *view)
{
  while (policy_parent(view)) view = policy_parent(view);
  switcher_track(view);
  if (!view->running_app) return;
  view->running_app->last_active = g_get_monotonic_time();
  view->server->active_application = view->running_app;
}

static void switcher_cancel(struct nextspace_server *server)
{
  struct nextspace_switcher *sw = server->switcher;
  if (!sw) return;
  server->switcher = NULL;
  g_clear_pointer(&sw->reveal, wl_event_source_remove);
  g_clear_pointer(&sw->quit_timer, wl_event_source_remove);
  g_array_unref(sw->apps);
  g_clear_pointer(&sw->windows, g_array_unref);
  g_clear_pointer(&sw->departures, g_array_unref);
  if (sw->tree) wlr_scene_node_destroy(&sw->tree->node);
  g_free(sw->label_text);
  free(sw);
}

static struct running_application *switcher_selected_app(struct nextspace_switcher *sw)
{
  return sw->apps->len ? g_array_index(sw->apps, struct switcher_app, sw->app).application : NULL;
}

static struct nextspace_toplevel *switcher_app_view(struct nextspace_server *server)
{
  struct running_application *app = switcher_selected_app(server->switcher);
  if (!app) return NULL;
  struct nextspace_toplevel *view;
  wl_list_for_each(view, &server->toplevels, link)
    if (view->running_app == app && (switcher_document(view) || switcher_menu(view))) return view;
  return NULL;
}

static void switcher_round_rect(cairo_t *cr, double x, double y, double width, double height, double radius)
{
  radius = MIN(radius, MIN(width, height) * .5);
  const double right = x + width, bottom = y + height;
  cairo_new_sub_path(cr);
  cairo_arc(cr, right-radius, y+radius, radius, -M_PI_2, 0);
  cairo_arc(cr, right-radius, bottom-radius, radius, 0, M_PI_2);
  cairo_arc(cr, x+radius, bottom-radius, radius, M_PI_2, M_PI);
  cairo_arc(cr, x+radius, y+radius, radius, M_PI, M_PI * 1.5);
  cairo_close_path(cr);
}

static cairo_surface_t *switcher_fallback_icon(const char *label, int pixels)
{
  cairo_surface_t *icon = cairo_image_surface_create(CAIRO_FORMAT_ARGB32, pixels, pixels);
  if (cairo_surface_status(icon) != CAIRO_STATUS_SUCCESS) {
    cairo_surface_destroy(icon);
    return NULL;
  }
  g_autofree char *initial = g_utf8_substring(label, 0, MIN(1, g_utf8_strlen(label, -1)));
  cairo_t *cr = cairo_create(icon);
  switcher_round_rect(cr, 0, 0, pixels, pixels, pixels * .11);
  cairo_set_source_rgb(cr, .32, .43, .61);
  cairo_fill(cr);
  cairo_text_extents_t ink;
  cairo_set_font_size(cr, pixels * .5);
  cairo_text_extents(cr, initial, &ink);
  cairo_set_source_rgb(cr, .97, .97, .97);
  cairo_move_to(cr, (pixels - ink.width) / 2 - ink.x_bearing,
    (pixels - ink.height) / 2 - ink.y_bearing);
  cairo_show_text(cr, initial);
  cairo_destroy(cr);
  cairo_surface_flush(icon);
  return icon;
}

static double switcher_quit_progress(gint64 started, gint64 now)
{
  return CLAMP((now - started) / (SWITCHER_QUIT_MS * 1000.), 0, 1);
}

static struct wlr_buffer *switcher_image_buffer(cairo_surface_t *image)
{
  if (!image || cairo_surface_status(image) != CAIRO_STATUS_SUCCESS) return NULL;
  struct decoration_buffer *backing = calloc(1, sizeof(*backing));
  if (!backing) return NULL;
  backing->image = cairo_surface_reference(image);
  cairo_surface_flush(image);
  wlr_buffer_init(&backing->base, &decoration_buffer_impl,
    cairo_image_surface_get_width(image), cairo_image_surface_get_height(image));
  return &backing->base;
}

static bool switcher_scene_image(struct wlr_scene_buffer *node, cairo_surface_t *image)
{
  if (!node) return false;
  struct wlr_buffer *buffer = switcher_image_buffer(image);
  if (!buffer) return false;
  wlr_scene_buffer_set_buffer(node, buffer);
  wlr_buffer_drop(buffer);
  return true;
}

static cairo_surface_t *switcher_surface(int width, int height, int scale, cairo_t **cr)
{
  int pixels = ns_scale_edge(width, scale), rows = ns_scale_edge(height, scale);
  cairo_surface_t *image = cairo_image_surface_create(CAIRO_FORMAT_ARGB32, pixels, rows);
  *cr = cairo_create(image);
  cairo_scale(*cr, (double)pixels / width, (double)rows / height);
  return image;
}

/* Three retained slices keep the rounded edges sharp as the panel reflows. */
static bool switcher_background(struct nextspace_switcher *sw, int width, int height,
    int scale, bool solid)
{
  int cap = MIN(24, height / 2), tile = 2 * cap + 2;
  if (sw->background_height != height || sw->background_scale != scale || sw->background_solid != solid) {
    cairo_t *cr;
    cairo_surface_t *image = switcher_surface(tile, height, scale, &cr);
    switcher_round_rect(cr, .5, .5, tile - 1, height - 1, cap - 1);
    if (solid) cairo_set_source_rgb(cr, .32, .33, .35);
    else cairo_set_source_rgba(cr, 0, 0, 0, .29);
    cairo_fill_preserve(cr);
    cairo_set_source_rgba(cr, .94, .96, 1, .36);
    cairo_set_line_width(cr, 1);
    cairo_stroke(cr);
    cairo_destroy(cr);
    struct wlr_buffer *buffer = switcher_image_buffer(image);
    cairo_surface_destroy(image);
    if (!buffer) return false;
    for (int i = 0; i < 3; ++i) wlr_scene_buffer_set_buffer(sw->background[i], buffer);
    wlr_buffer_drop(buffer);
    sw->background_height = height;
    sw->background_scale = scale;
    sw->background_solid = solid;
  }
  int positions[] = {0, cap, cap + 2, tile};
  int destinations[] = {0, cap, width - cap, width};
  int rows = ns_scale_edge(height, scale);
  for (int i = 0; i < 3; ++i) {
    int left = ns_scale_edge(positions[i], scale), right = ns_scale_edge(positions[i + 1], scale);
    struct wlr_fbox source = {left, 0, right - left, rows};
    wlr_scene_buffer_set_source_box(sw->background[i], &source);
    wlr_scene_buffer_set_dest_size(sw->background[i], destinations[i + 1] - destinations[i], height);
    wlr_scene_node_set_position(&sw->background[i]->node, destinations[i], 0);
  }
  return true;
}

static bool switcher_selection_image(struct nextspace_switcher *sw, int width, int height, int scale)
{
  if (sw->selection_width == width && sw->selection_height == height && sw->selection_scale == scale)
    return true;
  cairo_t *cr;
  cairo_surface_t *image = switcher_surface(width, height, scale, &cr);
  switcher_round_rect(cr, 2, 2, width - 4, height - 4, 12);
  cairo_set_source_rgba(cr, 0, 0, 0, .40);
  cairo_fill_preserve(cr);
  cairo_set_source_rgba(cr, .94, .97, 1, .96);
  cairo_set_line_width(cr, 3);
  cairo_stroke(cr);
  cairo_destroy(cr);
  bool ok = switcher_scene_image(sw->selection, image);
  cairo_surface_destroy(image);
  if (!ok) return false;
  wlr_scene_buffer_set_dest_size(sw->selection, width, height);
  sw->selection_width = width;
  sw->selection_height = height;
  sw->selection_scale = scale;
  return true;
}

static bool switcher_caption_image(struct nextspace_switcher *sw, const char *label, int width, int scale)
{
  if (sw->label_text && !strcmp(sw->label_text, label) && sw->label_width == width && sw->label_scale == scale)
    return true;
  cairo_t *cr;
  cairo_surface_t *image = switcher_surface(width, SWITCHER_CAPTION_HEIGHT, scale, &cr);
  g_autoptr(PangoLayout) layout = pango_cairo_create_layout(cr);
  PangoFontDescription *font = pango_font_description_from_string("Sans Bold");
  pango_font_description_set_absolute_size(font, 13 * PANGO_SCALE);
  pango_layout_set_font_description(layout, font);
  pango_font_description_free(font);
  pango_layout_set_single_paragraph_mode(layout, true);
  pango_layout_set_text(layout, label, -1);
  int natural;
  pango_layout_get_pixel_size(layout, &natural, NULL);
  int caption_width = MIN(width, natural + SWITCHER_CAPTION_PADDING);
  int left = (width - caption_width) / 2;
  pango_layout_set_width(layout, MAX(1, caption_width - SWITCHER_CAPTION_PADDING) * PANGO_SCALE);
  pango_layout_set_alignment(layout, PANGO_ALIGN_CENTER);
  pango_layout_set_ellipsize(layout, PANGO_ELLIPSIZE_END);
  switcher_round_rect(cr, left, 0, caption_width, SWITCHER_CAPTION_HEIGHT, SWITCHER_CAPTION_HEIGHT / 2.0);
  cairo_set_source_rgba(cr, 0, 0, 0, .40);
  cairo_fill(cr);
  cairo_set_source_rgb(cr, 1, 1, 1);
  cairo_move_to(cr, left + SWITCHER_CAPTION_PADDING / 2, 2);
  pango_cairo_show_layout(cr, layout);
  cairo_destroy(cr);
  bool ok = switcher_scene_image(sw->label, image);
  cairo_surface_destroy(image);
  if (!ok) return false;
  g_free(sw->label_text);
  sw->label_text = g_strdup(label);
  sw->label_width = width;
  sw->label_content_width = caption_width;
  sw->label_scale = scale;
  wlr_scene_buffer_set_dest_size(sw->label, width, SWITCHER_CAPTION_HEIGHT);
  return true;
}

static bool switcher_icon_image(struct nextspace_switcher *sw, struct switcher_app *entry, int scale)
{
  struct running_application *app = entry->application;
  int pixels = ns_scale_edge(sw->icon_size, scale);
  bool changed = !app->icon || app->icon_scale != scale ||
    cairo_image_surface_get_width(app->icon) != pixels;
  if (changed) {
    g_clear_pointer(&app->icon, cairo_surface_destroy);
    cairo_surface_t *icon = switcher_fit_icon(switcher_load_app_icon(app, pixels, scale), pixels);
    if (!icon) icon = switcher_fallback_icon(app->name, pixels);
    if (!icon) return false;
    int w = cairo_image_surface_get_width(icon), h = cairo_image_surface_get_height(icon);
    if (w == pixels && h == pixels) {
      app->icon = icon;
    } else {
      app->icon = cairo_image_surface_create(CAIRO_FORMAT_ARGB32, pixels, pixels);
      cairo_t *cr = cairo_create(app->icon);
      double factor = (double)pixels / MAX(w, h);
      cairo_translate(cr, (pixels - w * factor) * .5, (pixels - h * factor) * .5);
      cairo_scale(cr, factor, factor);
      cairo_set_source_surface(cr, icon, 0, 0);
      cairo_pattern_set_filter(cairo_get_source(cr), CAIRO_FILTER_BILINEAR);
      cairo_paint(cr);
      cairo_destroy(cr);
      cairo_surface_destroy(icon);
    }
    app->icon_scale = scale;
  }
  if (!entry->icon) {
    entry->icon = wlr_scene_buffer_create(sw->content, NULL);
    changed = true;
  }
  return entry->icon && (!changed || switcher_scene_image(entry->icon, app->icon));
}

static void switcher_position_icon(struct wlr_scene_buffer *node, double x, double y, int size, double opacity)
{
  wlr_scene_buffer_set_dest_size(node, size, size);
  wlr_scene_node_set_position(&node->node, lround(x - size * .5), lround(y - size * .5));
  wlr_scene_buffer_set_opacity(node, opacity);
}

struct switcher_thumbnail {
  struct wlr_scene_tree *tree;
  int x, y;
  double scale;
};

static void switcher_thumbnail_surface(struct wlr_surface *surface, int x, int y, void *data)
{
  struct switcher_thumbnail *thumbnail = data;
  int w = surface->current.width, h = surface->current.height;
  if (!surface->buffer || w <= 0 || h <= 0) return;
  double scale = thumbnail->scale;
  int left = lround(x * scale), top = lround(y * scale);
  w = lround((x + w) * scale) - left;
  h = lround((y + h) * scale) - top;
  if (w <= 0 || h <= 0) return;
  struct wlr_scene_buffer *scene = wlr_scene_buffer_create(thumbnail->tree, &surface->buffer->base);
  if (!scene) return;
  struct wlr_fbox source;
  wlr_surface_get_buffer_source_box(surface, &source);
  wlr_scene_buffer_set_source_box(scene, &source);
  wlr_scene_buffer_set_transform(scene, surface->current.transform);
  wlr_scene_buffer_set_dest_size(scene, w, h);
  wlr_scene_node_set_position(&scene->node, thumbnail->x + left, thumbnail->y + top);
}

static void switcher_thumbnail(struct wlr_scene_tree *tree, struct nextspace_toplevel *view,
    int center, int top, int width, int height)
{
  struct wlr_box geometry;
  view_geometry(view, &geometry);
  if (geometry.width <= 0 || geometry.height <= 0) return;
  double scale = MIN((double)width / geometry.width, (double)height / geometry.height);
  struct switcher_thumbnail thumbnail = {.tree = tree, .scale = scale,
    .x = center - lround((geometry.x + geometry.width * .5) * scale),
    .y = top + height / 2 - lround((geometry.y + geometry.height * .5) * scale)};
  wlr_surface_for_each_surface(view_surface(view), switcher_thumbnail_surface, &thumbnail);
}

static void switcher_render(struct nextspace_server *server)
{
  struct nextspace_switcher *sw = server->switcher;
  g_clear_pointer(&sw->reveal, wl_event_source_remove);
  struct nextspace_output *output = output_by_id(server, sw->output);
  if (!output || !output->wlr_output->enabled) output = output_by_id(server, server->primary_output_id);
  if (!output || !output->wlr_output->enabled) { switcher_cancel(server); return; }
  struct wlr_box bounds;
  wlr_output_layout_get_box(server->output_layout, output->wlr_output, &bounds);
  if (bounds.width < 120 || bounds.height < 100) { switcher_cancel(server); return; }
  if (!sw->tree) {
    sw->tree = wlr_scene_tree_create(&server->scene->tree);
    if (!sw->tree) { switcher_cancel(server); return; }
    wlr_scene_node_place_below(&sw->tree->node, &server->lock_tree->node);
    for (int i = 0; i < 3; ++i) sw->background[i] = wlr_scene_buffer_create(sw->tree, NULL);
    sw->selection = wlr_scene_buffer_create(sw->tree, NULL);
    sw->content = wlr_scene_tree_create(sw->tree);
    sw->label = wlr_scene_buffer_create(sw->tree, NULL);
    if (!sw->background[0] || !sw->background[1] || !sw->background[2] ||
        !sw->selection || !sw->content || !sw->label) { switcher_cancel(server); return; }
  }
  GArray *entries = sw->windows ?: sw->apps;
  unsigned selected = sw->windows ? sw->window : sw->app;
  int inset = SWITCHER_INSET;
  int preferred = sw->windows ? 218 : 134;
  if (sw->enlarged) preferred = MIN(540, bounds.width - 4 * inset);
  sw->step = MIN(preferred, bounds.width - 4 * inset);
  sw->visible = sw->enlarged ? 1 : MIN(entries->len, (unsigned)((bounds.width - 4 * inset) / sw->step));
  sw->first = MIN(sw->first, entries->len - sw->visible);
  if (selected < sw->first) sw->first = selected;
  if (sw->visible && selected >= sw->first + sw->visible) sw->first = selected - sw->visible + 1;
  gint64 now = g_get_monotonic_time();
  bool reflowing = !sw->windows && sw->reflow_started;
  double progress = reflowing ? switcher_quit_progress(sw->reflow_started, now) : 1;
  double remaining = 1 - progress * progress * (3 - 2 * progress);
  int target_width = MAX(1, sw->visible) * sw->step + 2 * inset;
  int width = target_width;
  if (reflowing) width += lround((sw->reflow_width - target_width) * remaining);
  int height = MIN(bounds.height - 24, sw->enlarged ? 362 : sw->windows ? 198 : 186);
  sw->panel = (struct wlr_box){bounds.x + (bounds.width - width) / 2,
    bounds.y + (bounds.height - height) / 2, width, height};
  int scale = lroundf(output->wlr_output->scale * 120);
  if (!switcher_background(sw, width, height, scale, server->switcher_solid_background)) {
    switcher_cancel(server); return;
  }
  wlr_scene_node_set_position(&sw->tree->node, sw->panel.x, sw->panel.y);
  int content_top = sw->windows ? 9 : 24;
  int caption_top = height - (sw->windows ? 29 : 23);
  int content_height = caption_top - content_top - (sw->windows ? 6 : 3);
  int selection_width = sw->step + (sw->windows ? -8 : 2);
  int target_left = bounds.x + (bounds.width - target_width) / 2;
  sw->icon_size = MIN(MIN(128, content_height - 8), sw->step - 6);
  sw->icon_center_y = content_top + content_height * .5;
  sw->caption = (struct wlr_box){.y = sw->panel.y + caption_top};
  wlr_scene_node_set_enabled(&sw->selection->node, entries->len != 0);
  wlr_scene_node_set_enabled(&sw->label->node, entries->len != 0);
  if (entries->len && !switcher_selection_image(sw, selection_width, content_height, scale)) {
    switcher_cancel(server); return;
  }
  for (unsigned i = 0; i < sw->apps->len; ++i) {
    struct switcher_app *app = &g_array_index(sw->apps, struct switcher_app, i);
    double target = target_left + inset + ((int)i - (int)sw->first + .5) * sw->step;
    if (!sw->windows) app->center = reflowing ? target + (app->reflow_from - target) * remaining : target;
    double center = app->center - sw->panel.x;
    bool visible = !sw->windows && center - sw->icon_size * .5 >= 0 &&
      center + sw->icon_size * .5 <= width;
    if (visible) {
      if (!switcher_icon_image(sw, app, scale)) { switcher_cancel(server); return; }
      switcher_position_icon(app->icon, center, sw->icon_center_y, sw->icon_size, 1);
    }
    if (app->icon) wlr_scene_node_set_enabled(&app->icon->node, visible);
  }
  if (sw->windows) {
    bool rebuild = !sw->thumbnails || sw->thumbnail_first != sw->first ||
      sw->thumbnail_visible != sw->visible || sw->thumbnail_step != sw->step ||
      sw->thumbnail_height != content_height;
    if (rebuild) {
      if (sw->thumbnails) wlr_scene_node_destroy(&sw->thumbnails->node);
      sw->thumbnails = wlr_scene_tree_create(sw->content);
      if (!sw->thumbnails) { switcher_cancel(server); return; }
      for (unsigned i = sw->first; i < sw->first + sw->visible; ++i) {
        struct nextspace_toplevel *view = shell_view(server, g_array_index(entries, uint32_t, i));
        if (view) switcher_thumbnail(sw->thumbnails, view,
          inset + (i - sw->first) * sw->step + sw->step / 2,
          content_top + 7, sw->step - 26, content_height - 14);
      }
      sw->thumbnail_first = sw->first;
      sw->thumbnail_visible = sw->visible;
      sw->thumbnail_step = sw->step;
      sw->thumbnail_height = content_height;
    }
  } else if (sw->thumbnails) {
    wlr_scene_node_destroy(&sw->thumbnails->node);
    sw->thumbnails = NULL;
  }
  if (entries->len) {
    double center = inset + ((int)selected - (int)sw->first + .5) * sw->step;
    const char *label = NULL;
    if (sw->windows) {
      struct nextspace_toplevel *view = shell_view(server, g_array_index(entries, uint32_t, selected));
      label = view ? view_title(view) : NULL;
    } else {
      struct switcher_app *app = &g_array_index(entries, struct switcher_app, selected);
      center = app->center - sw->panel.x;
      label = app->application->name;
    }
    wlr_scene_node_set_position(&sw->selection->node, lround(center - selection_width * .5), content_top);
    int label_width = MIN(210, width - 12);
    g_autofree char *valid = g_utf8_make_valid(label ?: "", -1);
    if (!switcher_caption_image(sw, valid, label_width, scale)) { switcher_cancel(server); return; }
    int caption_left = CLAMP(lround(center - sw->label_content_width * .5),
      6, width - sw->label_content_width - 6);
    sw->caption.x = sw->panel.x + caption_left;
    sw->caption.width = sw->label_content_width;
    sw->caption.height = SWITCHER_CAPTION_HEIGHT;
    wlr_scene_node_set_position(&sw->label->node,
      caption_left - (label_width - sw->label_content_width) / 2, caption_top);
  }
  if (sw->departures) for (unsigned i = 0; i < sw->departures->len; ++i) {
    const struct switcher_departure *departure = &g_array_index(sw->departures, struct switcher_departure, i);
    double fade = 1 - switcher_quit_progress(departure->started, now);
    wlr_scene_node_set_enabled(&departure->icon->node, !sw->windows && fade > 0);
    if (!sw->windows && fade > 0)
      switcher_position_icon(departure->icon, departure->x - sw->panel.x, departure->y - sw->panel.y,
        MAX(1, lround(departure->size * (.5 + .5 * fade))), fade * fade);
  }
}

static void switcher_activate(struct nextspace_server *server, bool restore);

static void switcher_remove_item(GArray *items, unsigned index, unsigned *selected)
{
  g_array_remove_index(items, index);
  if (index < *selected) --*selected;
  if (*selected >= items->len) *selected = 0;
}

static bool switcher_animating(const struct nextspace_switcher *sw)
{
  return sw->reflow_started || (sw->departures && sw->departures->len);
}

static bool switcher_awaiting_quit(const struct nextspace_switcher *sw)
{
  for (unsigned i = 0; i < sw->apps->len; ++i)
    if (g_array_index(sw->apps, struct switcher_app, i).quit_requested) return true;
  return false;
}

static int switcher_quit_tick(void *data)
{
  struct nextspace_server *server = data;
  struct nextspace_switcher *sw = server->switcher;
  gint64 now = g_get_monotonic_time();
  bool repaint = switcher_animating(sw);
  if (sw->departures) for (unsigned i = sw->departures->len; i > 0; --i)
    if (switcher_quit_progress(g_array_index(sw->departures, struct switcher_departure, i - 1).started, now) >= 1)
      g_array_remove_index(sw->departures, i - 1);
  if (sw->reflow_started && switcher_quit_progress(sw->reflow_started, now) >= 1)
    sw->reflow_started = 0;
  bool animating = switcher_animating(sw);
  if ((!sw->apps->len && !animating) || (sw->dismiss_at &&
      (now >= sw->dismiss_at || (!animating && !switcher_awaiting_quit(sw))))) {
    switcher_cancel(server);
    return 0;
  }
  if (repaint && !sw->windows) {
    switcher_render(server);
    if (!server->switcher) return 0;
  }
  int delay = animating ? 16 : sw->dismiss_at ? (sw->dismiss_at - now + 999) / 1000 : 0;
  if (!delay)
    g_clear_pointer(&sw->quit_timer, wl_event_source_remove);
  else if (wl_event_source_timer_update(sw->quit_timer, delay) < 0)
    switcher_cancel(server);
  return 0;
}

static bool switcher_schedule_quit(struct nextspace_server *server, int delay)
{
  struct nextspace_switcher *sw = server->switcher;
  if (!sw->quit_timer) {
    struct wl_event_loop *loop = wl_display_get_event_loop(server->wl_display);
    sw->quit_timer = wl_event_loop_add_timer(loop, switcher_quit_tick, server);
  }
  return sw->quit_timer && wl_event_source_timer_update(sw->quit_timer, delay) == 0;
}

static void switcher_release(struct nextspace_server *server, bool restore)
{
  struct nextspace_switcher *sw = server->switcher;
  if (sw->commit_on_release && switcher_selected_app(sw)) {
    switcher_activate(server, restore);
    return;
  }
  if (sw->dismiss_at) return;
  if (switcher_animating(sw) || switcher_awaiting_quit(sw)) {
    sw->dismiss_at = g_get_monotonic_time() + SWITCHER_QUIT_GRACE_MS * 1000;
    if (switcher_schedule_quit(server, sw->quit_timer ? 16 : SWITCHER_QUIT_GRACE_MS))
      return;
  }
  switcher_cancel(server);
}

static int switcher_reveal(void *data)
{
  switcher_render(data);
  return 0;
}

static int switcher_recent_first(const void *left, const void *right)
{
  const struct switcher_app *a = left, *b = right;
  return (b->application->last_active > a->application->last_active) -
    (b->application->last_active < a->application->last_active);
}

static void switcher_begin(struct nextspace_server *server, struct nextspace_keyboard *keyboard,
    uint32_t modifiers, bool reverse)
{
  if (server->cursor_mode != NEXTSPACE_CURSOR_PASSTHROUGH) return;
  struct nextspace_toplevel *view;
  wl_list_for_each(view, &server->toplevels, link)
    if (switcher_document(view) || (switcher_menu(view) && policy_visible(view))) switcher_track(view);
  if (!server->running_apps) return;
  GArray *apps = g_array_new(false, false, sizeof(struct switcher_app));
  g_array_set_clear_func(apps, switcher_app_clear);
  for (unsigned i = 0; i < server->running_apps->len; ++i) {
    struct running_application *application = g_ptr_array_index(server->running_apps, i);
    struct switcher_app entry = {.application = application};
    g_array_append_val(apps, entry);
  }
  g_array_sort(apps, switcher_recent_first);
  unsigned current = UINT32_MAX;
  for (unsigned i = 0; i < apps->len; ++i)
    if (g_array_index(apps, struct switcher_app, i).application == server->active_application) current = i;
  if (apps->len < 2) { g_array_unref(apps); return; }

  struct nextspace_switcher *sw = calloc(1, sizeof(*sw));
  if (!sw) { g_array_unref(apps); return; }
  sw->apps = apps;
  sw->keyboard = keyboard;
  sw->command = (modifiers & ~WLR_MODIFIER_SHIFT) ?: modifiers;
  sw->commit_on_release = true;
  sw->app = current == UINT32_MAX ? 0 : (current + (reverse ? apps->len - 1 : 1)) % apps->len;
  sw->output = server->primary_output_id;
  struct wlr_output *under_cursor = wlr_output_layout_output_at(server->output_layout,
    server->cursor->x, server->cursor->y);
  struct nextspace_output *output;
  wl_list_for_each(output, &server->outputs, link)
    if (output->wlr_output == under_cursor) { sw->output = output->id; break; }
  server->switcher = sw;
  if (!keyboard) {
    sw->commit_on_release = false;
    switcher_render(server);
    return;
  }
  if (!sw->command) {
    switcher_activate(server, false);
    return;
  }
  /* A quick release switches apps without ever drawing the panel. */
  struct wl_event_loop *loop = wl_display_get_event_loop(server->wl_display);
  sw->reveal = wl_event_loop_add_timer(loop, switcher_reveal, server);
  if (!sw->reveal || wl_event_source_timer_update(sw->reveal, SWITCHER_REVEAL_DELAY_MS) < 0)
    switcher_render(server);
}

static bool switcher_contains_view(struct running_application *application,
    struct nextspace_toplevel *representative, struct nextspace_toplevel *view)
{
  return view->mapped && (view->running_app == application ||
    (representative && switcher_same_app(view, representative)));
}

static void switcher_present_app(struct running_application *application,
    struct nextspace_toplevel *representative, bool show)
{
  struct nextspace_toplevel *view, *next;
  wl_list_for_each_safe(view, next, &application->server->toplevels, link) {
    if (!switcher_contains_view(application, representative, view)) continue;
    policy_set_presented(view, show);
    if (show) policy_set_client_presented(view, true);
  }
}

static void switcher_activate(struct nextspace_server *server, bool restore)
{
  struct nextspace_switcher *sw = server->switcher;
  struct running_application *application = switcher_selected_app(sw);
  struct nextspace_toplevel *representative = switcher_app_view(server);
  struct nextspace_toplevel *target = sw->windows ?
    shell_view(server, g_array_index(sw->windows, uint32_t, sw->window)) : NULL;
  bool window_selected = sw->windows != NULL;
  switcher_cancel(server);
  if (!application) return;
  struct nextspace_toplevel *view, *minimized = NULL, *menu = NULL;
  wl_list_for_each(view, &server->toplevels, link) {
    if (!switcher_contains_view(application, representative, view)) continue;
    if (switcher_menu(view)) menu = view;
    if (!switcher_document(view)) continue;
    if (view->minimized) {
      if (!minimized) minimized = view;
    } else if (!target) target = view;
  }
  if (!target && restore) target = minimized;
  if (!target) target = menu;
  if (target && !target->sticky) desktop_switch(server, target->desktop);
  switcher_present_app(application, representative, true);
  if (target) {
    if (restore || window_selected) policy_set_minimized(target, false);
    activate_toplevel(target);
  } else if (!minimized && application->desktop && !application->resources &&
      g_desktop_app_info_get_boolean(application->desktop, "DBusActivatable")) {
    /* A windowless D-Bus application can be activated through its launcher. */
    g_app_info_launch_uris_async(G_APP_INFO(application->desktop), NULL, NULL, NULL, NULL, NULL);
    application->last_active = g_get_monotonic_time();
    server->active_application = application;
  }
}

static bool switcher_application_windows(struct nextspace_server *server)
{
  struct nextspace_switcher *sw = server->switcher;
  struct running_application *app = switcher_selected_app(sw);
  struct nextspace_toplevel *representative = switcher_app_view(server), *view;
  if (!app) return false;
  GArray *windows = g_array_new(false, false, sizeof(uint32_t));
  wl_list_for_each(view, &server->toplevels, link)
    if (switcher_document(view) && switcher_contains_view(app, representative, view))
      g_array_append_val(windows, view->id);
  if (!windows->len) { g_array_unref(windows); return false; }
  g_clear_pointer(&sw->windows, g_array_unref);
  sw->windows = windows;
  if (sw->thumbnails) { wlr_scene_node_destroy(&sw->thumbnails->node); sw->thumbnails = NULL; }
  sw->window = 0;
  sw->enlarged = false;
  return true;
}

static void switcher_cycle_window(struct nextspace_server *server, struct nextspace_toplevel *focused,
    bool reverse)
{
  if (!focused) return;
  struct nextspace_toplevel *view, *edge = NULL, *next = NULL;
  wl_list_for_each(view, &server->toplevels, link) {
    if (!switcher_document(view) || !policy_visible(view) || !switcher_same_app(view, focused)) continue;
    if (!edge || (reverse ? view->id > edge->id : view->id < edge->id)) edge = view;
    bool after = reverse ? view->id < focused->id : view->id > focused->id;
    if (after && (!next || (reverse ? view->id > next->id : view->id < next->id))) next = view;
  }
  if (next || edge) activate_toplevel(next ?: edge);
}

static bool switcher_key(struct nextspace_server *server, xkb_keysym_t key, uint32_t modifiers)
{
  struct nextspace_switcher *sw = server->switcher;
  if (!sw) return false;
  if (key == XKB_KEY_Escape || key == XKB_KEY_period) {
    switcher_cancel(server);
    return true;
  }
  if (sw->dismiss_at) {
    switcher_cancel(server);
    return false;
  }
  if (key == XKB_KEY_b || key == XKB_KEY_B) {
    server->switcher_solid_background = !server->switcher_solid_background;
    switcher_render(server);
    return true;
  }
  if (!sw->apps->len) return true;
  if (key == XKB_KEY_Return || key == XKB_KEY_KP_Enter || (key == XKB_KEY_space && !sw->windows)) {
    switcher_activate(server, false);
    return true;
  }
  if (!sw->windows && (key == XKB_KEY_h || key == XKB_KEY_q)) {
    struct nextspace_toplevel *app = switcher_app_view(server);
    sw->commit_on_release = false;
    if (app && key == XKB_KEY_q && request_application_close(app)) {
      g_array_index(sw->apps, struct switcher_app, sw->app).quit_requested = true;
      if (!sw->tree) switcher_render(server);
    }
    if (app && key == XKB_KEY_h) {
      switcher_present_app(switcher_selected_app(sw), app, app->shell_hidden || app->client_hidden);
    }
    return true;
  }
  bool back = key == XKB_KEY_Left || key == XKB_KEY_grave ||
    (key == XKB_KEY_Tab && (modifiers & WLR_MODIFIER_SHIFT));
  if (!sw->windows && (key == XKB_KEY_Up || key == XKB_KEY_Down || key == XKB_KEY_1)) {
    if (!switcher_application_windows(server)) return true;
  } else if (sw->windows && key == XKB_KEY_space) {
    sw->enlarged = !sw->enlarged;
  } else if (sw->windows && (key == XKB_KEY_Tab || key == XKB_KEY_grave)) {
    unsigned previous = sw->app;
    do {
      sw->app = (sw->app + (back ? sw->apps->len - 1 : 1)) % sw->apps->len;
    } while (sw->app != previous && !switcher_application_windows(server));
  } else if (key == XKB_KEY_Home || key == XKB_KEY_End || back ||
      key == XKB_KEY_Right || key == XKB_KEY_Tab ||
      (sw->windows && (key == XKB_KEY_Up || key == XKB_KEY_Down))) {
    GArray *items = sw->windows ?: sw->apps;
    unsigned *selected = sw->windows ? &sw->window : &sw->app;
    if (key == XKB_KEY_Home) *selected = 0;
    else if (key == XKB_KEY_End) *selected = items->len - 1;
    else {
      bool previous = back || key == XKB_KEY_Up;
      *selected = (*selected + (previous ? items->len - 1 : 1)) % items->len;
    }
  } else {
    return true;
  }
  sw->commit_on_release = true;
  switcher_render(server);
  return true;
}

static void switcher_application_terminated(struct nextspace_server *server,
    struct running_application *application)
{
  struct nextspace_switcher *sw = server->switcher;
  if (!sw) return;
  for (unsigned i = 0; i < sw->apps->len; ++i) {
    struct switcher_app *app = &g_array_index(sw->apps, struct switcher_app, i);
    if (app->application != application) continue;
    if (sw->windows && i == sw->app) {
      g_clear_pointer(&sw->windows, g_array_unref);
      sw->enlarged = false;
    }
    /* A client may close its document while a save dialog is open. Only
       disconnection of the last application client starts the departure. */
    if (sw->tree && !sw->windows && app->icon && app->icon->node.enabled &&
        switcher_schedule_quit(server, 16)) {
      gint64 now = g_get_monotonic_time();
      if (!sw->departures) {
        sw->departures = g_array_new(false, false, sizeof(struct switcher_departure));
        g_array_set_clear_func(sw->departures, switcher_departure_clear);
      }
      struct switcher_departure departure = {.icon = app->icon,
        .x = app->center, .y = sw->panel.y + sw->icon_center_y, .size = sw->icon_size, .started = now};
      app->icon = NULL;
      g_array_append_val(sw->departures, departure);
      sw->reflow_width = sw->panel.width;
      sw->reflow_started = now;
      for (unsigned j = 0; j < sw->apps->len; ++j) {
        struct switcher_app *survivor = &g_array_index(sw->apps, struct switcher_app, j);
        survivor->reflow_from = survivor->center;
      }
      if (sw->dismiss_at) sw->dismiss_at = MAX(sw->dismiss_at, now + SWITCHER_QUIT_MS * 1000);
    }
    switcher_remove_item(sw->apps, i, &sw->app);
    if (!sw->windows && i < sw->first) --sw->first;
    if (!sw->apps->len && !sw->reflow_started) switcher_cancel(server);
    else if (sw->tree) switcher_render(server);
    return;
  }
}

static void switcher_unmap(struct nextspace_toplevel *view)
{
  struct nextspace_server *server = view->server;
  /* A native application may retain a hidden menu after its last document. */
  if (view->running_app) {
    struct nextspace_toplevel *other;
    wl_list_for_each(other, &server->toplevels, link)
      if (switcher_menu(other) && switcher_same_app(view, other)) switcher_track(other);
  }
  view->running_app = NULL;
  struct nextspace_switcher *sw = server->switcher;
  if (!sw || !sw->windows) return;
  for (unsigned i = 0; i < sw->windows->len; ++i) {
    if (g_array_index(sw->windows, uint32_t, i) != view->id) continue;
    switcher_remove_item(sw->windows, i, &sw->window);
    if (!sw->windows->len) g_clear_pointer(&sw->windows, g_array_unref);
    if (!sw->windows) sw->enlarged = false;
    if (sw->thumbnails) { wlr_scene_node_destroy(&sw->thumbnails->node); sw->thumbnails = NULL; }
    if (sw->tree) switcher_render(server);
    return;
  }
}

static bool switcher_pointer(struct nextspace_server *server)
{
  struct nextspace_switcher *sw = server->switcher;
  if (!sw || !sw->tree || sw->dismiss_at) return false;
  double x = server->cursor->x, y = server->cursor->y;
  if (y >= sw->caption.y)
    return (sw->windows || switcher_selected_app(sw)) && wlr_box_contains_point(&sw->caption, x, y);
  if (y < sw->panel.y + 7 ||
      x < sw->panel.x + SWITCHER_INSET || x >= sw->panel.x + sw->panel.width - SWITCHER_INSET)
    return false;
  unsigned index = sw->first + (int)(x - sw->panel.x - SWITCHER_INSET) / sw->step;
  if (!sw->windows) {
    index = sw->apps->len;
    double nearest = sw->step * .5;
    for (unsigned i = 0; i < sw->apps->len; ++i) {
      double distance = fabs(x - g_array_index(sw->apps, struct switcher_app, i).center);
      if (distance <= nearest) {
        nearest = distance;
        index = i;
      }
    }
    if (index == sw->apps->len) return false;
  }
  if (sw->windows && index >= sw->windows->len) return false;
  unsigned *selection = sw->windows ? &sw->window : &sw->app;
  if (index != *selection) {
    *selection = index;
    sw->commit_on_release = true;
    switcher_render(server);
  }
  return server->switcher != NULL;
}
