#import <AppKit/AppKit.h>
#include <fcntl.h>
#include <unistd.h>
#include <string.h>
#include <math.h>

@interface NSApplication (KeyboardAccess)
- (BOOL)isFullKeyboardAccessEnabled;
- (void)setFullKeyboardAccessEnabled:(BOOL)value;
@end

static void emit(NSDictionary *value)
{
    NSData *json=[NSJSONSerialization dataWithJSONObject:value options:0 error:nil];
    fwrite([json bytes],1,[json length],stdout);fputc('\n',stdout);fflush(stdout);
}

@interface LevelPaper : NSView {NSColor *paper;}
- (void)setPaper:(NSColor *)color;
@end
@implementation LevelPaper
- (BOOL)isFlipped{return YES;}
- (BOOL)isOpaque{return YES;}
- (void)setPaper:(NSColor *)color{[paper release];paper=[color retain];[self setNeedsDisplay:YES];}
- (void)drawRect:(NSRect)rect{[(paper?:[NSColor whiteColor]) set];NSRectFill(rect);}
- (void)dealloc{[paper release];[super dealloc];}
@end

@interface NSLevelIndicator (Qualification)
- (NSString *)accessibilityRole;
- (NSArray *)accessibilityActionNames;
- (BOOL)accessibilityIsAttributeSettable:(NSString *)name;
- (BOOL)isAccessibilityFocused;
@end
@interface LevelProbe : NSObject <NSWindowDelegate> {
    NSWindow *window;
    LevelPaper *paper;
    NSMutableArray *levels,*actions;
    NSTextField *entry,*next;
    NSMutableData *input;
    id initialKeyboard;
}
@end
@implementation LevelProbe
- (void)selected:(NSLevelIndicator *)sender
{
    NSDictionary *event=@{@"event":@"action",@"index":@([levels indexOfObjectIdenticalTo:sender]),
        @"value":@([sender doubleValue]),@"type":@([[NSApp currentEvent] type])};
    [actions addObject:event];emit(event);
}
- (NSDictionary *)info:(NSLevelIndicator *)view
{
    NSRect f=[view frame];NSLevelIndicatorCell *cell=[view cell];NSSize natural=[cell cellSizeForBounds:[view bounds]];
    NSMutableArray *ticks=[NSMutableArray array];
    for(NSInteger i=0;i<[view numberOfTickMarks];i++){
        NSRect r=[view rectOfTickMarkAtIndex:i];
        [ticks addObject:@{@"rect":@[@(r.origin.x),@(r.origin.y),@(r.size.width),@(r.size.height)],@"value":@([view tickMarkValueAtIndex:i])}];
    }
    return @{@"x":@(NSMinX(f)),@"y":@(NSMinY(f)),@"w":@(NSWidth(f)),@"h":@(NSHeight(f)),
      @"value":@([view doubleValue]),@"style":@([cell style]),@"enabled":@([view isEnabled]),
      @"minimum":@([view minValue]),@"maximum":@([view maxValue]),@"highlighted":@([cell isHighlighted]),
      @"focused":@([[view window] firstResponder]==view&&[[view window] isKeyWindow]),@"focusable":@([view acceptsFirstResponder]),
      @"flipped":@([view isFlipped]),@"hidden":@([view isHidden]),
      @"windowX":@((int)round([view convertPoint:[view bounds].origin toView:nil].x)),
      @"natural":@[@(natural.width),@(natural.height)],@"ticks":ticks,
      @"axRole":[view accessibilityRole]?:@"",@"axActions":[view accessibilityActionNames]?:@[],
      @"axValueSettable":@([view accessibilityIsAttributeSettable:NSAccessibilityValueAttribute]),
      @"identity":[NSString stringWithFormat:@"%p",view]};
}
- (void)state
{
    [window displayIfNeeded];[window flushWindow];
    NSMutableArray *controls=[NSMutableArray array];for(NSLevelIndicator *view in levels)[controls addObject:[self info:view]];
    NSResponder *first=[window firstResponder];
    NSString *focus=first==[entry currentEditor]||first==entry?@"entry":first==[next currentEditor]||first==next?@"next":
                    [levels containsObject:first]?@"level":@"other";
    emit(@{@"event":@"state",@"controls":controls,@"active":@([window isKeyWindow]),@"scale":@([window backingScaleFactor]),@"first":focus,@"actions":actions});
}
- (void)configure:(NSArray *)parts
{
    int slot=[parts[1] intValue],style=[parts[2] intValue];if(slot<0||slot>=[levels count])return;
    NSLevelIndicator *view=levels[slot];NSLevelIndicatorCell *cell=[view cell];
    int width=[parts[3] intValue],height=[parts[4] intValue],phase=[parts[14] intValue]&1;
    int x=24+(slot%2)*250,y=30+(slot/2)*41;
    if(((int)round([paper convertPoint:NSMakePoint(x,y) toView:nil].x)&1)!=phase)x++;
    [view setHidden:YES];[cell setImage:nil];[cell setLevelIndicatorStyle:style];
    [view setMinValue:[parts[5] doubleValue]];[view setMaxValue:[parts[6] doubleValue]];
    [view setWarningValue:[parts[8] doubleValue]];[view setCriticalValue:[parts[9] doubleValue]];
    [view setNumberOfTickMarks:[parts[10] intValue]];[view setNumberOfMajorTickMarks:[parts[11] intValue]];
    [view setTickMarkPosition:[parts[12] boolValue]?NSTickMarkAbove:NSTickMarkBelow];
    [cell setControlTint:[parts[15] boolValue]?NSGraphiteControlTint:NSBlueControlTint];
    [view setFrame:NSMakeRect(x,y,width,height)];[view setEnabled:YES];[view setDoubleValue:[parts[7] doubleValue]];
    [cell setHighlighted:[parts[13] boolValue]];[view setHidden:NO];[view setNeedsDisplay:YES];
}
- (void)restoreKeyboard
{
    NSUserDefaults *defaults=[NSUserDefaults standardUserDefaults];
    NSMutableDictionary *domain=[NSMutableDictionary dictionaryWithDictionary:[defaults persistentDomainForName:NSGlobalDomain]?:@{}];
    if(initialKeyboard)[domain setObject:initialKeyboard forKey:@"NSKeyboardUIMode"];else [domain removeObjectForKey:@"NSKeyboardUIMode"];
    [defaults setPersistentDomain:domain forName:NSGlobalDomain];[defaults synchronize];
}
- (void)wireKeyViews
{
    [entry setNextKeyView:levels[0]];[levels[0] setNextKeyView:next];[next setNextKeyView:entry];
}
- (void)handle:(NSString *)line
{
    NSLevelIndicator *view=levels[0];
    NSArray *parts=[line componentsSeparatedByString:@" "];
    if([line isEqual:@"state"]){[self state];return;}
    if([line isEqual:@"clear"]){for(NSLevelIndicator *v in levels)[v setHidden:YES];return;}
    if([line isEqual:@"quit"]){[self restoreKeyboard];[NSApp stop:nil];return;}
    if([line isEqual:@"focus-entry"]){[self wireKeyViews];[window makeFirstResponder:entry];}
    else if([line isEqual:@"full-keyboard"])[NSApp setFullKeyboardAccessEnabled:YES];
    else if([line isEqual:@"restore-keyboard"])[self restoreKeyboard];
    else if([line isEqual:@"natural"])[view sizeToFit];
    else if([line isEqual:@"reset-actions"])[actions removeAllObjects];
    else if([line isEqual:@"custom"]){
        NSImage *marker=[[[NSImage alloc] initWithSize:NSMakeSize(9,9)] autorelease];
        [marker lockFocus];[[NSColor magentaColor] set];NSRectFill(NSMakeRect(0,0,9,9));[marker unlockFocus];
        [[view cell] setLevelIndicatorStyle:NSRatingLevelIndicatorStyle];[[view cell] setImage:marker];
        [view setNumberOfTickMarks:0];[view setMinValue:0];[view setMaxValue:10];[view setDoubleValue:4];[view sizeToFit];
    }else if([parts[0] isEqual:@"paper"]&&parts.count==4){
        NSColor *color=[NSColor colorWithDeviceRed:[parts[1] doubleValue]/255. green:[parts[2] doubleValue]/255.
          blue:[parts[3] doubleValue]/255. alpha:1];[paper setPaper:color];[window setBackgroundColor:color];
    }else if([parts[0] isEqual:@"slot"]&&parts.count==16){[self configure:parts];}
    else if([parts[0] isEqual:@"enabled"]&&parts.count==2)[view setEnabled:[parts[1] boolValue]];
    else if([parts[0] isEqual:@"value"]&&parts.count==2)[view setDoubleValue:[parts[1] doubleValue]];
    else if([parts[0] isEqual:@"tracking"]&&parts.count==2){
        [view setContinuous:NO];[view sendActionOn:[parts[1] boolValue]?NSLeftMouseDownMask|NSLeftMouseDraggedMask|NSLeftMouseUpMask:NSLeftMouseUpMask];
    }
    [window displayIfNeeded];[window flushWindow];
}
- (void)poll:(NSTimer *)timer
{
    char buffer[4096];ssize_t count=read(STDIN_FILENO,buffer,sizeof(buffer));
    if(count==0){[self restoreKeyboard];[NSApp stop:nil];return;}
    if(count>0)[input appendBytes:buffer length:count];
    while(input.length){const char *bytes=input.bytes,*end=memchr(bytes,'\n',input.length);if(!end)break;
      NSUInteger n=end-bytes;NSString *line=[[[NSString alloc] initWithBytes:bytes length:n encoding:NSUTF8StringEncoding] autorelease];
      [input replaceBytesInRange:NSMakeRange(0,n+1) withBytes:NULL length:0];[self handle:line];}
}
- (void)open
{
    NSSize size=NSMakeSize(530,455);window=[[NSWindow alloc] initWithContentRect:NSMakeRect(0,0,size.width,size.height)
        styleMask:NSTitledWindowMask|NSClosableWindowMask backing:NSBackingStoreBuffered defer:NO];
    [window setTitle:@"Level Indicator Qualification GNUstep"];[window setDelegate:self];
    paper=[[[LevelPaper alloc] initWithFrame:NSMakeRect(0,0,size.width,size.height)] autorelease];[window setContentView:paper];
    levels=[NSMutableArray new];actions=[NSMutableArray new];
    for(int i=0;i<16;i++){
        NSLevelIndicator *view=[[NSLevelIndicator alloc] initWithFrame:NSMakeRect(24+(i%2)*250,30+(i/2)*41,120,17)];
        NSLevelIndicatorCell *cell=[[[NSLevelIndicatorCell alloc] initWithLevelIndicatorStyle:NSContinuousCapacityLevelIndicatorStyle] autorelease];
        [view setCell:cell];[view setTarget:self];[view setAction:@selector(selected:)];
        [view setToolTip:[NSString stringWithFormat:@"Qualification level %d",i]];[paper addSubview:view];[levels addObject:view];[view setHidden:i!=0];[view release];
    }
    entry=[[NSTextField alloc] initWithFrame:NSMakeRect(24,416,120,22)];[paper addSubview:entry];
    next=[[NSTextField alloc] initWithFrame:NSMakeRect(270,416,120,22)];[paper addSubview:next];
    [window setAutorecalculatesKeyViewLoop:NO];[self wireKeyViews];
    initialKeyboard=[[[[NSUserDefaults standardUserDefaults] persistentDomainForName:NSGlobalDomain] objectForKey:@"NSKeyboardUIMode"] retain];input=[NSMutableData new];fcntl(STDIN_FILENO,F_SETFL,fcntl(STDIN_FILENO,F_GETFL)|O_NONBLOCK);
    [NSTimer scheduledTimerWithTimeInterval:.02 target:self selector:@selector(poll:) userInfo:nil repeats:YES];
    [window center];[window makeKeyAndOrderFront:nil];[self wireKeyViews];[window makeFirstResponder:entry];
}
- (void)windowWillClose:(NSNotification *)note{[self restoreKeyboard];[NSApp stop:nil];}
@end
int main(void)
{
    NSAutoreleasePool *pool=[NSAutoreleasePool new];[NSApplication sharedApplication];LevelProbe *probe=[LevelProbe new];[probe open];[NSApp run];[pool drain];return 0;
}
