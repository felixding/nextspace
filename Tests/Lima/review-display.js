// Choose the display containing the active launch window, using Quartz's
// global coordinates for both displays and windows.
function displayForLaunch(displays, windows, pointer, mainID) {
    for (const window of windows) {
        let selected;
        let largestArea = 0;
        for (const display of displays) {
            const bounds = display.bounds;
            const width = Math.max(0, Math.min(window.x + window.width, bounds.x + bounds.width) -
                Math.max(window.x, bounds.x));
            const height = Math.max(0, Math.min(window.y + window.height, bounds.y + bounds.height) -
                Math.max(window.y, bounds.y));
            const area = width * height;
            if (area > largestArea) {
                largestArea = area;
                selected = display;
            }
        }
        if (selected) return selected;
    }
    if (pointer) {
        const underPointer = displays.find(({bounds}) =>
            pointer.x >= bounds.x && pointer.x < bounds.x + bounds.width &&
            pointer.y >= bounds.y && pointer.y < bounds.y + bounds.height);
        if (underPointer) return underPointer;
    }
    return displays.find(display => display.id === mainID) || displays[0];
}

function displayDescription(display) {
    return [display.id, Math.round(display.width * display.scale),
        Math.round(display.height * display.scale), Math.round(120 * display.scale)].join(" ");
}

function run() {
    ObjC.import("AppKit");
    ObjC.import("CoreGraphics");
    const screenID = screen => Number(ObjC.unwrap(screen.deviceDescription.objectForKey("NSScreenNumber")));
    const screens = $.NSScreen.screens;
    const displays = [];
    for (let i = 0; i < screens.count; i++) {
        const screen = screens.objectAtIndex(i);
        const id = screenID(screen);
        const rect = $.CGDisplayBounds(id);
        const size = screen.frame.size;
        displays.push({id, width: size.width, height: size.height, scale: screen.backingScaleFactor,
            bounds: {x: rect.origin.x, y: rect.origin.y, width: rect.size.width, height: rect.size.height}});
    }
    if (!displays.length) throw new Error("Could not determine the Mac displays.");

    const application = $.NSWorkspace.sharedWorkspace.frontmostApplication;
    const pid = application ? application.processIdentifier : -1;
    const information = $.CGWindowListCopyWindowInfo(
        $.kCGWindowListOptionOnScreenOnly | $.kCGWindowListExcludeDesktopElements, $.kCGNullWindowID);
    const windows = information ? ObjC.castRefToObject(information) : null;
    const activeWindows = [];
    for (let i = 0; windows && i < windows.count; i++) {
        const window = ObjC.deepUnwrap(windows.objectAtIndex(i));
        if (window.kCGWindowOwnerPID !== pid || window.kCGWindowLayer !== 0 || window.kCGWindowAlpha <= 0) continue;
        const bounds = window.kCGWindowBounds;
        if (bounds)
            activeWindows.push({x: bounds.X, y: bounds.Y, width: bounds.Width, height: bounds.Height});
    }
    const mouse = $.CGEventCreate(null);
    const pointer = mouse ? $.CGEventGetLocation(mouse) : null;
    const main = $.NSScreen.mainScreen;
    return displayDescription(displayForLaunch(displays, activeWindows, pointer, main ? screenID(main) : displays[0].id));
}
