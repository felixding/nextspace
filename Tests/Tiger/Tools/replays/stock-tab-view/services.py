"""Replay Tiger tab-item construction, delegate and accessibility routes."""
from pathlib import Path
import os,sys
HERE=Path(__file__).resolve().parent
EVIDENCE=HERE.parent
os.environ.setdefault("LIBUNICORN_PATH",str(EVIDENCE/"scroller-trace"))
sys.path[:0]=[str(EVIDENCE/"pane-caption-proof"),str(EVIDENCE/"shared-general-caption")]
from pane_keyboard import KeyboardPane, PointerPane
from inputs import keyboard_pane
from trace import dvd_inputs
from machine import f32

V="-[NSTabView {}]"
I="-[NSTabViewItem {}]"
VA="-[NSTabView(NSTabViewAccessibility) {}]"
IA="-[NSTabViewItem(NSTabViewItemAccessibility) {}]"

def pane():
    return KeyboardPane(dvd_inputs("AppKit","Foundation","CoreGraphics","libCGATS.A.dylib"),
                        keyboard_pane()[1]["NSFont"])

def check_construction(p):
    p.register(I.format("initWithIdentifier:"),I.format("_commonInit"))
    child=p.obj("NSView")
    color=p.obj("NSColor")
    identifier=p.string("pane-identity")
    item=p.obj("NSTabViewItem")
    p.fixed("NSView","alloc",child)
    p.method("NSView","init",0,lambda obj:obj)
    p.fixed("NSColor","controlColor",color)
    assert p.call(I.format("initWithIdentifier:"),item,0,identifier)[0]==item
    assert p.u32(item+4)==identifier
    assert p.string_value(p.u32(item+8))==""
    assert p.u32(item+0xc)==child and p.u32(item+0x10)==0
    assert p.u32(item+0x14)==color and p.u32(item+0x18)==0


def check_delegate(p):
    events=[]
    def note(kind,item):
        events.append((kind,p.state()[0],p.item_index(item)))
    p.write(p.view+0x84,"B",7)
    p.method("PaneDelegate","tabView:shouldSelectTabViewItem:",2,
             lambda _,_view,item:note("should",item) or p.item_index(item) not in p.veto)
    p.method("PaneDelegate","tabView:willSelectTabViewItem:",2,lambda _,_view,item:note("will",item))
    p.method("PaneDelegate","tabView:didSelectTabViewItem:",2,lambda _,_view,item:note("did",item))
    p.call(V.format("selectTabViewItem:"),p.view,0,p.items[0])
    assert events==[]
    p.veto.add(1)
    p.call(V.format("selectTabViewItem:"),p.view,0,p.items[1])
    assert events==[("should",0,1)] and p.state()[0]==0
    events.clear();p.veto.clear()
    p.call(V.format("selectTabViewItem:"),p.view,0,p.items[1])
    assert events==[("should",0,1),("will",0,1),("did",1,1)] and p.state()[0]==1


def check_tooltip(p):
    p.width=182
    p.send("_layoutTabs")
    p.register("+[NSTabView _usesToolTipsWhenTruncated]","+[NSTabView _setUsesToolTipsWhenTruncated:]",
               I.format("_resetToolTipIfNecessary"),I.format("_addToolTipRect:"),I.format("_removeToolTip"),
               V.format("_titleRectForTabViewItem:"))
    cls=p.class_address("NSTabView")
    item=p.items[0];full=p.titles[item];shown=p.string("Keyb...")
    p.method("NSTabViewItem","_displayedLabel",0,lambda _:shown)
    events=[]
    def add(_,x,y,w,h,owner,data):
        events.append(("add",tuple(map(f32,(x,y,w,h))),p.string_value(owner),data));return 71
    p.method("NSTabView","addToolTipRect:owner:userData:",6,add)
    p.method("NSTabView","removeToolTip:",1,lambda _view,tag:events.append(("remove",tag)))
    assert p.call("+[NSTabView _usesToolTipsWhenTruncated]",cls,0)[0]==1
    p.call(I.format("_resetToolTipIfNecessary"),item,0)
    assert events==[("add",(20.,7.,48.,17.),"Keyboard",0)] and p.u32(item+0x40)==71,events
    shown=full
    p.call(I.format("_resetToolTipIfNecessary"),item,0)
    assert events[-1]==("remove",71) and p.u32(item+0x40)==0
    shown=p.string("Keyb...")
    p.call("+[NSTabView _setUsesToolTipsWhenTruncated:]",cls,0,0)
    p.call(I.format("_resetToolTipIfNecessary"),item,0)
    assert len(events)==2
    p.call("+[NSTabView _setUsesToolTipsWhenTruncated:]",cls,0,1)


def check_drag_hover():
    p=PointerPane(dvd_inputs("AppKit","Foundation","CoreGraphics","libCGATS.A.dylib"),keyboard_pane()[1]["NSFont"])
    p.register(V.format("draggingEntered:"),V.format("draggingUpdated:"),V.format("_selectTabWithDraggingInfo:"))
    sender=p.obj("DragInfo");point=p.tab_center(2)
    p.method("DragInfo","draggingLocation",0,lambda _:point)
    assert p.call(V.format("draggingEntered:"),p.view,0,sender)[0]==0 and p.state()[0]==2
    point=p.tab_center(1)
    assert p.call(V.format("draggingUpdated:"),p.view,0,sender)[0]==0 and p.state()[0]==1
    point=(10.,90.)
    assert p.call(V.format("draggingUpdated:"),p.view,0,sender)[0]==0 and p.state()[0]==1


def check_selected_disabling():
    for initial,disabled,veto,expected in ((0,(),(),1),(1,(),(),2),(2,(),(),2),
                                           (0,(1,),(),2),(0,(),(1,),2),(0,(),(1,2),0)):
        p=pane()
        item=p.items[initial];messages=[]
        p.register(I.format("_setTabEnabled:"),I.format("_isTabEnabled"),V.format("_previousNextTab:loop:"))
        p.write(item+0x18,"I",p.view)
        p.method("NSTabView","selectedTabViewItem",0,lambda _:p.u32(p.view+0x54))
        p.method("NSTabView","selectNextTabViewItem:",1,lambda _,sender:messages.append(sender) or 0)
        p.call(V.format("selectTabViewItem:"),p.view,0,item)
        for index in disabled:
            p.write(p.items[index]+0x24,"B",p.read(p.items[index]+0x24,"B")[0]|8)
        p.veto.update(veto)
        p.call(I.format("_setTabEnabled:"),item,0,0)
        assert len(messages)==1
        # Replay the original method after returning from the nested send.
        p.call(V.format("selectNextTabViewItem:"),p.view,0,messages[0])
        assert p.state()[0]==expected and not p.call(I.format("_isTabEnabled"),item,0)[0]&255
    print("Verified selected-item disabling, disabled and vetoed successors, and the final tab boundary.")


def check_selected_removal():
    p=pane()
    p.call(V.format("selectTabViewItem:"),p.view,0,p.items[1])
    removed=p.items[1];previous=p.items[0];events=[]
    p.write(p.view+0x84,"B",15)
    def note(kind,item=None):
        events.append((kind,p.item_index(item),p.state()[0],len(p.items)))
    p.method("PaneDelegate","tabView:shouldSelectTabViewItem:",2,lambda _,view,item:note("should",item) or 1)
    p.method("PaneDelegate","tabView:willSelectTabViewItem:",2,lambda _,view,item:note("will",item))
    p.method("PaneDelegate","tabView:didSelectTabViewItem:",2,lambda _,view,item:note("did",item))
    p.method("PaneDelegate","tabViewDidChangeNumberOfTabViewItems:",1,lambda _,view:note("count"))
    p.call(V.format("removeTabViewItem:"),p.view,0,removed)
    assert p.u32(p.view+0x54)==previous and p.u32(removed+0x18)==0
    assert events==[("should",0,1,3),("will",0,1,3),("did",0,0,3),("count",None,0,2)],events

    # Intel AppKit can leave the just-removed item selected if the delegate
    # vetoes its replacement. Keep this observation in the original receipt.
    p=pane();p.call(V.format("selectTabViewItem:"),p.view,0,p.items[1]);removed=p.items[1]
    p.veto.add(0);p.call(V.format("removeTabViewItem:"),p.view,0,removed)
    assert p.u32(p.view+0x54)==removed and removed not in p.items and p.u32(removed+0x18)==0


def check_accessible_focus():
    p=pane()
    p.register(VA.format("accessibilityFocusedAttribute"),VA.format("accessibilityIsFocusedAttributeSettable"),
               VA.format("accessibilityFocusedUIElement"),IA.format("accessibilitySetFocusedAttribute:"),
               IA.format("accessibilityIsFocusedAttributeSettable"),I.format("tabView"),V.format("acceptsFirstResponder"))
    numbers={}
    def number(_,value):
        obj=p.obj("NSNumber");numbers[obj]=bool(value);return obj
    p.method("NSNumber","numberWithBool:",1,number,"+")
    p.method("NSNumber","self",0,lambda cls:cls,"+")
    p.method("NSNumber","isKindOfClass:",1,lambda obj,cls:obj in numbers and cls==p.class_address("NSNumber"))
    p.method("NSNumber","boolValue",0,lambda obj:numbers[obj])
    p.method("NSTabView","indexOfTabViewItem:",1,lambda _,item:p.items.index(item))
    p.method("NSTabView","_hasTabs",0,lambda _:1)
    p.method("NSTabViewItem","accessibilityFocusedUIElement",0,lambda item:item)
    def make_first(_,view):
        assert view==p.view
        if p.responder!=view:
            p.responder=view
            p.write(view+0x8c,"I",p.u32(view+0x54))
        return 1
    p.method("NSWindow","makeFirstResponder:",1,make_first)
    truth=number(None,True)
    assert p.call(VA.format("accessibilityIsFocusedAttributeSettable"),p.view,0)[0]==0
    assert p.call(IA.format("accessibilityIsFocusedAttributeSettable"),p.items[1],0)[0]==1
    p.veto.add(1)
    p.call(IA.format("accessibilitySetFocusedAttribute:"),p.items[1],0,truth)
    assert p.state()==(0,1) and p.pending==.5 and p.responder==p.view
    assert not numbers[p.call(VA.format("accessibilityFocusedAttribute"),p.view,0)[0]]
    assert p.call(VA.format("accessibilityFocusedUIElement"),p.view,0)[0]==p.items[1]
    p.advance(.499);assert p.state()==(0,1)
    p.advance(.5);assert p.state()==(0,1) and p.switches==[]
    p.veto.clear();p.enhanced_ui=True
    p.write(p.items[2]+0x24,"B",p.read(p.items[2]+0x24,"B")[0]|8)
    p.call(IA.format("accessibilitySetFocusedAttribute:"),p.items[2],0,truth)
    assert p.state()==(0,2) and p.pending is None and p.accessible_focus[-1]==2
    assert p.call(VA.format("accessibilityFocusedUIElement"),p.view,0)[0]==p.items[2]
    p.key_window=False
    assert p.send("_hasKeyboardFocus")[0]&0xff==1,(p.responder,p.view,p.send("_hasKeyboardFocus"))
    assert p.call(VA.format("accessibilityFocusedUIElement"),p.view,0)[0]==p.items[2]


def verify():
    p=pane();check_construction(p);check_delegate(p)
    check_drag_hover()
    check_tooltip(pane())
    check_selected_disabling()
    check_selected_removal()
    check_accessible_focus()
    p=pane()
    for class_name,name in (("NSTabView","menuForEvent:"),("NSTabView","rightMouseDown:"),
                            ("NSTabViewItem","menu"),("NSTabViewItem","menuForEvent:")):
        assert f"-[{class_name} {name}]" not in p.app.symbols
    p.register("-[NSView menuForEvent:]")
    menu=p.obj("NSMenu")
    event=p.obj("NSEvent")
    for supplied in (0,menu):
        p.fixed("NSTabView","menu",supplied,"-")
        assert p.call("-[NSView menuForEvent:]",p.view,0,event)[0]==supplied

    # Install the original exported AX constants in the dynamic link slots.
    for symbol,value in (("_NSAccessibilityTabGroupRole","AXTabGroup"),
                         ("_NSAccessibilityRadioButtonRole","AXRadioButton"),
                         ("_NSAccessibilityPressAction","AXPress")):
        slot=p.reserve(4);p.write(slot,"I",p.string(value));p.global_pointer(symbol,slot)
    p.register(VA.format("accessibilityRoleAttribute"),IA.format("accessibilityRoleAttribute"),
               IA.format("accessibilityValueAttribute"),IA.format("accessibilityEnabledAttribute"),
               IA.format("accessibilityPerformAction:"),IA.format("accessibilityIsValueAttributeSettable"),
               I.format("tabView"),V.format("selectedTabViewItem"))
    numbers={}
    def number(_,value):
        obj=p.obj("NSNumber");numbers[obj]=bool(value);return obj
    for selector in ("numberWithBool:","numberWithInt:","numberWithInteger:"):
        p.method("NSNumber",selector,1,number,"+")
    p.method("NSString","isEqualToString:",1,lambda a,b:p.string_value(a)==p.string_value(b))
    p.method("NSString","isEqual:",1,lambda a,b:p.string_value(a)==p.string_value(b))
    assert p.string_value(p.call(VA.format("accessibilityRoleAttribute"),p.view,0)[0])=="AXTabGroup"
    for i,item in enumerate(p.items):
        assert p.string_value(p.call(IA.format("accessibilityRoleAttribute"),item,0)[0])=="AXRadioButton"
        assert numbers[p.call(IA.format("accessibilityValueAttribute"),item,0)[0]]==(i==0)
        assert numbers[p.call(IA.format("accessibilityEnabledAttribute"),item,0)[0]]
        assert p.call(IA.format("accessibilityIsValueAttributeSettable"),item,0)[0]==0
    action=p.string("AXPress")
    p.call(IA.format("accessibilityPerformAction:"),p.items[1],0,action)
    assert p.state()[0]==1
    p.write(p.items[2]+0x24,"B",p.read(p.items[2]+0x24,"B")[0]|8)
    # Original AXEnabled is always true for a tab item, even if its
    # private disabled bit rejects Press through the tab view.
    assert numbers[p.call(IA.format("accessibilityEnabledAttribute"),p.items[2],0)[0]]
    p.call(IA.format("accessibilityPerformAction:"),p.items[2],0,action)
    assert p.state()[0]==1
    print("Verified stock item construction, delegate ordering and veto, selected-item removal, truncated-title tooltip registration and removal, drag-over selection, inherited context menu and AXTabGroup/AXRadioButton selected, always-enabled AX attribute, focus navigation and guarded Press routes.")
    return True

if __name__=="__main__":
    verify()
