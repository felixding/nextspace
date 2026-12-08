# Developing System Preferences panes

## Decide who owns each setting

Desktop edits wallpaper and rotation. Displays handles monitor arrangement. Workspace saves the settings and keeps rotating pictures after Preferences closes. Desktop reads back the settings Workspace accepted. Build the view on demand, expose search metadata without loading it, and let the Preferences host size the window. Use `setPaneWindow:` to attach and detach window observers. [Pane protocol](../Applications/Preferences/Preferences.h) · [Preferences host](../Applications/Preferences/PrefsController.m) · [Wallpaper settings in Workspace](../Applications/Workspace/WSDesktopPictures.m)

Desktop opens one pane per enabled display. The folder list is shared. Wallpaper edits apply to the pane’s display. **Apply to All Displays** appears only with multiple displays. It copies the picture or color, placement, and rotation settings once. A button communicates that later edits stay independent. A checkbox would imply ongoing synchronization.

## Design the layout across states

Inspect the reference executable and pane resources when a screenshot leaves behavior unclear. Snow Leopard’s Desktop pane showed how to give each display its own window and group the source list and gallery in one frame.

- Let each column scroll independently. Put folder buttons beneath the list. Align the title, placement, rotation, and apply button to the gallery edge so a scrollbar never shifts them.
- Measure native label text and share spacing across states. Desktop uses 8-point gaps between control rows. Solid Colors hides placement and moves rotation up to fill the gap. [Desktop pane](../Applications/Preferences/Modules/Screen/DesktopPrefs.m) · [Layout assertions](../Tests/Wayland/preferences.py#L15)

Share drawing code between preview and output. Both use the target display’s proportions. **Fit to Screen** shows the entire picture and paints any exposed background. **Fill Screen** crops to cover the display. [DesktopKit wallpaper renderer](../Frameworks/DesktopKit/NXTDesktopPicture.m)

## Avoid repeated work and release unused memory

- **Trace one interaction.** Selecting an outline row already invoked its delegate. Removing a second call cut two folder scans to one. Reuse the sidebar’s folder list. Trust known regular-file directory entries and check links and unknown types individually to preserve filtering.
- **Decode on demand.** Build thumbnail paths as cells draw. Desktop caps its thumbnail cache at 180 entries. Key the header preview by path, file identity and change time, placement, color, preview size, and display size. Thirty identical refreshes fell from 30 image replacements to zero. Replacing the file at the same path still refreshes the preview.
- **Check what survives navigation.** GNUstep’s `NSMatrix` retained cells after shrinking the gallery. Explicitly remove surplus rows. Lightweight `NSActionCell` instances let the matrix keep native mouse and keyboard selection. A local autorelease pool releases drawing buffers between thumbnails. [Gallery implementation](../Applications/Preferences/Modules/Screen/DesktopPrefs.m) · [Image loading and rendering](../Frameworks/DesktopKit/NXTDesktopPicture.m)

## Measure the interaction and verify the pixels

Alternate builds on the same VM with fixed resources. Each build ran six times, loading the native pane in a fresh process per trial. The 6,001 visible filenames pointed to three JPEGs, so this workload measures browsing and first paint with repeated images. Values are medians. Memory is live heap above the small-folder baseline. [Benchmark results in PR #14](https://github.com/felixding/nextspace/pull/14)

| User action or measurement | Before (`8c4324b1`) | After (`9096d7a8`) |
| --- | ---: | ---: |
| First large-folder open through paint | 285 ms | 241 ms |
| Reopen the same folder | 55 ms | 33 ms |
| Extra live heap with the large folder open | 4.10 MiB | 3.65 MiB |
| Extra live heap after returning to the small folder | 4.10 MiB | 2.25 MiB |

Timing missed a redraw bug. After scrolling and clicking another picture, the transparent title drew new digits over the old ones. Repainting from the pane background on a settings change erased the old text. Duplicate notifications still check the picture file for edits. The regression compares pixels after an ordinary click with a fresh redraw at 100%, 125%, 150%, 175%, and 200%. [Repaint regression](../Tests/Wayland/preferences.py#L450)

Run `bash ~/Downloads/Review.command` on the Mac mini. In the packaged `nextspace-gui` preview, exercise first and repeated clicks, keyboard selection, empty and overflowing lists, cancellation, and reopening. Verify the effect in the application that owns the setting. For per-display panes, copy settings once and confirm a later edit stays on its display. [Preview workflow](MacBook-Preview.md)
