"""Extract desktop artwork from Intel Tiger 8H1619."""

import argparse
import gzip
from io import BytesIO
from pathlib import Path
import plistlib

from PIL import Image

from tiger_iso import TigerDVD


DOCK = "System/Library/CoreServices/Dock.app/Contents/Resources/"
FILES = {
    "MediaFiles": {"Library/Desktop Pictures/Aqua Blue.jpg": "wallpaper.jpg"},
    "Essentials": {
        DOCK + "finder.png": "finder.png",
        DOCK + "trashempty.png": "trash-empty.png",
        DOCK + "trashfull.png": "trash-full.png",
        "Applications/System Preferences.app/Contents/Resources/PrefApp.icns": "preferences.png",
    },
}


def extract_package(dvd, package, paths):
    path = f"System/Installation/Packages/{package}.pkg/Contents/Archive.pax.gz"
    pending = set(paths)
    with gzip.GzipFile(fileobj=BytesIO(dvd.fork(dvd.entries[path]))) as archive:
        while pending:
            header = archive.read(76)
            if len(header) != 76 or header[:6] != b"070707":
                raise ValueError(f"Invalid cpio header in {package}")
            name_size, length = int(header[59:65], 8), int(header[65:76], 8)
            name = archive.read(name_size).rstrip(b"\0").decode("utf-8", "replace").removeprefix("./")
            if name == "TRAILER!!!":
                raise ValueError(f"Missing files in {package}: {', '.join(sorted(pending))}")
            if name in pending:
                payload = archive.read(length)
                if len(payload) != length:
                    raise ValueError(f"Truncated file in {package}: {name}")
                pending.remove(name)
                yield name, payload
            else:
                archive.seek(length, 1)


def extract_document_tabs(dvd, output):
    resources = "Applications/Safari.app/Contents/Resources/"
    parts = [f"Tab{face}_{part}.tif" for face in ("Mask", "Bevel") for part in ("Caps", "Middle")]
    close = [f"TabClose_{face}{state}.tif" for face in ("Back", "Front")
             for state in ("", "_Rollover", "_Pressed")]
    files = {resources + name: name for name in parts + close}
    pixels = {}
    for path, data in extract_package(dvd, "Safari", files):
        with Image.open(BytesIO(data)) as artwork:
            pixels[files[path]] = artwork.convert("RGBA").convert("RGBa")

    atlas = Image.new("RGBa", (12, 2 * 21 + len(close) * 13))
    for y, (caps, middle) in enumerate(zip(parts[::2], parts[1::2])):
        caps, middle = pixels[caps], pixels[middle]
        if caps.size != (6, 21) or middle.size != (3, 21):
            raise ValueError("Unexpected Safari tab face dimensions")
        atlas.paste(caps.crop((0, 0, 3, 21)), (0, y * 21))
        atlas.paste(middle, (3, y * 21))
        atlas.paste(caps.crop((3, 0, 6, 21)), (6, y * 21))
    for row, path in enumerate(close):
        if pixels[path].size != (12, 13):
            raise ValueError(f"Unexpected Safari close button dimensions for {path}")
        atlas.paste(pixels[path], (0, 2 * 21 + row * 13))
    (output / "document-tabs.rgba").write_bytes(atlas.tobytes())


def extract_window_resize(dvd, output):
    source = dvd.file("Frameworks/AppKit.framework/Versions/C/Resources/NSGrayResizeCorner.tiff")
    with Image.open(BytesIO(source)) as artwork:
        if artwork.size != (15, 15):
            raise ValueError("Unexpected Tiger metal resize indicator dimensions")
        (output / "window-metal-resize.rgba").write_bytes(artwork.convert("RGBA").convert("RGBa").tobytes())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("iso", type=Path)
    parser.add_argument("output", type=Path)
    artwork = parser.add_mutually_exclusive_group()
    artwork.add_argument("--document-tabs", action="store_true", help="extract Safari's document-tab artwork")
    artwork.add_argument("--window-resize", action="store_true", help="extract the metal window resize indicator")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    with args.iso.open("rb") as installer:
        dvd = TigerDVD(installer)
        if plistlib.loads(dvd.file("CoreServices/SystemVersion.plist"))["ProductBuildVersion"] != "8H1619":
            raise ValueError("Expected Intel Tiger build 8H1619")
        if args.document_tabs:
            extract_document_tabs(dvd, args.output)
        elif args.window_resize:
            extract_window_resize(dvd, args.output)
        else:
            for package, paths in FILES.items():
                for name, data in extract_package(dvd, package, paths):
                    target = args.output / paths[name]
                    if target.suffix == ".jpg":
                        target.write_bytes(data)
                        continue
                    with Image.open(BytesIO(data)) as original:
                        icon = original.convert("RGBA")
                    if icon.size != (128, 128):
                        raise ValueError(f"Unexpected Dock icon dimensions for {name}")
                    if name.endswith(".png"):
                        target.write_bytes(data)
                    else:
                        icon.save(target)
                    # The native 64-pixel tiles match bicubic downsampling of the 128-pixel icons.
                    icon.resize((64, 64), Image.Resampling.BICUBIC).save(target.with_stem(target.stem + "-64"))
