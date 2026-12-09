# Automatic window resizing for pane transitions

## How macOS handles a pane change

Classic System Preferences keeps the window width, top edge and toolbar fixed. The bottom edge moves to fit the new pane as the two panes crossfade. Chromium’s Cocoa preferences reproduced this with public APIs. [Apple’s preference pane guide](https://developer.apple.com/library/archive/documentation/UserExperience/Conceptual/PreferencePanes/Concepts/Application.html) · [Apple’s window-sizing guide](https://developer.apple.com/library/archive/documentation/Cocoa/Conceptual/WinPanel/Tasks/SizingPlacingWindows.html) · [Chromium implementation](https://chromium.googlesource.com/chromium/src.git/+/8ced33be1ee63e589afff6f9229b36fe73cfd0f9/src/chrome/browser/cocoa/preferences_window_controller.mm#1886)

The 10.6.8 executable snapshots both panes and passes them to `NSPrefCrossFadeView`. Its window inherits from `NSPrefCrossFadeWindow` in Apple’s private `PreferencePanes.framework`. In the macOS 15.8.1 framework, `__NSPrefWindowMoveHelperTimerCallBack` advances the frame and fade together. The view’s `drawRect:` clips each snapshot to the pane and draws it at its own logical size. [Contemporary description of the Leopard transition](https://arstechnica.com/gadgets/2007/10/mac-os-x-10-5/)

A native AppKit window on macOS 15.8.1 grew from 239 to 475 points and back in about 0.30 seconds each way. Across the sampled frames, the top edge moved 0 points, the toolbar stayed 31 points high and the search field stayed 27 points below the window top.

## Why the NEXTSPACE toolbar jitters

Preferences anchors the top edge, swaps the pane and requests the final frame in one step. The Wayland backend can flush the old Cairo backing at the new dimensions before AppKit receives the resize event. [Preferences resize](../Applications/Preferences/PrefsController.m#L903) · [Backend event order](../Libraries/gnustep/back/Source/wayland/WaylandServer.m#L1123)

Sharing and Show All measured 214 and 450 points tall, both with a 36-point toolbar. Replaying the viewport calculation at 100% scale mapped 191 old pixels to 426 points during growth. The predicted toolbar height for that stale frame is `36 × 426 / 191 = 80.29` points. Shrinking crops the old pane. [Viewport calculation](../Libraries/gnustep/back/Source/wayland/WaylandServer+Decoration.m#L66)

## Proposed implementation

1. **Fix the shared Wayland resize path first.** Let AppKit lay out and draw at the new size. Keep the last complete frame visible until the new geometry, viewport and correctly sized buffer can be committed together. Use the existing frame callback to present the latest ready frame. [Cairo presentation path](../Libraries/gnustep/back/Source/cairo/WaylandCairoShmSurface.m#L321)

2. **Add an opt-in `NXTPaneView` to DesktopKit.** The caller places it below the toolbar and selects a view with `[paneHost setContentView:nextView animated:YES]`. It reads the view’s laid-out height, preserves the window width and chrome, and clamps to the work area. The same call refits the current pane when its preferred height changes. Allow a target-frame override so Preferences can keep its narrow-screen scaling and menu clearance. [Preferences screen fitting](../Applications/Preferences/PrefsController.m#L866)

3. **Use one nonblocking `NSAnimation`.** Snapshot the outgoing pane and render the full incoming pane at its final layout and backing scale. Use the window’s `animationResizeTime:` for a size change. For normalized time `t`, apply Apple’s curve `p = (1 − cos(πt)) / 2` once. Interpolate height with `p`, keep the top edge fixed and draw the clipped pane images at opacities `1 − p` and `p`. GNUstep 0.32 leaves view fades unfinished, so use the existing image-opacity support. [GNUstep view fades](https://github.com/gnustep/libs-gui/blob/4c1687d2b404f271ce7806dcb80a5b24b5284432/Source/NSAnimation.m#L1354) · [Backing-scale capture](../Libraries/NativeUI/GNUstep/ViewHost.m#L853) · [Image compositing](../Libraries/gnustep/back/Source/cairo/CairoGState.m#L1218)

4. **Adopt it in System Preferences first.** Give equal-height pane changes a short fade. Re-selecting the same pane at the same size is a no-op. Rapid navigation restarts from the displayed frame and blend. Install the latest live pane before revealing a search result or restoring focus. Preserve the field editor’s ability to veto navigation. First display, `animated:NO` and capture failure install the live pane immediately. Terminal preferences can opt in through the same call. [Preferences navigation](../Applications/Preferences/PrefsController.m#L963) · [Terminal pane selection](../Applications/Terminal/Preferences/Preferences.m#L123)

## Verification

In the packaged preview, record Sharing ↔ Show All at 100%, 125%, 150%, 175% and 200%. Check intermediate compositor frames for a stationary toolbar and separator, monotonic bottom-edge movement, and a visible crossfade at native size. Exercise rapid Back/Forward, search-result focus, closing mid-transition and ordinary window resizing. Verify reuse in a second DesktopKit host. [Existing Preferences coverage](../Tests/Wayland/preferences.py#L236)
