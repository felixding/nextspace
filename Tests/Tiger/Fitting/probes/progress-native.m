#import <AppKit/AppKit.h>
#include <fcntl.h>
#include <unistd.h>
#include <string.h>

@interface NSProgressIndicator (Qualification)
- (NSInteger)nxsProgressPhase;
- (BOOL)nxsProgressRunning;
- (NSString *)accessibilityRole;
- (id)accessibilityValue;
- (BOOL)accessibilityIsAttributeSettable:(NSString *)name;
@end

static void emit(NSDictionary *value)
{
    NSData *json=[NSJSONSerialization dataWithJSONObject:value options:0 error:nil];
    fwrite([json bytes],1,[json length],stdout);fputc('\n',stdout);fflush(stdout);
}
@interface ProgressPaper : NSView @end
@implementation ProgressPaper
- (BOOL)isFlipped{return YES;}
- (BOOL)isOpaque{return YES;}
- (void)drawRect:(NSRect)r{[[NSColor whiteColor] set];NSRectFill(r);}
@end

@interface ProgressProbe : NSObject <NSWindowDelegate> {
    NSWindow *window,*other;
    NSMutableArray *bars;
    NSButton *start,*stop;
    NSTextField *entry,*next;
    NSMutableData *input;
    NSInteger starts,stops;
}
@end
@implementation ProgressProbe
- (NSProgressIndicator *)firstBar {return bars[0];}
- (void)start:(id)sender
{
    NSProgressIndicator *bar=[self firstBar];
    [bar setAnimationDelay:.03];[bar startAnimation:self];
    ++starts;emit(@{@"event":@"start",@"count":@(starts)});
}
- (void)stop:(id)sender
{
    [[self firstBar] stopAnimation:self];
    ++stops;emit(@{@"event":@"stop",@"count":@(stops)});
}
- (NSDictionary *)rect:(NSView *)view
{
    NSRect f=[view frame];
    return @{@"x":@(NSMinX(f)),@"y":@(NSMinY(f)),@"w":@(NSWidth(f)),@"h":@(NSHeight(f))};
}
- (NSDictionary *)info:(NSProgressIndicator *)bar
{
    NSMutableDictionary *r=[NSMutableDictionary dictionaryWithDictionary:[self rect:bar]];
    r[@"value"]=@([bar doubleValue]);r[@"minimum"]=@([bar minValue]);r[@"maximum"]=@([bar maxValue]);
    r[@"hidden"]=@([bar isHidden]);r[@"indeterminate"]=@([bar isIndeterminate]);
    r[@"focusable"]=@([bar acceptsFirstResponder]);r[@"flipped"]=@([bar isFlipped]);
    r[@"delay"]=@([bar animationDelay]);r[@"phase"]=@([bar nxsProgressPhase]);r[@"running"]=@([bar nxsProgressRunning]);
    r[@"axRole"]=[bar accessibilityRole];
    r[@"axRoleKind"]=[[bar accessibilityRole] isEqual:NSAccessibilityBusyIndicatorRole]?@"busy":
        [[bar accessibilityRole] isEqual:NSAccessibilityProgressIndicatorRole]?@"progress":@"unknown";
    r[@"axValue"]=[bar accessibilityValue]?:[NSNull null];
    r[@"axSettable"]=@([bar accessibilityIsAttributeSettable:NSAccessibilityValueAttribute]);
    r[@"size"]=@([bar controlSize]);r[@"identity"]=[NSString stringWithFormat:@"%p",bar];
    r[@"spinning"]=@([bar style]==NSProgressIndicatorSpinningStyle);
    return r;
}
- (void)state
{
    NSMutableArray *controls=[NSMutableArray array];
    for(NSProgressIndicator *bar in bars)[controls addObject:[self info:bar]];
    NSResponder *first=[window firstResponder];
    NSString *focus=first==[entry currentEditor]||first==entry?@"entry":
                    first==[next currentEditor]||first==next?@"next":
                    first==start?@"start":first==stop?@"stop":
                    [first isKindOfClass:[NSProgressIndicator class]]?@"progress":@"other";
    emit(@{@"event":@"state",@"controls":controls,@"active":@([window isKeyWindow]),
           @"scale":@([window backingScaleFactor]),@"starts":@(starts),@"stops":@(stops),
           @"start":[self rect:start],@"stop":[self rect:stop],@"first":focus});
}
- (void)configure:(NSProgressIndicator *)bar size:(int)size tint:(int)tint
             busy:(BOOL)busy fraction:(double)fraction phase:(int)phase
             width:(int)width height:(int)height spinning:(BOOL)spinning
{
    [bar stopAnimation:self];[bar setHidden:NO];
    [bar setStyle:spinning?NSProgressIndicatorSpinningStyle:NSProgressIndicatorBarStyle];
    [bar setControlSize:size];[bar setFrameSize:NSMakeSize(width,height)];
    [bar sizeToFit];
    int naturalHeight=spinning?(size==NSRegularControlSize?32:16):(size==NSSmallControlSize?12:20);
    NSSize natural=NSMakeSize(spinning?naturalHeight:width,naturalHeight);
    NSAssert(NSEqualSizes([bar frame].size,natural),@"Incorrect native sizeToFit");
    [bar setFrameSize:NSMakeSize(width,height)];
    [bar setControlTint:tint?NSGraphiteControlTint:NSBlueControlTint];
    [bar setDisplayedWhenStopped:YES];[bar setAnimationDelay:120.];
    [bar setIndeterminate:busy];[bar setMinValue:0];[bar setMaxValue:100];
    [bar setDoubleValue:fraction*100];
    int period=spinning?12:busy?32:16,current=(int)[bar nxsProgressPhase];
    int steps=(phase-current%period+period)%period;
    if(current!=phase&&!steps)steps=period;
    for(int count=0;count<steps;count++)[bar animate:self];
    [bar setNeedsDisplay:YES];
}
- (void)handle:(NSString *)line
{
    NSProgressIndicator *bar=[self firstBar];
    if([line isEqual:@"state"]){[window displayIfNeeded];[window flushWindow];[self state];return;}
    if([line isEqual:@"clear"]){
        for(NSProgressIndicator *view in bars){[view stopAnimation:self];[view setHidden:YES];}
        return;
    }
    if([line isEqual:@"active"]){[other orderOut:nil];[window makeKeyAndOrderFront:nil];[window makeFirstResponder:entry];}
    else if([line isEqual:@"inactive"]){[other makeKeyAndOrderFront:nil];[window display];}
    else if([line isEqual:@"focus-entry"])[window makeFirstResponder:entry];
    else if([line isEqual:@"quit"])[NSApp stop:nil];
    else if([line isEqual:@"hide-stopped"])[bar setDisplayedWhenStopped:NO];
    else if([line isEqual:@"show-stopped"])[bar setDisplayedWhenStopped:YES];
    else{
        int index,size,tint,busy,phase,width,height,spinning;double fraction,value,lo,hi;
        if(sscanf([line UTF8String],"slot %d %d %d %d %lf %d %d %d %d",&index,&size,&tint,&busy,&fraction,&phase,&width,&height,&spinning)==9&&index>=0&&index<[bars count]){
            [self configure:bars[index] size:size tint:tint busy:busy fraction:fraction phase:phase
                width:width height:height spinning:spinning];
            return;
        }
        if(sscanf([line UTF8String],"value %lf",&value)==1)[bar setDoubleValue:value];
        else if(sscanf([line UTF8String],"range %lf %lf",&lo,&hi)==2){[bar setMinValue:lo];[bar setMaxValue:hi];}
        else if(sscanf([line UTF8String],"mode %d",&busy)==1)[bar setIndeterminate:busy];
    }
    [window displayIfNeeded];[window flushWindow];
}
- (void)poll:(NSTimer *)timer
{
    char buffer[2048];ssize_t count=read(STDIN_FILENO,buffer,sizeof(buffer));
    if(count==0){[NSApp stop:nil];return;}if(count>0)[input appendBytes:buffer length:count];
    while(input.length){const char *bytes=input.bytes,*end=memchr(bytes,'\n',input.length);if(!end)break;
      NSUInteger n=end-bytes;NSString *line=[[[NSString alloc] initWithBytes:bytes length:n encoding:NSUTF8StringEncoding] autorelease];
      [input replaceBytesInRange:NSMakeRange(0,n+1) withBytes:NULL length:0];[self handle:line];}
}
- (NSButton *)button:(NSString *)title action:(SEL)action x:(CGFloat)x paper:(NSView *)paper
{
    NSButton *button=[[NSButton alloc] initWithFrame:NSMakeRect(x,378,80,26)];
    [button setTitle:title];[button setBezelStyle:NSRoundedBezelStyle];[button setTarget:self];[button setAction:action];
    [paper addSubview:button];return button;
}
- (void)open
{
    NSSize size=NSMakeSize(512,420);
    window=[[NSWindow alloc] initWithContentRect:NSMakeRect(0,0,size.width,size.height)
        styleMask:NSTitledWindowMask|NSClosableWindowMask backing:NSBackingStoreBuffered defer:NO];
    [window setTitle:@"Progress Qualification GNUstep"];[window setDelegate:self];[window setBackgroundColor:[NSColor whiteColor]];
    ProgressPaper *paper=[[[ProgressPaper alloc] initWithFrame:NSMakeRect(0,0,size.width,size.height)] autorelease];[window setContentView:paper];
    bars=[NSMutableArray new];
    for(int i=0;i<16;i++){
        NSRect frame=NSMakeRect(32+(i%2)*240,40+(i/2)*36,212,29);
        NSProgressIndicator *bar=[[NSProgressIndicator alloc] initWithFrame:frame];
        NSAssert(NSEqualRects(frame,[bar frame]),@"Native initializer changed the requested allocation");
        [bar setControlSize:NSRegularControlSize];[bar setStyle:NSProgressIndicatorBarStyle];
        NSAssert(NSEqualRects(frame,[bar frame]),@"Original size and style setters preserve the frame");
        [bar sizeToFit];[bar setIndeterminate:NO];
        [bar setToolTip:[NSString stringWithFormat:@"Qualification progress %d",i]];[paper addSubview:bar];
        [bar setHidden:i!=0];[bars addObject:bar];[bar release];
    }
    entry=[[NSTextField alloc] initWithFrame:NSMakeRect(32,378,125,23)];[paper addSubview:entry];
    start=[self button:@"Start" action:@selector(start:) x:170 paper:paper];
    stop=[self button:@"Stop" action:@selector(stop:) x:260 paper:paper];
    next=[[NSTextField alloc] initWithFrame:NSMakeRect(350,378,125,23)];[paper addSubview:next];
    [entry setNextKeyView:bars[0]];[bars[0] setNextKeyView:next];[next setNextKeyView:entry];
    other=[[NSWindow alloc] initWithContentRect:NSMakeRect(32,32,80,50)
        styleMask:NSTitledWindowMask backing:NSBackingStoreBuffered defer:NO];[other setTitle:@"Inactive progress target"];
    input=[NSMutableData new];fcntl(STDIN_FILENO,F_SETFL,fcntl(STDIN_FILENO,F_GETFL)|O_NONBLOCK);
    [NSTimer scheduledTimerWithTimeInterval:.02 target:self selector:@selector(poll:) userInfo:nil repeats:YES];
    [window center];[window makeKeyAndOrderFront:nil];[window makeFirstResponder:entry];
}
- (void)windowWillClose:(NSNotification *)note{[NSApp stop:nil];}
@end

int main(void)
{
    NSAutoreleasePool *pool=[NSAutoreleasePool new];[NSApplication sharedApplication];
    ProgressProbe *probe=[ProgressProbe new];[probe open];[NSApp run];[pool drain];return 0;
}
