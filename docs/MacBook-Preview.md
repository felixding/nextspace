# NEXTSPACE review and testing

Use this same workflow whenever the user reviews or tests any NEXTSPACE change.
The paths and commands stay the same across features and revisions. The
historical browser wording in the archive filename covers all preview updates.

The agent tests each update on the Mac mini (`home.local`) in its existing
`nextspace-gui` VM using `bash ~/Downloads/Review.command`. For optional user
review on the MacBook, copy the same script there once:

```sh
scp home:/Users/felixding/projects/nextspace/Tests/Lima/Review.command ~/Downloads/Review.command
```

For every subsequent review or test, run:

```sh
bash ~/Downloads/Review.command
```

It verifies and installs the package for the commit checked out on the Mac
mini. On a cache miss, it builds that commit on the Mac mini and then launches
the desktop in the same Terminal. Later launches reuse the verified package for
that commit. The first build can take several minutes while Docker prepares the
Linux toolchain.

On macOS 14 and later, resize the Mac window to set the preview resolution.
Use Displays → Scale in NEXTSPACE to change the size of text and controls.
The first launch with the window update restarts the existing VM once.

The updater also repairs the existing `Start.command` launch block. A running
`nextspace-gui` instance is reused directly; configuration edits and VM startup
run only when it is stopped. Updating the launcher preserves its other contents,
the VM disk and its existing identity.

The underlying manual steps remain available:

Close the running preview with Ctrl+C in its Terminal. On the MacBook, run:

```sh
scp home:/Users/felixding/projects/nextspace/.build/native-ui/nextspace-browser-controls-update.tar.gz ~/Downloads/
tar -xzf ~/Downloads/nextspace-browser-controls-update.tar.gz -C ~/Downloads
bash ~/Downloads/nextspace-browser-controls-update/Update.command
```

Then run the existing `~/Downloads/nextspace-preview-support/Start.command`.

The support folder stays at `~/Downloads/nextspace-preview-support`. The existing
VM stays at `~/Downloads/nextspace-lima/nextspace-gui`. Ordinary updates reuse
that VM disk and the existing preview app and launcher.

If the preview account has no password, the launcher offers to set one in Terminal.
Lock Screen is available once that guest password is set.

Before starting the desktop, the launcher checks space inside the VM for the
runtime, private browser resources and profile growth. If needed, it removes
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
Mac mini. This registers the package for the active checkout lookup and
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
