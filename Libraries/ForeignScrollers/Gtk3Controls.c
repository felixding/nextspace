/* Host ordinary GTK buttons using GNUstep drawing.
 * GTK keeps its event, action and accessibility objects. GPL-2.0-or-later. */
#include "../NativeUI/NativeUI.h"
#include <gtk/gtk.h>
#include <gtk/gtk-a11y.h>
#include <gdk/gdkwayland.h>
#include <math.h>

const char *nextspace_gtk3_foreign_parent(uintptr_t surface);
char *nextspace_gtk3_foreign_activation(void *window);
void nextspace_gtk3_observe_activation(void);
void nextspace_gtk3_attach_choice(GtkWidget *);
void nextspace_gtk3_attach_tabs(GtkWidget *);
void nextspace_gtk3_attach_entry(GtkWidget *);
void nextspace_gtk_attach_entry_frame(GtkWidget *);
void nextspace_gtk_attach_list_rows(GtkWidget *);
gboolean nextspace_gtk_attach_path_button(GtkWidget *);
static void (*original_color_clicked)(GtkButton *);

typedef struct {
  GtkColorButton *button;
  NXSColorDialog *dialog;
  GWeakRef return_focus;
} ColorEdit;

static ColorEdit *edit;

static gboolean poll_color(gpointer data)
{
  ColorEdit *session = data;
  GtkWidget *widget = GTK_WIDGET(session->button);
  NXSColorModel value = {.size=sizeof(value)};
  int result = NXS_COLOR_CANCELLED;
  if (gtk_widget_get_mapped(widget) && gtk_widget_is_sensitive(widget)) {
    nxs_native_ui_dispatch_events(0);
    result = nxs_color_dialog_result(session->dialog,&value);
  }
  if (result == NXS_COLOR_PENDING) return G_SOURCE_CONTINUE;
  edit = NULL;
  nxs_color_dialog_destroy(session->dialog);
  if (result == NXS_COLOR_ACCEPTED && gtk_widget_get_mapped(widget)) {
    GdkRGBA rgba = {value.red,value.green,value.blue,value.alpha};
    g_object_freeze_notify(G_OBJECT(widget));
    gtk_color_chooser_set_rgba(GTK_COLOR_CHOOSER(widget),&rgba);
    g_signal_emit_by_name(widget,"color-set");
    g_object_thaw_notify(G_OBJECT(widget));
  }
  g_weak_ref_clear(&session->return_focus);
  g_object_unref(session->button);
  g_free(session);
  return G_SOURCE_REMOVE;
}

static void color_clicked(GtkButton *button)
{
  GtkWidget *widget = GTK_WIDGET(button);
  GtkWidget *top = gtk_widget_get_toplevel(widget);
  GdkWindow *window = gtk_widget_get_window(top);
  if (window && GDK_IS_WAYLAND_WINDOW(window) && gtk_widget_is_sensitive(widget)) {
    g_autofree char *token = nextspace_gtk3_foreign_activation(window);
    if (edit) {
      /* The panel still edits its original well. A click on another well can
       * move GTK's focus before this handler reactivates the same panel. */
      if (GTK_IS_WINDOW(top) && gtk_window_get_focus(GTK_WINDOW(top))==widget) {
        g_autoptr(GtkWidget) focus=g_weak_ref_get(&edit->return_focus);
        if (focus && focus!=widget && gtk_widget_get_toplevel(focus)==top &&
            gtk_widget_get_mapped(focus) && gtk_widget_is_sensitive(focus))
          gtk_window_set_focus(GTK_WINDOW(top),focus);
      }
      if (token) nxs_color_dialog_activate(edit->dialog,token);
      return;
    }
    const char *parent = nextspace_gtk3_foreign_parent((uintptr_t)gdk_wayland_window_get_wl_surface(window));
    GdkRGBA rgba;
    gtk_color_chooser_get_rgba(GTK_COLOR_CHOOSER(button),&rgba);
    NXSColorModel model = {.size=sizeof(model),.red=rgba.red,.green=rgba.green,.blue=rgba.blue,.alpha=rgba.alpha};
    NXSColorDialog *dialog = parent ? nxs_color_dialog_open(&model,
        gtk_color_chooser_get_use_alpha(GTK_COLOR_CHOOSER(button)),
        gtk_color_button_get_title(GTK_COLOR_BUTTON(button)),parent) : NULL;
    if (dialog) {
      edit = g_new0(ColorEdit,1);
      edit->dialog = dialog;
      edit->button = g_object_ref(GTK_COLOR_BUTTON(button));
      g_weak_ref_init(&edit->return_focus,GTK_IS_WINDOW(top)?gtk_window_get_focus(GTK_WINDOW(top)):NULL);
      if (token) nxs_color_dialog_activate(dialog,token);
      g_timeout_add(12,poll_color,edit);
      return;
    }
  }
  original_color_clicked(button);
}

void nextspace_gtk3_init_color_buttons(void)
{
  GtkButtonClass *klass = g_type_class_ref(GTK_TYPE_COLOR_BUTTON);
  original_color_clicked = klass->clicked;
  klass->clicked = color_clicked;
}

static void dispose_control(gpointer data)
{
  nxs_control_destroy(data);
}

static int button_kind(GtkWidget *widget)
{
  if (!GTK_IS_BUTTON(widget))
    return 0;
  int requested = GPOINTER_TO_INT(g_object_get_data(G_OBJECT(widget), "nextspace-control-kind"));
  if (requested == NXS_BUTTON)
    return requested;
  if (GTK_IS_TOGGLE_BUTTON(widget) && (requested == NXS_CHECKBOX || requested == NXS_RADIO))
    return requested;
  GType type = G_OBJECT_TYPE(widget);
  if (GTK_IS_COLOR_BUTTON(widget)) return NXS_COLORWELL;
  if (!GTK_IS_TOGGLE_BUTTON(widget) || GTK_IS_MENU_BUTTON(widget)) return NXS_BUTTON;
  /* GTK uses indicatorless radio buttons for stack switchers and other
   * mutually exclusive push buttons. Their indicator mode defines the face. */
  if (!gtk_toggle_button_get_mode(GTK_TOGGLE_BUTTON(widget)))
    return NXS_BUTTON;
  if (type == GTK_TYPE_CHECK_BUTTON) return NXS_CHECKBOX;
  if (type == GTK_TYPE_RADIO_BUTTON) return NXS_RADIO;
  return 0;
}

/* GTK wraps stock labels and their optional image inside a box. Read the
 * displayed translation and preserve stock images when GTK shows them. */
static GtkWidget *stock_label(GtkWidget *widget)
{
  if (!gtk_widget_get_visible(widget) || !gtk_widget_get_child_visible(widget)) return NULL;
  if (GTK_IS_LABEL(widget)) return widget;
  if (!GTK_IS_CONTAINER(widget)) return NULL;
  GList *children = gtk_container_get_children(GTK_CONTAINER(widget));
  GtkWidget *label = NULL;
  for (GList *node = children; node && !label; node = node->next)
    label = stock_label(node->data);
  g_list_free(children);
  return label;
}

static GtkWidget *button_icon_widget(GtkWidget *widget)
{
  GtkWidget *child=gtk_bin_get_child(GTK_BIN(widget));
  if (GTK_IS_IMAGE(child)) return child;
  GtkButton *button=GTK_BUTTON(widget);
  if (gtk_button_get_label(button)) return NULL;
  /* GTK may wrap its image property in a box even without a label. */
  GtkWidget *image=gtk_button_get_image(button);
  return GTK_IS_IMAGE(image) && gtk_widget_get_mapped(image) ? image : NULL;
}

static const char *button_image(GtkWidget *widget,GtkWidget *child)
{
  if (!GTK_IS_IMAGE(child)) return NULL;
  GtkImage *image=GTK_IMAGE(child);
  const char *name=NULL;
  switch (gtk_image_get_storage_type(image)) {
    case GTK_IMAGE_ICON_NAME:
      gtk_image_get_icon_name(image,&name,NULL);
      break;
    case GTK_IMAGE_GICON: {
      GIcon *icon=NULL;
      gtk_image_get_gicon(image,&icon,NULL);
      if (!G_IS_THEMED_ICON(icon)) return NULL;
      name=g_themed_icon_get_names(G_THEMED_ICON(icon))[0];
      break;
    }
    default:
      return NULL;
  }
  if (!g_strcmp0(name,"window-close-symbolic") || !g_strcmp0(name,"window-close"))
    return "common_Close";
  if (!g_strcmp0(name,"tab-new-symbolic") || !g_strcmp0(name,"list-add-symbolic"))
    return "NSAddTemplate";
  if (!GTK_IS_MENU_BUTTON(widget)) return NULL;
  if (!g_strcmp0(name,"pan-down-symbolic")) return "common_ArrowDown";
  if (!g_strcmp0(name,"pan-up-symbolic")) return "common_ArrowUp";
  if (!g_strcmp0(name,"pan-start-symbolic")) return "common_ArrowLeft";
  if (!g_strcmp0(name,"pan-end-symbolic")) return "common_ArrowRight";
  return NULL;
}

static gboolean button_in_tab_label(GtkWidget *widget)
{
  GtkWidget *book = gtk_widget_get_ancestor(widget, GTK_TYPE_NOTEBOOK);
  if (!book) return FALSE;
  GtkNotebook *notebook = GTK_NOTEBOOK(book);
  while (gtk_widget_get_parent(widget) != book)
    widget = gtk_widget_get_parent(widget);
  for (int i = 0, count = gtk_notebook_get_n_pages(notebook); i < count; ++i) {
    GtkWidget *page = gtk_notebook_get_nth_page(notebook, i);
    if (gtk_notebook_get_tab_label(notebook, page) == widget) return TRUE;
  }
  return FALSE;
}

typedef struct {
  GtkWidget *widget;
  guint timer;
  gboolean aqua;
  gboolean restricted_focus, application_focus;
  gboolean click_focus;
  int native_height_request;
} ButtonRefresh;

static NXSControl *sync_button(GtkWidget *widget, double width, double height,
                               gboolean icon_only, const char *native_image, gboolean *draw_child);

static void queue_button_frame(GtkWidget *widget)
{
  GtkWidget *top=gtk_widget_get_toplevel(widget);
  if (g_object_get_data(G_OBJECT(widget),"nextspace-fractional-button") && GTK_IS_WINDOW(top))
    gtk_widget_queue_draw(top);
  else
    gtk_widget_queue_draw(widget);
}

static void button_state_changed(GtkWidget *widget,GtkStateFlags previous,gpointer unused)
{
  NXSControl *control=g_object_get_data(G_OBJECT(widget),"nextspace-native-button");
  if (control && nxs_control_uses_aqua_button(control)) queue_button_frame(widget);
}

static void stock_button_action(void *context,int event,const NXSControlState *state)
{
  (void)state;
  GtkWidget *widget=context;
  if (event!=NXS_ACTIVATE || !gtk_widget_is_sensitive(widget)) return;
  gtk_widget_set_state_flags(widget,GTK_STATE_FLAG_ACTIVE,FALSE);
  queue_button_frame(widget);
  gtk_button_clicked(GTK_BUTTON(widget));
}

static gboolean perform_stock_click(GtkWidget *widget)
{
  if (G_OBJECT_TYPE(widget)!=GTK_TYPE_BUTTON ||
      !g_object_get_data(G_OBJECT(widget),"nextspace-button-frame")) return FALSE;
  gboolean draw_child=FALSE;
  NXSControl *control=sync_button(widget,MAX(1,gtk_widget_get_allocated_width(widget)),
    MAX(1,gtk_widget_get_allocated_height(widget)),FALSE,NULL,&draw_child);
  if (!control || draw_child || !nxs_control_uses_aqua_button(control)) return FALSE;
  if (!gtk_widget_is_sensitive(widget)) return TRUE;
  g_object_ref(widget);
  nxs_control_focus(control,gtk_widget_has_visible_focus(widget));
  gboolean accepted=nxs_control_perform_click(control,0)!=0;
  if (!gtk_widget_in_destruction(widget)) {
    gtk_widget_unset_state_flags(widget,GTK_STATE_FLAG_ACTIVE);
    queue_button_frame(widget);
  }
  g_object_unref(widget);
  return accepted;
}

static void (*original_stock_activate)(GtkButton *);
static gboolean (*original_accessible_action)(AtkAction *,gint);
static gint (*original_accessible_count)(AtkAction *);
static const gchar *(*original_accessible_name)(AtkAction *,gint);
static const gchar *(*original_accessible_localized_name)(AtkAction *,gint);
static const gchar *(*original_accessible_description)(AtkAction *,gint);
static const gchar *(*original_accessible_key_binding)(AtkAction *,gint);
static gboolean (*original_button_focus)(GtkWidget *,GtkDirectionType);

static gboolean button_focus(GtkWidget *widget,GtkDirectionType direction)
{
  NXSControl *control=g_object_get_data(G_OBJECT(widget),"nextspace-native-button");
  if ((direction==GTK_DIR_TAB_FORWARD || direction==GTK_DIR_TAB_BACKWARD) &&
      G_OBJECT_TYPE(widget)==GTK_TYPE_BUTTON && control && nxs_control_uses_aqua_button(control) &&
      !nxs_control_can_become_key_view(control)) return FALSE;
  return original_button_focus(widget,direction);
}

static void stock_activate(GtkButton *button)
{
  if (!perform_stock_click(GTK_WIDGET(button))) original_stock_activate(button);
}

static gboolean accessible_action(AtkAction *action,gint index)
{
  GtkWidget *widget=gtk_accessible_get_widget(GTK_ACCESSIBLE(action));
  NXSControl *control=widget?g_object_get_data(G_OBJECT(widget),"nextspace-native-button"):NULL;
  if (widget && G_OBJECT_TYPE(widget)==GTK_TYPE_BUTTON &&
      g_object_get_data(G_OBJECT(widget),"nextspace-button-frame") &&
      (!gtk_widget_is_sensitive(widget) || !gtk_widget_get_visible(widget))) return FALSE;
  if (widget && G_OBJECT_TYPE(widget)==GTK_TYPE_BUTTON && control &&
      nxs_control_uses_aqua_button(control)) {
    if (!gtk_widget_is_sensitive(widget) || !gtk_widget_get_visible(widget)) return FALSE;
    if (index==0 && perform_stock_click(widget)) return TRUE;
    if (index==1) {
      gboolean handled=FALSE;
      g_signal_emit_by_name(widget,"popup-menu",&handled);
      return handled;
    }
  }
  return original_accessible_action(action,index);
}

static gboolean accessible_has_menu(AtkAction *action)
{
  GtkWidget *widget=gtk_accessible_get_widget(GTK_ACCESSIBLE(action));
  NXSControl *control=widget?g_object_get_data(G_OBJECT(widget),"nextspace-native-button"):NULL;
  return widget && G_OBJECT_TYPE(widget)==GTK_TYPE_BUTTON && control && nxs_control_uses_aqua_button(control) &&
    g_signal_has_handler_pending(widget,g_signal_lookup("popup-menu",GTK_TYPE_WIDGET),0,TRUE);
}

static gint accessible_count(AtkAction *action)
{ return original_accessible_count(action)+(accessible_has_menu(action)?1:0); }
static const gchar *accessible_name(AtkAction *action,gint index)
{ return index==1 && accessible_has_menu(action)?"Show Menu":original_accessible_name(action,index); }
static const gchar *accessible_localized_name(AtkAction *action,gint index)
{ return index==1 && accessible_has_menu(action)?"Show Menu":original_accessible_localized_name?original_accessible_localized_name(action,index):original_accessible_name(action,index); }
static const gchar *accessible_description(AtkAction *action,gint index)
{ return index==1 && accessible_has_menu(action)?"Shows the application menu":original_accessible_description(action,index); }
static const gchar *accessible_key_binding(AtkAction *action,gint index)
{ return index==1 && accessible_has_menu(action)?"":original_accessible_key_binding(action,index); }

static gboolean refresh_button(gpointer data)
{
  ButtonRefresh *refresh=data;
  if (!gtk_widget_get_mapped(refresh->widget)) return G_SOURCE_CONTINUE;
  NXSControl *control=g_object_get_data(G_OBJECT(refresh->widget),"nextspace-native-button");
  if (!control) return G_SOURCE_CONTINUE;
  nxs_native_ui_dispatch_events(.001);
  gboolean aqua=nxs_control_uses_aqua_button(control);
  if (G_OBJECT_TYPE(refresh->widget)==GTK_TYPE_BUTTON) {
    gboolean restricted=aqua && gtk_widget_is_sensitive(refresh->widget) && !nxs_control_can_become_key_view(control);
    gboolean focusable=gtk_widget_get_can_focus(refresh->widget);
    if (restricted && !refresh->restricted_focus) {
      refresh->application_focus=focusable;
      gtk_widget_set_can_focus(refresh->widget,FALSE);
    } else if (!restricted && refresh->restricted_focus && !focusable) {
      gtk_widget_set_can_focus(refresh->widget,refresh->application_focus);
    }
    refresh->restricted_focus=restricted;
    int width,height;
    gtk_widget_get_size_request(refresh->widget,&width,&height);
    if (aqua && (height<0 || height==refresh->native_height_request)) {
      int natural=(int)ceil(nxs_control_size(control).height);
      if (natural>0 && height!=natural) {
        gtk_widget_set_size_request(refresh->widget,width,natural);
        refresh->native_height_request=natural;
        GtkWidget *parent=gtk_widget_get_parent(refresh->widget);
        if (parent) gtk_widget_queue_draw(parent);
      }
    } else if (!aqua && height>0 && height==refresh->native_height_request) {
      gtk_widget_set_size_request(refresh->widget,width,-1);
      refresh->native_height_request=0;
      GtkWidget *parent=gtk_widget_get_parent(refresh->widget);
      if (parent) gtk_widget_queue_draw(parent);
    }
  }
  if (aqua != refresh->aqua) {
    if (G_OBJECT_TYPE(refresh->widget)==GTK_TYPE_BUTTON) {
      if (aqua) {
        refresh->click_focus=gtk_widget_get_focus_on_click(refresh->widget);
        gtk_widget_set_focus_on_click(refresh->widget,FALSE);
        gtk_style_context_add_class(gtk_widget_get_style_context(refresh->widget),"nextspace-aqua-button");
      } else {
        gtk_widget_set_focus_on_click(refresh->widget,refresh->click_focus);
        gtk_style_context_remove_class(gtk_widget_get_style_context(refresh->widget),"nextspace-aqua-button");
      }
    }
    refresh->aqua=aqua;
    gtk_widget_queue_resize(refresh->widget);
    GtkWidget *top=gtk_widget_get_toplevel(refresh->widget);
    gtk_widget_queue_draw(top);
  } else if (aqua && !button_icon_widget(refresh->widget)) {
    gboolean draw_child=FALSE;
    if (sync_button(refresh->widget,gtk_widget_get_allocated_width(refresh->widget),
                    gtk_widget_get_allocated_height(refresh->widget),FALSE,NULL,&draw_child) &&
        nxs_control_needs_display(control)) queue_button_frame(refresh->widget);
  }
  return G_SOURCE_CONTINUE;
}

static void destroy_button_refresh(gpointer data)
{
  ButtonRefresh *refresh=data;
  g_source_remove(refresh->timer);
  g_free(refresh);
}

static NXSControl *sync_button(GtkWidget *widget, double width, double height,
                               gboolean icon_only,const char *native_image,gboolean *draw_child)
{
  int kind = button_kind(widget);
  GtkButton *button = GTK_BUTTON(widget);
  GtkWidget *image = gtk_button_get_image(button);
  gboolean stock = gtk_button_get_use_stock(button);
  gboolean icon = kind==NXS_BUTTON && icon_only;
  gboolean flat = gtk_button_get_relief(button)==GTK_RELIEF_NONE;
  gboolean toggle = kind==NXS_BUTTON && GTK_IS_TOGGLE_BUTTON(widget) && !GTK_IS_MENU_BUTTON(widget);
  if (gtk_widget_get_app_paintable(widget) ||
      g_object_get_data(G_OBJECT(widget), "nextspace-original-control") ||
      (toggle && gtk_toggle_button_get_inconsistent(GTK_TOGGLE_BUTTON(widget))) ||
      (!icon && flat))
    return NULL;

  if (!kind)
    return NULL;
  GtkWidget *child = gtk_bin_get_child(GTK_BIN(widget));
  if (stock && child && !(image && gtk_widget_get_mapped(image))) child = stock_label(child);
  gboolean simple_label = GTK_IS_LABEL(child) && !gtk_label_get_use_markup(GTK_LABEL(child)) &&
      gtk_widget_get_direction(widget) != GTK_TEXT_DIR_RTL;
  if (kind != NXS_COLORWELL && !simple_label && !icon && kind != NXS_BUTTON) return NULL;
  /* A button can contain a live preview, several labels, or other widgets.
   * Give the original child its normal draw pass over the GNUstep bezel. */
  *draw_child = kind == NXS_BUTTON && child && !simple_label && !native_image;

  NXSControl *control = g_object_get_data(G_OBJECT(widget), "nextspace-native-button");
  if (!control) {
    gboolean ordinary=G_OBJECT_TYPE(widget)==GTK_TYPE_BUTTON && kind==NXS_BUTTON && !toggle && !icon && !*draw_child;
    control = nxs_control_create(kind, ordinary?stock_button_action:NULL, NULL, ordinary?widget:NULL);
    if (!control)
      return NULL;
    g_object_set_data_full(G_OBJECT(widget), "nextspace-native-button", control, dispose_control);
    if (kind == NXS_BUTTON && !toggle && !flat && !icon) {
      ButtonRefresh *refresh=g_new0(ButtonRefresh,1);
      refresh->widget=widget;
      refresh->timer=g_timeout_add(50,refresh_button,refresh);
      g_object_set_data_full(G_OBJECT(widget),"nextspace-aqua-refresh",refresh,destroy_button_refresh);
    }
  }
  int state = 0;
  if (kind == NXS_CHECKBOX || kind == NXS_RADIO)
    state = gtk_toggle_button_get_inconsistent(GTK_TOGGLE_BUTTON(widget)) ? -1 :
        gtk_toggle_button_get_active(GTK_TOGGLE_BUTTON(widget));
  else if (toggle)
    state = gtk_toggle_button_get_active(GTK_TOGGLE_BUTTON(widget));
  NXSControlConfig config = {
    .size = sizeof(config), .width = width, .height = height,
    .enabled = gtk_widget_is_sensitive(widget), .state = state,
    .title = simple_label ? gtk_label_get_text(GTK_LABEL(child)) : "",
    .image_name = native_image,
    .flags = 0,
    .press = (gtk_widget_get_state_flags(widget) & GTK_STATE_FLAG_ACTIVE) ?
        NXS_PRESS_HELD : NXS_PRESS_RELEASED
  };
  if (toggle) config.flags |= NXS_CONTROL_TOGGLE_BUTTON;
  GtkWidget *window=gtk_widget_get_toplevel(widget);
  if (kind == NXS_BUTTON && GTK_IS_WINDOW(window)) {
    if (gtk_window_get_default_widget(GTK_WINDOW(window))==widget)
      config.flags |= NXS_CONTROL_DEFAULT_BUTTON;
    if (!gtk_window_is_active(GTK_WINDOW(window)))
      config.flags |= NXS_CONTROL_WINDOW_INACTIVE;
  }
  GdkRGBA background;
  if (kind==NXS_BUTTON && !toggle && !icon && simple_label && nxs_control_uses_aqua_button(control) &&
      gtk_style_context_lookup_color(gtk_widget_get_style_context(widget),"base_color",&background) &&
      background.alpha==1) {
    config.flags|=NXS_CONTROL_BACKGROUND;
    config.background_rgb=((uint32_t)lround(background.red*255)<<16)|
      ((uint32_t)lround(background.green*255)<<8)|(uint32_t)lround(background.blue*255);
  }
  /* A tab close shares its tab surface. GTK retains the button's event area
   * and activation, including when its original style requests a bezel. */
  gboolean close_image=g_strcmp0(native_image,"common_Close")==0;
  if ((close_image && flat) || (icon && (flat || close_image) && button_in_tab_label(widget))) {
    config.flags |= NXS_CONTROL_BORDERLESS_BUTTON;
    if (close_image && config.enabled && config.press==NXS_PRESS_HELD)
      config.image_name="common_CloseH";
  }
  if (!nxs_control_sync(control,&config)) return NULL;
  if (kind == NXS_COLORWELL) {
    GdkRGBA rgba;
    gtk_color_chooser_get_rgba(GTK_COLOR_CHOOSER(widget),&rgba);
    NXSColorModel model = {.size=sizeof(model),.red=rgba.red,.green=rgba.green,.blue=rgba.blue,.alpha=rgba.alpha};
    if (!nxs_control_color_sync(control,&model)) return NULL;
  }
  return control;
}

static void (*button_preferred_width)(GtkWidget *,int *,int *);
static void (*button_preferred_height)(GtkWidget *,int *,int *);
static void (*button_width_for_height)(GtkWidget *,int,int *,int *);
static void (*button_height_for_width)(GtkWidget *,int,int *,int *);
static GtkSizeRequestMode (*button_request_mode)(GtkWidget *);

static gboolean aqua_button_size(GtkWidget *widget, gboolean horizontal, int *minimum, int *natural)
{
  if (!g_object_get_data(G_OBJECT(widget),"nextspace-button-frame") ||
      G_OBJECT_TYPE(widget)!=GTK_TYPE_BUTTON || GTK_IS_TOGGLE_BUTTON(widget) || button_kind(widget)!=NXS_BUTTON ||
      !GTK_IS_LABEL(gtk_bin_get_child(GTK_BIN(widget)))) return FALSE;
  NXSControl *control=g_object_get_data(G_OBJECT(widget),"nextspace-native-button");
  if (control && !nxs_control_uses_aqua_button(control)) return FALSE;
  gboolean draw_child=FALSE;
  control=sync_button(widget,MAX(1,gtk_widget_get_allocated_width(widget)),
                      MAX(1,gtk_widget_get_allocated_height(widget)),FALSE,NULL,&draw_child);
  if (!control || draw_child || !nxs_control_uses_aqua_button(control)) return FALSE;
  NXSSize size=nxs_control_size(control);
  int extent=ceil(horizontal?size.width:size.height);
  if (minimum) *minimum=extent;
  if (natural) *natural=extent;
  return TRUE;
}

static void preferred_width(GtkWidget *widget,int *minimum,int *natural)
{
  if (!aqua_button_size(widget,TRUE,minimum,natural)) button_preferred_width(widget,minimum,natural);
}

static void preferred_height(GtkWidget *widget,int *minimum,int *natural)
{
  if (!aqua_button_size(widget,FALSE,minimum,natural)) button_preferred_height(widget,minimum,natural);
}

static void preferred_width_for_height(GtkWidget *widget,int height,int *minimum,int *natural)
{
  if (!aqua_button_size(widget,TRUE,minimum,natural)) {
    if (button_width_for_height) button_width_for_height(widget,height,minimum,natural);
    else button_preferred_width(widget,minimum,natural);
  }
}

static void preferred_height_for_width(GtkWidget *widget,int width,int *minimum,int *natural)
{
  if (!aqua_button_size(widget,FALSE,minimum,natural)) {
    if (button_height_for_width) button_height_for_width(widget,width,minimum,natural);
    else button_preferred_height(widget,minimum,natural);
  }
}

static GtkSizeRequestMode request_mode(GtkWidget *widget)
{
  NXSControl *control=g_object_get_data(G_OBJECT(widget),"nextspace-native-button");
  if (G_OBJECT_TYPE(widget)==GTK_TYPE_BUTTON && control && nxs_control_uses_aqua_button(control))
    return GTK_SIZE_REQUEST_CONSTANT_SIZE;
  return button_request_mode(widget);
}

void nextspace_gtk3_button_face(GtkWidget *widget,GdkRectangle *face)
{
  int width=gtk_widget_get_allocated_width(widget),height=gtk_widget_get_allocated_height(widget);
  *face=(GdkRectangle){0,0,width,height};
  GtkWidget *icon=button_icon_widget(widget);
  if (icon && button_kind(widget)==NXS_BUTTON) {
    GtkRequisition natural;
    gtk_widget_get_preferred_size(icon,NULL,&natural);
    face->width=MIN(width,natural.width+6);
    face->height=MIN(height,natural.height+6);
    face->x=(width-face->width)/2;
    face->y=(height-face->height)/2;
  }
}

static gboolean draw(GtkWidget *widget, cairo_t *cr, gpointer unused)
{
  GtkWidget *child=gtk_bin_get_child(GTK_BIN(widget));
  gboolean draw_child=FALSE;
  GdkRectangle face;
  nextspace_gtk3_button_face(widget,&face);
  GtkWidget *icon=button_icon_widget(widget);
  const char *native_image=button_image(widget,icon);
  NXSControl *control = sync_button(widget,face.width,face.height,icon!=NULL,native_image,&draw_child);
  if (!control)
    return FALSE;
  nxs_control_focus(control, gtk_widget_has_visible_focus(widget));
  double scale = gtk_widget_get_scale_factor(widget);
  if (nxs_control_uses_aqua_button(control)) {
    double horizontal, vertical;
    cairo_surface_get_device_scale(cairo_get_target(cr),&horizontal,&vertical);
    if (horizontal>0 && horizontal==vertical) scale=horizontal;
  }
  if (G_OBJECT_TYPE(widget)==GTK_TYPE_BUTTON)
    g_object_set_data(G_OBJECT(widget),"nextspace-fractional-button",GINT_TO_POINTER(scale!=round(scale)));
  NXSBitmap bitmap = nxs_control_draw(control, scale);
  if (!bitmap.pixels)
    return FALSE;
  cairo_surface_t *surface = cairo_image_surface_create_for_data((unsigned char *)bitmap.pixels,
      CAIRO_FORMAT_ARGB32, bitmap.width, bitmap.height, bitmap.stride);
  cairo_surface_set_device_scale(surface, scale, scale);
  cairo_save(cr);
  cairo_set_source_surface(cr,surface,face.x,face.y);
  cairo_paint(cr);
  cairo_restore(cr);
  cairo_surface_destroy(surface);
  if (draw_child) gtk_container_propagate_draw(GTK_CONTAINER(widget),child,cr);
  return TRUE;
}

static gboolean (*original_button_draw)(GtkWidget *,cairo_t *);

static void style_button_labels(GtkWidget *widget)
{
  GdkScreen *screen=gtk_widget_get_screen(widget);
  if (!g_object_get_data(G_OBJECT(screen),"nextspace-button-palette")) {
    uint32_t normal,disabled;
    if (!nxs_control_label_colors(&normal,&disabled)) return;
    GtkCssProvider *provider=gtk_css_provider_new();
    g_autofree char *css=g_strdup_printf(
        "button.nextspace-aqua-button { background-color: transparent; background-image: none;"
        " border-color: transparent; border-image: none; box-shadow: none; outline-color: transparent; }"
        "button.nextspace-button-frame:not(.flat) label { color: #%06x; }"
        "button.nextspace-button-frame:not(.flat) label:disabled { color: #%06x; }",
        normal,disabled);
    gtk_css_provider_load_from_data(provider,css,-1,NULL);
    /* GTK settings supply the disabled foreground above the theme provider.
     * Application styles, font previews, and user styles retain precedence. */
    gtk_style_context_add_provider_for_screen(screen,GTK_STYLE_PROVIDER(provider),
        GTK_STYLE_PROVIDER_PRIORITY_SETTINGS+1);
    g_object_set_data_full(G_OBJECT(screen),"nextspace-button-palette",provider,g_object_unref);
  }
  gtk_style_context_add_class(gtk_widget_get_style_context(widget),"nextspace-button-frame");
}

static gboolean draw_button(GtkWidget *widget,cairo_t *cr)
{
  if (g_object_get_data(G_OBJECT(widget),"nextspace-button-frame") && draw(widget,cr,NULL))
    return GDK_EVENT_PROPAGATE;
  return original_button_draw(widget,cr);
}

static gboolean (*original_popover_draw)(GtkWidget *,cairo_t *);

static gboolean (*original_range_draw)(GtkWidget *,cairo_t *);
static gboolean draw_range(GtkWidget *widget,cairo_t *cr)
{
  NXSControl *control=g_object_get_data(G_OBJECT(widget),"nextspace-native-scale");
  if (!control || gtk_widget_get_app_paintable(widget) ||
      g_object_get_data(G_OBJECT(widget),"nextspace-original-control") ||
      gtk_range_get_show_fill_level(GTK_RANGE(widget))) return original_range_draw(widget,cr);

  GtkRange *range=GTK_RANGE(widget);
  gboolean vertical=gtk_orientable_get_orientation(GTK_ORIENTABLE(range))==GTK_ORIENTATION_VERTICAL;
  NXSSize knob=nxs_control_slider_minimum(control,vertical);
  GdkRectangle trough;
  gtk_range_get_range_rect(range,&trough);
  gint length=vertical?trough.height:trough.width;
  if (knob.width<=0 || knob.height<=0 || length<=0) return original_range_draw(widget,cr);

  /* Use GTK's allocated handle center. This includes RTL, inversion, page
   * size and CSS offsets, and follows the same position as mouse tracking. */
  gint start,end;
  gtk_range_get_slider_range(range,&start,&end);
  double position=((start+end)*0.5-(vertical?trough.y:trough.x))/length;
  NXSControlConfig config={
    .size=sizeof(config),.enabled=gtk_widget_is_sensitive(widget),
    .width=knob.width+(vertical?0:length),.height=knob.height+(vertical?length:0),
    .minimum=0,.maximum=1,.value=CLAMP(vertical?1-position:position,0,1)
  };
  if (!nxs_control_sync(control,&config)) return original_range_draw(widget,cr);
  nxs_control_focus(control,gtk_widget_has_visible_focus(widget));
  gint scale=gtk_widget_get_scale_factor(widget);
  NXSBitmap bitmap=nxs_control_draw(control,scale);
  if (!bitmap.pixels) return original_range_draw(widget,cr);
  double x=floor(trough.x+(trough.width-config.width)*0.5);
  double y=floor(trough.y+(trough.height-config.height)*0.5);
  cairo_surface_t *surface=cairo_image_surface_create_for_data((unsigned char *)bitmap.pixels,
      CAIRO_FORMAT_ARGB32,bitmap.width,bitmap.height,bitmap.stride);
  cairo_surface_set_device_scale(surface,scale,scale);
  cairo_save(cr);
  cairo_set_source_surface(cr,surface,x,y);
  cairo_paint(cr);
  cairo_restore(cr);
  cairo_surface_destroy(surface);
  return GDK_EVENT_PROPAGATE;
}

static void attach_scale(GtkWidget *widget)
{
  GType color_scale=g_type_from_name("GtkColorScale");
  if ((color_scale && g_type_is_a(G_OBJECT_TYPE(widget),color_scale)) ||
      !GDK_IS_WAYLAND_DISPLAY(gtk_widget_get_display(widget)) ||
      gtk_widget_get_app_paintable(widget) || g_object_get_data(G_OBJECT(widget),"nextspace-original-control")) return;
  NXSControl *control=nxs_control_create(NXS_SLIDER,NULL,NULL,NULL);
  if (!control) return;
  /* GtkScale draws its own marks and value around its call to GtkRange.
   * Replacing that base draw preserves those and subclass draw handlers. */
  if (!original_range_draw) {
    GtkWidgetClass *base=GTK_WIDGET_CLASS(g_type_class_peek(GTK_TYPE_RANGE));
    original_range_draw=base->draw;
    base->draw=draw_range;
  }
  g_object_set_data_full(G_OBJECT(widget),"nextspace-native-scale",control,dispose_control);
  g_object_set_data(G_OBJECT(widget),"nextspace-control-attached",GINT_TO_POINTER(1));
}

static gboolean draw_popover(GtkWidget *widget,cairo_t *cr)
{
  GtkWidget *child=gtk_bin_get_child(GTK_BIN(widget));
  if (gtk_widget_get_app_paintable(widget) ||
      !g_object_get_data(G_OBJECT(widget),"nextspace-popover-frame") ||
      !child || !gtk_widget_get_visible(child)) return original_popover_draw(widget,cr);
  /* Reconstruct the frame from the rectangle GTK allocated to the child,
   * before any alignment or margins. This also works when the popup flips. */
  GtkAllocation rect;
  gtk_widget_get_allocated_size(child,&rect,NULL);
  GtkStyleContext *style=gtk_widget_get_style_context(widget);
  GtkStateFlags state=gtk_style_context_get_state(style);
  GtkBorder padding,border;
  gtk_style_context_get_padding(style,state,&padding);
  gtk_style_context_get_border(style,state,&border);
  int width=gtk_container_get_border_width(GTK_CONTAINER(widget));
  rect.x-=padding.left+border.left+width;
  rect.y-=padding.top+border.top+width;
  rect.width+=padding.left+padding.right+border.left+border.right+2*width;
  rect.height+=padding.top+padding.bottom+border.top+border.bottom+2*width;
  int scale=gtk_widget_get_scale_factor(widget);
  NXSBitmap bitmap=nxs_popover_frame((NXSSize){rect.width,rect.height},scale);
  if (!bitmap.pixels) return original_popover_draw(widget,cr);
  cairo_surface_t *image=cairo_image_surface_create_for_data((unsigned char *)bitmap.pixels,
      CAIRO_FORMAT_ARGB32,bitmap.width,bitmap.height,bitmap.stride);
  cairo_surface_set_device_scale(image,scale,scale);
  cairo_save(cr);
  cairo_set_source_surface(cr,image,rect.x,rect.y);
  cairo_paint(cr);
  cairo_restore(cr);
  cairo_surface_destroy(image);
  gtk_container_propagate_draw(GTK_CONTAINER(widget),child,cr);
  return GDK_EVENT_PROPAGATE;
}

void nextspace_gtk3_attach_control(GtkWidget *widget)
{
  if (g_strcmp0(g_getenv("NEXTSPACE_NATIVE_CONTROLS"), "off") == 0 ||
      g_object_get_data(G_OBJECT(widget), "nextspace-original-control") ||
      g_object_get_data(G_OBJECT(widget), "nextspace-control-attached"))
    return;
  if (GTK_IS_POPOVER(widget) && !GTK_IS_POPOVER_MENU(widget) &&
      !gtk_widget_get_app_paintable(widget) && GDK_IS_WAYLAND_DISPLAY(gtk_widget_get_display(widget))) {
    /* Replace only GTK's default drawing. Subclass overrides and application
     * draw handlers, including after-handlers, still run in GTK's usual order. */
    GtkWidgetClass *base=GTK_WIDGET_CLASS(g_type_class_peek(GTK_TYPE_POPOVER));
    if (!original_popover_draw) {
      original_popover_draw=base->draw;
      base->draw=draw_popover;
    }
    GtkWidgetClass *klass=GTK_WIDGET_GET_CLASS(widget);
    if (klass->draw==original_popover_draw) klass->draw=draw_popover;
    g_object_set_data(G_OBJECT(widget),"nextspace-control-attached",GINT_TO_POINTER(1));
    g_object_set_data(G_OBJECT(widget),"nextspace-popover-frame",GINT_TO_POINTER(1));
    return;
  }
  nextspace_gtk_attach_list_rows(widget);
  if (nextspace_gtk_attach_path_button(widget)) return;
  if (GTK_IS_COMBO_BOX(widget)) nextspace_gtk3_attach_choice(widget);
  if (GTK_IS_SCALE(widget)) attach_scale(widget);
  if (GTK_IS_NOTEBOOK(widget)) nextspace_gtk3_attach_tabs(widget);
  if (GTK_IS_ENTRY(widget)) nextspace_gtk3_attach_entry(widget);
  else if (GTK_IS_TEXT_VIEW(widget)) nextspace_gtk_attach_entry_frame(widget);
  if (GTK_IS_COLOR_BUTTON(widget)) nextspace_gtk3_observe_activation();
  if (!button_kind(widget))
    return;
  g_object_set_data(G_OBJECT(widget), "nextspace-control-attached", GINT_TO_POINTER(1));
  if (button_kind(widget)==NXS_BUTTON && !GTK_IS_TOGGLE_BUTTON(widget)) {
    /* Change the default renderer only. Subclass and application draw
     * handlers can still add their own content before or after it. */
    GtkWidgetClass *base=GTK_WIDGET_CLASS(g_type_class_peek(GTK_TYPE_BUTTON));
    if (!original_button_draw) {
      original_button_draw=base->draw;
      base->draw=draw_button;
      original_button_focus=base->focus;
      base->focus=button_focus;
      GtkButtonClass *stock=GTK_BUTTON_CLASS(base);
      original_stock_activate=stock->activate;
      stock->activate=stock_activate;
      gpointer accessible_class=g_type_class_ref(GTK_TYPE_BUTTON_ACCESSIBLE);
      AtkActionIface *actions=g_type_interface_peek(accessible_class,ATK_TYPE_ACTION);
      if (actions && actions->do_action) {
        original_accessible_action=actions->do_action;
        actions->do_action=accessible_action;
        original_accessible_count=actions->get_n_actions;actions->get_n_actions=accessible_count;
        original_accessible_name=actions->get_name;actions->get_name=accessible_name;
        original_accessible_localized_name=actions->get_localized_name;actions->get_localized_name=accessible_localized_name;
        original_accessible_description=actions->get_description;actions->get_description=accessible_description;
        original_accessible_key_binding=actions->get_keybinding;actions->get_keybinding=accessible_key_binding;
      }
      button_preferred_width=base->get_preferred_width;
      button_preferred_height=base->get_preferred_height;
      button_width_for_height=base->get_preferred_width_for_height;
      button_height_for_width=base->get_preferred_height_for_width;
      button_request_mode=base->get_request_mode;
      base->get_preferred_width=preferred_width;
      base->get_preferred_height=preferred_height;
      base->get_preferred_width_for_height=preferred_width_for_height;
      base->get_preferred_height_for_width=preferred_height_for_width;
      base->get_request_mode=request_mode;
    }
    GtkWidgetClass *klass=GTK_WIDGET_GET_CLASS(widget);
    if (klass->draw==original_button_draw) klass->draw=draw_button;
    g_object_set_data(G_OBJECT(widget),"nextspace-button-frame",GINT_TO_POINTER(1));
    if (G_OBJECT_TYPE(widget)==GTK_TYPE_BUTTON)
      g_signal_connect(widget,"state-flags-changed",G_CALLBACK(button_state_changed),NULL);
    if (klass->draw==draw_button && !gtk_widget_get_app_paintable(widget) &&
        !g_object_get_data(G_OBJECT(widget),"nextspace-original-control") &&
        gtk_button_get_relief(GTK_BUTTON(widget))!=GTK_RELIEF_NONE)
      style_button_labels(widget);
    gtk_widget_queue_resize(widget);
    return;
  }
  g_signal_connect(widget, "draw", G_CALLBACK(draw), NULL);
}
