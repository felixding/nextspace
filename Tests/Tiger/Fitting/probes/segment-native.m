#import <AppKit/AppKit.h>
#include <fcntl.h>
#include <unistd.h>

@interface NSApplication (KeyboardAccess)
- (BOOL)isFullKeyboardAccessEnabled;
- (void)setFullKeyboardAccessEnabled:(BOOL)value;
@end
@interface NSSegmentedControl (Services)
- (NSInteger)nxsKeySegment;
- (NSRect)nxsSegmentRect:(NSInteger)index;
- (id)accessibilityAttributeValue:(NSString *)attribute;
@end
static void emit(NSDictionary *value)
{
    NSData *bytes=[NSJSONSerialization dataWithJSONObject:value options:0 error:NULL];
    fwrite([bytes bytes],1,[bytes length],stdout);fputc('\n',stdout);fflush(stdout);
}
@interface SegmentBacking : NSView
@end
@implementation SegmentBacking
- (BOOL)isFlipped {return YES;}
- (BOOL)isOpaque {return YES;}
- (void)drawRect:(NSRect)rect {[[NSColor colorWithDeviceWhite:230./255 alpha:1] set];NSRectFill(rect);}
@end

@interface SegmentProbe : NSObject <NSWindowDelegate> {
    NSWindow *window,*other;NSSegmentedControl *segments;NSTextField *entry;
    NSMutableData *input;NSInteger actions;id initialKeyboard;BOOL captions;
}
- (void)open;
@end
@implementation SegmentProbe
- (void)changed:(NSSegmentedControl *)sender
{
    actions++;emit(@{@"event":@"action",@"selected":@([sender selectedSegment]),@"actions":@(actions)});
}
- (void)state
{
    NSRect r=[segments frame];NSMutableArray *widths=[NSMutableArray array];NSMutableArray *states=[NSMutableArray array];
    for(int i=0;i<3;i++){
        [widths addObject:@(NSWidth([segments nxsSegmentRect:i]))];[states addObject:@([segments isSelectedForSegment:i])];
    }
    emit(@{@"event":@"state",@"actions":@(actions),@"selected":@([segments selectedSegment]),
       @"captioned":@(captions),@"scale":@([window backingScaleFactor]),@"active":@([window isKeyWindow]),
       @"segment":@{@"x":@(r.origin.x),@"y":@(r.origin.y),@"w":@(r.size.width),@"h":@(r.size.height),
       @"widths":widths,@"states":states,@"key":@([segments nxsKeySegment]),@"enabled":@([segments isEnabled]),
       @"focused":@([window firstResponder]==segments),@"identity":[NSString stringWithFormat:@"%p",segments]}});
}
- (void)restoreKeyboard
{
    NSUserDefaults *defaults=[NSUserDefaults standardUserDefaults];
    NSMutableDictionary *domain=[NSMutableDictionary dictionaryWithDictionary:[defaults persistentDomainForName:NSGlobalDomain]?:@{}];
    if(initialKeyboard)[domain setObject:initialKeyboard forKey:@"NSKeyboardUIMode"];else [domain removeObjectForKey:@"NSKeyboardUIMode"];
    [defaults setPersistentDomain:domain forName:NSGlobalDomain];[defaults synchronize];
}
- (void)handle:(NSString *)line
{
    if([line isEqual:@"state"]){[self state];return;}
    if([line hasPrefix:@"select-"])[segments setSelectedSegment:[[line substringFromIndex:7] intValue]];
    else if([line isEqual:@"focus-entry"])[window makeFirstResponder:entry];
    else if([line isEqual:@"disabled"])[segments setEnabled:NO];
    else if([line isEqual:@"enabled"])[segments setEnabled:YES];
    else if([line isEqual:@"inactive"]){[other makeKeyAndOrderFront:nil];[window display];}
    else if([line isEqual:@"active"]){[other orderOut:nil];[window makeKeyAndOrderFront:nil];[window makeFirstResponder:entry];}
    else if([line isEqual:@"captions"]||[line isEqual:@"blank"]){
        captions=[line isEqual:@"captions"];
        NSArray *titles=@[@"One",@"Two",@"Three"];
        for(int i=0;i<3;i++)[segments setLabel:captions?titles[i]:@"" forSegment:i];
    }else if([line isEqual:@"momentary"])[(NSSegmentedCell *)[segments cell] setTrackingMode:NSSegmentSwitchTrackingMomentary];
    else if([line isEqual:@"tracking-one"])[(NSSegmentedCell *)[segments cell] setTrackingMode:NSSegmentSwitchTrackingSelectOne];
    else if([line isEqual:@"full-keyboard"])[NSApp setFullKeyboardAccessEnabled:YES];
    else if([line isEqual:@"restore-keyboard"])[self restoreKeyboard];
    else if([line isEqual:@"ax"]){
        emit(@{@"event":@"ax",@"role":[segments accessibilityAttributeValue:NSAccessibilityRoleAttribute]?:@"",
          @"value":[segments accessibilityAttributeValue:NSAccessibilityValueAttribute]?:[NSNull null]});
    }else if([line isEqual:@"quit"]){[self restoreKeyboard];[NSApp stop:nil];}
    [segments setNeedsDisplay:YES];[window displayIfNeeded];[window flushWindow];
}
- (void)poll:(NSTimer *)timer
{
    char buffer[1024];ssize_t count=read(STDIN_FILENO,buffer,sizeof(buffer));
    if(count==0){[self restoreKeyboard];[NSApp stop:nil];return;}if(count>0)[input appendBytes:buffer length:count];
    for(;;){const char *bytes=[input bytes];NSUInteger length=[input length];const char *end=memchr(bytes,'\n',length);if(!end)break;
        NSUInteger n=end-bytes;NSString *line=[[[NSString alloc] initWithBytes:bytes length:n encoding:NSUTF8StringEncoding] autorelease];
        [input replaceBytesInRange:NSMakeRange(0,n+1) withBytes:NULL length:0];[self handle:line];}
}
- (void)open
{
    initialKeyboard=[[[[NSUserDefaults standardUserDefaults] persistentDomainForName:NSGlobalDomain] objectForKey:@"NSKeyboardUIMode"] retain];
    NSSize size=NSMakeSize(470,190);
    window=[[NSWindow alloc] initWithContentRect:NSMakeRect(0,0,size.width,size.height)
       styleMask:NSTitledWindowMask|NSClosableWindowMask backing:NSBackingStoreBuffered defer:NO];
    [window setTitle:@"Segment Qualification GNUstep"];[window setDelegate:self];
    [window setBackgroundColor:[NSColor colorWithDeviceWhite:230./255 alpha:1]];
    SegmentBacking *backing=[[[SegmentBacking alloc] initWithFrame:NSMakeRect(0,0,size.width,size.height)] autorelease];
    [window setContentView:backing];
    segments=[[NSSegmentedControl alloc] initWithFrame:NSMakeRect(40,60,192,24)];
    [segments setSegmentCount:3];[[segments cell] setControlSize:NSControlSizeRegular];
    for(int i=0;i<3;i++){[segments setWidth:64 forSegment:i];[segments setLabel:@"" forSegment:i];}
    [backing addSubview:segments];[segments sizeToFit];[segments setSelectedSegment:-1];
    [segments setTarget:self];[segments setAction:@selector(changed:)];
    entry=[[NSTextField alloc] initWithFrame:NSMakeRect(40,130,180,24)];[entry setStringValue:@"Other input"];[backing addSubview:entry];
    [entry setNextKeyView:segments];[segments setNextKeyView:entry];
    other=[[NSWindow alloc] initWithContentRect:NSMakeRect(80,80,100,60) styleMask:NSTitledWindowMask backing:NSBackingStoreBuffered defer:NO];
    [other setTitle:@"Inactive segment target"];
    input=[NSMutableData new];fcntl(STDIN_FILENO,F_SETFL,fcntl(STDIN_FILENO,F_GETFL)|O_NONBLOCK);
    [NSTimer scheduledTimerWithTimeInterval:.02 target:self selector:@selector(poll:) userInfo:nil repeats:YES];
    [window center];[window makeKeyAndOrderFront:nil];[window makeFirstResponder:entry];
}
- (void)windowWillClose:(NSNotification *)note {[self restoreKeyboard];[NSApp stop:nil];}
@end
int main(void){NSAutoreleasePool *pool=[NSAutoreleasePool new];[NSApplication sharedApplication];SegmentProbe *probe=[SegmentProbe new];[probe open];[NSApp run];[pool drain];return 0;}
