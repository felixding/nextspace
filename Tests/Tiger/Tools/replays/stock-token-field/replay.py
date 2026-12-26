"""Replay original Intel Tiger token construction, delegate and attachment drawing.

The i386 AppKit code decides the allocation, stroke geometry, color and
state dispatch. Host callbacks only supply objects, text metrics and graphics
services. This trace contains no substitute framebuffer rasterization.
"""
from hashlib import sha256
from itertools import product
from math import ceil, floor
import os
from pathlib import Path
import plistlib
import struct
import sys


APPKIT_SHA = '163799728e45c77c58f376812b4c8d8ff0e187e70d4ee7a3215b7184f2f5c7a8'
FAX_NIB = ('System/Library/Frameworks/Carbon.framework/Versions/A/Frameworks/'
           'Print.framework/Versions/A/Plugins/PrintingCocoaPDEs.bundle/'
           'Contents/Resources/English.lproj/FaxAddresses.nib/keyedobjects.nib')
FAX_SHA = 'c81bef6098bd3cbe2332ae5654f43350257c44e7fb004a05b58d6d38343957f3'


def machine_type(reference):
    evidence = reference / '.aqua-tab-input'
    sys.path[:0] = [str(evidence / name) for name in
                    ('pane-caption-proof', 'brushed-metal/unfocused-shadow/packages')]
    os.environ.setdefault('LIBUNICORN_PATH', str(evidence / 'scroller-trace'))
    from machine import Machine, word, f32
    from trace import dvd_inputs
    from unicorn.x86_const import UC_X86_REG_EIP

    class TokenMachine(Machine):
        def __init__(self):
            super().__init__(dvd_inputs('AppKit', 'Foundation'))
            assert sha256(self.app.data).hexdigest() == APPKIT_SHA
            self.field = self.obj('NSTokenField')
            self.cell = self.obj('NSTokenFieldCell')
            self.attachment = self.obj('NSTokenAttachment')
            self.atom = self.obj('NSTokenAttachmentCell')
            self.delegate = self.obj('TokenDelegate')
            self.view = self.obj('NSView')
            self.label = self.obj('NSImage')
            self.arrow = self.obj('NSImage')
            self.menu = self.obj('NSMenu')
            self.array = self.obj('NSArray')
            self.result = self.obj('NSArray')
            self.cursor = self.obj('NSCursor')
            self.text = self.string('Token')
            self.display = self.string('Display')
            self.editing = self.string('Edit')
            self.object = self.obj('NSObject')
            self.attributes = self.obj('NSDictionary')
            self.events = []
            self.colors = {}
            self.width, self.cap = 1., 0
            self.control_size = 0
            self.has_menu = False
            self.flipped = True
            self.implements = set()
            self.autocomplete = False
            self.output = self.reserve()
            self.register(*('-[NSTokenAttachmentCell '+name+']' for name in (
                'backgroundColor', 'backgroundEdgeColor', 'spotlightColor', 'spotlightEdgeColor',
                'cellSize', 'cellBaselineOffset', '_drawAtomWithRect:cellFrame:',
                '_drawAtomPartsWithRect:cellFrame:', 'setIsSelected:', 'isSelected',
                'drawingStyle')))
            self.register(*('-[NSTokenFieldCell '+name+']' for name in (
                'tokenStyle', 'setTokenStyle:', 'completionDelay', 'setCompletionDelay:',
                'setDelegate:', 'delegate')))
            self.write(self.atom + 0x40, 'I', self.field)
            self.write(self.attachment + 0x10, 'I', self.object)
            self.functions.update({
                '_objc_assign_global': (2, self.assign),
                '_objc_assign_ivar': (3, lambda value, owner, offset: self.assign(value, owner + offset)),
                '_objc_assign_strongCast': (2, self.assign),
                '_floorf': (1, lambda value: float(floor(f32(value)))),
                '_ceilf': (1, lambda value: float(ceil(f32(value)))),
                '_roundf': (1, lambda value: float(floor(f32(value)+.5) if f32(value)>=0 else ceil(f32(value)-.5))),
            })
            self.on('*', 'retain', 0, lambda obj: obj)
            self.on('*', 'release', 0, lambda _: 0)
            self.on('NSTokenAttachment', 'setStringValue:', 1, lambda obj, string: self.record('string', string))
            self.on('NSTokenAttachment', 'atomAttachmentCell', 0, lambda _: self.atom)
            self.on('NSTokenAttachment', 'setDrawingAttributes:', 1, lambda _, attrs: self.record('attributes', attrs))
            self.on('NSTokenAttachmentCell', '_textAttributes', 0, lambda _: self.attributes)
            self.on('NSTokenAttachmentCell', 'setDrawingStyle:', 1, lambda _, flags: self.assign(flags, self.atom+0x48))
            self.on('NSTokenAttachmentCell', '_recacheString', 0, lambda _: 0)
            self.on('NSTokenAttachmentCell', '_recacheAll', 0, lambda _: 0)
            self.on('NSTokenAttachmentCell', '__normalImage', 0, lambda _: self.label)
            self.on('NSTokenAttachmentCell', 'attachment', 0, lambda _: self.attachment)
            self.on('NSTokenAttachment', 'hasAttachmentMenu', 0, lambda _: int(self.has_menu))
            self.on('NSTokenField', 'cell', 0, lambda _: self.cell)
            self.on('NSTokenField', 'tokenFieldCell', 0, lambda _: self.cell)
            self.on('NSTokenField', 'delegate', 0, lambda _: self.delegate)
            self.on('NSTokenField', '_autocompletesTyping', 0, lambda _: int(self.autocomplete))
            self.on('NSTokenFieldCell', 'controlSize', 0, lambda _: self.control_size)
            self.on('NSColor', 'colorWithDeviceRed:green:blue:alpha:', 4, self.color, '+')
            self.on('NSColor', 'set', 0, lambda obj: self.record('color', self.colors[obj]))
            self.on('NSBezierPath', 'defaultLineWidth', 0, lambda _: self.width, '+')
            self.on('NSBezierPath', 'defaultLineCapStyle', 0, lambda _: self.cap, '+')
            self.on('NSBezierPath', 'setDefaultLineWidth:', 1, self.line_width, '+')
            self.on('NSBezierPath', 'setDefaultLineCapStyle:', 1, self.line_cap, '+')
            self.on('NSBezierPath', 'strokeLineFromPoint:toPoint:', 4, self.stroke, '+')
            self.on('NSView', 'isFlipped', 0, lambda _: int(self.flipped))
            self.on('NSView', 'removeCursorRect:cursor:', 5, lambda *_: 0)
            self.on('NSCursor', 'arrowCursor', 0, lambda _: self.cursor, '+')
            self.on('NSImage', 'imageNamed:', 1, self.named, '+')
            self.on('NSImage', 'size', 0, lambda _: (9., 6.)) # original built-in shared bitmap extent
            self.on('NSImage', '_compositeFlipped:atPoint:fromRect:operation:fraction:', 9, self.composite)
            self.on('TokenDelegate', 'respondsToSelector:', 1, lambda _, sel: int(self.cstring(sel) in self.implements))

        def import_hook(self, cpu, pc, size, context):
            if self.imports.get(pc) == '_NSEqualRects':
                cpu.reg_write(UC_X86_REG_EIP, self.images['Foundation'].symbols['_NSEqualRects'])
                return
            super().import_hook(cpu, pc, size, context)

        def on(self, owner, selector, count, function, sign='-'):
            self.handlers[sign, owner, selector] = (count, function)

        def invoke(self, owner, selector, obj, *args, sign='-'):
            return self.call(f'{sign}[{owner} {selector}]', obj, 0, *args)

        def rect(self, owner, selector, obj, *args):
            self.call(f'-[{owner} {selector}]', self.output, obj, 0, *args)
            return self.read(self.output, '4f')

        def record(self, name, *args):
            self.events.append((name, *args))
            return 0

        def assign(self, value, location):
            self.write(location, 'I', value)
            return value

        def color(self, _, *rgba):
            obj = self.obj('NSColor')
            values = tuple(map(f32, rgba))
            self.colors[obj] = values
            self.record('new-color', values)
            return obj

        def line_width(self, _, value):
            self.width = f32(value)

        def line_cap(self, _, value):
            self.cap = value

        def stroke(self, _, *points):
            self.record('stroke', self.cap, self.width, tuple(map(f32, points)))

        def named(self, _, name):
            self.record('named-image', self.string_value(name))
            return self.arrow

        def composite(self, image, flip, x, y, sx, sy, w, h, op, alpha):
            self.record('image', 'arrow' if image == self.arrow else 'caption', flip,
                        tuple(map(f32, (x,y,sx,sy,w,h))), op, f32(alpha))

        def initialize_attachment(self):
            self.invoke('NSTokenAttachment', '_commonInitTokenAttachmentWithStringValue:representedObject:',
                        self.attachment, self.text, self.object)
            assert self.u32(self.attachment+0x10)==self.object
            assert self.u32(self.atom+0x48)==3
            assert len(self.colors)==5
            return [row[1] for row in self.events if row[0]=='new-color']

        def cell_size(self, size, text_size):
            self.control_size = size
            self.write(self.atom+0x18, '4f', *text_size, -1., -1.)
            result = self.invoke('NSTokenAttachmentCell', 'cellSize', self.atom)
            return tuple(map(f32,result))

        def draw(self, frame, selected=False, spotlight=False, has_menu=False, join=3, flipped=True):
            self.events.clear()
            self.has_menu, self.flipped = has_menu, flipped
            self.write(self.atom+0x44, 'I', int(selected))
            self.write(self.atom+0x48, 'I', join | (4 if spotlight else 0))
            self.invoke('NSTokenAttachmentCell', 'drawWithFrame:inView:', self.atom,
                        *map(word,frame), self.view)
            assert (self.width,self.cap)==(1.,0), 'Original draw leaked graphics state'
            return self.events.copy()

    return TokenMachine, word, f32


def verify_completion_setup(machine, f32):
    """Execute the original AppKit completion window's native setup path."""
    controller=machine.obj('NSTextViewCompletionController')
    classes=('NSTableColumn','NSTableView','NSScrollView','NSWindow','NSNumber')
    objects={name:machine.obj(name) for name in classes}

    def allocate(receiver,*args):
        name=machine.class_names[receiver]
        machine.record('alloc',name)
        return objects[name]

    machine.on('*','alloc',0,allocate,'+')
    machine.on('*','allocWithZone:',1,allocate,'+')
    machine.on('*','zone',0,lambda _:0)
    machine.on('NSNumber','numberWithInt:',1,
        lambda _,value:(machine.record('columnIdentifier',value),objects['NSNumber'])[1],'+')
    # Supply the ordinary scroll view frame measurement service. The
    # original controller alone decides the window, table and column contract.
    machine.on('NSScrollView','contentSizeForFrameSize:hasHorizontalScroller:hasVerticalScroller:borderType:',5,
        lambda _,width,height,hscroll,vscroll,border:
            (machine.record('scrollSize',f32(width),f32(height),hscroll,vscroll,border),(85.,100.))[1],'+')
    machine.on('*','initWithIdentifier:',1,lambda obj,*args:obj)
    machine.on('*','initWithFrame:',4,lambda obj,*args:
        (machine.record('frame',machine.objects[obj],*map(f32,args)),obj)[1])
    machine.on('NSWindow','initWithContentRect:styleMask:backing:defer:',7,
        lambda obj,x,y,width,height,style,backing,defer:
            (machine.record('window',*map(f32,(x,y,width,height)),style,backing,defer),obj)[1])
    machine.on('*','setWidth:',1,lambda obj,value:machine.record('width',machine.objects[obj],f32(value)))
    machine.on('*','setAlphaValue:',1,lambda obj,value:machine.record('alpha',f32(value)))
    for selector in ('setEditable:','setAutoresizingMask:','addTableColumn:','setDrawsGrid:',
        'setCornerView:','setHeaderView:','setColumnAutoresizingStyle:','setDelegate:',
        'setDataSource:','setTarget:','setBorderType:','setHasVerticalScroller:',
        'setDocumentView:','setTitle:','setContentView:','setHasShadow:','setOneShot:',
        '_setForceActiveControls:','setReleasedWhenClosed:','setLevel:'):
        machine.on('*',selector,1,lambda obj,value,selector=selector:
            machine.record(selector,machine.objects[obj],machine.objects.get(value,value)))
    machine.on('NSTableView','setDoubleAction:',1,
        lambda _,selector:machine.record('doubleAction',machine.cstring(selector)))
    machine.functions['_CGWindowLevelForKey']=(1,lambda key:(machine.record('windowLevel',key),75)[1])
    machine.invoke('NSTextViewCompletionController','_setupWindow',controller)
    events=machine.events
    assert [row for row in events if row[0]=='addTableColumn:']==[('addTableColumn:','NSTableView','NSTableColumn')]
    assert [row for row in events if row[0]=='alpha']==[('alpha',f32(0x3f6147ae))]
    required=(('scrollSize',100.,100.,0,1,0),('columnIdentifier',0),
        ('window',0.,0.,100.,100.,0,2,0),('setDrawsGrid:','NSTableView',0),
        ('setHeaderView:','NSTableView',0),('setCornerView:','NSTableView',0),
        ('setEditable:','NSTableColumn',0),('doubleAction','tableAction:'),
        ('setBorderType:','NSScrollView',0),('setHasVerticalScroller:','NSScrollView',1),
        ('setHasShadow:','NSWindow',1),('setOneShot:','NSWindow',1),
        ('_setForceActiveControls:','NSWindow',1),('setReleasedWhenClosed:','NSWindow',0),
        ('windowLevel',11))
    assert all(row in events for row in required),events
    assert machine.read(controller+4,'2I')==(objects['NSWindow'],objects['NSTableView'])
    print('Original shared completion setup: one column, vertical scrolling, shadow, 0.88 alpha and retained borderless window.')
    return controller


def verify_completion_table(machine, word, f32):
    """Execute the original stock table and column defaults used by completion."""
    table=machine.obj('NSTableView',0x240);column=machine.obj('NSTableColumn')
    machine.on('*','zone',0,lambda _:0)
    machine.on('*','init',0,lambda obj:obj)
    machine.on('*','initWithFrame:',4,lambda obj,*args:obj)
    machine.functions['_NSZoneCalloc']=(3,lambda zone,count,extent:machine.reserve(count*extent))
    machine.functions['_NSZoneMalloc']=(2,lambda zone,extent:machine.reserve(extent))
    machine.on('*','allocWithZone:',1,lambda receiver,_:machine.obj(machine.class_names[receiver]),'+')
    machine.on('*','alloc',0,lambda receiver:machine.obj(machine.class_names[receiver]),'+')
    machine.on('NSTableView','__ivar_setClickedRow:clickedColumn:',2,lambda *_:0)
    machine.on('NSColor','controlBackgroundColor',0,lambda _:machine.obj('NSColor'),'+')
    machine.on('NSColor','gridColor',0,lambda _:machine.obj('NSColor'),'+')
    machine.on('NSScroller','scrollerWidth',0,lambda _:15.,'+')
    machine.on('NSTableHeaderView','setTableView:',1,lambda *_:0)
    assert machine.invoke('NSTableView','initWithFrame:',table,*map(word,(0.,0.,100.,100.)))[0]==table
    assert machine.read(table+0x74,'3f')==(3.,2.,16.)
    machine.register('-[NSTableView _rectOfRowAssumingRowExists:]')
    machine.on('NSTableView','numberOfRows',0,lambda _:3)
    machine.on('NSTableView','_supportsVariableHeightRows',0,lambda _:0)
    machine.on('NSTableView','_isCurrentlyGapStyleDropTarget',0,lambda _:0)
    machine.on('NSTableView','bounds',0,lambda _:(0.,0.,85.,56.))
    machine.on('NSTableView','rowHeight',0,lambda obj:machine.read(obj+0x7c,'f')[0])
    defaults=machine.obj('NSUserDefaults')
    machine.on('NSUserDefaults','standardUserDefaults',0,lambda _:defaults,'+')
    machine.on('NSUserDefaults','objectForKey:',1,lambda *_:0)
    for row in range(3):
        assert machine.rect('NSTableView','rectOfRow:',table,row)==(0.,18.*row,85.,18.)
    # The carrier is linked against Tiger; apply the contemporary table-cell
    # path rather than the pre-10.4 compatibility behavior.
    machine.write(0xa208a7a1,'B',1)
    machine.write(0xa208a7a0,'B',0)
    machine.functions['__CFExecutableLinkedOnOrAfter']=(1,lambda _:1)
    machine.register('+[NSFont systemFontSize]','+[NSFont systemFontSizeForControlSize:]')
    font=machine.obj('NSFont')
    machine.on('NSFont','systemFontOfSize:',1,lambda _,bits:(machine.record('font',f32(bits)),font)[1],'+')
    for selector in ('setEditable:','setScrollable:','setDrawsBackground:','setFont:','setLineBreakMode:','setBackgroundColor:'):
        machine.on('*',selector,1,lambda obj,value,selector=selector:machine.record(selector,machine.objects[obj],value))
    machine.events.clear()
    assert machine.invoke('NSTableColumn','initWithIdentifier:',column,machine.string('content'))[0]==column
    assert ('font',13.) in machine.events and ('setFont:','NSTextFieldCell',font) in machine.events
    assert ('setDrawsBackground:','NSTextFieldCell',0) in machine.events
    assert ('setLineBreakMode:','NSTextFieldCell',4) in machine.events
    print('Original stock completion table: 16-point row, 18-point stride, 3x2 spacing and 13-point text cell.')


def verify_completion_layout(machine, controller, word, f32):
    """Replay original allocation before the real controller enters event tracking."""
    from unicorn import UC_HOOK_CODE
    from unicorn.x86_const import UC_X86_REG_EIP
    window,table=machine.read(controller+4,'2I')
    text=machine.obj('NSTokenTextView');parent=machine.obj('NSWindow');app=machine.obj('NSApplication')
    app_slot=machine.reserve();machine.write(app_slot,'I',app);machine.global_pointer('_NSApp',app_slot)
    words=machine.obj('NSArray');array=machine.obj('NSArray')
    font=machine.obj('NSFont');attributes=machine.obj('NSDictionary');original=machine.string('a')
    state={'items':[],'widths':{},'frame':(0.,0.,100.,100.),'result':None}
    machine.on('NSTokenTextView','window',0,lambda _:parent)
    machine.on('NSApplication','contextID',0,lambda _:1)
    machine.on('NSTextViewCompletionController','endDisplay',0,lambda _:0)
    machine.on('NSObject','cancelPreviousPerformRequestsWithTarget:selector:object:',3,lambda *_:0,'+')
    machine.on('NSWindow','_realWindowNumber',0,lambda _:1)
    machine.on('NSArray','alloc',0,lambda _:array,'+')
    machine.on('NSArray','initWithArray:',1,lambda obj,source:obj)
    machine.on('NSArray','count',0,lambda _:len(state['items']))
    machine.on('NSArray','objectAtIndex:',1,lambda _,index:state['items'][index])
    machine.on('NSWindow','frame',0,lambda _:state['frame'])
    machine.on('NSTokenTextView','convertPoint:toView:',3,lambda _,x,y,view:(f32(x),f32(y)))
    machine.on('NSWindow','convertBaseToScreen:',2,lambda _,x,y:(f32(x),f32(y)))
    # Independent text, table and scroll-view service inputs exercise the
    # original controller's row cap, measured width and placement equations.
    machine.on('NSTableView','rowHeight',0,lambda _:16.)
    machine.on('NSTableView','intercellSpacing',0,lambda _:(5.,2.))
    machine.on('NSFont','systemFontOfSize:',1,
        lambda _,size:(machine.record('fontSize',f32(size)),font)[1],'+')
    machine.on('NSDictionary','dictionaryWithObjectsAndKeys:',3,lambda *_:attributes,'+')
    machine.on('NSString','sizeWithAttributes:',1,lambda obj,_:(state['widths'][obj],15.))
    machine.on('NSScrollView','frameSizeForContentSize:hasHorizontalScroller:hasVerticalScroller:borderType:',5,
        lambda _,width,height,hscroll,vscroll,border:
            (machine.record('frameSize',f32(width),f32(height),hscroll,vscroll,border),(f32(width)+15.,f32(height)))[1],'+')
    machine.on('NSWindow','frameRectForContentRect:styleMask:',5,
        lambda _,x,y,width,height,style:(f32(x),f32(y),f32(width),f32(height)),'+')
    machine.on('NSWindow','setFrame:display:',5,
        lambda _,x,y,width,height,display:state.update(result=tuple(map(f32,(x,y,width,height)))))
    # This instruction follows the original setFrame:display: call in the
    # pinned i386 slice. Tracking and the real desktop are checked separately.
    machine.cpu.hook_add(UC_HOOK_CODE,lambda cpu,*_:cpu.reg_write(UC_X86_REG_EIP,machine.stop),
        begin=0x924f7e01,end=0x924f7e01)
    cases=(
        ([30.5,100.2,50.3],100,(50,144,121,56),101),
        ([10.]*20+[500.]*7,100,(50,-162,100,362),10),
        ([510.],100,(50,180,400,20),510),
        ([20.,21.],180,(50,162,180,38),21),
    )
    for widths,prior_width,expected,measured_width in cases:
        machine.write(controller+0xc,'6I',0,0,0,0,0,0)
        state.update(items=[machine.string('entry-'+str(i)) for i in range(len(widths))],
            frame=(0.,0.,float(prior_width),100.),result=None)
        state['widths']=dict(zip(state['items'],widths));machine.events.clear()
        machine.invoke('NSTextViewCompletionController',
            'displayCompletions:indexOfSelectedItem:forPartialWordRange:originalString:atPoint:forTextView:',
            controller,words,0,0,1,original,word(50.),word(200.),text)
        assert state['result']==expected,(state['result'],expected)
        assert machine.events==[('fontSize',12.),('frameSize',float(measured_width),100.,0,1,0)]
    print('Original completion allocation: 20 visible rows, 12-point text measurement and persistent 100–400 point width.')


def verify_completion_movement(machine):
    """The original editor owns preview casing, acceptance and Tab focus."""
    editor=machine.obj('NSTokenTextView');storage=machine.obj('NSTextStorage')
    window=machine.obj('NSWindow');next_view=machine.obj('NSView')
    machine.write(editor+0x54,'I',machine.field)
    state={'text':machine.string('a'),'selection':(1,0)}
    machine.on('NSTokenTextView','textStorage',0,lambda _:storage)
    machine.on('NSTextStorage','string',0,lambda _:state['text'])
    machine.on('NSString','length',0,lambda obj:len(machine.string_value(obj)))
    machine.on('NSString','substringWithRange:',2,lambda obj,lo,length:machine.string(machine.string_value(obj)[lo:lo+length]))
    machine.on('NSString','compare:options:range:',4,lambda obj,other,options,lo,length:
        0 if options==1 and machine.string_value(obj)[lo:lo+length].casefold()==machine.string_value(other).casefold() else 1)
    machine.on('NSString','mutableCopy',0,lambda obj:machine.string(machine.string_value(obj)))

    def replace(obj,lo,length,new):
        text=machine.string_value(obj)
        combined=machine.string(text[:lo]+machine.string_value(new)+text[lo+length:])
        machine.cfstring[obj]=machine.cfstring[combined]

    def inherited_completion(obj,value,lo,length,movement,final):
        machine.record('inheritedCompletion',machine.string_value(value),lo,length,movement,final)
        state['text']=value;state['selection']=(len(machine.string_value(value)),0)

    machine.on('NSString','replaceCharactersInRange:withString:',3,replace)
    machine.on('NSObject','insertCompletion:forPartialWordRange:movement:isFinal:',5,inherited_completion)
    machine.on('NSTokenTextView','selectedRange',0,lambda _:state['selection'])
    machine.on('NSTokenField','selectedCell',0,lambda _:machine.cell)
    machine.on('NSTokenFieldCell','class',0,lambda cls:cls,'+')
    machine.on('NSTokenFieldCell','isKindOfClass:',1,lambda *_:1)
    machine.on('NSTokenFieldCell','_string:tokenizeIndex:inTextStorage:',3,
        lambda _,value,index,store:machine.record('commit',machine.string_value(value),index,store==storage))
    machine.on('NSTokenField','nextValidKeyView',0,lambda _:next_view)
    machine.on('NSTokenTextView','window',0,lambda _:window)
    machine.on('NSWindow','makeFirstResponder:',1,lambda _,view:machine.record('tabFocus',view==next_view))
    cases=((0,0,'alpine',False,False),(0,1,'Alpine',False,False),
           (16,1,'Alpine',True,False),(17,1,'Alpine',True,True),(23,0,'alpine',False,False))
    for movement,final,word,commit,tab in cases:
        state.update(text=machine.string('a'),selection=(1,0));machine.events.clear()
        machine.invoke('NSTokenTextView','insertCompletion:forPartialWordRange:movement:isFinal:',editor,
            machine.string('Alpine'),0,1,movement,final)
        expected=[('inheritedCompletion',word,0,1,movement,final)]
        if commit:expected.append(('commit',word,len(word),True))
        if tab:expected.append(('tabFocus',True))
        assert machine.events==expected,(movement,final,machine.events,expected)
    print('Original non-final completion preserves typed case; Return and Tab tokenize, and Tab advances focus.')


def verify_clipboard(machine):
    """Execute the stock cell's default string and object archive services."""
    board=machine.obj('NSPasteboard');array=machine.obj('NSArray');types=machine.obj('NSArray')
    decoded=machine.obj('NSArray');data=machine.obj('NSData');mutable=machine.obj('NSMutableString')
    separators=machine.obj('NSCharacterSet')
    values=[machine.obj('NSObject'),machine.obj('NSObject')]
    titles={values[0]:machine.string('Alpha'),values[1]:machine.string('Beta')}
    state={'comma':True,'text':''}
    machine.write(machine.cell+0x3c,'I',machine.delegate)
    machine.implements={'tokenFieldCell:displayStringForRepresentedObject:'}
    machine.on('NSMutableString','alloc',0,lambda _:mutable,'+')
    machine.on('NSMutableString','initWithCapacity:',1,lambda obj,_:obj)
    machine.on('NSMutableString','appendString:',1,
        lambda _,text:state.update(text=state['text']+machine.string_value(text)))
    machine.on('NSArray','count',0,lambda _:len(values))
    machine.on('NSArray','objectAtIndex:',1,lambda _,index:values[index])
    machine.on('NSTokenFieldCell','tokenizingCharacterSet',0,lambda _:separators)
    machine.on('NSCharacterSet','characterIsMember:',1,lambda _,char:int(char==44 and state['comma']))

    def format_string(_,fmt,first,second):
        fmt=machine.string_value(fmt)
        if fmt=='%C ':return machine.string(chr(first)+' ')
        if fmt=='%@%@':return machine.string(machine.string_value(first)+machine.string_value(second))
        raise ValueError(fmt)

    def set_string(_,obj,key):
        text=state['text'] if obj==mutable else machine.string_value(obj)
        machine.record('string',text,machine.string_value(key));return 1

    machine.on('NSString','stringWithFormat:',3,format_string,'+')
    machine.on('TokenDelegate','tokenFieldCell:displayStringForRepresentedObject:',2,
        lambda _,cell,obj:titles[obj])
    machine.on('NSString','class',0,lambda cls:cls,'+')
    machine.on('NSString','isKindOfClass:',1,lambda *_:1)
    string_type=machine.string('NSStringPboardType');slot=machine.reserve()
    machine.write(slot,'I',string_type);machine.global_pointer('_NSStringPboardType',slot)
    machine.on('NSPasteboard','setString:forType:',2,set_string)
    machine.on('NSArchiver','archivedDataWithRootObject:',1,
        lambda _,obj:(machine.record('archive',obj==array),data)[1],'+')
    machine.on('NSPasteboard','setData:forType:',2,
        lambda _,obj,key:machine.record('data',obj==data,machine.string_value(key)))
    machine.on('NSPasteboard','types',0,lambda _:types)
    machine.on('NSArray','containsObject:',1,lambda _,obj:int(machine.string_value(obj)=='NSTokenFieldPboardType'))
    machine.on('NSPasteboard','dataForType:',1,
        lambda _,key:(machine.record('readData',machine.string_value(key)),data)[1])
    machine.on('NSUnarchiver','unarchiveObjectWithData:',1,
        lambda _,obj:(machine.record('decode',obj==data),decoded)[1],'+')
    for comma,text in ((True,'Alpha, Beta'),(False,'Alpha Beta')):
        state.update(comma=comma,text='');machine.events.clear()
        assert machine.invoke('NSTokenFieldCell','_delegateWriteTokens:toPasteboard:',machine.cell,array,board)[0]==1
        assert machine.events==[('string',text,'NSStringPboardType'),('archive',True),
            ('data',True,'NSTokenFieldPboardType')]
    machine.events.clear()
    assert machine.invoke('NSTokenFieldCell','_delegateTokensFromPasteboard:',machine.cell,board)[0]==decoded
    assert machine.events==[('readData','NSTokenFieldPboardType'),('decode',True)]
    # The view forwards an application-owned pasteboard operation directly.
    # Neither of the original default string/archive services is entered.
    machine.write(machine.field+0x5c,'I',machine.delegate)
    machine.implements={'tokenField:writeRepresentedObjects:toPasteboard:','tokenField:readFromPasteboard:'}
    machine.on('TokenDelegate','tokenField:writeRepresentedObjects:toPasteboard:',3,
        lambda _,field,objects,pasteboard:(machine.record('customWrite',field,objects,pasteboard),1)[1])
    machine.on('TokenDelegate','tokenField:readFromPasteboard:',2,
        lambda _,field,pasteboard:(machine.record('customRead',field,pasteboard),decoded)[1])
    machine.events.clear()
    assert machine.invoke('NSTokenField','tokenFieldCell:writeRepresentedObjects:toPasteboard:',
                          machine.field,machine.cell,array,board)[0]==1
    assert machine.invoke('NSTokenField','tokenFieldCell:readFromPasteboard:',machine.field,machine.cell,board)[0]==decoded
    assert machine.events==[('customWrite',machine.field,array,board),('customRead',machine.field,board)]
    print('Original clipboard writes comma-aware display strings and an archive by default; custom delegates own the pasteboard operation.')


def verify_initializer_and_copy_declaration(machine):
    """The original initializer and native editor entry point own these calls."""
    machine.on('NSTokenFieldCell','initTextCell:',1,lambda obj,value:
               (machine.record('initTextCell',machine.string_value(value)),obj)[1])
    machine.on('NSTokenFieldCell','setStringValue:',1,lambda _,value:
               machine.record('setStringValue',machine.string_value(value)))
    machine.invoke('NSTokenFieldCell','init',machine.cell)
    assert machine.events==[('initTextCell',''),('setStringValue','Field')]

    editor=machine.obj('NSTokenTextView');board=machine.obj('NSPasteboard')
    storage=machine.obj('NSTextStorage');types=machine.obj('NSArray')
    string_type=machine.string('NSStringPboardType');slot=machine.reserve()
    machine.write(slot,'I',string_type);machine.global_pointer('_NSStringPboardType',slot)
    machine.write(editor+0x54,'I',machine.field)
    machine.on('NSPasteboard','generalPasteboard',0,lambda _:board,'+')
    machine.on('NSArray','arrayWithObjects:',2,lambda _,first,last:
               (machine.record('types',machine.string_value(first),last),types)[1],'+')
    machine.on('NSPasteboard','declareTypes:owner:',2,lambda obj,value,owner:
               machine.record('declare',obj==board,value==types,owner==editor))
    machine.on('NSTokenField','selectedCell',0,lambda _:machine.cell)
    machine.on('NSTokenFieldCell','class',0,lambda cls:cls,'+')
    machine.on('NSTokenFieldCell','isKindOfClass:',1,lambda *_:1)
    machine.on('NSTokenTextView','textStorage',0,lambda _:storage)
    machine.on('NSTokenTextView','selectedRange',0,lambda _:(1,2))
    machine.on('NSTokenFieldCell','_writeTokensInCharacterRange:textStorage:toPasteboard:',4,
               lambda obj,first,count,text,paste:machine.record('write',obj==machine.cell,
                   first,count,text==storage,paste==board))
    machine.events.clear()
    machine.invoke('NSTokenTextView','copy:',editor,0)
    assert machine.events==[('types','NSStringPboardType',0),('declare',True,True,True),
                           ('write',True,1,2,True,True)]
    print('Original native initializer sets Field after empty text-cell initialization; copy declares the public string type with the editor as owner.')


def verify_legacy_cell_setup(machine):
    """Replay the original token field's conversion of an archived text cell."""
    old=machine.obj('NSTextFieldCell');types=machine.obj('NSArray')
    string_type=machine.string('NSStringPboardType');slot=machine.reserve()
    machine.write(slot,'I',string_type);machine.global_pointer('_NSStringPboardType',slot)
    def cls(name):return next(pointer for pointer,label in machine.class_names.items() if label==name)
    field_class,token_class,cell_class=map(cls,('NSTokenField','NSTokenFieldCell','NSTextFieldCell'))
    machine.on('NSTokenField','class',0,lambda _:field_class)
    machine.on('NSTokenField','cellClass',0,lambda _:token_class,'+')
    machine.on('NSTokenField','cell',0,lambda _:old)
    machine.on('NSTokenField','zone',0,lambda _:0)
    machine.on('NSTextFieldCell','class',0,lambda obj:obj,'+')
    machine.on('NSTextFieldCell','isKindOfClass:',1,lambda _,value:int(value==cell_class))
    machine.on('NSTokenFieldCell','allocWithZone:',1,lambda *_:machine.cell,'+')
    machine.on('NSTokenFieldCell','initTextCell:',1,lambda obj,value:
               (machine.record('init',machine.string_value(value)),obj)[1])
    machine.on('*','autorelease',0,lambda obj:obj)
    values=[('controlSize','setControlSize:',1),('isEnabled','setEnabled:',1),
            ('isSelectable','setSelectable:',1),('isBezeled','setBezeled:',1),
            ('isEditable','setEditable:',1),('bezelStyle','setBezelStyle:',0),
            ('drawsBackground','setDrawsBackground:',1),
            ('backgroundColor','setBackgroundColor:',machine.obj('NSColor')),
            ('textColor','setTextColor:',machine.obj('NSColor')),
            ('placeholderString','setPlaceholderString:',machine.string('placeholder')),
            ('placeholderAttributedString','setPlaceholderAttributedString:',machine.obj('NSAttributedString')),
            ('alignment','setAlignment:',2),('isScrollable','setScrollable:',0),('wraps','setWraps:',1),
            ('font','setFont:',machine.obj('NSFont')),('tag','setTag:',42),
            ('sendsActionOnEndEditing','setSendsActionOnEndEditing:',1),
            ('objectValue','setObjectValue:',machine.string('legacy'))]
    for getter,setter,value in values:
        machine.on('NSTextFieldCell',getter,0,lambda _,value=value:value)
        machine.on('NSTokenFieldCell',setter,1,lambda obj,value,setter=setter:
                   machine.record(setter,obj==machine.cell,value))
    machine.on('NSTokenField','setCell:',1,lambda _,value:machine.record('cell',value==machine.cell))
    machine.on('NSTokenFieldCell','setImportsGraphics:',1,lambda obj,value:
               machine.record('imports',obj==machine.cell,value))
    machine.on('NSArray','arrayWithObjects:',2,lambda _,first,last:
               (machine.record('types',machine.string_value(first),last),types)[1],'+')
    machine.on('NSTokenField','registerForDraggedTypes:',1,lambda _,value:
               machine.record('register',value==types))
    machine.invoke('NSTokenField','_setup',machine.field)
    expected=[('init','')]+[(setter,True,value) for getter,setter,value in values]
    expected.extend([('cell',True),('imports',True,1),('types','NSStringPboardType',0),('register',True)])
    assert machine.events==expected,machine.events
    print('Original legacy text-cell conversion copies eighteen property values, enables graphics imports and registers public string drag input.')


def verify(reference):
    TokenMachine, word, f32 = machine_type(reference)
    m = TokenMachine()
    palette = m.initialize_attachment()
    assert len(palette)==5 and all(color[3]==1 for color in palette)
    # Distinct color roles, including opaque selected fill and two spotlight inks.
    assert all(a[0]>b[0] for a,b in ((palette[0],palette[1]),(palette[2],palette[3]),(palette[0],palette[2])))
    print('Original calibrated token palette (device color inputs):', palette)
    for size, caption in product(range(3), ((0.,0.),(21.,13.),(103.,19.))):
        width,height=m.cell_size(size,caption)
        assert (width,height)==(caption[0]+34,(17,14,11)[size])
        baseline=tuple(map(f32,m.invoke('NSTokenAttachmentCell','cellBaselineOffset',m.atom)))
        assert baseline==(0.,-3.)
        assert m.rect('NSTokenAttachmentCell','drawingRectForCellFrame:',m.atom,*map(word,(7.,11.,width,height)))==(11.,11.,width-6,height)
    print('Original attachment sizing: caption advance +34, 17/14/11 point height, baseline -3, horizontal visible inset 4/2.')

    count=0
    for size, selected, spotlight, menu, join, flipped in product(range(3),(False,True),(False,True),(False,True),range(4),(False,True)):
        w,h=m.cell_size(size,(24.,12.))
        frame=(7.,11.,w,h)
        events=m.draw(frame,selected,spotlight,menu,join,flipped)
        inks=[row[1] for row in events if row[0]=='color']
        expected=[palette[4]] if selected else [palette[3],palette[2]] if spotlight else [palette[1],palette[0]]
        assert inks==expected,(frame,selected,spotlight,inks,expected)
        strokes=[row for row in events if row[0]=='stroke']
        assert len(strokes)==(1 if join in (0,3) else 2)*len(expected)
        assert strokes[0][2]==h-1
        arrows=[row for row in events if row[0]=='named-image']
        assert arrows==([('named-image','NSTokenPopDownArrow')] if (selected or spotlight) and menu and join==3 else [])
        caption=[row for row in events if row[:2]==('image','caption')]
        assert len(caption)==1 and caption[0][2]==int(flipped) and caption[0][3][:2]==(25.,11.+h) and caption[0][4:]==(2,1.)
        count+=1
    print(f'{count} original attachment paint routes verified colors, rounded/joined strokes, caption and menu-arrow visibility.')
    # The arrow is resolved through the original shared kit bitmap table,
    # whose source allocation is read by the private raster replay.
    source=m.app.symbols['_builtInIcons']
    entries=[]
    for offset in range(0x183):
        name,x,y,w,h,kind,flags,_unused=m.read(source+16*offset,'I4H2BH')
        if name and m.cstring(name)=='NSTokenPopDownArrow':
            entries.append((x,y,w,h,kind,flags))
    assert entries==[(116,159,9,6,5,0)]
    print('Original menu arrow is the 9 by 6 Mac color shared-bitmap primitive.')
    container=m.obj('NSTextContainer')
    m.write(m.cell+0x5c,'I',container)
    m.on('NSTokenFieldCell','_isEditing',0,lambda _:0)
    m.on('NSTokenFieldCell','_setCurrentlyEditing:',1,lambda *_:0)
    m.on('NSTokenFieldCell','controlView',0,lambda _:m.field)
    m.on('NSTokenField','bounds',0,lambda _:frame)
    m.on('NSTextContainer','setContainerSize:',2,lambda _,w,h:m.record('container',f32(w),f32(h)))
    m.on('NSObject','drawWithFrame:inView:',5,lambda _,*args:m.record('field',tuple(map(f32,args[:4])),args[4]))
    m.on('NSTokenFieldCell','_tokenizeDirtyTokens',0,lambda _:m.record('tokenize'))
    m.on('NSTokenFieldCell','_drawInsertionPointIfNecessary',0,lambda _:m.record('insertion'))
    for width,height in ((84.,22.),(160.,48.),(420.,74.)):
        frame=(0.,0.,width,height)
        m.events.clear()
        m.invoke('NSTokenFieldCell','drawWithFrame:inView:',m.cell,*map(word,frame),m.field)
        assert m.events[:3]==[('container',width-4.,9000000.),('field',frame,m.field),('tokenize',)],m.events
    print('Original field keeps the inherited bezel, unbounded vertical token layout and width minus four.')


    # Decode and execute the original public defaults and delegate forwarding.
    m.on('NSCharacterSet','characterSetWithCharactersInString:',1,lambda _,strptr: m.record('tokenizer',m.string_value(strptr)), '+')
    cls=next(ptr for ptr,name in m.class_names.items() if name=='NSTokenFieldCell')
    m.events.clear()
    m.invoke('NSTokenFieldCell','defaultTokenizingCharacterSet',cls,sign='+')
    assert m.events==[('tokenizer',',')]
    for style in range(3):
        m.invoke('NSTokenFieldCell','setTokenStyle:',m.cell,style)
        assert m.invoke('NSTokenFieldCell','tokenStyle',m.cell)[0]==style
    for delay in (-1.,0.,.2,1.):
        lo,hi=struct.unpack('<II',struct.pack('<d',delay))
        m.invoke('NSTokenFieldCell','setCompletionDelay:',m.cell,lo,hi)
        assert m.read(m.cell+0x30,'d')[0]==delay

    selectors={
        'displayStringForRepresentedObject:': (m.object,m.display,m.object),
        'editingStringForRepresentedObject:': (m.object,m.editing,0),
        'representedObjectForEditingString:': (m.editing,m.object,m.editing),
        'styleForRepresentedObject:': (m.object,1,2),
        'menuForRepresentedObject:': (m.object,m.menu,0),
        'hasMenuForRepresentedObject:': (m.object,1,0),
    }
    m.invoke('NSTokenFieldCell','setTokenStyle:',m.cell,2)
    for exposed in (False,True):
        m.write(m.field+0x5c,'I',m.delegate if exposed else 0)
        for name,(value,result,fallback) in selectors.items():
            m.implements={'tokenField:'+name} if exposed else set()
            m.on('TokenDelegate','tokenField:'+name,2,lambda _,field,obj,result=result,value=value:
                 result if (field,obj)==(m.field,value) else (_ for _ in ()).throw(AssertionError('delegate arguments')))
            observed=m.invoke('NSTokenField','tokenFieldCell:'+name,m.field,m.cell,value)[0]
            assert observed==(result if exposed else fallback),(name,exposed,observed,fallback)
        name='shouldAddObjects:atIndex:'
        m.implements={'tokenField:'+name} if exposed else set()
        m.on('TokenDelegate','tokenField:'+name,3,lambda _,field,obj,index:
             m.result if (field,obj,index)==(m.field,m.array,3) else 0)
        assert m.invoke('NSTokenField','tokenFieldCell:'+name,m.field,m.cell,m.array,3)[0]==(m.result if exposed else m.array)
        m.autocomplete=exposed
        m.on('TokenDelegate','tokenField:completionsForSubstring:indexOfToken:indexOfSelectedItem:',4,
             lambda _,field,text,index,out: (m.write(out,'I',2),m.result)[1]
             if (field,text,index)==(m.field,m.text,3) else 0)
        m.write(m.output,'I',0xffffffff)
        result=m.invoke('NSTokenField','tokenFieldCell:completionsForSubstring:indexOfToken:indexOfSelectedItem:',
                        m.field,m.cell,m.text,3,m.output)[0]
        assert result==(m.result if exposed else 0) and m.u32(m.output)==(2 if exposed else 0xffffffff)
    print('Original token style, separator, delay setter and cell-to-field delegate defaults/forwarding verified.')

    # The token boundary scanner executes the original method over the normal
    # AppKit string/scanner and separator services, including attachment chars.
    scanner, plain_set, fancy_set, empty_set = (m.obj(name) for name in ('NSScanner','NSCharacterSet','NSCharacterSet','NSCharacterSet'))
    scan = {'text':'','index':0}
    sets = {plain_set:',;', fancy_set:',;\ufffc', empty_set:''}
    m.write(m.cell+0x44,'2I',plain_set,fancy_set)
    m.register('-[NSTokenFieldCell _string:tokenRangeForIndex:]')

    def start_scan(_, string):
        scan.update(text=m.string_value(string),index=0)
        return scanner

    def advance(_, charset, output):
        initial=scan['index']
        while scan['index']<len(scan['text']) and scan['text'][scan['index']] not in sets[charset]:
            scan['index']+=1
        return int(scan['index']!=initial)

    m.on('NSScanner','scannerWithString:',1,start_scan,'+')
    m.on('NSScanner','setCharactersToBeSkipped:',1,lambda _,value: None)
    m.on('NSScanner','scanUpToCharactersFromSet:intoString:',2,advance)
    m.on('NSScanner','scanLocation',0,lambda _:scan['index'])
    m.on('NSScanner','setScanLocation:',1,lambda _,index:scan.update(index=index))
    m.on('NSScanner','isAtEnd',0,lambda _:int(scan['index']>=len(scan['text'])))
    m.on('NSCharacterSet','characterSetWithCharactersInString:',1,lambda _,value:empty_set,'+')
    m.on('NSCharacterSet','characterIsMember:',1,lambda obj,value:int(chr(value) in sets[obj]))
    m.on('NSString','length',0,lambda obj:len(m.string_value(obj)))
    m.on('NSString','characterAtIndex:',1,lambda obj,index:ord(m.string_value(obj)[index]))
    for value,index,expected in [
            ('alpha,beta',1,(0,6)),('alpha,beta',5,(0,6)),
            ('alpha,beta',6,(6,4)),('alpha,beta',10,(6,4)),
            ('a; b',3,(2,2)),('a,',2,(2,0)),
            ('\ufffcalpha',3,(1,5))]:
        string=m.string(value)
        result=m.invoke('NSTokenFieldCell','_string:tokenRangeForIndex:',m.cell,string,index)
        assert result==expected,(value,index,result,expected)
    assert m.invoke('NSTokenFieldCell','_string:objectValueTokenRangeForIndex:',m.cell,m.string('a\ufffcb'),1)==(1,1)
    print('Original separator scanning and atomic attachment object-range behavior verified.')

    # Plain style inserts the display string plus the most recently typed
    # separator (when present). The native object-value routine scans that
    # literal text and looks up the resulting whole string in its token store.
    assert m.string_value(0xa2082738)=='%@%@' and m.string_value(0xa2082798)=='%@'
    handlers,methods,implements=dict(m.handlers),dict(m.methods),set(m.implements)
    prior_store,prior_dirty=m.read(m.cell+0x40,'I')[0],m.read(m.cell+0x68,'I')[0]
    prior_delegate,prior_separator=m.u32(m.cell+0x3c),m.u32(m.cell+0x6c)
    storage,store,objects=(m.obj(name) for name in ('NSMutableAttributedString','NSMutableDictionary','NSMutableArray'))
    plain_state={'raw':'','values':[]}
    mapped={'rawOne':m.string('represented1'),'rawTwo':m.string('represented2')}
    try:
        m.write(m.cell+0x40,'I',store);m.write(m.cell+0x68,'I',0)
        m.register(*('-[NSTokenFieldCell '+name+']' for name in (
            '_computeObjectValue:generateTokenStore:','_representedObjectForString:allowNULL:',
            '_tokenizeDirtyTokens','_string:objectValueTokenRangeForIndex:')))
        m.on('NSTokenFieldCell','currentEditor',0,lambda _:0)
        m.on('NSTokenFieldCell','attributedStringValue',0,lambda _:storage)
        m.on('NSMutableAttributedString','mutableCopy',0,lambda obj:obj)
        m.on('NSMutableAttributedString','autorelease',0,lambda obj:obj)
        m.on('NSMutableAttributedString','string',0,lambda _:m.string(plain_state['raw']))
        m.on('NSMutableAttributedString','length',0,lambda _:len(plain_state['raw']))
        m.on('NSMutableAttributedString','fixAttachmentAttributeInRange:',2,lambda *_:None)
        m.on('NSMutableAttributedString','attribute:atIndex:effectiveRange:',3,lambda *_:0)
        m.on('NSString','substringWithRange:',2,lambda obj,start,length:
             m.string(m.string_value(obj)[start:start+length]))
        m.on('NSMutableDictionary','objectForKey:',1,lambda _,key:mapped.get(m.string_value(key),0))
        m.on('NSMutableArray','addObject:',1,lambda _,value:plain_state['values'].append(m.string_value(value)))
        for raw,expected in [
            ('rawOne',['represented1']),('rawOnerawTwo',['rawOnerawTwo']),
            ('rawOne,rawTwo',['rawOne,','represented2']),('rawOne,rawTwo,',['rawOne,','rawTwo,']),
            ('a,,b',['a,',',','b']),(' rawOne ',[' rawOne ']),('',[])]:
            plain_state.update(raw=raw,values=[])
            m.invoke('NSTokenFieldCell','_computeObjectValue:generateTokenStore:',m.cell,objects,0)
            assert plain_state['values']==expected,(raw,plain_state['values'],expected)

        # The original native tokenizer chooses style after the first
        # represented-object callback, and asks again using untrimmed text
        # for the plain style before forwarding the final array/range.
        whitespace=m.obj('NSCharacterSet');sets[whitespace]=' \t'
        m.write(m.cell+0x3c,'I',m.delegate)
        m.implements={'tokenFieldCell:representedObjectForEditingString:',
                      'tokenFieldCell:styleForRepresentedObject:'}
        m.on('NSCharacterSet','whitespaceCharacterSet',0,lambda _:whitespace,'+')
        m.on('NSString','mutableCopy',0,lambda obj:m.string(m.string_value(obj)))
        m.on('NSString','retain',0,lambda obj:obj)
        m.on('NSString','autorelease',0,lambda obj:obj)
        m.on('NSString','release',0,lambda _:None)
        m.on('NSString','stringByTrimmingCharactersInSet:',1,lambda obj,chars:
             m.string(m.string_value(obj).strip(sets[chars])))
        def replace(obj,start,length,value):
            current=m.string_value(obj)
            replacement=m.string(current[:start]+m.string_value(value)+current[start+length:])
            m.cfstring[obj]=m.cfstring[replacement]
        m.on('NSString','replaceCharactersInRange:withString:',3,replace)
        trace={'events':[],'style':2,'reject':False,'value':None}
        def represented(_,cell,value):
            trace['events'].append(('represented',m.string_value(value)))
            return 0 if trace['reject'] else value
        def style(_,cell,value):
            trace['events'].append(('style',m.string_value(value) if value else None))
            return trace['style']
        def array(_,value):
            trace['value']=m.string_value(value)
            return m.array
        m.on('TokenDelegate','tokenFieldCell:representedObjectForEditingString:',2,represented)
        m.on('TokenDelegate','tokenFieldCell:styleForRepresentedObject:',2,style)
        m.on('NSArray','arrayWithObject:',1,array,'+')
        m.on('NSTokenFieldCell','_addRepresentedObjects:toAttributedString:atRange:',4,
             lambda _,array,storage,start,length:trace['events'].append(('add',trace['value'],start,length)))
        for raw,index,style_code,reject,expected in [
            (' alpha ,',2,2,False,[('represented','alpha'),('style','alpha'),('add','alpha',0,8)]),
            (' alpha ,',2,1,False,[('represented','alpha'),('style','alpha'),('represented',' alpha '),('add',' alpha ',0,8)]),
            (',',0,2,False,[('add','',0,1)]),
            (' \t,',1,2,False,[('add',' \t',0,3)]),
            ('unknown,',3,2,True,[('represented','unknown'),('style',None)]),
            ('alpha\n,',2,2,False,[('represented','alpha\n'),('style','alpha\n'),('add','alpha\n',0,7)])]:
            trace.update(events=[],style=style_code,reject=reject,value=None)
            m.invoke('NSTokenFieldCell','_string:tokenizeIndex:inTextStorage:',m.cell,m.string(raw),index,storage)
            assert trace['events']==expected,(raw,trace['events'],expected)
            assert m.string_value(m.u32(m.cell+0x6c))==','
    finally:
        m.handlers=handlers;m.methods=methods;m.implements=implements
        m.write(m.cell+0x40,'I',prior_store);m.write(m.cell+0x68,'I',prior_dirty)
        m.write(m.cell+0x3c,'I',prior_delegate);m.write(m.cell+0x6c,'I',prior_separator)
    print('Original plain token values preserve literal separators and adjacent text, with exact display-string object lookup.')
    print('Original tokenizer delegate order, plain whitespace, empty separator and nil represented-object behavior verified.')

    # Backspace with a collapsed range first selects one attachment. Deleting
    # a selected attachment and deleting ordinary text take the inherited path.
    editor=m.obj('NSTokenTextView'); storage=m.obj('NSTextStorage')
    attachment=m.attachment; token_text=m.string('\ufffcx'); replacement=m.string('')
    deletion={'selection':(1,0),'allow':True}
    m.on('NSObject','textView:shouldChangeTextInRange:replacementString:',4,lambda *_:int(deletion['allow']))
    m.on('NSTokenTextView','textStorage',0,lambda _:storage)
    m.on('NSTokenTextView','selectedRange',0,lambda _:deletion['selection'])
    m.on('NSTokenTextView','setSelectedRange:',2,lambda _,location,length:deletion.update(selection=(location,length)))
    m.on('NSTextStorage','string',0,lambda _:token_text)
    m.on('NSTextStorage','attribute:atIndex:effectiveRange:',3,lambda *_:attachment)
    m.on('NSTokenAttachment','attachmentCell',0,lambda _:m.atom)
    m.on('NSTokenAttachmentCell','class',0,lambda cls:cls,'+')
    m.on('NSTokenAttachmentCell','isKindOfClass:',1,lambda *_:1)
    for location,selection,allow,change,expected in (
            (0,(1,0),True,False,(0,1)),(0,(0,1),True,True,(0,1)),
            (1,(2,0),True,True,(2,0)),(0,(1,0),False,False,(1,0))):
        deletion.update(selection=selection,allow=allow)
        result=m.invoke('NSTokenFieldCell','textView:shouldChangeTextInRange:replacementString:',m.cell,
                        editor,location,1,replacement)[0]
        assert bool(result&255)==change and deletion['selection']==expected,(location,selection,deletion,result)
    for commit in (False,True):
        m.events.clear()
        m.on('NSTokenTextView','_validateAndCommitTokens',0,lambda _:int(commit))
        m.on('NSObject','insertNewline:',1,lambda *_:m.record('inherited-return'))
        m.invoke('NSTokenTextView','insertNewline:',editor,0)
        assert m.events==([] if commit else [('inherited-return',)])
    print('Original first deletion selects the token, second removes it; Return commits pending tokens before inherited actions.')

    from trace import DVD, TigerDVD
    with DVD.open('rb') as disk:
        dvd=TigerDVD(disk)
        data=dvd.fork(dvd.entries[FAX_NIB])
        assert sha256(data).hexdigest()==FAX_SHA
        objects=plistlib.loads(data)['$objects']
        assert 'NSTokenField' in objects and 'faxToTokenField' in objects
    print('Original printing plug-in Fax Addresses archive contains NSTokenField and faxToTokenField.')
    completion=TokenMachine()
    controller=verify_completion_setup(completion,f32)
    verify_completion_table(TokenMachine(),word,f32)
    verify_completion_layout(completion,controller,word,f32)
    verify_completion_movement(TokenMachine())
    verify_clipboard(TokenMachine())
    verify_initializer_and_copy_declaration(TokenMachine())
    verify_legacy_cell_setup(TokenMachine())
    return True


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reference',type=Path,required=True)
    args=parser.parse_args()
    assert verify(args.reference.resolve())
    print('Tiger trace verified')
