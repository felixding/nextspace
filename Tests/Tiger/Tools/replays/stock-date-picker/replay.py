"""Exercise the Intel 8H1619 date picker's original AppKit decision paths.

The original objects execute inside the common i386 replay machine. NSDate,
NSString, button sizing, and AppKit's event and window services are explicit
host boundaries. Native date formatting and complete framebuffer drawing are
observed separately in DatePickerCheck.
"""

from hashlib import sha256
from itertools import product
from pathlib import Path
import argparse
import json
import os
import struct
import sys


APPKIT = '163799728e45c77c58f376812b4c8d8ff0e187e70d4ee7a3215b7184f2f5c7a8'


def verify_native_observations(evidence):
    """Verify the actual original fixture's service and geometry receipts."""
    for tint,number in (('blue',1),('graphite',6)):
        lines=(evidence/(tint+'-native.log')).read_text().splitlines()
        assert lines[0]==f'original control tint {number}',lines[:1]
        style=[line for line in lines if line.startswith('requested style 2 returned ')]
        assert style and set(style)=={'requested style 2 returned 0'}
        part_geometry={
            100:('103.396','27.000'),110:('189.337','27.000'),
            181:('138.780','27.000'),182:('121.655','27.000'),
            200:('138.500','148.000'),201:('122.000','123.000'),202:('276.500','148.000')}
        for tag,expected in part_geometry.items():
            row=next(line.split() for line in lines if line.startswith(f'picker {tag} '))
            index=row.index('natural')
            assert tuple(row[index+1:index+3])==expected,(tint,tag,row)
        for tag in (200,201,202,203,204,205):
            rows=[line.split() for line in lines if line.startswith(f'picker {tag} ')]
            assert rows and all(row[row.index('focusable')+1]=='0' for row in rows),(tint,tag)
        assert 'services 400 menu 0 actions ()' in lines
        assert 'services 403 menu 1 actions (AXShowMenu)' in lines
        actions=[line.split() for line in lines if line.startswith('action ')]
        assert [(row[1],row[3]) for row in actions]==[('100','10'),('401','1'),('401','6'),('401','1')],actions
        captures=json.loads((evidence/(tint+'-title-audit.json')).read_text())
        assert len(captures)==38 and len({row['capture'] for row in captures})==38
    optical=json.loads((evidence/'original-graphical-visual-states.json').read_text())
    assert len(optical['capture_rows'])==9 and optical['selection_fill_rgb']==[147,147,147]
    for row in optical['capture_rows']:
        assert row['maximum_channel_error']==0 and all(value==0 for key,value in row.items() if key.endswith('differing_pixels'))
    print('76 original native fixture states: text geometry, control tint, unsupported style, custom AXShowMenu, calendar/clock actions, and identical enabled/disabled graphical frames verified')


def reference_root():
    here = Path(__file__).resolve()
    for parent in here.parents:
        if parent.name == 'reference' and parent.parent.name == 'tiger':
            return parent
        if (parent / '.build/tiger/reference/isos').is_dir():
            return parent / '.build/tiger/reference'
    raise RuntimeError('The pinned local Intel Tiger reference is required')


def verify_date_time_application(evidence, Machine):
    """Check the original pane's archived controls and graphical first click."""
    import plistlib

    bundle = (evidence / 'DateTime.macho').read_bytes()
    nib = (evidence / 'TimePref.keyedobjects.nib').read_bytes()
    assert sha256(bundle).hexdigest() == '3c6b00ef82a8639df9836327a2767a0c32ce62b19964658250572ac1226e12de'
    assert sha256(nib).hexdigest() == '7de495968e50c4fc29f7815cd5ea8f566bbfd03fd6c28d00bea34b82e66b974d'
    objects = plistlib.loads(nib)['$objects']

    def resolve(value):
        return objects[value.data] if isinstance(value, plistlib.UID) else value

    cells = []
    for view in objects:
        if not isinstance(view, dict) or 'NSCell' not in view:
            continue
        cell = resolve(view['NSCell'])
        if not isinstance(cell, dict) or '$class' not in cell:
            continue
        if resolve(cell['$class'])['$classname'] != 'NSDatePickerCell':
            continue
        cls = resolve(view['$class'])['$classname']
        if cls == 'NSClassSwapper':
            assert resolve(view['NSOriginalClassName']) == 'NSDatePicker'
            cls = resolve(view['NSClassName'])
        cells.append((cls, cell.get('NSDatePickerType', 0), cell['NSDatePickerElements']))
    assert sorted(cells) == sorted([
        ('NSDatePicker', 0, 0xe0), ('NSDatePicker', 0, 0xe),
        ('DTGraphicalDatePicker', 1, 0xc0), ('DTGraphicalDatePicker', 1, 0xe)])

    # The pinned bundle is stripped. These are the i386 method entry points
    # from its Objective-C method lists, executed by the existing machine.
    m = Machine({'AppKit': bundle})
    assert sha256(m.app.data).hexdigest() == '711ca6cd0542f2c768b39e3a9ada7b9762ab8042056295618742d3970ca1e0c2'
    method_addresses = {
        'shouldEnableGraphicalPickers': 0x2666,
        'setGraphicalDatePickersEnabled:': 0x26b8,
        'setTextualDatePickersEnabled:': 0x2704,
        'datePickerClickedAction': 0x2750,
        'stopClock:': 0x28dd,
        'setDirty:': 0x2965,
    }
    m.methods.update({('-', 'TimePref', key): value for key, value in method_addresses.items()})
    m.app.symbols['-[DTGraphicalDatePicker mouseDown:]'] = 0x3112
    pane, graph1, graph2, text1, text2, save, revert, clock, authenticator, event = (
        m.obj(cls) for cls in ('TimePref', 'DTGraphicalDatePicker', 'DTGraphicalDatePicker',
                               'NSDatePicker', 'NSDatePicker', 'NSButton', 'NSButton',
                               'NSTimer', 'Authenticator', 'NSEvent'))
    for graph in (graph1, graph2):
        m.write(graph + 0x5c, 'I', pane)
    m.write(pane + 0x5c, '6I', save, revert, graph1, graph2, text1, text2)
    enabled = {}
    trace = []
    authorized = False

    def on(owner, selector, count, callback, sign='-'):
        m.handlers[sign, owner, selector] = (count, callback)

    def set_enabled(obj, value):
        enabled[obj] = bool(value)
        trace.append(('enabled', obj, bool(value)))

    on('Authenticator', 'sharedAuthenticator', 0, lambda _: authenticator, '+')
    on('Authenticator', 'isAuthenticated', 0, lambda _: authorized)
    for cls in ('DTGraphicalDatePicker', 'NSDatePicker', 'NSButton'):
        on(cls, 'setEnabled:', 1, set_enabled)
    on('DTGraphicalDatePicker', 'isEnabled', 0, lambda obj: enabled[obj])
    on('NSTimer', 'invalidate', 0, lambda _: trace.append('timer invalidated'))
    on('NSTimer', 'release', 0, lambda _: trace.append('timer released'))
    on('NSObject', 'mouseDown:', 1, lambda obj, e: trace.append(('stock picker', obj, e)))

    for authorized, syncing in product((False, True), repeat=2):
        trace.clear()
        enabled = {graph1: False, graph2: False, text1: False, text2: False}
        m.write(pane + 0x78, 'I', clock)
        m.write(pane + 0x7c, 'B', syncing)
        m.write(pane + 0x84, 'B', 0)
        m.write(pane + 0x86, 'B', 0)
        m.call('-[DTGraphicalDatePicker mouseDown:]', graph1, 0, event)
        if not authorized or syncing:
            assert trace == [] and m.u32(pane + 0x78) == clock
            continue
        assert trace == ['timer invalidated', 'timer released',
            ('enabled', text1, True), ('enabled', text2, True),
            ('enabled', graph1, True), ('enabled', graph2, True),
            ('enabled', save, True), ('enabled', revert, True),
            ('stock picker', graph1, event)]
        assert m.u32(pane + 0x78) == 0 and m.read(pane + 0x84, 'B') == (1,)
        trace.clear()
        m.call('-[DTGraphicalDatePicker mouseDown:]', graph2, 0, event)
        assert trace == [('stock picker', graph2, event)]
    print('Original Date & Time pane: two stock textual pickers and two graphical view subclasses with stock NSDatePickerCell; the first permitted graphical click pauses the clock and enables editing before forwarding the event')


def verify_text_subfield_contract(Machine, dvd_inputs):
    """Execute Tiger's original formatter selection and ICU field parser."""
    m = Machine(dvd_inputs('AppKit', 'Foundation'))
    cell, array, charset, formatter = (m.obj(cls) for cls in
        ('NSDatePickerCell', 'NSMutableArray', 'NSCharacterSet', 'NSDateFormatter'))
    m.write(cell+0x5c,'I',array)
    mutable, entries = {}, []

    def on(owner, selector, count, callback, sign='-'):
        m.handlers[sign,owner,selector]=(count,callback)

    def text(obj):
        return mutable[obj] if obj in mutable else m.string_value(obj)

    def add(element,value):
        entries.append((m.obj('_NSDatePickerCellSubfield'),element,value))

    on('NSDatePickerCell','_addEditableSubfieldForElement:dateFormat:',2,
        lambda _,element,pattern:add(element,text(pattern)))
    on('NSDatePickerCell','_addStaticSubfieldWithString:',1,
        lambda _,literal:add(100,text(literal)))
    on('NSMutableArray','count',0,lambda _:len(entries))
    on('NSMutableArray','objectAtIndex:',1,lambda _,index:entries[index][0])
    on('NSMutableArray','removeLastObject',0,lambda _:entries.pop() and 0)
    on('NSMutableArray','removeAllObjects',0,lambda _:entries.clear())
    on('_NSDatePickerCellSubfield','element',0,lambda obj:next(row[1] for row in entries if row[0]==obj))
    on('NSString','length',0,lambda obj:len(text(obj).encode('utf-16le'))//2)
    on('NSString','getCharacters:range:',3,lambda obj,destination,start,length:
        m.cpu.mem_write(destination,text(obj).encode('utf-16le')[start*2:(start+length)*2]))
    on('NSString','alloc',0,lambda _:m.obj('NSString'),'+')
    on('NSString','initWithCharacters:length:',2,lambda _,address,length:
        m.string(m.cpu.mem_read(address,length*2).decode('utf-16le')))

    def init_mutable(obj,start):
        mutable[obj]=text(start)
        return obj

    def append(obj,part):
        mutable[obj]+=text(part)

    def append_character(obj,fmt,character):
        assert text(fmt)=='%C'
        mutable[obj]+=chr(character)

    on('NSMutableString','alloc',0,lambda _:m.obj('NSMutableString'),'+')
    on('NSMutableString','initWithString:',1,init_mutable)
    on('NSMutableString','appendString:',1,append)
    on('NSMutableString','appendFormat:',2,append_character)
    characters=set('GyMdhHmsSEDFwWakKzZ')
    on('NSCharacterSet','characterSetWithCharactersInString:',1,
       lambda _,source:charset if set(text(source))==characters else 0,'+')
    on('NSCharacterSet','characterIsMember:',1,lambda _,character:chr(character) in characters)
    on('*','release',0,lambda _:0)
    m.functions['_malloc']=(1,m.reserve);m.functions['_free']=(1,lambda *_:0)
    parse='-[NSDatePickerCell(NSTextFieldWithStepperDatePickerInternal) _addSubfieldsForICUDateFormatString:]'
    for pattern,flags,expected in (
        ('M/d/yy',0xc0,[(6,'M'),(100,'/'),(7,'yyyy')]),
        ('yyyy/MM/dd',0xc0,[(7,'yyyy'),(100,'/'),(6,'MM')]),
        ('G y年M月d日',0x1e0,[(7,'yyyy'),(100,'年'),(6,'M'),(100,'月'),(5,'d'),(100,'日')]),
        ('h:mm:ss a z',0x1e,[(2,'h'),(100,':'),(1,'mm'),(100,':'),(0,'ss'),(100,' '),(3,'a')]),
        ('h:mm a',0xc,[(2,'h'),(100,':'),(1,'mm'),(100,' '),(3,'a')]),
        ('h:mm:ss a',0x10,[]),
        ("d 'de' MMMM 'de' y",0xc0,[(6,'MMMM'),(100,' de '),(7,'yyyy')]),
        ('y年M月d日',0xc0,[(7,'yyyy'),(100,'年'),(6,'M')]),
        ('d.MM.yy',0xc0,[(6,'MM'),(100,'.'),(7,'yyyy')]),
    ):
        entries.clear();m.write(cell+0x34,'H',flags)
        m.call(parse,cell,0,m.string(pattern))
        assert [entry[1:] for entry in entries]==expected,(pattern,flags,entries)
    m.register(parse,'-[NSDatePickerCell datePickerElements]')
    style=[0,0];requested=[]
    def date_style(_,value):style[0]=value
    def time_style(_,value):style[1]=value
    def date_format(_):
        requested.append(tuple(style))
        return m.string({(1,0):'M/d/yy',(0,1):'h:mm a',(0,2):'h:mm:ss a'}[tuple(style)])
    on('NSDatePickerCell','_dateFormatter',0,lambda _:formatter)
    on('NSDateFormatter','setDateStyle:',1,date_style)
    on('NSDateFormatter','setTimeStyle:',1,time_style)
    on('NSDateFormatter','dateFormat',0,date_format)
    create='-[NSDatePickerCell(NSTextFieldWithStepperDatePickerInternal) _createSubfields]'
    for flags,expected in ((0xee,[(1,0),(0,2)]),(0xec,[(1,0),(0,1)]),
                            (0xc0,[(1,0)]),(0x10,[]),(0x100,[]),(0x1fe,[(1,0),(0,2)])):
        requested.clear();m.write(cell+0x34,'H',flags)
        m.call(create,cell,0)
        assert requested==expected,(flags,requested)
        if flags==0xee:
            assert [entry[1:] for entry in entries]==[
                (6,'M'),(100,'/'),(5,'d'),(100,'/'),(7,'yyyy'),(100,' '),
                (2,'h'),(100,':'),(1,'mm'),(100,':'),(0,'ss'),(100,' '),(3,'a')]
    print('Original text uses separate short-date and short/medium-time patterns joined by a plain space; year is four digits, era and time-zone fields are omitted even when those element bits are set')


def verify(reference=None):
    reference = reference or reference_root()
    evidence = reference / '.aqua-tab-input'
    os.environ.setdefault('LIBUNICORN_PATH', str(evidence / 'scroller-trace'))
    sys.path[:0] = [str(evidence / path) for path in
                   ('pane-caption-proof', 'brushed-metal/unfocused-shadow/packages')]
    from machine import Machine, f32, word
    from trace import c_string, dvd_inputs

    m = Machine(dvd_inputs('AppKit', 'Foundation'))
    assert sha256(m.app.data).hexdigest() == APPKIT
    registry = m.app.symbols['_builtInIcons']
    graphics = {}
    for pointer, x, y, w, h, surface, _, _ in struct.iter_unpack(
            '<I4HBBH', m.app.bytes_at(registry, 0x183 * 16)):
        if pointer:
            name = c_string(m.app, pointer)
            if name.startswith('NSDatePicker'):
                graphics[name] = (w, h, surface)
    assert len(graphics) == 8
    assert graphics['NSDatePickerClockFace'] == (122, 123, 7)
    assert graphics['NSDatePickerClockCenter'] == (8, 8, 7)
    assert all(size == (12, 12, 7) for name, size in graphics.items() if 'Calendar' in name)
    cell = m.obj('NSDatePickerCell')
    view = m.obj('NSDatePicker')
    stepper = m.obj('NSStepperCell')
    buttons = [m.obj('NSButtonCell') for _ in range(3)]
    app, event = m.obj('NSApplication'), m.obj('NSEvent')
    empty = m.reserve(16)
    for symbol in ('_NSZeroRect', '_NSZeroSize'):
        m.global_pointer(symbol, empty)
    application_slot = m.reserve(4)
    m.write(application_slot, 'I', app)
    m.global_pointer('_NSApp', application_slot)

    def on(owner, selector, argc, callback, sign='-'):
        m.handlers[sign, owner, selector] = (argc, callback)

    def original(owner, selector):
        matches = [name for name in m.app.symbols if name.startswith(f'-[{owner}')
                   and name.endswith(f' {selector}]') and
                   name.split(' ', 1)[0].split('(', 1)[0].rstrip(']') == f'-[{owner}']
        assert len(matches) == 1, (owner, selector, matches)
        return matches[0]

    def register(owner, *selectors):
        m.register(*[original(owner, selector) for selector in selectors])

    def call(owner, selector, receiver, *args):
        return m.call(original(owner, selector), receiver, 0, *args)

    def cc(selector, *args):
        return call('NSDatePickerCell', selector, cell, *args)

    def cell_size():
        return tuple(map(f32, cc('cellSize')))

    def assign(value, owner, offset):
        m.write(owner + offset, 'I', value)
        return value

    m.functions['_objc_assign_ivar'] = (3, assign)
    on('*', 'retain', 0, lambda obj: obj)
    on('*', 'autorelease', 0, lambda obj: obj)
    on('*', 'release', 0, lambda _: 0)
    on('NSObject', 'initTextCell:', 1, lambda obj, _: obj)
    on('NSFont', 'systemFontSizeForControlSize:', 1, lambda _, size: (13., 11., 9.)[size], '+')
    font, background, text_color = (m.obj(name) for name in ('NSFont', 'NSColor', 'NSColor'))
    on('NSFont', 'systemFontOfSize:', 1, lambda *_: font, '+')
    on('NSColor', 'controlBackgroundColor', 0, lambda _: background, '+')
    on('NSColor', 'controlTextColor', 0, lambda _: text_color, '+')
    initial_date = m.obj('NSDate')
    on('NSDate', 'dateWithTimeIntervalSinceReferenceDate:', 2,
       lambda _, lo, hi: initial_date if (lo, hi) == (0, 0) else 0, '+')
    initialization = []
    on('NSDatePickerCell', 'controlSize', 0, lambda _: 0)
    for selector, expected in (('setFont:', font), ('setBackgroundColor:', background),
                               ('setTextColor:', text_color), ('setDateValue:', initial_date)):
        def capture(_, value, selector=selector, expected=expected):
            assert value == expected, (selector, value, expected)
            initialization.append(selector)
            return 0
        on('NSDatePickerCell', selector, 1, capture)
    on('NSDatePickerCell', '_createSubfields', 0, lambda _: initialization.append('subfields'))
    on('NSDatePickerCell', '_registerInstance', 0, lambda _: initialization.append('registered'))
    assert cc('initTextCell:', m.string(''))[0] == cell
    assert initialization == ['setFont:', 'setBackgroundColor:', 'setTextColor:',
                              'setDateValue:', 'subfields', 'registered'], initialization
    assert cc('datePickerStyle')[0] == 0 and cc('datePickerMode')[0] == 0
    assert cc('datePickerElements')[0] == 0xee
    assert cc('drawsBackground')[0] == 0
    print('Original constructor: reference-date epoch, regular system font, date + seconds, text and stepper, single date, no background fill')

    updates = []
    on('NSDatePickerCell', 'controlView', 0, lambda _: view)
    on('NSDatePicker', 'updateCell:', 1, lambda owner, sender: updates.append((owner, sender)))
    on('NSDatePickerCell', '_clockAndCalendarTakeDisplayedMonthFromDateValue', 0,
       lambda _: updates.append('home'))
    register('NSDatePickerCell', 'datePickerStyle', 'datePickerElements',
             '_fixUpDatePickerElementFlags')
    # Text-only style 2 is absent from the original SDK and rejected by this
    # actual setter. Graphical year/month is normalized to year/month/day.
    for current, requested in product((0, 1), (0, 1, 2, 9)):
        m.write(cell + 0x36, 'H', current)
        m.write(cell + 0x34, 'H', 0xc0)
        cc('setDatePickerStyle:', requested)
        style = cc('datePickerStyle')[0]
        assert style == (requested if requested < 2 else current), (current, requested, style)
        if current != style and style == 1:
            assert cc('datePickerElements')[0] == 0xe0
    for style, flags in product((0, 1), (0, 0xc, 0xe, 0x10, 0xc0, 0xe0, 0x1fe, 0x400)):
        m.write(cell + 0x36, 'H', style)
        m.write(cell + 0x34, 'H', 0xffff)
        m.functions['_NSLog'] = (1, lambda *_: 0)
        cc('setDatePickerElements:', flags)
        expected = flags & 0x1ff
        if style == 1 and expected & 0xe0:
            expected |= 0xe0
        assert cc('datePickerElements')[0] == expected
    for requested in (1, 2, 0, 9):
        before = cc('datePickerMode')[0]
        cc('setDatePickerMode:', requested)
        assert cc('datePickerMode')[0] == (requested if requested < 2 else before)
    print('Original setters: two style values, 9-bit element mask, graphical month normalization, two mode values')

    # Explicit calendars own their first weekday. Only the default calendar
    # is constructed from the selected locale.
    source_calendar=m.obj('NSCalendar');locale=m.obj('NSLocale');identifier=m.string('gregorian')
    explicit=True;weekday=1;assigned=[]
    on('NSDatePickerCell','locale',0,lambda _:locale)
    on('NSDatePickerCell','calendar',0,lambda _:source_calendar if explicit else 0)
    on('NSLocale','objectForKey:',1,lambda *_:identifier)
    on('NSCalendar','alloc',0,lambda _:source_calendar,'+')
    on('NSCalendar','initWithCalendarIdentifier:',1,lambda obj,_:obj)
    on('NSCalendar','setLocale:',1,lambda obj,language:assigned.append(language))
    on('NSCalendar','firstWeekday',0,lambda _:weekday)
    key=m.reserve(4);m.write(key,'I',m.string('NSLocaleCalendar'))
    m.global_pointer('_NSLocaleCalendar',key)
    for explicit,weekday in product((False,True),(1,2,7)):
        assigned.clear()
        assert cc('_calendarFirstWeekday')[0]==weekday-1
        assert assigned==([] if explicit else [locale])
    print('Original graphical calendar uses the explicitly supplied first weekday or the locale default')


    # Size calculations run the original methods. For the textual control the
    # synthetic subfield boxes stand in for ATS-measured text; they are not
    # claims about the size of a particular localized date string.
    register('NSDatePickerCell', '_clockAndCalendarCellSize', '_textFieldWithStepperCellSize',
             '_desiredTextAreaSize', '_getTextAreaFrame:stepperCellFrame:forDatePickerCellFrame:')
    subfields = m.obj('NSArray')
    first, last = m.obj('_NSDatePickerCellSubfield'), m.obj('_NSDatePickerCellSubfield')
    on('NSArray', 'count', 0, lambda _: 2)
    on('NSArray', 'objectAtIndex:', 1, lambda _, index: (first, last)[index])
    on('NSArray', 'lastObject', 0, lambda _: last)
    on('_NSDatePickerCellSubfield', 'frame', 0,
       lambda obj: (2., 0., 18., 15.) if obj == first else (66., 0., 28., 15.))
    m.write(cell + 0x5c, 'I', subfields)
    on('NSDatePickerCell', '_stepperCell', 0, lambda _: stepper)
    on('NSStepperCell', 'cellSize', 0, lambda _: (19., 27.))
    m.write(cell + 0x36, 'H', 0)
    assert tuple(map(f32, cc('_desiredTextAreaSize'))) == (97., 20.)
    assert cell_size() == (116., 27.)
    text_rect, step_rect = m.reserve(16), m.reserve(16)
    for x, y, width, height in ((0., 0., 116., 27.), (3., 8., 154., 40.), (10., 0., 45., 18.)):
        cc('_getTextAreaFrame:stepperCellFrame:forDatePickerCellFrame:', text_rect, step_rect,
           *map(word, (x, y, width, height)))
        assert m.read(text_rect, '4f') == (x, y, width - 19., 20.)
        assert m.read(step_rect, '4f') == (x + width - 19., y - 3., 19., 27.)
    m.write(cell + 0x5c, 'I', 0)
    print('Original text area: measured subfield extent plus five points, intrinsic trailing stepper at y - 3')

    # The actual graphics geometry is independent of the supplied allocation.
    for selector, button in zip(('_clockAndCalendarRetreatMonthButtonCell',
                                 '_clockAndCalendarAdvanceMonthButtonCell',
                                 '_clockAndCalendarReturnToHomeMonthButtonCell'), buttons):
        on('NSDatePickerCell', selector, 0, lambda _, button=button: button)
    on('NSButtonCell', 'cellSize', 0, lambda _: (12., 12.))
    outputs = [m.reserve(16) for _ in range(5)]
    m.write(cell + 0x36, 'H', 1)
    for flags, expected_size in ((0, (0., 0.)), (0x10, (0., 0.)), (0xc, (122., 123.)),
                                 (0xe0, (138.5, 148.)), (0xee, (276.5, 148.))):
        m.write(cell + 0x34, 'H', flags)
        assert cell_size() == expected_size, (flags, cell_size())
        for x, y, width, height in ((0., 0., 277., 148.), (7., 9., 320., 180.)):
            cc('_clockAndCalendarGetClockFrame:calendarFrame:retreatMonthButtonCellFrame:advanceMonthButtonCellFrame:returnToHomeMonthButtonCellFrame:forDatePickerCellFrame:',
               *outputs, *map(word, (x, y, width, height)))
            clock, calendar, back, forward, home = [m.read(address, '4f') for address in outputs]
            if flags & 0xe0:
                assert calendar == (x, y, 138.5, 148.)
                assert (back, home, forward) == ((x+3, y+131, 12., 12.),
                                                 (x+16, y+131, 12., 12.),
                                                 (x+29, y+131, 12., 12.))
            else:
                assert calendar == back == forward == home == (0., 0., 0., 0.)
            if flags & 0xe:
                assert clock == ((x+154.5, y+12.5, 122., 123.) if flags & 0xe0
                                 else (x, y, 122., 123.))
            else:
                assert clock == (0., 0., 0., 0.)
    print('Original graphical geometry: 138.5×148 calendar, 122×123 clock, 276.5×148 combined, lower-left anchored')

    # Month navigation adjusts the displayed year/month only. The home
    # button goes back to the date value's month without dispatching an action.
    on('NSApplication', 'currentEvent', 0, lambda _: event)
    modifiers = 0
    on('NSEvent', 'modifierFlags', 0, lambda _: modifiers)
    for direction, month, options in product((-1, 1), (1, 5, 12), (0, 0x80000, 0x100000, 0x180000)):
        modifiers = options
        m.write(cell + 0x36, 'H', (month << 7) | 1)
        m.write(cell + 0x54, 'i', 2006)
        updates.clear()
        cc('_clockAndCalendarRetreatMonth:' if direction < 0 else '_clockAndCalendarAdvanceMonth:', 0)
        year, displayed = 2006, month
        if options == 0:
            year, displayed = divmod(2006 * 12 + month - 1 + direction, 12)
            displayed += 1
        elif options == 0x80000:
            year += direction
        elif options == 0x100000:
            year += direction * 10
        assert m.read(cell + 0x54, 'i')[0] == year
        actual = (m.read(cell + 0x36, 'H')[0] >> 7) & 15
        assert actual == displayed, (direction, month, options, actual, displayed)
        assert updates == ([] if options == 0x180000 else [(view, cell)])
    updates.clear()
    cc('_clockAndCalendarReturnToHomeMonth:', 0)
    assert updates == ['home', (view, cell)]
    print('24 original navigation branches: previous/next, Option year, Command decade, both modifiers no action; home resets display only')

    # The NSDatePicker view uses its cell's enabled state and style to
    # determine keyboard eligibility. Graphical keyboard handling returns NO.
    enabled, current_style = True, 0
    on('NSDatePicker', 'isEnabled', 0, lambda _: enabled)
    on('NSDatePicker', 'datePickerStyle', 0, lambda _: current_style)
    for enabled, current_style in product((True, False), (0, 1)):
        assert call('NSDatePicker', 'acceptsFirstResponder', view)[0] == int(enabled and current_style == 0)
    assert cc('_clockAndCalendarKeyDown:inRect:ofView:', event, *map(word, (0., 0., 138.5, 148.)), view)[0] == 0

    operations = []
    for selector in ('_finishPendingEdit', '_incrementSelectedSubfield', '_decrementSelectedSubfield',
                     '_selectNextSubfield', '_selectPreviousSubfield', '_deleteDigit'):
        on('NSDatePickerCell', selector, 0, lambda _, selector=selector: operations.append(selector))
    for selector in ('_insertDigit:', '_setPM:'):
        on('NSDatePickerCell', selector, 1, lambda _, value, selector=selector: operations.append((selector, value)))
    string = 0
    on('NSEvent', 'characters', 0, lambda _: string)
    on('NSString', 'length', 0, lambda owner: len(m.string_value(owner)))
    on('NSString', 'characterAtIndex:', 1, lambda owner, index: ord(m.string_value(owner)[index]))
    m.write(cell + 0x5c, 'I', subfields)
    finish = '_finishPendingEdit'
    for character, expected, handled in (
        ('\uf700', [finish, '_incrementSelectedSubfield'], True),
        ('\uf701', [finish, '_decrementSelectedSubfield'], True),
        ('\uf702', [finish, '_selectPreviousSubfield'], True),
        ('\uf703', [finish, '_selectNextSubfield'], True),
        ('5', [('_insertDigit:', 5)], True),
        ('a', [finish, ('_setPM:', 0)], True),
        ('P', [finish, ('_setPM:', 1)], True),
        ('/', [finish, '_selectNextSubfield'], True),
        (':', [finish, '_selectNextSubfield'], True),
        ('\r', [finish], True),
        ('\t', [finish, '_selectNextSubfield'], True),
        ('\x7f', ['_deleteDigit'], True),
        ('q', [], False), ('\x1b', [], False),
    ):
        operations.clear()
        string = m.string(character)
        m.write(cell + 0x50, 'i', 0)
        outcome = cc('_textFieldWithStepperKeyDown:inRect:ofView:', event,
                     *map(word, (0., 0., 116., 27.)), view)[0]
        assert operations == expected and bool(outcome) == handled, (repr(character), operations, outcome)
    # At an outer component boundary Tab is offered to the responder chain.
    for character, index in (('\t', 1), ('\x19', 0)):
        operations.clear()
        string = m.string(character)
        m.write(cell + 0x50, 'i', index)
        assert cc('_textFieldWithStepperKeyDown:inRect:ofView:', event,
                  *map(word, (0., 0., 116., 27.)), view)[0] == 0
        assert operations == [finish]
    print('Original textual key paths: arrows, numeric input, meridiem, separators, Tab/Backtab, Return, deletion, and unhandled Escape; graphical focus/key handling is absent')

    # Actual clipping order and typed NSDate accessibility, with the native
    # date model supplied as a simple ordered set of opaque NSDate objects.
    dates = {m.obj('NSDate'): n for n in (1., 5., 10., 15., 20.)}
    minimum, proposed, adjusted, maximum, after = dates
    on('NSDate', 'compare:', 1, lambda owner, other: int(dates[owner] > dates[other]) - int(dates[owner] < dates[other]))
    m.write(cell + 0x2c, 'I', proposed)
    m.write(cell + 0x30, 'I', maximum)
    m.write(cell + 0x38, 'I', 0)
    for value, expected in ((minimum, proposed), (proposed, proposed), (adjusted, adjusted), (after, maximum)):
        assert cc('_constrainDateValue:', value)[0] == expected
    delegate = m.obj('Delegate')
    m.write(cell + 0x38, 'I', delegate)
    on('Delegate', 'respondsToSelector:', 1,
       lambda _, selector: m.cstring(selector) == 'datePickerCell:validateProposedDateValue:timeInterval:')
    received = []
    def validate(_, target, date_pointer, time_pointer):
        assert target == cell
        received.append((m.u32(date_pointer), m.read(time_pointer, 'd')[0]))
        m.write(date_pointer, 'I', adjusted)
        return 0
    on('Delegate', 'datePickerCell:validateProposedDateValue:timeInterval:', 3, validate)
    assert cc('_constrainDateValue:', minimum)[0] == adjusted and received == [(proposed, 0.)]
    m.write(cell + 0x38, 'I', 0)
    on('NSDatePickerCell', 'dateValue', 0, lambda _: adjusted)
    register('NSDatePickerCell', 'minDate', 'maxDate')
    enabled = True
    on('NSDatePickerCell', 'isEnabled', 0, lambda _: enabled)
    assert cc('accessibilityValueAttribute')[0] == adjusted
    assert cc('accessibilityMinValueAttribute')[0] == proposed
    assert cc('accessibilityMaxValueAttribute')[0] == maximum
    for enabled in (True, False):
        assert cc('accessibilityIsValueAttributeSettable')[0] == int(enabled)
        for name in ('MinValue', 'MaxValue', 'DateTimeComponents'):
            assert cc('accessibilityIs' + name + 'AttributeSettable')[0] == 0
    integer = m.obj('NSNumber')
    components = []
    on('NSNumber', 'numberWithInt:', 1, lambda _, value: components.append(value) or integer, '+')
    m.write(cell + 0x34, 'H', 0xee)
    assert cc('accessibilityDateTimeComponentsAttribute')[0] == integer and components == [0xee]
    # A valid native accessibility write dispatches its action even for
    # the same NSDate; an incompatible type takes the illegal-argument path.
    ax_calls = []
    on('NSDate', 'self', 0, lambda obj: obj, '+')
    on('NSDate', 'isKindOfClass:', 1, lambda obj, cls: m.class_names.get(cls) == 'NSDate')
    on('NSString', 'isKindOfClass:', 1, lambda *_: False)
    on('NSDatePickerCell', 'setDateValue:', 1, lambda _, date: ax_calls.append(('value', date)))
    on('NSDatePickerCell', '_sendActionFrom:', 1, lambda _, sender: ax_calls.append(('action', sender)))
    cc('accessibilitySetValueAttribute:', adjusted)
    assert ax_calls == [('value', adjusted), ('action', view)]
    invalid = m.string('Invalid value')
    attribute = m.string('AXValue')
    slot = m.reserve(4);m.write(slot, 'I', attribute)
    m.global_pointer('_NSAccessibilityValueAttribute', slot)
    def illegal(_cpu, _address, _size, _context):
        assert m.args(3) == (cell, attribute, invalid)
        ax_calls.append('illegal type')
        m.ret()
    hook = m.hook('_NSAccessibilityRaiseSetAttributeToIllegalTypeException', illegal)
    cc('accessibilitySetValueAttribute:', invalid)
    m.cpu.hook_del(hook)
    assert ax_calls[-1] == 'illegal type'
    print('Original range constraints apply before delegate validation; AX value is NSDate, bounds and date/time components are read-only attributes')

    # Replay the original clock draw path right down to its drawing-service
    # boundary. No original bitmap is returned to this caller or exported.
    clock_date = m.obj('NSCalendarDate')
    dictionary = m.obj('NSMutableDictionary')
    ampm = m.string('AM')
    hour, minute, second = 10, 21, 34
    on('NSCalendarDate', 'alloc', 0, lambda _: clock_date, '+')
    on('NSDate', 'timeIntervalSinceReferenceDate', 0, lambda _: 0.)
    on('NSCalendarDate', 'initWithTimeIntervalSinceReferenceDate:', 2, lambda obj, *_: obj)
    def unexpected_clock_timezone(*_):
        raise AssertionError('Original analog clock overrides the system civil time zone')
    on('NSCalendarDate', 'setTimeZone:', 1, unexpected_clock_timezone)
    on('NSCalendarDate', 'hourOfDay', 0, lambda _: hour)
    on('NSCalendarDate', 'minuteOfHour', 0, lambda _: minute)
    on('NSCalendarDate', 'secondOfMinute', 0, lambda _: second)
    on('NSDatePickerCell', '_stringForDatePickerElement:usingDateFormat:', 2,
       lambda *_: ampm)
    on('NSMutableDictionary', 'dictionaryWithCapacity:', 1, lambda *_: dictionary, '+')
    on('NSMutableDictionary', 'setObject:forKey:', 2, lambda *_: 0)
    on('NSDictionary', 'dictionaryWithObjectsAndKeys:', 3, lambda *_: dictionary, '+')
    on('NSString', 'sizeWithAttributes:', 1, lambda *_: (19., 16.))
    on('NSFont', 'systemFontOfSize:', 1, lambda *_: font, '+')
    for name in ('_NSFontAttributeName', '_NSForegroundColorAttributeName'):
        address = m.reserve(4)
        m.write(address, 'I', m.string(name))
        m.global_pointer(name, address)
    events, names = [], {}
    def find_image(_, name):
        name = m.string_value(name)
        image = m.obj('NSImage')
        assert name in graphics
        names[image] = name
        return image
    on('NSImage', 'imageNamed:', 1, find_image, '+')
    def draw_image(image, x, y, sx, sy, w, h, operation, fraction):
        events.append(('image', names[image], *map(f32, (x, y, sx, sy, w, h)), operation, f32(fraction)))
    on('NSImage', 'drawAtPoint:fromRect:operation:fraction:', 8, draw_image)
    on('NSString', 'drawAtPoint:withAttributes:', 3,
       lambda obj, x, y, _: events.append(('label', m.string_value(obj), f32(x), f32(y))))
    colors = {}
    def color(_, *channels):
        obj = m.obj('NSColor')
        colors[obj] = tuple(map(f32, channels))
        return obj
    on('NSColor', 'lightGrayColor', 0, lambda obj: color(obj, word(2./3), word(1.)), '+')
    on('NSColor', 'colorWithCalibratedRed:green:blue:alpha:', 4, color, '+')
    on('NSColor', 'colorWithCalibratedWhite:alpha:', 2, color, '+')
    on('NSColor', 'set', 0, lambda obj: events.append(('color', colors[obj])))
    paths = {}
    def path(kind=()):
        obj=m.obj('NSBezierPath')
        paths[obj]=list(kind)
        return obj
    def oval(_, x, y, w, h):
        events.append(('oval', *map(f32, (x, y, w, h))))
        return path(('oval',))
    on('NSBezierPath', 'bezierPathWithOvalInRect:', 4, oval, '+')
    on('NSBezierPath', 'new', 0, lambda _: path(), '+')
    on('NSAffineTransform', 'transform', 0, lambda _: m.obj('NSAffineTransform'), '+')
    for selector, argc in (('moveToPoint:', 2), ('lineToPoint:', 2), ('setLineWidth:', 1),
                           ('fill', 0), ('stroke', 0)):
        def record_path(obj, *values, selector=selector):
            events.append((selector, *map(f32, values)))
            paths[obj].append(selector)
            return 0
        on('NSBezierPath', selector, argc, record_path)
    on('NSBezierPath', 'transformUsingAffineTransform:', 1, lambda *_: 0)
    on('NSAffineTransform', 'rotateByDegrees:', 1, lambda _, value: events.append(('rotate', f32(value))))
    on('NSAffineTransform', 'translateXBy:yBy:', 2, lambda _, x, y: events.append(('translate', f32(x), f32(y))))
    on('NSAffineTransform', 'appendTransform:', 1, lambda *_: 0)
    m.write(cell + 0x36, 'H', 1)
    for hour, minute, second in ((0, 0, 0), (10, 21, 34), (23, 59, 59)):
        events.clear()
        paths.clear()
        cc('_drawAnalogClockWithFrame:inView:', *map(word, (3., 8., 122., 123.)), view)
        images = [row for row in events if row[0] == 'image']
        assert images[0] == ('image', 'NSDatePickerClockFace', 3., 8., 0., 0., 122., 123., 2, 1.)
        assert images[-1] == ('image', 'NSDatePickerClockCenter', 60., 65.5, 0., 0., 8., 8., 2, 1.), events
        rotations = [row[1] for row in events if row[0] == 'rotate']
        angles = [(hour % 12) * 30 + minute / 2, minute * 6 + second / 10, second * 6]
        assert len(rotations) == 3 and all(abs(actual + expected) < 0.0001
                                          for actual, expected in zip(rotations, angles)), (rotations, angles)
        assert len([r for r in events if r[0] == 'oval']) == 2
        assert len([r for r in events if r[0] == 'stroke']) == 6
        line=['moveToPoint:','lineToPoint:','setLineWidth:','stroke']
        assert list(paths.values())==[['oval','fill'],line,['oval','fill'],line,
                                      line+['stroke'],line+['stroke']]
        assert [row[1] for row in events if row[0] == 'setLineWidth:'] == [3., 2., 1., 3.]
        assert [row for row in events if row[0]=='label']==[('label','AM',54.5,44.)]
        assert [row[1:] for row in events if row[0]=='translate']==[(64.,69.5),(64.,69.5),(64.,68.),(0.,1.5)]
        assert [row[1:] for row in events if row[0]=='oval']==[(-2.5,-2.5,5.,5.),(-1.5,-1.5,3.,3.)]
        points = [row[1:] for row in events if row[0] == 'lineToPoint:']
        assert points == [(0., 28.65151596069336), (0., 48.30303192138672),
                          (0., 50.30303192138672), (0., -10.5)]
        assert [row[1:] for row in events if row[0]=='moveToPoint:']==[(0.,-5.5)]*4
        paint_colors=[row[1] for row in events if row[0]=='color']
        expected_colors=[(.29,.392,.604,1.),(.29,.392,.604,1.),(.5,.5),(1.,.686,.133,1.)]
        assert len(paint_colors)==len(expected_colors)
        assert all(len(actual)==len(expected) and all(abs(a-b)<1e-6 for a,b in zip(actual,expected))
                   for actual,expected in zip(paint_colors,expected_colors)),paint_colors
    print('Original clock supplies its face and center plus independent rotated hour, minute and second paths, with actual smooth minute and hour angles')

    # Exercise the actual field stepping methods, including original wrap
    # boundaries. Foundation supplies the date components and receives the
    # original six-component adjustments. Element 4 (time zone) is static.
    base_date, result_date = m.obj('NSDate'), m.obj('NSDate')
    on('NSDatePickerCell', 'dateValue', 0, lambda _: base_date)
    adjustments = []
    signed = lambda value: value if value < 0x80000000 else value-0x100000000
    on('_NSDatePickerCellSubfield', 'element', 0, lambda _: element)
    on('NSCalendarDate', 'dateByAddingYears:months:days:hours:minutes:seconds:', 6,
       lambda _, *delta: adjustments.append(tuple(map(signed, delta))) or result_date)
    on('NSDatePickerCell', '_constrainAndSetDateValue:sendActionIfChanged:beepIfNoChange:returnCalendarToHomeMonth:',
       4, lambda _, value, action, beep, home: adjustments.append((value,action,beep,home)))
    m.write(cell+0x50, 'i', 0)
    m.write(cell+0x5c, 'I', subfields)
    component_names=('yearOfCommonEra','monthOfYear','dayOfMonth','hourOfDay','minuteOfHour','secondOfMinute')
    for edge,values in (('high',(2006,12,31,23,59,59)),('low',(2006,1,1,0,0,0)),
                         ('leap',(2004,2,29,10,12,13))):
        for name,value in zip(component_names,values):
            on('NSCalendarDate',name,0,lambda _,value=value:value)
        for element in range(8):
            for direction,method in ((1,'_incrementSelectedSubfield'),(-1,'_decrementSelectedSubfield')):
                adjustments.clear();cc(method)
                if element==4:
                    assert not adjustments;continue
                delta=[0]*6
                if element==3:delta[3]=12 if values[3]<12 else -12
                else:
                    index={0:5,1:4,2:3,5:2,6:1,7:0}[element]
                    span={0:60,1:60,2:24,5:29 if edge=='leap' else 31,6:12,7:0}[element]
                    minimum=1 if element in (5,6,7) else 0
                    current=values[index]
                    delta[index]=(minimum+(current-minimum+direction)%span-current) if span else direction
                assert adjustments==[tuple(delta),(result_date,1,1,1)],(edge,element,direction,adjustments,delta)
    print('Original text stepping: 48 whole-component increment/decrement branches, including wrap, leap day, meridiem and static time zone')
    verify_text_subfield_contract(Machine, dvd_inputs)
    verify_date_time_application(evidence / 'stock-date-picker', Machine)
    verify_native_observations(evidence / 'stock-date-picker')
    return True


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reference', type=Path)
    arguments = parser.parse_args()
    if not verify(arguments.reference):
        sys.exit(1)
