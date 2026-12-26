"""Replay Intel Tiger's stock NSImageCell drawing and NSImageView services.

The original image resources are opened only inside the private reference
harness. Host callbacks record drawing geometry and simulate pasteboard and
window services. An unrecognized original call fails the replay.
"""

import argparse
from hashlib import sha256
from itertools import product
import math
import os
from pathlib import Path
import runpy
import struct
import sys


def configure_reference(reference):
    evidence = reference / '.aqua-tab-input'
    sys.path[:0] = [str(evidence / name) for name in (
        'pane-caption-proof', 'brushed-metal/unfocused-shadow/packages',
        'brushed-metal/geometry-shadow/packages/installed')]
    os.environ.setdefault('LIBUNICORN_PATH', str(evidence / 'scroller-trace'))
    from machine import Machine, f32, word
    from trace import DVD, dvd_inputs
    artwork = runpy.run_path(str(reference / 'preview/extract-artwork.py'))
    return Machine, f32, word, dvd_inputs, artwork, DVD


def replay(reference):
    Machine, f32, word, dvd_inputs, artwork, dvd = configure_reference(reference)

    class DrawMachine(Machine):
        def import_hook(self, cpu, pc, size, context):
            symbol = self.imports.get(pc)
            if symbol in getattr(self,'struct_services',{}):
                out,*values=self.args(self.struct_services[symbol][0]+1)
                self.write(out,'6f',*self.struct_services[symbol][1](*values))
                self.ret(out,out)
                return
            if symbol in ('_NSDivideRect', '_NSEqualRects', '_NSIsEmptyRect'):
                from unicorn.x86_const import UC_X86_REG_EIP
                cpu.reg_write(UC_X86_REG_EIP, self.images['Foundation'].symbols[symbol])
                return
            super().import_hook(cpu, pc, size, context)

    m = DrawMachine(dvd_inputs('AppKit', 'Foundation'))
    assert sha256(m.app.data).hexdigest() == '163799728e45c77c58f376812b4c8d8ff0e187e70d4ee7a3215b7184f2f5c7a8'
    cell, view, window, graphics = (m.obj(name) for name in (
        'NSImageCell', 'NSImageView', 'NSWindow', 'NSGraphicsContext'))
    test_image = m.obj('NSImage')
    m.write(view + 0x54, 'I', cell)
    out = m.reserve()
    events = []
    styles = (0, 1, 2, 3, 4)
    colors = {}
    images = {}
    patterns = {}
    extras = artwork['intel_theme_resources'](dvd)

    def call(owner, selector, obj, *args):
        return m.call(f'-[{owner} {selector}]', obj, 0, *args)

    def on(owner, selector, nargs, fn, sign='-'):
        m.handlers[sign, owner, selector] = (nargs, fn)

    def record(name, *args):
        events.append((name, *args))

    def intercept(symbol, nargs, fn):
        def hook(*_):
            m.ret(fn(*m.args(nargs)))
        return m.hook(symbol, hook)

    def assign(value, location):
        m.write(location, 'I', value)
        return value

    def resource_image(ident, frame):
        header = struct.unpack_from('<12H', artwork['resource'](extras, b'pxm#', ident))
        image = m.obj('NSImage')
        images[image] = (ident, frame, header[5], header[4])
        record('material', ident, frame)
        return image

    def pattern(image):
        color = m.obj('NSColor')
        patterns[color] = image
        return color

    def material(obj):
        return images[patterns.get(obj, obj)][:2]

    def color_list(rectangles, palette, count):
        for i in range(count):
            rect = m.read(rectangles + i * 16, '4f')
            color = colors[m.u32(palette + i * 4)]
            record('fill', rect, color)

    def record_point(obj, flipped, x, y, sx, sy, w, h, operation, fraction):
        if obj == test_image:
            record('user-point', tuple(map(f32, (x, y, sx, sy, w, h))),
                   flipped, operation, f32(fraction))
        else:
            record('corner', material(obj), tuple(map(f32, (x, y, sx, sy, w, h))), flipped)

    def record_rect(obj, flipped, x, y, w, h, sx, sy, sw, sh, operation, fraction):
        assert obj == test_image
        record('user-rect', tuple(map(f32, (x, y, w, h, sx, sy, sw, sh))),
               flipped, operation, f32(fraction))

    selected_color = None

    def set_color(color):
        nonlocal selected_color
        selected_color = material(color) if color in patterns else colors[color]

    for name in ('drawingRectForBounds:', 'imageRectForBounds:', 'titleRectForBounds:',
                 'cellSizeForBounds:', 'isOpaque', 'highlight:withFrame:inView:',
                 'drawWithFrame:inView:', 'drawInteriorWithFrame:inView:',
                 'setImageFrameStyle:', 'imageFrameStyle', 'setImageAlignment:',
                 'imageAlignment', 'setImageScaling:', 'imageScaling'):
        m.register(f'-[NSImageCell {name}]')
    m.functions.update({
        '_objc_assign_global': (2, assign),
        '_objc_assign_strongCast': (2, assign),
        '_NSMapGet': (2, lambda *_: 0),
        '_NSMapInsertKnownAbsent': (3, lambda *_: 0),
        '_floorf': (1, lambda v: float(math.floor(f32(v)))),
        '_floor': (2, lambda lo, hi: float(math.floor(struct.unpack('<d', struct.pack('<II', lo, hi))[0]))),
        '_CGContextSaveGState': (1, lambda *_: 0),
        '_CGContextSaveGState2': (2, lambda *_: 0),
        '_CGContextRestoreGState': (1, lambda *_: 0),
        '_CGContextGetCompositeOperation': (1, lambda *_: 1),
        '_CGContextFillRect': (5, lambda _, *rect: record('fill', tuple(map(f32,rect)), selected_color)),
    })
    m.write(m.app.symbols['_gImageCache'], 'I', m.reserve())
    m.write(m.app.symbols['_gPatternCache'], 'I', m.reserve())
    intercept('__NSReadThemeImageFromRsrc', 2, resource_image)
    intercept('_NSRectFillListWithColors', 3, color_list)
    intercept('_NSRectFillListWithColorsUsingOperation', 4, lambda rects, colors, count, operation:
              color_list(rects, colors, count))
    intercept('_NSSetFocusRingStyle', 1, lambda style: record('focus-style', style))
    intercept('__NSSetFocusRingStyle', 3, lambda _, placement, style: record('focus-theme-style', placement, style))
    intercept('__NSClearFocusRingStyle', 1, lambda style: record('focus-clear', style))
    intercept('_NSRectFill', 4, lambda *rect: record('focus-mask', tuple(map(f32, rect))))
    intercept('_NSRectClip', 4, lambda *rect: record('clip', tuple(map(f32, rect))))
    tile_hook=intercept('_TileHalfImage', 8, lambda x, y, w, h, obj, half, vertical, flipped:
              record('edge', material(obj), tuple(map(f32, (x, y, w, h))), half, vertical, flipped))
    intercept('__NSTileImageWithOperation', 10,
              lambda x, y, w, h, obj, flipped, px, py, op, alpha:
              record('center', material(obj), tuple(map(f32, (x, y, w, h))), flipped, op, f32(alpha)))
    for name in ('controlColor', 'controlShadowColor', 'controlDarkShadowColor',
                 'controlLightHighlightColor', 'controlHighlightColor', 'controlFillColor'):
        value = m.obj('NSColor')
        colors[value] = name
        on('NSColor', name, 0, lambda _, value=value: value, '+')
    on('NSColor', 'colorWithPatternImage:', 1, lambda _, img: pattern(img), '+')
    on('NSColor', 'patternImage', 0, lambda obj: patterns[obj])
    on('NSColor', 'isKindOfClass:', 1, lambda *_: 1)
    on('NSColor', 'class', 0, lambda cls: cls, '+')
    on('NSColor', 'set', 0, set_color)
    on('NSImageView', 'class', 0, lambda cls: cls, '+')
    on('NSImageView', 'isKindOfClass:', 1, lambda *_: 1)
    on('NSImageView', 'isFlipped', 0, lambda _: int(flipped))
    on('NSImageView', 'allowsCutCopyPaste', 0, lambda _: int(allow))
    on('NSImageView', 'window', 0, lambda _: window)
    on('NSImageView', 'inLiveResize', 0, lambda _: 1)
    on('NSImageView', 'convertSize:fromView:', 3, lambda _, width, height, _src: (width, height))
    on('NSWindow', 'firstResponder', 0, lambda _: view if focused else 0)
    on('NSWindow', 'isKeyWindow', 0, lambda _: int(active))
    on('NSImageCell', 'isSelectable', 0, lambda _: int(selectable))
    on('NSImageCell', 'isEnabled', 0, lambda _: int(enabled))
    on('NSImageCell', 'isHighlighted', 0, lambda _: int(highlighted))
    on('NSImageCell', 'image', 0, lambda _: test_image if image_size else 0)
    on('NSImageCell', '_updateInvalidatedObjectValue:', 1, lambda *_: 0)
    on('NSGraphicsContext', 'currentContext', 0, lambda _: graphics, '+')
    on('NSGraphicsContext', 'isFlipped', 0, lambda _: int(flipped))
    on('NSGraphicsContext', 'graphicsPort', 0, lambda _: 1)
    on('NSView', 'focusView', 0, lambda _: view, '+')
    for sign in ('+', '-'):
        for sel in ('saveGraphicsState', 'restoreGraphicsState'):
            on('NSGraphicsContext', sel, 0, lambda _: 0, sign)
    on('NSImage', 'size', 0, lambda img: image_size if img == test_image else tuple(map(float, images[img][2:])))
    on('NSImage', '_compositeFlipped:atPoint:fromRect:operation:fraction:', 9, record_point)
    on('NSImage', '_compositeFlipped:inRect:fromRect:operation:fraction:', 11, record_rect)

    # Use the real binary's struct-return ABI, including its asymmetric
    # inset for the Photo frame and fixed, content-independent minimum size.
    frame = (7., 11., 72., 52.)
    minimums = [(0., 0.), (6., 6.), (18., 21.), (4., 4.), (4., 4.)]
    insets = [(0, 0, 0, 0), (1, 2, 2, 1), (8, 8, 8, 8), (2, 2, 2, 2), (2, 2, 2, 2)]
    for style, bounds in product(styles, (frame, (1.5, 8.25, 134., 39.))):
        call('NSImageCell', 'setImageFrameStyle:', cell, style)
        assert call('NSImageCell', 'imageFrameStyle', cell)[0] == style
        sizes = call('NSImageCell', 'cellSizeForBounds:', cell, *map(word, bounds))
        assert tuple(map(f32, sizes)) == minimums[style]
        m.call('-[NSImageCell drawingRectForBounds:]', out, cell, 0, *map(word, bounds))
        x, y, w, h = bounds
        l, b, r, t = insets[style]
        assert m.read(out, '4f') == (x+l, y+b, w-l-r, h-b-t), (style, m.read(out, '4f'))
        for method in ('imageRectForBounds:', 'titleRectForBounds:'):
            m.call(f'-[NSImageCell {method}]', out, cell, 0, *map(word, bounds))
            assert m.read(out, '4f') == bounds
        assert call('NSImageCell', 'isOpaque', cell)[0] == int(style in (3, 4))
        assert call('NSImageCell', 'trackMouse:inRect:ofView:untilMouseUp:', cell, 0, *map(word, bounds), view, 1)[0] == 0
    print('Original minimum size, image and title bounds, asymmetric drawing inset, opacity and nontracking cell verified for all five styles.')

    # Draw the full original frame routing. The four-part drawing routine
    # chooses nine-point horizontal caps and 13/8-point vertical caps.
    image_size = None
    active = allow = selectable = True
    for style, flipped, enabled, highlighted, focused in product(styles, (False, True), (False, True), (False, True), (False, True)):
        call('NSImageCell', 'setImageFrameStyle:', cell, style)
        events.clear()
        call('NSImageCell', 'drawWithFrame:inView:', cell, *map(word, frame), view)
        if style == 2:
            state = 1 if highlighted else 0 if enabled else 2
            assert [row[1:] for row in events if row[0]=='material'] == [(2047,state),(2050,state),(2049,state),(2048,state)], events
            x,y,w,h=frame
            top=y+13 if flipped else y+h-13
            bottom=y+h if flipped else y
            middle=y+13 if flipped else y+8
            corners=[(x,top,0.,8.,9.,13.),(x+w-9,top,9.,8.,9.,13.),
                     (x,bottom,0.,0.,9.,8.),(x+w-9,bottom,9.,0.,9.,8.)]
            assert [row[2] for row in events if row[0]=='corner']==corners
            edges=[(x,middle,9.,h-21),(x+w-9,middle,9.,h-21),
                   (x+9,y if flipped else top,w-18,13.),
                   (x+9,y+h-8 if flipped else bottom,w-18,8.)]
            assert [row[2] for row in events if row[0]=='edge']==edges
            assert [row[2] for row in events if row[0]=='center']==[(x+9,middle,w-18,h-21)]
            assert bool([row for row in events if row[0]=='focus-theme-style']) == focused
        elif style != 2:
            assert bool([row for row in events if row[0]=='focus-mask']) == focused
        if style in (1, 3, 4) and enabled and not highlighted and not focused:
            print('Frame', style, 'flipped', flipped, [row for row in events if row[0]=='fill'])
    print('80 original frame calls verified state and focus dispatch.')

    enabled,highlighted,focused,flipped=True,False,True,False
    for style,active,allow,selectable in product(styles,(False,True),(False,True),(False,True)):
        call('NSImageCell','setImageFrameStyle:',cell,style)
        events.clear()
        call('NSImageCell','drawWithFrame:inView:',cell,*map(word,frame),view)
        focus_event='focus-theme-style' if style==2 else 'focus-mask'
        assert bool([row for row in events if row[0]==focus_event])==(active and allow and selectable),(style,active,allow,selectable,events)
    print('40 original key-window, selectable and clipboard-permission focus combinations verified.')

    active=allow=selectable=True
    focused=highlighted=False;enabled=True
    for width,height in ((51.,37.),(18.,21.),(13.,17.),(134.,39.)):
        for flipped in (False,True):
            bounds=(7.,11.,width,height)
            call('NSImageCell','setImageFrameStyle:',cell,2)
            events.clear();call('NSImageCell','drawWithFrame:inView:',cell,*map(word,bounds),view)
            x,y,w,h=bounds;top=y+13 if flipped else y+h-13;bottom=y+h if flipped else y
            middle=y+13 if flipped else y+8
            expected_corners=[(x,top,0.,8.,9.,13.),(x+w-9,top,9.,8.,9.,13.),
                              (x,bottom,0.,0.,9.,8.),(x+w-9,bottom,9.,0.,9.,8.)]
            expected_edges=[(x,middle,9.,h-21),(x+w-9,middle,9.,h-21),
                            (x+9,y if flipped else top,w-18,13.),(x+9,y+h-8 if flipped else bottom,w-18,8.)]
            assert [row[2] for row in events if row[0]=='corner']==expected_corners,events
            assert [row[2] for row in events if row[0]=='edge']==expected_edges,events
            assert [row[2] for row in events if row[0]=='center']==[(x+9,middle,w-18,h-21)],events
    print('Eight original nonstandard Gray Bezel sizes verified, including cap overlap and empty tile allocations.')

    # Execute the actual pattern phase routine instead of intercepting it as
    # a drawing service. Its base-space anchor specifies which end of the
    # eight-row side period survives an odd-height unflipped allocation.
    m.cpu.hook_del(tile_hook)
    identity=(1.,0.,0.,1.,0.,0.)
    def inverse_identity(*values):
        assert tuple(map(f32,values))==identity
        return identity
    m.struct_services={
        '_CGContextGetCTM':(1,lambda _: (1.,0.,0.,-1.,0.,100.) if flipped else identity),
        '_CGContextGetBaseCTM':(1,lambda _:identity),
        '_CGAffineTransformInvert':(6,inverse_identity),
    }
    m.functions['_CGContextSetPatternPhase']=(3,lambda _,x,y:record('phase',(f32(x),f32(y))))
    intercept('_NSRectFillUsingOperation',5,lambda x,y,w,h,op:record('pattern-fill',tuple(map(f32,(x,y,w,h))),op))
    for flipped,vertical,half in product((False,True),repeat=3):
        resource=2049 if vertical else 2048
        operand=pattern(resource_image(resource,0))
        tile_rect=(7.,11.,9. if vertical else 33.,31. if vertical else 13. if half else 8.)
        x,y,w,h=tile_rect;px,py=x,y
        if vertical and half:px+=9
        if not vertical:
            if half and not flipped:py-=21-h
            elif not half and flipped:py-=21-h
        if flipped:py=100-py
        events.clear();m.call('_TileHalfImage',*map(word,tile_rect),operand,int(half),int(vertical),int(flipped))
        assert [row[1] for row in events if row[0]=='phase']==[(px,py)],events
        assert [row[1:] for row in events if row[0]=='pattern-fill']==[(tile_rect,2)],events
        for empty in ((7.,11.,0.,5.),(7.,11.,9.,-4.)):
            events.clear();m.call('_TileHalfImage',*map(word,empty),operand,int(half),int(vertical),int(flipped))
            assert not events,events
    print('Eight original half-tile pattern phases and sixteen empty-tile paths verified.')

    # Image clipping and image geometry use stock AppKit's own placement
    # logic. Exercise uncached drawing (live resize), all alignments and
    # Tiger's three scaling enum values, including oversized unscaled art.
    m.write(cell+4, 'I', test_image)
    for style, flipped, enabled, scale, align, image_size in product(styles, (False, True), (False, True), range(3), range(9), ((23., 17.), (103., 67.))):
        call('NSImageCell', 'setImageFrameStyle:', cell, style)
        call('NSImageCell', 'setImageScaling:', cell, scale)
        call('NSImageCell', 'setImageAlignment:', cell, align)
        events.clear()
        call('NSImageCell', 'drawInteriorWithFrame:inView:', cell, *map(word, frame), view)
        clips = [row[1] for row in events if row[0]=='clip']
        draws = [row for row in events if row[0]=='user-rect']
        assert len(clips)==len(draws)==1, events
        x,y,w,h=frame;l,b,r,t=insets[style]
        if flipped:b,t=t,b
        inner=(x+l,y+b,w-l-r,h-b-t)
        assert clips[0]==inner,(style,flipped,clips,inner)
        iw,ih=image_size
        if scale==0:
            factor=min(1.,inner[2]/iw,inner[3]/ih);iw,ih=iw*factor,ih*factor
        elif scale==1:iw,ih=inner[2:]
        ax=0 if align in (2,4,6) else 1 if align in (3,7,8) else .5
        ay=1 if align in (1,2,3) else 0 if align in (5,6,7) else .5
        if flipped:ay=1-ay
        expected_x=math.floor(inner[0]+(inner[2]-iw)*ax+.5)
        expected_y=math.floor(inner[1]+(inner[3]-ih)*ay+(ih if flipped else 0)+.5)
        actual=draws[0][1][:4]
        assert abs(actual[2]-iw)<1e-4 and abs(actual[3]-ih)<1e-4,(style,scale,image_size,actual)
        assert actual[:2]==(expected_x,expected_y),(style,scale,align,flipped,image_size,actual,(expected_x,expected_y))
        assert draws[0][2:]==(int(flipped),2,1.),draws
    print('1080 original clipping, scaling, alignment, flipped-view and disabled-image cases verified.')
    verify_services(m, cell, view, test_image, word, f32, intercept)
    verify_accessibility(m, cell, view, test_image)
    return True


def verify_services(m, cell, view, test_image, word, f32, intercept):
    """Exercise the unmodified image view's action and drag service entry points."""
    state={'image':test_image,'editable':True,'allow':True,'paste':True,'write':True,
           'mask':1,'style':2,'context':True,'menu':True,'key':127}
    events=[]
    pasteboard=m.obj('NSPasteboard');paste_image=m.obj('NSImage');tiff=m.obj('NSData')
    array=m.obj('NSArray');menu_item=m.obj('NSMenuItem');drag=m.obj('NSDraggingInfo')
    menu=m.obj('NSMenu');event=m.obj('NSEvent');string=m.obj('NSString')
    target=m.obj('NSObject')
    selectors={}
    for (_segment, section), (address,length,*_) in m.app.sections.items():
        if section==b'__message_refs':
            for pointer in m.read(address,f'{length//4}I'):
                selectors[m.cstring(pointer)]=pointer
    m.write(view+0x60,'2I',target,selectors['setImage:'])

    def on(owner, selector, nargs, fn, sign='-'):
        m.handlers[sign,owner,selector]=(nargs,fn)

    def record(name,*args):
        events.append((name,*args))

    def call(selector,*args):
        return m.call(f'-[NSImageView {selector}]',view,0,*args)[0]

    def set_image(_,image):
        state['image']=image
        record('image',image)

    def send_action(_,action,recipient):
        assert recipient==target and action==selectors['setImage:']
        record('action',state['image'])
        return 1

    # The underlying pasteboard and event services supply state, but every
    # command's guards, ordering and target notification are original code.
    for method in ('copy:', 'cut:', 'paste:', 'delete:', 'validateMenuItem:',
                   'keyDown:', 'respondsToSelector:', 'draggingEntered:',
                   'draggingExited:', 'performDragOperation:', 'concludeDragOperation:',
                   '_copyImageToPasteboard', '_setImageAndNotifyTarget:', 'rightMouseDown:'):
        m.register(f'-[NSImageView {method}]')
    on('NSImageView','image',0,lambda _:state['image'])
    on('NSImageView','setImage:',1,set_image)
    on('NSImageView','sendAction:to:',2,send_action)
    on('NSImageView','allowsCutCopyPaste',0,lambda _:int(state['allow']))
    on('NSImageView','isEditable',0,lambda _:int(state['editable']))
    on('NSImageView','bounds',0,lambda _:(0.,0.,72.,52.))
    on('NSImageView','zone',0,lambda _:0)
    on('NSImageView','_allowsContextMenus',0,lambda _:int(state['context']))
    on('NSImageView','menuForEvent:',1,lambda *_:menu if state['menu'] else 0)
    on('NSMenu','_popUpMenuWithEvent:forView:',2,lambda _,ev,owner:record('menu',ev,owner))
    on('NSImage','TIFFRepresentation',0,lambda _:tiff)
    on('NSImage','alloc',0,lambda _:paste_image,'+')
    on('NSImage','allocWithZone:',1,lambda *_:paste_image,'+')
    on('NSImage','initWithPasteboard:',1,lambda obj,board:obj if state['paste'] else 0)
    on('NSImage','canInitWithPasteboard:',1,lambda *_:int(state['paste']),'+')
    on('NSImage','setDataRetained:',1,lambda _,yes:record('retain-data',yes))
    on('NSImage','autorelease',0,lambda obj:obj)
    on('NSImage','release',0,lambda _:0)
    on('NSPasteboard','generalPasteboard',0,lambda _:pasteboard,'+')
    on('NSArray','arrayWithObject:',1,lambda _,value:array,'+')
    on('NSPasteboard','declareTypes:owner:',2,lambda _,types,owner:record('declare',types,owner))
    on('NSPasteboard','setData:forType:',2,lambda _,data,typ:(record('copy',data),int(state['write']))[1])
    on('NSMenuItem','action',0,lambda _:selectors[state['selector']])
    on('NSDraggingInfo','draggingPasteboard',0,lambda _:pasteboard)
    on('NSDraggingInfo','draggingSourceOperationMask',0,lambda _:state['mask'])
    on('NSEvent','charactersIgnoringModifiers',0,lambda _:string)
    on('NSString','length',0,lambda _:1)
    on('NSString','characterAtIndex:',1,lambda *_:state['key'])
    on('NSObject','keyDown:',1,lambda _,ev:record('super-key',ev))
    on('NSObject','respondsToSelector:',1,lambda *_:1)
    on('NSObject','highlight:withFrame:inView:',6,lambda _,flag,*rest:record('highlight',flag))
    count=0
    for editable,allow,has_image,paste_ok,write_ok in product((False,True),repeat=5):
        initial=test_image if has_image else 0
        state.update(editable=editable,allow=allow,image=initial,paste=paste_ok,write=write_ok)
        for operation in ('copy:', 'cut:', 'paste:', 'delete:'):
            state.update(selector=operation,image=initial)
            expected=allow and (operation=='copy:' and has_image or
                editable and (paste_ok if operation=='paste:' else has_image))
            assert bool(call('validateMenuItem:',menu_item)&255)==expected,(state,operation)
            assert bool(call('respondsToSelector:',selectors[operation])&255)==allow
            events.clear();state['image']=initial;call(operation,0)
            new=initial
            if allow and editable:
                if operation=='paste:' and paste_ok:new=paste_image
                if operation=='delete:' or operation=='cut:' and has_image and write_ok:new=0
            assert state['image']==new,(state,operation,events,new)
            assert [item for item in events if item[0]=='action']==([('action',new)] if new!=initial else []),events
            copies=[item for item in events if item[0]=='copy']
            assert bool(copies)==(has_image and allow and (operation=='copy:' or editable and operation=='cut:')),events
            count+=1
        for key in (8,127,0xf728,65):
            events.clear();state.update(key=key,image=initial)
            call('keyDown:',event)
            should_delete=allow and editable and key!=65
            assert state['image']==(0 if should_delete else initial)
            assert bool([item for item in events if item[0]=='super-key'])!=should_delete
            count+=1

    for style,editable,mask,paste_ok in product(range(5),(False,True),(0,1,2,4,5),(False,True)):
        state.update(editable=editable,allow=False,paste=paste_ok,mask=mask,image=test_image)
        m.call('-[NSImageCell setImageFrameStyle:]',cell,0,style)
        events.clear()
        accepted=editable and paste_ok and bool(mask&5)
        assert call('draggingEntered:',drag)==int(accepted),(state,style,events)
        assert events==([('highlight',1)] if accepted and style==2 else []),events
        events.clear();call('draggingExited:',drag)
        assert events==([('highlight',0)] if style==2 else [])
        if not accepted:continue
        events.clear();assert call('performDragOperation:',drag)&255
        assert state['image']==test_image and not events
        call('concludeDragOperation:',drag)
        assert state['image']==paste_image
        assert events==[('retain-data',1)]+([('highlight',0)] if style==2 else [])+[
            ('image',paste_image),('action',paste_image)],events
        count+=1
    for context,has_menu in product((False,True),repeat=2):
        state.update(context=context,menu=has_menu);events.clear()
        call('rightMouseDown:',event)
        assert events==([('menu',event,view)] if context and has_menu else [])
        count+=1
    print(f'{count} original command, menu validation, keyboard, drag and context-menu service cases verified.')


def verify_accessibility(m,cell,view,image):
    state={'image':image,'menu':False,'name':m.string('Qualification picture')}
    menu=m.obj('NSMenu');array=m.obj('NSArray');arrays={}

    def on(owner,selector,count,fn,sign='-'):
        m.handlers[sign,owner,selector]=(count,fn)

    def names(obj,*attributes):
        arrays[obj]=[m.string_value(value) for value in attributes if value]
        return obj

    def adding(obj,attribute):
        result=m.obj('NSArray');arrays[result]=arrays[obj]+[m.string_value(attribute)];return result

    m.methods['-','NSObject','accessibilityAttributeNames']=m.app.symbols['-[NSCell(NSCellAccessibility) accessibilityAttributeNames]']
    m.register('-[NSImage(NSImageAccessibility) _accessibilityTitle]')
    for method in ('accessibilityAttributeNames','accessibilityRoleAttribute','accessibilityTitleAttribute','accessibilityIsTitleAttributeSettable'):
        m.register(f'-[NSImageCell(NSImageCellAccessibility) {method}]')
    on('NSImageCell','type',0,lambda _:2)
    on('NSImageCell','image',0,lambda _:state['image'])
    on('NSImageCell','controlView',0,lambda _:view)
    on('NSImageCell','menu',0,lambda _:menu if state['menu'] else 0)
    on('NSImage','name',0,lambda _:state['name'])
    on('NSControl','class',0,lambda cls:cls,'+')
    on('NSImageView','isKindOfClass:',1,lambda *_:1)
    view_class=next(ptr for ptr,name in m.class_names.items() if name=='NSImageView')
    on('NSImageView','class',0,lambda _:view_class)
    on('NSImageView','menu',0,lambda _:menu if state['menu'] else 0)
    on('NSImageView','accessibilityIsSingleCelled',0,lambda _:1,'+')
    on('NSImageView','respondsToSelector:',1,lambda *_:1,'+')
    on('NSArray','alloc',0,lambda _:m.obj('NSArray'),'+')
    on('NSArray','initWithObjects:',11,names)
    on('NSArray','arrayByAddingObject:',1,adding)
    on('NSArray','retain',0,lambda obj:obj)
    on('NSArray','array',0,lambda _:names(m.obj('NSArray')),'+')
    on('NSArray','arrayWithObject:',1,lambda _,value:names(m.obj('NSArray'),value),'+')

    def call(method):
        return m.call(f'-[NSImageCell(NSImageCellAccessibility) {method}]',cell,0)[0]

    attributes=arrays[call('accessibilityAttributeNames')]
    assert set(attributes)=={'AXRole','AXRoleDescription','AXHelp','AXEnabled','AXFocused','AXParent',
        'AXWindow','AXTopLevelUIElement','AXPosition','AXSize','AXTitle'},attributes
    assert m.string_value(call('accessibilityRoleAttribute'))=='AXImage'
    assert m.string_value(call('accessibilityTitleAttribute'))=='Qualification picture'
    assert call('accessibilityIsTitleAttributeSettable')==0
    state['image']=0;assert call('accessibilityTitleAttribute')==0
    state['image']=image;state['name']=0;assert call('accessibilityTitleAttribute')==0
    # The original image walks its source representations if it has no
    # explicit name. Test the file and URL branches of the actual code.
    representation=m.reserve();m.write(image+0x14,'I',representation)
    file_path=m.string('/tmp/Caller picture.tiff');display_name=m.string('Caller picture.tiff')
    manager=m.obj('NSFileManager');url=m.obj('NSURL');https_path=m.string('/art/Caller%20picture.png')
    on('NSString','self',0,lambda obj:obj,'+')
    on('NSURL','self',0,lambda obj:obj,'+')
    on('NSString','isKindOfClass:',1,lambda _,cls:int(m.class_names.get(cls)=='NSString'))
    on('NSURL','isKindOfClass:',1,lambda _,cls:int(m.class_names.get(cls)=='NSURL'))
    on('NSFileManager','defaultManager',0,lambda _:manager,'+')
    on('NSFileManager','displayNameAtPath:',1,lambda _,path:display_name if path==file_path else 0)
    on('NSString','stringByDeletingPathExtension',0,lambda value:m.string(m.string_value(value).rsplit('.',1)[0]))
    on('NSString','lastPathComponent',0,lambda value:m.string(m.string_value(value).rsplit('/',1)[-1]))
    m.write(representation+0x20,'I',file_path)
    assert m.string_value(call('accessibilityTitleAttribute'))=='Caller picture'
    for is_file in (True,False):
        m.write(representation+0x20,'I',url)
        on('NSURL','isFileURL',0,lambda _,is_file=is_file:int(is_file))
        on('NSURL','path',0,lambda _,is_file=is_file:file_path if is_file else https_path)
        assert m.string_value(call('accessibilityTitleAttribute'))==('Caller picture' if is_file else 'Caller%20picture')
    state['name']=m.string('Explicit title')
    assert m.string_value(call('accessibilityTitleAttribute'))=='Explicit title'
    m.write(image+0x14,'I',0)
    method='-[NSCell(NSCellAccessibility) accessibilityActionNames]'
    for has_menu in (False,True):
        state['menu']=has_menu
        actual=arrays[m.call(method,cell,0)[0]]
        assert actual==(['AXShowMenu'] if has_menu else []),actual
    print('Original AXImage role, eleven attributes without numeric AXValue, read-only image/file/URL title, and conditional AXShowMenu verified.')


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reference',type=Path,default=Path(__file__).resolve().parents[2])
    args=parser.parse_args()
    if not replay(args.reference):
        raise SystemExit('Original image well replay did not pass')
