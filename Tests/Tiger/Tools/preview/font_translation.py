"""Ahead-of-time translation of Tiger's font and convolution routines to native C."""
import struct
import subprocess
from pathlib import Path

import pypcode
from tiger_iso import MachO


FONT_ROOTS = (
    "_aa_create", "_aa_newpath", "_aa_moveto", "_aa_lineto", "_aa_quadto", "_aa_cubeto",
    "_aa_closepath", "_aa_metrics", "_aa_cache_render", "_CGFontGetQuantizationLevel",
    "_ats_font_get_autohint_transform", "_apply_autohint_transform", "_symmetric_convolve",
)
IMAGES = {
    "CoreGraphics": "f14e33d928b84a55306a9e03cce644905bf5043e897d24da0ac89ebdd6039bc9",
    "libCGATS.A.dylib": "37d3eff68380e1444f7a3644bdd775b62b1e0f8ba6518b39fc14c22d71af7d57",
}
# These entry points use the C allocator and font metrics supplied by the host.
# Calls on other, unused paths must surface as unresolved dependencies.
HOST_FUNCTIONS = {"_page_heap_malloc", "_page_heap_free", "_CGPostError"}


def discover(directory, context):
    """Follow direct calls from the named routines in the two pinned i386 images."""
    images, functions, named = [], {}, {}
    for file, digest in IMAGES.items():
        path = directory / file
        image = MachO(path if path.exists() else directory / "Resources" / file)
        if image.sha256 != digest:
            raise ValueError(f"Unsupported i386 slice in {file}")
        images.append(image)
        start, size = image.sections[b"__TEXT", b"__text"]
        symbols = {v: k for k, v in image.symbols.items() if start <= v < start + size}
        addresses = sorted(symbols) + [start + size]
        for addr, end in zip(addresses, addresses[1:]):
            functions[addr] = image, end - addr, symbols[addr]
            named[symbols[addr]] = addr
    pending = [named[s] for s in FONT_ROOTS]
    compiled = {}
    while pending:
        addr = pending.pop()
        if addr in compiled:
            continue
        image, length, name = functions[addr]
        ops = context.translate(image.bytes_at(addr, length), addr).ops
        marks = [o.inputs[0] for o in ops if o.opcode.name == "IMARK"]
        if not marks or marks[-1].offset + marks[-1].size != addr + length:
            raise ValueError(f"Incomplete static decoding of {name}")
        compiled[addr] = name, ops
        for op in ops:
            if op.opcode.name not in ("CALL", "BRANCH") or op.inputs[0].space.name != "ram":
                continue
            target = op.inputs[0].offset
            if addr <= target < addr + length:
                continue
            if target not in functions:
                # Tiger's compiler put some four-byte PIC thunks outside __text.
                if image.bytes_at(target, 4) == bytes.fromhex("8b1c24c3"):
                    functions[target] = image, 4, "get_pc_thunk_bx"
            if target in functions and functions[target][2] not in HOST_FUNCTIONS:
                pending.append(target)
    return images, compiled


def uint_type(size):
    return "U16" if size == 10 else f"U{size}"


class EmitFunction:
    def __init__(self, ops, compiled, jumps):
        self.compiled = compiled
        self.jumps = jumps
        self.marks = {o.inputs[0].offset for o in ops if o.opcode.name == "IMARK"}
        # Make a small C stack frame while preserving overlapping SLEIGH temporaries.
        offsets = set()
        for op in ops:
            for v in [*op.inputs, op.output]:
                if v and v.space.name == "unique":
                    offsets.update(range(v.offset, v.offset + v.size))
        self.locals = {offset: i for i, offset in enumerate(sorted(offsets))}
        self.labels = set()
        for i, op in enumerate(ops):
            if op.opcode.name in ("BRANCH", "CBRANCH") and op.inputs[0].space.name == "const":
                self.labels.add(self.relative(i, op.inputs[0]))

    @staticmethod
    def relative(i, target):
        return i + int.from_bytes(target.offset.to_bytes(target.size, "little"), "little", signed=True)

    def pointer(self, v):
        area = v.space.name
        if area == "unique":
            return f"t+{self.locals[v.offset]}"
        if area == "register":
            return f"regs+{v.offset}"
        if area == "ram":
            return f"mem+0x{v.offset:x}u"
        raise ValueError(area)

    def read(self, v):
        if v.space.name == "const":
            return f"0x{v.offset:x}ULL"
        return f"r{v.size}({self.pointer(v)})"

    def call(self, target):
        return f"f{target:x}();" if target in self.compiled else f"host(0x{target:x}u);"

    def line(self, i, op):
        name, args, dest = op.opcode.name, op.inputs, op.output
        if name == "IMARK":
            return f"L{args[0].offset:x}: ;"
        if name == "RETURN":
            return "return;"
        if name == "CALL":
            return self.call(args[0].offset)
        if name == "CALLIND":
            return f"dispatch({self.read(args[0])});"
        if name == "BRANCHIND" and self.jumps:
            value = self.read(args[0])
            cases = " ".join(f"case 0x{address:x}u: goto L{address:x};" for address in self.jumps)
            return f"switch ((U4){value}) {{ {cases} default: host((U4){value}); return; }}"
        if name in ("BRANCH", "CBRANCH"):
            target = args[0]
            if target.space.name == "const":
                branch = f"goto P{self.relative(i, target)};"
            elif target.offset in self.marks:
                branch = f"goto L{target.offset:x};"
            else:
                branch = self.call(target.offset) + " return;"
            return ("if (" + self.read(args[1]) + ") { " + branch + " }") if name == "CBRANCH" else branch
        if name == "STORE":
            return f"w{args[2].size}(mem+(U4){self.read(args[1])},{self.read(args[2])});"
        if name == "LOAD":
            value = f"r{dest.size}(mem+(U4){self.read(args[1])})"
        else:
            value = self.expression(name, args, dest)
        return f"w{dest.size}({self.pointer(dest)},{value});"

    def expression(self, name, args, dest):
        a = self.read(args[0])
        size = args[0].size
        b = self.read(args[1]) if len(args) > 1 else None
        binary = {
            "INT_ADD": "+", "INT_SUB": "-", "INT_MULT": "*", "INT_AND": "&", "INT_OR": "|",
            "INT_XOR": "^", "INT_EQUAL": "==", "INT_NOTEQUAL": "!=", "INT_LESS": "<",
            "BOOL_OR": "|", "BOOL_AND": "&", "BOOL_XOR": "^",
        }
        if name in binary:
            return f"(U16){a} {binary[name]} (U16){b}"
        if name in ("COPY", "INT_ZEXT"):
            return a
        if name == "INT_SEXT":
            return f"(S{size}){a}"
        if name in ("INT_SLESS", "INT_SDIV", "INT_SREM"):
            sign_op = {"INT_SLESS": "<", "INT_SDIV": "/", "INT_SREM": "%"}[name]
            return f"(S{size}){a} {sign_op} (S{size}){b}"
        if name in ("INT_2COMP", "INT_NEGATE", "BOOL_NEGATE"):
            return {"INT_2COMP": "-", "INT_NEGATE": "~", "BOOL_NEGATE": "!"}[name] + f"((U16){a})"
        if name == "INT_CARRY":
            return f"({uint_type(size)})({a}+{b}) < {a}"
        if name in ("INT_SCARRY", "INT_SBORROW"):
            operator = "add" if name == "INT_SCARRY" else "sub"
            return f"__builtin_{operator}_overflow((S{size}){a},(S{size}){b},&(S{size}){{0}})"
        if name in ("INT_LEFT", "INT_RIGHT", "INT_SRIGHT"):
            if name == "INT_SRIGHT":
                return f"({b}>={8*size} ? -((S{size}){a}<0) : (S{size}){a} >> {b})"
            operator = "<<" if name == "INT_LEFT" else ">>"
            return f"({b}>={8*size} ? 0 : (U16){a} {operator} {b})"
        if name == "SUBPIECE":
            return f"(U16){a} >> (8*{b})"
        if name == "POPCOUNT":
            return f"__builtin_popcountll({a})"
        if name.startswith("FLOAT_"):
            first = f"fp{size}({a})"
            if name in ("FLOAT_ADD", "FLOAT_SUB", "FLOAT_MULT", "FLOAT_DIV", "FLOAT_LESS", "FLOAT_EQUAL",
                        "FLOAT_LESSEQUAL"):
                operator = {"FLOAT_ADD": "+", "FLOAT_SUB": "-", "FLOAT_MULT": "*",
                            "FLOAT_DIV": "/", "FLOAT_LESS": "<", "FLOAT_EQUAL": "==",
                            "FLOAT_LESSEQUAL": "<="}[name]
                expr = f"{first} {operator} fp{args[1].size}({b})"
                return expr if dest.size == 1 else f"bits{dest.size}({expr})"
            if name == "FLOAT_NAN":
                return f"isnan({first})"
            if name == "FLOAT_TRUNC":
                return f"(S{dest.size})trunc({first})"
            if name == "FLOAT_FLOAT2FLOAT":
                return f"bits{dest.size}({first})"
            if name == "FLOAT_INT2FLOAT":
                return f"bits{dest.size}((S{size}){a})"
        raise ValueError(f"Unsupported i386 operation: {name}")


def emit_native(c, compiled, jumps=None):
    c.write(Path(__file__).with_name("font-abi.h").read_text())
    for addr in compiled:
        print(f"static void f{addr:x}(void);", file=c)
    print("static void dispatch(U4 address) { switch(address) {", file=c)
    for addr in compiled:
        print(f"case 0x{addr:x}u: f{addr:x}(); return;", file=c)
    print("default: host(address); }}", file=c)
    for addr, (name, ops) in compiled.items():
        emitter = EmitFunction(ops, compiled, jumps.get(addr, ()) if jumps else ())
        print(f"/* {name} */\nstatic void f{addr:x}(void) {{ U1 t[{max(1, len(emitter.locals))}];", file=c)
        for i, op in enumerate(ops):
            if i in emitter.labels:
                print(f"P{i}: ;", file=c)
            try:
                print(emitter.line(i, op), file=c)
            except ValueError as exc:
                raise ValueError(f"{name}: {exc}") from exc
        print("}", file=c)


def compile_font(directory, temporary):
    context = pypcode.Context("x86:LE:32:default")
    images, compiled = discover(directory, context)
    source = temporary / "tiger-font.c"
    with source.open("w") as c:
        emit_native(c, compiled)
    library = temporary / "tiger-font.dylib"
    subprocess.run(["cc", "-std=c11", "-O1", "-ffp-contract=off", "-dynamiclib",
                    str(source), "-o", str(library)], check=True)
    print(f"Static font translation compiled {len(compiled)} routines to native code.", flush=True)
    return images, library
