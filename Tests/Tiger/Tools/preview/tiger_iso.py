"""Read the data forks and i386 Mach-O sections used by the 8H1619 controls."""
import hashlib
import plistlib
import struct
from pathlib import Path


class TigerDVD:
    def __init__(self, disk):
        self.disk = disk
        self.length = disk.seek(0, 2)
        header = self.read(1024, 512)
        if header[:4] != b"H+\x00\x04":
            raise ValueError("Expected the Intel Tiger HFS+ DVD image")
        self.block_size = struct.unpack_from(">I", header, 40)[0]
        catalog = self.fork(header[272:352])
        node_size = struct.unpack_from(">H", catalog, 32)[0]
        leaf = struct.unpack_from(">I", catalog, 24)[0]
        self.entries = {}
        folders = {2: ()}
        files = []
        visited = set()
        while leaf:
            if leaf in visited or (leaf + 1) * node_size > len(catalog):
                raise ValueError("Invalid HFS+ catalog leaf")
            visited.add(leaf)
            node = catalog[leaf * node_size:(leaf + 1) * node_size]
            for index in range(struct.unpack_from(">H", node, 10)[0]):
                start = struct.unpack_from(">H", node, node_size - 2 * (index + 1))[0]
                key_length, parent, count = struct.unpack_from(">HIH", node, start)
                name = node[start + 8:start + 8 + 2 * count].decode("utf-16-be")
                pos = start + 2 + key_length
                kind = struct.unpack_from(">H", node, pos)[0]
                if kind == 1:
                    child = struct.unpack_from(">I", node, pos + 8)[0]
                    if child != 2:
                        folders[child] = parent, name
                elif kind == 2:
                    files.append((parent, name, node[pos + 88:pos + 168]))
            leaf = struct.unpack_from(">I", node)[0]
        for parent, name, fork in files:
            parts = [name]
            while parent != 2:
                parent, name = folders[parent]
                parts.append(name)
                if len(parts) > 256:
                    raise ValueError("Invalid HFS+ folder chain")
            self.entries["/".join(reversed(parts))] = fork

    def read(self, offset, length):
        if offset + length > self.length:
            raise ValueError("DVD image is truncated")
        self.disk.seek(offset)
        return self.disk.read(length)

    def fork(self, record):
        remaining = struct.unpack_from(">Q", record)[0]
        chunks = []
        for block, count in struct.iter_unpack(">II", record[16:80]):
            size = min(remaining, count * self.block_size)
            if size:
                chunks.append(self.read(block * self.block_size, size))
                remaining -= size
        if remaining:
            raise ValueError("Unsupported HFS+ overflow extents in required file")
        return b"".join(chunks)

    def file(self, name):
        return self.fork(self.entries["System/Library/" + name])

    def extract_controls(self, destination):
        version = plistlib.loads(self.file("CoreServices/SystemVersion.plist"))
        if version.get("ProductBuildVersion") != "8H1619":
            raise ValueError("The control translation requires Intel Tiger build 8H1619")
        frameworks = "Frameworks/"
        carbon = frameworks + "Carbon.framework/Versions/A/Frameworks/HIToolbox.framework/Versions/A/"
        services = frameworks + "ApplicationServices.framework/Versions/A/Frameworks/"
        graphics = services + "CoreGraphics.framework/Versions/A/"
        files = [frameworks + "AppKit.framework/Versions/C/AppKit", carbon + "HIToolbox",
                 services + "HIServices.framework/Versions/A/HIServices", graphics + "CoreGraphics",
                 graphics + "Resources/libCGATS.A.dylib", graphics + "Resources/libRIP.A.dylib",
                 carbon + "Resources/Extras2.rsrc", "Fonts/LucidaGrande.dfont"]
        for name in files:
            (destination / Path(name).name).write_bytes(self.file(name))


class MachO:
    def __init__(self, path):
        data = path.read_bytes()
        if data[:4] == bytes.fromhex("cafebabe"):
            count = struct.unpack_from(">I", data, 4)[0]
            arches = struct.iter_unpack(">5I", data[8:8 + count * 20])
            _, _, start, size, _ = next(a for a in arches if a[0] == 7)
            data = data[start:start + size]
        if struct.unpack_from("<2I", data) != (0xfeedface, 7):
            raise ValueError(f"Expected i386 Mach-O in {path.name}")
        self.data = data
        self.sha256 = hashlib.sha256(data).hexdigest()
        self.sections = {}
        self.symbols = {}
        self.segments = []
        pos = 28
        for _ in range(struct.unpack_from("<I", data, 16)[0]):
            command, size = struct.unpack_from("<2I", data, pos)
            if command == 1:
                name, addr, mem_size, offset, length = struct.unpack_from("<16s4I", data, pos + 8)
                self.segments.append((name.rstrip(b"\0"), addr, mem_size, offset, length))
                for n in range(struct.unpack_from("<I", data, pos + 48)[0]):
                    sec, seg, loc, extent, _ = struct.unpack_from("<16s16s3I", data, pos + 56 + n * 68)
                    self.sections[seg.rstrip(b"\0"), sec.rstrip(b"\0")] = (loc, extent)
            elif command == 2:
                sym, nsyms, strings, string_len = struct.unpack_from("<4I", data, pos + 8)
                names = data[strings:strings + string_len]
                for off, kind, _, _, addr in struct.iter_unpack("<IBBHI", data[sym:sym + 12 * nsyms]):
                    if addr and kind & 0xe0 == 0:
                        name = names[off:names.index(b"\0", off)].decode(errors="replace")
                        self.symbols[name] = addr
            pos += size

    def bytes_at(self, address, size):
        for _, base, _, offset, length in self.segments:
            if base <= address and address + size <= base + length:
                start = offset + address - base
                return self.data[start:start + size]
        raise ValueError(f"Address outside DVD data: {address:#x}")
