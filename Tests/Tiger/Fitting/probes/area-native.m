#import <AppKit/AppKit.h>
#import <Foundation/Foundation.h>
#include <fcntl.h>
#include <unistd.h>
#include <string.h>

static void emit(NSDictionary *event)
{
    NSData *json=[NSJSONSerialization dataWithJSONObject:event options:0 error:nil];
    fwrite([json bytes],1,[json length],stdout);fputc('\n',stdout);fflush(stdout);
}
static NSArray *geometry(NSRect r)
{
    return @[@(NSMinX(r)),@(NSMinY(r)),@(NSWidth(r)),@(NSHeight(r))];
}
@interface AreaApplication : NSApplication @end
@implementation AreaApplication
- (void)sendEvent:(NSEvent *)event
{
    if([event type]==NSKeyDown||[event type]==NSFlagsChanged)
        emit(@{@"event":@"key",@"code":@([event keyCode]),@"flags":@([event modifierFlags]),
            @"characters":[event characters]?:@"",@"type":@([event type])});
    [super sendEvent:event];
}
@end
@interface AreaPaper : NSView @end
@implementation AreaPaper
- (BOOL)isFlipped{return YES;}
- (BOOL)isOpaque{return YES;}
- (void)drawRect:(NSRect)rect{[[NSColor colorWithDeviceWhite:236./255 alpha:1] set];NSRectFill(rect);}
@end

@interface AreaProbe : NSObject <NSWindowDelegate> {
    NSWindow *window,*other;NSScrollView *scroll;NSTextView *text;NSTextField *sink;NSMutableData *input;
}
@end
@implementation AreaProbe
- (void)state
{
    NSRect rect=[scroll frame];NSRange selection=[text selectedRange];
    emit(@{@"event":@"state",@"area":@{@"x":@(NSMinX(rect)),@"y":@(NSMinY(rect)),@"w":@(NSWidth(rect)),@"h":@(NSHeight(rect)),
        @"value":[text string],@"selection":@[@(selection.location),@(selection.length)],@"focused":@([window firstResponder]==text),
        @"clip":geometry([[scroll contentView] frame]),@"scroller":geometry([[scroll verticalScroller] frame]),
        @"scroll_y":@(NSMinY([[scroll contentView] bounds])),@"scroll_enabled":@([[scroll verticalScroller] isEnabled]),
        @"document_height":@(NSHeight([text frame])),@"identity":[NSString stringWithFormat:@"%p",text]},
        @"active":@([window isKeyWindow]),@"scale":@([window backingScaleFactor]),
        @"command_key":[[NSUserDefaults standardUserDefaults] stringForKey:@"GSFirstCommandKey"]?:@"Alt_L"});
}
- (void)replaceValue:(NSString *)value
{
    [window makeFirstResponder:sink];[text setString:value];[text setSelectedRange:NSMakeRange(0,0)];
    [[text layoutManager] ensureLayoutForTextContainer:[text textContainer]];
    [text scrollRangeToVisible:NSMakeRange(0,0)];[scroll reflectScrolledClipView:[scroll contentView]];
}
- (void)handle:(NSString *)line
{
    if([line isEqual:@"state"]){[self state];return;}
    if([line isEqual:@"active"]){[other orderOut:nil];[window makeKeyAndOrderFront:nil];[window makeFirstResponder:sink];}
    else if([line isEqual:@"inactive"]){[other makeKeyAndOrderFront:nil];[window display];}
    else if([line isEqual:@"focus-sink"])[window makeFirstResponder:sink];
    else if([line isEqual:@"reset"])[self replaceValue:@""];
    else if([line isEqual:@"short"])[self replaceValue:@"alpha beta\ngamma delta"];
    else if([line isEqual:@"long"]){
        NSMutableString *value=[NSMutableString string];
        for(int i=0;i<80;i++)[value appendFormat:@"Line %02d for scrolling\n",i];
        [self replaceValue:value];
    }
    else if([line isEqual:@"quit"])[NSApp stop:nil];
    [scroll setNeedsDisplay:YES];[window displayIfNeeded];[window flushWindow];
}
- (void)poll:(NSTimer *)timer
{
    char buffer[1024];ssize_t count=read(STDIN_FILENO,buffer,sizeof(buffer));
    if(count==0){[NSApp stop:nil];return;}if(count>0)[input appendBytes:buffer length:count];
    while(input.length){const char *bytes=input.bytes,*end=memchr(bytes,'\n',input.length);if(!end)break;NSUInteger n=end-bytes;
        NSString *line=[[[NSString alloc] initWithBytes:bytes length:n encoding:NSUTF8StringEncoding] autorelease];
        [input replaceBytesInRange:NSMakeRange(0,n+1) withBytes:NULL length:0];[self handle:line];}
}
- (void)open
{
    NSSize size=NSMakeSize(520,265);window=[[NSWindow alloc] initWithContentRect:NSMakeRect(0,0,size.width,size.height)
        styleMask:NSTitledWindowMask|NSClosableWindowMask backing:NSBackingStoreBuffered defer:NO];
    [window setTitle:@"Text Area Qualification GNUstep"];[window setDelegate:self];
    AreaPaper *paper=[[[AreaPaper alloc] initWithFrame:NSMakeRect(0,0,size.width,size.height)] autorelease];[window setContentView:paper];
    [window setBackgroundColor:[NSColor colorWithDeviceWhite:236./255 alpha:1]];
    scroll=[[NSScrollView alloc] initWithFrame:NSMakeRect(40,40,220,150)];
    [scroll setBorderType:NSBezelBorder];[scroll setHasVerticalScroller:YES];[scroll setHasHorizontalScroller:NO];[scroll setAutohidesScrollers:NO];
    text=[[NSTextView alloc] initWithFrame:[[scroll contentView] bounds]];[text setToolTip:@"Qualification text area"];
    [text setFont:[NSFont systemFontOfSize:13]];[text setRichText:NO];[text setAllowsUndo:YES];
    [text setBackgroundColor:[NSColor whiteColor]];[text setDrawsBackground:YES];[text setTextContainerInset:NSZeroSize];
    [text setVerticallyResizable:YES];[text setHorizontallyResizable:NO];[text setAutoresizingMask:NSViewWidthSizable];
    [[text textContainer] setWidthTracksTextView:YES];[scroll setDocumentView:text];[text setMinSize:[[scroll contentView] bounds].size];
    [paper addSubview:scroll];
    sink=[[NSTextField alloc] initWithFrame:NSMakeRect(40,220,160,22)];[sink setToolTip:@"Other field"];[paper addSubview:sink];
    other=[[NSWindow alloc] initWithContentRect:NSMakeRect(120,120,100,60) styleMask:NSTitledWindowMask backing:NSBackingStoreBuffered defer:NO];
    [other setTitle:@"Inactive text area target"];
    input=[NSMutableData new];fcntl(STDIN_FILENO,F_SETFL,fcntl(STDIN_FILENO,F_GETFL)|O_NONBLOCK);
    [NSTimer scheduledTimerWithTimeInterval:.02 target:self selector:@selector(poll:) userInfo:nil repeats:YES];
    [window center];[window makeKeyAndOrderFront:nil];[window makeFirstResponder:sink];
}
- (void)windowWillClose:(NSNotification *)note{[NSApp stop:nil];}
@end
int main(void)
{
    NSAutoreleasePool *pool=[NSAutoreleasePool new];[AreaApplication sharedApplication];
    NSMenu *main=[[NSMenu alloc] initWithTitle:@"Text Area Qualification"];NSMenuItem *item=[main addItemWithTitle:@"Edit" action:NULL keyEquivalent:@""];
    NSMenu *edit=[[NSMenu alloc] initWithTitle:@"Edit"];[main setSubmenu:edit forItem:item];[edit setAutoenablesItems:NO];
    for(NSArray *command in @[@[@"Undo",@"undo:",@"z"],@[@"Copy",@"copy:",@"c"],@[@"Paste",@"paste:",@"v"],@[@"Select All",@"selectAll:",@"a"]])
        [edit addItemWithTitle:command[0] action:NSSelectorFromString(command[1]) keyEquivalent:command[2]];
    [NSApp setMainMenu:main];AreaProbe *probe=[AreaProbe new];[probe open];[NSApp run];[pool drain];return 0;
}
