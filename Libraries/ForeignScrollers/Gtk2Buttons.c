/* Ordinary GTK2 buttons use the same AppKit provider as GTK3 and GTK4.
 * GtkButton retains its layout, input, clicked signal and application menu. */
#include "../NativeUI/NativeUI.h"
#include <gtk/gtk.h>
#include <gdk/gdkx.h>
#include <X11/Xatom.h>
#include <math.h>

static const char control_key[]="nextspace-aqua-button-control";
static gboolean (*original_expose)(GtkWidget *,GdkEventExpose *);
static void (*original_request)(GtkWidget *,GtkRequisition *);
static gboolean (*original_focus)(GtkWidget *,GtkDirectionType);
static void (*original_activate)(GtkButton *);

typedef struct {
  GtkWidget *widget;
  NXSControl *control;
  guint timer;
  gboolean active,click_focus,restricted_focus,application_focus,invoking;
  double density;
  int requested_width,requested_height,applied_width,applied_height;
} Button;

static double current_density=1.0;
static Atom scale_atom;

static void read_density(void)
{
  Display *display=GDK_DISPLAY_XDISPLAY(gdk_display_get_default());
  GdkWindow *root=gdk_get_default_root_window();
  if (!display || !root || !scale_atom) return;
  Atom type;
  int format;
  unsigned long count,remaining;
  unsigned char *bytes=NULL;
  if (XGetWindowProperty(display,GDK_WINDOW_XID(root),scale_atom,0,1,False,XA_CARDINAL,
        &type,&format,&count,&remaining,&bytes)==Success &&
      type==XA_CARDINAL && format==32 && count==1 && !remaining) {
    unsigned long ticks=*(unsigned long *)bytes;
    if (ticks>=60 && ticks<=960) current_density=ticks/120.0;
  }
  if (bytes) XFree(bytes);
}

static GdkFilterReturn root_property(GdkXEvent *native_event,GdkEvent *event,gpointer unused)
{
  (void)event;(void)unused;
  XEvent *xevent=native_event;
  if (xevent->type==PropertyNotify && xevent->xproperty.atom==scale_atom) read_density();
  return GDK_FILTER_CONTINUE;
}

static void initialize_density(void)
{
  GdkWindow *root=gdk_get_default_root_window();
  Display *display=GDK_DISPLAY_XDISPLAY(gdk_display_get_default());
  if (!root || !display) return;
  scale_atom=XInternAtom(display,"_NEXTSPACE_UI_SCALE120",False);
  read_density();
  gdk_window_set_events(root,gdk_window_get_events(root)|GDK_PROPERTY_CHANGE_MASK);
  gdk_window_add_filter(root,root_property,NULL);
}

static void update_request(Button *button)
{
  GtkWidget *widget=button->widget;
  int width,height;
  gtk_widget_get_size_request(widget,&width,&height);
  if (width!=button->applied_width) button->requested_width=width;
  if (height!=button->applied_height) button->requested_height=height;
  if (button->density==current_density && width==button->applied_width && height==button->applied_height) return;
  button->density=current_density;
  int scaled_width=button->requested_width<0?-1:lround(button->requested_width*button->density);
  int scaled_height=button->requested_height<0?-1:lround(button->requested_height*button->density);
  button->applied_width=scaled_width;button->applied_height=scaled_height;
  if (width!=scaled_width || height!=scaled_height) gtk_widget_set_size_request(widget,scaled_width,scaled_height);
  gtk_widget_queue_resize(widget);
  gtk_widget_queue_draw(widget);
}

static GtkLabel *stock_label(GtkWidget *widget)
{
  if (G_OBJECT_TYPE(widget)!=GTK_TYPE_BUTTON ||
      gtk_widget_get_direction(widget)!=GTK_TEXT_DIR_LTR ||
      gtk_button_get_relief(GTK_BUTTON(widget))==GTK_RELIEF_NONE ||
      gtk_widget_get_app_paintable(widget) ||
      g_object_get_data(G_OBJECT(widget),"nextspace-original-control")) return NULL;
  GtkWidget *child=gtk_bin_get_child(GTK_BIN(widget));
  return GTK_IS_LABEL(child) && !gtk_label_get_use_markup(GTK_LABEL(child)) &&
    !gtk_label_get_attributes(GTK_LABEL(child)) ? GTK_LABEL(child):NULL;
}

static gboolean sync_button(Button *button)
{
  GtkWidget *widget=button->widget;
  GtkLabel *label=stock_label(widget);
  if (!label) return FALSE;
  GtkAllocation allocation;
  gtk_widget_get_allocation(widget,&allocation);
  NXSControlConfig config={
    .size=sizeof(config),.width=MAX(1,lround(allocation.width/button->density)),
    .height=MAX(1,lround(allocation.height/button->density)),
    .enabled=gtk_widget_is_sensitive(widget),.title=gtk_label_get_text(label),
    .press=button->invoking || gtk_widget_get_state(widget)==GTK_STATE_ACTIVE?NXS_PRESS_HELD:NXS_PRESS_RELEASED,
    .flags=NXS_CONTROL_BACKGROUND
  };
  GtkWidget *window=gtk_widget_get_toplevel(widget);
  if (GTK_IS_WINDOW(window)) {
    if (gtk_window_get_default_widget(GTK_WINDOW(window))==widget) config.flags|=NXS_CONTROL_DEFAULT_BUTTON;
    if (!gtk_window_is_active(GTK_WINDOW(window))) config.flags|=NXS_CONTROL_WINDOW_INACTIVE;
  }
  GdkColor background=gtk_widget_get_style(widget)->bg[GTK_STATE_NORMAL];
  config.background_rgb=((guint32)(background.red/257)<<16)|((guint32)(background.green/257)<<8)|(background.blue/257);
  return nxs_control_sync(button->control,&config)!=0;
}

static void stock_action(void *context,int event,const NXSControlState *state)
{
  (void)state;
  GtkWidget *widget=context;
  if (event!=NXS_ACTIVATE || !gtk_widget_is_sensitive(widget)) return;
  GtkStateType previous=gtk_widget_get_state(widget);
  gtk_widget_set_state(widget,GTK_STATE_ACTIVE);
  gtk_widget_queue_draw(widget);
  gtk_button_clicked(GTK_BUTTON(widget));
  gtk_widget_set_state(widget,previous);
}

static gboolean refresh_button(gpointer data)
{
  Button *button=data;
  GtkWidget *widget=button->widget;
  if (!gtk_widget_get_mapped(widget)) return TRUE;
  nxs_native_ui_dispatch_events(.001);
  update_request(button);
  gboolean active=stock_label(widget) && nxs_control_uses_aqua_button(button->control);
  gboolean restricted=active && gtk_widget_is_sensitive(widget) &&
    !nxs_control_can_become_key_view(button->control);
  if (restricted && !button->restricted_focus) {
    button->application_focus=gtk_widget_get_can_focus(widget);
    gtk_widget_set_can_focus(widget,FALSE);
  } else if (!restricted && button->restricted_focus) gtk_widget_set_can_focus(widget,button->application_focus);
  button->restricted_focus=restricted;
  if (active!=button->active) {
    button->active=active;
    if (active) {
      button->click_focus=gtk_button_get_focus_on_click(GTK_BUTTON(widget));
      gtk_button_set_focus_on_click(GTK_BUTTON(widget),FALSE);
    } else gtk_button_set_focus_on_click(GTK_BUTTON(widget),button->click_focus);
    gtk_widget_queue_resize(widget);
    gtk_widget_queue_draw(widget);
  } else if(active && sync_button(button) && nxs_control_needs_display(button->control))
    gtk_widget_queue_draw(widget);
  return TRUE;
}

static void destroy_button(gpointer data)
{
  Button *button=data;
  if (button->timer) g_source_remove(button->timer);
  nxs_control_destroy(button->control);
  g_free(button);
}

static Button *button_for(GtkWidget *widget)
{
  if (!stock_label(widget)) return NULL;
  Button *button=g_object_get_data(G_OBJECT(widget),control_key);
  if (!button) {
    NXSControl *control=nxs_control_create(NXS_BUTTON,stock_action,NULL,widget);
    if (!control) return NULL;
    button=g_new0(Button,1);
    button->widget=widget;button->control=control;
    button->density=current_density;
    button->requested_width=button->requested_height=button->applied_width=button->applied_height=-1;
    button->timer=g_timeout_add(50,refresh_button,button);
    g_object_set_data_full(G_OBJECT(widget),control_key,button,destroy_button);
    button->active=nxs_control_uses_aqua_button(control);
    if (button->active) {
      button->click_focus=gtk_button_get_focus_on_click(GTK_BUTTON(widget));
      gtk_button_set_focus_on_click(GTK_BUTTON(widget),FALSE);
    }
  }
  return button->active && sync_button(button)?button:NULL;
}

static void request_button(GtkWidget *widget,GtkRequisition *size)
{
  Button *button=button_for(widget);
  if (button) {
    NXSSize native=nxs_control_size(button->control);
    size->width=lround(native.width*button->density);size->height=lround(native.height*button->density);
    return;
  }
  original_request(widget,size);
}

static gboolean expose_button(GtkWidget *widget,GdkEventExpose *event)
{
  Button *button=button_for(widget);
  if (!button) return original_expose(widget,event);
  nxs_control_focus(button->control,gtk_widget_has_focus(widget));
  NXSBitmap bitmap=nxs_control_draw(button->control,button->density);
  if (!bitmap.pixels) return original_expose(widget,event);
  GtkAllocation a;
  gtk_widget_get_allocation(widget,&a);
  cairo_t *cr=gdk_cairo_create(event->window);
  gdk_cairo_region(cr,event->region);
  cairo_clip(cr);
  if (!gtk_widget_get_has_window(widget)) cairo_translate(cr,a.x,a.y);
  cairo_surface_t *surface=cairo_image_surface_create_for_data((unsigned char *)bitmap.pixels,
    CAIRO_FORMAT_ARGB32,bitmap.width,bitmap.height,bitmap.stride);
  cairo_set_source_surface(cr,surface,0,0);
  cairo_paint(cr);
  cairo_surface_destroy(surface);
  cairo_destroy(cr);
  return TRUE;
}

static gboolean focus_button(GtkWidget *widget,GtkDirectionType direction)
{
  Button *button=button_for(widget);
  if (button && (direction==GTK_DIR_TAB_FORWARD || direction==GTK_DIR_TAB_BACKWARD) &&
      !nxs_control_can_become_key_view(button->control)) return FALSE;
  return original_focus(widget,direction);
}

static gboolean activate_stock(GtkWidget *widget)
{
  Button *button=button_for(widget);
  if (!button) return FALSE;
  if (!gtk_widget_is_sensitive(widget)) return TRUE;
  g_object_ref(widget);
  button->invoking=TRUE;
  nxs_control_focus(button->control,gtk_widget_has_focus(widget));
  gboolean accepted=nxs_control_perform_click(button->control,0)!=0;
  button->invoking=FALSE;
  gtk_widget_queue_draw(widget);
  g_object_unref(widget);
  return accepted;
}

static void activate_button(GtkButton *button)
{
  if (!activate_stock(GTK_WIDGET(button))) original_activate(button);
}

static gboolean (*original_ax_action)(AtkAction *,gint);
static gint (*original_ax_count)(AtkAction *);
static const gchar *(*original_ax_name)(AtkAction *,gint);
static const gchar *(*original_ax_localized)(AtkAction *,gint);
static const gchar *(*original_ax_description)(AtkAction *,gint);
static const gchar *(*original_ax_binding)(AtkAction *,gint);

static GtkWidget *accessible_widget(AtkAction *action)
{
  return GTK_IS_ACCESSIBLE(action)?gtk_accessible_get_widget(GTK_ACCESSIBLE(action)):NULL;
}
static gboolean has_menu(AtkAction *action)
{
  GtkWidget *widget=accessible_widget(action);
  Button *button=widget?button_for(widget):NULL;
  return button && g_signal_has_handler_pending(widget,g_signal_lookup("popup-menu",GTK_TYPE_WIDGET),0,TRUE);
}
static gint ax_count(AtkAction *a)
{ return original_ax_count(a)+(has_menu(a)?1:0); }
static const gchar *ax_name(AtkAction *a,gint i)
{ return i==1 && has_menu(a)?"Show Menu":original_ax_name(a,i); }
static const gchar *ax_localized(AtkAction *a,gint i)
{ return i==1 && has_menu(a)?"Show Menu":original_ax_localized?original_ax_localized(a,i):original_ax_name(a,i); }
static const gchar *ax_description(AtkAction *a,gint i)
{ return i==1 && has_menu(a)?"Shows the application menu":original_ax_description(a,i); }
static const gchar *ax_binding(AtkAction *a,gint i)
{ return i==1 && has_menu(a)?"":original_ax_binding(a,i); }
static gboolean ax_action(AtkAction *a,gint i)
{
  GtkWidget *widget=accessible_widget(a);
  if (widget && button_for(widget)) {
    if(!gtk_widget_get_visible(widget)||!gtk_widget_is_sensitive(widget)) return FALSE;
    if(i==0 && activate_stock(widget)) return TRUE;
    if(i==1 && has_menu(a)) {
      gboolean handled=FALSE;g_signal_emit_by_name(widget,"popup-menu",&handled);return handled;
    }
  }
  return original_ax_action(a,i);
}
static gboolean on_map(GSignalInvocationHint *hint,guint count,const GValue *values,gpointer data)
{
  (void)hint;(void)data;
  GtkWidget *widget=count?g_value_get_object(values):NULL;
  if (!widget || !stock_label(widget) || original_ax_action) return TRUE;
  AtkObject *object=gtk_widget_get_accessible(widget);
  if (!ATK_IS_ACTION(object)) return TRUE;
  AtkActionIface *iface=ATK_ACTION_GET_IFACE(object);
  if (!iface->do_action || !iface->get_n_actions || !iface->get_name) return TRUE;
  original_ax_action=iface->do_action;iface->do_action=ax_action;
  original_ax_count=iface->get_n_actions;iface->get_n_actions=ax_count;
  original_ax_name=iface->get_name;iface->get_name=ax_name;
  original_ax_localized=iface->get_localized_name;iface->get_localized_name=ax_localized;
  original_ax_description=iface->get_description;iface->get_description=ax_description;
  original_ax_binding=iface->get_keybinding;iface->get_keybinding=ax_binding;
  return TRUE;
}

void nextspace_gtk2_scrollbars_init(void)
{
  initialize_density();
  GtkWidgetClass *widget=GTK_WIDGET_CLASS(g_type_class_ref(GTK_TYPE_BUTTON));
  original_request=widget->size_request;widget->size_request=request_button;
  original_expose=widget->expose_event;widget->expose_event=expose_button;
  original_focus=widget->focus;widget->focus=focus_button;
  GtkButtonClass *button=GTK_BUTTON_CLASS(widget);
  original_activate=button->activate;button->activate=activate_button;
  g_signal_add_emission_hook(g_signal_lookup("map",GTK_TYPE_WIDGET),0,on_map,NULL,NULL);
}
