/* awm-dpms: turn every output of the running compositor off or on through
 * zwlr_output_power_manager_v1 (wlroots output power management).
 *
 * Usage: awm-dpms off|on
 * Exit 0 when the compositor accepted the mode, 1 on failure, 2 on bad usage.
 */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <wayland-client.h>

#include "output-power.h"

struct screen {
    struct wl_output *output;
    struct zwlr_output_power_v1 *power;
    struct wl_list link;
};

static struct zwlr_output_power_manager_v1 *manager;
static struct wl_list screens;
static int failed;
static int answered;

static void power_mode(void *data, struct zwlr_output_power_v1 *power, uint32_t mode) {
    (void)data;
    (void)power;
    (void)mode;
    answered = 1;
}

static void power_failed(void *data, struct zwlr_output_power_v1 *power) {
    (void)data;
    (void)power;
    failed = 1;
}

static const struct zwlr_output_power_v1_listener power_listener = {
    .mode = power_mode,
    .failed = power_failed,
};

static void registry_global(void *data, struct wl_registry *registry, uint32_t name,
                            const char *interface, uint32_t version) {
    (void)data;
    (void)version;
    if (strcmp(interface, zwlr_output_power_manager_v1_interface.name) == 0) {
        if (!manager)
            manager = wl_registry_bind(registry, name, &zwlr_output_power_manager_v1_interface, 1);
    } else if (strcmp(interface, wl_output_interface.name) == 0) {
        struct screen *s = calloc(1, sizeof(*s));
        if (!s)
            return;
        s->output = wl_registry_bind(registry, name, &wl_output_interface, 1);
        wl_list_insert(screens.prev, &s->link);
    }
}

static void registry_global_remove(void *data, struct wl_registry *registry, uint32_t name) {
    (void)data;
    (void)registry;
    (void)name;
}

static const struct wl_registry_listener registry_listener = {
    .global = registry_global,
    .global_remove = registry_global_remove,
};

int main(int argc, char **argv) {
    if (argc != 2 || (strcmp(argv[1], "off") != 0 && strcmp(argv[1], "on") != 0)) {
        fprintf(stderr, "usage: awm-dpms off|on\n");
        return 2;
    }
    uint32_t mode = strcmp(argv[1], "off") == 0 ? ZWLR_OUTPUT_POWER_V1_MODE_OFF
                                                 : ZWLR_OUTPUT_POWER_V1_MODE_ON;
    struct wl_display *display = wl_display_connect(NULL);
    if (!display) {
        fprintf(stderr, "awm-dpms: cannot connect to Wayland\n");
        return 1;
    }
    wl_list_init(&screens);
    struct wl_registry *registry = wl_display_get_registry(display);
    wl_registry_add_listener(registry, &registry_listener, NULL);
    if (wl_display_roundtrip(display) < 0) {
        fprintf(stderr, "awm-dpms: Wayland roundtrip failed\n");
        return 1;
    }
    if (!manager) {
        fprintf(stderr, "awm-dpms: the compositor does not offer output power management\n");
        return 1;
    }
    int count = 0;
    struct screen *s;
    wl_list_for_each(s, &screens, link) {
        s->power = zwlr_output_power_manager_v1_get_output_power(manager, s->output);
        zwlr_output_power_v1_add_listener(s->power, &power_listener, NULL);
        count++;
    }
    if (count == 0) {
        fprintf(stderr, "awm-dpms: no display found\n");
        return 1;
    }
    wl_list_for_each(s, &screens, link) {
        zwlr_output_power_v1_set_mode(s->power, mode);
    }
    for (int i = 0; i < 4 && !failed && !answered; i++) {
        if (wl_display_roundtrip(display) < 0)
            break;
    }
    struct screen *next;
    wl_list_for_each_safe(s, next, &screens, link) {
        if (s->power)
            zwlr_output_power_v1_destroy(s->power);
        if (s->output)
            wl_output_destroy(s->output);
        wl_list_remove(&s->link);
        free(s);
    }
    zwlr_output_power_manager_v1_destroy(manager);
    wl_registry_destroy(registry);
    wl_display_disconnect(display);
    if (failed) {
        fprintf(stderr, "awm-dpms: the compositor refused to change the display power\n");
        return 1;
    }
    return 0;
}
