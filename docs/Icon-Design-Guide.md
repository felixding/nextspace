# NEXTSPACE icon design guide

## References and style

- Work one icon at a time. Identify what it represents, where it appears and which existing icons sit beside it. For a settings pane, look up artwork for that pane itself. Use a real device as the reference when the icon depicts hardware. For example, depict the Trackpad as a wireless Magic Trackpad.
- Start with authentic NeXTSTEP screenshots or resources. For large icons, check for a suitable NeXTSpirit original before drawing a replacement. Record the source and follow the existing artwork guidance. [NeXTSTEP 3.3 screenshot](https://winworldpc.com/res/img/screenshots/0f995b8db581059c2659bfa5eb633201f13ce0104436977b99980dcf4df62514.png) · [NeXTSpirit originals and artist notes](https://blenderartists.org/t/nextspirit-osx-icons/614511) · [Artwork sources](Artwork-Sources.md)
- Simplify the composition to a recognizable silhouette and a few meaningful objects. Keep the objects’ physical form, material detail and depth. The NeXTSpirit reference uses modeled objects with highlights, shaded surfaces and contact shadows. Preserve the approved view angle during refinement.
- Use vivid color accents, clean edges and distinct light and dark values. Light the objects from one direction, and align their edge highlights and shadows with the surrounding artwork. Snow Leopard is a useful color reference. NeXTSTEP and NeXTSpirit guide the object rendering. The Dock study also compared the original Apple pane icons in Panther, Mountain Lion and Yosemite. [Mac OS X icon archives](https://github.com/ryokun6/ryos/tree/main/public/resources/macos-icon-catalogs) · [Mac OS X screenshots](https://www.versionmuseum.com/history-of/mac-os-x)

## Optical size and review

- Keep the logical size for the icon’s role. Compare its visible footprint, baseline and visual weight against neighboring icons. A solid rectangle can look larger than a detailed silhouette in an identical slot. Refit the artwork inside its slot when the visual weights differ.
- Review the enlarged artwork for construction, corner rounding and lighting. Review it again at 100% and 200% beside its actual neighbors. Check that the important details and colors survive reduction. Align small rectangular features to whole pixels at 100% where the design allows it.
- Verify the generated representations and inspect them through the actual app or desktop surface. Review the exact package at the supported scales through the existing Mac mini preview before handing it off. Keep mockup checks, file verification and live preview results distinct. [Project rules](../AGENTS.md) · [Mac mini preview workflow](MacBook-Preview.md)

## Masters and HiDPI

Keep the editable SVG, original raster inserts or verified high-resolution original as the artwork master. A 1024×1024 PNG is a useful standalone export. Raster inserts still carry the detail available in their source pixels.

Generate the app resource at the backing sizes its consumer uses. The backing size is the logical size multiplied by the display scale. Render each supported size directly from the master and keep the large PNG with the artwork exports. Use the existing builders so the app can select a density-matched representation. [HiDPI plan](Wayland-HiDPI-Rewrite-Plan.md) · [Shared artwork builder](../Packaging/Sources/vector_art.py)

## System Preferences

The overview uses **36×36-point slots** with an artwork baseline at `y=33`. For a pane icon, use its named symbol in `Artwork.svg` and produce the matching multi-frame `PaneIcons/<Pane name>.tiff`. Keep the icon’s canvas and density metadata consistent across all five frames. [Overview sizing](../Applications/Preferences/PrefsController.m#L45) · [Preferences artwork](../Applications/Preferences/Artwork.svg)

| Display scale | Square frame | TIFF resolution metadata |
| --- | ---: | ---: |
| 100% | 36 px | 72 dpi |
| 125% | 45 px | 90 dpi |
| 150% | 54 px | 108 dpi |
| 175% | 63 px | 126 dpi |
| 200% | 72 px | 144 dpi |

Generate resources into a staging directory and use the TIFF for the intended pane. Review it in the overview row with the other shipped icons. [Resource generator](../Packaging/Sources/build-images.py) · [Index artwork checks](../Tests/Wayland/preferences_artwork.py)

```sh
python3 -B Packaging/Sources/build-images.py \
  --source Applications/Preferences/Artwork.svg \
  --output .build/preferences-artwork
```

The Dock TIFF is **61 KiB on disk** for all five sizes. Its largest frame takes **20 KiB of decoded RGBA**. Eighteen such TIFFs would total about **1.1 MiB on disk**. The earlier **2 MiB** figure described decoding a 720×720 preview. The separate 1024 px Dock PNG is about **287 KiB on disk**.

### Dock example

- Use the face-on arrangement from NeXTSTEP 3.3. A borderless violet desktop cutout has gently rounded outer corners. The original Mail, Librarian and Edit tiles sit flush with its right edge and fill its height. The upper-left highlight and lower-right shadow follow the direction on the original tiles. The shading stays inside the silhouette. [Original desktop screenshot](https://winworldpc.com/res/img/screenshots/0f995b8db581059c2659bfa5eb633201f13ce0104436977b99980dcf4df62514.png) · [Original tile crops](../Applications/Preferences/Artwork/Dock/)
- Desktop and Displays provided the lighting reference. Appearance and Language & Text showed how clean the edges should read at pane size. The simplified drawings and photo-textured redraws lost definition when reduced. The full original tile crops kept their detail. The silver display bezel and broad drop shadow added visual weight. Stronger local contrast and direct density-specific renders made the approved artwork crisper.
- The final cutout is **29×24 points** at `(4, 9)` in the 36-point slot. Each original tile is **8×8 points**. In the 100% row mockup the Dock covers **53.3%** of its slot and Desktop covers **54.2%**. The earlier Dock covered about **64%**. Coverage was estimated from pixels whose largest 8-bit RGB channel difference from the row background was at least 12. [Dock artwork source](../Applications/Preferences/Artwork.svg)

The five Dock frames passed local pixel and metadata checks. Mac mini preview validation remains pending.
