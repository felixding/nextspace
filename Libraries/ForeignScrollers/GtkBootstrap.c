/* Load GTK integration only in a process that actually initializes GTK.
 * No GTK or AppKit dependency is injected into other session processes.
 * GPL-2.0-or-later. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <unistd.h>

static void *symbol(const char *library,const char *name)
{
  void *value=dlsym(RTLD_NEXT,name);
  if(value) return value;
  /* PyGObject loads its dependencies RTLD_LOCAL; RTLD_NEXT alone cannot see
   * that scope. NOLOAD finds the existing object without injecting a library. */
  void *handle=dlopen(library,RTLD_NOW|RTLD_NOLOAD);
  if(handle) {value=dlsym(handle,name);dlclose(handle);}
  return value;
}
static unsigned gtk_major(void)
{
  unsigned (*major)(void)=symbol("libgtk-4.so.1","gtk_get_major_version");
  if(!major) major=symbol("libgtk-3.so.0","gtk_get_major_version");
  if (major) return major();
  const unsigned *legacy = symbol("libgtk-x11-2.0.so.0", "gtk_major_version");
  return legacy ? *legacy : 0;
}
static void *gtk_module;

/* The stock Qt click entry points are nonvirtual. This dependency-free
 * session preload delegates only to an already loaded Qt adapter, so ordinary
 * applications retain their usual library and application-owned signals. */
static int route_qt_button(void *original,void *button,int animated)
{
  Dl_info library,self;
  if (!original || !dladdr(original,&library) || !dladdr((void *)route_qt_button,&self)) return 0;
  int major=strstr(library.dli_fname,"libQt6Widgets")?6:strstr(library.dli_fname,"libQt5Widgets")?5:0;
  if (!major) return 0;
  char path[PATH_MAX];
  if (snprintf(path,sizeof(path),"%s",self.dli_fname)>=(int)sizeof(path)) return 0;
  char *slash=strrchr(path,'/');if(!slash)return 0;
  *slash='\0';size_t length=strlen(path);
  if (snprintf(path+length,sizeof(path)-length,"/qt%d/generic/libnextspace-qt-scrollbars.so",major)>=(int)(sizeof(path)-length))return 0;
  void *module=dlopen(path,RTLD_LAZY|RTLD_NOLOAD);
  if (!module)return 0;
  int (*activate)(void *,int)=dlsym(module,"nextspace_qt_stock_button_activate");
  int handled=activate && activate(button,animated);
  dlclose(module);return handled;
}

void nextspace_qt_click(void *button) __asm__("_ZN15QAbstractButton5clickEv");
void nextspace_qt_click(void *button)
{
  void (*original)(void *)=dlsym(RTLD_NEXT,"_ZN15QAbstractButton5clickEv");
  if (original && !route_qt_button((void *)original,button,0)) original(button);
}

void nextspace_qt_animate_click(void *button) __asm__("_ZN15QAbstractButton12animateClickEv");
void nextspace_qt_animate_click(void *button)
{
  void (*original)(void *)=dlsym(RTLD_NEXT,"_ZN15QAbstractButton12animateClickEv");
  if (original && !route_qt_button((void *)original,button,1)) original(button);
}

void nextspace_qt5_animate_click(void *button,int duration) __asm__("_ZN15QAbstractButton12animateClickEi");
void nextspace_qt5_animate_click(void *button,int duration)
{
  void (*original)(void *,int)=dlsym(RTLD_NEXT,"_ZN15QAbstractButton12animateClickEi");
  if (original && !route_qt_button((void *)original,button,1)) original(button,duration);
}

static void install(void)
{
  static int installed;
  unsigned major=gtk_major();
  const char *disabled = getenv("NEXTSPACE_TOOLKIT_UI");
  if (installed || (major != 2 && major != 3 && major != 4) || (disabled && strcmp(disabled, "off") == 0)) return;
  Dl_info info;
  if (!dladdr((void *)install, &info)) return;
  char path[PATH_MAX];
  if (snprintf(path, sizeof(path), "%s", info.dli_fname) >= (int)sizeof(path)) return;
  char *slash = strrchr(path, '/'); if (!slash) return; *slash = '\0';
  size_t length = strlen(path);
  if (snprintf(path + length, sizeof(path) - length, "/libnextspace-gtk%u-scrollbars.so",major) >= (int)(sizeof(path) - length)) return;
  void *module = dlopen(path, RTLD_NOW | RTLD_LOCAL);
  void (*initialize)(void) = module ? dlsym(module,major==4?"nextspace_gtk4_scrollbars_init":major==3?"nextspace_gtk3_scrollbars_init":"nextspace_gtk2_scrollbars_init") : NULL;
  if (initialize) { gtk_module = module; installed = 1; initialize(); }
}
static int install_idle(void *unused) { install();return 0; }

/* GI programs load GTK after process startup and may call gtk_init through a
 * library-local function pointer. GTK's public GObject registration boundary
 * still lets us schedule installation on the main context after construction. */
uintptr_t g_type_register_static_simple(uintptr_t parent,const char *name,unsigned class_size,
    void (*class_init)(void *,void *),unsigned instance_size,void (*instance_init)(void *,void *),unsigned flags)
{
  uintptr_t (*next)(uintptr_t,const char *,unsigned,void (*)(void *,void *),unsigned,void (*)(void *,void *),unsigned)
    =symbol("libgobject-2.0.so.0","g_type_register_static_simple");
  uintptr_t type=next(parent,name,class_size,class_init,instance_size,instance_init,flags);
  if(!strcmp(name,"GtkWidget") || !strcmp(name,"GtkWindow") || !strcmp(name,"GtkScrolledWindow")) {
    unsigned (*idle)(int,int (*)(void *),void *,void (*)(void *))=symbol("libglib-2.0.so.0","g_idle_add_full");
    if(idle) idle(0,install_idle,NULL,NULL);
  }
  return type;
}
static void gtk2_accessibility_modules(void)
{
  static int initialized;
  const char *disabled=getenv("NEXTSPACE_TOOLKIT_UI");
  if (initialized || (disabled && !strcmp(disabled,"off"))) return;
  initialized=1;
  Dl_info info;
  char path[PATH_MAX],gail[PATH_MAX],bridge[PATH_MAX],value[PATH_MAX*3];
  const char *gail_module="gail",*bridge_module="atk-bridge";
  if (dladdr((void *)gtk2_accessibility_modules,&info) &&
      snprintf(path,sizeof(path),"%s",info.dli_fname)<(int)sizeof(path)) {
    char *slash=strrchr(path,'/');
    if (slash) {
      *slash='\0';
      size_t length=strlen(path);
      if (snprintf(path+length,sizeof(path)-length,"/../xwayland/lib")<(int)(sizeof(path)-length) &&
          snprintf(gail,sizeof(gail),"%s/gtk-2.0/modules/libgail.so",path)<(int)sizeof(gail) &&
          snprintf(bridge,sizeof(bridge),"%s/gtk-2.0/modules/libatk-bridge.so",path)<(int)sizeof(bridge) &&
          access(gail,R_OK)==0 && access(bridge,R_OK)==0) {
        const char *paths=getenv("GTK_PATH");
        if (snprintf(value,sizeof(value),"%s/gtk-2.0%s%s",path,paths&&*paths?":":"",paths?paths:"")<(int)sizeof(value))
          setenv("GTK_PATH",value,1);
        gail_module=gail;bridge_module=bridge;
      }
    }
  }
  const char *modules=getenv("GTK_MODULES");
  if (snprintf(value,sizeof(value),"%s:%s%s%s",gail_module,bridge_module,modules&&*modules?":":"",modules?modules:"")<(int)sizeof(value))
    setenv("GTK_MODULES",value,1);
}

/* GTK2 and GTK3 accept arguments. GTK4 does not. */
void gtk_init(int *argc, char ***argv)
{
  unsigned major=gtk_major();
  if (!major) return;
  if (major == 2) gtk2_accessibility_modules();
  if (major == 4) { void (*next)(void) = symbol("libgtk-4.so.1", "gtk_init"); next(); }
  else {
    void (*next)(int *, char ***) = symbol(major == 2 ? "libgtk-x11-2.0.so.0" : "libgtk-3.so.0", "gtk_init");
    next(argc, argv);
  }
  install();
}
int gtk_init_check(int *argc, char ***argv)
{
  unsigned major=gtk_major();
  if (!major) return 0;
  if (major == 2) gtk2_accessibility_modules();
  int success;
  if (major == 4) { int (*next)(void) = symbol("libgtk-4.so.1", "gtk_init_check"); success = next(); }
  else {
    int (*next)(int *, char ***) = symbol(major == 2 ? "libgtk-x11-2.0.so.0" : "libgtk-3.so.0", "gtk_init_check");
    success = next(argc, argv);
  }
  if (success) install();
  return success;
}
int g_application_run(void *application, int argc, char **argv)
{
  /* GtkApplication initializes GTK internally; install the map hook before its
   * activation handler constructs widgets, including GtkBuilder-created ones. */
  install();
  const char *theme = getenv("GTK_THEME");
  if (gtk_module && theme && !strcmp(theme, "OneStepBack")) {
    void (*preserve_playback)(void) = dlsym(gtk_module, "nextspace_gtk4_preserve_amberol_playback");
    const char *(*application_id)(void *) = symbol("libgio-2.0.so.0", "g_application_get_application_id");
    const char *id = application_id ? application_id(application) : NULL;
    if (preserve_playback && id && !strcmp(id, "io.bassi.Amberol")) {
      /* Libadwaita skips its own theme when GTK_THEME is set. Let it load its
       * original styles and apply OneStepBack as a scoped adapter overlay. */
      unsetenv("GTK_THEME");
      preserve_playback();
    }
  }
  int (*next)(void *, int, char **) = symbol("libgio-2.0.so.0", "g_application_run");
  return next(application, argc, argv);
}

/* GtkFontChooser exposes its filter setter without a getter. GTK retains
 * ownership of the callback and data. Record the active pair for GtkFontButton. */
typedef int (*FontFilter)(const void *,const void *,void *);
void gtk_font_chooser_set_filter_func(void *chooser,FontFilter filter,void *data,void (*destroy)(void *))
{
  unsigned major=gtk_major();
  void (*original)(void *,FontFilter,void *,void (*)(void *))=symbol(
      major==4 ? "libgtk-4.so.1" : "libgtk-3.so.0","gtk_font_chooser_set_filter_func");
  if (!original) return;
  original(chooser,filter,data,destroy);
  if (major==3) {
    install();
    void (*remember)(void *,FontFilter,void *)=gtk_module ?
        dlsym(gtk_module,"nextspace_gtk3_font_filter") : NULL;
    if (remember) remember(chooser,filter,data);
  }
}

static int present_native_alert(void *window)
{
  if (gtk_major()!=3) return 0;
  install();
  int (*present)(void *)=gtk_module ? dlsym(gtk_module,"nextspace_gtk3_alert_present") : NULL;
  return present && present(window);
}

void gtk_window_present(void *window)
{
  if (present_native_alert(window)) return;
  void (*original)(void *)=symbol(gtk_major()==4 ? "libgtk-4.so.1" : "libgtk-3.so.0",
      "gtk_window_present");
  if (!original) original=symbol("libgtk-x11-2.0.so.0","gtk_window_present");
  if (original) original(window);
}

void gtk_window_present_with_time(void *window,uint32_t time)
{
  if (present_native_alert(window)) return;
  void (*original)(void *,uint32_t)=symbol(gtk_major()==4 ? "libgtk-4.so.1" : "libgtk-3.so.0",
      "gtk_window_present_with_time");
  if (!original) original=symbol("libgtk-x11-2.0.so.0","gtk_window_present_with_time");
  if (original) original(window,time);
}

void gtk_widget_hide(void *widget)
{
  if (gtk_module && gtk_major()==3) {
    void (*dismiss)(void *)=dlsym(gtk_module,"nextspace_gtk3_alert_dismiss");
    if (dismiss) dismiss(widget);
  }
  void (*original)(void *)=symbol(gtk_major()==4 ? "libgtk-4.so.1" : "libgtk-3.so.0","gtk_widget_hide");
  if (!original) original=symbol("libgtk-x11-2.0.so.0","gtk_widget_hide");
  if (original) original(widget);
}

typedef void (*SetAccels)(void *, const char *, const char *const *);
void gtk_application_set_accels_for_action(void *app, const char *action, const char *const *accels)
{
  unsigned major=gtk_major();
  SetAccels original=symbol(major==4 ? "libgtk-4.so.1" : "libgtk-3.so.0",
                            "gtk_application_set_accels_for_action");
  if (!original) return;
  install();
  void (*bind)(void *, const char *, const char *const *, SetAccels) =
      gtk_module ? dlsym(gtk_module, "nextspace_gtk_set_accels") : NULL;
  if (bind) bind(app, action, accels, original);
  else original(app, action, accels);
}

/* Bind public GTK menu requests even when the client did not use one of the
 * interposed GTK initialization entry points. */
static void *menu_function(const char *native, const char *original)
{
  unsigned major = gtk_major();
  const char *policy = getenv("NEXTSPACE_NATIVE_CONTEXT_MENUS");
  if (major == 3 && (!policy || strcmp(policy, "off"))) {
    install();
    if (gtk_module) {
      void *entry = dlsym(gtk_module, native);
      if (entry) return entry;
    }
  }
  return symbol(major == 2 ? "libgtk-x11-2.0.so.0" : "libgtk-3.so.0", original);
}

void *gtk_menu_new_from_model(void *model)
{
  void *(*call)(void *) = menu_function("nextspace_gtk3_menu_new_from_model", "gtk_menu_new_from_model");
  return call ? call(model) : NULL;
}

void gtk_menu_popup_at_rect(void *menu, void *window, const void *rectangle,
                            int rect_anchor, int menu_anchor, const void *event)
{
  void (*call)(void *, void *, const void *, int, int, const void *) =
      menu_function("nextspace_gtk3_menu_popup_at_rect", "gtk_menu_popup_at_rect");
  if (call) call(menu, window, rectangle, rect_anchor, menu_anchor, event);
}

void gtk_menu_popdown(void *menu)
{
  void (*call)(void *) = menu_function("nextspace_gtk3_menu_popdown", "gtk_menu_popdown");
  if (call) call(menu);
}

/* GtkMenu positions its popup against the actual event or caret GdkWindow.
 * GDK 3 exposes a setter for that transient parent but no public getter. */
void gdk_window_set_transient_for(void *window, void *parent)
{
  unsigned major = gtk_major();
  void (*original)(void *, void *) = symbol(major == 2 ? "libgdk-x11-2.0.so.0" : "libgdk-3.so.0",
                                            "gdk_window_set_transient_for");
  if (!original) return;
  original(window, parent);
  if (major == 3 && gtk_module) {
    void (*remember)(void *, void *) = dlsym(gtk_module, "nextspace_gtk3_context_parent");
    if (remember) remember(window, parent);
  }
}

void gtk_menu_popup_at_pointer(void *menu, const void *event)
{
  void (*call)(void *, const void *) =
      menu_function("nextspace_gtk3_menu_popup_at_pointer", "gtk_menu_popup_at_pointer");
  if (call) call(menu, event);
}

void gtk_menu_popup_at_widget(void *menu, void *widget, int widget_anchor, int menu_anchor,
                             const void *event)
{
  void (*call)(void *,void *,int,int,const void *)=
      menu_function("nextspace_gtk3_menu_popup_at_widget","gtk_menu_popup_at_widget");
  if (call) call(menu,widget,widget_anchor,menu_anchor,event);
}

typedef void (*MenuPosition)(void *, int *, int *, int *, void *);

void gtk_menu_popup(void *menu, void *parent_shell, void *parent_item,
                    MenuPosition position, void *data, unsigned button, uint32_t time)
{
  unsigned major = gtk_major();
  const char *policy = getenv("NEXTSPACE_NATIVE_CONTEXT_MENUS");
  if (major == 3 && !parent_shell && !parent_item && !position &&
      (!policy || strcmp(policy, "off"))) {
    install();
    int (*present)(void *, unsigned, uint32_t) =
        gtk_module ? dlsym(gtk_module, "nextspace_gtk3_try_legacy_context_menu") : NULL;
    if (present && present(menu, button, time))
      return;
  }
  void (*original)(void *, void *, void *, MenuPosition, void *, unsigned, uint32_t) =
      symbol(major == 2 ? "libgtk-x11-2.0.so.0" : "libgtk-3.so.0", "gtk_menu_popup");
  if (original)
    original(menu, parent_shell, parent_item, position, data, button, time);
}
