/* Exercise the public DesktopKit pane API in an ordinary resizable window. */
#import <AppKit/AppKit.h>
#import <DesktopKit/NXTPaneView.h>

@interface VetoEditing : NSObject <NSTextFieldDelegate>
@end
@implementation VetoEditing
- (BOOL)control:(NSControl *)control textShouldEndEditing:(NSText *)editor { return NO; }
@end

static void require(BOOL condition, const char *message)
{
  if (condition) return;
  fprintf(stderr, "%s\n", message);
  exit(1);
}

static void waitFor(BOOL (^condition)(void), const char *message)
{
  NSDate *deadline = [NSDate dateWithTimeIntervalSinceNow:3];
  while (!condition()) {
    require([deadline timeIntervalSinceNow] > 0, message);
    NSDate *tick = [NSDate dateWithTimeIntervalSinceNow:.01];
    NSEvent *event = [NSApp nextEventMatchingMask:NSAnyEventMask untilDate:tick
                                           inMode:NSDefaultRunLoopMode dequeue:YES];
    if (event) [NSApp sendEvent:event];
    [NSApp updateWindows];
  }
}

int main(void)
{
  @autoreleasepool {
    [NSApplication sharedApplication];
    [NSApp finishLaunching];
    NSWindow *window = [[[NSWindow alloc] initWithContentRect:NSMakeRect(100, 100, 240, 140)
      styleMask:NSTitledWindowMask | NSResizableWindowMask backing:NSBackingStoreBuffered defer:NO] autorelease];
    [window setReleasedWhenClosed:NO];
    [window setTitle:@"DesktopKit pane test"];
    [window center];
    NSView *content = [window contentView];
    NSRect frame = [content bounds];
    frame.size.height -= 30;
    NXTPaneView *host = [[[NXTPaneView alloc] initWithFrame:frame] autorelease];
    [content addSubview:host];
    NSSearchField *search = [[[NSSearchField alloc] initWithFrame:NSMakeRect(8, NSMaxY(frame) + 3, 120, 24)] autorelease];
    [search setAutoresizingMask:NSViewMinYMargin];
    [content addSubview:search];
    NSView *small = [[[NSView alloc] initWithFrame:[host bounds]] autorelease];
    NSView *large = [[[NSView alloc] initWithFrame:NSMakeRect(0, 0, 200, 250)] autorelease];
    [host setContentView:small animated:YES];
    require([small window] == window, "First pane was not installed immediately");
    [window makeKeyAndOrderFront:nil];
    [window display];
    [window makeFirstResponder:search];
    NSText *editor = [search currentEditor];
    require(editor != nil, "Search did not acquire its field editor");
    NSRect initial = [window frame];
    [host setContentView:large animated:YES];
    waitFor(^BOOL{ return NSHeight([window frame]) > NSHeight(initial); }, "Pane did not begin growing");
    require(![large window] && NSMaxY([window frame]) == NSMaxY(initial), "Expected an anchored intermediate frame");
    require([search currentEditor] == editor && NSHeight([content bounds]) - NSMaxY([search frame]) == 3,
            "Growing the window moved search or interrupted its field editor");
    [host setContentView:small animated:YES];
    waitFor(^BOOL{ return [small window] == window; }, "Interrupted transition did not restore the latest pane");
    require(NSEqualRects([window frame], initial), "Interrupted transition changed the final frame");
    [host setContentView:large animated:YES];
    waitFor(^BOOL{ return [large window] == window; }, "Large pane was not installed");
    require(NSHeight([host frame]) == 250 && NSWidth([large frame]) == 200, "Pane did not keep its intended size");
    [large setFrameSize:NSMakeSize(200, 180)];
    [host setContentView:large animated:YES];
    waitFor(^BOOL{ return [large window] == window && NSHeight([host frame]) == 180; }, "Current pane did not refit");
    [host setContentView:large animated:YES];
    require([large window] == window, "Reselecting the current pane started another transition");

    NSView *peer = [[[NSView alloc] initWithFrame:[large frame]] autorelease];
    [host setContentView:peer animated:YES];
    require(![peer window], "Equal-height selection skipped its fade");
    waitFor(^BOOL{ return [peer window] == window; }, "Equal-height pane was not installed");
    [window setContentSize:NSMakeSize(300, 240)];
    require(NSHeight([host frame]) == 210 && NSEqualSizes([peer frame].size, NSMakeSize(200, 180)) &&
            NSMaxY([peer frame]) == NSHeight([host bounds]), "Ordinary resize stretched or displaced the pane");
    NSRect work = [[window screen] visibleFrame];
    CGFloat top = NSMaxY([window frame]);
    [large setFrameSize:NSMakeSize(200, NSHeight(work) + 1)];
    [host setContentView:large animated:NO];
    require(NSMaxY([window frame]) == top && NSMinY([window frame]) == NSMinY(work),
            "Fitting an oversized pane moved the toolbar");
    [host setContentView:peer animated:NO];
    NSTextField *field = [[[NSTextField alloc] initWithFrame:NSMakeRect(4, 4, 100, 24)] autorelease];
    [peer addSubview:field];
    [field setDelegate:[[[VetoEditing alloc] init] autorelease]];
    [window makeFirstResponder:field];
    [host setContentView:small animated:YES];
    require([field currentEditor] && [host contentView] == peer, "An active editor could not veto navigation");
    [field setDelegate:nil];
    CGFloat beforeClose = NSHeight([window frame]);
    NSRect closedFrame = [window frame];
    closedFrame.size.height = NSHeight(initial);
    closedFrame.origin.y = NSMaxY([window frame]) - NSHeight(closedFrame);
    __block NSUInteger completed = 0;
    [host setContentView:small windowFrame:closedFrame animated:YES completion:^{
      require([small superview] == host, "Completion ran before the selected pane was installed");
      completed++;
    }];
    waitFor(^BOOL{ return NSHeight([window frame]) < beforeClose; }, "Pane did not begin shrinking");
    require(![small window], "Expected to close the window during its transition");
    [window close];
    require([small superview] == host, "Closing mid-transition lost the selected pane");
    require(completed == 1, "Closing mid-transition lost the selection completion");
    [window makeKeyAndOrderFront:nil];
    // Allow the compositor's activation configure to reach the reopened window.
    NSDate *settled = [NSDate dateWithTimeIntervalSinceNow:.25];
    waitFor(^BOOL{ return [settled timeIntervalSinceNow] <= 0; }, "Reopen did not settle");
    require(NSHeight([window frame]) == NSHeight(initial), "Reopening restored an intermediate pane height");
    require(completed == 1, "Reopening repeated the selection completion");
  }
  return 0;
}
