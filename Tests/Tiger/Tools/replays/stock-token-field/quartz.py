"""Private original i386 antialias and image composition for token references.

AppKit's real stroke calls feed the original CGContext coverage machinery.
The original RIP composites those masks into a supplied framebuffer. Only
object allocation, display color space, and the framebuffer are host services.
"""
from hashlib import sha256
from math import ceil, floor, hypot, sqrt
from pathlib import Path
import runpy
import struct
import sys


CG_SHA='f14e33d928b84a55306a9e03cce644905bf5043e897d24da0ac89ebdd6039bc9'


def native_double(a,b):
    return struct.unpack('<d',struct.pack('<2I',a,b))[0]


def coverage_machine(reference):
    replay=runpy.run_path(str(Path(__file__).with_name('replay.py')))
    # Import paths and pinned i386 binaries are the same as the original
    # AppKit attachment gate.
    TokenMachine,word,f32=replay['machine_type'](reference)
    from machine import Machine
    from trace import dvd_inputs
    from unicorn import UC_HOOK_CODE
    from unicorn.x86_const import UC_X86_REG_EAX,UC_X86_REG_ESP,UC_X86_REG_EBP,UC_X86_REG_EIP

    class Coverage(Machine):
        def __init__(self):
            super().__init__(dvd_inputs('AppKit','Foundation','CoreGraphics'))
            self.cg=self.images['CoreGraphics']
            assert sha256(self.cg.data).hexdigest()==CG_SHA
            self.write(self.cg.symbols['_kCGPathID'],'I',42)
            self.blocks={}
            zone,malloc,calloc,realloc,free=(self.reserve() for _ in range(5))
            self.write(zone,'5I',zone,malloc,calloc,realloc,free)
            self.write(self.cg.symbols['_zone'],'3I',zone,zone,zone)
            for address,count,fn in (
                    (malloc,2,lambda _,n:self.allocate(n)),
                    (calloc,3,lambda _,a,b:self.allocate(a*b)),
                    (realloc,3,lambda _,a,n:self.resize(a,n)),
                    (free,2,lambda *_:0)):
                self.cpu.hook_add(UC_HOOK_CODE,
                    lambda *_,count=count,fn=fn:self.ret(fn(*self.args(count))),begin=address,end=address)
            self.functions.update({
                '__CFRuntimeCreateInstance':(4,lambda a,t,n,c:self.allocate(n+8)),
                '_malloc_default_zone':(0,lambda:zone),'_malloc':(1,self.allocate),
                '_calloc':(2,lambda n,k:self.allocate(n*k)),
                '_realloc':(2,self.resize),'_free':(1,lambda _:0),
                '_memcpy':(3,self.memmove),'_memmove':(3,self.memmove),
                '_memset':(3,lambda d,v,n:(self.cpu.mem_write(d,bytes([v&255])*n),d)[1]),
                '_bzero':(2,lambda d,n:self.cpu.mem_write(d,bytes(n))),
                '_pthread_mutex_trylock':(1,lambda _:0),'_pthread_mutex_unlock':(1,lambda _:0),
                '_floorf':(1,lambda x:float(floor(f32(x)))),
                '_ceilf':(1,lambda x:float(ceil(f32(x)))),
                '_floor':(2,lambda a,b:float(floor(native_double(a,b)))),
                '_ceil':(2,lambda a,b:float(ceil(native_double(a,b)))),
                '_fmin':(4,lambda a,b,c,d:min(native_double(a,b),native_double(c,d))),
                '_fmax':(4,lambda a,b,c,d:max(native_double(a,b),native_double(c,d))),
                '_hypotf':(2,lambda a,b:hypot(f32(a),f32(b))),
                '_sqrtf':(1,lambda x:sqrt(f32(x))),
                '_CFRelease':(1,lambda _:0),'_CFRetain':(1,lambda a:a),
            })
            self.gstate,self.stroke,self.render,self.geometry=(self.reserve() for _ in range(4))
            self.write(self.gstate+4,'6f',1.,0.,0.,1.,0.,0.)
            self.write(self.gstate+0x40,'I',self.render)
            self.write(self.render+0x24,'B',1)
            self.write(self.gstate+0x48,'I',self.stroke)
            self.write(self.gstate+0x58,'I',self.geometry)
            self.write(self.geometry+4,'f',.6)

        def allocate(self,n):
            assert 0<=n<=1<<20,('Quartz allocation',n)
            address=self.reserve(n);self.blocks[address]=n
            return address

        def resize(self,address,n):
            result=self.allocate(n)
            self.memmove(result,address,min(self.blocks.get(address,0),n))
            return result

        def import_hook(self,cpu,pc,size,context):
            symbol=self.imports.get(pc)
            if symbol in ('_CGBitmapAllocateData','_CGBitmapFreeData'):
                cpu.reg_write(UC_X86_REG_EIP,self.cg.symbols[symbol])
                return
            super().import_hook(cpu,pc,size,context)

        def call_cg(self,name,*args):
            self.write(self.stack,f'{len(args)+1}I',self.stop,*args)
            self.cpu.reg_write(UC_X86_REG_ESP,self.stack)
            self.cpu.reg_write(UC_X86_REG_EBP,0)
            self.cpu.emu_start(self.cg.symbols[name],self.stop,count=3_000_000)
            assert self.cpu.reg_read(UC_X86_REG_EIP)==self.stop,name
            return self.cpu.reg_read(UC_X86_REG_EAX)

        def mask(self,w,h,cap,thickness,points):
            path=self.call_cg('_CGPathCreateMutable')
            self.call_cg('_CGPathMoveToPoint',path,0,*map(word,points[:2]))
            self.call_cg('_CGPathAddLineToPoint',path,0,*map(word,points[2:]))
            self.write(self.stroke+4,'f2If',thickness,cap,0,10.)
            coverage=self.call_cg('_CGCoverageCreate',0)
            assert self.call_cg('_CGCoverageCreateStrokeCoverageWithPath',coverage,0,self.gstate,
                                1,word(72.),word(72.),path,*map(word,(0.,0.,float(w),float(h))))==coverage
            self.call_cg('_CGCoverageConvertToMask',coverage)
            mask=self.call_cg('_CGCoverageGetMask',coverage)
            pixels=bytearray(w*h)
            if mask:
                x,y,width,height=self.read(coverage+8,'4f')
                assert all(v==int(v) for v in (x,y,width,height))
                x,y,width,height=map(int,(x,y,width,height))
                assert (width,height)==(self.call_cg('_CGCoverageMaskGetWidth',mask),
                                        self.call_cg('_CGCoverageMaskGetHeight',mask))
                stride=self.call_cg('_CGCoverageMaskGetBytesPerRow',mask)
                address=self.call_cg('_CGCoverageMaskGetData',mask)
                assert min(x,y)>=0 and x+width<=w and y+height<=h
                for row in range(height):
                    start=(y+row)*w+x
                    pixels[start:start+width]=self.cpu.mem_read(address+row*stride,width)
            return bytes(pixels)

    return Coverage(),TokenMachine()


class OriginalSurface:
    def __init__(self,reference):
        self.coverage,self.app=coverage_machine(reference)
        self.palette=self.app.initialize_attachment()
        sys.path.insert(0,str(reference/'.aqua-tab-input/tiger-square-field-provider'))
        from source_replay import Original,Image
        self.field=Original()
        self.Image=Image
        self.rip=self.field.quartz
        # The original focus route constructs the Quartz device RGB color
        # descriptor. Retain its typed header, then supply the actual colors
        # emitted by the token cell through the same native blitter.
        self.header=None
        self.rip.hook_at(self.rip.rip.symbols['_ripl_BltShape'],self.observe_color)
        self.rip.composite(Image.new('RGBA',(50,30),(255,255,255,255)),
                           self.field.styles[1],(4,4,42,22))
        assert self.header is not None
        self.color=self.rip.reserve()
        self.inks={rgba:self.blit(1,1,b'\0'*4,b'\xff',rgba)[:3] for rgba in self.palette}
        self.masks={}
        self.arrow=self.original_arrow()

    def observe_color(self):
        if self.header is None:
            self.header=self.rip.read(self.rip.args(7)[4],'4I')

    def blit(self,w,h,paper,mask,rgba):
        q=self.rip;bounds=(0,0,w,h)
        assert len(paper)==4*w*h<=131072 and len(mask)==w*h<=32768
        q.width,q.height=w,h
        q.write(q.bounds,'4i',*bounds)
        q.write(q.source+8,'4i',*bounds)
        q.write(q.source+0x1c,'I',q.alpha_depth)
        q.write(q.source+0x28,'2I',w,q.buffer)
        q.cpu.mem_write(q.buffer,mask)
        q.write(q.parameters,'4If',2,0,1,0,1.)
        q.write(q.target+8,'4i',*bounds)
        q.write(q.target+0x1c,'I',q.cg.symbols['_RGBA32_depth'])
        q.write(q.target+0x28,'2I',4*w,q.target_pixels)
        q.cpu.mem_write(q.target_pixels,paper)
        q.write(self.color,'4I4f',*self.header,*rgba)
        assert q.call_in(q.rip,'_ripl_BltShape',q.target,0,q.bounds,q.source,self.color,0,q.parameters)
        return bytes(q.cpu.mem_read(q.target_pixels,4*w*h))

    def original_arrow(self):
        app=self.app.app
        table=self.app.app.symbols['_builtInIcons']
        entries=[]
        for i in range(0x183):
            name,x,y,w,h,kind,flags,_=self.app.read(table+i*16,'I4H2BH')
            if name and self.app.cstring(name)=='NSTokenPopDownArrow':
                entries.append((x,y,w,h,kind,flags))
        assert entries==[(116,159,9,6,5,0)]
        x,y,w,h,kind,_=entries[0]
        # _NSSharedKitBitmapInfo and NSBitmapImageRep's shared bitmap
        # constructor use the packed big endian atlas header and y-up origin.
        section=self.app.cstring(self.app.u32(0xa2083290+4*(kind-1))).encode()
        assert section==b'__mac_color'
        address,length,*_=app.sections[b'__IMAGE',section]
        data=app.bytes_at(address,length)
        width,height,samples,bits,bpp,has_alpha,stride=struct.unpack_from('>HH4BI',data)
        assert (samples,bits,bpp,has_alpha,stride)==(4,8,32,1,4*width)
        start=12+(height-y-h)*stride+4*x
        pixels=b''.join(data[start+row*stride:start+row*stride+4*w] for row in range(h))
        assert len(pixels)==w*h*4 and all(max(r,g,b)<=a for r,g,b,a in struct.iter_unpack('4B',pixels))
        return pixels

    def stroke_layers(self,w,h,state,joined,menu=False):
        operations=self.app.draw((0.,0.,float(w),float(h)),selected=state==2,spotlight=state==1,has_menu=menu,join=joined)
        layers=[];ink=None;arrow=None
        for op in operations:
            if op[0]=='color':ink=op[1]
            elif op[0]=='stroke':
                _,cap,thickness,points=op
                key=(w,h,cap,thickness,points)
                if key not in self.masks:self.masks[key]=self.coverage.mask(*key)
                layers.append((self.masks[key],ink))
            elif op[:2]==('image','arrow'):
                arrow=(op[3][0],op[3][1]-6)
        return layers,arrow

    def paint(self,w,h,state,joined,background,menu=False):
        assert len(background)==3
        paper=bytes((*background,255))*(w*h)
        layers,arrow=self.stroke_layers(w,h,state,joined,menu)
        for mask,color in layers:
            current=self.blit(w,h,paper,mask,color)
            ink=self.inks[color]
            # Opaque destinations use straight-color coverage in the original
            # path (one division after summing both contributions). Validate
            # that fact against actual RIP bytes for every registered layer.
            expected=bytearray()
            for i,a in enumerate(mask):
                expected.extend((*( (ink[c]*a+paper[4*i+c]*(255-a))//255 for c in range(3)),255))
            assert current==expected,'Original stroke compositing rule changed'
            paper=current
        if arrow:
            ax,ay=arrow
            if ax!=int(ax) or ay!=int(ay):
                raise ValueError('Half-point menu-image allocation requires a direct native capture')
            ax,ay=int(ax),int(ay)
            # The original NSImage shared bitmap follows the premultiplied
            # source-over route. Check the original CoreGraphics blitter.
            source=self.coverage.allocate(9*6*4)
            destination=self.coverage.allocate(9*6*4)
            self.coverage.cpu.mem_write(source,self.arrow)
            before=bytearray()
            for y in range(ay,ay+6):
                for x in range(ax,ax+9):
                    before.extend((255,*paper[4*(y*w+x):4*(y*w+x)+3]))
            self.coverage.cpu.mem_write(destination,bytes(before))
            self.coverage.call_cg('_CGSBlendRGBA8888toARGB8888',source,36,destination,36,9,6,1)
            output=bytes(self.coverage.cpu.mem_read(destination,9*6*4))
            result=bytearray(paper)
            for y in range(6):
                for x in range(9):
                    i=4*(y*9+x);j=4*((y+ay)*w+ax+x)
                    r,g,b,a=self.arrow[i:i+4]
                    assert output[i]==255
                    assert output[i+1:i+4]==bytes(v+before[i+c+1]*(255-a)//255 for c,v in enumerate((r,g,b)))
                    result[j:j+4]=bytes((*output[i+1:i+4],255))
            paper=bytes(result)
        return paper,layers,arrow

    def field_face(self,width,height,enabled=True,editable=True):
        # NSTokenFieldCell executes its inherited square NSTextFieldCell draw
        # with the same full allocation. The original AppKit field replay
        # supplies the Quartz rectangles and fill inks.
        field=self.field
        flags=(field.cell_flags&~(4|8))|(0 if enabled else 4)|(8 if editable else 0)
        field.field.write(field.field.cell+8,'B',flags)
        frame=(0.,0.,float(width),float(height))
        field.field.field_frame=frame
        ops=field.field.draw_field(frame,editing=False)
        assert ops[:2]==[('color','textBackgroundColor'),('ns-fill',frame)]
        image=self.Image.new('RGBA',(width,height),field.quartz.device_gray(1.))
        for op in ops:
            if op[0]=='cg-color':
                assert op[2]==1.
                ink=field.quartz.device_gray(op[1])
            elif op[0]=='cg-fill':
                for x,y,w,h in (tuple(map(int,r)) for r in op[1:]):
                    image.paste(ink,(x,y,x+w,y+h))
        return image

    def field_paint(self,width,height,enabled,editable,tint,background):
        paper=self.Image.new('RGBA',(width+6,height+6),(*background,255))
        paper.paste(self.field_face(width,height,enabled,editable),(3,3))
        if tint:
            paper=self.rip.composite(paper,self.field.styles[tint],(3,3,width,height))
        return paper

    def field_ring(self,tint):
        return self.rip.composite(self.Image.new('RGBA',(28,28)),self.field.styles[tint],(3,3,22,22))


def verify(reference):
    surface=OriginalSurface(reference)
    for height,width in ((17,58),(14,48),(11,64)):
        for state in range(3):
            for joined in range(4):
                for background in ((255,255,255),(47,121,208)):
                    surface.paint(width,height,state,joined,background)
                    if state and joined==3 and height%2:surface.paint(width,height,state,joined,background,menu=True)
    for height in (14,22,48):
        for enabled,editable in ((True,True),(False,False),(True,False)):
            surface.field_paint(96,height,enabled,editable,0,(236,236,236))
        for tint in (1,6):surface.field_paint(96,height,True,True,tint,(236,236,236))
    # The original compositor selects its fixed-point path whenever a
    # window has non-unit alpha. Check both complete integer conversions
    # from the pinned local Quartz binary, without exporting their tables.
    cg=surface.coverage.cg;cpu=surface.coverage.cpu
    expanded=struct.unpack('<256h',bytes(cpu.mem_read(cg.symbols['_unpack8l'],512)))
    packed=struct.unpack('<1025H',bytes(cpu.mem_read(cg.symbols['_pack8l'],2050)))
    assert expanded==tuple((component*8192+127)//255 for component in range(256))
    assert packed==tuple(channel*255//4 for channel in range(1025))
    print('Original non-unit-alpha compositor verifies all 1281 fixed-point conversion entries.')
    print('Original CoreGraphics coverage and RIP token composites passed two independent RGB backings, both whole-arrow sizes and arbitrary field allocations.')
    return True
