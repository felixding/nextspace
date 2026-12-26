/* Ordinary stock GTK Cancel control and application-owned test commands. */
#include <gtk/gtk.h>
#include <stdio.h>
#include <string.h>
#include <stdint.h>
#include <unistd.h>

static GtkWidget *window,*cancel,*save,*disabled,*entry,*popup;
static GMainLoop *loop;
static unsigned actions,menu_actions;
static gboolean has_menu;
static gulong popup_handler;

static void emit_event(const char *kind,const char *name,gboolean held)
{
  printf("{\"event\":\"%s\",\"name\":\"%s\",\"held\":%s,\"actions\":%u,\"menu_actions\":%u,\"time_us\":%" G_GINT64_FORMAT "}\n",
         kind,name,held?"true":"false",actions,menu_actions,g_get_monotonic_time());
  fflush(stdout);
}

static void action(GtkButton *button,gpointer ignored)
{
  actions++;
#if GTK_MAJOR_VERSION >= 3
  gboolean held=(gtk_widget_get_state_flags(GTK_WIDGET(button))&GTK_STATE_FLAG_ACTIVE)!=0;
#else
  gboolean held=gtk_widget_get_state(GTK_WIDGET(button))==GTK_STATE_ACTIVE;
#endif
  emit_event("action",gtk_button_get_label(button),held);
}

#if GTK_MAJOR_VERSION == 2
static gboolean pointer_event(GtkWidget *widget,GdkEventButton *event,gpointer unused)
{
  printf("{\"event\":\"pointer\",\"name\":\"%s\",\"pressed\":%s,\"button\":%u,"
         "\"x\":%.3f,\"y\":%.3f,\"root_x\":%.3f,\"root_y\":%.3f}\n",
         gtk_button_get_label(GTK_BUTTON(widget)),event->type==GDK_BUTTON_PRESS?"true":"false",
         event->button,event->x,event->y,event->x_root,event->y_root);
  fflush(stdout);
  return FALSE;
}
#endif

static void menu_action(void)
{
  menu_actions++;
  emit_event("menu-action","Application menu",FALSE);
}

#if GTK_MAJOR_VERSION >= 4
static void activate_menu(GSimpleAction *action,GVariant *parameter,gpointer data)
{ menu_action(); }
static void right_click(GtkGestureClick *gesture,int n,double x,double y,gpointer data)
{
  if (!has_menu) return;
  GtkWidget *popover=GTK_WIDGET(data);
  gtk_popover_set_pointing_to(GTK_POPOVER(popover),&(GdkRectangle){(int)x,(int)y,1,1});
  gtk_popover_popup(GTK_POPOVER(popover));
}
#else
static void item_activate(GtkMenuItem *item,gpointer data) { menu_action(); }
static gboolean keyboard_menu(GtkWidget *widget,gpointer data)
{
  if (!has_menu)return FALSE;
#if GTK_MAJOR_VERSION >= 3
  gtk_menu_popup_at_widget(GTK_MENU(popup),widget,GDK_GRAVITY_SOUTH_WEST,GDK_GRAVITY_NORTH_WEST,NULL);
#else
  gtk_menu_popup(GTK_MENU(popup),NULL,NULL,NULL,NULL,0,gtk_get_current_event_time());
#endif
  return TRUE;
}
static gboolean right_click(GtkWidget *widget,GdkEventButton *event,gpointer data)
{
  if (!has_menu||event->button!=3) return FALSE;
#if GTK_MAJOR_VERSION >= 3
  gtk_menu_popup_at_pointer(GTK_MENU(popup),(GdkEvent *)event);
#else
  gtk_menu_popup(GTK_MENU(popup),NULL,NULL,NULL,NULL,event->button,event->time);
#endif
  return TRUE;
}
#endif

static const char *tf(gboolean f) { return f?"true":"false"; }

static gboolean is_default(GtkWidget *w)
{
#if GTK_MAJOR_VERSION >= 4
  return gtk_window_get_default_widget(GTK_WINDOW(window))==w;
#else
  return gtk_window_get_default_widget(GTK_WINDOW(window))==w;
#endif
}

static void button_state(GtkWidget *w)
{
  int x=0,y=0,width=0,height=0,nw=0,nh=0;
#if GTK_MAJOR_VERSION >= 4
  graphene_rect_t rect;
  if (gtk_widget_compute_bounds(w,window,&rect)) { x=(int)rect.origin.x;y=(int)rect.origin.y; }
  width=gtk_widget_get_width(w);height=gtk_widget_get_height(w);
  int min;gtk_widget_measure(w,GTK_ORIENTATION_HORIZONTAL,-1,&min,&nw,NULL,NULL);
  gtk_widget_measure(w,GTK_ORIENTATION_VERTICAL,-1,&min,&nh,NULL,NULL);
#elif GTK_MAJOR_VERSION >= 3
  gtk_widget_translate_coordinates(w,window,0,0,&x,&y);
  width=gtk_widget_get_allocated_width(w);height=gtk_widget_get_allocated_height(w);
  GtkRequisition natural;gtk_widget_get_preferred_size(w,NULL,&natural);nw=natural.width;nh=natural.height;
#else
  gtk_widget_translate_coordinates(w,window,0,0,&x,&y);
  GtkAllocation allocation;gtk_widget_get_allocation(w,&allocation);width=allocation.width;height=allocation.height;
  GtkRequisition natural;gtk_widget_size_request(w,&natural);nw=natural.width;nh=natural.height;
#endif
  const char *tip=gtk_widget_get_tooltip_text(w);
#if GTK_MAJOR_VERSION >= 4
  gboolean key_view=gtk_widget_get_focusable(w);
#else
  gboolean key_view=gtk_widget_get_can_focus(w);
#endif
  printf("{\"x\":%d,\"y\":%d,\"w\":%d,\"h\":%d,\"natural_w\":%d,\"natural_h\":%d,"
         "\"focused\":%s,\"enabled\":%s,\"key_view\":%s,\"default\":%s,\"visible\":%s,\"tooltip\":%s,\"identity\":\"%p\"}",
         x,y,width,height,nw,nh,tf(gtk_widget_has_focus(w)),tf(gtk_widget_get_sensitive(w)),
         tf(key_view),tf(is_default(w)),tf(gtk_widget_get_visible(w)),tf(tip&&strcmp(tip,"Cancel test tooltip")==0),w);
}

static void state(void)
{
  printf("{\"event\":\"state\",\"actions\":%u,\"menu_actions\":%u,\"app_menu\":%s,\"cancel\":",actions,menu_actions,tf(has_menu));
  button_state(cancel);printf(",\"save\":");button_state(save);printf(",\"disabled\":");button_state(disabled);
#if GTK_MAJOR_VERSION >= 4
  const char *text=gtk_editable_get_text(GTK_EDITABLE(entry));
#else
  const char *text=gtk_entry_get_text(GTK_ENTRY(entry));
#endif
  printf(",\"unsaved_preserved\":%s,\"entry_focused\":%s}\n",tf(strcmp(text,"Unsaved text")==0),tf(gtk_widget_has_focus(entry)));fflush(stdout);
}

static void default_button(GtkWidget *w)
{
#if GTK_MAJOR_VERSION >= 4
  gtk_window_set_default_widget(GTK_WINDOW(window),w);
#else
  gtk_widget_set_can_default(w,TRUE);gtk_window_set_default(GTK_WINDOW(window),w);
#endif
}

static gboolean command(GIOChannel *channel,GIOCondition condition,gpointer data)
{
  gchar *line=NULL;gsize len=0;
  if (g_io_channel_read_line(channel,&line,&len,NULL,NULL)!=G_IO_STATUS_NORMAL) return FALSE;
  g_strchomp(line);
  if (!strcmp(line,"state")) state();
  else if (!strcmp(line,"activate")) { gboolean accepted=gtk_widget_activate(cancel);printf("{\"event\":\"activate-reply\",\"accepted\":%s}\n",tf(accepted));fflush(stdout); }
  else if (!strcmp(line,"activate-disabled")) { gboolean accepted=gtk_widget_activate(disabled);printf("{\"event\":\"activate-reply\",\"accepted\":%s}\n",tf(accepted));fflush(stdout); }
  else if (!strcmp(line,"disable-cancel")) gtk_widget_set_sensitive(cancel,FALSE);
  else if (!strcmp(line,"enable-cancel")) gtk_widget_set_sensitive(cancel,TRUE);
#if GTK_MAJOR_VERSION < 4
  else if (!strcmp(line,"ax-disabled-gtk")) {
    AtkObject *object=gtk_widget_get_accessible(disabled);
    gboolean accepted=ATK_IS_ACTION(object)&&atk_action_do_action(ATK_ACTION(object),0);
    printf("{\"event\":\"ax-disabled-gtk\",\"accepted\":%s}\n",tf(accepted));fflush(stdout);
  }
#endif
  else if (!strcmp(line,"promote")) default_button(cancel);
  else if (!strcmp(line,"demote")) default_button(save);
  else if (!strcmp(line,"menu-on")) {
    has_menu=TRUE;
#if GTK_MAJOR_VERSION >= 4
    if (!gtk_widget_get_parent(popup))gtk_widget_set_parent(popup,cancel);
#else
    if(!popup_handler)popup_handler=g_signal_connect(cancel,"popup-menu",G_CALLBACK(keyboard_menu),NULL);
#endif
  }
  else if (!strcmp(line,"menu-off")) {
    has_menu=FALSE;
#if GTK_MAJOR_VERSION >= 4
    gtk_popover_popdown(GTK_POPOVER(popup));
    if (gtk_widget_get_parent(popup))gtk_widget_unparent(popup);
#else
    gtk_menu_popdown(GTK_MENU(popup));
    if(popup_handler){g_signal_handler_disconnect(cancel,popup_handler);popup_handler=0;}
#endif
  }
  else if (!strcmp(line,"tooltip-on")) gtk_widget_set_tooltip_text(cancel,"Cancel test tooltip");
  else if (!strcmp(line,"tooltip-off")) gtk_widget_set_tooltip_text(cancel,NULL);
  else if (!strcmp(line,"hide")) gtk_widget_hide(cancel);
  else if (!strcmp(line,"show")) gtk_widget_show(cancel);
  else if (!strcmp(line,"focus-entry")) gtk_widget_grab_focus(entry);
  else if (!strcmp(line,"focus-cancel")) gtk_widget_grab_focus(cancel);
  else if (!strcmp(line,"constrain")) gtk_widget_set_size_request(cancel,96,34);
  else if (!strcmp(line,"quit")) {
#if GTK_MAJOR_VERSION >= 4
    g_main_loop_quit(loop);
#else
    gtk_main_quit();
#endif
  }
  g_free(line);
  return TRUE;
}

static void add(GtkWidget *box,GtkWidget *child)
{
#if GTK_MAJOR_VERSION >= 4
  gtk_box_append(GTK_BOX(box),child);
#else
  gtk_box_pack_start(GTK_BOX(box),child,FALSE,FALSE,0);
#endif
}

int main(int argc,char **argv)
{
#if GTK_MAJOR_VERSION >= 4
  gtk_init();window=gtk_window_new();
#else
  gtk_init(&argc,&argv);window=gtk_window_new(GTK_WINDOW_TOPLEVEL);
#endif
  char title[80];snprintf(title,sizeof(title),"Cancel Qualification GTK %d",GTK_MAJOR_VERSION);gtk_window_set_title(GTK_WINDOW(window),title);
#if GTK_MAJOR_VERSION >= 3
  GtkWidget *column=gtk_box_new(GTK_ORIENTATION_VERTICAL,12),*row=gtk_box_new(GTK_ORIENTATION_HORIZONTAL,8);
  gtk_widget_set_margin_start(row,8);gtk_widget_set_margin_top(row,8);gtk_widget_set_margin_end(row,8);
#else
  GtkWidget *column=gtk_vbox_new(FALSE,12),*row=gtk_hbox_new(FALSE,8);
  gtk_container_set_border_width(GTK_CONTAINER(column),8);
#endif
#if GTK_MAJOR_VERSION >= 4
  gtk_window_set_child(GTK_WINDOW(window),column);
#else
  gtk_container_add(GTK_CONTAINER(window),column);
#endif
  gtk_window_set_default_size(GTK_WINDOW(window),320,140);
  add(column,row);cancel=gtk_button_new_with_label("Cancel");save=gtk_button_new_with_label("Save");disabled=gtk_button_new_with_label("Disabled");
  gtk_widget_set_sensitive(disabled,FALSE);add(row,cancel);add(row,save);add(row,disabled);
  g_signal_connect(cancel,"clicked",G_CALLBACK(action),NULL);g_signal_connect(save,"clicked",G_CALLBACK(action),NULL);g_signal_connect(disabled,"clicked",G_CALLBACK(action),NULL);
#if GTK_MAJOR_VERSION == 2
  GtkWidget *buttons[]={cancel,save,disabled};
  for (unsigned i=0;i<sizeof(buttons)/sizeof(*buttons);i++) {
    g_signal_connect(buttons[i],"button-press-event",G_CALLBACK(pointer_event),NULL);
    g_signal_connect(buttons[i],"button-release-event",G_CALLBACK(pointer_event),NULL);
  }
#endif
  entry=gtk_entry_new();add(column,entry);gtk_entry_set_activates_default(GTK_ENTRY(entry),TRUE);
#if GTK_MAJOR_VERSION >= 4
  gtk_editable_set_text(GTK_EDITABLE(entry),"Unsaved text");
  GMenu *model=g_menu_new();g_menu_append(model,"Application menu","probe.select");
  popup=gtk_popover_menu_new_from_model(G_MENU_MODEL(model));g_object_ref_sink(popup);
  GSimpleActionGroup *group=g_simple_action_group_new();GSimpleAction *a=g_simple_action_new("select",NULL);
  g_signal_connect(a,"activate",G_CALLBACK(activate_menu),NULL);g_action_map_add_action(G_ACTION_MAP(group),G_ACTION(a));
  gtk_widget_insert_action_group(cancel,"probe",G_ACTION_GROUP(group));
  GtkGesture *gesture=gtk_gesture_click_new();gtk_gesture_single_set_button(GTK_GESTURE_SINGLE(gesture),3);
  g_signal_connect(gesture,"pressed",G_CALLBACK(right_click),popup);gtk_widget_add_controller(cancel,GTK_EVENT_CONTROLLER(gesture));
#else
  gtk_entry_set_text(GTK_ENTRY(entry),"Unsaved text");
  popup=gtk_menu_new();GtkWidget *item=gtk_menu_item_new_with_label("Application menu");gtk_menu_shell_append(GTK_MENU_SHELL(popup),item);gtk_widget_show(item);
  g_signal_connect(item,"activate",G_CALLBACK(item_activate),NULL);g_signal_connect(cancel,"button-press-event",G_CALLBACK(right_click),NULL);
  gtk_widget_add_events(cancel,GDK_BUTTON_PRESS_MASK);
#endif
  default_button(save);
  GIOChannel *input=g_io_channel_unix_new(STDIN_FILENO);g_io_add_watch(input,G_IO_IN|G_IO_HUP,command,NULL);
#if GTK_MAJOR_VERSION >= 4
  loop=g_main_loop_new(NULL,FALSE);gtk_window_present(GTK_WINDOW(window));g_main_loop_run(loop);
#else
  g_signal_connect(window,"destroy",G_CALLBACK(gtk_main_quit),NULL);gtk_widget_show_all(window);gtk_main();
#endif
  return 0;
}
