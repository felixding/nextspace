"""Replay pinned i386 Tiger NSColorWell drawing and ordinary input decisions."""
from collections import deque
from hashlib import sha256
from itertools import product
from math import ceil, floor
import os
from pathlib import Path
import struct
import sys

EVIDENCE = Path(__file__).resolve().parents[1]
os.environ.setdefault('LIBUNICORN_PATH', str(EVIDENCE / 'scroller-trace'))
sys.path[:0] = [str(EVIDENCE / path) for path in (
    'pane-caption-proof', 'brushed-metal/unfocused-shadow/packages')]
from machine import Machine, f32, word
from trace import dvd_inputs, DVD
from unicorn.x86_const import UC_X86_REG_EAX, UC_X86_REG_ECX, UC_X86_REG_EDX, UC_X86_REG_EIP

OWNER = 'NSColorWell'

def method(selector):
    return f'-[{OWNER} {selector}]'

class WellMachine(Machine):
    def import_hook(self, cpu, pc, size, context):
        symbol = self.imports.get(pc)
        if symbol in ('_CGContextGetCTM', '_CGContextGetBaseCTM'):
            out,_ = self.args(2)
            self.write(out,'6f',*self.ctm if symbol=='_CGContextGetCTM' else (1.,0.,0.,1.,0.,0.))
            self.ret(out,out)
            return
        if symbol in ('_NSDivideRect', '_NSPointInRect', '_NSIsEmptyRect', '_CGAffineTransformInvert'):
            library = 'CoreGraphics' if symbol.startswith('_CG') else 'Foundation'
            cpu.reg_write(UC_X86_REG_EIP, self.images[library].symbols[symbol])
            return
        super().import_hook(cpu, pc, size, context)


def fixture():
    vm = WellMachine(dvd_inputs('AppKit', 'Foundation', 'CoreGraphics'))
    assert sha256(vm.app.data).hexdigest() == '163799728e45c77c58f376812b4c8d8ff0e187e70d4ee7a3215b7184f2f5c7a8'
    assert vm.app.symbols[method('_drawBorderInRect:')] == 0x9232f7af
    assert vm.app.symbols[method('drawColor')] == 0x9232fb9f
    assert vm.app.symbols[method('mouseDown:')] == 0x923e24f3
    return vm


def drawing(vm):
    from runpy import run_path
    resource = run_path(str(EVIDENCE.parent / 'preview/extract-artwork.py'))
    extras = resource['intel_theme_resources'](DVD)
    start = vm.app.symbols['_gThemeResourceTable']
    end = min(addr for addr in vm.app.symbols.values() if addr > start)
    entries = {key: (ident, frame) for key, ident, frame in
               struct.iter_unpack('<IHH', vm.cpu.mem_read(start, end-start)) if ident}
    objects = {}; images = {}; patterns = {}; calls = []; shapes = []
    well, window, graphics, color, shadow = (vm.obj(name) for name in
       (OWNER, 'NSWindow', 'NSGraphicsContext', 'NSColor', 'ShadowColor'))
    vm.write(well+0x30, 'I', window)
    vm.write(well+0x5c, 'I', color)
    vm.register(method('_drawBorderInRect:'), method('drawColor'), method('_hasKeyboardFocus'),
                method('drawWellInside:'), '-[NSColor drawSwatchInRect:]', '-[NSWindow _hasGradientBackground]')
    vm.global_pointer('_NSZeroRect', vm.reserve(16))
    vm.functions['_floorf'] = (1, lambda v: float(floor(f32(v))))
    vm.functions['_ceilf'] = (1, lambda v: float(ceil(f32(v))))
    vm.functions['_CGContextTranslateCTM'] = (3, lambda _, x, y: calls.append(('translate', f32(x), f32(y))))
    vm.functions['_CGContextScaleCTM'] = (3, lambda _, x, y: calls.append(('scale', f32(x), f32(y))))
    def lookup(pattern):
        key = vm.cpu.reg_read(UC_X86_REG_EAX)
        ident, frame = entries[key]; assert key >> 19 == 19
        if key not in objects:
            raw=resource['resource'](extras,b'pxm#',ident)
            h,w,depth,mask,_,_,palette,count=struct.unpack_from('<8H',raw,8)
            atlas=resource['sprite'](extras,ident,w,h,count,(depth,mask),palette)
            stride=w*h*4; pic=atlas[frame*stride:(frame+1)*stride]
            image=vm.obj('NSImage'); objects[key]=image; images[image]=(ident,frame,w,h,pic)
            assert all(max(r,g,b)<=a for r,g,b,a in struct.iter_unpack('4B',pic))
        image=objects[key]
        if pattern:
            if key not in patterns:patterns[key]=vm.obj('PatternColor')
            image=patterns[key]
        calls.append(('lookup', key & 0x7ffff, images[objects[key]][:4]))
        vm.ret(image)
    vm.hook('_GetThemeImage', lambda *_: lookup(False))
    vm.hook('_GetThemePattern', lambda *_: lookup(True))
    def composite(image, flipped, x,y,sx,sy,w,h,op,alpha):
        calls.append(('cap', images[image][:2], flipped, tuple(map(f32,(x,y,sx,sy,w,h))),op,f32(alpha)))
    def stretch(image,*args):
        calls.append(('stretch',images[image][:2],tuple(map(f32,args[:8])),args[8],f32(args[9])))
    def trace_tile(*_):
        x,y,w,h,p,upper,vertical,flipped=vm.args(8)
        key=next(key for key,value in patterns.items() if value==p)
        calls.append(('tile',images[objects[key]][:2],tuple(map(f32,(x,y,w,h))),upper,vertical,flipped))
    vm.hook('_TileHalfImage',trace_tile)
    vm.hook('_NSRectClip',lambda *_:vm.ret())
    vm.hook('_NSRectFillUsingOperation',lambda *_:(calls.append(('pattern-fill',tuple(map(f32,vm.args(4))),vm.args(1,4)[0])),vm.ret()))
    vm.functions['_CGContextSetPatternPhase']=(3,lambda _,x,y:calls.append(('phase',f32(x),f32(y))))
    vm.hook('__NSSetFocusRingStyle',lambda *_: (calls.append(('focus',vm.args(3)[1:])),vm.ret()))
    vm.hook('__NSClearFocusRingStyle',lambda *_: (calls.append(('clear-focus',vm.args(1)[0])),vm.ret()))
    vm.hook('__NSDrawCarbonThemeBezel',lambda *_: (calls.append(('bezel',tuple(map(f32,vm.args(4))),vm.args(2,4))),vm.ret()))
    vm.hook('__NSDrawCarbonThemeListBox',lambda *_: (calls.append(('listbox',tuple(map(f32,vm.args(4))),vm.args(3,4))),vm.ret()))
    def shadow_fill(*_):
        ptr,count,op=vm.args(3)
        shapes.append(('shadow',tuple(vm.read(ptr+16*i,'4f') for i in range(count)),op))
        vm.ret()
    vm.hook('_NSRectFillListUsingOperation',shadow_fill)
    def swatch(*_):
        rect=tuple(map(f32,vm.args(4)))
        assert vm.args(2,4)==(color,1)
        shapes.append(('swatch',rect));vm.ret()
    vm.hook('__NXDrawSwatchAt',swatch)
    vm.handlers.update({
        ('-',OWNER,'window'):(0,lambda _:window),
        ('-',OWNER,'bounds'):(0,lambda _:bounds),
        ('-',OWNER,'isFlipped'):(0,lambda _:flipped),
        ('-',OWNER,'_effectiveFocusRingType'):(0,lambda _:focus_type),
        ('-',OWNER,'canDraw'):(0,lambda _:1),
        ('-', 'NSWindow','isKeyWindow'):(0,lambda _:key),
        ('-', 'NSWindow','firstResponder'):(0,lambda _:well if focused else 0),
        ('-', 'NSWindow','styleMask'):(0,lambda _:textured<<8),
        ('+', 'NSView','focusView'):(0,lambda _:well),
        ('+', 'NSGraphicsContext','currentContext'):(0,lambda _:graphics),
        ('+', 'NSGraphicsContext','saveGraphicsState'):(0,lambda _:None),
        ('+', 'NSGraphicsContext','restoreGraphicsState'):(0,lambda _:None),
        ('-', 'NSGraphicsContext','graphicsPort'):(0,lambda _:graphics),
        ('-', 'NSImage','size'):(0,lambda image:tuple(map(float,images[image][2:4]))),
        ('-', 'NSImage','_compositeFlipped:atPoint:fromRect:operation:fraction:'):(9,composite),
        ('-', 'NSImage','drawInRect:fromRect:operation:fraction:'):(10,stretch),
        ('+', 'NSColor','colorWithCalibratedWhite:alpha:'):(2,lambda _,w,a:(shapes.append(('shadow-ink',f32(w),round(f32(a),4))) or shadow)),
        ('-', 'ShadowColor','set'):(0,lambda _:None),
        ('+', 'NSColor','class'):(0,lambda cls:cls),
        ('-', 'PatternColor','isKindOfClass:'):(1,lambda *_:1),
        ('-', 'PatternColor','patternImage'):(0,lambda p:objects[next(key for key,value in patterns.items() if value==p)]),
        ('-', 'PatternColor','set'):(0,lambda _:None),
    })
    count=0
    for (w,h),enabled,active,bordered,flipped,focused,textured in product(((26,22),(44,23),(68,36)),(0,1),(0,1),(0,1),(0,1),(0,1),(0,1)):
        key=1; focus_type=0; bounds=(3.,4.,float(w),float(h))
        vm.write(well+0x18,'4f',*bounds)
        vm.write(well+0x58,'B',enabled)
        vm.write(well+0x68,'B',2*bordered+active)
        calls.clear();shapes.clear();vm.ctm=(1.,0.,0.,-1. if flipped else 1.,0.,h+8. if flipped else 0.)
        vm.call(method('_drawBorderInRect:'),well,0,*map(word,bounds))
        vm.call(method('drawColor'),well,0)
        inset=5 if bordered else 2
        assert shapes[0]==('swatch',(3.+inset,4.+inset,w-2.*inset,h-2.*inset)),shapes
        if bordered:
            flag=(16 if active else 0)+(2*active if enabled else 4)
            expected=[flag+v for v in (0,0x2000,0x5000,0x3000,0x4000)]
            assert [c[1] for c in calls if c[0]=='lookup']==expected,calls
            assert len([c for c in calls if c[0]=='cap'])==4
            assert len([c for c in calls if c[0]=='tile'])==2
            assert len([c for c in calls if c[0]=='pattern-fill'])==2 and len([c for c in calls if c[0]=='phase'])==2
            assert len([c for c in calls if c[0]=='stretch'])==3
            assert [c for c in calls if c[0]=='focus']==([('focus',(2,8))] if focused else [])
            assert shapes[1][0:3]==('shadow-ink',0.,.2) and shapes[3][0:3]==('shadow-ink',0.,.1)
            assert len(shapes[2][1])==4 and len(shapes[4][1])==3
            assert shapes[2][2]==shapes[4][2]==2
        else:
            assert calls==([('bezel',bounds,(enabled,flipped))] if textured else [('listbox',bounds,(enabled,flipped,0))]),calls
            assert len(shapes)==1
        count+=1
    print(f'Original {count} drawing routes: bordered caps/tiles/stretch, focus style, swatch insets and seven shadow rectangles')
    # Suppressing focus via view policy and deactivating the window changes
    # only the focus-ring draw, not the active-well bezel choice.
    bounds=(0.,0.,44.,23.); vm.write(well+0x18,'4f',*bounds); vm.write(well+0x68,'B',3)
    for focus_type,key in ((1,1),(0,0)):
        focused=1; calls.clear();vm.call(method('_drawBorderInRect:'),well,0,*map(word,bounds))
        assert not any(c[0]=='focus' for c in calls)
    return images


def behavior(vm):
    well,other,win,panel,white,source,app = (vm.obj(name) for name in
        (OWNER,OWNER,'NSWindow','NSColorPanel','NSColor','NSColorPanel','NSApplication'))
    calls=[]; events=deque(); current={}
    def call(selector,*args):return vm.call(method(selector),well,0,*args)[0]
    def set_border(obj,on):vm.write(obj+0x68,'B',(vm.read(obj+0x68,'B')[0]&~2)|(2 if on else 0));calls.append(('border',on))
    def set_color(obj,value):vm.write(obj+0x5c,'I',value);calls.append(('color',value))
    def activate(obj,exclusive):
        calls.append(('activate',exclusive));vm.write(obj+0x68,'B',vm.read(obj+0x68,'B')[0]|1)
    def deactivate(obj):
        calls.append(('deactivate',));vm.write(obj+0x68,'B',vm.read(obj+0x68,'B')[0]&~1)
    vm.register(method('_performActivationClickWithShiftDown:'), method('isActive'),method('isBordered'),method('isContinuous'),method('setContinuous:'),method('acceptsFirstResponder'),method('color'),method('_takeColorFrom:andSendAction:'),method('_takeColorFromAndSendActionIfContinuous:'),method('_takeColorFromDoAction:'),method('performClick:'))
    vm.global_pointer('_NSApp',app)
    vm.handlers.update({
        ('-', 'NSObject','initWithFrame:'):(4,lambda obj,*rect:(calls.append(('init',tuple(map(f32,rect)))) or obj)),
        ('-',OWNER,'setBordered:'):(1,set_border),
        ('-',OWNER,'setColor:'):(1,set_color),
        ('-',OWNER,'_colorWellCommonAwake'):(0,lambda _:calls.append(('awake',))),
        ('+', 'NSColor','whiteColor'):(0,lambda _:white),
        ('-',OWNER,'activate:'):(1,activate),
        ('-',OWNER,'deactivate'):(0,deactivate),
        ('-',OWNER,'window'):(0,lambda _:win),
        ('-',OWNER,'isEnabled'):(0,lambda _:vm.read(well+0x58,'B')[0]&1),
        ('+', 'NSColorPanel','sharedColorPanelExists'):(0,lambda _:panel_exists),
        ('+', 'NSColorPanel','sharedColorPanel'):(0,lambda _:panel),
        ('-', 'NSColorPanel','color'):(0,lambda _:source_color),
        ('-', 'NSColor','isEqual:'):(1,lambda a,b:int(a==b)),
        ('-',OWNER,'sendAction:to:'):(2,lambda _,action,target:(calls.append(('action',action,target)) or 1)),
        ('-', 'NSEvent','locationInWindow'):(0,lambda event:current[event][1]),
        ('-', 'NSEvent','type'):(0,lambda event:current[event][0]),
        ('-', 'NSEvent','modifierFlags'):(0,lambda event:current[event][2]),
        ('-',OWNER,'convertPoint:fromView:'):(3,lambda _,x,y,source:(x,y)),
        ('-',OWNER,'isFlipped'):(0,lambda _:0),
        ('-',OWNER,'setNeedsDisplay:'):(1,lambda _,value:calls.append(('redraw',value,vm.read(well+0x68,'B')[0]&1))),
        ('-', 'NSWindow','nextEventMatchingMask:'):(1,lambda _,mask:events.popleft()),
        ('-', 'NSApplication','nextEventMatchingMask:'):(1,lambda _,mask:events.popleft()),
        ('+', 'NSColorPanel','dragColor:withEvent:fromView:'):(3,lambda _,color,event,view:(calls.append(('drag',current[event][1])) or 1)),
    })
    vm.write(well+0x18,'4f',0.,0.,44.,23.)
    vm.write(well+0x58,'B',1)
    assert call('initWithFrame:',*map(word,(4,5,44,23)))==well
    assert calls==[('init',(4.,5.,44.,23.)),('border',1),('color',white),('awake',)],calls
    assert call('isContinuous') and call('isBordered') and not call('isActive')
    for enabled,panel_exists,in_panel in product((0,1),repeat=3):
        vm.write(well+0x58,'B',enabled)
        win=panel if in_panel else vm.obj('NSWindow')
        assert call('acceptsFirstResponder') & 255 == int(enabled and not (panel_exists and in_panel))
    win=vm.obj('NSWindow');vm.write(well+0x30,'I',win);vm.write(well+0x58,'B',1)
    for is_active,shift in product((0,1),repeat=2):
        vm.write(well+0x68,'B',2+is_active);calls.clear()
        call('_performActivationClickWithShiftDown:',shift)
        assert calls==([('deactivate',)] if is_active else [('activate',1-shift)]),calls
    vm.write(well+0x68,'B',2);calls.clear();call('performClick:',0)
    assert calls==[('activate',1)],calls
    source_color=vm.obj('NSColor');vm.write(well+0x60,'2I',other,0x1234)
    for continuous in (0,1):
        vm.write(well+0x5c,'I',white);call('setContinuous:',continuous);calls.clear()
        assert call('isContinuous')==continuous
        call('_takeColorFromAndSendActionIfContinuous:',source)
        assert calls==[('color',source_color)]+([('action',0x1234,other)] if continuous else []),calls
        calls.clear();call('takeColorFrom:',source);assert not calls,calls
        vm.write(well+0x5c,'I',white);calls.clear();call('takeColorFrom:',source)
        assert calls==[('color',source_color)],calls
        vm.write(well+0x5c,'I',white);calls.clear();call('_takeColorFromDoAction:',source)
        assert calls==[('color',source_color),('action',0x1234,other)],calls
    def make_event(kind,point,shift):
        e=vm.obj('NSEvent');current[e]=(kind,point,shift<<17);return e
    def mouse(bordered,enabled,on,point,moves,shift=0):
        calls.clear();events.clear();vm.write(well+0x68,'B',bordered*2+on);vm.write(well+0x58,'B',enabled)
        event=make_event(1,point,shift)
        for kind,pos in moves:events.append(make_event(kind,pos,shift))
        call('mouseDown:',event)
        return [c for c in calls if c[0]!='redraw']
    up=lambda pos:(2,pos)
    drag=lambda pos:(6,pos)
    assert mouse(1,1,0,(15.,12.),[up((15.,12.))])==[('activate',1)],calls
    assert mouse(1,1,1,(15.,12.),[up((15.,12.))])==[('deactivate',)],calls
    assert mouse(1,1,0,(15.,12.),[up((15.,12.))],1)==[('activate',0)],calls
    assert mouse(1,1,0,(15.,12.),[drag((18.,12.)),up((18.,12.))])==[('activate',1)],calls
    assert mouse(1,1,0,(15.,12.),[drag((19.,12.))])==[('drag',(19.,12.))],calls
    assert mouse(1,1,0,(1.,12.),[drag((50.,12.)),up((50.,12.))])==[],calls
    assert mouse(0,1,0,(15.,12.),[])==[('drag',(15.,12.))],calls
    assert mouse(0,1,0,(1.,12.),[])==[],calls
    assert mouse(1,0,0,(15.,12.),[])==[],calls
    print('Original defaults, focused eligibility, exclusive/shift activation, continuous color updates and nine pointer sequences matched.')



def bezel_and_swatch(vm):
    """Execute the actual rectangular bezel and transparent-swatch drawing calls."""
    context=vm.obj('NSGraphicsContext'); color=vm.obj('NSColor'); shades={}; paint=[]; ink=0
    vm.handlers.update({
        ('+', 'NSGraphicsContext','currentContext'):(0,lambda _:context),
        ('-', 'NSGraphicsContext','graphicsPort'):(0,lambda _:context),
        ('+', 'NSGraphicsContext','currentContextDrawingToScreen'):(0,lambda _:1),
        ('-', 'NSGraphicsContext','isFlipped'):(0,lambda _:flipped),
        ('-', 'NSColor','alphaComponent'):(0,lambda _:opacity),
        ('-', 'NSColor','set'):(0,lambda _:paint.append(('swatch-color',))),
    })
    def global_float(name,value):
        slot=vm.reserve(4);vm.write(slot,'f',value);vm.global_pointer(name,slot)
    global_float('_NSWhite',1.);global_float('_NSBlack',0.)
    def create(space,ptr):
        obj=vm.reserve();shades[obj]=vm.read(ptr,'2f');return obj
    def select(_,obj):
        nonlocal ink
        ink=shades[obj][0]
    def rect(_,x,y,w,h):paint.append((round(ink*255,3),tuple(map(f32,(x,y,w,h)))))
    def rects(_,ptr,count):
        for i in range(count):paint.append((round(ink*255,3),vm.read(ptr+16*i,'4f')))
    vm.functions.update({
        '_CGColorSpaceCreateDeviceGray':(0,lambda:1),'_CGColorSpaceRelease':(1,lambda _:None),
        '_CGColorCreate':(2,create),'_CGContextSetFillColorWithColor':(2,select),
        '_CGContextFillRects':(3,rects),'_CGContextFillRect':(5,rect),
        '_CGContextSetGrayFillColor':(3,lambda _,v,a:paint.append(('gray',f32(v),f32(a)))),
        '_CGContextMoveToPoint':(3,lambda _,x,y:paint.append(('move',f32(x),f32(y)))),
        '_CGContextAddLineToPoint':(3,lambda _,x,y:paint.append(('line',f32(x),f32(y)))),
        '_CGContextClosePath':(1,lambda _:paint.append(('close',))),
        '_CGContextFillPath':(1,lambda _:paint.append(('triangle',))),
    })
    bounds=(3.,4.,44.,23.)
    expected=(105,105,119,119,124,154,154,185,185,185,185,195,195,195,207,207,221,240,240,254)
    for enabled,flipped in product((0,1),repeat=2):
        paint.clear();vm.call('__NSDrawCarbonThemeBezel',*map(word,bounds),enabled,flipped)
        assert tuple(v for v,_ in paint)==tuple(expected if enabled else [(v+255)/2 for v in expected]),paint
        assert paint[0][1]==(3.,4. if flipped else 26.,1.,1.)
        assert paint[-1][1]==(5.,25. if flipped else 5.,40.,1.)
    for enabled,flipped in product((0,1),repeat=2):
        paint.clear();vm.call('__NSDrawCarbonThemeListBox',*map(word,bounds),enabled,flipped,0)
        grays=(142.290,189.720,189.720,189.720) if enabled else (189.720,213.435,213.435,213.435)
        assert tuple(v for v,_ in paint)==grays,paint
        assert paint[0][1]==(3.,4. if flipped else 26.,44.,1.)
        assert paint[1][1]==(3.,26. if flipped else 4.,44.,1.)
        assert paint[2][1]==(3.,5.,1.,21.) and paint[3][1]==(46.,5.,1.,21.)
    vm.hook('_NSRectFill',lambda *_:(paint.append(('fill',tuple(map(f32,vm.args(4))))),vm.ret()))
    vm.hook('_NSCompositeRect',lambda *_:(paint.append(('composite',tuple(map(f32,vm.args(4))),vm.args(1,4)[0])),vm.ret()))
    for opacity,flipped in product((1.,.0,.25,.5,.75), (0,1)):
        paint.clear();vm.call('-[NSColor drawSwatchInRect:]',color,0,*map(word,bounds))
        expected=[('swatch-color',),('fill',bounds)]
        if opacity!=1:
            x,y,w,h=bounds;top=y if flipped else y+h;bottom=y+h if flipped else y
            expected=[('gray',1.,1.),('fill',bounds),('gray',0.,1.),('move',x,bottom),('line',x,top),('line',x+w,top),
                      ('close',),('triangle',),('swatch-color',),('composite',bounds,2)]
        assert paint==expected,paint
    gray,dark=(vm.obj('NSColor') for _ in range(2))
    vm.handlers.update({
        ('+','NSColor','grayColor'):(0,lambda _:gray),
        ('+','NSColor','darkGrayColor'):(0,lambda _:dark),
        ('-','NSColor','set'):(0,lambda color:paint.append(('marker-gray' if color==gray else 'marker-dark',))),
    })
    vm.functions['_floorf']=(1,lambda value:float(floor(f32(value))))
    vm.functions['_CGContextStrokePath']=(1,lambda _:paint.append(('stroke',)))
    for flipped in (0,1):
        paint.clear();vm.call('_drawDeviceColor',*map(word,bounds))
        top=4. if flipped else 27.;end=11. if flipped else 20.
        assert paint==[('marker-gray',),('move',47.,top),('line',47.,end),('line',40.,top),
                       ('close',),('triangle',),('marker-dark',),('move',46.,end),('line',39.,top),('stroke',)],paint
    print('Original list-box and textured bezel edges, transparent swatch, and the device-color corner path (gray triangle plus one-point diagonal) verified.')


def services(vm):
    """Original inherited menu precedence, AX color value and drop ownership."""
    from trace import annotated
    well,cell,color,other,window,panel,pb,types,drag_info = (vm.obj(name) for name in
        (OWNER,'NSCell','NSColor','OtherColor','NSWindow','NSColorPanel','NSPasteboard','NSArray','NSDraggingInfo'))
    vm.write(well+0x5c,'I',color);vm.write(well+0x60,'2I',window,0x1234)
    vm.register(method('color'),method('isActive'), method('performClick:'), method('_performActivationClickWithShiftDown:'),
                method('acceptColor:atPoint:'))
    events=[];value=vm.string('rgb 0.25 0.5 0.75 1');role=vm.string('AXColorWell');press=vm.string('AXPress');show=vm.string('AXShowMenu')
    def pointer(name,obj):
        slot=vm.reserve(4);vm.write(slot,'I',obj);vm.global_pointer(name,slot)
    pointer('_NSAccessibilityColorWellRole',role);pointer('_NSAccessibilityPressAction',press)
    pointer('_NSColorPboardType',vm.string('NSColorPboardType'))
    vm.handlers.update({
        ('-',OWNER,'cell'):(0,lambda _:cell if has_cell else 0),
        ('-',OWNER,'menu'):(0,lambda _:view_menu),
        ('-', 'NSCell','menuForEvent:inRect:ofView:'):(6,lambda *_:cell_menu),
        ('-', 'NSColor','_accessibilityValue'):(0,lambda _:value),
        ('-', 'NSString','isEqualToString:'):(1,lambda a,b:int(a==b)),
        ('+', 'NSArray','arrayWithObject:'):(1,lambda _,obj:events.append(('actions',obj)) or types),
        ('-',OWNER,'activate:'):(1,lambda _,exclusive:events.append(('activate',exclusive))),
        ('-',OWNER,'deactivate'):(0,lambda _:events.append(('deactivate',))),
        ('-', 'NSDraggingInfo','draggingPasteboard'):(0,lambda _:pb),
        ('-', 'NSDraggingInfo','draggingSourceOperationMask'):(0,lambda _:drag_mask),
        ('-', 'NSDraggingInfo','draggingLocation'):(0,lambda _:(12.,14.)),
        ('-', 'NSPasteboard','types'):(0,lambda _:types),
        ('-', 'NSArray','containsObject:'):(1,lambda *_:has_color),
        ('+', 'NSColor','colorFromPasteboard:'):(1,lambda *_:other),
        ('-', 'OtherColor','isEqual:'):(1,lambda a,b:int(a==b)),
        ('-',OWNER,'setColor:'):(1,lambda _,v:(events.append(('set',v)),vm.write(well+0x5c,'I',v)) and None),
        ('-',OWNER,'sendAction:to:'):(2,lambda _,action,target:events.append(('action',action,target)) or 1),
        ('+', 'NSColorPanel','sharedColorPanelExists'):(0,lambda _:1),
        ('+', 'NSColorPanel','sharedColorPanel'):(0,lambda _:panel),
        ('-', 'NSColorPanel','setColor:'):(1,lambda _,v:events.append(('panel',v))),
    })
    menu=vm.obj('NSMenu');menu2=vm.obj('NSMenu')
    for has_cell,view_menu,cell_menu in product((0,1),(0,menu),(0,menu2)):
        actual=vm.call('-[NSControl menuForEvent:]',well,0,0)[0]
        assert actual==(cell_menu if has_cell and cell_menu else view_menu),(actual,has_cell,view_menu,cell_menu)
    def ax(selector,*args,receiver=well):return vm.call(f'-[NSColorWell(NSColorWellAccessibility) {selector}]',receiver,0,*args)[0]
    assert ax('accessibilityRoleAttribute')==role and ax('accessibilityValueAttribute')==value
    assert not ax('accessibilityIsValueAttributeSettable')
    events.clear();assert ax('accessibilityActionNames')==types and events==[('actions',press)]
    for enabled in (0,1):
        vm.write(well+0x58,'B',enabled);vm.write(well+0x68,'B',2)
        events.clear();ax('accessibilityPerformAction:',press);assert events==[('activate',1)]
    vm.hook('_NSAccessibilityRaiseUnsupportedActionException',lambda *_:(events.append(('unsupported',vm.args(2)[1])),vm.ret()))
    events.clear();ax('accessibilityPerformAction:',show);assert events==[('unsupported',show)]
    for address,expected in ((0xa206bda8,'cmyk %g %g %g %g %g'),(0xa206bdb8,'rgb %g %g %g %g'),(0xa206bdc8,'%@ %@')):
        assert vm.string_value(address)==expected
    for enabled,has_color,drag_mask in product((0,1),(0,1),(1,4,5)):
        vm.write(well+0x58,'B',enabled)
        assert vm.call(method('draggingEntered:'),well,0,drag_info)[0]==(drag_mask&4 if enabled and has_color else 0)
    has_color=1;drag_mask=4;vm.write(well+0x58,'B',1)
    for active in (0,1):
        vm.write(well+0x68,'B',2+active);vm.write(well+0x5c,'I',color);events.clear()
        assert vm.call(method('performDragOperation:'),well,0,drag_info)[0]&255
        assert events==([('panel',other)] if active else [])+[('set',other),('action',0x1234,window)],events
        events.clear();vm.call(method('performDragOperation:'),well,0,drag_info);assert not events,events
    # No stock cell sizing route. The supplied frame is preserved by inherited sizeToFit.
    vm.write(well+0x54,'I',0);vm.call('-[NSControl sizeToFit]',well,0)
    # The original Window keyboard service dispatches the same activation selector.
    table=vm.app.symbols['_KeyboardUIActions'];actions={}
    for offset in range(0,80,8):
        key,selector=vm.read(table+offset,'2I')
        if not key:break
        actions[key]=vm.cstring(selector)
    assert actions[32]=='performClick:' and actions[9]=='selectNextKeyView:' and actions[25]=='selectPreviousKeyView:'
    notes=[label for _,labels in annotated(vm.app,vm.app.symbols['-[NSWindow _keyboardUIActionForEvent:]']) for label in labels]
    assert any('altModifySelection:' in v for v in notes) and any('shiftModifySelection:' in v for v in notes)
    print('Original menu precedence, read-only AXColorWell value, sole AXPress action, generic color drops and Space/Tab routing verified.')


def focus_style():
    sys.path.insert(0,str(EVIDENCE/'tiger-square-field-provider'))
    # Use the shared original AppKit style replay to recover the appearance
    # arguments, independently of the renderer and fixtures.
    from source_replay import Button, dvd_inputs as all_inputs, switch_cells
    binaries=all_inputs();colors=Button(binaries);_,_,button=switch_cells(binaries['find'])[0]
    for tint in (1,6):
        colors.configure(button,tint=tint)
        colors.call('__NSSetFocusRingStyle',colors.view,0,0)
        reference=colors.ops[-1]
        colors.call('__NSSetFocusRingStyle',colors.view,2,8)
        event,parameters,rgba=colors.ops[-2]
        assert event=='focus' and parameters[:3]==(0,tint==6,2)
        assert parameters[3:]==reference[1][3:] and rgba==reference[2]
        assert colors.ops[-1]==('begin-layer',)
    print('Original aqua and graphite focus styles use the validated rectangular RIP ring with grouped above-order painting.')

def device_patterns():
    """Use the existing original Quartz replay to measure the actual color quantization."""
    from runpy import run_path
    quartz=run_path(str(EVIDENCE/'stock-field-focus/replay.py'))['Ring']().quartz
    for value,target in ((142.29,142),(189.72,190),(213.435,213)):
        assert quartz.device_gray(value/255.)==(target,target,target,255)
    for gray in (105,119,124,154,185,195,207,221,240,254):
        for value,target in ((gray,gray),((gray+255)/2,(gray+256)//2)):
            assert quartz.device_gray(value/255.)==(target,target,target,255)
    for rgba in ((0,0,0,26),(0,0,0,51),(209,53,79,0),(209,53,79,64),
                 (209,53,79,128),(209,53,79,192),(43,121,201,255),(43.4,121.6,201.1,127.4)):
        r,g,b,a=rgba;components=tuple(c/255. for c in rgba)
        quartz.write(quartz.gray_components,'4f',*components)
        pattern=quartz.call_in(quartz.cg,'_RGBA32_pattern',quartz.cg.symbols['_RGBA32_depth'],
                               quartz.gray_pattern,0x40,3,quartz.gray_components,word(a/255.),0)
        assert quartz.read(quartz.u32(pattern+0x1c),'4B')==tuple(int(v*a/255.+.5) for v in (r,g,b))+(int(a+.5),)
    print('Original Quartz pattern raster confirms edge inks and premultiplied swatch quantization.')


def archive(vm):
    well,coder,color,active_list=(vm.obj(name) for name in (OWNER,'NSCoder','NSColor','NSMutableArray'))
    events=[]
    vm.write(vm.app.symbols['_wellList'],'I',active_list)
    def decode(_,key):
        name=vm.string_value(key);events.append(name);return values[name]
    def set_color(obj,value):
        assert value==color;vm.write(obj+0x5c,'I',value);events.append('setColor')
    vm.handlers.update({
        ('-','NSCoder','allowsKeyedCoding'):(0,lambda _:1),
        ('-','NSObject','initWithCoder:'):(1,lambda obj,_:obj),
        ('-','NSObject','encodeWithCoder:'):(1,lambda *_:events.append(('super',))),
        ('-','NSCoder','decodeBoolForKey:'):(1,decode),
        ('-','NSCoder','decodeObjectForKey:'):(1,decode),
        ('-','NSCoder','encodeBool:forKey:'):(2,lambda _,value,key:events.append((vm.string_value(key),value))),
        ('-','NSCoder','encodeObject:forKey:'):(2,lambda _,value,key:events.append((vm.string_value(key),value))),
        ('-',OWNER,'setColor:'):(1,set_color),
        ('-',OWNER,'_colorWellCommonAwake'):(0,lambda _:events.append('awake')),
        ('-','NSMutableArray','containsObject:'):(1,lambda *_:0),
        ('-','NSMutableArray','addObject:'):(1,lambda _,obj:events.append('register')),
    })
    for active,bordered,continuous in product((0,1),repeat=3):
        values={'NSIsActive':active,'NSIsBordered':bordered,'NSIsNotContinuous':1-continuous,'NSColor':color}
        vm.write(well+0x68,'B',0);events.clear()
        assert vm.call(method('initWithCoder:'),well,0,coder)[0]==well
        assert vm.read(well+0x68,'B')[0]==active|bordered*2|(1-continuous)*8
        assert events==list(values)+['setColor','awake']+(['register'] if active else []),events
        events.clear();vm.call(method('encodeWithCoder:'),well,0,coder)
        assert events==[('super',)]+[(name,value) for name,value in values.items() if value],events
    print('Original keyed color-well archive restores all eight active, bordered and continuous combinations.')

def disabled_focus(vm):
    well,window=(vm.obj(name) for name in (OWNER,'NSWindow'));events=[]
    vm.write(well+0x30,'I',window);vm.write(well+0x54,'I',0);vm.write(well+0x58,'B',1)
    vm.handlers.update({
        ('-',OWNER,'abortEditing'):(0,lambda _:events.append('abort') or 1),
        ('-','NSWindow','firstResponder'):(0,lambda _:well),
        ('-','NSWindow','makeFirstResponder:'):(1,lambda _,who:events.append(('responder',who)) or 1),
        ('-',OWNER,'setNeedsDisplay:'):(1,lambda _,flag:events.append(('display',flag))),
    })
    vm.call('-[NSControl setEnabled:]',well,0,0)
    assert vm.read(well+0x58,'B')[0]&1==0 and events==['abort',('responder',window),('display',1)],events
    print('Original cell-less control returns keyboard focus to the window when disabled.')

def verify():
    drawing(fixture());behavior(fixture());bezel_and_swatch(fixture());services(fixture());focus_style();device_patterns();archive(fixture());disabled_focus(fixture());return True

if __name__=='__main__':
    assert verify()
