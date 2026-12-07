/* SPDX-License-Identifier: MIT */
#ifndef OSE_DESKTOP_ICON_H
#define OSE_DESKTOP_ICON_H

#include <gio/gdesktopappinfo.h>
#include <gtk/gtk.h>
#include <librsvg/rsvg.h>
#include <string.h>

typedef struct {
  GtkIconTheme *desktop, *packaged, *breeze, *mate;
  gboolean explicit_choice, changed;
} OSEDesktopIconThemes;

static inline void OSEDesktopIconThemeChanged(GtkIconTheme *theme, gpointer data)
{
  (void)theme;
  ((OSEDesktopIconThemes *)data)->changed = TRUE;
}

static inline GtkIconTheme *OSECreateDesktopIconTheme(OSEDesktopIconThemes *themes, const char *name)
{
  GtkIconTheme *theme = gtk_icon_theme_new();
  gtk_icon_theme_set_custom_theme(theme, name);
  gtk_icon_theme_append_search_path(theme, "/usr/share/pixmaps");
  g_signal_connect(theme, "changed", G_CALLBACK(OSEDesktopIconThemeChanged), themes);
  return theme;
}

static inline void OSEClearDesktopIconThemes(OSEDesktopIconThemes *themes)
{
  g_clear_object(&themes->desktop);
  g_clear_object(&themes->packaged);
  g_clear_object(&themes->breeze);
  g_clear_object(&themes->mate);
}

static inline gboolean OSEIsPackagedDesktopIcon(GtkIconInfo *icon)
{
  const char *path = icon ? gtk_icon_info_get_filename(icon) : NULL;
  return path && (strstr(path, "/hicolor/") || g_str_has_prefix(path, "/usr/share/pixmaps/"));
}

static inline GtkIconInfo *OSELookupDesktopIcon(OSEDesktopIconThemes *themes, GDesktopAppInfo *info,
                                               int size, int scale, GtkIconLookupFlags flags)
{
  if (!themes->desktop) {
    g_autofree char *path = g_build_filename(g_get_user_config_dir(), "gtk-3.0", "settings.ini", NULL);
    g_autoptr(GKeyFile) settings = g_key_file_new();
    g_autofree char *name = NULL;
    if (g_key_file_load_from_file(settings, path, G_KEY_FILE_NONE, NULL))
      name = g_key_file_get_string(settings, "Settings", "gtk-icon-theme-name", NULL);
    themes->explicit_choice = name && *name;
    themes->desktop = OSECreateDesktopIconTheme(themes, themes->explicit_choice ? name : "Adwaita");
  }

  GAppInfo *app = G_APP_INFO(info);
  GIcon *icon = g_app_info_get_icon(app);
  flags |= GTK_ICON_LOOKUP_FORCE_SVG;
  gboolean themed = icon && G_IS_THEMED_ICON(icon);
  if (icon && (!themed || themes->explicit_choice)) {
    GtkIconInfo *match = gtk_icon_theme_lookup_by_gicon_for_scale(themes->desktop, icon, size, scale, flags);
    if (match || !themed) return match;
  }

  if (!themes->packaged) themes->packaged = OSECreateDesktopIconTheme(themes, "hicolor");
  g_autoptr(GtkIconInfo) id_match = NULL;
  const char *id = g_app_info_get_id(app);
  if (id && g_str_has_suffix(id, ".desktop")) {
    g_autofree char *name = g_strndup(id, strlen(id) - strlen(".desktop"));
    id_match = gtk_icon_theme_lookup_icon_for_scale(themes->packaged, name, size, scale, flags);
  }
  if (!icon || OSEIsPackagedDesktopIcon(id_match)) return g_steal_pointer(&id_match);

  g_auto(GStrv) categories = g_desktop_app_info_get_string_list(info, "Categories", NULL);
  gboolean prefers_breeze = !themes->explicit_choice && categories &&
    g_strv_contains((const char *const *)categories, "KDE");
  gboolean prefers_mate = !themes->explicit_choice && !prefers_breeze &&
    g_desktop_app_info_has_key(info, "X-MATE-DocPath");
  if (prefers_breeze || prefers_mate) {
    // Preserve bundled artwork declared under a name other than the desktop ID.
    g_autoptr(GtkIconInfo) match = gtk_icon_theme_lookup_by_gicon_for_scale(themes->packaged, icon, size, scale, flags);
    if (OSEIsPackagedDesktopIcon(match)) return g_steal_pointer(&match);
  }
  if (!themes->explicit_choice && !prefers_breeze) {
    GtkIconTheme *theme = themes->desktop;
    if (prefers_mate) {
      if (!themes->mate) themes->mate = OSECreateDesktopIconTheme(themes, "mate");
      theme = themes->mate;
    }
    GtkIconInfo *match = gtk_icon_theme_lookup_by_gicon_for_scale(theme, icon, size, scale, flags);
    if (match) return match;
  }

  // GTK includes Adwaita and hicolor in Breeze's fallback search.
  if (!themes->breeze) themes->breeze = OSECreateDesktopIconTheme(themes, "breeze");
  GtkIconInfo *match = gtk_icon_theme_lookup_by_gicon_for_scale(themes->breeze, icon, size, scale, flags);
  return match ? match : g_steal_pointer(&id_match);
}

static inline GdkPixbuf *OSELoadDesktopIcon(GtkIconInfo *icon, int pixels)
{
  const char *path = gtk_icon_info_get_filename(icon);
  if (!path || !g_str_has_suffix(path, ".svg")) return gtk_icon_info_load_icon(icon, NULL);

  // Load SVG artwork even if the optional GdkPixbuf SVG loader is absent.
  RsvgHandle *svg = rsvg_handle_new_from_file(path, NULL);
  if (!svg) return NULL;
  cairo_surface_t *surface = cairo_image_surface_create(CAIRO_FORMAT_ARGB32, pixels, pixels);
  cairo_t *drawing = cairo_create(surface);
  RsvgRectangle viewport = {0, 0, pixels, pixels};
  GdkPixbuf *image = rsvg_handle_render_document(svg, drawing, &viewport, NULL) ?
    gdk_pixbuf_get_from_surface(surface, 0, 0, pixels, pixels) : NULL;
  cairo_destroy(drawing);
  cairo_surface_destroy(surface);
  g_object_unref(svg);
  return image;
}

#endif
