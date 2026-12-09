/* WayVNC is an owned client of the unlocked desktop. MIT license. */
enum { SCREEN_SHARING_PORT = 5900 };

static void screen_sharing_disconnected(struct wl_listener *listener, void *data)
{
  (void)data;
  struct nextspace_server *server = wl_container_of(listener, server, screen_sharing.disconnect);
  wl_list_remove(&listener->link);
  server->screen_sharing.client = NULL;
}

static void screen_sharing_new_pointer(struct wl_listener *listener, void *data)
{
  struct nextspace_server *server = wl_container_of(listener, server, screen_sharing.new_pointer);
  struct wlr_virtual_pointer_v1_new_pointer_event *event = data;
  if (server->locked || wl_resource_get_client(event->new_pointer->resource) != server->screen_sharing.client ||
      (event->suggested_seat && event->suggested_seat != server->seat)) return;
  struct wlr_input_device *device = &event->new_pointer->pointer.base;
  wlr_cursor_attach_input_device(server->cursor, device);
  if (event->suggested_output)
    wlr_cursor_map_input_to_output(server->cursor, device, event->suggested_output);
}

static void screen_sharing_stop(struct nextspace_server *server)
{
  if (!server->screen_sharing.pid || server->screen_sharing.stopping) return;
  server->screen_sharing.stopping = true;
  kill(server->screen_sharing.pid, SIGTERM);
  if (server->screen_sharing.client) wl_client_destroy(server->screen_sharing.client);
  server->screen_sharing.start_deadline = g_get_monotonic_time() + G_TIME_SPAN_SECOND;
}

static int screen_sharing_poll(void *data)
{
  struct nextspace_server *server = data;
  struct nextspace_screen_sharing *sharing = &server->screen_sharing;
  pid_t result;
  do { result = waitpid(sharing->pid, NULL, WNOHANG); } while (result < 0 && errno == EINTR);
  if (result != 0) {
    if (!sharing->stopping) sharing->error = "WayVNC stopped unexpectedly.";
    sharing->pid = 0;
    sharing->ready = sharing->stopping = false;
    if (sharing->client) wl_client_destroy(sharing->client);
    unlink(sharing->wayvncctl);
    wl_event_source_remove(sharing->poll);
    sharing->poll = NULL;
    return 0;
  }
  if (sharing->stopping) {
    if (g_get_monotonic_time() >= sharing->start_deadline) kill(sharing->pid, SIGKILL);
  } else if (!sharing->ready) {
    struct stat info;
    sharing->ready = sharing->client && stat(sharing->wayvncctl, &info) == 0 && S_ISSOCK(info.st_mode);
    if (!sharing->ready && g_get_monotonic_time() >= sharing->start_deadline) {
      sharing->error = "WayVNC didn’t start.";
      screen_sharing_stop(server);
    }
  }
  wl_event_source_timer_update(sharing->poll, sharing->ready && !sharing->stopping ? 500 : 75);
  return 0;
}

static int screen_sharing_listener(void)
{
  int fd = socket(AF_INET6, SOCK_STREAM | SOCK_NONBLOCK | SOCK_CLOEXEC, 0);
  if (fd < 0) return -1;
  int reuse = 1, ipv6_only = 0;
  struct sockaddr_in6 address = {.sin6_family = AF_INET6, .sin6_port = htons(SCREEN_SHARING_PORT)};
  if (!setsockopt(fd, SOL_SOCKET, SO_REUSEADDR, &reuse, sizeof(reuse)) &&
      !setsockopt(fd, IPPROTO_IPV6, IPV6_V6ONLY, &ipv6_only, sizeof(ipv6_only)) &&
      !bind(fd, (struct sockaddr *)&address, sizeof(address)) && !listen(fd, 8)) return fd;
  close(fd);
  return -1;
}

static void screen_sharing_child(void *data)
{
  pid_t compositor = *(pid_t *)data;
  if (prctl(PR_SET_PDEATHSIG, SIGTERM) < 0 || getppid() != compositor) _exit(126);
  screenshot_record_child_setup(NULL);
}

static const char *screen_sharing_start(struct nextspace_server *server, const char *password)
{
  struct nextspace_screen_sharing *sharing = &server->screen_sharing;
  if (server->locked) return "The desktop is locked.";
  if (sharing->pid) return "Wait for Screen Sharing to stop.";
  if (access("/usr/bin/wayvnc", X_OK)) return "WayVNC is unavailable.";
  size_t length = strlen(password);
  if (length < 8 || length > 64 || strspn(password,
      "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789!$&()*+,-./:;=?@[]^_{|}~") != length)
    return "Use 8–64 letters, numbers or punctuation without spaces.";
  const char *user = g_get_user_name();
  if (strpbrk(user, "\r\n")) return "The login name is unavailable.";

  int listener = screen_sharing_listener();
  if (listener < 0) return "Couldn’t listen on VNC port 5900.";
  int config = memfd_create("nextspace-vnc", MFD_CLOEXEC);
  int sockets[2] = {-1, -1};
  const char *error = "Couldn’t start WayVNC.";
  g_auto(GStrv) env = NULL;
  if (config < 0 || dprintf(config, "enable_auth=true\nusername=%s\npassword=%s\n", user, password) < 0) {
    error = "Couldn’t configure WayVNC.";
    goto done;
  }
  if (socketpair(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0, sockets) < 0) goto done;
  sharing->client = wl_client_create(server->wl_display, sockets[0]);
  if (!sharing->client) {
    close(sockets[0]);
    error = "Couldn’t connect WayVNC to the desktop.";
    goto done;
  }
  sharing->disconnect.notify = screen_sharing_disconnected;
  wl_client_add_destroy_listener(sharing->client, &sharing->disconnect);

  const char *argv[] = {"/usr/bin/wayvnc", "-r", "-R", "-S", sharing->wayvncctl,
                        "-C", "/proc/self/fd/4", "-x", "5", NULL};
  env = g_environ_setenv(g_get_environ(), "WAYLAND_SOCKET", "3", TRUE);
  int from[] = {sockets[1], config, listener}, to[] = {3, 4, 5};
  struct wl_event_loop *loop = wl_display_get_event_loop(server->wl_display);
  sharing->poll = wl_event_loop_add_timer(loop, screen_sharing_poll, server);
  pid_t compositor = getpid();
  if (!sharing->poll || wl_event_source_timer_update(sharing->poll, 75) < 0 ||
      !g_spawn_async_with_pipes_and_fds(NULL, argv, (const char *const *)env,
        G_SPAWN_DO_NOT_REAP_CHILD, screen_sharing_child, &compositor, -1, -1, -1,
        from, to, G_N_ELEMENTS(from), &sharing->pid, NULL, NULL, NULL, NULL)) {
    if (sharing->poll) wl_event_source_remove(sharing->poll);
    sharing->poll = NULL;
    wl_client_destroy(sharing->client);
    goto done;
  }
  sharing->start_deadline = g_get_monotonic_time() + 8 * G_TIME_SPAN_SECOND;
  error = NULL;
done:
  if (sockets[1] >= 0) close(sockets[1]);
  if (config >= 0) close(config);
  close(listener);
  return error;
}

static int screen_sharing_request(int fd, uint32_t mask, void *data)
{
  (void)mask;
  struct nextspace_server *server = data;
  struct nextspace_screen_sharing *sharing = &server->screen_sharing;
  char command[72] = {0};
  struct sockaddr_un peer;
  socklen_t size = sizeof(peer);
  ssize_t length = recvfrom(fd, command, sizeof(command) - 1, MSG_TRUNC, (struct sockaddr *)&peer, &size);
  if (length <= 0 || (size_t)length >= sizeof(command) || strlen(command) != (size_t)length) return 0;
  const char *error = NULL;
  if (!strncmp(command, "start ", 6)) {
    error = screen_sharing_start(server, command + 6);
    sharing->error = error;
  } else if (!strcmp(command, "stop")) {
    sharing->error = NULL;
    screen_sharing_stop(server);
  } else if (strcmp(command, "status")) return 0;
  explicit_bzero(command, sizeof(command));

  const char *state = sharing->stopping ? "stopping" : sharing->ready ? "on" :
    sharing->pid ? "starting" : access("/usr/bin/wayvnc", X_OK) ? "unavailable" : "off";
  char reply[192];
  snprintf(reply, sizeof(reply), "%s\n%s", state, error ? error : sharing->error ?: "");
  if (size > offsetof(struct sockaddr_un, sun_path))
    sendto(fd, reply, strlen(reply), MSG_NOSIGNAL, (struct sockaddr *)&peer, size);
  return 0;
}

static void screen_sharing_init(struct nextspace_server *server, const char *display)
{
  struct nextspace_screen_sharing *sharing = &server->screen_sharing;
  if (g_strcmp0(getenv("XDG_SESSION_CLASS"), "user") != 0) return;
  const char *runtime = getenv("XDG_RUNTIME_DIR");
  if (!runtime || *runtime != '/') return;
  struct stat info;
  if (stat(runtime, &info) || !S_ISDIR(info.st_mode) || info.st_uid != getuid() ||
      (info.st_mode & 077)) return;
  struct sockaddr_un address = {.sun_family = AF_UNIX};
  if (snprintf(address.sun_path, sizeof(address.sun_path), "%s/%s-sharing", runtime, display)
      >= (int)sizeof(address.sun_path) ||
      snprintf(sharing->wayvncctl, sizeof(sharing->wayvncctl), "%s/%s-vnc", runtime, display)
      >= (int)sizeof(sharing->wayvncctl)) return;
  int fd = socket(AF_UNIX, SOCK_DGRAM | SOCK_NONBLOCK | SOCK_CLOEXEC, 0);
  if (fd < 0) return;
  /* Holding the Wayland display name excludes another compositor for these paths. */
  if (lstat(address.sun_path, &info) == 0 && S_ISSOCK(info.st_mode)) unlink(address.sun_path);
  if (lstat(sharing->wayvncctl, &info) == 0 && S_ISSOCK(info.st_mode)) unlink(sharing->wayvncctl);
  if (bind(fd, (struct sockaddr *)&address, sizeof(address)) < 0) {
    close(fd);
    return;
  }
  struct wl_event_loop *loop = wl_display_get_event_loop(server->wl_display);
  if (chmod(address.sun_path, 0600) == 0)
    sharing->control = wl_event_loop_add_fd(loop, fd, WL_EVENT_READABLE, screen_sharing_request, server);
  if (sharing->control)
    sharing->pointer_manager = wlr_virtual_pointer_manager_v1_create(server->wl_display);
  if (!sharing->pointer_manager) {
    if (sharing->control) wl_event_source_remove(sharing->control);
    sharing->control = NULL;
    unlink(address.sun_path);
    close(fd);
    return;
  }
  sharing->new_pointer.notify = screen_sharing_new_pointer;
  wl_signal_add(&sharing->pointer_manager->events.new_virtual_pointer, &sharing->new_pointer);
  strcpy(sharing->path, address.sun_path);
  sharing->fd = fd;
}

static void screen_sharing_finish(struct nextspace_server *server)
{
  struct nextspace_screen_sharing *sharing = &server->screen_sharing;
  if (sharing->pid) {
    kill(sharing->pid, SIGKILL);
    while (waitpid(sharing->pid, NULL, 0) < 0 && errno == EINTR) {}
    if (sharing->client) wl_client_destroy(sharing->client);
    unlink(sharing->wayvncctl);
  }
  if (sharing->poll) wl_event_source_remove(sharing->poll);
  if (sharing->control) {
    wl_event_source_remove(sharing->control);
    close(sharing->fd);
    unlink(sharing->path);
  }
  if (sharing->pointer_manager) wl_list_remove(&sharing->new_pointer.link);
}
