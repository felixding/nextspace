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

### A single Dock

The Dock combines NeXTSTEP’s separate app and minimized-window areas. Like the Mac OS X Dock, it shrinks icons automatically as you add apps and has no fixed app limit. Minimized windows have live previews, so video keeps playing in the Dock.

![The Dock showing app icons and a minimized video](docs/screenshots/dock.png)

![Chromium plays the keynote in a native window, then keeps playing in the Dock](docs/screenshots/dock-preview.gif)

The demo uses [Steve Jobs introduces iPhone in 2007](https://www.youtube.com/watch?v=MnrJzXM7a6o).

### App switcher

The animated app switcher uses the same shortcuts as Mac OS. Cmd+Tab moves forward and Cmd+Shift+Tab moves backward. Keep holding Cmd and press Q to quit the highlighted app, or release Cmd to switch to it.

![Switching forward and backward and quitting an app with the keyboard](docs/screenshots/app-switcher.gif)

### System Preferences

System Preferences looks and works like Snow Leopard’s, with NeXTSTEP styling. The overview groups settings into Personal, Hardware, Connectivity, and System.

I created many of the System Preferences icons. [Icon design guide](docs/Icon-Design-Guide.md)

![System Preferences overview with the refreshed icons](docs/screenshots/system-preferences.png)

### Wayland

The desktop runs on Wayland.

![A NEXTSPACE desktop running a Wayland session](docs/screenshots/wayland.png)

### Window Maker title bars

I replaced the NeXTSTEP title bars with Window Maker’s because I like how they look.

![A window with Window Maker title bar controls](docs/screenshots/window-maker-titlebar.png)

### Screenshots and screen recording

The capture shortcuts work like Mac OS. Cmd+Shift+3 captures the full screen, and Cmd+Shift+4 lets you select an area. I simplified the toolbar that Cmd+Shift+5 opens for screenshots and screen recording. Hold Ctrl for a clipboard-only capture, or hold Alt when selecting a window to remove its shadow.

![Opening the capture toolbar and choosing Selected Area](docs/screenshots/screen-capture.gif)

### Lock Screen

Press Ctrl+Cmd+Q or choose **Lock Screen** from the Workspace menu. In the preview VM, set a guest password to enable locking.

![The Workspace menu showing Lock Screen and its shortcut](docs/screenshots/lock-screen.png)

The login panel shows an **Unlock** button on a locked desktop.

![The NEXTSPACE login screen with its User menu and Log In button](docs/screenshots/lock-screen-login.png)

## Current state

It’s still early, but it’s progressing almost daily. I use Mac OS Sequoia as my main OS, and I plan to switch to this fork when it feels ready and Asahi Linux fully supports my MacBook.

I’ve done everything with Codex. I have no knowledge or experience developing desktop environments, so I’m sure it’s buggy.

## Credits

- Original desktop environment. [NEXTSPACE](https://github.com/trunkmaster/nextspace)
- Keyboard shortcut mapping. [Toshy](https://github.com/RedBearAK/toshy)
- GTK theme by Jean-Pierre Bucciol. [OneStepBack](https://www.gnome-look.org/p/1013663)
- Retina icons by Gaël Elegoët. [NeXTSpirit](https://github.com/trunkmaster/nextspace/discussions/385)
