/* Draw ordinary GTK 4 buttons with the active native Aqua face. GTK retains
 * its widget, focus, pointer tracking, accessibility and clicked signal.
 * GPL-2.0-or-later. */
#include "../NativeUI/NativeUI.h"
#include <gtk/gtk.h>
#include <math.h>

static const char control_key[]="nextspace-aqua-button-control";
static const char style_class[]="nextspace-aqua-button";
static void (*original_snapshot)(GtkWidget *,GtkSnapshot *);
static void (*original_measure)(GtkWidget *,GtkOrientation,int,int *,int *,int *,int *);
static void (*original_activate)(GtkButton *);
static gboolean (*original_focus)(GtkWidget *,GtkDirectionType);

typedef struct {
  GtkWidget *widget;
  NXSControl *control;
  guint timer;
  gboolean active;
  gboolean pointer_held;
  gboolean invoking;
  gboolean restricted_focus, application_focus;
  gboolean click_focus, drawn_focus;
  double drawn_scale;
} AquaButton;

static double button_scale(GtkWidget *widget)
{
#if GTK_CHECK_VERSION(4,12,0)
  GtkNative *native=gtk_widget_get_native(widget);
  GdkSurface *surface=native?gtk_native_get_surface(native):NULL;
  if (surface) return gdk_surface_get_scale(surface);
#endif
  return gtk_widget_get_scale_factor(widget);
}

static GtkLabel *button_label(GtkWidget *widget)
{
  if (G_OBJECT_TYPE(widget)!=GTK_TYPE_BUTTON || !gtk_button_get_has_frame(GTK_BUTTON(widget)) ||
      gtk_widget_get_direction(widget)!=GTK_TEXT_DIR_LTR || gtk_widget_has_css_class(widget,"flat") ||
      gtk_widget_has_css_class(widget,"circular")) return NULL;
  for (GtkWidget *parent=widget;parent;parent=gtk_widget_get_parent(parent)) {
    if (gtk_widget_has_css_class(parent,"linked") || gtk_widget_has_css_class(parent,"nextspace-original-style") ||
        g_object_get_data(G_OBJECT(parent),"nextspace-original-control")) return NULL;
  }
  GtkWidget *child=gtk_button_get_child(GTK_BUTTON(widget));
  return GTK_IS_LABEL(child) && !gtk_label_get_use_markup(GTK_LABEL(child)) &&
    !gtk_label_get_attributes(GTK_LABEL(child)) ? GTK_LABEL(child):NULL;
}

static gboolean sync_button(AquaButton *button)
{
  GtkWidget *widget=button->widget;
  GtkLabel *label=button_label(widget);
  if (!label) return FALSE;
  NXSControlConfig config={
    .size=sizeof(config), .width=MAX(1,gtk_widget_get_width(widget)),
    .height=MAX(1,gtk_widget_get_height(widget)), .enabled=gtk_widget_is_sensitive(widget),
    .title=gtk_label_get_text(label),
    .press=(button->invoking || (button->pointer_held && (gtk_widget_get_state_flags(widget)&GTK_STATE_FLAG_ACTIVE)))?
      NXS_PRESS_HELD:NXS_PRESS_RELEASED
  };
  GtkRoot *root=gtk_widget_get_root(widget);
  if (GTK_IS_WINDOW(root)) {
    if (gtk_window_get_default_widget(GTK_WINDOW(root))==widget)
      config.flags |= NXS_CONTROL_DEFAULT_BUTTON;
    if (!gtk_window_is_active(GTK_WINDOW(root)))
      config.flags |= NXS_CONTROL_WINDOW_INACTIVE;
  }
  GdkRGBA background;
  if (gtk_style_context_lookup_color(gtk_widget_get_style_context(widget),"base_color",&background) && background.alpha==1) {
    config.flags|=NXS_CONTROL_BACKGROUND;
    config.background_rgb=((uint32_t)lround(background.red*255)<<16)|
      ((uint32_t)lround(background.green*255)<<8)|(uint32_t)lround(background.blue*255);
  }
  return nxs_control_sync(button->control,&config)!=0;
}

static gboolean focus_button(GtkWidget *widget,GtkDirectionType direction)
{
  AquaButton *button=g_object_get_data(G_OBJECT(widget),control_key);
  if ((direction==GTK_DIR_TAB_FORWARD || direction==GTK_DIR_TAB_BACKWARD) &&
      button && button->active && sync_button(button) &&
      !nxs_control_can_become_key_view(button->control)) return FALSE;
  return original_focus(widget,direction);
}

static void stock_button_action(void *context,int event,const NXSControlState *state)
{
  (void)state;
  GtkWidget *widget=context;
  if (event!=NXS_ACTIVATE || !gtk_widget_is_sensitive(widget)) return;
  gtk_widget_set_state_flags(widget,GTK_STATE_FLAG_ACTIVE,FALSE);
  gtk_widget_queue_draw(widget);
  g_signal_emit_by_name(widget,"clicked");
}

static void activate_button(GtkButton *sender)
{
  GtkWidget *widget=GTK_WIDGET(sender);
  AquaButton *button=g_object_get_data(G_OBJECT(widget),control_key);
  if (!button || !button->active || !sync_button(button)) {
    original_activate(sender);return;
  }
  if (!gtk_widget_is_sensitive(widget)) return;
  g_object_ref(widget);
  button->invoking=TRUE;
  nxs_control_focus(button->control,gtk_widget_has_focus(widget));
  gboolean accepted=nxs_control_perform_click(button->control,0)!=0;
  button->invoking=FALSE;
  gtk_widget_unset_state_flags(widget,GTK_STATE_FLAG_ACTIVE);
  gtk_widget_queue_draw(widget);
  if (!accepted) original_activate(sender);
  g_object_unref(widget);
}

static void primary_pressed(GtkGestureClick *gesture,int count,double x,double y,gpointer data)
{
  AquaButton *button=data;
  button->pointer_held=TRUE;
  gtk_widget_queue_draw(button->widget);
}

static void clear_primary_press(AquaButton *button)
{
  button->pointer_held=FALSE;
  gtk_widget_queue_draw(button->widget);
}

static void primary_released(GtkGestureClick *gesture,int count,double x,double y,gpointer data)
{clear_primary_press(data);}
static void primary_cancelled(GtkGesture *gesture,GdkEventSequence *sequence,gpointer data)
{clear_primary_press(data);}

static gboolean refresh_button(gpointer data)
{
  AquaButton *button=data;
  if (!gtk_widget_get_mapped(button->widget)) return G_SOURCE_CONTINUE;
  nxs_native_ui_dispatch_events(.001);
  GtkLabel *label=button_label(button->widget);
  gboolean active=label && nxs_control_uses_aqua_button(button->control);
  gboolean restricted=active && gtk_widget_is_sensitive(button->widget) && !nxs_control_can_become_key_view(button->control);
  gboolean focusable=gtk_widget_get_focusable(button->widget);
  if (restricted && !button->restricted_focus) {
    button->application_focus=focusable;
    gtk_widget_set_focusable(button->widget,FALSE);
  } else if (!restricted && button->restricted_focus && !focusable) {
    gtk_widget_set_focusable(button->widget,button->application_focus);
  }
  button->restricted_focus=restricted;
  if (active!=button->active) {
    button->active=active;
    if (active) {
      button->click_focus=gtk_widget_get_focus_on_click(button->widget);
      gtk_widget_set_focus_on_click(button->widget,FALSE);
      gtk_widget_add_css_class(button->widget,style_class);
    } else {
      gtk_widget_set_focus_on_click(button->widget,button->click_focus);
      gtk_widget_remove_css_class(button->widget,style_class);
    }
    if (label) gtk_widget_queue_resize(GTK_WIDGET(label));
    gtk_widget_queue_resize(button->widget);
    gtk_widget_queue_draw(button->widget);
  } else if (active && sync_button(button) &&
             (button->drawn_focus!=gtk_widget_has_focus(button->widget) ||
              button->drawn_scale!=button_scale(button->widget) ||
              nxs_control_needs_display(button->control))) {
    // Stock GTK updates its input and default state even when the transparent
    // CSS face has no visual transition of its own. Mirror those changes.
    gtk_widget_queue_draw(button->widget);
  }
  return G_SOURCE_CONTINUE;
}

static void destroy_button(gpointer data)
{
  AquaButton *button=data;
  g_source_remove(button->timer);
  nxs_control_destroy(button->control);
  g_free(button);
}

static void measure_label(GtkWidget *label,GtkOrientation orientation,int for_size,
                          int *minimum,int *natural,int *minimum_baseline,int *natural_baseline)
{
  GtkWidget *parent=gtk_widget_get_parent(label);
  AquaButton *button=parent?g_object_get_data(G_OBJECT(parent),control_key):NULL;
  if (button && button->active && button_label(parent)==GTK_LABEL(label) && sync_button(button)) {
    NXSSize size=nxs_control_size(button->control);
    int extent=ceil(orientation==GTK_ORIENTATION_HORIZONTAL?size.width:size.height);
    if (minimum) *minimum=extent;
    if (natural) *natural=extent;
    if (minimum_baseline) *minimum_baseline=-1;
    if (natural_baseline) *natural_baseline=-1;
    return;
  }
  original_measure(label,orientation,for_size,minimum,natural,minimum_baseline,natural_baseline);
}

static void snapshot_button(GtkWidget *widget,GtkSnapshot *snapshot)
{
  AquaButton *button=g_object_get_data(G_OBJECT(widget),control_key);
  if (button && button->active && sync_button(button)) {
    button->drawn_focus=gtk_widget_has_focus(widget);
    nxs_control_focus(button->control,button->drawn_focus);
    double scale=button_scale(widget);
    NXSBitmap bitmap=nxs_control_draw(button->control,scale);
    button->drawn_scale=scale;
    if (bitmap.pixels) {
      GBytes *bytes=g_bytes_new(bitmap.pixels,bitmap.stride*bitmap.height);
      GdkTexture *texture=gdk_memory_texture_new(bitmap.width,bitmap.height,
        GDK_MEMORY_B8G8R8A8_PREMULTIPLIED,bytes,bitmap.stride);
      GtkNative *native=gtk_widget_get_native(widget);
      graphene_rect_t allocation;
      double x=0,y=0;
      if (native && gtk_widget_compute_bounds(widget,GTK_WIDGET(native),&allocation)) {
        double sx,sy;gtk_native_get_surface_transform(native,&sx,&sy);
        double origin_x=allocation.origin.x-sx, origin_y=allocation.origin.y-sy;
        x=round(origin_x*scale)/scale-origin_x;
        y=round(origin_y*scale)/scale-origin_y;
      }
      // The native bitmap already contains quantized coverage. Mapping its
      // rounded pixel extent back to the logical allocation would interpolate
      // every row when the allocation ends on a half-device-pixel boundary.
      graphene_rect_t bounds=GRAPHENE_RECT_INIT(x,y,bitmap.width/scale,bitmap.height/scale);
      gtk_snapshot_append_texture(snapshot,texture,&bounds);
      g_object_unref(texture);
      g_bytes_unref(bytes);
      return;
    }
  }
  original_snapshot(widget,snapshot);
}

void nextspace_gtk4_attach_aqua_button(GtkWidget *widget)
{
  if (!button_label(widget) || g_object_get_data(G_OBJECT(widget),control_key) ||
      g_strcmp0(g_getenv("NEXTSPACE_NATIVE_CONTROLS"),"off")==0) return;
  NXSControl *control=nxs_control_create(NXS_BUTTON,stock_button_action,NULL,widget);
  if (!control) return;
  if (!original_snapshot) {
    GtkWidgetClass *button=GTK_WIDGET_CLASS(g_type_class_ref(GTK_TYPE_BUTTON));
    original_snapshot=button->snapshot;
    button->snapshot=snapshot_button;
    original_focus=button->focus;
    button->focus=focus_button;
    GtkButtonClass *stock=GTK_BUTTON_CLASS(button);
    original_activate=stock->activate;
    stock->activate=activate_button;
    GtkWidgetClass *label=GTK_WIDGET_CLASS(g_type_class_ref(GTK_TYPE_LABEL));
    original_measure=label->measure;
    label->measure=measure_label;
  }
  GdkDisplay *display=gtk_widget_get_display(widget);
  if (!g_object_get_data(G_OBJECT(display),"nextspace-aqua-button-css")) {
    GtkCssProvider *css=gtk_css_provider_new();
    gtk_css_provider_load_from_string(css,"button.nextspace-aqua-button { background: transparent;"
      " background-image: none; box-shadow: none; border: 0; border-image: none; outline: none;"
      " min-width: 0; min-height: 32px; padding: 0; }"
      " button.nextspace-aqua-button > label { margin: 0; padding: 0; }");
    gtk_style_context_add_provider_for_display(display,GTK_STYLE_PROVIDER(css),GTK_STYLE_PROVIDER_PRIORITY_USER);
    g_object_unref(css);
    g_object_set_data(G_OBJECT(display),"nextspace-aqua-button-css",GINT_TO_POINTER(1));
  }
  AquaButton *button=g_new0(AquaButton,1);
  button->widget=widget; button->control=control;
  GtkGesture *primary=gtk_gesture_click_new();
  gtk_gesture_single_set_button(GTK_GESTURE_SINGLE(primary),1);
  gtk_event_controller_set_propagation_phase(GTK_EVENT_CONTROLLER(primary),GTK_PHASE_CAPTURE);
  g_signal_connect(primary,"pressed",G_CALLBACK(primary_pressed),button);
  g_signal_connect(primary,"released",G_CALLBACK(primary_released),button);
  g_signal_connect(primary,"cancel",G_CALLBACK(primary_cancelled),button);
  gtk_widget_add_controller(widget,GTK_EVENT_CONTROLLER(primary));
  button->timer=g_timeout_add(50,refresh_button,button);
  g_object_set_data_full(G_OBJECT(widget),control_key,button,destroy_button);
  refresh_button(button);
}
