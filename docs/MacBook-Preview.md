# NEXTSPACE review and testing

Use this same workflow whenever the user reviews or tests any NEXTSPACE change.
The paths and commands stay the same across features and revisions. The
historical browser wording in the archive filename covers all preview updates.

The agent tests each update in this Mac's existing `nextspace-gui` VM. Run the
launcher by double-clicking `Review.command` in the project folder, or from a
Terminal:

```sh
cd ~/projects/nextspace
./Review.command
```

It verifies and installs the package published from the local checkout, then
launches the desktop in the same Terminal. Publish a fresh package before
reviewing a new commit. The first build can take several minutes while the Linux toolchain is prepared.
A local development package records the compiled source checksums in
`REVIEW-WORKTREE.json`. Review launches the latest published and manifest-verified
build for the active commit. Further source edits do not prevent reopening it.

When you open `Review.command` in Terminal or Finder, the preview opens full
screen on the display containing the active launch
window, using its backing-pixel resolution and scale. If there is no active
window, it uses the display under the pointer or the Mac's main display.
Use `./Review.command --scale=1.5` to override the scale for testing. The supported
overrides are 1, 1.25, 1.5, 1.75 and 2. NEXTSPACE Displays can still change the
guest resolution and scale during review. Opening a new review session selects
the Mac's mode again. The VM restarts when the Mac display
configuration changes or when its running Lima process was started without the
bundled review window and current display settings.

Automated tests use `./Review.command --background`. The launcher selects this
mode automatically for agent runs, candidate packages and unattended output.
The VM retains its graphics device and accepts ordinary guest input. Test
frames come from the guest. Display-density changes stay in the VM. A cold
background start uses a windowless Lima host. A running test session reuses
the existing VM without sending a foreground notification to macOS.

The updater also repairs the existing `Start.command` launch block. A compatible
running `nextspace-gui` instance is reused directly; configuration edits and VM
startup run only when it is stopped. Updating the launcher preserves its other contents,
the VM disk and its existing identity.

The existing VM is stored at `.build/lima-home/nextspace-gui` and the preview
support folder at `.build/preview-support`. Git ignores the entire `.build`
directory. The launcher uses these paths directly and preserves the VM disk,
SSH identity and installed user data. Existing Downloads symlinks may still
point to these same directories.

The desktop opens without waiting for password setup. To enable Lock Screen,
run `./Review.command --set-password` in Terminal and set the preview account's
password there.

Before starting the desktop, the launcher checks free bytes and file entries
inside the VM for the runtime, icon themes, private browser resources and profile growth. If needed, it removes
closed previews' disposable profiles and caches, verified unused runtime copies,
and verified browser resource copies left behind by earlier launches. Live
sessions, the current runtime, evidence and uncertain files stay intact. The Mac
volume holding the VM disk must have at least 2GiB free for normal launches. If
guest space remains insufficient after cleanup, the launcher reports the
shortfall and keeps the current disk size.
The cleaner recognizes the original, intermediate and current shipped teardown
receipt formats. Older receipts do not need fields introduced by later
launchers. Every accepted format still requires completed process exits and no
live references; incomplete or unknown receipts remain protected.

The approved capacity repair expands the existing 24GiB preview disk to 28GiB
on its next normal start. Before stopping or editing the VM, it checks for 6GiB
of free space on the Mac. It preserves the existing disk, identity and data,
backs up the configuration, and leaves disks already 28GiB or larger unchanged.
This runs once through the same review command; it requires no host Python.

The runtime installer verifies every shipped file before use. A damaged cached
installation is preserved while a complete replacement is copied, flushed and
verified in a separate directory. The replacement is published only after
verification and is reused on later launches. A bad source update or interrupted
copy cannot become the active runtime. No VM disk or browser profile is replaced.

Internal build names and runtime hashes are implementation details. They do
not change these user-facing paths or commands.

## Before offering a review

Use the [app regression checks](App-Regression-Checks.md) for the installed-app smoke test.

Publish the qualified archive with its build commit using
`python3 Tests/Lima/publish-preview.py <archive> --revision <full-commit>` on the
local checkout. This registers the package for the active checkout lookup and
refreshes the established archive and checksum for that checkout.

Firefox and Chromium are available in Applications and open on demand.
The preview defaults to Command (Win/Super) as the Main Modifier and
Option (Alt) as the Alternate Modifier.

Use the configured Main Modifier with Shift+3 for the screen, Shift+4 for an
area, and Shift+5 for the capture toolbar. In area mode, press Space before
dragging to pick a window, or Escape to cancel. While dragging, hold Space to
move the selection, Shift to resize along one axis, or the Alternate Modifier
to resize around the center. Hold the Alternate Modifier when clicking a
window to remove its shadow.
Add Control to Shift+3 or Shift+4, or hold it when finishing an area or window
capture, to copy the PNG without saving a file. You can also Control-click or
right-click the floating thumbnail and choose Save to Clipboard. In the toolbar,
choose the capture target, destination and timer under Options, then click
Take Screenshot or Record Screen. Window and Clipboard are screenshot-only
choices. Every screenshot shows a floating
thumbnail. Find saved files in the NEXTSPACE guest’s Desktop or Pictures
folder after the thumbnail closes. Clipboard captures create no file. The
preview bundles the recorder for full-screen and selected-area video. Click
Stop Recording or press Control + Main Modifier + Escape to finish. Click the
floating video frame to play the saved movie.

The agent completes regression testing; the user reviews the experience. For
each candidate, first use the real preview window through its ordinary launcher.
Observe each result while selecting, editing, scrolling, resizing, zooming,
opening, cancelling and reopening controls. Click the actual caption again
while its panel is open, including near screen edges. Use the display density
that reproduced the report; nearby scale values are not equivalent. Record
visible defects before running scripted checks. Passing fixtures cannot replace
this desktop review.

For keyboard changes, verify Command input through Lima in Konsole, Firefox and
Chromium. The Linux desktop suite starts at the guest input layer.

Minimize two windows from the same app and restore each with its own Dock
preview. Confirm the app tile remains available and that activating it with an
open window leaves other windows minimized. Repeat with a native app and a
browser. Change the display height or density with a crowded Dock and check
that pins, previews and the flush Trash tile remain reachable.

For the browser platform integration, run `Tests/Lima/check-preview-desktop.py`
with `--browser-platform`. It starts fresh ordinary desktop sessions at 100%,
125%, 150%, 175% and 200% with the delivery runtime. The real-seat checks cover
left scrollbar arrows, dropdown lifetime and alignment, the detached menu,
and editing and clipboard shortcuts. The suite verifies the live runtime and
clean teardown at each density. Preserve the receipts and inspect the captures.

Run the same gate with `--toolkit-shortcuts` for Konsole, Kate and Mousepad.
It launches an installed Konsole from Workspace and checks tabs, focused search,
clipboard transfer, and terminal Control+C through the desktop seat.

Use the normal desktop review above to check browser-owned calendars, Chromium's
color picker, Firefox's GNUstep color panel, native file panels, and original
Settings and DevTools. Repeat opening and cancellation after switching apps
and restoring minimized windows. The older full-native preview continues to
use the original suite with native picker ownership and keyboard checks.
