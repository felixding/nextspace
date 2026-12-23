#import <AppKit/AppKit.h>
#import <Foundation/Foundation.h>
#include <fcntl.h>
#include <unistd.h>
#include <string.h>

static void emit(NSDictionary *value)
{
    NSData *json=[NSJSONSerialization dataWithJSONObject:value options:0 error:nil];
    fwrite([json bytes],1,[json length],stdout);fputc('\n',stdout);fflush(stdout);
}
static NSArray *rect(NSRect r){return @[@(NSMinX(r)),@(NSMinY(r)),@(NSWidth(r)),@(NSHeight(r))];}
@interface ScrollerApplication : NSApplication @end
@implementation ScrollerApplication
- (void)sendEvent:(NSEvent *)event
{
    if([event type]==NSKeyDown||[event type]==NSFlagsChanged)
        emit(@{@"event":@"key",@"code":@([event keyCode]),@"flags":@([event modifierFlags]),@"characters":[event characters]?:@"",@"type":@([event type])});
    [super sendEvent:event];
}
@end
@interface ScrollerPaper : NSView @end
@implementation ScrollerPaper
- (BOOL)isFlipped{return YES;}
- (BOOL)isOpaque{return YES;}
- (void)drawRect:(NSRect)r{[[NSColor whiteColor] set];NSRectFill(r);}
@end

@interface ScrollerProbe : NSObject <NSWindowDelegate> {
    NSWindow *window,*other;NSScroller *vertical,*horizontal;NSTextField *sink;NSMutableData *input;NSInteger actions;
}
@end
@implementation ScrollerProbe
- (void)action:(NSScroller *)view
{
    actions++;emit(@{@"event":@"action",@"orientation":view==vertical?@"v":@"h",@"part":@([view hitPart]),@"value":@([view floatValue]),@"actions":@(actions)});
}
- (NSDictionary *)info:(NSScroller *)view
{
    NSRect frame=[view frame];NSMutableArray *parts=[NSMutableArray array];
    for(int i=1;i<=6;i++)[parts addObject:rect([view rectForPart:i])];
    return @{@"x":@(NSMinX(frame)),@"y":@(NSMinY(frame)),@"w":@(NSWidth(frame)),@"h":@(NSHeight(frame)),
        @"enabled":@([view isEnabled]),@"value":@([view floatValue]),@"proportion":@([view knobProportion]),
        @"parts":parts,@"identity":[NSString stringWithFormat:@"%p",view]};
}
- (void)state
{
    emit(@{@"event":@"state",@"v":[self info:vertical],@"h":[self info:horizontal],@"actions":@(actions),
        @"active":@([window isKeyWindow]),@"scale":@([window backingScaleFactor]),@"command_key":[[NSUserDefaults standardUserDefaults] stringForKey:@"GSFirstCommandKey"]?:@"Alt_L",
        @"alternate_key":[[NSUserDefaults standardUserDefaults] stringForKey:@"GSFirstAlternateKey"]?:@"Super_L"});
}
- (void)handle:(NSString *)line
{
    if([line isEqual:@"state"]){[self state];return;}
    if([line isEqual:@"active"]){[other orderOut:nil];[window makeKeyAndOrderFront:nil];[window makeFirstResponder:sink];}
    else if([line isEqual:@"inactive"]){[other makeKeyAndOrderFront:nil];[window display];}
    else if([line isEqual:@"quit"])[NSApp stop:nil];
    else{
      char orientation=0;int length,enabled;double value,proportion;
      if(sscanf([line UTF8String],"set %c %d %lf %lf %d",&orientation,&length,&value,&proportion,&enabled)==5){
        NSScroller *view=orientation=='v'?vertical:horizontal;NSRect frame=[view frame];
        if(orientation=='v')frame.size=NSMakeSize(15,length);else frame.size=NSMakeSize(length,15);
        [view setFrame:frame];[view setFloatValue:value knobProportion:proportion];[view setEnabled:enabled];[view setNeedsDisplay:YES];
      }
    }
    [window displayIfNeeded];[window flushWindow];
}
- (void)poll:(NSTimer *)timer
{
    char buffer[1024];ssize_t count=read(STDIN_FILENO,buffer,sizeof(buffer));
    if(count==0){[NSApp stop:nil];return;}if(count>0)[input appendBytes:buffer length:count];
    while(input.length){const char *bytes=input.bytes,*end=memchr(bytes,'\n',input.length);if(!end)break;
      NSUInteger n=end-bytes;NSString *line=[[[NSString alloc] initWithBytes:bytes length:n encoding:NSUTF8StringEncoding] autorelease];
      [input replaceBytesInRange:NSMakeRange(0,n+1) withBytes:NULL length:0];[self handle:line];}
}
- (NSScroller *)newScroller:(NSRect)frame name:(NSString *)name paper:(NSView *)paper
{
    NSScroller *view=[[NSScroller alloc] initWithFrame:frame];[view setToolTip:name];[view setControlSize:NSRegularControlSize];
    [view setArrowsPosition:NSScrollerArrowsMaxEnd];[view setFloatValue:.25 knobProportion:.25];[view setEnabled:YES];
    [view setTarget:self];[view setAction:@selector(action:)];[paper addSubview:view];return view;
}
- (void)open
{
    NSSize size=NSMakeSize(520,315);window=[[NSWindow alloc] initWithContentRect:NSMakeRect(0,0,size.width,size.height)
        styleMask:NSTitledWindowMask|NSClosableWindowMask backing:NSBackingStoreBuffered defer:NO];
    [window setTitle:@"Scroller Qualification GNUstep"];[window setDelegate:self];
    ScrollerPaper *paper=[[[ScrollerPaper alloc] initWithFrame:NSMakeRect(0,0,size.width,size.height)] autorelease];[window setContentView:paper];
    [window setBackgroundColor:[NSColor whiteColor]];
    vertical=[self newScroller:NSMakeRect(40,40,15,180) name:@"Qualification vertical scroll bar" paper:paper];
    horizontal=[self newScroller:NSMakeRect(80,240,180,15) name:@"Qualification horizontal scroll bar" paper:paper];
    sink=[[NSTextField alloc] initWithFrame:NSMakeRect(330,265,160,22)];[paper addSubview:sink];
    other=[[NSWindow alloc] initWithContentRect:NSMakeRect(120,120,100,60) styleMask:NSTitledWindowMask backing:NSBackingStoreBuffered defer:NO];[other setTitle:@"Inactive scroll bar target"];
    input=[NSMutableData new];fcntl(STDIN_FILENO,F_SETFL,fcntl(STDIN_FILENO,F_GETFL)|O_NONBLOCK);
    [NSTimer scheduledTimerWithTimeInterval:.02 target:self selector:@selector(poll:) userInfo:nil repeats:YES];
    [window center];[window makeKeyAndOrderFront:nil];[window makeFirstResponder:sink];
}
- (void)windowWillClose:(NSNotification *)note{[NSApp stop:nil];}
@end
int main(void)
{
    NSAutoreleasePool *pool=[NSAutoreleasePool new];[ScrollerApplication sharedApplication];
    ScrollerProbe *probe=[ScrollerProbe new];[probe open];[NSApp run];[pool drain];return 0;
}
