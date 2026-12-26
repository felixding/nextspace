"""Check the stock paint and input entry points and the current default gate."""

import re
import runpy
import tarfile

from original import HERE, ROOT, SCRATCH, digest


RECIPE = runpy.run_path(str(SCRATCH / "gtk2-default-return-trace/verify.py"))
function, in_order = RECIPE["function"], RECIPE["in_order"]
RETAINED = SCRATCH / "checkbox-render-draft/installed-inputs/source"
BRIDGE = RETAINED / "bridge/Libraries/ForeignScrollers"
ARCHIVES = (
    ("gtk+-2.24.33", "pane-tab-installed-qa/source-proof", "ac2ac757f5942d318a311a54b0c80b5ef295f299c2a73c632f6bfb1ff49cc6da"),
    ("gtk-3.24.49", "pane-tab-installed-qa/source-proof", "5ea52c6a28f0e5ecf2e9a3c2facbb30d040b73871fcd5f33cd1317e9018a146e"),
    ("gtk-4.18.6", "gtk4/pane-allocation/.build/downloads", "e1817c650ddc3261f9a8345b3b22a26a5d80af154630dedc03cc7becefffd0fa"),
)


def stock_sources(release, parent, expected):
    archive = SCRATCH / parent / (release + ".tar.xz")
    assert digest(archive.read_bytes()) == expected, archive
    names = {"gtkbutton.c", "gtkwindow.c", "gtkdialog.c"}
    if release == "gtk+-2.24.33":
        names.add("gailbutton.c")
    if release == "gtk-3.24.49":
        names.add("gtkbuttonaccessible.c")
    if release == "gtk-4.18.6":
        names.add("gtkwidget.c")
    sources = {}
    with tarfile.open(archive, "r|xz") as files:
        for member in files:
            name = member.name.rsplit("/", 1)[-1]
            if name in names and member.isfile():
                assert name not in sources, member.name
                sources[name] = files.extractfile(member).read().decode()
            if sources.keys() == names:
                break
    assert sources.keys() == names
    return sources


def includes(what, *pieces):
    missing = [piece for piece in pieces if piece not in what]
    assert not missing, missing


def stock_gtk():
    gtk2, gtk3, gtk4 = [stock_sources(*record) for record in ARCHIVES]
    b = gtk2["gtkbutton.c"]
    in_order(function(b, "gtk_button_expose"), "_gtk_button_paint")
    in_order(function(b, "_gtk_button_paint"), '"buttondefault"', '"button"', "gtk_paint_focus")
    includes(function(b, "gtk_button_size_allocate"), "event_window")
    includes(function(b, "gtk_real_button_released"), "button_down", "in_button", "gtk_button_clicked")
    includes(function(b, "gtk_button_key_release"), "gtk_button_finish_activate")
    includes(b, "#define ACTIVATE_TIMEOUT 250", "klass->activate = gtk_real_button_activate")
    includes(gtk2["gailbutton.c"], "ATK_ROLE_PUSH_BUTTON", "gail_button_do_action")

    b = gtk3["gtkbutton.c"]
    in_order(function(b, "gtk_button_draw"), "gtk_css_gadget_draw")
    in_order(function(b, "gtk_button_render"), "gtk_button_parent_class)->draw", "gtk_widget_has_visible_focus")
    includes(function(b, "gtk_button_do_release"), "gtk_button_clicked")
    includes(b, "GTK_TYPE_BUTTON_ACCESSIBLE", "GtkGestureMultiPress", "gtk_real_button_activate",
             "gtk_button_enter_notify", "gtk_button_leave_notify")
    includes(function(gtk3["gtkbuttonaccessible.c"], "gtk_button_accessible_do_action"), "gtk_button_clicked")

    b = gtk4["gtkbutton.c"]
    includes(b, "GtkGestureClick", "click_pressed_cb", "click_released_cb", "click_gesture_cancel_cb",
             "gtk_real_button_activate", "gtk_button_finish_activate", "GTK_ACCESSIBLE_ROLE_BUTTON",
             "gtk_widget_class_set_layout_manager_type", "gtk_widget_class_set_activate_signal")
    includes(function(b, "gtk_button_do_release"), "CLICKED")
    includes(function(gtk4["gtkwidget.c"], "gtk_widget_real_snapshot"), "gtk_widget_snapshot_child")
    includes(gtk4["gtkwidget.c"], "gtk_css_style_snapshot_background", "gtk_css_style_snapshot_border",
             "gtk_css_style_snapshot_outline")
    for gtk, escape in zip((gtk2, gtk3, gtk4), ("GDK_Escape", "GDK_KEY_Escape", "GDK_KEY_Escape")):
        includes(gtk["gtkdialog.c"], escape, '"close"', "action_widget_activated")
        includes(gtk["gtkwindow.c"], "gtk_window_real_activate_default", "gtk_widget_has_focus")


def adapter_sources():
    sources = {
        "gtk2_current": ROOT / "desktop/gtk2_theme.c",
        "gtk2_retained": RETAINED / "gtk2/desktop/gtk2_theme.c",
        "gtk3": BRIDGE / "Gtk3Controls.c",
        "gtk4_specialized": BRIDGE / "Gtk4Buttons.c",
        "qt_widgets": BRIDGE / "QtControls.h",
        "qt_normal_retained": SCRATCH / "regular-checkbox-normal-installed/.work/baseline/Libraries/ForeignScrollers/QtControls.h",
        "normal_patch": ROOT / "desktop/nextspace-button-events.patch",
        "base": RETAINED / "bridge/Libraries/NativeUI/GNUstep/Controls.m",
        "shared": ROOT / "desktop/appkit_provider.c",
        "gtk4_provider": SCRATCH / "gtk4/provider/desktop/appkit_provider.c",
        "face": ROOT / "src/tiger-button-face.h",
        "extractor": ROOT / "preview/extract-artwork.py",
        "atlas": ROOT / "preview/control_translation.py",
    }
    with tarfile.open(HERE / "toolkit-baseline.tar.gz", "r:gz") as archive:
        contents = {kind: archive.extractfile(path.relative_to(ROOT).as_posix()).read()
                    for kind, path in sources.items()}
    return sources, contents


def verify():
    stock_gtk()
    paths, contents = adapter_sources()
    s = {kind: data.decode() for kind, data in contents.items()}
    assert "->draw_box =" not in s["gtk2_current"] and "gtk_widget_has_default" not in s["gtk2_current"]
    gtk2 = s["gtk2_retained"]
    includes(function(gtk2, "route_input"), "nxs_control_pointer_events", "GTK_IS_LABEL(child)",
             "!GTK_IS_TOGGLE_BUTTON(widget)", "gtk_widget_has_default(widget)")
    in_order(function(gtk2, "box"), "GTK_IS_BUTTON", "gtk_widget_get_app_paintable", '"buttondefault"',
             '"button"', "GTK_RELIEF_NONE", "draw_control", "stock->draw_box")
    includes(function(gtk2, "draw_control"), "gtk_widget_is_sensitive", "gtk_widget_has_focus",
             "GTK_STATE_ACTIVE", "GTK_SHADOW_IN", "inactive(widget)", "NXS_CONTROL_POINTER_INPUT")
    includes(function(gtk2, "clicked"), "gtk_button_clicked")

    g3 = s["gtk3"]
    includes(function(g3, "attach_button_input"), "GDK_IS_WAYLAND_DISPLAY", "nxs_control_pointer_events")
    includes(function(g3, "activate_button"), "gtk_widget_has_default", "original_button_activate")
    includes(function(g3, "native_button_event"), "gtk_widget_has_default", "NXS_POINTER_BEGIN")
    includes(function(g3, "sync_button"), "nextspace-original-control", "gtk_widget_get_app_paintable",
             "GTK_RELIEF_NONE", "GTK_IS_LABEL", "gtk_label_get_use_markup", "GTK_TEXT_DIR_RTL",
             "gtk_widget_is_sensitive", "GTK_STATE_FLAG_ACTIVE", "GTK_STATE_FLAG_BACKDROP",
             "default_button=kind==NXS_BUTTON && gtk_widget_has_default(widget)", "NXS_CONTROL_POINTER_INPUT")
    includes(function(g3, "button_kind"), "GTK_IS_MENU_BUTTON", "GTK_IS_COLOR_BUTTON")
    includes(function(g3, "draw_button"), "original_button_draw")
    includes(function(g3, "draw"), "gtk_widget_has_visible_focus", "gtk_container_propagate_draw")

    g4 = s["gtk4_specialized"]
    includes(function(g4, "takes_tiger_face"), "GTK_IS_LABEL", "GTK_IS_TOGGLE_BUTTON", '"flat"', '"circular"',
             '"linked"', "gtk_button_get_has_frame", "nxs_gtk4_original")
    includes(function(g4, "is_default"), "gtk_widget_has_default", '"suggested-action"')
    in_order(function(g4, "sync_button"), "GTK_STATE_FLAG_ACTIVE", "NXS_CONTROL_TIGER_BUTTON_FACE",
             "if (is_default(widget))", "NXS_CONTROL_DEFAULT_BUTTON | NXS_CONTROL_POINTER_INPUT",
             "GTK_STATE_FLAG_BACKDROP", "gtk_widget_has_visible_focus")
    in_order(function(g4, "snapshot_button"), "takes_tiger_face", "nxs_control_draw", "button_snapshot(widget")
    includes(function(g4, "drag_begin"), "!is_default(widget)")
    includes(function(g4, "space_pressed"), "GDK_KEY_space", "!is_default(widget)")
    includes(function(g4, "activate_button"), "!is_default(widget)", "button_activate(gtk_button)")
    includes(function(g4, "nextspace_gtk4_attach_tiger_button"), "NXS_SPECIAL_TIGER_BUTTONS",
             'klass)->snapshot != button_snapshot', "nxs_gtk4_install_css")
    includes(function(g4, "dispatch_action"), 'g_signal_emit_by_name(widget, "clicked")')

    for kind in ("qt_widgets", "qt_normal_retained"):
        qt = s[kind].split("class NativeButtonStyle final", 1)[1].split("\n};", 1)[0]
        includes(qt, "push->isDefault() && !push->isCheckable() && !push->isFlat() && !push->menu()",
                 "nextspaceOriginalControl", "CE_PushButton", "QStyleOptionButton::DefaultButton",
                 "QStyleOptionButton::Flat", "QStyleOptionButton::HasMenu", "QStyleOptionButton::CommandLinkButton",
                 "State_HasFocus", "State_Enabled", "isActiveWindow()", "activePopupWidget()",
                 "State_Sunken", "NXS_CONTROL_POINTER_INPUT", "nxs_control_sync", "target->click()",
                 "QProxyStyle::drawControl(element, option, painter, widget)")
        assert "QStyleOptionButton::AutoDefaultButton" not in qt
    includes(s["normal_patch"], "+++ b/Libraries/ForeignScrollers/Gtk3Controls.c",
             "+++ b/Libraries/ForeignScrollers/QtControls.h",
             "push->isDefault() && !push->isCheckable() && !push->isFlat() && !push->menu()")
    assert "+++ b/Libraries/ForeignScrollers/Gtk4Buttons.c" not in s["normal_patch"]

    includes(s["base"], "NSMomentaryPushInButton", "[view setBordered:bordered]", "[cell setHighlighted:highlighted]")
    normal = function(s["shared"], "sync_control")
    in_order(normal, "config->flags & NXS_CONTROL_POINTER_INPUT",
             "input->artwork = !input->checkbox && input->routed", "pulse_button(input, ready",
             "NXS_CONTROL_BORDERLESS_BUTTON) & ~NXS_CONTROL_DEFAULT_BUTTON", "base->control_sync(control, &paint)")
    assert "NXS_CONTROL_TIGER_BUTTON_FACE" not in normal
    includes(function(s["shared"], "key_control"), "NXS_KEY_ENTER", "space ? 'c' : 'k'")
    in_order(function(s["shared"], "draw_control"), "base->control_draw", "!input->artwork",
             "TIGER_BUTTON_LIGHT", "TIGER_BUTTON_DISABLED", "TIGER_BUTTON_NEUTRAL", "TIGER_BUTTON_DARK")
    in_order(function(s["gtk4_provider"], "sync_control"), "NXS_CONTROL_TIGER_BUTTON_FACE",
             "NXS_CONTROL_DEFAULT_BUTTON", "input->artwork", "input->press = config->press")
    includes(function(s["gtk4_provider"], "draw_control"),
             "input->native_button_face && !input->default_button", "TIGER_BUTTON_NEUTRAL", "TIGER_BUTTON_DARK")
    includes(s["face"], "TIGER_BUTTON_HEIGHT = 32", "TIGER_BUTTON_CAP = 20", "TIGER_BUTTON_TILE = 8")
    includes(s["extractor"], '[((', "2009, f), (2010, f)")
    assert not re.search(r"\b(?:2233|2234)\b", s["atlas"])

    return {name: {"path": str(path.relative_to(ROOT)), "sha256": digest(contents[name])}
            for name, path in paths.items()}


if __name__ == "__main__":
    for name, record in verify().items():
        print(name, record["sha256"], record["path"])
