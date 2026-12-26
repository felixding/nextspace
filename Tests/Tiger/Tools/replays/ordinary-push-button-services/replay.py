"""Replay Intel Tiger's ordinary NSButton service paths against the read-only DVD."""
from pathlib import Path
import json
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.with_name("ordinary-push-button-reference")))

from events import Events
from original import alert_cells, dvd_inputs
from push_replay import word


class Services(Events):
    def __init__(self):
        self.observing = True
        super().__init__(dvd_inputs())
        self.collections = {}
        self.cell_menu = self.view_menu = self.tip = 0
        self.enable("NSButtonCell", "accessibilityRoleAttribute", "accessibilityActionNames",
                    "accessibilityAttributeNames", "accessibilityPerformAction:",
                    "accessibilityIsValueAttributeSettable", "accessibilityTitleAttribute",
                    "setIntValue:", "setObjectValue:", "setImage:", "setAlternateImage:",
                    "_setButtonImageSource:",
                    "init", "initTextCell:", "_convertToText:", "setStringValue:", "_setAltContents:",
                    "_canBecomeDefaultButtonCell", "_setDefaultButtonIndicatorNeedsDisplay")
        for selector in ("init", "_convertToText:"):
            self.methods["-", "NSActionCell", selector] = self.app.symbols[f"-[NSCell {selector}]"]
        self.on("NSFont", "messageFontOfSize:", 1, lambda *_: self.font, "+")
        self.enable("NSCell", "_formatObjectValue:invalid:", "menuForEvent:inRect:ofView:")
        self.on("NSString", "localizedStringWithFormat:", 2, lambda _, fmt, value: value, "+")
        self.on("NSString", "respondsToSelector:", 1, lambda _, sel: self.cstring(sel) == "intValue")
        self.on("NSString", "intValue", 0, lambda obj: int(self.string_value(obj) or "0"))
        self.methods["-", "NSActionCell", "accessibilityActionNames"] = self.app.symbols[
            "-[NSCell(NSCellAccessibility) accessibilityActionNames]"]
        self.on("NSActionCell", "accessibilityAttributeNames", 0,
                lambda _: self.array(self.string("AXValue"), self.string("AXEnabled")))
        for selector in ("acceptsFirstResponder", "menuForEvent:"):
            self.methods["-", "NSButton", selector] = self.app.symbols[f"-[NSControl {selector}]"]
        for selector in ("canBecomeKeyView", "_allowsContextMenus", "toolTip", "setToolTip:"):
            self.methods["-", "NSButton", selector] = self.app.symbols[f"-[NSView {selector}]"]
        self.methods["+", "NSButton", "defaultMenu"] = self.app.symbols["+[NSView defaultMenu]"]
        self.enable("NSWindow", "setDefaultButtonCell:", "_setDefaultButtonCell:",
                    "disableKeyEquivalentForDefaultButtonCell",
                    "enableKeyEquivalentForDefaultButtonCell")
        self.enable("NSButton", "validateUserInterfaceItem:")
        self.on("NSComboBoxCell", "self", 0, lambda cls: cls, "+")
        self.on("NSButton", "class", 0, lambda _: self.classes["NSButton"])
        self.on("NSButton", "isKindOfClass:", 1, lambda _, cls: self.class_names[cls] in
                ("NSView", "NSControl", "NSButton"))
        self.on("NSButton", "accessibilityIsSingleCelled", 0, lambda _: 1, "+")
        self.on("NSButton", "respondsToSelector:", 1, self.responds)
        self.on("NSButton", "respondsToSelector:", 1, self.responds, "+")
        self.on("NSButton", "menu", 0, lambda _: self.view_menu)
        self.on("NSButtonCell", "stringValue", 0, lambda _: self.attributes[self.attrib])
        self.on("NSButtonCell", "menu", 0, lambda _: self.cell_menu)
        self.on("NSButton", "isHiddenOrHasHiddenAncestor", 0, lambda _: self.hidden)
        self.on("NSWindow", "_selectAnyValidResponderOverride", 0, lambda _: 0)
        for selector in ("_lockViewHierarchyForModification", "_unlockViewHierarchyForModification"):
            self.on("NSWindow", selector, 0, lambda _: 0)
        for selector in ("_addHeartBeatClientView:", "_removeHeartBeartClientView:"):
            self.on("NSWindow", selector, 1, lambda _, view, selector=selector:
                    self.transfer.append((selector, view == self.view)))
        self.functions["__IsFullTabbingEnabled"] = (0, lambda: int(self.full_keyboard_access))
        self.on("NSButton", "needsPanelToBecomeKey", 0, lambda _: 0)
        self.on("NSButtonCell", "accessibilityPostNotification:", 1,
                lambda _, name: self.transfer.append(("notification", self.string_value(name))))
        self.hook("-[NSButtonCell _setNeedsStateUpdate:]",
                  lambda *_: self.transfer.append(("state-update", self.args(3)[2] == self.view)))
        self.on("NSArray", "array", 0, lambda _: self.array(), "+")
        self.on("NSArray", "alloc", 0, lambda _: self.array(), "+")
        self.on("NSArray", "initWithArray:", 1, lambda _, arr: self.array(*self.collections[arr]))
        self.on("NSArray", "arrayWithObject:", 1, lambda _, item: self.array(item), "+")
        self.on("NSArray", "arrayByAddingObject:", 1, lambda arr, item: self.array(*self.collections[arr], item))
        self.on("NSArray", "mutableCopy", 0, lambda arr: self.array(*self.collections[arr]))
        self.on("NSArray", "arrayWithArray:", 1, lambda _, arr: self.array(*self.collections[arr]), "+")
        self.on("NSArray", "removeObject:", 1, self.remove_from_array)
        self.on("NSArray", "addObject:", 1, lambda arr, item: self.collections[arr].append(item))
        self.on("NSArray", "indexOfObject:", 1, self.index_in_array)
        self.on("NSButtonCell", "_bindingAdaptor", 0, lambda _: 0)
        self.on("NSCell", "isSelectable", 0, lambda _: 0)
        self.on("NSCell", "type", 0, lambda _: 1)
        self.on("NSToolTipManager", "sharedToolTipManager", 0, lambda _: self.obj("NSToolTipManager"), "+")
        self.on("NSToolTipManager", "setToolTip:forView:cell:", 3, self.set_tip)
        self.on("NSToolTipManager", "toolTipForView:cell:", 2,
                lambda _, view, cell: self.tip if (view, cell) == (self.view, 0) else 0)
        self.on("NSButton", "_bindingAdaptor", 0, lambda _: self.binding)
        self.on("FixtureBinding", "objectDidTriggerAction:", 1,
                lambda _, view: self.transfer.append(("binding", view == self.view)))
        self.on("NSApplication", "sendAction:to:from:", 3, self.deliver)
        self.on("NSApplication", "_isRunningModal", 0, lambda _: 0)
        self.on("NSApplication", "isSpeaking", 0, lambda _: self.speaking)
        self.on("FixtureItem", "title", 0, lambda _: self.speech_title)
        self.on("FixtureItem", "action", 0, lambda _: self.selector(self.callback))
        for key, val in {
            "PressAction": "AXPress", "ShowMenuAction": "AXShowMenu", "ButtonRole": "AXButton",
            "ValueAttribute": "AXValue", "TitleAttribute": "AXTitle",
            "ValueChangedNotification": "AXValueChanged",
        }.items():
            name = "_NSAccessibility" + key
            ptr = self.reserve(4)
            self.write(ptr, "I", self.string(val))
            self.global_pointer(name, ptr)

    def at(self, symbol, callback):
        if symbol == "_NSAccessibilityIsAnyNotificationObserved":
            callback = lambda: self.ret(int(self.observing))
        super().at(symbol, callback)

    def invoke(self, symbol, owner, *args):
        selector = symbol.rsplit(" ", 1)[1][:-1]
        return self.call(symbol, owner, self.selector(selector), *args)[0]

    def responds(self, owner, selector):
        name = self.cstring(selector)
        if owner == self.classes["NSButton"]:
            return name == "accessibilityIsSingleCelled"
        return name in ("performClick:", "sendAction:to:")

    def array(self, *items):
        array = self.obj("NSArray")
        self.collections[array] = list(items)
        return array

    def remove_from_array(self, arr, item):
        value = self.string_value(item)
        self.collections[arr] = [entry for entry in self.collections[arr] if self.string_value(entry) != value]

    def index_in_array(self, arr, item):
        collection = self.collections[arr]
        return collection.index(item) if item in collection else 0x7fffffff

    def strings(self, array):
        return [self.string_value(item) for item in self.collections[array]]

    def set_tip(self, _, tip, view, cell):
        assert (view, cell) == (self.view, 0)
        self.tip = tip

    def deliver(self, _, action, target, view):
        assert (self.cstring(action), view) == (self.callback, self.view)
        self.transfer.append(("application-dispatch", target == self.owner, self.held()))
        return target == self.owner


def verify():
    m = Services()
    cell, view = m.cell, m.view
    row = alert_cells()["Cancel"]
    ax = "NSButtonCell(NSButtonCellAccessibility)"

    def query(selector, *args):
        return m.invoke(f"-[{ax} {selector}]", cell, *args)

    def prepare(**options):
        m.prepare(row, **options)
        m.event_setup("buttonPressed:")

    def transfer_names():
        return [event[0] for event in m.transfer]

    prepare()
    m.cpu.mem_write(cell, bytes(256))
    assert m.entry("NSButtonCell", "init")[0] == cell
    constructor = (
        m.entry("NSButtonCell", "_buttonType")[0], m.entry("NSButtonCell", "bezelStyle")[0],
        m.invoke("-[NSCell isEnabled]", cell) & 255, m.invoke("-[NSCell isBordered]", cell) & 255,
        m.invoke("-[NSCell state]", cell),
    )
    assert constructor == (7, 0, 1, 0, 1), constructor

    prepare()
    assert m.string_value(query("accessibilityRoleAttribute")) == "AXButton"
    assert not query("accessibilityIsValueAttributeSettable")
    assert m.string_value(query("accessibilityTitleAttribute")) == "Cancel"
    attributes = m.strings(query("accessibilityAttributeNames"))
    assert "AXTitle" in attributes and "AXValue" not in attributes
    actions = m.strings(query("accessibilityActionNames"))
    assert actions == ["AXPress"]
    m.methods["-", "NSButton", "sendAction:to:"] = m.app.symbols["-[NSControl sendAction:to:]"]
    m.binding = m.obj("FixtureBinding")
    click_paths = {}
    for enabled in (True, False):
        for source in ("accessibility", "programmatic"):
            prepare(enabled=enabled)
            if source == "accessibility":
                query("accessibilityPerformAction:", m.string("AXPress"))
            else:
                m.invoke("-[NSControl performClick:]", view, 0)
            names = transfer_names()
            assert names.count("application-dispatch") == int(enabled)
            assert names.count("binding") == int(enabled)
            if enabled:
                assert names.index("flush") < names.index("binding") < names.index("application-dispatch")
                assert ("application-dispatch", True, True) in m.transfer
            assert not m.held()
            click_paths[f"{source}/{enabled}"] = names

    prepare()
    values = []
    for selector, value in (("setState:", 1), ("setIntValue:", 1), ("setIntValue:", 0),
                            ("setObjectValue:", 0), ("setState:", -1)):
        before = len(m.transfer)
        m.invoke(f"-[NSButtonCell {selector}]", cell, value & 0xffffffff)
        state = m.invoke("-[NSCell state]", cell)
        values.append((selector, state, transfer_names()[before:]))
    assert [value for _, value, _ in values] == [1, 1, 0, 0, 1], values
    assert [bool(events) for _, _, events in values] == [True, False, True, False, True], values
    assert all(name == "state-update" for _, _, events in values for name in events), values

    prepare()
    assert not m.invoke("+[NSView defaultMenu]", m.classes["NSButton"])
    m.hidden = False
    m.full_keyboard_access = True
    focus = m.invoke("-[NSView canBecomeKeyView]", view) & 255
    m.full_keyboard_access = False
    restricted_focus = m.invoke("-[NSView canBecomeKeyView]", view) & 255
    m.full_keyboard_access = True
    prepare(enabled=False)
    disabled_focus = m.invoke("-[NSView canBecomeKeyView]", view) & 255
    assert (focus, restricted_focus, disabled_focus) == (1, 0, 0)
    assert m.strings(query("accessibilityActionNames")) == ["AXPress"]

    prepare()
    assert m.invoke("-[NSView _allowsContextMenus]", view) == 1
    assert not m.invoke("-[NSControl menuForEvent:]", view, m.event)
    m.view_menu = m.obj("NSMenu")
    assert m.invoke("-[NSControl menuForEvent:]", view, m.event) == m.view_menu
    assert m.strings(query("accessibilityActionNames")) == ["AXShowMenu", "AXPress"]
    m.cell_menu = m.obj("NSMenu")
    assert m.invoke("-[NSControl menuForEvent:]", view, m.event) == m.cell_menu

    assert not m.invoke("-[NSView toolTip]", view)
    tip = m.string("Close this window")
    m.invoke("-[NSView setToolTip:]", view, tip)
    assert m.invoke("-[NSView toolTip]", view) == tip
    m.invoke("-[NSView setToolTip:]", view, 0)
    assert not m.invoke("-[NSView toolTip]", view)

    prepare()
    m.write(m.window + 0x78, "I", 0)
    ordinary_focus_default_eligible = m.entry("NSButtonCell", "_canBecomeDefaultButtonCell")[0] & 255
    assert ordinary_focus_default_eligible == 1
    m.invoke("-[NSWindow setDefaultButtonCell:]", m.window, cell)
    assert m.u32(m.window + 0x78) == cell
    promoted = m.string_value(m.entry("NSButtonCell", "keyEquivalent")[0])
    assert promoted == "\r", repr(promoted)
    m.invoke("-[NSWindow setDefaultButtonCell:]", m.window, 0)
    assert m.u32(m.window + 0x78) == 0
    demoted = m.string_value(m.entry("NSButtonCell", "keyEquivalent")[0])
    assert demoted == "", repr(demoted)

    item = m.obj("FixtureItem")
    m.callback = "buttonPressed:"
    assert m.invoke("-[NSButton validateUserInterfaceItem:]", view, item) & 255

    prepare()
    constructor_setters = {}
    m.on("NSControl", "initWithFrame:", 4, lambda obj, *_: obj)
    for selector in ("setAction:", "setTarget:", "setEnabled:"):
        m.on("NSButtonCell", selector, 1, lambda _, value, selector=selector:
             constructor_setters.__setitem__(selector, value))
    assert m.invoke("-[NSButton initWithFrame:]", view, *map(word, m.bounds)) == view
    assert constructor_setters == {"setAction:": 0, "setEnabled:": 1, "setTarget:": 0}
    assert m.string_value(m.entry("NSButtonCell", "keyEquivalent")[0]) == ""
    return {"cell_constructor_type_bezel_enabled_bordered_state": constructor,
            "button_constructor_initial_setters": constructor_setters,
            "AX_role": "AXButton", "AX_attributes": attributes, "AX_actions": actions,
            "click_paths": click_paths, "value_sets": values,
            "key_traversal": {"enabled_full": bool(focus), "enabled_restricted": bool(restricted_focus),
                              "disabled_full": bool(disabled_focus)},
            "menu": ["empty by default", "app view menu", "app cell menu takes precedence"],
            "tooltip": "inherited NSView tooltip manager, set/get/clear",
            "ordinary_focus_default_eligible": bool(ordinary_focus_default_eligible),
            "default_equivalents_after_promotion_and_demotion": [promoted, demoted],
            "ordinary_command_validation": "accepts the application action selector"}


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2))
