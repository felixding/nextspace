/* Fixture services for the native translation. The guest uses 32-bit addresses. */
#include <errno.h>
#include <limits.h>
#include <poll.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>

enum { EAX = 0, EDX = 8, ESP = 16 };
enum {
    controls = 0x10000, button = controls, cell = controls + 0x100,
    window = controls + 0x200, event = controls + 0x300,
    application = controls + 0x400, owner = controls + 0x500,
    action = controls + 0x600, typed_key = controls + 0x700, binding = controls + 0xe00,
    key_equivalent = controls + 0x800, date = controls + 0x900,
    mode = controls + 0xa00, cell_class = controls + 0xb00, mouse_tracker = controls + 0xc00,
    focus_window = controls + 0x1000, focus_window_info = controls + 0x1100,
    focus_set = controls + 0x1200, focus_views = controls + 0x2000,
    tab_items = controls + 0xa000, stack_top = controls + 0xf000
};
enum { left_down = 1, left_up = 2, left_dragged = 6, key_down = 10 };
enum { momentary_light_button = 0, switch_button = 3 };
enum { slider_tick_count = cell + 0x30, slider_alt_increment = cell + 0x34,
       slider_value = cell + 0x3c, slider_maximum = cell + 0x44, slider_minimum = cell + 0x4c,
       slider_track_rect = cell + 0x54, slider_flags = cell + 0x64 };
enum { slider_axis_vertical = 1, slider_axis_cached = 2 };

static struct {
    U4 type, modifiers, key, equivalent, equivalent_modifiers;
    float x, y, width, height;
    int enabled, focused, paused, flush_button, semantic_click;
    int button_type, report_state;
    int slider, slider_action, slider_orientation, tabs;
    double deadline;
    int trace;
} input = {.equivalent = '\r'};

enum { max_focus_views = 128, focus_stride = 0x100 };
static struct {
    unsigned count, selected, full_tabbing;
    U1 visited[max_focus_views + 1];
    struct { unsigned next, previous, accepts, hidden, needs_panel; } views[max_focus_views + 1];
} focus;

static void map_data(U4 address, size_t size)
{
    if (!map_region(address, size)) {
        perror("AppKit data mapping");
        exit(1);
    }
}

static void load_data(void)
{
    if (!map_control_image(controls, 0x10000)) {
        perror("AppKit address space");
        exit(1);
    }
    map_data(NSAPP, 4);
    map_data(TRACKING_MODE, 4);
    map_data(FOCUS_ALLOCATOR, 4); // The host owns the storage for the key-view set.
    w4(mem + NSAPP, application);
    w4(mem + TRACKING_MODE, mode);
    w1(mem + PUSH_IMAGE_CACHED, 1); // The front end owns the button surface.
    w4(mem + HEART_BEAT_VALUE, bits4(-1.0f));
}

static const char *guest_name(U4 value)
{
    for (size_t i = 0; i < sizeof(guest_names) / sizeof(*guest_names); ++i)
        if (guest_names[i].address == value)
            return guest_names[i].name;
    return "";
}

static U4 character(U4 string)
{
    if (string == typed_key)
        return input.key;
    if (string == key_equivalent)
        return input.equivalent;
    for (size_t i = 0; i < sizeof(strings) / sizeof(*strings); ++i)
        if (strings[i].address == string)
            return strings[i].value;
    return 0;
}

static double now(void)
{
    struct timespec time;
    clock_gettime(CLOCK_MONOTONIC, &time);
    return time.tv_sec + time.tv_nsec * 1e-9;
}

static void redraw(void)
{
    if (input.slider)
        printf("value %.17g %d %d\n", fp8(r8(mem + slider_value)),
               (r1(mem + slider_flags) & 8) != 0, input.focused);
    else if (input.button_type == switch_button && input.report_state == 2)
        printf("draw %d %d %d\n", (r1(mem + cell + 8) & 2) != 0,
               (r1(mem + cell + 11) & 32) != 0,
               (r1(mem + cell + 0x0e) & 0x18) == 0x18 ? -1 : (r1(mem + cell + 8) & 1));
    else
        printf("draw %d %d\n", (r1(mem + cell + 8) & 2) != 0, (r1(mem + cell + 11) & 32) != 0);
}

static int next_mouse_event(U4 mask)
{
    char line[128], kind;
    for (;;) {
        if (!fgets(line, sizeof(line), stdin)) {
            /* An application may destroy its control from an action callback.
             * The private worker has no remaining owner once the pipe closes. */
            if (input.slider && feof(stdin))
                _Exit(0);
            break;
        }
        float x, y;
        char tail;
        unsigned flags;
        const int fields = sscanf(line, " %c %f %f %u %c", &kind, &x, &y, &flags, &tail);
        if (!(input.slider && fields == 4) &&
            sscanf(line, " %c %f %f %c", &kind, &x, &y, &tail) != 3)
            break;
        if (!isfinite(x) || !isfinite(y) || (kind != 'd' && kind != 'u'))
            break;
        U4 type = kind == 'd' ? left_dragged : left_up;
        if (!(mask & (1u << type))) {
            if (type == left_up)
                break;
            continue;
        }
        input.x = x;
        input.y = y;
        input.type = type;
        if (fields == 4) {
            input.modifiers = flags;
            w4(mem + event + 0x10, flags);
        }
        return 1;
    }
    fputs("AppKit tracking needs a matching drag or release event\n", stderr);
    return 0;
}

static void wait_for_input(void)
{
    const double seconds = fmax(0.0, input.deadline - now());
    printf("wait %.6f\n", seconds);
    struct pollfd pending = {STDIN_FILENO, POLLIN, 0};
    const int timeout = (int)ceil(seconds * 1000.0);
    if (poll(&pending, 1, timeout) > 0 && !(pending.revents & POLLIN))
        poll(NULL, 0, timeout);
}

static int result(U4 sp, U4 value)
{
    w4(regs + EAX, value);
    w4(regs + ESP, sp + 4);
    return 1;
}

#include "text_host.inc"

static U4 focus_address(unsigned index)
{
    return index ? focus_views + (index - 1) * focus_stride : 0;
}

static unsigned focus_index(U4 address)
{
    const unsigned index = (address - focus_views) / focus_stride + 1;
    return index <= focus.count && address == focus_address(index) ? index : 0;
}

static U4 tab_item(unsigned index)
{
    return index > 0 && index <= 4096 ? tab_items + index : 0;
}

static int message(U4 sp, int super)
{
    U1 *args = mem + sp + 4;
    U4 receiver = r4(args);
    if (super)
        receiver = r4(mem + receiver);
    const char *selector = guest_name(r4(args + 4));
    U4 a = r4(args + 8), b = r4(args + 12);
    if (input.trace)
        fprintf(stderr, "%s%s\n", super ? "super " : "", selector);
    if (text_action)
        return text_message(sp, receiver, selector, 0);

    U4 method = 0;
    if (!strcmp(selector, "trackMouse:inRect:ofView:untilMouseUp:"))
        method = super ? TRACK_CELL : (input.slider ? TRACK_SLIDER : TRACK_BUTTON);
    else if (!strcmp(selector, "performClick:"))
        method = receiver == cell ? BUTTON_CLICK : CONTROL_CLICK;
    else if (!strcmp(selector, "_matchesKeyEquivalent:modifierMask:"))
        method = KEY_MATCH;
    else if (!strcmp(selector, "highlight:withFrame:inView:"))
        method = HIGHLIGHT_BUTTON;
    else if (!strcmp(selector, "setShowsFirstResponder:"))
        method = FIRST_RESPONDER;
    else if (!strcmp(selector, "_finishHitTracking:"))
        method = FINISH_TRACKING;
    else if (!strcmp(selector, "_sendActionFrom:"))
        method = SEND_ACTION;
    else if (input.slider && !strcmp(selector, "updateCellInside:"))
        method = UPDATE_CELL_INSIDE;
    else if (!strcmp(selector, "setNextState"))
        method = SET_NEXT_STATE;
    else if (!strcmp(selector, "nextState"))
        method = super || input.slider ? CELL_NEXT_STATE : BUTTON_NEXT_STATE;
    else if (!strcmp(selector, "state"))
        method = CELL_STATE;
    else if (!strcmp(selector, "setState:"))
        method = CELL_SET_STATE;
    else if (!strcmp(selector, "_setMouseDownFlags:"))
        method = MOUSE_DOWN_FLAGS;
    else if (!strcmp(selector, "prefersTrackingUntilMouseUp"))
        method = input.slider ? SLIDER_PREFERS_UNTIL_UP : PREFERS_UNTIL_UP;
    else if (!strcmp(selector, "startTrackingAt:inView:"))
        method = input.slider ? SLIDER_START : START_TRACKING;
    else if (!strcmp(selector, "continueTracking:at:inView:"))
        method = input.slider ? SLIDER_CONTINUE : CONTINUE_TRACKING;
    else if (!strcmp(selector, "stopTracking:at:inView:mouseIsUp:"))
        method = input.slider ? SLIDER_STOP : STOP_TRACKING;
    else if (!strcmp(selector, "nextValidKeyView"))
        method = FOCUS_NEXT_VALID;
    else if (!strcmp(selector, "previousValidKeyView"))
        method = FOCUS_PREVIOUS_VALID;
    else if (!strcmp(selector, "canBecomeKeyView"))
        method = FOCUS_ELIGIBLE;
    else if (input.tabs) {
        static const struct { const char *name; U4 method; } tab_methods[] = {
            {"trackWithEvent:inView:withDelegate:", MOUSE_TRACKER_TRACK},
            {"startTrackingWithEvent:inView:withDelegate:", MOUSE_TRACKER_START},
            {"continueTrackingWithEvent:", MOUSE_TRACKER_CONTINUE},
            {"stopTrackingWithEvent:", MOUSE_TRACKER_STOP},
            {"_setDelegate:", MOUSE_TRACKER_DELEGATE}, {"_releaseEvents", MOUSE_TRACKER_CLEAR},
            {"nextEventForWindow:", MOUSE_TRACKER_EVENT}, {"_getLocalPoint:", MOUSE_TRACKER_LOCATION},
            {"_constrainPoint:withEvent:", MOUSE_TRACKER_CONSTRAIN},
            {"initialPoint", MOUSE_TRACKER_INITIAL}, {"currentPoint", MOUSE_TRACKER_CURRENT},
            {"mouseTracker:shouldStartTrackingWithEvent:", TAB_BEGIN},
            {"mouseTracker:shouldContinueTrackingWithEvent:", TAB_MOVE},
            {"mouseTracker:didStopTrackingWithEvent:", TAB_END},
            {"_setPressedTabViewItem:", TAB_PRESSED_ITEM},
        };
        if (!super && receiver == mouse_tracker && !strcmp(selector, "init"))
            method = MOUSE_TRACKER_INIT;
        for (size_t i = 0; i < sizeof(tab_methods) / sizeof(*tab_methods); ++i)
            if (!strcmp(selector, tab_methods[i].name)) {
                method = tab_methods[i].method;
                break;
            }
    } else if (input.slider) {
        if (!strcmp(selector, "_moveInDirection:"))
            method = receiver == cell ? SLIDER_CELL_MOVE : SLIDER_MOVE;
        static const struct { const char *name; U4 method; } slider_methods[] = {
            {"_calcTrackRect:andAdjustRect:", SLIDER_LAYOUT}, {"cellSizeForBounds:", SLIDER_SIZE},
            {"_setKnobThickness:usingInsetRect:", SLIDER_SET_KNOB_THICKNESS},
            {"isVertical", SLIDER_VERTICAL}, {"isFlipped", SLIDER_FLIPPED},
            {"numberOfTickMarks", SLIDER_TICKS}, {"allowsTickMarkValuesOnly", SLIDER_TICKS_ONLY},
            {"sliderType", SLIDER_TYPE},
            {"setDoubleValue:", SLIDER_SET_VALUE},
        };
        for (size_t i = 0; i < sizeof(slider_methods) / sizeof(*slider_methods); ++i)
            if (!strcmp(selector, slider_methods[i].name)) {
                method = slider_methods[i].method;
                break;
            }
    }
    if (method && receiver) {
        w4(args, receiver);
        dispatch(method);
        return 1;
    }
    if (super && !strcmp(selector, "mouseDown:"))
        return result(sp, 0); // Parent view has no action in this fixture.
    if (!receiver)
        return result(sp, 0);

    if (input.tabs) {
        if (!strcmp(selector, "_hasTabs"))
            return result(sp, 1);
        if (!strcmp(selector, "alloc") && !strcmp(guest_name(receiver), "NSMouseTracker"))
            return result(sp, mouse_tracker);
        if (!strcmp(selector, "autorelease") || (super && !strcmp(selector, "init")))
            return result(sp, receiver);
        if (!strcmp(selector, "respondsToSelector:")) {
            const char *name = guest_name(a);
            return result(sp, !strcmp(name, "mouseTracker:shouldStartTrackingWithEvent:") ||
                              !strcmp(name, "mouseTracker:shouldContinueTrackingWithEvent:") ||
                              !strcmp(name, "mouseTracker:didStopTrackingWithEvent:"));
        }
        if (!strcmp(selector, "tabViewItemAtPoint:")) {
            // The adapter supplies the tab under the pointer in its own layout.
            const float index = fp4(a);
            return result(sp, index >= 1 && index <= 4096 ? tab_item((unsigned)index) : 0);
        }
        if (!strcmp(selector, "_setTabState:")) {
            printf("tab-press %u\n", a == 2 ? receiver - tab_items : 0);
            return result(sp, 0);
        }
        if (!strcmp(selector, "_setNeedsDisplayForTabViewItem:"))
            return result(sp, 0);
        if (!strcmp(selector, "selectTabViewItem:")) {
            printf("tab-select %u\n", a - tab_items);
            return result(sp, 0);
        }
    }

    if (focus.count) {
        const unsigned index = focus_index(receiver);
        if (index) {
            if (!strcmp(selector, "nextKeyView"))
                return result(sp, focus_address(focus.views[index].next));
            if (!strcmp(selector, "previousKeyView"))
                return result(sp, focus_address(focus.views[index].previous));
            if (!strcmp(selector, "acceptsFirstResponder"))
                return result(sp, focus.views[index].accepts);
            if (!strcmp(selector, "isHiddenOrHasHiddenAncestor"))
                return result(sp, focus.views[index].hidden);
            if (!strcmp(selector, "needsPanelToBecomeKey"))
                return result(sp, focus.views[index].needs_panel);
            if (!strcmp(selector, "respondsToSelector:")) {
                const char *name = guest_name(a);
                return result(sp, !strcmp(name, "nextValidKeyView") || !strcmp(name, "previousValidKeyView"));
            }
        }
        if (receiver == focus_window) {
            if (!strcmp(selector, "makeFirstResponder:")) {
                const unsigned selected = focus_index(a);
                if (!selected)
                    return 0;
                focus.selected = selected;
                return result(sp, 1);
            }
            // The host supplies a flat key-view loop through explicit links.
            if (!strcmp(selector, "_keyViewRedirectionDisabled"))
                return result(sp, 1);
            if (!strcmp(selector, "_selectAnyValidResponderOverride"))
                return result(sp, 0);
        }
    }
    if (!strcmp(selector, "type"))
        return result(sp, input.type);
    if (input.slider && !strcmp(selector, "subtype"))
        return result(sp, 0); // The bridge delivers ordinary mouse events.
    if (!strcmp(selector, "currentEvent"))
        return result(sp, event);
    if (!strcmp(selector, "firstResponder"))
        return result(sp, input.focused ? button : 0);
    if (!strcmp(selector, "_effectiveFocusRingType"))
        return result(sp, 0);
    if (!strcmp(selector, "modifierFlags"))
        return result(sp, input.modifiers);
    if (!strcmp(selector, "clickCount") || !strcmp(selector, "eventNumber") ||
        !strcmp(selector, "isFlipped"))
        return result(sp, 1);
    if (!strcmp(selector, "locationInWindow") || !strcmp(selector, "convertPoint:fromView:")) {
        const int location = !strcmp(selector, "locationInWindow");
        w4(regs + EDX, location ? bits4(input.y) : b);
        return result(sp, location ? bits4(input.x) : a);
    }
    if (!strcmp(selector, "nextEventMatchingMask:"))
        return next_mouse_event(a) && result(sp, event);
    if (!strcmp(selector, "_eventRelativeToWindow:") || !strcmp(selector, "retain"))
        return result(sp, receiver);
    if (!strcmp(selector, "window"))
        return result(sp, focus.count ? focus_window : window);
    if (!strcmp(selector, "controlView") || !strcmp(selector, "opaqueAncestor"))
        return result(sp, button);
    if (!strcmp(selector, "sharedHeartBeat"))
        return result(sp, owner);
    if (!strcmp(selector, "class"))
        return result(sp, cell_class);
    if (!strcmp(selector, "cell"))
        return result(sp, cell);
    if (!strcmp(selector, "isEnabled"))
        return result(sp, input.enabled);
    if (!strcmp(selector, "_shouldShowFirstResponderForCell:"))
        return result(sp, input.focused);
    if (!strcmp(selector, "_shouldSetHighlightToFlag:"))
        return result(sp, ((r1(mem + cell + 8) & 2) != 0) != (a != 0));
    if (!strcmp(selector, "_defaultButtonPaused"))
        return result(sp, input.paused);
    if (!strcmp(selector, "_isAnimatingDefaultCell"))
        return result(sp, input.button_type == momentary_light_button);
    if (!strcmp(selector, "_blockHeartBeat:") || !strcmp(selector, "_setDefaultButtonPaused:")) {
        input.paused = a != 0;
        return result(sp, 0);
    }
    if (!strcmp(selector, "_buttonType"))
        return result(sp, input.button_type);
    if (!strcmp(selector, "characters") || !strcmp(selector, "charactersIgnoringModifiers"))
        return result(sp, typed_key);
    if (!strcmp(selector, "keyEquivalent"))
        return result(sp, input.button_type == momentary_light_button ? key_equivalent : 0);
    if (!strcmp(selector, "keyEquivalentModifierMask"))
        return result(sp, input.equivalent_modifiers);
    if (!strcmp(selector, "length"))
        return result(sp, character(receiver) != 0);
    if (!strcmp(selector, "characterAtIndex:")) {
        const U4 code = character(receiver);
        return a == 0 && code != 0 && result(sp, code);
    }
    if (!strcmp(selector, "isEqualToString:"))
        return result(sp, character(receiver) == character(a));
    if (!strcmp(selector, "dateWithTimeIntervalSinceNow:")) {
        input.deadline = now() + fp8(r8(args + 8));
        return result(sp, date);
    }
    if (!strcmp(selector, "nextEventMatchingMask:untilDate:inMode:dequeue:")) {
        wait_for_input();
        return result(sp, 0);
    }
    if (!strcmp(selector, "displayIfNeeded") && input.flush_button &&
        input.button_type == switch_button && input.report_state == 2) {
        /* Space changes the cell value before the pending pressed draw is flushed. */
        redraw();
        return result(sp, 0);
    }
    if (!strcmp(selector, "flushWindow") && input.flush_button) {
        /* AppKit calls this between the pressed draw and its target action.
         * Let the toolkit submit that frame before leaving the flush service. */
        input.flush_button = 0;
        puts("flush");
        struct pollfd pending = {STDIN_FILENO, POLLIN, 0};
        char reply[16];
        const int ready = poll(&pending, 1, 250) > 0 && (pending.revents & POLLIN) &&
            fgets(reply, sizeof(reply), stdin) && !strcmp(reply, "f\n");
        if (input.trace)
            fputs(ready ? "AppKit button frame submitted\n" : "AppKit button frame unavailable\n", stderr);
        return result(sp, 0);
    }
    if (input.semantic_click && !strcmp(selector, "_bindingAdaptor"))
        return result(sp, receiver == button ? binding : 0);
    if (input.semantic_click && receiver == binding && !strcmp(selector, "objectDidTriggerAction:"))
        return a == button && result(sp, 0);
    if (!strcmp(selector, "respondsToSelector:"))
        return result(sp, !strcmp(guest_name(a), "sendAction:to:"));
    if (!strcmp(selector, "action"))
        return result(sp, !input.slider || input.slider_action ? action : 0);
    if (!strcmp(selector, "target"))
        return result(sp, owner);
    if (!strcmp(selector, "sendAction:to:") || !strcmp(selector, "sendAction:to:from:")) {
        if (!a)
            return result(sp, 0);
        if (a != action || b != owner)
            return 0;
        if (input.trace)
            fputs("AppKit action\n", stderr);
        if (input.slider)
            printf("action %.17g\n", fp8(r8(mem + slider_value)));
        else
            puts("action");
        if (input.semantic_click) {
            // The translated action is synchronous. Wait for the application's
            // callback before entering AppKit's post-action tracking wait.
            char reply[16];
            if (!fgets(reply, sizeof(reply), stdin))
                _Exit(0);
            if (!strcmp(reply, "a 1\n"))
                return result(sp, 1);
            return !strcmp(reply, "a 0\n") && result(sp, 0);
        }
        return result(sp, 1);
    }
    if (!strcmp(selector, "drawCell:") || !strcmp(selector, "setNeedsDisplayInRect:") ||
        !strcmp(selector, "setKeyboardFocusRingNeedsDisplayInRect:")) {
        redraw();
        return result(sp, 0);
    }
    if (input.slider && receiver == button && a == cell && !strcmp(selector, "updateCell:")) {
        // The client paints the cell and focus ring together on a repaint.
        redraw();
        return result(sp, 0);
    }
    if (!strcmp(selector, "allowsMixedState"))
        return result(sp, (r1(mem + cell + 0x0e) & 8) != 0);
    static const char *const no_result[] = {
        "_bindingAdaptor", "_displaySomeWindowsIfNeeded:", "_setNeedsStateUpdate:",
        "_shouldPostEventNotifications", "_startSound",
        "accessibilityPostNotification:", "standardUserDefaults",
        "displayIfNeeded", "flushWindow", "isHiddenOrHasHiddenAncestor",
        "isKindOfClass:", "lockFocus",
        "lockFocusForView:inRect:needsTranslation:", "release", "selectCell:",
        "setViewsNeedDisplay:", "setViewsNeedsDisplay:", "unlockFocus"
    };
    for (size_t i = 0; i < sizeof(no_result) / sizeof(*no_result); ++i)
        if (!strcmp(selector, no_result[i]))
            return result(sp, 0);
    fprintf(stderr, "Unimplemented Objective-C message %s on %#x\n", selector, receiver);
    return 0;
}

static int service_call(U4 target)
{
    const char *name = "";
    for (size_t i = 0; i < sizeof(imports) / sizeof(*imports); ++i)
        if (imports[i].address == target) {
            name = imports[i].name;
            break;
        }
    U4 sp = r4(regs + ESP);
    if (!strcmp(name, "_objc_msgSend") || !strcmp(name, "_objc_msgSendSuper"))
        return message(sp, !strcmp(name, "_objc_msgSendSuper"));
    if (input.tabs && !strcmp(name, "_objc_assign_ivar")) {
        const U4 value = r4(mem + sp + 4), object = r4(mem + sp + 8), offset = r4(mem + sp + 12);
        if ((object != button && object != mouse_tracker) || offset > 0x7c)
            return 0;
        w4(mem + object + offset, value);
        return result(sp, value);
    }
    if (text_action && text_primitive(sp, name))
        return 1;
    if (!strcmp(name, "_objc_msgSend_stret")) {
        const char *selector = guest_name(r4(mem + sp + 12));
        U1 *bounds = mem + r4(mem + sp + 4);
        if (input.slider && (!strcmp(selector, "knobRectFlipped:") || !strcmp(selector, "rectOfTickMarkAtIndex:"))) {
            dispatch(!strcmp(selector, "knobRectFlipped:") ? SLIDER_KNOB : SLIDER_TICK_RECT);
            return 1;
        }
        if (!strcmp(selector, "bounds")) {
            w4(bounds, 0);
            w4(bounds + 4, 0);
            w4(bounds + 8, bits4(input.width));
            w4(bounds + 12, bits4(input.height));
        } else if (!strcmp(selector, "imageRectForBounds:")) {
            // The host invalidates the full control when its image changes.
            memcpy(bounds, mem + sp + 16, 16);
        } else {
            fprintf(stderr, "Unimplemented AppKit geometry message %s\n", selector);
            return 0;
        }
        w4(regs + ESP, sp + 8);
        return 1;
    }
    if (!strcmp(name, "_objc_msgSend_fpret")) {
        const char *selector = guest_name(r4(mem + sp + 8));
        if (text_action)
            return text_message(sp, r4(mem + sp + 4), selector, 1);
        if (!strcmp(selector, "timeIntervalSinceReferenceDate")) {
            push_real(now());
            return result(sp, 0);
        }
        if (input.slider) {
            if (!strcmp(selector, "tickMarkValueAtIndex:") || !strcmp(selector, "closestTickMarkValueToValue:")) {
                dispatch(!strcmp(selector, "tickMarkValueAtIndex:") ? SLIDER_TICK_VALUE : SLIDER_TICK_NEAREST);
                return 1;
            }
            static const struct { const char *name; U4 method; } getters[] = {
                {"altIncrementValue", SLIDER_ALT}, {"minValue", SLIDER_MIN},
                {"maxValue", SLIDER_MAX}, {"doubleValue", SLIDER_VALUE},
            };
            const U4 receiver = r4(mem + sp + 4);
            for (size_t i = 0; i < sizeof(getters) / sizeof(*getters); ++i)
                if ((receiver == button || receiver == cell) && !strcmp(selector, getters[i].name)) {
                    // NSSlider forwards its value accessors to its cell.
                    w4(mem + sp + 4, cell);
                    dispatch(getters[i].method);
                    return 1;
                }
            if (!strcmp(selector, "knobThickness")) {
                dispatch(SLIDER_KNOB_THICKNESS);
                return 1;
            }
            if (!r4(mem + sp + 4)) {
                push_real(0);
                return result(sp, 0);
            }
        }
        fprintf(stderr, "Unimplemented AppKit floating-point message %s\n", selector);
        return 0;
    }
    if (!strcmp(name, "_floorf")) {
        push_real(floorf(fp4(r4(mem + sp + 4))));
        return result(sp, 0);
    }
    if (!strcmp(name, "_cos")) {
        push_real(cos(fp8(r8(mem + sp + 4))));
        return result(sp, 0);
    }
    if (!strcmp(name, "_sin")) {
        push_real(sin(fp8(r8(mem + sp + 4))));
        return result(sp, 0);
    }
    if (!strcmp(name, "_atan2")) {
        push_real(atan2(fp8(r8(mem + sp + 4)), fp8(r8(mem + sp + 12))));
        return result(sp, 0);
    }
    if (!strcmp(name, "_floor")) {
        push_real(floor(fp8(r8(mem + sp + 4))));
        return result(sp, 0);
    }
    if (!strcmp(name, "___NSHasDisplayScaleFactor"))
        return result(sp, 0); // Tracking uses logical points.
    if (!strcmp(name, "__IsFullTabbingEnabled"))
        return result(sp, focus.full_tabbing);
    if (focus.count && !strcmp(name, "_CFSetCreateMutable")) {
        memset(focus.visited, 0, sizeof(focus.visited));
        return result(sp, focus_set);
    }
    if (focus.count && r4(mem + sp + 4) == focus_set) {
        if (!strcmp(name, "_CFRelease"))
            return result(sp, 0);
        const U4 address = r4(mem + sp + 8);
        const unsigned index = focus_index(address);
        if (!index)
            return 0;
        if (!strcmp(name, "_CFSetAddValue")) {
            focus.visited[index] = 1;
            return result(sp, 0);
        }
        if (!strcmp(name, "_CFSetGetValue"))
            return result(sp, focus.visited[index] ? address : 0);
    }
    if (!strcmp(name, "_PSstilldown")) {
        w4(mem + r4(mem + sp + 8), input.type != left_up);
        return result(sp, 0);
    }
    if (!strcmp(name, "__NSAddHandler2") || !strcmp(name, "__setjmp") ||
        !strcmp(name, "__NSRemoveHandler2"))
        return result(sp, 0); // Host operations on this fixture do not throw Objective-C exceptions.
    fprintf(stderr, "Unimplemented AppKit import %s (%#x)\n", name, target);
    return 0;
}

static void reset_control(void)
{
    memset(mem + controls, 0, 0x10000);
    w4(mem + button + 0x54, cell);
    w4(mem + button + 0x30, window);
}

static void reset_button(int bezel, int bordered, int mixed)
{
    reset_control();
    w1(mem + cell + 0x30, bezel);
    w1(mem + cell + 0x3a, bordered ? 0x80 : 0);
    w1(mem + cell + 0x0e, mixed ? 8 : 0);
}

static int call_method(U4 entry, U4 receiver, U4 argument)
{
    memset(regs, 0, sizeof(regs));
    w4(mem + stack_top, 0);
    w4(mem + stack_top + 4, receiver);
    w4(mem + stack_top + 12, argument);
    w4(regs + ESP, stack_top);
    U4 missing = invoke(entry);
    if (missing || r4(regs + ESP) != stack_top + 4) {
        fprintf(stderr, "AppKit stopped at %#x or returned with an unbalanced stack\n", missing);
        return 0;
    }
    return 1;
}

static int run_focus(unsigned count, unsigned current, unsigned backwards, unsigned full_tabbing)
{
    char line[128], tail;
    memset(mem + focus_window, 0, 0x200);
    memset(mem + focus_views, 0, count * focus_stride);
    w4(mem + focus_window + 0x80, focus_window_info);
    for (unsigned i = 1; i <= count; ++i) {
        unsigned next, previous, accepts, hidden, needs_panel;
        if (!fgets(line, sizeof(line), stdin) ||
            sscanf(line, " %u %u %u %u %u %c", &next, &previous, &accepts, &hidden, &needs_panel, &tail) != 5 ||
            next > count || previous > count || accepts > 1 || hidden > 1 || needs_panel > 1)
            return 2;
        focus.views[i].next = next;
        focus.views[i].previous = previous;
        focus.views[i].accepts = accepts;
        focus.views[i].hidden = hidden;
        focus.views[i].needs_panel = needs_panel;
        const U4 address = focus_address(i);
        w4(mem + address + 0x30, focus_window);
        w4(mem + address + 0x44, address + 0x80);
    }
    focus.count = count;
    focus.selected = 0;
    focus.full_tabbing = full_tabbing;
    const int ok = call_method(backwards ? FOCUS_PRECEDING : FOCUS_FOLLOWING, focus_window, focus_address(current));
    focus.count = 0;
    if (!ok)
        return 1;
    printf("focus %u\n", focus.selected);
    return 0;
}

static int run(U4 entry)
{
    if (!input.report_state && !input.slider)
        reset_button(1, 1, 0);
    w4(mem + event + 0x10, input.modifiers); // NSEvent reads its flags directly.
    w4(mem + button + 0x20, bits4(input.width));
    w4(mem + button + 0x24, bits4(input.height));
    if (input.slider) {
        w8(mem + slider_track_rect, 0);
        w4(mem + slider_track_rect + 8, bits4(input.width));
        w4(mem + slider_track_rect + 12, bits4(input.height));
        U1 flags = r1(mem + slider_flags) & ~slider_axis_cached;
        if (input.slider_orientation >= 0) {
            // AppKit keeps these two bits when an established slider is resized.
            flags = (flags & ~slider_axis_vertical) | slider_axis_cached |
                (input.slider_orientation ? slider_axis_vertical : 0);
        }
        w1(mem + slider_flags, flags);
        w4(mem + stack_top + 16, 0);
        if (!call_method(SLIDER_LAYOUT, cell, slider_track_rect) || !(r4(regs + EAX) & 0xff))
            return 0;
    }
    if (!call_method(entry, entry == HEART_BEAT ? cell : button, event))
        return 0;
    if (entry == HEART_BEAT) {
        printf("pulse %.9g\n", fp4(r4(mem + HEART_BEAT_VALUE)));
    } else {
        const int handled = entry == KEY_EQUIVALENT && (r4(regs + EAX) & 0xff) != 0;
        if (input.report_state) {
            if (!call_method(CELL_STATE, cell, 0))
                return 0;
            printf("state %d\n", (int32_t)r4(regs + EAX));
        }
        if (input.slider)
            printf("slider %.17g\n", fp8(r8(mem + slider_value)));
        printf("done %d\n", handled);
    }
    return 1;
}

int main(int argc, char **argv)
{
    if (argc == 2 && !strcmp(argv[1], "--trace"))
        input.trace = 1;
    else if (argc != 1)
        return 2;
    setvbuf(stdin, NULL, _IONBF, 0);
    setvbuf(stdout, NULL, _IOLBF, 0);
    load_data();
    service = service_call;

    double next_heartbeat = 0;
    char line[128], kind, tail;
    while (1) {
        if (next_heartbeat) {
            struct pollfd pending = {STDIN_FILENO, POLLIN, 0};
            int timeout = (int)ceil(fmax(0.0, next_heartbeat - now()) * 1000.0);
            int ready = poll(&pending, 1, timeout);
            if (ready < 0) {
                if (errno == EINTR)
                    continue;
                perror("AppKit heartbeat");
                return 1;
            }
            if (ready == 0) {
                if (!run(HEART_BEAT))
                    return 1;
                next_heartbeat += heartbeat_interval;
                if (next_heartbeat <= now())
                    next_heartbeat = now() + heartbeat_interval;
                continue;
            }
        }
        if (!fgets(line, sizeof(line), stdin))
            break;
        if (!strncmp(line, "g ", 2)) {
            int status = run_matrix(line);
            if (status)
                return status;
            continue;
        }
        unsigned selected_tab, hit_tab;
        if (sscanf(line, "t %u %u %c", &selected_tab, &hit_tab, &tail) == 2 &&
            selected_tab <= 4096 && hit_tab <= 4096) {
            input.tabs = 1;
            input.x = hit_tab;
            input.y = 0;
            input.type = left_down;
            reset_control();
            w4(mem + button + 0x54, tab_item(selected_tab));
            if (!call_method(TAB_MOUSE_DOWN, button, event))
                return 1;
            input.tabs = 0;
            puts("done 0");
            continue;
        }
        unsigned sender;
        char find_event[16];
        if (sscanf(line, "n %15s %u %c", find_event, &sender, &tail) == 2) {
            if (!run_find(find_event, sender))
                return 1;
            continue;
        }
        if (sscanf(line, "l %c %c", &kind, &tail) == 1) {
            if (kind != 'f' && kind != 'l' && kind != 'c')
                return 2;
            if (!run_log(kind))
                return 1;
            continue;
        }
        unsigned count, current, backwards, full_tabbing;
        if (sscanf(line, "f %u %u %u %u %c", &count, &current, &backwards, &full_tabbing, &tail) == 4 &&
            count > 0 && count <= max_focus_views && current > 0 && current <= count && backwards <= 1 && full_tabbing <= 1) {
            int status = run_focus(count, current, backwards, full_tabbing);
            if (status)
                return status;
            continue;
        }
        int button_type, state, mixed;
        double minimum, maximum, value, alternate;
        unsigned ticks, side, snap, continuous, size, actions;
        if ((line[0] == 's' || line[0] == 'c') && line[1] == ' ' &&
            sscanf(line + 2, "%lf %lf %lf %lf %u %u %u %u %u %u %c", &minimum, &maximum, &value, &alternate,
                   &ticks, &side, &snap, &continuous, &size, &actions, &tail) == 10 &&
            isfinite(maximum - minimum) && maximum > minimum && value >= minimum && value <= maximum &&
            isfinite(alternate) && ticks <= 4096 && side <= 1 && snap <= 1 &&
            continuous <= 1 && size <= 2 && actions <= 1) {
            input.slider = 1;
            input.slider_action = actions;
            input.slider_orientation = -1;
            input.report_state = 0;
            next_heartbeat = 0;
            reset_control();
            w8(mem + slider_minimum, bits8(minimum));
            w8(mem + slider_maximum, bits8(maximum));
            w8(mem + slider_value, bits8(value));
            w8(mem + slider_alt_increment, bits8(alternate));
            w4(mem + slider_tick_count, ticks);
            w1(mem + cell + 0x0f, size << 3);
            w1(mem + slider_flags, snap << 4);
            if ((line[0] == 'c' && !call_method(SLIDER_SET_TYPE, cell, 1)) ||
                !call_method(ACTION_MASK, cell, 1u << left_up) ||
                !call_method(SLIDER_SET_TICK_SIDE, cell, side) ||
                !call_method(SLIDER_CONTINUOUS, cell, continuous))
                return 1;
            continue;
        }
        unsigned orientation;
        if (input.slider && sscanf(line, "o %u %c", &orientation, &tail) == 1 && orientation <= 1) {
            input.slider_orientation = orientation;
            continue;
        }
        if ((line[0] == 'b' || line[0] == 'B') &&
            sscanf(line + 1, "%d %d %d %c", &button_type, &state, &mixed, &tail) == 3 &&
            (button_type == momentary_light_button || button_type == switch_button) &&
            (mixed == 0 || mixed == 1) &&
            state >= -mixed && state <= 1) {
            const int rounded = button_type == momentary_light_button;
            input.button_type = button_type;
            input.slider = 0;
            input.report_state = line[0] == 'B' ? 2 : 1;
            reset_button(rounded, rounded, mixed);
            if (!call_method(CELL_SET_STATE, cell, (U4)state))
                return 1;
            continue;
        }
        unsigned equivalent, mask;
        if (sscanf(line, "e %u %u %c", &equivalent, &mask, &tail) == 2 && equivalent <= UINT16_MAX) {
            input.equivalent = equivalent;
            input.equivalent_modifiers = mask;
            continue;
        }
        if (!input.slider && !strcmp(line, "p 1\n")) {
            input.enabled = 1;
            next_heartbeat = now();
            continue;
        }
        if (!strcmp(line, "p 0\n")) {
            next_heartbeat = 0;
            continue;
        }
        // A view can finish tracking on the initial press. Discard the
        // remainder of that gesture when it was already queued by the host.
        if (!strncmp(line, "d ", 2) || !strncmp(line, "u ", 2) || !strcmp(line, "w\n"))
            continue;
        input.paused = 0;
        input.flush_button = 0;
        input.semantic_click = 0;
        input.modifiers = 0;
        input.width = 78;
        input.height = 32;
        U4 entry;
        if (sscanf(line, " %c %d %d %u %f %f %f %f %c", &kind, &input.enabled, &input.focused,
                   &input.modifiers, &input.width, &input.height, &input.x, &input.y, &tail) == 8 && kind == 'm' &&
            input.width > 0 && input.width <= 8192 && input.height > 0 && input.height <= 8192 &&
            isfinite(input.x) && isfinite(input.y)) {
            entry = input.slider ? SLIDER_MOUSE_DOWN : MOUSE_DOWN;
            input.type = left_down;
        } else if (input.slider &&
                   sscanf(line, "K %d %d %u %c", &input.enabled, &input.focused, &input.key, &tail) == 3 &&
                   input.key < 6) {
            static const U4 commands[] = {
                SLIDER_LEFT, SLIDER_RIGHT, SLIDER_UP, SLIDER_DOWN, SLIDER_PAGE_UP, SLIDER_PAGE_DOWN,
            };
            entry = commands[input.key];
            input.type = key_down;
        } else if (sscanf(line, " %c %d %d %u %u %c", &kind, &input.enabled, &input.focused,
                          &input.key, &input.modifiers, &tail) == 5 && !input.slider &&
                   (kind == 'k' || kind == 'c' || kind == 'A' ||
                    (kind == 'C' && input.focused && input.key == ' '))) {
            entry = kind == 'k' ? KEY_EQUIVALENT : CONTROL_CLICK;
            input.semantic_click = kind == 'A';
            input.flush_button = kind == 'C' || input.semantic_click;
            input.type = key_down;
        } else {
            fputs("Expected a mouse or key event\n", stderr);
            return 2;
        }
        if (!run(entry))
            return 1;
    }
    return ferror(stdin) != 0;
}
