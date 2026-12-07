# NEXTSPACE icon design guide

Many NEXTSPACE icons are drawn by hand as editable SVGs. The Dock, Workspaces, and Trackpad pane icons are examples.

## References and style

- Work one icon at a time. Identify what it represents, where it appears and which existing icons sit beside it. For a settings pane, look up artwork for that pane itself. Use a real device as the reference when the icon depicts hardware. For example, depict the Trackpad as a wireless Magic Trackpad.
- Preserve original icon artwork. Use its materials, lighting and edge treatment as the reference for new icons.
- Start with authentic NeXTSTEP screenshots or resources. For large icons, check for a suitable NeXTSpirit original before drawing a replacement. Record the source and follow the existing artwork guidance. [NeXTSTEP 3.3 screenshot](https://winworldpc.com/res/img/screenshots/0f995b8db581059c2659bfa5eb633201f13ce0104436977b99980dcf4df62514.png) · [NeXTSpirit originals and artist notes](https://blenderartists.org/t/nextspirit-osx-icons/614511) · [Artwork sources](Artwork-Sources.md)
- Simplify the composition to a recognizable silhouette and a few meaningful objects. Preserve the approved view angle. Build depth with distinct faces, sidewalls and bevels. Give an exposed edge a narrow highlight and shade recessed edges and joins where one part blocks light from another.
- Match the proportions, materials and lighting of related objects to the closest shipped icons. Give the feature’s defining detail enough space and contrast to read at its smallest size.
- Use one light direction and match the contrast of neighboring icons. Give polished metal narrow highlights, matte surfaces a broader range of midtones, and glass a small reflection. Keep the cast shadow close to the silhouette and tune it separately from the shading inside the object. Keep color accents vivid where they identify the object or a control. Snow Leopard is a useful color reference. NeXTSTEP and NeXTSpirit guide the object rendering. The Dock study also compared the original Apple pane icons in Panther, Mountain Lion and Yosemite. [Mac OS X icon archives](https://github.com/ryokun6/ryos/tree/main/public/resources/macos-icon-catalogs) · [Mac OS X screenshots](https://www.versionmuseum.com/history-of/mac-os-x)

## Optical size and review

- Keep the logical size for the icon’s role. Compare visible area, tonal weight and vertical center against neighboring icons. A solid rectangle can look larger than an open silhouette in the same slot. A short silhouette can sit visibly lower when it shares a baseline with a tall icon. Use the row at 100% to judge placement within the slot.
- Review the enlarged artwork for construction, corner rounding and lighting. At 100% and 200%, check that the silhouette, main faces and bevels still read beside their neighbors. Keep surface details that support those features. Align small rectangular features to whole pixels at 100% where the design allows it.
- Number review screenshots in order and keep each number attached to the same revision.
- Verify the generated representations and inspect them through the actual app or desktop surface. Review the exact package at the supported scales through the existing Mac mini preview before handing it off. Keep mockup checks, file verification and live preview results distinct. [Project rules](../AGENTS.md) · [Mac mini preview workflow](MacBook-Preview.md)

## Masters and HiDPI

Keep the editable SVG, original raster inserts or verified high-resolution original as the artwork master. A 1024×1024 PNG is a useful standalone export. Raster inserts still carry the detail available in their source pixels.

Generate the app resource at the backing sizes its consumer uses. The backing size is the logical size multiplied by the display scale. Render each supported size directly from the master and keep the large PNG with the artwork exports. Use the existing builders so the app can select a density-matched representation. [HiDPI plan](Wayland-HiDPI-Rewrite-Plan.md) · [Shared artwork builder](../Packaging/Sources/vector_art.py)

## System Preferences

Use Desktop, Displays, Keyboard, Mouse, and Date & Time as style references. Match their light top and left edges and their darker right and bottom edges. Compare the width and contrast of those edges beside the original icons at pane size. Match screen proportions and violet tones to Desktop and Displays, and keep indicators easy to see at 100%.

Center the visible artwork horizontally and vertically in each **36×36-point slot**. Measure its bounds at 50% opacity in the highest-resolution bitmap. For a pane icon, use its named symbol in `Artwork.svg` and produce the matching multi-frame `PaneIcons/<Pane name>.tiff`. Keep the icon’s canvas and density metadata consistent across all five frames. [Overview sizing](../Applications/Preferences/PrefsController.m#L45) · [Preferences artwork](../Applications/Preferences/Artwork.svg)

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

The Dock TIFF is **61 KiB on disk** for all five sizes. Its largest frame takes **20 KiB of decoded RGBA**. Eighteen such TIFFs would total about **1.1 MiB on disk**. The earlier **2 MiB** figure described decoding a 720×720 preview. The separate 1024 px Dock PNG is about **345 KiB on disk**.

### Dock example

- Use the face-on arrangement from NeXTSTEP 3.3. NeXTSpirit's Desktop-RETINA provides the reference for the charcoal case and silver inner bevel. The original Mail, Librarian and Edit tiles fill the height of the violet screen along its right edge. [Original desktop screenshot](https://winworldpc.com/res/img/screenshots/0f995b8db581059c2659bfa5eb633201f13ce0104436977b99980dcf4df62514.png) · [Original tile crops](../Applications/Preferences/Artwork/Dock/)
- The wide violet field needs a clear light and dark range at pane size. The silver bevel and violet glow add contrast across the icon, and the full-height tile stack keeps the Dock recognizable. A wide bevel and broad shadow add visual weight, so keep both narrow.
- The case is **31×25 points** at `(3, 8)` in the 36-point slot. Each tile is about **7.7 points square**. In the 100% row mockup the Dock covers **63.7%** of its slot and Desktop covers **54.2%**. Coverage was estimated from pixels whose largest 8-bit RGB channel difference from the row background was at least 12. [Dock artwork source](../Applications/Preferences/Artwork.svg)

### Workspaces example

- Use Snow Leopard’s Exposé & Spaces for the four-pane layout. Desktop supplies the landscape proportions, grey top edge and green indicator. Displays supplies the silver case finish. The green indicator occupies **2×1 pixels** at 100%. [Snow Leopard System Preferences](https://512pixels.net/projects/aqua-screenshot-library/mac-os-x-10-6-snow-leopard/) · [Workspaces artwork](../Applications/Preferences/Artwork.svg)
- Give the four violet screens a soft glow and thin dark rims. Judge the shadow beneath the case separately from the inset shading around each pane. Make small contrast adjustments beside Desktop at 100% and 200%.
