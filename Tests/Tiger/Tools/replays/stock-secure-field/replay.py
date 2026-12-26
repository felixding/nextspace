"""Native i386 AppKit secure-cell decode, masking and editing service replay."""
from hashlib import sha256
from pathlib import Path
import os
import plistlib
import sys

HERE = Path(__file__).resolve().parent
EVIDENCE = HERE.parent if (HERE.parent / 'pane-caption-proof').is_dir() else Path(os.environ['NXT_TIGER_EVIDENCE'])
os.environ.setdefault('LIBUNICORN_PATH', str(EVIDENCE / 'scroller-trace'))
sys.path[:0] = [str(EVIDENCE / path) for path in (
    'pane-caption-proof', 'text-field-trace', 'brushed-metal/unfocused-shadow/packages')]
from native import Field
from trace import DVD, TigerDVD, dvd_inputs
from machine import Machine, word, f32

APPKIT_SHA = '163799728e45c77c58f376812b4c8d8ff0e187e70d4ee7a3215b7184f2f5c7a8'
ARCHIVES = {
    'afp': ('System/Library/Filesystems/AppleShare/afp_mount.app/Contents/Resources/English.lproj/Password.nib',
        'fb2eee53e6052d9e43fecfb25eb8bac73815929de7cfa5715fc7f7ebacf92ca0',
        ((58,62),(493,498),(501,505),(508,512)), (190,'PasswordEdit',58)),
    'pdf': ('System/Library/Frameworks/Quartz.framework/Versions/A/Frameworks/PDFKit.framework/Versions/A/Resources/English.lproj/PasswordView.nib',
        'd7bcca9fd887822ea355c2f5e7198f95c96cab11a946bfeb125fbd44d481f38c',
        ((12,16),), (66,'_passwordField',12)),
}
SECURE = 'NSSecureTextFieldCell'
VIEW = 'NSSecureTextView'
CONTROL = 'NSSecureTextField'


def archive_records(dvd, kind):
    path, checksum, expected, connection = ARCHIVES[kind]
    data = dvd.fork(dvd.entries[path + '/keyedobjects.nib'])
    assert sha256(data).hexdigest() == checksum
    archive = plistlib.loads(data)
    objects = archive['$objects']
    def resolve(ref):
        return (objects[ref.data] if ref.data else None) if isinstance(ref, plistlib.UID) else ref
    def name(obj):
        return resolve(obj['$class'])['$classname'] if isinstance(obj, dict) and '$class' in obj else None
    def value(ref):
        obj = resolve(ref)
        if name(obj) in ('NSString', 'NSMutableString'):
            return value(obj['NS.string'])
        if name(obj) in ('NSFont', 'NSColor'):
            keys = ('NSName','NSSize','NSfFlags','NSColorSpace','NSCatalogName','NSColorName','NSRGB')
            return {'class':name(obj), **{k:value(obj[k]) for k in keys if k in obj}}
        return obj if not isinstance(obj, dict) else ref
    root = resolve(archive['$top']['IB.objectdata'])
    connectors = resolve(root['NSConnections'])['NS.objects']
    records = []
    for index, obj in enumerate(objects):
        if name(obj) != 'NSClassSwapper' or value(obj['NSClassName']) != CONTROL:
            continue
        assert value(obj['NSOriginalClassName']) == 'NSTextField'
        cell_ref = obj['NSCell']; cell = resolve(cell_ref)
        assert name(cell) == 'NSTextFieldCell' and cell['NSControlView'] == plistlib.UID(index)
        attrs = {k:value(v) for k,v in cell.items() if k not in ('$class','NSControlView')}
        attrs['NSControlView'] = None
        assert not attrs['NSContents'] and attrs['NSSupport']['NSSize'] == 13.
        records.append((index,cell_ref.data,attrs))
    assert tuple((a,b) for a,b,_ in records) == expected
    index, label, destination = connection; outlet = objects[index]
    assert (plistlib.UID(index) in connectors and name(outlet)=='NSNibOutletConnector' and
            value(outlet['NSLabel']) == label and outlet['NSSource']==root['NSRoot'] and
            outlet['NSDestination']==plistlib.UID(destination))
    if kind == 'pdf':
        action = objects[68]
        assert name(action)=='NSNibControlConnector' and value(action['NSLabel'])=='passwordEntered:'
        assert action['NSSource']==plistlib.UID(destination) and action['NSDestination']==root['NSRoot']
    return records


class SecureMachine(Machine):
    """Run secure overrides, substituting only their documented framework services."""
    def __init__(self, binaries):
        super().__init__(binaries)
        assert sha256(self.app.data).hexdigest() == APPKIT_SHA
        self.selectors = {}; self.events = []
        self.field = self.obj(CONTROL, 0x200)
        self.cell = self.obj(SECURE); self.decoded = self.obj('NSTextFieldCell')
        self.editor = self.obj(VIEW, 0x400); self.storage = self.obj('NSTextStorage')
        self.coder = self.obj('NSKeyedUnarchiver'); self.font = self.obj('NSFont')
        self.charset = self.obj('NSCharacterSet'); self.window = self.obj('NSWindow')
        self.clip = self.obj('NSView'); self.color = self.obj('NSColor')
        self.center = self.obj('NSNotificationCenter'); self.menu = self.obj('NSMenu')
        self.item = self.obj('NSMenuItem'); self.empty_array = self.obj('NSArray')
        self.key = True; self.covered = True; self.editing = False; self.installed = self.decoded
        self.length = 6; self.action = 0; self.copied = {}
        self.properties = {'isEnabled':1,'isEditable':1,'isBezeled':1,'bezelStyle':0,'drawsBackground':1,
          'backgroundColor':self.color,'textColor':self.color,'alignment':0,'wraps':0,'font':self.font,
          'tag':97,'sendsActionOnEndEditing':1,'placeholderString':self.string('Synthetic prompt'),
          'placeholderAttributedString':0}
        self.register(
            f'-[{CONTROL} initWithCoder:]', f'-[{CONTROL} _commonSecureTextFieldInit:]',
            f'+[{CONTROL} cellClass]', f'-[{SECURE} initTextCell:]', f'-[{SECURE} initWithCoder:]',
            f'-[{SECURE} echosBullets]', f'-[{SECURE} setEchosBullets:]',
            f'-[{SECURE} _bulletCharacter]', f'-[{SECURE} _bulletStringForString:]')
        self.on('*','class',0,lambda obj:self.cls(self.objects[obj]))
        for name in (CONTROL,SECURE,VIEW,'NSTextField','NSColor'):
            self.on(name,'class',0,lambda obj:obj,'+')
        for method in ('retain','autorelease'):
            self.on('*',method,0,lambda obj:obj)
        self.on('*','release',0,lambda _:0);self.on('*','zone',0,lambda _:0)
        self.on('NSObject','initWithCoder:',1,lambda obj,_:self.event('super-decode',obj) or obj)
        self.on('NSObject','initTextCell:',1,lambda obj,_:self.event('init-text',obj) or obj)
        self.on(CONTROL,'cell',0,lambda _:self.installed)
        self.on(CONTROL,'setCell:',1,lambda _,cell:self.set_cell(cell))
        self.on(SECURE,'allocWithZone:',1,lambda *_:self.cell,'+')
        for getter, value in self.properties.items():
            self.on('NSTextFieldCell',getter,0,lambda _,value=value:value)
            setter='set'+(getter[2:] if getter.startswith('is') else getter[0].upper()+getter[1:])+':'
            self.on(SECURE,setter,1,lambda _,val,getter=getter:self.copy_property(getter,val))
        self.on(SECURE,'font',0,lambda _:self.font)
        self.on('NSColor','whiteColor',0,lambda _:self.color,'+')
        self.on('NSNotificationCenter','defaultCenter',0,lambda _:self.center,'+')
        self.on('NSNotificationCenter','addObserver:selector:name:object:',4,
                lambda _,observer,selector,name,source:self.event('observer',self.cstring(selector)))
        self.on('NSFont','coveredCharacterSet',0,lambda _:self.charset)
        self.on('NSCharacterSet','characterIsMember:',1,lambda _,_ch:int(self.covered))
        self.on('NSString','length',0,lambda obj:self.string_info(obj)[1])
        self.on('NSString','stringWithCharacters:length:',2,
                lambda _,ptr,n:self.string(bytes(self.cpu.mem_read(ptr,n*2)).decode('utf-16le')),'+')
        self.functions.update({'_objc_assign_ivar':(3,self.assign),
            '_objc_assign_global':(2,lambda value,ptr:self.assign(value,ptr,0)),
            '_NSZoneMalloc':(2,lambda _,size:self.reserve(size)), '_NSZoneFree':(2,lambda *_:0)})
        self.on(VIEW,'textStorage',0,lambda _:self.storage)
        self.on('NSTextStorage','length',0,lambda _:self.length)
        self.on('NSObject','setSelectedRange:affinity:stillSelecting:',4,
                lambda _,start,count,affinity,drag:self.event('selection',start,count,affinity,drag))
        self.on(CONTROL,'_editingInView:',1,lambda _,_view:int(self.editing),'+')
        self.on(CONTROL,'isKindOfClass:',1,lambda _,kind:int(kind==self.cls('NSTextField')))
        self.on('NSObject','drawInteriorWithFrame:inView:',5,
                lambda obj,*_:self.event('masked-draw',self.string_info(self.u32(obj+4))[1],
                                        all(ch=='\u2022' for ch in self.string_value(self.u32(obj+4)))))
        self.on(SECURE,'drawsBackground',0,lambda _:1)
        self.on(SECURE,'backgroundColor',0,lambda _:self.color)
        self.on('NSColor','set',0,lambda _:self.event('fill-color'))
        self.on(SECURE,'drawingRectForBounds:',4,lambda *_:(2.,3.,156.,17.))
        self.intercept('_NSRectFill',4,lambda *_:self.event('fill-empty'))
        self.on('NSArray','array',0,lambda _:self.empty_array,'+')
        self.on('NSMenu','menuZone',0,lambda _:0,'+')
        self.on('NSMenu','allocWithZone:',1,lambda *_:self.menu,'+')
        self.on('NSMenu','initWithTitle:',1,lambda *_:self.menu)
        self.on('NSString','copyWithZone:',1,lambda obj,_:obj)
        self.on('NSMenu','addItemWithTitle:action:keyEquivalent:',3,
                lambda _,title,action,key:self.event('menu-item',self.cstring(action)) or self.item)
        self.intercept('__NXKitString',0,lambda:self.string('Menu item'))
        self.intercept('_NSBeep',0,lambda:self.event('beep'))
        self.on('NSMenuItem','action',0,lambda _:self.action)
        self.on('NSObject','validateUserInterfaceItem:',1,lambda *_:1)
        self.on(VIEW,'window',0,lambda _:self.window)
        self.on('NSWindow','isKeyWindow',0,lambda _:int(self.key))
        self.app_obj=self.obj('NSApplication')
        slot=self.reserve(4);self.write(slot,'I',self.app_obj);self.global_pointer('_NSApp',slot)
        self.on('NSApplication','contextID',0,lambda _:43)
        self.functions['_CGSSetSecureEventInput']=(2,lambda context,flag:self.event('security',context,flag))
        self.on('NSObject','setDelegate:',1,lambda _,delegate:self.event('delegate',bool(delegate)))
        self.register(f'-[{VIEW} enableSecureInput:]')

    def on(self,owner,selector,count,callback,sign='-'):
        self.handlers[sign,owner,selector]=count,callback

    def cls(self,name):
        return next(ptr for ptr,kind in self.class_names.items() if kind==name)

    def selector(self,name):
        if name not in self.selectors:
            data=name.encode()+b'\0';ptr=self.reserve(len(data));self.cpu.mem_write(ptr,data);self.selectors[name]=ptr
        return self.selectors[name]

    def method(self,owner,name,receiver,*arguments,sign='-'):
        return self.call(f'{sign}[{owner} {name}]',receiver,self.selector(name),*arguments)

    def intercept(self,symbol,count,callback):
        self.hook(symbol,lambda *_:self.ret(callback(*self.args(count))))

    def event(self,*entry):
        self.events.append(entry); return 0

    def verify_shared_editor(self):
        self.register(f'+[{SECURE} _sharedSecureFieldEditor]',f'+[{SECURE} _sharedSecureFieldEditorCreate]',f'-[{CONTROL} _fieldEditor]')
        first_thread=self.reserve(0x100);second_thread=self.reserve(0x100);thread=first_thread
        self.intercept('___NSAppKitGetThreadSpecificData',0,lambda:thread)
        self.on(VIEW,'allocWithZone:',1,lambda *_:self.obj(VIEW,0x400),'+')
        self.on(VIEW,'initWithFrame:',4,lambda obj,*values:obj)
        self.on(VIEW,'setFieldEditor:',1,lambda obj,value:self.event('field-editor',obj,value))
        cls=self.cls(SECURE);query='_sharedSecureFieldEditor';create='_sharedSecureFieldEditorCreate'
        assert self.method(SECURE,query,cls,sign='+')[0]==0
        first=self.method(SECURE,create,cls,sign='+')[0]
        assert first and self.method(SECURE,query,cls,sign='+')[0]==first
        assert self.method(SECURE,create,cls,sign='+')[0]==first
        assert self.method(CONTROL,'_fieldEditor',self.field)[0]==first
        thread=second_thread
        assert self.method(SECURE,query,cls,sign='+')[0]==0
        second=self.method(SECURE,create,cls,sign='+')[0]
        assert second and second!=first
        thread=first_thread
        assert self.method(SECURE,query,cls,sign='+')[0]==first
        assert ('field-editor',first,1) in self.events and ('field-editor',second,1) in self.events
        print('The original secure native field editor is reused on its thread and isolated from another thread.')

    def caps_lock_geometry(self):
        self.register(f'-[{VIEW} drawRect:]')
        self.write(self.editor+0x54,'I',self.storage)
        layout=self.obj('NSLayoutManager');path=self.obj('NSBezierPath');transform=self.obj('NSAffineTransform')
        self.on(VIEW,'layoutManager',0,lambda _:layout)
        self.on('NSTextStorage','setEnabled:',1,lambda _,enabled:self.event('secured-drawing',enabled))
        self.on('NSLayoutManager','numberOfGlyphs',0,lambda _:self.length)
        self.on('NSLayoutManager','textContainerForGlyphAtIndex:effectiveRange:',2,lambda *_:0)
        self.on('NSLayoutManager','invalidateLayoutForCharacterRange:isSoft:actualCharacterRange:',4,lambda *_:0)
        self.on('NSLayoutManager','invalidateGlyphsForCharacterRange:changeInLength:actualCharacterRange:',4,lambda *_:0)
        self.on('NSObject','drawRect:',4,lambda *_:self.event('draw-secure-editor'))
        self.on(VIEW,'bounds',0,lambda _:(0.,0.,156.,17.))
        self.on('NSBezierPath','bezierPath',0,lambda _:path,'+')
        for selector,count in (('moveToPoint:',2),('lineToPoint:',2),('appendBezierPathWithArcWithCenter:radius:startAngle:endAngle:',5)):
            self.on('NSBezierPath',selector,count,lambda _,*values,selector=selector:self.event(selector,*map(f32,values)))
        self.on('NSColor','colorWithCalibratedWhite:alpha:',2,lambda _,*values:self.event('caps-ink',*map(f32,values)) or self.color,'+')
        self.on('NSAffineTransform','alloc',0,lambda _:transform,'+')
        self.on('NSAffineTransform','init',0,lambda obj:obj)
        self.on('NSAffineTransform','setTransformStruct:',6,lambda _,*values:self.event('caps-transform',*map(f32,values)))
        self.on('NSBezierPath','transformUsingAffineTransform:',1,lambda *_:0)
        self.on('NSBezierPath','fill',0,lambda _:self.event('caps-fill'))
        locked=False
        self.functions['_CGSInputModifierKeyState']=(2,lambda *_:int(locked))
        self.events.clear();self.key=True
        self.method(VIEW,'drawRect:',self.editor,*map(word,(0.,0.,156.,17.)))
        assert ('caps-fill',) not in self.events
        locked=True;self.key=False;self.events.clear()
        self.method(VIEW,'drawRect:',self.editor,*map(word,(0.,0.,156.,17.)))
        assert ('caps-fill',) not in self.events
        self.key=True;self.events.clear()
        self.method(VIEW,'drawRect:',self.editor,*map(word,(0.,0.,156.,17.)))
        return self.events.copy()

    def assign(self,value,obj,offset):
        self.write(obj+offset,'I',value);return value

    def set_cell(self,cell):
        self.installed=cell;return self.event('set-cell',cell)

    def copy_property(self,name,value):
        self.copied[name]=value;return self.event('copy-property',name)


def verify():
    binaries=dvd_inputs('AppKit','Foundation')
    archive_field=Field(binaries)
    with DVD.open('rb') as disk:
        dvd=TigerDVD(disk)
        for name in ARCHIVES:
            for _,_,attrs in archive_records(dvd,name):
                decoded=archive_field.decode(attrs)
                assert decoded==dict(isEnabled=1,isEditable=1,isSelectable=1,isScrollable=1,wraps=0,
                    isBordered=0,isBezeled=1,controlSize=0,bezelStyle=0,drawsBackground=1),decoded
    print('Five original archived secure fields verified: AFP and independent PDFKit outlet/action.')
    # Enter the inherited square text-cell color selector with the actual
    # archived secure allocation. The original adjusts calibrated brightness
    # to 1/3 with full opacity for a standard black text color.
    base_flags=archive_field.read(archive_field.cell+8,'B')[0]
    archive_field.write(archive_field.cell+8,'B',base_flags|4)
    ink=archive_field.u32(archive_field.cell+0x28)
    if archive_field.colors[ink]=='textColor':
        archive_field.colors[ink]='blackColor'
    text,background=archive_field.reserve(),archive_field.reserve()
    archive_field.cell_call('NSTextFieldCell','_getTextColor:backgroundColor:',text,background)
    disabled=archive_field.colors[archive_field.u32(text)]
    assert disabled[0]=='calibrated-hsba' and disabled[1:3]==(0.,0.) and abs(disabled[3]-1/3)<1e-7 and disabled[4]==1.,disabled
    assert archive_field.colors[archive_field.u32(background)] in ('textBackgroundColor','whiteColor','1 1 1')
    print('Inherited original secure disabled text uses 1/3 gray brightness at full opacity.')
    archive_field.write(archive_field.cell+8,'B',base_flags)
    archive_field.arc['NSContents']='\u2022'*8
    for w,h in ((160,22),(225,24),(64,22)):
        frame=(0.,0.,float(w),float(h));text_rect=(4.,3.,float(w-8),float(h-5))
        assert ('idle-text',text_rect,2.,1) in archive_field.draw_field(frame),archive_field.ops
    print('Original inherited idle echo drawing has the same two-point text padding as the secure editor.')
    m=SecureMachine(binaries)
    # Exact already-secure cell is kept. An ordinary decoded cell runs the
    # original replacement routine and transfers the observed properties.
    m.installed=m.cell
    assert m.method(CONTROL,'initWithCoder:',m.field,m.coder)[0]==m.field
    assert m.events==[('super-decode',m.field)],m.events
    m.events.clear();m.installed=m.decoded
    assert m.method(CONTROL,'initWithCoder:',m.field,m.coder)[0]==m.field and m.installed==m.cell
    assert m.copied=={k:v for k,v in m.properties.items() if k!='placeholderAttributedString'},m.copied
    has_copy=[row[1] for row in m.events if row[0]=='copy-property']
    assert has_copy==['isEnabled','isEditable','isBezeled','bezelStyle','isEditable','drawsBackground',
        'backgroundColor','textColor','alignment','wraps','font','tag','sendsActionOnEndEditing','placeholderString'],has_copy
    assert [row[1] for row in m.events if row[0]=='observer']==['_enableSecurity:','_disableSecurity:']
    assert m.method(SECURE,'echosBullets',m.cell)[0]&0xff==1
    m.method(SECURE,'setEchosBullets:',m.cell,0)
    m.method(SECURE,'initWithCoder:',m.cell,m.coder)
    assert m.method(SECURE,'echosBullets',m.cell)[0]&0xff==1
    print('Native secure constructor and decoder replace only mismatched cells and default to echo.')
    for echo,covered,character in ((1,True,'\u2022'),(1,False,'*'),(0,True,'\u200b'),(0,False,'*')):
        m.covered=covered;m.method(SECURE,'setEchosBullets:',m.cell,echo)
        assert m.method(SECURE,'_bulletCharacter',m.cell)[0]&0xffff==ord(character)
        for sample in ('','x','a\U0001f642b','x'*129):
            original=m.string(sample)
            masked=m.method(SECURE,'_bulletStringForString:',m.cell,original)[0]
            assert m.string_value(masked)==character*(len(sample.encode('utf-16le'))//2)
    m.covered=True;m.method(SECURE,'setEchosBullets:',m.cell,1)
    original=m.string('Example');m.write(m.cell+4,'I',original)
    m.events.clear();m.method(SECURE,'drawInteriorWithFrame:inView:',m.cell,*map(word,(0.,0.,160.,22.)),m.field)
    assert m.events==[('masked-draw',7,True)] and m.u32(m.cell+4)==original,m.events
    m.editing=True;m.events.clear();m.method(SECURE,'drawInteriorWithFrame:inView:',m.cell,*map(word,(0.,0.,160.,22.)),m.field)
    assert not m.events
    m.editing=False;m.method(SECURE,'setEchosBullets:',m.cell,0)
    m.method(SECURE,'drawInteriorWithFrame:inView:',m.cell,*map(word,(0.,0.,160.,22.)),m.field)
    assert m.events==[('fill-color',),('fill-empty',)]
    print('Mask drawing preserves the model and uses one bullet per UTF-16 unit, including the fallback and echo-off routes.')
    m.events.clear()
    for proposed in ((0,0),(2,0),(5,1),(0,6)):
        for mode in (0,1,2):
            wanted=(0,6) if proposed[1] or mode else (6,0)
            assert m.method(VIEW,'selectionRangeForProposedRange:granularity:',m.editor,*proposed,mode)==wanted
        m.method(VIEW,'setSelectedRange:affinity:stillSelecting:',m.editor,*proposed,1,0)
        assert m.events[-1]==('selection',*( (0,6) if proposed[1] else (6,0) ),1,0)
    print('Original secure selection is all or collapsed at the end; word and paragraph selection cover the entire field.')
    assert m.method(VIEW,'writablePasteboardTypes',m.editor)[0]==m.empty_array
    assert m.method(VIEW,'writeSelectionToPasteboard:type:',m.editor,0,0)[0]==0
    assert m.method(VIEW,'_acceptsMarkedText',m.editor)[0]==0
    assert m.method(VIEW,'_allowKillRing',m.cls(VIEW),sign='+')[0]==0
    m.events.clear();m.method(VIEW,'copy:',m.editor,0);assert m.events==[('beep',)]
    m.events.clear();m.method(VIEW,'complete:',m.editor,0);m.method(VIEW,'startSpeaking:',m.editor,0);assert not m.events
    m.method(VIEW,'menuForEvent:',m.editor,0)
    assert m.events==[('menu-item',name) for name in ('cut:','copy:','paste:','delete:','selectAll:')],m.events
    for slot,expected in ((0xa209a314,0),(0xa209a310,0),(0xa209a30c,1),(0xa209df50,1),(0xa209a304,1)):
        m.action=m.u32(slot)
        assert m.method(VIEW,'validateUserInterfaceItem:',m.editor,m.item)[0]&0xff==expected
    print('Native editor disables outbound pasteboard, copy/cut commands, marked input, completion and kill-ring publication; five-item menu verified.')
    category='NSSecureTextFieldCell(NSSecureTextFieldCellAccessibility)'
    assert m.method(category,'accessibilityValueAttribute',m.cell)[0]==0
    assert m.method(category,'accessibilityIsSubroleAttributeSettable',m.cell)[0]==0
    assert m.method(category,'accessibilityParameterizedAttributeNames',m.cell)[0]==m.empty_array
    m.events.clear();m.key=True;m.method(VIEW,'enableSecureInput:',m.editor,1)
    assert m.events==[('security',43,1)],m.events
    m.events.clear();m.method(VIEW,'setDelegate:',m.editor,0)
    assert ('security',43,0) in m.events,m.events
    m.events.clear();m.key=False;m.method(VIEW,'enableSecureInput:',m.editor,1)
    assert not m.events,m.events
    print('Native accessibility omits the value/parameterized ranges and editor security follows the key window and delegate teardown.')
    caps=m.caps_lock_geometry()
    assert ('caps-fill',) in caps and ('caps-transform',1.,0.,0.,1.,138.,0.) in caps
    ink=next(event for event in caps if event[0]=='caps-ink')
    assert ink[1]==0. and abs(ink[2]-.4)<1e-7
    arcs=[event[1:] for event in caps if event[0]=='appendBezierPathWithArcWithCenter:radius:startAngle:endAngle:']
    assert len(arcs)==4 and all(arc[2]==4. for arc in arcs)
    assert sum(event[0]=='moveToPoint:' for event in caps)==3 and sum(event[0]=='lineToPoint:' for event in caps)==11
    print('Original Caps Lock indicator is a 17-point translucent badge attached to the active secure editor.')
    SecureMachine(binaries).verify_shared_editor()
    return True

if __name__ == '__main__':
    verify()
