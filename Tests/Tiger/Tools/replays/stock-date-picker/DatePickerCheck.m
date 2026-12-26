#import <AppKit/AppKit.h>
#import <ApplicationServices/ApplicationServices.h>
#include <objc/objc-runtime.h>
#include <stdio.h>

/* Reference-only executable for the original 10.4.5 SDK.  All controls are
 * stock AppKit instances. The named image page isolates drawing primitives
 * for measurement inside the reference guest. */
enum { CanvasWidth = 804, CanvasHeight = 544 };

@interface NSDatePickerCell (DatePickerReference)
- (NSRect)frame;
- (int)element;
- (NSString *)dateFormat;
@end

@interface DatePaper : NSView {
    int paper;
}
- (void)setPaper:(int)value;
@end

@implementation DatePaper
- (BOOL)isFlipped { return YES; }
- (BOOL)isOpaque { return YES; }
- (void)setPaper:(int)value { paper=value; [self setNeedsDisplay:YES]; }
- (void)drawRect:(NSRect)rect
{
    NSColor *white=[NSColor whiteColor], *dark=[NSColor blackColor];
    NSColor *neutral=[NSColor colorWithDeviceWhite:237./255. alpha:1.];
    NSColor *blue=[NSColor colorWithDeviceRed:79./255. green:122./255. blue:166./255. alpha:1.];
    NSColor *pale=[NSColor colorWithDeviceRed:207./255. green:224./255. blue:241./255. alpha:1.];
    [(paper==1?dark:paper==2?neutral:paper==3?blue:paper==4?pale:white) set];
    NSRectFill([self bounds]);
}
@end

/* Submit the same NSImage draw used by the stock analog picker. The
 * integer view allocation lets the original sampler expose half-point edges. */
@interface DateReferenceImage : NSView {
    NSImage *image;
    NSPoint origin;
}
- (id)initWithFrame:(NSRect)frame image:(NSImage *)material origin:(NSPoint)point;
@end

@implementation DateReferenceImage
- (id)initWithFrame:(NSRect)frame image:(NSImage *)material origin:(NSPoint)point
{
    if((self=[super initWithFrame:frame])){
        image=[material retain]; origin=point;
    }
    return self;
}
- (void)drawRect:(NSRect)region
{
    NSSize size=[image size];
    [image drawAtPoint:origin fromRect:NSMakeRect(0.,0.,size.width,size.height)
             operation:NSCompositeSourceOver fraction:1.];
}
- (void)dealloc { [image release]; [super dealloc]; }
@end

/* Compare single fills, batched fills, and overlapping batched fills
 * over the full set of device gray levels. */
@interface DateRectangleCoverage : NSView
@end

@implementation DateRectangleCoverage
- (BOOL)isFlipped { return YES; }
- (void)drawRect:(NSRect)region
{
    CGContextRef context=(CGContextRef)[[NSGraphicsContext currentContext] graphicsPort];
    int level;
    for(level=0;level<256;level++){
        int x=(level%16)*23,y=(level/16)*8;
        CGContextSetGrayFillColor(context,level/255.,1.);
        CGContextFillRect(context,CGRectMake(x,y,22,7));
        CGRect first=CGRectMake(x+1.5,y+1,3,5);
        CGRect second[2]={CGRectMake(x+7.5,y+1,3,5),CGRectMake(x+16.5,y+1,3,5)};
        CGRect last[2]={CGRectMake(x+13,y+1,3.5,2),CGRectMake(x+20,y+1,1,2)};
        CGRect larger[4]={CGRectMake(x+13,y+4,3.5,2),CGRectMake(x+20,y+4,1,2),
            CGRectMake(x+13,y,1,1),CGRectMake(x+20,y,1,1)};
        CGContextSetGrayFillColor(context,205./255.,1.);
        CGContextFillRect(context,first);
        CGContextFillRects(context,second,2);
        CGContextSetGrayFillColor(context,220./255.,1.);
        CGContextFillRects(context,last,2);
        CGContextFillRects(context,larger,4);
    }
}
@end

static NSDate *fixtureDate(int hour,int minute,int second)
{
    return [NSCalendarDate dateWithYear:2006 month:2 day:14 hour:hour minute:minute
        second:second timeZone:[NSTimeZone timeZoneForSecondsFromGMT:0]];
}

static const char *string(NSString *value) { return value?[value UTF8String]:""; }

static void logGeometry(NSDatePicker *view)
{
    NSDatePickerCell *cell=[view cell];
    NSSize size=[cell cellSize]; NSRect rect=[view frame];
    NSFont *font=[view font];
    printf("picker %d style %d elements %u mode %d frame %.3f %.3f %.3f %.3f natural %.3f %.3f "
           "enabled %d editable %d background %d bezel %d border %d flipped %d focusable %d font %s %.2f "
           "time %.3f range %.3f locale %s zone %s\n",
           [view tag],[view datePickerStyle],[view datePickerElements],[view datePickerMode],
           rect.origin.x,rect.origin.y,rect.size.width,rect.size.height,size.width,size.height,
           [view isEnabled],[cell isEditable],[view drawsBackground],[view isBezeled],[view isBordered],
           [view isFlipped],[view acceptsFirstResponder],string([font fontName]),[font pointSize],
           [[view dateValue] timeIntervalSinceReferenceDate],[view timeInterval],
           string([[view locale] localeIdentifier]),string([[view timeZone] name]));
    if([view datePickerStyle]==NSTextFieldAndStepperDatePickerStyle){
        id fields=nil;
        object_getInstanceVariable(cell,"_reserved2",(void **)&fields);
        NSEnumerator *enumerator=[fields objectEnumerator]; id field;
        while((field=[enumerator nextObject])){
            NSRect f=[field frame];
            printf("part %d %d %.3f %.3f %.3f %.3f %s \"%s\"\n",[view tag],[field element],
                f.origin.x,f.origin.y,f.size.width,f.size.height,string([field dateFormat]),string([field stringValue]));
        }
    }
    NSArray *attributes=[cell accessibilityAttributeNames];
    NSEnumerator *enumerator=[attributes objectEnumerator];NSString *attribute;
    while((attribute=[enumerator nextObject])){
        if([attribute isEqualToString:@"AXRole"]||[attribute isEqualToString:@"AXValue"]||
           [attribute isEqualToString:@"AXMinValue"]||[attribute isEqualToString:@"AXMaxValue"]||
           [attribute isEqualToString:@"AXDateTimeComponents"]){
            id value=[cell accessibilityAttributeValue:attribute];
            printf("ax %d %s %s %d\n",[view tag],string(attribute),string([value description]),
                   [cell accessibilityIsAttributeSettable:attribute]);
        }
    }
    printf("services %d menu %d actions %s\n",[view tag],[view menu]!=nil,
           string([[cell accessibilityActionNames] description]));
}

@interface DateCheck : NSObject {
    NSWindow *window;
    DatePaper *paper;
    NSMutableArray *items;
    int currentPage,paperVariant;
    NSControlTint tint;
}
- (void)showPage:(int)page;
- (void)changePage:(id)sender;
- (void)changePaper:(id)sender;
- (void)changed:(NSDatePicker *)sender;
@end

@implementation DateCheck
- (void)changed:(NSDatePicker *)sender
{
    printf("action %d event %d date %.3f interval %.3f\n",[sender tag],[[NSApp currentEvent] type],
        [[sender dateValue] timeIntervalSinceReferenceDate],[sender timeInterval]);
    fflush(stdout);
}
- (void)contextAction:(id)sender
{
    printf("custom menu action %s\n",string([sender title]));fflush(stdout);
}
- (void)datePickerCell:(NSDatePickerCell *)cell validateProposedDateValue:(NSDate **)value timeInterval:(NSTimeInterval *)interval
{
    printf("delegate %d proposed %.3f interval %.3f\n",[(NSControl *)[cell controlView] tag],
        [*value timeIntervalSinceReferenceDate],*interval);
    fflush(stdout);
}
- (NSDatePicker *)picker:(int)tag frame:(NSRect)frame style:(NSDatePickerStyle)style flags:(unsigned)flags
    locale:(NSString *)locale zone:(int)zone enabled:(BOOL)enabled controlSize:(NSControlSize)size
{
    NSDatePicker *view=[[NSDatePicker alloc] initWithFrame:frame];
    [view setTag:tag]; [view setDatePickerStyle:style]; [view setDatePickerElements:flags];
    NSLocale *language=[[NSLocale alloc] initWithLocaleIdentifier:locale];
    [view setLocale:language]; [language release];
    [view setTimeZone:[NSTimeZone timeZoneForSecondsFromGMT:zone]];
    NSCalendar *calendar=[[NSCalendar alloc] initWithCalendarIdentifier:NSGregorianCalendar];
    [view setCalendar:calendar]; [calendar release];
    [[view cell] setControlSize:size]; [[view cell] setControlTint:tint];
    [view setFont:[NSFont systemFontOfSize:[NSFont systemFontSizeForControlSize:size]]];
    [view setDateValue:fixtureDate(10,21,34)]; [view setEnabled:enabled];
    [view setTarget:self]; [view setAction:@selector(changed:)];
    [paper addSubview:view]; [items addObject:view]; [view release];
    return view;
}
- (void)addReferenceImage:(NSString *)name at:(NSPoint)point
{
    NSImage *image=[NSImage imageNamed:name]; NSSize size=[image size];
    NSImageView *view=[[NSImageView alloc] initWithFrame:NSMakeRect(point.x,point.y,size.width,size.height)];
    [view setImageFrameStyle:NSImageFrameNone]; [view setImageScaling:NSScaleNone];
    [view setImage:image]; [paper addSubview:view]; [items addObject:view]; [view release];
    printf("material %s %.1f %.1f %.1f %.1f\n",string(name),point.x,point.y,size.width,size.height);
}
- (void)addPhaseImage:(NSString *)name at:(NSPoint)point drawingOrigin:(NSPoint)origin
{
    NSImage *image=[NSImage imageNamed:name]; NSSize size=[image size];
    NSRect frame=NSMakeRect(point.x,point.y,size.width+4.,size.height+4.);
    DateReferenceImage *view=[[DateReferenceImage alloc] initWithFrame:frame image:image origin:origin];
    [paper addSubview:view]; [items addObject:view]; [view release];
}
- (void)showPage:(int)page
{
    NSEnumerator *enumerator=[items objectEnumerator]; NSView *old;
    [window makeFirstResponder:nil];
    while((old=[enumerator nextObject])) [old removeFromSuperview];
    [items removeAllObjects]; currentPage=page;
    [window setTitle:[NSString stringWithFormat:@"Tiger NSDatePicker reference page %d paper %d",page,paperVariant]];
    printf("page %d paper %d window %.1f %.1f %.1f %.1f\n",page,paperVariant,
        [window frame].origin.x,[window frame].origin.y,[window frame].size.width,[window frame].size.height);
    const unsigned date=NSYearMonthDayDatePickerElementFlag;
    const unsigned month=NSYearMonthDatePickerElementFlag;
    const unsigned time=NSHourMinuteSecondDatePickerElementFlag;
    const unsigned minutes=NSHourMinuteDatePickerElementFlag;
    if(page==0){
        const unsigned flags[]={date,month,time,minutes,time|NSTimeZoneDatePickerElementFlag,
            date|time,date|NSEraDatePickerElementFlag,date|time|NSTimeZoneDatePickerElementFlag};
        int row,col;
        for(row=0;row<8;++row)for(col=0;col<2;++col){
            int x=24+col*396,y=22+row*42;
            NSDatePicker *view=[self picker:100+row*2+col frame:NSMakeRect(x,y,350,28)
                style:NSTextFieldAndStepperDatePickerStyle flags:flags[row] locale:@"en_US" zone:0
                enabled:col==0 controlSize:NSRegularControlSize];
            [view setDrawsBackground:YES]; [view setBackgroundColor:[NSColor whiteColor]];
        }
        for(col=0;col<3;col++){
            [self picker:180+col frame:NSMakeRect(24+col*197,384,185,30)
                style:NSTextFieldAndStepperDatePickerStyle flags:date|time
                locale:col==0?@"en_US":col==1?@"de_DE":@"ja_JP" zone:col==2?9*3600:-8*3600
                enabled:YES controlSize:col];
        }
        NSDatePicker *unbordered=[self picker:190 frame:NSMakeRect(24,438,280,28)
            style:NSTextFieldAndStepperDatePickerStyle flags:date locale:@"en_US" zone:0 enabled:YES controlSize:0];
        [unbordered setBezeled:NO]; [unbordered setDrawsBackground:NO];
        NSDatePicker *unsupported=[self picker:191 frame:NSMakeRect(320,438,280,28)
            style:(NSDatePickerStyle)2 flags:date locale:@"en_US" zone:0 enabled:YES controlSize:0];
        printf("requested style 2 returned %d\n",[unsupported datePickerStyle]);
    }else if(page==1||page==2){
        const int sizes[]={139,122,277};const int xs[]={24,205,366};
        const unsigned flags[]={date,time,date|time};
        int row,col;
        for(row=0;row<2;row++)for(col=0;col<3;col++){
            NSDatePicker *view=[self picker:200+row*3+col frame:NSMakeRect(xs[col],24+row*168,sizes[col],148)
              style:NSClockAndCalendarDatePickerStyle flags:flags[col] locale:@"en_US" zone:0
              enabled:row==0 controlSize:NSRegularControlSize];
            if(page==2){[view setDatePickerMode:NSRangeDateMode];[view setTimeInterval:3*24*3600];
              [view setDateValue:fixtureDate(22,45,6)];[view setDrawsBackground:YES];[view setBackgroundColor:[NSColor whiteColor]];}
            if(col==1)[view setFrameSize:NSMakeSize(122,123)];
        }
        NSDatePicker *other=[self picker:250 frame:NSMakeRect(24,372,139,148)
            style:NSClockAndCalendarDatePickerStyle flags:month locale:@"de_DE" zone:3600 enabled:YES controlSize:NSRegularControlSize];
        [other setBezeled:NO];
        NSDatePicker *clock=[self picker:251 frame:NSMakeRect(205,372,122,123)
            style:NSClockAndCalendarDatePickerStyle flags:minutes locale:@"de_DE" zone:3600 enabled:YES controlSize:NSRegularControlSize];
        [clock setDateValue:fixtureDate(22,45,6)];
    }else if(page==3){
        [self addReferenceImage:@"NSDatePickerClockFace" at:NSMakePoint(20,20)];
        [self addReferenceImage:@"NSDatePickerClockCenter" at:NSMakePoint(170,20)];
        [self addPhaseImage:@"NSDatePickerClockFace" at:NSMakePoint(340,20) drawingOrigin:NSMakePoint(1.5,1.5)];
        [self addPhaseImage:@"NSDatePickerClockFace" at:NSMakePoint(480,20) drawingOrigin:NSMakePoint(1.,1.5)];
        [self addPhaseImage:@"NSDatePickerClockCenter" at:NSMakePoint(345,175) drawingOrigin:NSMakePoint(1.,1.5)];
        [self addPhaseImage:@"NSDatePickerClockCenter" at:NSMakePoint(365,175) drawingOrigin:NSMakePoint(1.5,1.)];
        [self addPhaseImage:@"NSDatePickerClockCenter" at:NSMakePoint(385,175) drawingOrigin:NSMakePoint(1.5,1.5)];
        DateRectangleCoverage *coverage=[[DateRectangleCoverage alloc] initWithFrame:NSMakeRect(320,242,368,128)];
        [paper addSubview:coverage]; [items addObject:coverage]; [coverage release];
        static NSString *const names[]={@"NSDatePickerCalendarArrowLeft",@"NSDatePickerCalendarArrowRight",
            @"NSDatePickerCalendarHome",@"NSDatePickerCalendarArrowColorLeft",@"NSDatePickerCalendarArrowColorRight",@"NSDatePickerCalendarColorHome"};
        int i;for(i=0;i<6;i++)[self addReferenceImage:names[i] at:NSMakePoint(170+i*25,55)];
        NSDatePicker *text=[self picker:300 frame:NSMakeRect(20,190,250,28)
            style:NSTextFieldAndStepperDatePickerStyle flags:date|time locale:@"en_US" zone:0 enabled:YES controlSize:0];
        [text setTextColor:[NSColor clearColor]];[text setDrawsBackground:NO];
        NSDatePicker *calendar=[self picker:301 frame:NSMakeRect(20,250,139,148)
            style:NSClockAndCalendarDatePickerStyle flags:date locale:@"en_US" zone:0 enabled:YES controlSize:0];
        [calendar setTextColor:[NSColor clearColor]];[calendar setDrawsBackground:NO];
    }else{
        NSDatePicker *text=[self picker:400 frame:NSMakeRect(32,40,280,28)
            style:NSTextFieldAndStepperDatePickerStyle flags:date|time locale:@"en_US" zone:0 enabled:YES controlSize:0];
        NSDatePicker *clock=[self picker:401 frame:NSMakeRect(32,111,277,148)
            style:NSClockAndCalendarDatePickerStyle flags:date|time locale:@"en_US" zone:0 enabled:YES controlSize:0];
        NSDatePicker *range=[self picker:402 frame:NSMakeRect(370,111,139,148)
            style:NSClockAndCalendarDatePickerStyle flags:date locale:@"en_US" zone:0 enabled:YES controlSize:0];
        [clock setDateValue:fixtureDate(10,21,34)];
        [range setDatePickerMode:NSRangeDateMode];[range setTimeInterval:86400*3];
        [text setMinDate:fixtureDate(10,20,0)];[text setMaxDate:fixtureDate(10,22,0)];[text setDelegate:self];
        NSTextField *entry=[[NSTextField alloc] initWithFrame:NSMakeRect(32,310,150,24)];
        [entry setStringValue:@"Entry" ];[paper addSubview:entry];[items addObject:entry];[entry release];
        NSTextField *next=[[NSTextField alloc] initWithFrame:NSMakeRect(32,354,150,24)];
        [next setStringValue:@"Next" ];[paper addSubview:next];[items addObject:next];[next release];
        [entry setNextKeyView:text];[text setNextKeyView:clock];[clock setNextKeyView:range];[range setNextKeyView:next];[next setNextKeyView:entry];
        NSDatePicker *custom=[self picker:403 frame:NSMakeRect(32,411,280,28)
            style:NSTextFieldAndStepperDatePickerStyle flags:date locale:@"en_US" zone:0 enabled:YES controlSize:0];
        NSMenu *menu=[[NSMenu alloc] initWithTitle:@"Date options"];
        NSMenuItem *item=[[NSMenuItem alloc] initWithTitle:@"Date menu action" action:@selector(contextAction:) keyEquivalent:@""];
        [item setTarget:self];[menu addItem:item];[item release];[custom setMenu:menu];[menu release];
    }
    [window displayIfNeeded];[window flushWindow];
    enumerator=[items objectEnumerator];
    while((old=[enumerator nextObject])) if([old isKindOfClass:[NSDatePicker class]]) logGeometry((NSDatePicker *)old);
    fflush(stdout);
}
- (void)changePage:(id)sender { [self showPage:[sender tag]]; }
- (void)changePaper:(id)sender
{
    paperVariant=(paperVariant+1)%5;[paper setPaper:paperVariant];[self showPage:currentPage];
}
- (void)openWithTint:(NSControlTint)value
{
    tint=value; items=[[NSMutableArray alloc] init];
    window=[[NSWindow alloc] initWithContentRect:NSMakeRect(56,78,CanvasWidth,CanvasHeight)
        styleMask:NSTitledWindowMask|NSClosableWindowMask backing:NSBackingStoreBuffered defer:NO];
    [window setReleasedWhenClosed:NO];
    paper=[[DatePaper alloc] initWithFrame:NSMakeRect(0,0,CanvasWidth,CanvasHeight)];[window setContentView:paper];
    static NSString *const titles[]={@"Text",@"Graphics",@"Range",@"Materials",@"Interaction",@"Paper"};
    int i;for(i=0;i<6;i++){
        NSButton *button=[[NSButton alloc] initWithFrame:NSMakeRect(624,370+i*24,150,24)];
        [button setTitle:titles[i]];[button setTag:i];[button setTarget:self];
        [button setAction:i==5?@selector(changePaper:):@selector(changePage:)];
        [paper addSubview:button];[button release];
    }
    [self showPage:0];[window makeKeyAndOrderFront:nil];[window makeFirstResponder:nil];
    [NSApp activateIgnoringOtherApps:YES];
}
@end

int main(int argc,char **argv)
{
    NSAutoreleasePool *pool=[[NSAutoreleasePool alloc] init];
    NSControlTint tint=argc>1&&strcmp(argv[1],"graphite")==0?NSGraphiteControlTint:NSBlueControlTint;
    [[NSUserDefaults standardUserDefaults] setVolatileDomain:
        [NSDictionary dictionaryWithObject:[NSNumber numberWithInt:tint] forKey:@"AppleAquaColorVariant"]
        forName:NSArgumentDomain];
    [NSApplication sharedApplication];
    printf("original control tint %d\n",[NSColor currentControlTint]);
    DateCheck *check=[[DateCheck alloc] init];[check openWithTint:tint];[NSApp run];
    [check release];[pool release];return 0;
}
