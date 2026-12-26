"""Execute Intel Tiger's NSComboBoxCell geometry, artwork routing and input branches.

The image resources remain in the private original-reference process. No
reference image is written to a production input by this replay.
"""
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from math import floor,ldexp
from pathlib import Path
from struct import iter_unpack, pack, unpack, unpack_from
import os
import runpy
import sys

EVIDENCE = Path(__file__).resolve().parents[1]
os.environ.setdefault('LIBUNICORN_PATH', str(EVIDENCE / 'scroller-trace'))
sys.path[:0] = [str(EVIDENCE / part) for part in (
    'pane-caption-proof', 'brushed-metal/unfocused-shadow/packages')]
from machine import Machine, f32, word
from trace import DVD, dvd_inputs, parse_image
from unicorn.x86_const import UC_X86_REG_EAX, UC_X86_REG_EDX, UC_X86_REG_ECX, UC_X86_REG_EIP, UC_X86_REG_FP0, UC_X86_REG_FPSW


def double_word(low, high):
    return unpack('<d', pack('<II', low, high))[0]


def combo_method(selector):
    return f'-[NSComboBoxCell {selector}]'


class Combo(Machine):
    def __init__(self):
        binaries = dvd_inputs('AppKit', 'Foundation', 'CoreGraphics')
        super().__init__(binaries)
        assert sha256(self.app.data).hexdigest() == '163799728e45c77c58f376812b4c8d8ff0e187e70d4ee7a3215b7184f2f5c7a8'
        self.cell = self.obj('NSComboBoxCell')
        self.view = self.obj('NSComboBox')
        self.button = self.obj('NSButtonCell')
        self.window = self.obj('NSWindow')
        self.event = self.obj('NSEvent')
        self.output = self.reserve()
        self.write(self.cell + 0x3c, 'I', self.button)
        self.global_pointer('_NSZeroRect', self.reserve())
        self.write(self.cell + 0x50, 'I', self.reserve())
        self.enabled = self.bordered = self.flipped = self.active = True
        self.held = False
        self.point = (0., 0.)
        self.operations = []
        self.materials = {}
        self.images_by_object = {}
        start = self.app.symbols['_gThemeResourceTable']
        end = min(value for value in self.app.symbols.values() if value > start)
        self.table = {key: (resource, frame) for key, resource, frame in
                      iter_unpack('<IHH', self.cpu.mem_read(start, end - start)) if resource}
        spec = spec_from_file_location('artwork', EVIDENCE.parent / 'preview/extract-artwork.py')
        self.artwork = module_from_spec(spec)
        spec.loader.exec_module(self.artwork)
        self.extras = self.artwork.intel_theme_resources(DVD)
        self.hook('_GetThemeImage', lambda *_: self.lookup())
        self.register(*(combo_method(name) for name in (
            '_buttonWidth', '_buttonHeight', 'boundsForButtonCell:', 'boundsForTextCell:',
            '_drawThemeComboBoxButtonWithFrame:inView:', '_focusRingFrameForFrame:cellFrame:',
            '_setCellFrame:', 'shouldEdit:inRect:ofView:', '_cellFrame')))
        self.methods['-', 'NSComboBoxCell', 'showsFirstResponder'] = self.app.symbols['-[NSCell showsFirstResponder]']
        self.methods['-', 'NSComboBoxCell', 'setShowsFirstResponder:'] = self.app.symbols['-[NSCell setShowsFirstResponder:]']
        self.methods['-', 'NSComboBoxCell', '_realControlTint'] = self.app.symbols['-[NSCell(NSCellControlTint) _realControlTint]']
        self.functions.update({
            '_floor': (2, lambda lo, hi: float(floor(double_word(lo, hi)))),
            '_floorf': (1, lambda a: float(floor(f32(a)))),
        })
        self.handlers.update({
            ('-', 'NSComboBoxCell', 'isEnabled'): (0, lambda _: int(self.enabled)),
            ('-', 'NSComboBoxCell', '_isButtonBordered'): (0, lambda _: int(self.bordered)),
            ('-', 'NSComboBoxCell', 'controlView'): (0, lambda _: self.view),
            ('-', 'NSComboBox', 'window'): (0, lambda _: self.window),
            ('-', 'NSWindow', '_hasActiveControls'): (0, lambda _: int(self.active)),
            ('-', 'NSComboBox', 'isFlipped'): (0, lambda _: int(self.flipped)),
            ('-', 'NSComboBox', 'convertPoint:fromView:'): (3, lambda _, x, y, source: (x, y)),
            ('-', 'NSEvent', 'locationInWindow'): (0, lambda _: self.point),
            ('-', 'NSButtonCell', 'isHighlighted'): (0, lambda _: int(self.held)),
            ('-', 'NSImage', 'size'): (0, lambda obj: tuple(map(float, self.images_by_object[obj][:2]))),
            ('-', 'NSImage', '_compositeFlipped:atPoint:fromRect:operation:fraction:'): (9, self.composite),
        })

    def configure(self, size, tint, enabled=True, held=False, bordered=True, active=True, flipped=True):
        self.enabled, self.held, self.bordered, self.active, self.flipped = enabled, held, bordered, active, flipped
        self.write(self.cell + 8, 'B', 0 if enabled else 4)
        self.write(self.cell + 0xf, 'B', size * 8 + tint)

    def lookup(self):
        key = self.cpu.reg_read(UC_X86_REG_EAX)
        tint = self.cpu.reg_read(UC_X86_REG_EDX)
        key += (max(0, tint - 1) << 16) + (self.cpu.reg_read(UC_X86_REG_ECX) << 4)
        self.operations.append(('lookup', key))
        if key not in self.materials:
            resource, frame = self.table[key]
            _, _, _, _, height, width, depth, mask_depth, _, _, palette, count = unpack_from(
                '<12H', self.artwork.resource(self.extras, b'pxm#', resource))
            pixels = self.artwork.sprite(self.extras, resource, width, height, count, (depth, mask_depth), palette)
            stride = width * height * 4
            assert frame < count and len(pixels[frame * stride:(frame + 1) * stride]) == stride
            image = self.obj('NSImage')
            self.images_by_object[image] = (width, height, resource, frame, pixels[frame * stride:(frame + 1) * stride])
            self.materials[key] = image
        self.ret(self.materials[key])

    def composite(self, image, flip, x, y, *args):
        assert args == (0, 0, 0, 0, 2, word(1.)), args
        width, height, resource, frame, pixels = self.images_by_object[image]
        origin = (f32(x), f32(y) - height if flip else f32(y))
        self.operations.append(('image', resource, frame, origin, (width, height)))
        return 0

    def rect(self, method, *rects):
        self.call(combo_method(method), self.output, self.cell, 0,
                  *(word(v) for rect in rects for v in rect))
        return self.read(self.output, '4f')

    def arrow(self, frame):
        self.operations.clear()
        self.call(combo_method('_drawThemeComboBoxButtonWithFrame:inView:'), self.cell, 0,
                  *(word(v) for v in frame), self.view)
        return self.operations.copy()



def original_field():
    sys.path.insert(0, str(EVIDENCE / 'tiger-square-field-provider'))
    from source_replay import Original, Image
    return Original(), Image


class Surface:
    """Draw the stock control through the original cell and shared field/Quartz paths."""
    def __init__(self):
        self.combo = Combo()
        self.field, self.Image = original_field()
        self.field_operations = []
        self.focus_operations = []
        self.combo.handlers['-', 'NSObject', 'drawWithFrame:inView:'] = (5, self.field_draw)
        self.combo.handlers['-', 'NSComboBoxCell', '_drawKeyboardFocusRingWithFrame:inView:'] = (5, self.focus_draw)
        self.combo.handlers['-', 'NSObject', '_focusRingFrameForFrame:cellFrame:'] = (8, self.field_ring)

    def field_draw(self, _, *args):
        rect = tuple(map(f32, args[:4]))
        self.field.field.field_frame = rect
        self.field_operations = self.field.field.draw_field(rect, editing=False)
        self.combo.operations.append(('field', rect))
        return 0

    def focus_draw(self, _, *args):
        rect = tuple(map(f32, args[:4]))
        self.combo.operations.append(('focus', rect))
        return 0

    def field_ring(self, _, *rects):
        return self.field.field.cell_call('NSTextFieldCell', '_focusRingFrameForFrame:cellFrame:',
                                          *map(f32,rects), rect=True)

    def configure(self, size, tint=1, enabled=True, editable=True, held=False, bordered=True, active=True):
        self.combo.configure(size, tint, enabled, held, bordered, active)
        flags = (self.field.cell_flags & ~(4 | 8)) | (0 if enabled else 4) | (8 if editable else 0)
        self.field.field.write(self.field.field.cell + 8, 'B', flags)
        self.field.field.write(self.field.field.cell + 0xf, 'B', size * 8 + tint)

    def draw_route(self, frame, focused=False):
        combo = self.combo
        combo.call('-[NSCell setShowsFirstResponder:]',combo.cell,0,int(focused))
        combo.operations.clear()
        combo.call(combo_method('drawWithFrame:inView:'),combo.cell,0,*(word(v) for v in frame),combo.view)
        assert combo.operations[0][0]=='field' and combo.operations[-1]==('focus',frame),combo.operations
        assert combo.rect('_cellFrame')==frame
        return combo.operations.copy()

    def field_image(self, rect, operations):
        x,y,w,h = map(int, rect)
        image = self.Image.new('RGBA',(w,h))
        assert operations[:2]==[('color','textBackgroundColor'),('ns-fill',rect)],operations
        image.paste(self.field.quartz.device_gray(1.),(0,0,w,h))
        for op in operations:
            if op[0]=='cg-color':
                assert op[2]==1.
                color=self.field.quartz.device_gray(op[1])
            elif op[0]=='cg-fill':
                for a,b,c,d in (tuple(map(int, r)) for r in op[1:]):
                    image.paste(color,(a-x,b-y,a-x+c,b-y+d))
        return image

    def editor(self, rect):
        editor=self.field.field.cell_call('NSTextFieldCell','drawingRectForBounds:',*rect,rect=True)
        return editor

    def ring_rect(self, rect):
        return self.combo.rect('_focusRingFrameForFrame:cellFrame:',self.editor(rect),rect)

    def over(self,target,source,origin):
        # The native _argb32 blend is checked by verify_blend below. Source
        # pixels from the original theme decoder already have premultiplied RGB.
        x,y=map(int,origin);width,height=source.size
        for j in range(height):
            for i in range(width):
                r,g,b,a=source.getpixel((i,j));dx=x+i;dy=y+j
                if not (0<=dx<target.width and 0<=dy<target.height):continue
                paper=target.getpixel((dx,dy))
                target.putpixel((dx,dy),(r+paper[0]*(255-a)//255,g+paper[1]*(255-a)//255,b+paper[2]*(255-a)//255,255))

    def paint(self, width, height, *, size, tint=1, enabled=True, editable=True, held=False,
              bordered=True, active=True, focused=False, caret=False, focus_tint=None, background=(255,255,255)):
        self.configure(size,tint,enabled,editable,held,bordered,active)
        if focus_tint is None:focus_tint=tint
        frame=(3.,3.,float(width),float(height))
        route=self.draw_route(frame,focused)
        rect=route[0][1]
        assert rect==self.combo.rect('boundsForTextCell:',frame)
        field=self.field_image(rect,self.field_operations)
        paper=self.Image.new('RGBA',(width+6,height+6),(*background,255))
        paper.paste(field,tuple(map(int,rect[:2])))
        arrow_op=route[-2]
        assert arrow_op[0]=='image',route
        _,resource,index,origin,extent=arrow_op
        key=route[-3][1]
        w,h,r,i,pixels=self.combo.images_by_object[self.combo.materials[key]]
        assert (w,h,r,i)==(*extent,resource,index)
        arrow=self.Image.frombytes('RGBA',extent,pixels)
        self.over(paper,arrow,origin)
        # NSView clips the stock cell face to its allocation, independently
        # of the focus ring's explicit exterior drawing allowance.
        if origin[0]<3 or origin[1]<3 or origin[0]+arrow.width>width+3 or origin[1]+arrow.height>height+3:
            clipped=self.Image.new('RGBA',paper.size,(*background,255))
            clipped.paste(paper.crop((3,3,width+3,height+3)),(3,3));paper=clipped
        ring=None
        if focused:
            ring=self.ring_rect(rect)
            assert all(v==int(v) for v in ring),ring
            paper=self.field.quartz.composite(paper,self.field.styles[focus_tint],tuple(map(int,ring)))
            # In the mini borderless combination, the live opaque editor
            # covers the left edge of the unbordered button image.
            if size==2 and not bordered and editable:
                x,y,w,h=map(int,self.editor(rect))
                paper.paste((255,255,255,255),(x,y-1,x+w,y+h))
        if caret:
            x,y,w,h=map(int,self.editor(rect))
            y-=size==2;h=min(h+(size==2),(17 if height==26 else 16,14,12)[size])
            paper.paste((0,0,0,255),(x+2,y,x+3,y+h))
        return paper,field,arrow,rect,origin,ring

    def ring_material(self,tint):
        # A large rectangular mask supplies independently replayed caps and
        # a constant vertical/horizontal interior to the common fitter.
        return self.field.quartz.composite(self.Image.new('RGBA',(28,28)),self.field.styles[tint],(3,3,22,22))


def verify_geometry(surface):
    combo=surface.combo
    names=('regular','small','mini')
    heights=(26,22,18)
    widths=(17,16,15)
    margins=(3,2,0)
    tint_states=((1,1,1,0),(1,1,1,1),(1,1,0,0),(1,0,1,0),(6,1,1,0),(6,1,1,1),(6,0,1,1))
    expected=((4390,4390,13144,13144,13145,13145,13144),
              (4400,4400,13146,13146,13147,13147,13146),
              (4820,4820,13200,13200,13201,13201,13200))
    for size,(name,height,button_width,margin) in enumerate(zip(names,heights,widths,margins)):
        frame=(8.,10.,124.,float(height))
        top=(2,1,1)[size];vertical=(4,3,3)[size]
        for j,(tint,active,enabled,held) in enumerate(tint_states):
            combo.configure(size,tint,enabled=enabled,held=held,active=active)
            text=combo.rect('boundsForTextCell:',frame);button=combo.rect('boundsForButtonCell:',frame)
            assert text==(8.,10.+top,124.-button_width-margin,height-vertical)
            assert button==(8.+text[2],10.,button_width,height)
            operations=combo.arrow(frame)
            assert operations[-1] == ('image',expected[size][j],2 if not enabled else 1 if held else 0,
                                      (button[0],10.+top),((19,23),(16,19),(15,15))[size]),operations
            print(name,tint,active,enabled,held,operations[-1])
        for custom_width,custom_height in ((72,height),(124,height),(160,height+7)):
            frame=(8.,10.,float(custom_width),float(custom_height));surface.configure(size)
            text=combo.rect('boundsForTextCell:',frame); editor=surface.editor(text)
            assert combo.rect('boundsForButtonCell:',frame)[0]==text[0]+text[2]
            if custom_height==height:
                assert editor==(text[0]+2,text[1]+3,text[2]-4,text[3]-5),editor
            ring=surface.ring_rect(text)
            assert ring[2]==custom_width-(3,3,1)[size],ring
            for x in (text[0]+2,text[0]+text[2]-.5,text[0]+text[2],text[0]+text[2]+button_width-.5):
                combo.point=(x,frame[1]+2)
                result=combo.call(combo_method('shouldEdit:inRect:ofView:'),combo.cell,0,combo.event,
                                  *(word(v) for v in frame),combo.view)[0]
                assert bool(result & 0xff)==(x<text[0]+text[2]),(x,text,result)
        surface.configure(size)
        for custom_width in (62.,72.125,119.5,119.75,290.):
            frame=(8.25,10.5,custom_width,25.5)
            text=combo.rect('boundsForTextCell:',frame);button=combo.rect('boundsForButtonCell:',frame)
            split=custom_width-button_width-margin
            assert text==(8.25,10.5+top,floor(split+.5),25.5-vertical),text
            assert button==(8.25+split,10.5,button_width,25.5),button
        surface.configure(size,bordered=False)
        operations=combo.arrow((8.,10.,124.,float(height)))
        assert operations[-1][1]==(350,2503,4770)[size]
        print(name,'editor and arrow hit boundary verified; borderless source',operations[-1])
    surface.configure(0)
    city_rect=combo.rect('boundsForTextCell:',(8.,10.,290.,25.))
    assert surface.editor(city_rect)==(10.,14.,266.,17.),surface.editor(city_rect)



def verify_services(combo):
    n=combo
    cell,view,button,window,event=n.cell,n.view,n.button,n.window,n.event
    editor=n.obj('NSTextView');table=n.obj('NSTableView');popup=n.obj('NSComboBoxWindow')
    scroll=n.obj('NSScrollView');scroller=n.obj('NSScroller');screen=n.obj('NSScreen');center=n.obj('NSNotificationCenter')
    notifications={}
    for symbol in ('_NSComboBoxCellWillPopUpNotification','_NSComboBoxCellWillDismissNotification',
                   '_NSComboBoxCellSelectionDidChangeNotification','_NSComboBoxCellSelectionIsChangingNotification',
                   '_NSControlTextDidEndEditingNotification'):
        slot=n.reserve();value=n.string(symbol[1:]);n.write(slot,'I',value);n.global_pointer(symbol,slot);notifications[value]=symbol[1:]
    n.global_pointer('_NSZeroSize',n.reserve())
    n.write(cell+0x40,'I',table);n.write(cell+0x48,'I',popup)
    n.write(view+0x54,'I',cell);n.write(view+0x30,'I',window)
    frame=(0.,0.,120.,26.);n.write(view+0x18,'4f',*frame)
    n.call(combo_method('_setCellFrame:'),cell,0,*map(word,frame))
    n.register(combo_method('numberOfVisibleItems'),combo_method('setNumberOfVisibleItems:'),
               combo_method('itemHeight'),combo_method('trackMouse:inRect:ofView:untilMouseUp:'),
               combo_method('moveDown:'),combo_method('orderOutPopUpWindow:'))
    events=[];state={'has_editor':False,'selectable':True,'active':True,'above':False,'top':410.,'visible':False}
    record=lambda kind,*values: events.append((kind,*values)) or 0
    n.handlers.update({
        ('-', 'NSComboBoxCell','isSelectable'):(0,lambda _:int(state['selectable'])),
        ('-', 'NSComboBox','currentEditor'):(0,lambda _:editor if state['has_editor'] else 0),
        ('-', 'NSWindow','firstResponder'):(0,lambda _:editor if state['has_editor'] else view),
        ('-', 'NSObject','acceptsFirstResponder'):(0,lambda _:int(state['selectable'] and n.enabled)),
        ('-', 'NSWindow','makeFirstResponder:'):(1,lambda _,obj:record('first-responder',obj) or 1),
        ('-', 'NSWindow','endEditingFor:'):(1,lambda _,obj:record('end-editing',obj)),
        ('-', 'NSWindow','fieldEditor:forObject:'):(2,lambda *_:editor),
        ('-', 'NSTextView','mouseDown:'):(1,lambda _,evt:record('editor-mousedown',evt)),
        ('-', 'NSComboBoxCell','editWithFrame:inView:editor:delegate:event:'):(8,lambda _,*args:record('edit',*args)),
        ('-', 'NSComboBox','setKeyboardFocusRingNeedsDisplayInRect:'):(4,lambda _,*args:record('damage',*map(f32,args))),
        ('-', 'NSButtonCell','highlight:withFrame:inView:'):(6,lambda _,value,*args:record('highlight',value)),
        ('-', 'NSButtonCell','trackMouse:inRect:ofView:untilMouseUp:'):(7,lambda _,evt,*args:record('button-track',evt,*map(f32,args[:4]),args[-1]) or 1),
        ('-', 'NSObject','trackMouse:inRect:ofView:untilMouseUp:'):(7,lambda *_:record('text-track') or 0),
        ('-', 'NSComboBox','updateCell:'):(1,lambda _,obj:record('update',obj)),
        ('-', 'NSComboBoxCell','popUp:'):(1,lambda _,sender:record('popup',sender)),
    })
    n.configure(0,1)
    for enabled,selectable,has_editor,point,expected in (
        (True,True,False,(20.,10.),['first-responder','end-editing','edit']),
        (True,True,True,(20.,10.),['editor-mousedown']),
        (False,True,False,(105.,10.),[]),
        (True,False,False,(20.,10.),['text-track']),
        (True,True,False,(105.,10.),['damage','highlight','button-track','damage','highlight'])):
        n.configure(0,1,enabled=enabled);state.update(has_editor=has_editor,selectable=selectable);n.point=point;events.clear()
        n.call('-[NSComboBox mouseDown:]',view,0,event)
        assert [row[0] for row in events]==expected,(point,events,expected)
        if point[0]==105. and enabled:
            assert events[2][2:]==(*frame,0),events
    n.configure(0,1);state.update(selectable=True,has_editor=False)
    for editing in (False,True):
        state['has_editor']=editing
        assert (n.call('-[NSComboBox acceptsFirstResponder]',view,0)[0]&255)==(not editing)
    move_down=n.u32(0xa209c924)
    events.clear();n.write(cell+0x38,'B',0)
    n.call(combo_method('_controlView:textView:doCommandBySelector:'),cell,0,view,editor,move_down)
    assert [row[0] for row in events]==['highlight','update','popup','highlight','update'],events
    events.clear();n.write(cell+0x38,'B',8)
    assert not n.call(combo_method('_controlView:textView:doCommandBySelector:'),cell,0,view,editor,move_down)[0]&255 and not events
    print('Original mouse routing, existing-editor focus, disabled guard and Down command verified.')

    # Constructor sends the normal inherited field setters and initializes
    # the list with five visible rows. Run all the original constructor calls
    # up to the Foundation allocation and table/window construction boundaries.
    storage=n.obj('NSMutableArray');defaults=[]
    n.functions['_objc_assign_ivar']=(3,lambda value,obj,offset:n.write(obj+offset,'I',value) or value)
    n.handlers.update({
        ('-', 'NSObject','initTextCell:'):(1,lambda obj,_:obj),
        ('-', 'NSComboBoxCell','setBezeled:'):(1,lambda _,value:defaults.append(('bezeled',value))),
        ('-', 'NSComboBoxCell','setScrollable:'):(1,lambda _,value:defaults.append(('scrollable',value))),
        ('-', 'NSComboBoxCell','_initializeButtonCell'):(0,lambda _:defaults.append(('button',))),
        ('-', 'NSComboBoxCell','initPopUpWindow'):(0,lambda _:defaults.append(('list',))),
        ('+', 'NSMutableArray','alloc'):(0,lambda _:storage),
        ('-', 'NSMutableArray','init'):(0,lambda obj:obj),
        ('-', 'NSComboBoxCell','setUsesDataSource:'):(1,lambda _,value:defaults.append(('data-source',value))),
        ('-', 'NSComboBoxCell','setCompletes:'):(1,lambda _,value:defaults.append(('completes',value))),
    })
    n.call(combo_method('initTextCell:'),cell,0,n.string(''))
    assert defaults==[('bezeled',1),('scrollable',1),('button',),('list',),('data-source',0),('completes',0)]
    assert n.call(combo_method('numberOfVisibleItems'),cell,0)[0]==5
    for visible in (1,3,10,65535,65536):
        n.call(combo_method('setNumberOfVisibleItems:'),cell,0,visible)
        assert n.call(combo_method('numberOfVisibleItems'),cell,0)[0]==min(visible,65535)
    n.call(combo_method('setNumberOfVisibleItems:'),cell,0,5)

    # Execute the original popUp: placement in a flipped stock view, with
    # explicit window-server coordinates supplied by the host boundary.
    def rect_to_base(_,x,y,w,h,target):
        a,b,c,d=map(f32,(x,y,w,h));return (42.+a,state['top']-b-d,c,d)
    def rect_from_base(_,x,y,w,h,source):
        a,b,c,d=map(f32,(x,y,w,h));return (a-42.,state['top']-b-d,c,d)
    n.handlers.update({
        ('-', '*','retain'):(0,lambda obj:obj),('-', '*','autorelease'):(0,lambda obj:obj),
        ('-', 'NSTableView','intercellSpacing'):(0,lambda _:(3.,2.)),
        ('-', 'NSTableView','rowHeight'):(0,lambda _:16.),
        ('-', 'NSComboBoxWindow','contentView'):(0,lambda _:scroll),
        ('-', 'NSScrollView','verticalScroller'):(0,lambda _:scroller),
        ('-', 'NSComboBoxCell','controlSize'):(0,lambda _:0),
        ('-', 'NSScroller','controlSize'):(0,lambda _:0),
        ('-', 'NSScroller','setControlSize:'):(1,lambda *_:0),
        ('+', 'NSScrollView','frameSizeForContentSize:hasHorizontalScroller:hasVerticalScroller:borderType:'):(5,lambda *_:(15.,0.)),
        ('+', 'NSScroller','scrollerWidthForControlSize:'):(1,lambda *_:15.),
        ('-', 'NSComboBox','convertRect:toView:'):(5,rect_to_base),
        ('-', 'NSComboBox','convertRect:fromView:'):(5,rect_from_base),
        ('-', 'NSComboBox','convertSize:toView:'):(3,lambda _,x,y,target:(x,y)),
        ('-', 'NSWindow','convertBaseToScreen:'):(2,lambda _,x,y:(x,y)),
        ('-', 'NSWindow','convertScreenToBase:'):(2,lambda _,x,y:(x,y)),
        ('-', 'NSWindow','screen'):(0,lambda _:screen),
        ('-', 'NSScreen','visibleFrame'):(0,lambda _:(0.,24.,1024.,720.)),
        ('-', 'NSComboBoxWindow','setShownAboveComboBox:'):(1,lambda _,v:record('above',v)),
        ('-', 'NSComboBoxWindow','setFrame:display:'):(5,lambda _,*values:record('frame',*map(f32,values[:4]))),
        ('+', 'NSNotificationCenter','defaultCenter'):(0,lambda _:center),
        ('-', 'NSNotificationCenter','postNotificationName:object:'):(2,lambda _,name,obj:record(notifications[name],obj)),
        ('-', 'NSNotificationCenter','addObserver:selector:name:object:'):(4,lambda *_:0),
        ('-', 'NSNotificationCenter','removeObserver:name:object:'):(3,lambda *_:0),
        ('-', 'NSComboBoxCell','reloadData'):(0,lambda _:record('reload')),
        ('-', 'NSWindow','windowNumber'):(0,lambda _:7),
        ('-', 'NSComboBoxWindow','orderWindow:relativeTo:'):(2,lambda _,order,number:record('order',order,number)),
        ('-', 'NSComboBoxWindow','makeFirstResponder:'):(1,lambda _,obj:record('list-responder',obj) or 1),
        ('-', 'NSComboBox','respondsToSelector:'):(1,lambda *_:1),
        ('-', 'NSComboBoxCell','synchronizeTableViewSelectionWithText:'):(1,lambda _,obj:record('synchronize',obj)),
        ('-', 'NSComboBoxCell','filterEvents:'):(1,lambda _,obj:record('filter',obj)),
        ('-', 'NSComboBoxWindow','orderOut:'):(1,lambda _,sender:record('order-out',sender)),
    })
    state['has_editor']=True
    n.write(cell+0x38,'B',0)
    for top in (410.,100.,67.):
        state['top']=top;events.clear()
        n.call(combo_method('popUp:'),cell,0,button)
        print('Native popUp placement',top,events)
        assert [row[0] for row in events]==['above','frame','NSComboBoxCellWillPopUpNotification','reload','order',
            'list-responder','synchronize','filter','NSComboBoxCellWillDismissNotification','order-out'],events
        assert events[1][1]==43. and events[1][3]==113. and events[1][4]==90.,events
        assert not n.read(cell+0x38,'B')[0]&8
    # Execute the real list filter over matching AppKit event sequences.
    from collections import deque
    pending=deque();app=n.obj('NSApplication');date=n.obj('NSDate');other=n.obj('NSWindow')
    for symbol,obj in (('_NSApp',app),('_NSEventTrackingRunLoopMode',n.string('tracking')),
                       ('_NSApplicationWillTerminateNotification',n.string('terminate')),
                       ('_NSWindowWillCloseNotification',n.string('close'))):
        slot=n.reserve();n.write(slot,'I',obj);n.global_pointer(symbol,slot)
    def next_event(_,mask,until,mode,dequeue):
        assert mask==0xffffffff and until==date and dequeue==1
        if not pending:raise AssertionError('Original filter remained active after the registered cancellation')
        state['event']=pending.popleft();return event
    def event_char(_):
        return n.string(state['event'].get('key',''))
    n.functions.update({'_NSPushAutoreleasePool':(1,lambda _:1),'_NSPopAutoreleasePool':(1,lambda _:0)})
    n.handlers.update({
        ('-', '*','release'):(0,lambda _:0),('-', '*','isEqual:'):(1,lambda obj,other:obj==other),
        ('+', 'NSDate','distantFuture'):(0,lambda _:date),
        ('-', 'NSApplication','nextEventMatchingMask:untilDate:inMode:dequeue:'):(4,next_event),
        ('-', 'NSEvent','type'):(0,lambda _:state['event']['type']),
        ('-', 'NSEvent','subtype'):(0,lambda _:state['event'].get('subtype',0)),
        ('-', 'NSEvent','modifierFlags'):(0,lambda _:state['event'].get('modifiers',0)),
        ('-', 'NSEvent','window'):(0,lambda _:state['event'].get('window',window)),
        ('-', 'NSEvent','charactersIgnoringModifiers'):(0,event_char),('-', 'NSEvent','characters'):(0,event_char),
        ('-', 'NSEvent','locationInWindow'):(0,lambda _:state['event']['point']),
        ('-', 'NSString','length'):(0,lambda obj:len(n.string_value(obj))),
        ('-', 'NSString','characterAtIndex:'):(1,lambda obj,index:ord(n.string_value(obj)[index])),
        ('-', 'NSComboBoxCell','isEditable'):(0,lambda _:1),
        ('-', 'NSComboBoxCell','indexOfSelectedItem'):(0,lambda _:1),
        ('-', 'NSComboBoxCell','selectItemAtIndex:'):(1,lambda _,index:record('commit',index)),
        ('-', 'NSTableView','keyDown:'):(1,lambda _,evt:record('list-key',state['event']['key'])),
        ('-', 'NSWindow','sendEvent:'):(1,lambda _,evt:record('owner-event',state['event'])),
        ('-', 'NSApplication','sendEvent:'):(1,lambda _,evt:record('application-event',state['event'])),
    })
    n.write(cell+0x38,'B',0)
    escape=dict(type=10,key=chr(27));down=dict(type=10,key=chr(0xf701));up=dict(type=10,key=chr(0xf700))
    letter=dict(type=10,key='a');arrow=dict(type=1,point=(108.,10.));field=dict(type=1,point=(10.,10.))
    for sequence,expected in (([down,up,escape],[('list-key',chr(0xf701)),('list-key',chr(0xf700))]),
        ([dict(type=10,key=chr(13))],[('commit',1)]),([letter,escape],[('owner-event',letter)]),
        ([arrow],[]),([field,escape],[('owner-event',field)]),([dict(type=13,subtype=2,window=other)],[])):
        events.clear();pending.extend(sequence)
        n.call(combo_method('filterEvents:'),cell,0,view)
        assert events==expected and not pending,events
        assert not n.read(cell+0x38,'B')[0]&0x10
    print('Original modal list filter: arrows, Return, Escape, live text, repeated-arrow and deactivation.')

    # Programmatic selection writes the model object without sending the
    # control action. A table mouse action closes before writing and sending.
    columns=n.obj('NSArray');column=n.obj('NSTableColumn');value=n.string('example');target=n.obj('NSObject')
    n.handlers.update({
        ('-', 'NSTableView','selectRow:byExtendingSelection:'):(2,lambda _,row,extend:record('select',row,extend)),
        ('-', 'NSTableView','dataSource'):(0,lambda _:cell),
        ('-', 'NSTableView','selectedRow'):(0,lambda _:1),
        ('-', 'NSTableView','tableColumns'):(0,lambda _:columns),
        ('-', 'NSArray','objectAtIndex:'):(1,lambda _,index:column),
        ('-', 'NSComboBoxCell','tableView:objectValueForTableColumn:row:'):(3,lambda _,tv,col,index:record('model',index) or value),
        ('-', 'NSComboBoxCell','setObjectValue:'):(1,lambda _,obj:record('value',obj)),
        ('-', 'NSComboBoxCell','target'):(0,lambda _:target),('-', 'NSComboBoxCell','action'):(0,lambda _:1),
        ('-', 'NSComboBox','sendAction:to:'):(2,lambda _,sel,obj:record('action',obj) or 1),
    })
    events.clear();n.call(combo_method('selectItemAtIndex:'),cell,0,1)
    assert events==[('select',1,0),('model',1),('value',value)],events
    n.hook('__terminateFilterEventsAndOrderOutWindowImmediately',lambda *_:n.ret(record('close')))
    events.clear();n.call(combo_method('tableViewAction:'),cell,0,table)
    assert events==[('close',),('model',1),('value',value),('action',target)],events
    print('Original programmatic and mouse selection dispatch verified.')

    # Inspect the actual accessibility role and the native expanded setter.
    role=n.string('AXComboBox');role_slot=n.reserve();n.write(role_slot,'I',role);n.global_pointer('_NSAccessibilityComboBoxRole',role_slot)
    yes=n.obj('NSNumber');no=n.obj('NSNumber');array=n.obj('NSArray');mode=n.string('common')
    common_slot=n.reserve();n.write(common_slot,'I',mode);n.global_pointer('_kCFRunLoopCommonModes',common_slot)
    n.handlers.update({
        ('-', 'NSComboBoxWindow','isVisible'):(0,lambda _:state['visible']),
        ('+', 'NSNumber','numberWithBool:'):(1,lambda _,val:yes if val else no),
        ('+', 'NSNumber','self'):(0,lambda cls:cls),
        ('-', 'NSNumber','isKindOfClass:'):(1,lambda *_:1),
        ('-', 'NSNumber','boolValue'):(0,lambda obj:obj==yes),
        ('+', 'NSArray','arrayWithObject:'):(1,lambda _,obj:array),
        ('-', 'NSComboBoxCell','performSelector:withObject:afterDelay:inModes:'):(5,lambda _,selector,obj,low,high,modes:record('schedule',n.cstring(selector))),
        ('-', 'NSComboBoxCell','dismissPopUp:'):(1,lambda _,sender:record('dismiss')),
    })
    ax='-[NSComboBoxCell(NSComboBoxCellAccessibility) '
    assert n.call(ax+'accessibilityRoleAttribute]',cell,0)[0]==role
    assert n.call(ax+'accessibilityIsExpandedAttributeSettable]',cell,0)[0]&255
    for visible in (False,True):
        state['visible']=visible
        assert n.call(ax+'accessibilityExpandedAttribute]',cell,0)[0]==(yes if visible else no)
    for enabled,requested,expected in ((True,yes,[('schedule','popUp:')]),(False,yes,[]),(True,no,[('dismiss',)])):
        n.configure(0,1,enabled=enabled);events.clear();n.call(ax+'accessibilitySetExpandedAttribute:]',cell,0,requested)
        assert events==expected,events
    # The native cell exposes its arrow always and the actual popup only
    # while visible. The list window forces active controls without taking
    # over the application's key window.
    ax_button=n.obj('NSAccessibilityButton');press=n.string('AXPress')
    press_slot=n.reserve();n.write(press_slot,'I',press);n.global_pointer('_NSAccessibilityPressAction',press_slot)
    arrow_cell=n.obj('NSComboBoxButtonCell')
    n.handlers.update({
        ('-', 'NSComboBoxCell','_accessibilityButtonUIElement'):(0,lambda _:ax_button),
        ('-', 'NSComboBoxCell','controlView'):(0,lambda _:view),
        ('-', 'NSComboBox','bounds'):(0,lambda _:frame),
        ('+', 'NSArray','arrayWithObjects:'):(3,lambda _,arrow,list_window,end:record('children',arrow,list_window,end) or array),
        ('-', 'NSString','isEqualToString:'):(1,lambda obj,other:obj==other),
        ('-', 'NSComboBoxButtonCell','performSelector:withObject:afterDelay:inModes:'):(5,
            lambda _,selector,obj,low,high,modes:record('arrow-press',n.cstring(selector),obj)),
    })
    n.hook('_NSAccessibilityUnignoredChildrenForOnlyChild',lambda *_:n.ret(record('only-child',n.args(1)[0]) or array))
    n.hook('_NSAccessibilityUnignoredChildren',lambda *_:n.ret(record('unignored',n.args(1)[0]) or array))
    for visible,expected in ((False,[('only-child',ax_button)]),(True,[('children',ax_button,popup,0),('unignored',array)])):
        state['visible']=visible;events.clear()
        assert n.call(ax+'accessibilityChildrenAttribute]',cell,0)[0]==array and events==expected,events
    n.call(ax+'_accessibilityButtonRect]',n.output,cell,0)
    assert n.read(n.output,'4f')==(100.,0.,17.,26.)
    assert not n.call(ax+'accessibilityIsChildrenAttributeSettable]',cell,0)[0]&255
    assert not n.call(ax+'accessibilityIsChildFocusable:]',cell,0,ax_button)[0]&255
    events.clear();n.call('-[NSComboBoxButtonCell(NSComboBoxButtonCellAccessibility) accessibilityPerformAction:]',arrow_cell,0,press)
    assert events==[('arrow-press','performClick:',arrow_cell)],events
    for method in ('isKeyWindow','worksWhenModal','hasShadow'):
        assert n.call('-[NSComboBoxWindow '+method+']',popup,0)[0]&255
    print('Native AXComboBox, arrow Press, expanded children, hit geometry and list-window active controls verified.')

    # Native NSCell has no stock context menu; inherited menus are requested
    # via the application's normal cell menu and the field editor.
    assert not any('NSComboBox' in name and ('menuForEvent:' in name or ' defaultMenu]' in name) for name in n.app.symbols)
    assert n.call('+[NSCell defaultMenu]',0,0)[0]==0
    supplied=n.obj('NSMenu')
    n.handlers['-','NSComboBoxCell','menu']=(0,lambda _:supplied)
    assert n.call('-[NSCell menuForEvent:inRect:ofView:]',cell,0,event,*map(word,frame),view)[0]==supplied
    print('Native constructor defaults, list placement/notification ordering and inherited context menu passed.')

def verify():
    surface=Surface()
    verify_geometry(surface)
    verify_services(surface.combo)
    scroller=Combo()
    widths=[]
    for size in range(3):
        scroller.call('+[NSScroller scrollerWidthForControlSize:]',scroller.obj('NSScroller'),0,size)
        top=(scroller.cpu.reg_read(UC_X86_REG_FPSW)>>11)&7
        mantissa,exponent=scroller.cpu.reg_read(UC_X86_REG_FP0+top)
        widths.append(ldexp(mantissa,exponent-16383-63))
    assert widths==[15.,11.,15.],widths
    print('Original regular, small and mini scroller widths:',widths)
    materials={key:(width,height,pixels) for key,obj in surface.combo.materials.items()
               for width,height,resource,frame,pixels in [surface.combo.images_by_object[obj]]}
    runpy.run_path(str(EVIDENCE/'stock-progress/replay.py'))['verify_blend'](surface.combo,materials)
    print('Original NSComboBoxCell geometry, material selection and hit split verified.')
    return True


if __name__ == '__main__':
    assert verify()
