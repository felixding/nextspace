/* SPDX-License-Identifier: MIT */
#include <SystemKit/Linux/OSEDesktopIcon.h>

static void write_fixture(const char *root, const char *name, const char *contents)
{
  g_autofree char *path = g_build_filename(root, name, NULL);
  g_autofree char *directory = g_path_get_dirname(path);
  g_assert_cmpint(g_mkdir_with_parents(directory, 0700), ==, 0);
  g_assert_true(g_file_set_contents(path, contents, -1, NULL));
}

static void write_icon(const char *theme, const char *name)
{
  const char *data = g_get_user_data_dir();
  g_autofree char *index = g_build_filename("icons", theme, "index.theme", NULL);
  g_autofree char *contents = g_strdup_printf("[Icon Theme]\nName=%s\nDirectories=48/apps\n"
    "[48/apps]\nSize=48\nType=Scalable\nMinSize=16\nMaxSize=256\nContext=Applications\n", theme);
  write_fixture(data, index, contents);
  g_autofree char *path = g_build_filename("icons", theme, "48/apps", name, NULL);
  write_fixture(data, path, "<svg xmlns='http://www.w3.org/2000/svg' width='48' height='48'>"
                           "<rect width='48' height='48' fill='blue'/></svg>");
}

static void write_launcher(const char *id, const char *categories, const char *icon)
{
  g_autofree char *path = g_build_filename("applications", id, NULL);
  g_autofree char *contents = g_strdup_printf("[Desktop Entry]\nType=Application\n"
    "Name=Icon lookup test\nExec=/bin/sh\nCategories=%s\nIcon=%s\n", categories, icon);
  write_fixture(g_get_user_data_dir(), path, contents);
}

static void expect_icon(OSEDesktopIconThemes *themes, const char *id, const char *expected)
{
  g_autoptr(GDesktopAppInfo) app = g_desktop_app_info_new(id);
  g_assert_nonnull(app);
  g_autoptr(GtkIconInfo) match = OSELookupDesktopIcon(themes, app, 48, 2, GTK_ICON_LOOKUP_FORCE_SIZE);
  g_assert_nonnull(match);
  const char *path = gtk_icon_info_get_filename(match);
  g_assert_nonnull(path);
  g_test_message("%s resolves to %s", id, path);
  g_assert_true(g_str_has_suffix(path, expected));
  g_autoptr(GdkPixbuf) image = OSELoadDesktopIcon(match, 96);
  g_assert_nonnull(image);
  g_assert_cmpint(gdk_pixbuf_get_width(image), ==, 96);
}

static void desktop_icons(void)
{
  const char *generic = "nextspace-test-stock-icon";
  write_icon("Adwaita", "nextspace-test-stock-icon.svg");
  write_icon("Adwaita", "org.nextspace.NamedIcon.svg");
  write_icon("breeze", "nextspace-test-stock-icon.svg");
  write_icon("mate", "nextspace-test-stock-icon.svg");
  write_icon("hicolor", "org.nextspace.BundledIcon.svg");
  write_icon("hicolor", "texdoctk.svg");
  write_icon("breeze", "nextspace-test-bundled-name.svg");
  write_icon("hicolor", "nextspace-test-bundled-name.svg");
  write_launcher("org.nextspace.QtIcon.desktop", "Qt;", generic);
  write_launcher("org.nextspace.KDEIcon.desktop", "Qt;KDE;", generic);
  write_launcher("org.nextspace.BundledIcon.desktop", "Qt;KDE;", generic);
  write_launcher("org.nextspace.NamedIcon.desktop", "Qt;KDE;", "nextspace-test-bundled-name");
  write_fixture(g_get_user_data_dir(), "applications/texdoctk.desktop",
                "[Desktop Entry]\nType=Application\nName=TeXdoctk\nExec=/bin/sh\n");
  write_fixture(g_get_user_data_dir(), "applications/org.nextspace.MateIcon.desktop",
                "[Desktop Entry]\nType=Application\nName=Icon lookup test\nExec=/bin/sh\n"
                "Categories=GTK;System;TerminalEmulator;\nX-MATE-DocPath=test/index.html\n"
                "Icon=nextspace-test-stock-icon\n");

  OSEDesktopIconThemes themes = {0};
  expect_icon(&themes, "org.nextspace.QtIcon.desktop", "/Adwaita/48/apps/nextspace-test-stock-icon.svg");
  expect_icon(&themes, "org.nextspace.KDEIcon.desktop", "/breeze/48/apps/nextspace-test-stock-icon.svg");
  expect_icon(&themes, "org.nextspace.BundledIcon.desktop", "/hicolor/48/apps/org.nextspace.BundledIcon.svg");
  expect_icon(&themes, "texdoctk.desktop", "/hicolor/48/apps/texdoctk.svg");
  expect_icon(&themes, "org.nextspace.NamedIcon.desktop", "/hicolor/48/apps/nextspace-test-bundled-name.svg");
  expect_icon(&themes, "org.nextspace.MateIcon.desktop", "/mate/48/apps/nextspace-test-stock-icon.svg");
  OSEClearDesktopIconThemes(&themes);

  write_fixture(g_get_user_config_dir(), "gtk-3.0/settings.ini", "[Settings]\ngtk-icon-theme-name=Adwaita\n");
  expect_icon(&themes, "org.nextspace.KDEIcon.desktop", "/Adwaita/48/apps/nextspace-test-stock-icon.svg");
  expect_icon(&themes, "org.nextspace.MateIcon.desktop", "/Adwaita/48/apps/nextspace-test-stock-icon.svg");
  OSEClearDesktopIconThemes(&themes);
}

static void desktop_identity(void)
{
  const char *root = g_get_user_data_dir();
  write_fixture(root, "applications/org.example.Editor.desktop",
    "[Desktop Entry]\nType=Application\nName=Editor\nExec=/bin/true\nStartupWMClass=EditorWindow\n");
  write_fixture(root, "applications/org.example.true.desktop",
    "[Desktop Entry]\nType=Application\nName=True\nExec=/bin/true\n");
  write_fixture(root, "applications/org.example.Preferences.desktop",
    "[Desktop Entry]\nType=Application\nName=Preferences\nExec=/bin/true\nStartupWMClass=Ambiguous\n");
  write_fixture(root, "applications/org.example.Other.desktop",
    "[Desktop Entry]\nType=Application\nName=Other\nExec=/bin/true\nStartupWMClass=Ambiguous\n");
  GList *apps = g_app_info_get_all();
  OSEDesktopAppIndex index;
  OSEBuildDesktopAppIndex(&index, apps);
  g_assert_cmpstr(OSEDesktopAppID(&index, "org.example.Editor"), ==, "org.example.Editor.desktop");
  g_assert_cmpstr(OSEDesktopAppID(&index, "editorwindow"), ==, "org.example.Editor.desktop");
  g_assert_cmpstr(OSEDesktopAppID(&index, "ORG.EXAMPLE.EDITOR"), ==, "org.example.Editor.desktop");
  g_assert_cmpstr(OSEDesktopAppID(&index, "true"), ==, "org.example.true.desktop");
  g_assert_null(OSEDesktopAppID(&index, "Ambiguous"));
  OSEClearDesktopAppIndex(&index);
  g_list_free_full(apps, g_object_unref);
}

int main(int argc, char **argv)
{
  g_test_init(&argc, &argv, G_TEST_OPTION_ISOLATE_DIRS, NULL);
  g_test_add_func("/desktop-icon/theme-order", desktop_icons);
  g_test_add_func("/desktop-icon/application-identity", desktop_identity);
  return g_test_run();
}
