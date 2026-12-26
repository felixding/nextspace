/* The same ordinary stock widget fixture for GTK 2, GTK 3 and GTK 4. */
#include <gtk/gtk.h>
#include <stdio.h>
static unsigned actions;
static GtkWidget *count;
static void clicked(GtkButton *button,gpointer data)
{
  char buffer[40];snprintf(buffer,sizeof(buffer),"Actions: %u",++actions);
  gtk_label_set_text(GTK_LABEL(count),buffer);
  printf("%s %u\n",gtk_button_get_label(button),actions);fflush(stdout);
}
static void add(GtkWidget *box,GtkWidget *widget)
{
#if GTK_MAJOR_VERSION >= 4
  gtk_box_append(GTK_BOX(box),widget);
#else
  gtk_box_pack_start(GTK_BOX(box),widget,FALSE,FALSE,0);
#endif
}
#if GTK_MAJOR_VERSION >= 4
static gboolean close_window(GtkWindow *window,gpointer loop)
{
  g_main_loop_quit(loop);return FALSE;
}
#endif
int main(int argc,char **argv)
{
#if GTK_MAJOR_VERSION >= 4
  gtk_init();GtkWidget *window=gtk_window_new();
#else
  gtk_init(&argc,&argv);GtkWidget *window=gtk_window_new(GTK_WINDOW_TOPLEVEL);
#endif
  char title[32];snprintf(title,sizeof(title),"Tiger GTK %d Buttons",GTK_MAJOR_VERSION);
  gtk_window_set_title(GTK_WINDOW(window),title);
#if GTK_MAJOR_VERSION >= 3
  GtkWidget *column=gtk_box_new(GTK_ORIENTATION_VERTICAL,8),*row=gtk_box_new(GTK_ORIENTATION_HORIZONTAL,8);
#else
  GtkWidget *column=gtk_vbox_new(FALSE,8),*row=gtk_hbox_new(FALSE,8);
#endif
#if GTK_MAJOR_VERSION >= 4
  gtk_window_set_child(GTK_WINDOW(window),column);
#else
  gtk_container_add(GTK_CONTAINER(window),column);
#endif
  add(column,row);
  GtkWidget *cancel=gtk_button_new_with_label("Cancel"),*save=gtk_button_new_with_label("Save");
  GtkWidget *disabled=gtk_button_new_with_label("Disabled");gtk_widget_set_sensitive(disabled,FALSE);
  add(row,cancel);add(row,save);add(row,disabled);
  g_signal_connect(cancel,"clicked",G_CALLBACK(clicked),NULL);g_signal_connect(save,"clicked",G_CALLBACK(clicked),NULL);
  GtkWidget *check=gtk_check_button_new_with_label("Other control");add(column,check);
  GtkWidget *entry=gtk_entry_new();
  gtk_entry_set_activates_default(GTK_ENTRY(entry),TRUE);
#if GTK_MAJOR_VERSION >= 4
  gtk_editable_set_text(GTK_EDITABLE(entry),"Unsaved text");
  gtk_window_set_default_widget(GTK_WINDOW(window),save);
#else
  gtk_entry_set_text(GTK_ENTRY(entry),"Unsaved text");gtk_widget_set_can_default(save,TRUE);
  gtk_window_set_default(GTK_WINDOW(window),save);
#endif
  add(column,entry);count=gtk_label_new("Actions: 0");add(column,count);
#if GTK_MAJOR_VERSION >= 4
  GMainLoop *loop=g_main_loop_new(NULL,FALSE);g_signal_connect(window,"close-request",G_CALLBACK(close_window),loop);
  gtk_window_present(GTK_WINDOW(window));g_main_loop_run(loop);g_main_loop_unref(loop);
#else
  g_signal_connect(window,"destroy",G_CALLBACK(gtk_main_quit),NULL);gtk_widget_show_all(window);gtk_main();
#endif
  return 0;
}
