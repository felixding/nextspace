"""Replay the stock Intel 8H1619 AppKit disclosure button and outline routes.

Only the private reference process opens the original binary and optical
resources. The returned observations describe original drawing and geometry.
"""
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import json
import math
import plistlib
import re
import struct
import sys

EVIDENCE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(EVIDENCE / name) for name in (
    'ordinary-push-button-services', 'ordinary-push-button-reference', 'checkbox-draw-trace')]
from replay import Services
from original import DVD, TigerDVD
from appkit import art, f32, word
from machine import Machine
from trace import dvd_inputs


@lru_cache(maxsize=1)
def disclosure_archive():
    """VoiceOver Utility's shipped plain disclosure button."""
    name = 'Applications/Utilities/VoiceOver Utility.app/Contents/Resources/English.lproj/VoiceOverOptions.nib/keyedobjects.nib'
    with DVD.open('rb') as stream:
        dvd = TigerDVD(stream)
        raw = dvd.fork(dvd.entries[name])
    assert sha256(raw).hexdigest() == 'a506a6cab55bdeba3df07a62b4848b029a184f0e79ebed7d8bd6e45168a52ac7'
    objects = plistlib.loads(raw)['$objects']

    def get(value):
        return objects[value.data] if isinstance(value, plistlib.UID) else value

    def decode(value):
        value = get(value)
        if not isinstance(value, dict):
            return value
        kind = get(value['$class'])['$classname']
        if kind in ('NSString', 'NSMutableString'):
            return get(value['NS.string'])
        assert kind == 'NSFont', kind
        return {'class': kind, **{k: get(v) for k, v in value.items() if k != '$class'}}

    cell = objects[326]
    view = get(cell['NSControlView'])
    assert get(view['NSCell']) is cell and get(cell['$class'])['$classname'] == 'NSButtonCell'
    assert get(view['$class'])['$classname'] == 'NSButton' and view['NSEnabled']
    fields = {k: decode(v) for k, v in cell.items() if k not in ('$class', 'NSControlView')}
    frame = tuple(map(float, re.findall(r'[-\d.]+', get(view['NSFrame']))))
    assert fields['NSButtonFlags2'] == 5 and fields['NSContents'] == '' and frame == (20., 284., 13., 13.)
    return {'fields': fields, 'frame': frame}


class Disclosure(Services):
    def __init__(self):
        super().__init__()
        self.enable('NSButtonCell', 'setBezelStyle:', 'setButtonType:', 'setBordered:',
                    'setShowsStateBy:', 'setHighlightsBy:', '_setButtonType:adjustingImage:',
                    'accessibilityValueAttribute','image','alternateImage')
        self.enable('NSCell', 'setControlSize:', 'setControlTint:', 'state', 'isBordered', 'isEnabled', 'setAlignment:')
        self.enable('NSButtonImageSource', '_initWithThemeType:', 'imageForState:',
                    '_findButtonImageForState:', 'useDisabledEffectForState:',
                    'useHighlightEffectForState:', 'focusRingImageForState:', 'isBorderedForState:',
                    '_scanImages','hasImageWithAlpha')
        self.register('+[_NSButtonImage image:focus:]')
        for key, value in (('CheckBoxRole', 'AXCheckBox'), ('UnknownRole', 'AXUnknown')):
            slot = self.reserve(4)
            self.write(slot, 'I', self.string(value))
            self.global_pointer('_NSAccessibility'+key, slot)
        self.numbers = {}
        self.on('NSNumber', 'numberWithInt:', 1, self.number, '+')
        self.on('NSNumber', 'numberWithBool:', 1, self.number, '+')
        self.on('NSNumber', 'numberWithInteger:', 1, self.number, '+')
        self.dictionaries = {}
        self.on('NSMutableDictionary', 'dictionaryWithCapacity:', 1, self.dictionary, '+')
        self.on('NSMutableDictionary', 'setObject:forKey:', 2, self.set_item)
        self.on('NSMutableDictionary', 'objectForKey:', 1,
                lambda obj, key: self.dictionaries[obj].get(self.string_value(key), 0))
        self.on('NSMutableDictionary', 'count', 0, lambda obj:len(self.dictionaries[obj]))
        self.on('NSMutableDictionary', 'getObjects:', 1, self.get_items)
        self.on('_NSButtonImage', 'alloc', 0, lambda _:self.obj('_NSButtonImage'), '+')
        self.on('NSImage','_asIconHasAlpha',0,lambda obj:1)
        self.on('NSMutableString', 'stringWithCapacity:', 1, lambda *_: self.string(''), '+')
        self.on('NSString', 'appendFormat:', 1, self.append_format)
        self.on('NSString', 'replaceCharactersInRange:withString:', 3, self.replace_string)
        self.outline = self.obj('NSButtonImageSource')
        self.on('NSButtonImageSource','buttonImageSourceWithName:',1,self.named_source,'+')

    def number(self, _, value):
        result = self.obj('NSNumber')
        self.numbers[result] = value
        return result

    def dictionary(self, *_):
        obj = self.obj('NSMutableDictionary')
        self.dictionaries[obj] = {}
        return obj

    def set_item(self, obj, value, key):
        self.dictionaries[obj][self.string_value(key)] = value

    def get_items(self, obj, destination):
        values = list(self.dictionaries[obj].values())
        self.write(destination, f'{len(values)}I', *values)

    def named_source(self, _, name):
        value=self.string_value(name)
        if value=='NSTriangleRight':return self.outline
        return self.source if value=='NSSwitch' else 0

    def assign_string(self, obj, value):
        data = value.encode('utf-16le')
        buffer = self.reserve(len(data)+2)
        self.cpu.mem_write(buffer, data+b'\0\0')
        self.cfstring[obj] = buffer, len(data)//2

    def append_format(self, obj, fmt):
        value = self.string_value(fmt)
        assert value == '%c%c%c', value
        self.assign_string(obj, self.string_value(obj)+''.join(map(chr, self.args(3, 3))))

    def replace_string(self, obj, start, count, replacement):
        value = self.string_value(obj)
        self.assign_string(obj, value[:start]+self.string_value(replacement)+value[start+count:])

    def configure(self, style, size=0, tint=1, active=True, enabled=True,
                  expanded=False, held=False, focused=False, width=None, height=None,
                  button_type=1, archive=False, flipped=True):
        w, h = (13, 13) if style == 5 else (29, 26)
        self.prepare(disclosure_archive(), width=width if width is not None else w,
                     height=height if height is not None else h, tint=tint, key=active,
                     enabled=enabled, held=held, focus=focused, title=' ', title_metrics=(0., 0.))
        # The original nib's title is empty. The existing host service uses a
        # nonempty stand-in to select its metrics before receiving that title.
        self.attributes[self.attrib] = self.string('')
        self.event_setup('toggle:')
        self.hidden=False;self.full_keyboard_access=True
        self.cell_menu=self.view_menu=0
        self.entry('NSButtonCell', 'setBezelStyle:', style)
        if not archive:
            self.entry('NSButtonCell', 'setButtonType:', button_type)
        self.call('-[NSCell setControlSize:]', self.cell, 0, size)
        self.call('-[NSButtonCell setState:]', self.cell, 0, int(expanded))
        self.flipped = flipped
        self.reset_recording()
        self.event_setup('toggle:')

    def state(self):
        return self.call('-[NSCell state]', self.cell, 0)[0]

    def natural_size(self):
        return tuple(map(f32, self.entry('NSButtonCell', 'cellSizeForBounds:', *self.bounds)))

    def outline_source(self):
        self.call('-[NSButtonImageSource(NSButtonImageSource_Private) _initWithThemeType:]',
                  self.outline, 0, 13)
        return self.dictionaries[self.u32(self.outline+4)]

    def outline_image(self, expanded, held=False, enabled=True, inside=True, mixed=False):
        state = -1 if mixed else int(expanded)
        flags = (int(inside) << 16) | (int(held) << 8) | int(enabled)
        ref = self.call('-[NSButtonImageSource imageForState:]', self.outline, 0,
                        state & 0xffffffff, flags)[0]
        return self.image_refs[ref]

    def draw_outline(self, width, height, expanded=False, held=False, enabled=True):
        self.configure(5,expanded=expanded,held=held,enabled=enabled)
        self.entry('NSButtonCell','setBezelStyle:',0)
        # Reproduce the original stock outline image cell's no-title image
        # position and its native switch configuration with the supplied source.
        self.write(self.cell+0x3a,'B',0x40)
        self.entry('NSButtonCell','_setButtonImageSource:',self.outline)
        self.entry('NSButtonCell','_setButtonType:adjustingImage:',3,0)
        self.write(self.cell+0x3a,'B',0x40)
        self.entry('NSButtonCell','setBordered:',0)
        self.reset_recording()
        self.entry('NSButtonCell','drawWithFrame:inView:',0.,0.,float(width),float(height),self.view)
        assert len(self.ops)==1 and self.ops[0][0]=='image',self.ops
        return self.ops[0]


class OutlineGeometry(Machine):
    """The native row-entry, column and intercell-spacing layout service."""
    def __init__(self):
        super().__init__(dvd_inputs('AppKit', 'Foundation'))
        assert sha256(self.app.data).hexdigest() == '163799728e45c77c58f376812b4c8d8ff0e187e70d4ee7a3215b7184f2f5c7a8'
        self.view = self.obj('NSOutlineView', 0x200)
        self.column = self.obj('NSTableColumn')
        self.columns = self.obj('NSArray')
        self.row = self.obj('NSOutlineRowEntry')
        self.rect = self.reserve()
        self.zero = self.reserve()
        self.global_pointer('_NSZeroRect', self.zero)
        self.write(self.view+0xfc, 'I', self.column)
        self.write(self.view+0x64, 'I', self.columns)
        self.handlers.update({
            ('-', 'NSOutlineView', 'numberOfRows'): (0, lambda _: 3),
            ('-', 'NSOutlineView', 'numberOfColumns'): (0, lambda _: 2),
            ('-', 'NSTableColumn', 'width'): (0, lambda _: self.width),
            ('-', 'NSOutlineView', '_uncachedRectHeightOfRow:'): (1, lambda *_: self.row_height+self.spacing),
            ('-', 'NSArray', 'indexOfObject:'): (1, lambda *_: 1),
            ('-', 'NSArray', 'objectAtIndex:'): (1, lambda _,i: self.column if i==1 else 0),
            ('-', 'NSOutlineView', '_locationOfColumn:'): (1, lambda *_: self.column_x),
            ('-', 'NSOutlineView', '_locationOfRow:'): (1, lambda _, i: self.row_y+i*(self.row_height+self.spacing)),
            ('-', 'NSOutlineView', '_rowEntryForRow:requiredRowEntryLoadMask:'): (2, lambda *_: self.row),
        })
        self.functions['_NSIsEmptyRect'] = (4, lambda x,y,w,h: int(f32(w)<=0 or f32(h)<=0))
        self.functions['_floor'] = (2, lambda lo,hi: float(math.floor(struct.unpack('<d',struct.pack('<II',lo,hi))[0])))

    def frame(self, index=0, level=0, indentation=16, follows=True,
              row_height=17., spacing=2., column_width=130., column_x=40., row_y=0.):
        self.width, self.row_height, self.spacing = column_width, row_height, spacing
        self.column_x, self.row_y = column_x, row_y
        self.write(self.row+0x10, 'h', level)
        self.write(self.view+0x101, 'B', int(follows))
        self.write(self.view+0x104, 'I', indentation)
        self.write(self.view+0x78, 'f', spacing)
        self.write(self.view+0x74, 'f', 3.)
        self.call('-[NSOutlineView _frameOfOutlineCellAtRow:]', self.rect, self.view, 0, index)
        return self.read(self.rect, '4f')

    def content(self,index):
        self.call('-[NSOutlineView frameOfCellAtColumn:row:]',self.rect,self.view,0,1,index)
        return self.read(self.rect,'4f')


class OutlineServices(OutlineGeometry):
    def __init__(self):
        super().__init__()
        self.tracker=self.obj('NSMouseTracker')
        self.event=self.obj('NSEvent')
        self.cell=self.obj('NSButtonCell')
        self.item=self.obj('Item')
        self.selection=self.obj('NSArray')
        self.axrow=self.obj('NSOutlineRow')
        self.write(self.axrow+4,'2I',self.view,0)
        self.write(self.view+0x140,'I',self.cell)
        self.write(self.row+0xc,'I',self.item)
        self.point=(6.,7.);self.modifier=0;self.expanded=False;self.expandable=True
        self.enabled=True;self.flags=[];self.messages=[];self.numbers={};self.key=''
        self.mark=(2.,1.,12.,17.)
        self.functions.update({'_NSPointInRect':(6,lambda x,y,a,b,w,h:
            int(f32(a)<=f32(x)<f32(a)+f32(w) and f32(b)<=f32(y)<f32(b)+f32(h))),
            '_CFRelease':(1,lambda _:0),
            '_class_getInstanceMethod':(2,lambda *_:self.cell),
            '_method_getImplementation':(1,lambda *_:self.cell)})
        self.handlers.update({
            ('-', 'NSOutlineView','visibleRect'):(0,lambda _:(0.,0.,160.,60.)),
            ('-', 'NSOutlineView','rowAtPoint:'):(2,lambda _,x,y:0 if 0<=f32(y)<20 else 1),
            ('-', 'NSOutlineView','columnAtPoint:'):(2,lambda _,x,y:0 if 0<=f32(x)<160 else -1),
            ('-', 'NSOutlineView','_frameOfOutlineCellAtRow:'):(1,lambda *_:self.mark),
            ('-', 'NSOutlineView','_sendDelegateWillDisplayOutlineCell:inOutlineTableColumnAtRow:'):(2,lambda *_:0),
            ('-', 'NSOutlineView','_highlightOutlineCell:highlight:withFrame:inView:'):(7,self.highlight),
            ('-', 'NSOutlineView','_endMyEditing'):(0,lambda _:self.messages.append('end-editing')),
            ('-', 'NSOutlineView','_doUserExpandOrCollapseOfItem:isExpand:optionKeyWasDown:'):(3,self.toggle),
            ('-', 'NSOutlineView','itemAtRow:'):(1,lambda *_:self.item),
            ('-', 'NSOutlineView','levelForRow:'):(1,lambda *_:2),
            ('-', 'NSOutlineView','isItemExpanded:'):(1,lambda *_:int(self.expanded)),
            ('-', 'NSOutlineView','isExpandable:'):(1,lambda *_:int(self.expandable)),
            ('-', 'NSOutlineView','expandItem:'):(1,lambda _,item:self.toggle(None,item,1,0)),
            ('-', 'NSOutlineView','collapseItem:'):(1,lambda _,item:self.toggle(None,item,0,0)),
            ('-', 'NSOutlineView','class'):(0,lambda _:self.outline_class),
            ('+', 'NSOutlineView','class'):(0,lambda cls:cls),
            ('-', 'NSOutlineView','_createSelectedRowEntriesArrayIncludingExpandable:includingUnexpandable:withCurrentExpandState:'):(3,self.selected),
            ('-', 'NSOutlineView','_batchExpandItemsWithItemEntries:expandChildren:'):(2,lambda _,items,recursive:self.batch(items,1,recursive)),
            ('-', 'NSOutlineView','_batchCollapseItemsWithItemEntries:collapseChildren:'):(2,lambda _,items,recursive:self.batch(items,0,recursive)),
            ('-', 'NSMouseTracker','currentPoint'):(0,lambda _:self.point),
            ('-', 'NSButtonCell','isEnabled'):(0,lambda _:int(self.enabled)),
            ('-', 'NSButtonCell','setState:'):(1,lambda _,value:self.messages.append(('state',value))),
            ('-', 'NSEvent','modifierFlags'):(0,lambda _:self.modifier),
            ('-', 'NSEvent','charactersIgnoringModifiers'):(0,lambda _:self.string(self.key)),
            ('-', 'NSString','length'):(0,lambda obj:len(self.string_value(obj))),
            ('-', 'NSString','characterAtIndex:'):(1,lambda obj,index:ord(self.string_value(obj)[index])),
            ('+', 'NSNumber','self'):(0,lambda cls:cls),
            ('+', 'NSNumber','numberWithBool:'):(1,self.number),
            ('+', 'NSNumber','numberWithInt:'):(1,self.number),
            ('-', 'NSNumber','isKindOfClass:'):(1,lambda _,cls:int(self.class_names[cls]=='NSNumber')),
            ('-', 'NSNumber','boolValue'):(0,lambda obj:int(bool(self.numbers[obj]))),
        })
        self.outline_class=next(addr for addr,name in self.class_names.items() if name=='NSOutlineView')

    def number(self,_,value):
        result=self.obj('NSNumber');self.numbers[result]=value;return result

    def highlight(self,_,cell,held,*frame):
        assert cell==self.cell and tuple(map(f32,frame[:4]))==self.mark and frame[-1]==self.view
        self.flags.append(bool(held))

    def toggle(self,_,item,expanded,recursive):
        assert item==self.item
        self.messages.append(('expand' if expanded else 'collapse',bool(recursive)))
        self.expanded=bool(expanded)

    def selected(self,_,expandable,unexpandable,expanded):
        assert (expandable,unexpandable)==(1,0)
        self.messages.append(('selection-filter',expanded));return self.selection

    def batch(self,items,expanded,recursive):
        assert items==self.selection
        if self.expandable and self.expanded!=bool(expanded):self.toggle(None,self.item,expanded,recursive)

    def tracking(self,stage,point,option=False):
        self.point=tuple(map(float,point));self.modifier=(1<<19) if option else 0
        self.write(self.row+0x17,'B',0x80|(0x40 if self.expanded else 0))
        return self.call(f'-[NSOutlineView mouseTracker:{stage}TrackingWithEvent:]', self.view,0,self.tracker,self.event)[0]&255

    def axe(self,name,*args):
        return self.call(f'-[NSOutlineRow accessibility{name}]',self.axrow,0,*args)[0]


class OutlineSelection(Machine):
    """Native table selection ownership and the original device RGB palette."""
    def __init__(self):
        super().__init__(dvd_inputs('AppKit', 'Foundation'))
        self.table=self.obj('NSTableView')
        self.window=self.obj('NSWindow')
        self.editor=self.obj('NSTextView')
        self.other=self.obj('NSView')
        self.register('-[NSTableView _highlightColorDependsOnWindowState]')
        self.handlers.update({
            ('-', 'NSTableView','window'):(0,lambda _:self.window),
            ('-', 'NSTableView','currentEditor'):(0,lambda _:self.editor),
            ('-', 'NSWindow','firstResponder'):(0,lambda _:self.responder),
            ('-', 'NSWindow','isKeyWindow'):(0,lambda _:int(self.key)),
            ('-', 'NSWindow','canBecomeKeyWindow'):(0,lambda _:int(self.can_key)),
        })
        self.palette=dict(zip(self.read(0x926f2b00,'8I'),self.read(0x926f2ae0,'8I')))
        self.secondary=round(self.read(0x920e8879,'f')[0]*255)
        assert self.palette[0xb5d5ff]==0x3875d7 and self.palette[0xc7d0db]==0x738499
        assert self.secondary==212

    def secondary_route(self,focus,key,can_key):
        self.responder={'outline':self.table,'editor':self.editor,'other':self.other}[focus]
        self.key=key;self.can_key=can_key
        result=self.call('-[NSTableView _shouldUseSecondaryHighlightColor]',self.table,0)[0]&255
        return bool(result)

    def backing(self,primary,focus='outline',key=True,can_key=True):
        if self.secondary_route(focus,key,can_key):return [self.secondary]*3
        value=self.palette[primary]
        return [value>>16,(value>>8)&255,value&255]


def check_selection_backing():
    selection=OutlineSelection();checked=0
    for focus in ('outline','editor','other'):
        for key in (False,True):
            for can_key in (False,True):
                assert selection.secondary_route(focus,key,can_key)==(focus=='other' or (not key and can_key))
                checked+=1
    assert selection.backing(0xb5d5ff)==[56,117,215]
    assert selection.backing(0xc7d0db)==[115,132,153]
    assert selection.backing(0xb5d5ff,key=False)==[212,212,212]
    return checked+3


def check_geometry():
    outline = OutlineGeometry()
    checked = 0
    for indent in (12, 16, 26):
        for level in (0, 1, 2):
            for follows in (False, True):
                for height,spacing,width in ((17.,2.,130.),(22.,0.,130.),(17.,3.,10.),(10.,1.,19.)):
                    actual = outline.frame(1, level, indent, follows, height, spacing, width)
                    mark = min(12., width)
                    expected = (40+2+(indent*(level+1)-mark if follows else 0),
                                (height+spacing)+math.floor(spacing/2), mark, height)
                    if follows and indent*(level+1)>width:
                        expected = (0.,0.,0.,0.)
                    assert actual==expected, (actual, expected, level, indent, height, spacing, width)
                    content=(40.+indent*(level+1),height+spacing,width-indent*(level+1),height+spacing)
                    if content[2]>0:
                        content=(content[0]+1,content[1]+math.floor(spacing/2),content[2],height)
                    assert outline.content(1)==content,(outline.content(1),content)
                    checked += 1
    assert outline.frame(index=3)==(0.,0.,0.,0.)
    return checked+1


def check_services(reference):
    checked=0
    for style,extent in ((5,(13.,13.)),(14,(29.,26.))):
        for size in (0,1,2):
            reference.configure(style,size=size,focused=True)
            for active in (False,True):
                reference.full_keyboard_access=active
                assert bool(reference.invoke('-[NSView canBecomeKeyView]',reference.view))==active
                checked+=1
            for enabled in (True,False):
                reference.configure(style,size=size,enabled=enabled,focused=enabled)
                assert bool(reference.invoke('-[NSControl acceptsFirstResponder]',reference.view))==enabled
                raw=reference.pointer((4,4),[(2,(4,4))])
                assert reference.state()==int(enabled)
                assert sum(e[0]=='action' for e in raw['delivery'])==int(enabled),raw
                checked+=1
            for expanded in (False,True):
                for route,success in (([(2,(4,4))],True),([(6,(-3,-3)),(2,(-3,-3))],False),
                                      ([(6,(-3,-3)),(6,(4,4)),(2,(4,4))],True)):
                    reference.configure(style,size=size,expanded=expanded)
                    raw=reference.pointer((4,4),route)
                    assert reference.state()==(int(expanded)^int(success))
                    assert sum(event[0]=='action' for event in raw['delivery'])==success,raw
                    assert raw['track_rects'][0]==((0.,0.,*extent),0) and raw['unconsumed_events']==0
                    assert not reference.held()
                    checked+=1
            for key in (' ','\r','\x1b'):
                reference.configure(style,size=size,focused=True)
                result=reference.press(key)
                assert result['handled']==(key==' ') and reference.state()==int(key==' ')
                checked+=1
            reference.configure(style,size=size)
            query=lambda name,*args:reference.invoke(f'-[NSButtonCell(NSButtonCellAccessibility) {name}]',reference.cell,*args)
            assert reference.string_value(query('accessibilityRoleAttribute'))=='AXButton'
            assert reference.strings(query('accessibilityAttributeNames'))==['AXEnabled','AXTitle']
            assert reference.strings(query('accessibilityActionNames'))==['AXPress']
            assert not query('accessibilityIsValueAttributeSettable')
            query('accessibilityPerformAction:',reference.string('AXPress'))
            assert reference.state()==1
            reference.event_setup('toggle:')
            query('accessibilityPerformAction:',reference.string('AXPress'))
            assert reference.state()==0
            assert reference.invoke('-[NSControl menuForEvent:]',reference.view,reference.event)==0
            reference.cell_menu=reference.obj('NSMenu');reference.view_menu=reference.obj('NSMenu')
            assert reference.invoke('-[NSControl menuForEvent:]',reference.view,reference.event)==reference.cell_menu
            assert reference.strings(query('accessibilityActionNames'))==['AXShowMenu','AXPress']
            checked+=5
    return checked


def check_outline_services():
    model=OutlineServices();checked=0
    for initial in (False,True):
        for sequence,option,expected in (([(6,7),(6,7)],False,True),
                ([(6,7),(18,7),(18,7)],False,False),
                ([(6,7),(18,7),(6,7),(6,7)],True,True)):
            model.expanded=initial;model.flags.clear();model.messages.clear()
            assert model.tracking('shouldStart',sequence[0])==1
            for point in sequence[1:-1]:
                assert model.tracking('shouldContinue',point)==1
            assert model.tracking('didStop',sequence[-1],option)==1
            assert model.expanded==(initial^expected) and model.read(model.view+0x144,'i')==( -1,)
            assert bool([message for message in model.messages if isinstance(message,tuple) and message[0] in ('expand','collapse')])==expected
            if expected:assert model.messages[-1]==('collapse' if initial else 'expand',option)
            checked+=1
    model.enabled=False
    assert model.tracking('shouldStart',(6,7))==0
    model.enabled=True
    assert model.tracking('shouldStart',(18,7))==0
    for expanded,key in ((False,'\uf703'),(True,'\uf702')):
        for modifier in (0,1<<19):
            model.expanded=expanded;model.modifier=modifier;model.key=key;model.messages.clear()
            model.call('-[NSOutlineView keyDown:]',model.view,0,model.event)
            assert model.messages==[('selection-filter',int(expanded)),('collapse' if expanded else 'expand',bool(modifier))]
            checked+=1
    for expanded in (False,True):
        model.expanded=expanded
        assert bool(model.numbers[model.axe('DisclosingAttribute')])==expanded
        assert model.axe('IsDisclosingAttributeSettable')==1
        assert model.numbers[model.axe('DisclosureLevelAttribute')]==2
        model.axe('SetDisclosingAttribute:',model.number(None,int(not expanded)))
        assert model.expanded!=expanded
        checked+=1
    model.expandable=False
    assert model.axe('IsDisclosingAttributeSettable')==0
    return checked+3


def verify():
    reference = Disclosure()
    routes = 0
    for style, extent in ((5,(13.,13.)),(14,(29.,26.))):
        for size in (0,1,2):
            for tint in (1,6):
                for active in (False,True):
                    for expanded in (False,True):
                        for enabled,held,focus in ((True,False,False),(True,True,False),(False,False,False),
                                                   (True,False,True),(True,True,True)):
                            reference.configure(style,size,tint,active,enabled,expanded,held,focus)
                            assert reference.natural_size()==extent
                            route=reference.draw()
                            states=[op for op in route['operations'] if op[0]=='image']
                            assert len(states)==(1 if style==5 else 3), route
                            assert route['caller'][1]==style
                            if style==5:
                                wanted=(340,3) if not enabled else (1026,0) if held else (340,4 if expanded else 0)
                                assert states[-1][1]==wanted,route
                            else:
                                material=2298 if not active or not enabled else 2299 if tint==6 else 2291
                                phase=2 if not enabled else int(held)
                                assert states[0][1]==(material,phase),route
                                glyph=2*expanded+int(not enabled)
                                assert states[-1][1]==(356,glyph),route
                            routes += 1
    source=reference.outline_source()
    assert reference.read(reference.outline+8,'2f')==(13.,13.) and len(source)==7
    outline_routes=0
    for width,height in ((12,17),(12,18),(12,22),(10,17),(12,8)):
        for expanded in (False,True):
            for held in (False,True):
                for enabled in (False,True):
                    route=reference.draw_outline(width,height,expanded,held,enabled)
                    assert route[1]==(340,4*expanded+held) and route[-1]==1.,route
                    outline_routes+=1
    print(json.dumps({'button_draw_routes':routes,'outline_draw_routes':outline_routes,
        'outline_geometry_routes':check_geometry(),'button_service_routes':check_services(reference),
        'outline_service_routes':check_outline_services(),'outline_selection_routes':check_selection_backing()},indent=2))
    return True


if __name__=='__main__':
    assert verify()
