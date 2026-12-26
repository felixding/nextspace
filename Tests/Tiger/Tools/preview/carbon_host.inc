/* Services used by the translated composited Carbon push-button test. */
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>

enum { eax = 0, esp = 16 };
enum { view = 0x100, view_ref = 0x300, action_upp = 0x400, point = 0x500,
       hit_part = 0x510, window_ref = 0x600, event_ref = 0x700, handler_ref = 0x800,
       event_target = 0x900, stack = 0x3000 };
enum { control_class = 0x636e746c, control_hit = 1, control_track = 51,
       control_part = 0x63707274, direct_object = 0x2d2d2d2d, control_ref_type = 0x6374726c };
enum { mouse_up = 2, mouse_dragged = 5, event_unhandled = -9874 };

static struct {
    U4 kind;
    struct { U4 name, type, size; U1 bytes[8]; } parameters[5];
} event;
static unsigned highlighted;
static int mouse_down;

static int event_parameter(U4 name, U4 type, U4 size, U1 *bytes, int store)
{
    if (!event.kind || !name || size > sizeof(event.parameters[0].bytes))
        return 0;
    for (size_t i = 0; i < sizeof(event.parameters) / sizeof(*event.parameters); ++i) {
        if (store && (!event.parameters[i].name || event.parameters[i].name == name)) {
            event.parameters[i].name = name;
            event.parameters[i].type = type;
            event.parameters[i].size = size;
            memcpy(event.parameters[i].bytes, bytes, size);
            return 1;
        }
        if (event.parameters[i].name == name && event.parameters[i].type == type && event.parameters[i].size == size) {
            memcpy(bytes, event.parameters[i].bytes, size);
            return 1;
        }
    }
    return 0;
}

static int pack_point(float x, float y, U4 *packed)
{
    if (!(x >= INT16_MIN && x <= INT16_MAX && y >= INT16_MIN && y <= INT16_MAX))
        return 0;
    *packed = (U4)(U2)(S2)x << 16 | (U2)(S2)y;
    return 1;
}

static U4 send_to_handler(U4 handler, U4 frame, U4 first, U4 second, U4 third)
{
    w4(mem + frame, 0);
    w4(mem + frame + 4, first);
    w4(mem + frame + 8, second);
    w4(mem + frame + 12, third);
    w4(regs + esp, frame);
    dispatch(handler);
    if (r4(regs + esp) != frame + 4) {
        fputs("Unbalanced HIToolbox event handler\n", stderr);
        exit(1);
    }
    return r4(regs + eax);
}

static int carbon_service(U4 address)
{
    U4 sp = r4(regs + esp);
    U1 *args = mem + sp + 4;
    U4 first = r4(args), second = r4(args + 4), result = 0;
    switch (address) {
    case QUICKDRAW_PORT:
    case ACTION_PART:
    case CLICK_WITHOUT_WINDOW:
    case OVERRIDDEN_HANDLER:
    case MODIFIERS:
    case COALESCING_PUSH:
    case COALESCING_POP:
    case POOL_PUSH:
    case POOL_POP:
    case GLYPH_NORMALIZE:
    case GLYPH_RESTORE:
    case ANIMATION_TIMEOUT:
    case SET_PORT:
        // The fixture has no QuickDraw port, custom handler, or repeat action.
        break;
    case FIND_VIEW:
        result = first == view_ref ? view : 0;
        break;
    case VIEW_WINDOW:
        result = first == view ? window_ref : 0;
        break;
    case CONVERT_POINT:
        // The fixture view starts at the window origin.
        if (first != view || r4(args + 8))
            return 0;
        break;
    case WINDOW_VISIBLE:
        result = first == window_ref;
        break;
    case CAPTURE_WINDOW:
        result = 1;
        break;
    case GET_PORT:
        w4(mem + first, 0);
        break;
    case DEFAULT_BUTTON:
        if (first != window_ref)
            return 0;
        w4(mem + second, 0);
        break;
    case AUTO_TOGGLE:
    case SCROLL_TO_POINT:
        result = event_unhandled;
        break;
    case EVENT_TIME: {
        struct timespec time;
        if (clock_gettime(CLOCK_MONOTONIC, &time) < 0)
            return 0;
        push_real(time.tv_sec + time.tv_nsec * 1e-9);
        break;
    }
    case BUTTON_STATE:
        result = mouse_down;
        break;
    case POINTER_TRACK: {
        char line[128], kind, tail;
        float x, y;
        U4 location;
        if (first != window_ref || second != 2 || fp8(r8(args + 8)) != -1 ||
            !fgets(line, sizeof(line), stdin) || sscanf(line, " %c %f %f %c", &kind, &x, &y, &tail) != 3 ||
            (kind != 'd' && kind != 'u') || !pack_point(x, y, &location))
            return 0;
        mouse_down = kind == 'd';
        w4(mem + r4(args + 16), location);
        w4(mem + r4(args + 20), 0);
        w2(mem + r4(args + 24), mouse_down ? mouse_dragged : mouse_up);
        break;
    }
    case EVENT_TARGET:
        result = first == view ? event_target : 0;
        break;
    case EVENT_INSTALL:
        if (first != event_target || r4(args + 8) != 1)
            return 0;
        w4(mem + r4(args + 20), handler_ref);
        break;
    case EVENT_REMOVE:
        if (first != handler_ref)
            return 0;
        break;
    case EVENT_CREATE:
        if (event.kind || second != control_class || (r4(args + 8) != control_track && r4(args + 8) != control_hit))
            return 0;
        event.kind = r4(args + 8);
        w4(mem + r4(args + 24), event_ref);
        break;
    case EVENT_RELEASE:
        if (first != event_ref || !event.kind)
            return 0;
        memset(&event, 0, sizeof(event));
        break;
    case EVENT_SET:
    case EVENT_GET: {
        int store = address == EVENT_SET;
        U4 size = r4(args + (store ? 12 : 16)), bytes = r4(args + (store ? 16 : 24));
        if (first != event_ref || !event_parameter(second, r4(args + 8), size, mem + bytes, store))
            return 0;
        break;
    }
    case EVENT_SEND:
    case EVENT_SEND_WITH_OPTIONS:
        if (first != event_ref || second != event_target)
            return 0;
        U4 sender;
        if (!event_parameter(direct_object, control_ref_type, sizeof(sender), (U1 *)&sender, 0) || sender != view_ref)
            return 0;
        if (event.kind == control_track)
            result = send_to_handler(TRACK_BUTTON, sp - 32, handler_ref, event_ref, view);
        else if (event.kind == control_hit) {
            U2 part;
            if (!event_parameter(control_part, control_part, sizeof(part), (U1 *)&part, 0))
                return 0;
            printf("action %u\n", part);
        } else {
            return 0;
        }
        break;
    case EVENT_NEXT: {
        if (first != handler_ref || second != event_ref || event.kind != control_track)
            return 0;
        U4 track_self = r4(mem + r4(mem + view) + 0x88);
        result = send_to_handler(track_self, sp - 32, view, event_ref, hit_part);
        if (!result && !event_parameter(control_part, control_part, 2, mem + hit_part, 1))
            return 0;
        break;
    }
    case HIGHLIGHT:
        if (first != view_ref)
            return 0;
        highlighted = r2(args + 4);
        printf("highlight %u\n", highlighted);
        break;
    case REDRAW:
        if (r4(args) != view_ref)
            return 0;
        printf("redraw %u\n", highlighted);
        break;
    case WAIT: {
        double delay = fp8(r8(args));
        if (!(delay >= 0 && delay < 1))
            return 0;
        printf("wait %.9g\n", delay);
        struct timespec remaining = {0, (long)(delay * 1e9)};
        while (nanosleep(&remaining, &remaining) < 0) {
            if (errno != EINTR)
                return 0;
        }
        break;
    }
    case ACTION:
        if (r4(args) != view_ref || r4(args + 8) != action_upp)
            return 0;
        printf("action %u\n", (unsigned)r2(args + 4));
        break;
    default:
        return 0;
    }
    w4(regs + eax, result);
    w4(regs + esp, sp + 4);
    return 1;
}

static U4 call_control(U4 entry, U4 first, U4 second, U4 third, U4 fourth)
{
    memset(regs, 0, sizeof(regs));
    w4(mem + stack, 0);
    w4(mem + stack + 4, first);
    w4(mem + stack + 8, second);
    w4(mem + stack + 12, third);
    w4(mem + stack + 16, fourth);
    w4(regs + esp, stack);
    U4 missing = invoke(entry);
    if (missing || r4(regs + esp) != stack + 4) {
        fprintf(stderr, "HIToolbox stopped at %#x or returned with an unbalanced stack\n", missing);
        exit(1);
    }
    return r4(regs + eax);
}

static U4 part_at(float x, float y)
{
    w4(mem + point, bits4(x));
    w4(mem + point + 4, bits4(y));
    return call_control(BUTTON_PART, view, point, 0, 0);
}

int main(int argc, char **argv)
{
    int tracking = argc == 6 && !strcmp(argv[1], "--track");
    if (!tracking && argc != 7) {
        fputs("Expected width height press-x press-y release-x release-y or --track width height press-x press-y\n", stderr);
        return 2;
    }
    float values[6];
    for (int i = 0; i < (tracking ? 4 : 6); ++i) {
        char tail;
        if (sscanf(argv[i + 1 + tracking], " %f %c", &values[i], &tail) != 1 || !isfinite(values[i]))
            return 2;
    }
    if (values[0] <= 0 || values[1] <= 0)
        return 2;

    if (!map_control_image(0, 0x4000)) {
        perror("HIToolbox address space");
        return 1;
    }
    service = carbon_service;
    w4(mem + view, BUTTON_VTABLE);
    w4(mem + view + 0x14, view_ref);
    w4(mem + view + 0x40, bits4(values[0]));
    w4(mem + view + 0x44, bits4(values[1]));
    w4(mem + view + 0x50, action_upp);
    w2(mem + view + 0xc8, 1);
    w2(mem + view + 0xca, 1);
    w2(mem + view + 0xcc, 1);
    w2(mem + view + 0xd2, 1);

    if (tracking) {
        U4 location;
        if (!pack_point(values[2], values[3], &location))
            return 2;
        setvbuf(stdout, NULL, _IOLBF, 0);
        mouse_down = 1;
        U4 part = call_control(TRACK_CONTROL, view_ref, location, 0, 0);
        printf("done %u\n", (unsigned)part);
        return 0;
    }

    U4 down = part_at(values[2], values[3]);
    U4 up = part_at(values[4], values[5]);
    printf("part %u %u\n", down, up);
    if (down && down == up) {
        U4 status = call_control(SIMULATE_HIT, view, up, 0, hit_part);
        printf("done %u %u\n", status, (unsigned)r2(mem + hit_part));
        return status != 0;
    }
    return 0;
}
