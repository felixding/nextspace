"""Original Quartz path coverage for the secure editor's Caps Lock indicator."""
from hashlib import sha256
import math
from pathlib import Path
import runpy
from struct import pack, unpack
import sys


def caps_mask(replay_path):
    replay=runpy.run_path(str(replay_path))
    from trace import dvd_inputs
    from machine import Machine, word, f32
    from unicorn import UC_HOOK_CODE
    from unicorn.x86_const import UC_X86_REG_EAX,UC_X86_REG_ESP,UC_X86_REG_EBP,UC_X86_REG_EIP
    class Coverage(Machine):
        def __init__(self):
            super().__init__(dvd_inputs('AppKit','Foundation','CoreGraphics'))
            self.cg=self.images['CoreGraphics']
            assert sha256(self.cg.data).hexdigest()=='f14e33d928b84a55306a9e03cce644905bf5043e897d24da0ac89ebdd6039bc9'
            self.write(self.cg.symbols['_kCGPathID'],'I',42)
            self.blocks={}
            zone,malloc,calloc,realloc,free=(self.reserve() for _ in range(5))
            self.write(zone,'5I',zone,malloc,calloc,realloc,free)
            self.write(self.cg.symbols['_zone'],'3I',zone,zone,zone)
            for address,count,fn in ((malloc,2,lambda _,n:self.allocate(n)),
                    (calloc,3,lambda _,a,b:self.allocate(a*b)),
                    (realloc,3,lambda _,a,n:self.resize(a,n)),(free,2,lambda *_:0)):
                self.cpu.hook_add(UC_HOOK_CODE,lambda *_,count=count,fn=fn:self.ret(fn(*self.args(count))),begin=address,end=address)
            self.functions.update({'__CFRuntimeCreateInstance':(4,lambda a,t,n,c:self.allocate(n+8)),
                '_malloc_default_zone':(0,lambda:zone),'_malloc':(1,self.allocate),
                '_calloc':(2,lambda n,k:self.allocate(n*k)),'_realloc':(2,self.resize),'_free':(1,lambda _:0),
                '_memcpy':(3,self.memmove),'_memmove':(3,self.memmove),
                '_memset':(3,lambda d,v,n:(self.cpu.mem_write(d,bytes([v&255])*n),d)[1]),
                '_bzero':(2,lambda d,n:self.cpu.mem_write(d,bytes(n))),
                '_pthread_mutex_trylock':(1,lambda _:0),'_pthread_mutex_unlock':(1,lambda _:0),
                '_floorf':(1,lambda x:float(math.floor(f32(x)))), '_ceilf':(1,lambda x:float(math.ceil(f32(x)))),
                '_CFRelease':(1,lambda _:0),'_CFRetain':(1,lambda a:a)})
            def double(a,b):return unpack('<d',pack('<2I',a,b))[0]
            for symbol,fn in (('_floor',math.floor),('_ceil',math.ceil),('_sin',math.sin),('_cos',math.cos),('_tan',math.tan),('_sqrt',math.sqrt),('_fabs',math.fabs)):
                self.functions[symbol]=(2,lambda a,b,fn=fn:float(fn(double(a,b))))
            for symbol,fn in (('_fmin',min),('_fmax',max),('_atan2',math.atan2)):
                self.functions[symbol]=(4,lambda a,b,c,d,fn=fn:float(fn(double(a,b),double(c,d))))
            self.functions['_hypotf']=(2,lambda a,b:math.hypot(f32(a),f32(b)))
            self.functions['_sqrtf']=(1,lambda a:math.sqrt(f32(a)))
        def allocate(self,n):
            assert 0<=n<=1<<20,n
            address=self.reserve(n);self.blocks[address]=n;return address
        def resize(self,address,n):
            result=self.allocate(n);self.memmove(result,address,min(self.blocks.get(address,0),n));return result
        def import_hook(self,cpu,pc,size,context):
            symbol=self.imports.get(pc)
            if symbol in ('_CGBitmapAllocateData','_CGBitmapFreeData'):
                cpu.reg_write(UC_X86_REG_EIP,self.cg.symbols[symbol]);return
            super().import_hook(cpu,pc,size,context)
        def call_cg(self,name,*args):
            self.write(self.stack,f'{len(args)+1}I',self.stop,*args)
            self.cpu.reg_write(UC_X86_REG_ESP,self.stack);self.cpu.reg_write(UC_X86_REG_EBP,0)
            self.cpu.emu_start(self.cg.symbols[name],self.stop,count=5_000_000)
            assert self.cpu.reg_read(UC_X86_REG_EIP)==self.stop,name
            return self.cpu.reg_read(UC_X86_REG_EAX)
        def fill(self,commands):
            width=height=17
            path=self.call_cg('_CGPathCreateMutable')
            started=False
            for command,*values in commands:
                if command=='moveToPoint:':
                    if started:self.call_cg('_CGPathCloseSubpath',path)
                    self.call_cg('_CGPathMoveToPoint',path,0,*map(word,values));started=True
                elif command=='lineToPoint:':self.call_cg('_CGPathAddLineToPoint',path,0,*map(word,values))
                elif command=='appendBezierPathWithArcWithCenter:radius:startAngle:endAngle:':
                    x,y,r,a,b=values
                    self.call_cg('_CGPathAddArc',path,0,*map(word,(x,y,r,math.radians(a),math.radians(b))),0)
            self.call_cg('_CGPathCloseSubpath',path)
            resolution,bounds=self.reserve(),self.reserve()
            self.write(resolution,'2f',72.,72.);self.write(bounds,'4f',0.,0.,float(width),float(height))
            receiver=self.call_cg('_CGCoverageCreate',0)
            result=self.call_cg('_CGCoverageCreateFillCoverageWithPath',receiver,path,0,resolution,bounds,0,word(.6),1)
            assert result==receiver,(hex(result),hex(receiver))
            self.call_cg('_CGCoverageConvertToMask',result)
            mask=self.call_cg('_CGCoverageGetMask',result)
            x,y,w,h=map(int,self.read(result+8,'4f'))
            assert min(x,y)>=0 and x+w<=width and y+h<=height
            assert (w,h)==(self.call_cg('_CGCoverageMaskGetWidth',mask),self.call_cg('_CGCoverageMaskGetHeight',mask))
            stride=self.call_cg('_CGCoverageMaskGetBytesPerRow',mask);address=self.call_cg('_CGCoverageMaskGetData',mask)
            pixels=bytearray(width*height)
            for row in range(h):
                start=(y+row)*width+x;pixels[start:start+w]=self.cpu.mem_read(address+row*stride,w)
            return bytes(pixels)
    surface=Coverage()
    commands=replay['SecureMachine'](dvd_inputs('AppKit','Foundation')).caps_lock_geometry()
    raw=surface.fill(commands)
    # Quartz returns the top-down raster for a bottom-origin drawing path.
    # The original NSTextView is flipped, so preserve its logical y direction.
    return b''.join(raw[row*17:(row+1)*17] for row in range(16,-1,-1))


if __name__=='__main__':
    mask=caps_mask(Path(sys.argv[1]))
    chars=' .:-=+*#%@'
    for row in range(17):print(''.join(chars[mask[row*17+c]*9//255] for c in range(17)))
