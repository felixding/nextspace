# NEXTSPACE

This is a fork of [trunkmaster/nextspace](https://github.com/trunkmaster/nextspace). I want to make a more modern NeXTSTEP-like desktop I can use every day.

## Features

### HiDPI with fractional scaling

The desktop supports 100%, 125%, 150%, 175%, and 200% display scaling.

![Displays settings at 150% scale](docs/screenshots/hidpi.png)

### Consistent keyboard shortcuts

Shortcuts work across GNUstep, GTK, and Qt apps. Command (Super or Windows on other keyboards) is the default modifier. Emacs keybindings work too. For example, Ctrl+A moves the cursor to the beginning of the line.

![Keyboard settings with Cmd / Win / Super selected as the main modifier](docs/screenshots/keyboard-shortcuts.png)

### Native GNUstep look and feel

GTK and Qt apps use the same menus, window frames, and keyboard shortcuts as GNUstep apps, with native scrollbars and controls where applicable.

![Mousepad and Konsole with native window frames, a detached menu, and native scrollbars](docs/screenshots/native-ui.png)

Applications, the Dock, and the app switcher use the icons Linux apps publish. Konsole shows its KDE Breeze chevron and MATE Terminal shows its striped screen. For TeXdoctk, NEXTSPACE supplies a [TeX reference book](OS/Linux/usr/share/icons/hicolor/scalable/apps/texdoctk.svg).

![The first two rows of Applications, including Konsole, MATE Terminal, Mousepad, and Preferences](docs/screenshots/application-icons.png)

### A single Dock

The Dock combines NeXTSTEP’s separate app and minimized-window areas. Like the Mac OS X Dock, it shrinks icons automatically as you add apps and has no fixed app limit. Each window shrinks into its own preview tile when you minimize it. Click the tile and the window expands back into place.

![A Chromium window shrinking into its preview tile on the right edge of the desktop](docs/screenshots/dock-minimize.gif)

Video keeps playing in the Dock. The two shots below show the keynote playing in Chromium’s native window and then in its minimized preview.

[![The iPhone keynote in Chromium and playing in its live Dock tile](docs/screenshots/dock-preview.gif)](docs/screenshots/dock.png)

The demo uses [Steve Jobs introduces iPhone in 2007](https://www.youtube.com/watch?v=MnrJzXM7a6o).

### App switcher

The animated app switcher uses the same shortcuts as Mac OS. Cmd+Tab moves forward and Cmd+Shift+Tab moves backward. Keep holding Cmd and press Q to quit the highlighted app, or release Cmd to switch to it.

[![The app switcher, followed by a close-up of moving forward, moving backward, and quitting Konsole](docs/screenshots/app-switcher.gif)](docs/screenshots/app-switcher.png)

### System Preferences

System Preferences looks and works like Snow Leopard’s, with NeXTSTEP styling. Search highlights matching settings in the overview. Open a pane or click **Show All** and the bottom of the window moves to fit. The controls crossfade at their normal size while the toolbar and search field stay in place.

I created many of the System Preferences icons. [Icon design guide](docs/Icon-Design-Guide.md)

[![System Preferences shrinking from the overview to Sharing and growing back](docs/screenshots/preferences-panes.gif)](docs/screenshots/system-preferences.png)

### Wayland

The desktop runs on Wayland.

![Terminal reporting a Wayland session on wayland-0](docs/screenshots/wayland.png)

### Window Maker title bars

I replaced the NeXTSTEP title bars with Window Maker’s because I like how they look.

![MATE Terminal with Window Maker’s minimize and close buttons](docs/screenshots/window-maker-titlebar.png)

### Screenshots and screen recording

The capture shortcuts work like Mac OS. Cmd+Shift+3 captures the full screen, and Cmd+Shift+4 lets you select an area. I simplified the toolbar that Cmd+Shift+5 opens for screenshots and screen recording. Hold Ctrl for a clipboard-only capture, or hold Alt when selecting a window to remove its shadow.

[![Opening the capture toolbar and choosing Selected Area](docs/screenshots/screen-capture.gif)](docs/screenshots/screen-capture.png)

### Lock Screen

Press Ctrl+Cmd+Q or choose **Lock Screen** from the Workspace menu.

![The Workspace menu showing Lock Screen and its shortcut](docs/screenshots/lock-screen.png)

Enter your password and click **Unlock** to return to the desktop.

![The locked desktop's password panel with its Unlock button](docs/screenshots/lock-screen-login.png)

## Current state

It’s still early, but it’s progressing almost daily. I use Mac OS Sequoia as my main OS, and I plan to switch to this fork when it feels ready and Asahi Linux fully supports my MacBook.

I’ve done everything with Codex. I have no knowledge or experience developing desktop environments, so I’m sure it’s buggy.

## Credits

- Original desktop environment. [NEXTSPACE](https://github.com/trunkmaster/nextspace)
- Keyboard shortcut mapping. [Toshy](https://github.com/RedBearAK/toshy)
- GTK theme by Jean-Pierre Bucciol. [OneStepBack](https://www.gnome-look.org/p/1013663)
- Retina icons by Gaël Elegoët. [NeXTSpirit](https://github.com/trunkmaster/nextspace/discussions/385)
