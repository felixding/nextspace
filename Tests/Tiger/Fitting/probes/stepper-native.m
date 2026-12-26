#import <AppKit/AppKit.h>
#include <fcntl.h>
#include <unistd.h>
#include <string.h>

static void emit(NSDictionary *value)
{
    NSData *json=[NSJSONSerialization dataWithJSONObject:value options:0 error:nil];
    fwrite([json bytes],1,[json length],stdout);fputc('\n',stdout);fflush(stdout);
}
static NSArray *sizeArray(NSSize s){return @[@(s.width),@(s.height)];}
@interface StepperPaper : NSView @end
@implementation StepperPaper
- (BOOL)isFlipped{return YES;}
- (BOOL)isOpaque{return YES;}
- (void)drawRect:(NSRect)r{[[NSColor whiteColor] set];NSRectFill(r);}
@end

@interface StepperProbe : NSObject <NSWindowDelegate> {
    NSWindow *window,*other;
    NSMutableArray *steppers;
    NSTextField *number,*entry;
    NSMutableData *input;
    NSInteger actions;
}
@end
@implementation StepperProbe
- (void)step:(NSStepper *)sender
{
    ++actions;
    if(sender==steppers[0])[number setDoubleValue:[sender doubleValue]];
    emit(@{@"event":@"action",@"index":@([steppers indexOfObjectIdenticalTo:sender]),
           @"value":@([sender doubleValue]),@"time":@([NSDate timeIntervalSinceReferenceDate]),@"actions":@(actions)});
}
- (NSDictionary *)info:(NSStepper *)view
{
    NSRect frame=[view frame];
    float delay=0,interval=0;
    [[view cell] getPeriodicDelay:&delay interval:&interval];
    return @{@"x":@(NSMinX(frame)),@"y":@(NSMinY(frame)),@"w":@(NSWidth(frame)),@"h":@(NSHeight(frame)),
        @"enabled":@([view isEnabled]),@"value":@([view doubleValue]),@"focusable":@([view acceptsFirstResponder]),@"flipped":@([view isFlipped]),
        @"natural":sizeArray([[view cell] cellSize]),@"constrained":sizeArray([[view cell] cellSizeForBounds:NSMakeRect(0,0,5,5)]),
        @"delay":@(delay),@"interval":@(interval),@"identity":[NSString stringWithFormat:@"%p",view]};
}
- (void)state
{
    NSMutableArray *controls=[NSMutableArray array];
    for(NSStepper *view in steppers)[controls addObject:[self info:view]];
    NSResponder *first=[window firstResponder];
    emit(@{@"event":@"state",@"controls":controls,@"actions":@(actions),@"number":@([number doubleValue]),
           @"active":@([window isKeyWindow]),@"first":first==[number currentEditor]||first==number?@"number":
            first==[entry currentEditor]||first==entry?@"entry":@"other",@"scale":@([window backingScaleFactor])});
}
- (void)handle:(NSString *)line
{
    if([line isEqual:@"state"]){[self state];return;}
    if([line isEqual:@"active"]){[other orderOut:nil];[window makeKeyAndOrderFront:nil];[window makeFirstResponder:number];}
    else if([line isEqual:@"inactive"]){[other makeKeyAndOrderFront:nil];[window display];}
    else if([line isEqual:@"quit"])[NSApp stop:nil];
    else if([line isEqual:@"focus-number"])[window makeFirstResponder:number];
    else{
        int index,enabled,repeat,wrap,width,height;double value;
        if(sscanf([line UTF8String],"set %d %lf %d %d %d",&index,&value,&enabled,&repeat,&wrap)==5&&index>=0&&index<[steppers count]){
            NSStepper *view=steppers[index];[view setEnabled:enabled];[view setAutorepeat:repeat];[view setValueWraps:wrap];
            [view setDoubleValue:value];[view sizeToFit];[view setNeedsDisplay:YES];
            if(index==0)[number setDoubleValue:value];
        }else if(sscanf([line UTF8String],"extend %d %d",&width,&height)==2){
            NSStepper *view=steppers[0];[view setFrameSize:NSMakeSize(width,height)];[view setNeedsDisplay:YES];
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
- (void)open
{
    NSSize size=NSMakeSize(400,300);
    window=[[NSWindow alloc] initWithContentRect:NSMakeRect(0,0,size.width,size.height)
        styleMask:NSTitledWindowMask|NSClosableWindowMask backing:NSBackingStoreBuffered defer:NO];
    [window setTitle:@"Stepper Qualification GNUstep"];[window setDelegate:self];
    StepperPaper *paper=[[[StepperPaper alloc] initWithFrame:NSMakeRect(0,0,size.width,size.height)] autorelease];[window setContentView:paper];
    [window setBackgroundColor:[NSColor whiteColor]];
    steppers=[NSMutableArray new];
    for(int i=0;i<3;i++)for(int tint=0;tint<2;tint++){
        NSStepper *view=[[NSStepper alloc] initWithFrame:NSMakeRect(40+tint*112,40+i*72,61,44)];
        [[view cell] setControlSize:i];[[view cell] setControlTint:tint?NSGraphiteControlTint:NSBlueControlTint];
        [view setMinValue:0];[view setMaxValue:10];[view setIncrement:2];[view setDoubleValue:4];
        [view setAutorepeat:YES];[view setValueWraps:YES];[view setTarget:self];[view setAction:@selector(step:)];
        [view setToolTip:[NSString stringWithFormat:@"Qualification stepper %d",i*2+tint]];
        [paper addSubview:view];[view sizeToFit];[steppers addObject:view];[view release];
    }
    number=[[NSTextField alloc] initWithFrame:NSMakeRect(264,40,92,23)];
    [number setDoubleValue:4];[number setToolTip:@"Stepper value"];[paper addSubview:number];
    entry=[[NSTextField alloc] initWithFrame:NSMakeRect(264,108,92,23)];
    [entry setToolTip:@"Next field"];[paper addSubview:entry];
    [number setNextKeyView:steppers[0]];[steppers[0] setNextKeyView:entry];[entry setNextKeyView:number];
    other=[[NSWindow alloc] initWithContentRect:NSMakeRect(32,32,80,50) styleMask:NSTitledWindowMask backing:NSBackingStoreBuffered defer:NO];
    [other setTitle:@"Inactive target"];
    input=[NSMutableData new];fcntl(STDIN_FILENO,F_SETFL,fcntl(STDIN_FILENO,F_GETFL)|O_NONBLOCK);
    [NSTimer scheduledTimerWithTimeInterval:.02 target:self selector:@selector(poll:) userInfo:nil repeats:YES];
    [window center];[window makeKeyAndOrderFront:nil];[window makeFirstResponder:number];
}
- (void)windowWillClose:(NSNotification *)note{[NSApp stop:nil];}
@end

int main(void)
{
    NSAutoreleasePool *pool=[NSAutoreleasePool new];[NSApplication sharedApplication];
    StepperProbe *probe=[StepperProbe new];[probe open];[NSApp run];[pool drain];return 0;
}
