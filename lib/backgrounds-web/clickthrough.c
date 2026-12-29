/* Let pointer events fall through the WebGL background layer.
 *
 * Wayland layer-shell has no input-region API in gtk-layer-shell, so this
 * helper clears the input region of every GdkWindow under a GTK widget tree
 * (the layer toplevel and, when WebKit creates them, its child surfaces).
 * Built by build.sh; loaded from host.py through ctypes.
 */
#include <gtk/gtk.h>
#include <gdk/gdkwayland.h>
#include <wayland-client.h>

struct awm_registry {
  struct wl_compositor *compositor;
};

static void awm_global(void *data, struct wl_registry *registry, uint32_t name,
                       const char *interface, uint32_t version) {
  struct awm_registry *found = data;
  if (!found->compositor && strcmp(interface, wl_compositor_interface.name) == 0) {
    uint32_t v = version < 4 ? version : 4;
    found->compositor = wl_registry_bind(registry, name, &wl_compositor_interface, v);
  }
}

static void awm_global_remove(void *data, struct wl_registry *registry, uint32_t name) {
  (void)data;
  (void)registry;
  (void)name;
}

static const struct wl_registry_listener awm_listener = { awm_global, awm_global_remove };

struct awm_clear {
  struct wl_compositor *compositor;
  struct wl_region *empty;
  int cleared;
  int error;
};

static void awm_clear_window(GtkWidget *widget, gpointer data) {
  struct awm_clear *ctx = data;
  GdkWindow *window = gtk_widget_get_window(widget);
  if (window && GDK_IS_WAYLAND_WINDOW(window)) {
    struct wl_surface *surface = gdk_wayland_window_get_wl_surface(window);
    if (surface) {
      wl_surface_set_input_region(surface, ctx->empty);
      wl_surface_commit(surface);
      ctx->cleared++;
    }
  }
  if (GTK_IS_CONTAINER(widget)) {
    gtk_container_forall(GTK_CONTAINER(widget), awm_clear_window, data);
  }
}

/* Returns 0 when at least one Wayland surface was cleared, negative otherwise. */
int awm_clickthrough(GtkWidget *widget) {
  if (!widget || !GTK_IS_WIDGET(widget)) return -1;
  GdkWindow *root = gtk_widget_get_window(widget);
  if (!root) return -2;
  GdkDisplay *display = gdk_window_get_display(root);
  if (!GDK_IS_WAYLAND_DISPLAY(display)) return -3;
  struct wl_display *wl = gdk_wayland_display_get_wl_display(display);
  if (!wl) return -4;

  struct awm_registry found = { 0 };
  struct wl_registry *registry = wl_display_get_registry(wl);
  if (!registry) return -5;
  wl_registry_add_listener(registry, &awm_listener, &found);
  wl_display_roundtrip(wl);
  if (!found.compositor) {
    wl_registry_destroy(registry);
    return -6;
  }

  struct awm_clear ctx = { found.compositor, NULL, 0, 0 };
  ctx.empty = wl_compositor_create_region(found.compositor);
  if (!ctx.empty) {
    wl_registry_destroy(registry);
    return -7;
  }
  awm_clear_window(widget, &ctx);

  wl_region_destroy(ctx.empty);
  wl_compositor_destroy(found.compositor);
  wl_registry_destroy(registry);
  wl_display_flush(wl);
  return ctx.cleared > 0 ? 0 : -8;
}
