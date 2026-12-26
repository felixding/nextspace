#import <AppKit/AppKit.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct Sample {
    int page,x,y,w,h,bordered,enabled,active,focused,graphite,textured,deviceMark;
    double r,g,b,a;
    int pr,pg,pb;
    const char *name;
} Sample;
#include "samples.inc"

static NSColor *sampleColor(double r,double g,double b,double a)
{
    return [NSColor colorWithDeviceRed:r/255.0 green:g/255.0 blue:b/255.0 alpha:a/255.0];
}

@interface ColorWellCanvas : NSView {int page;}
- (void)setPage:(int)value;
@end
@implementation ColorWellCanvas
- (BOOL)isFlipped {return YES;}
- (BOOL)isOpaque {return YES;}
- (void)setPage:(int)value {page=value;[self setNeedsDisplay:YES];}
- (void)drawRect:(NSRect)dirty
{
    if(page==11)[sampleColor(237,237,237,255) set];
    else [[NSColor colorWithDeviceWhite:.94 alpha:1] set];
    NSRectFill([self bounds]);
    [sampleColor(1,254,2,255) set];NSRectFill(NSMakeRect(1,1,4,4));
    for(unsigned i=0;i<sizeof(samples)/sizeof(samples[0]);i++){
        const Sample *s=samples+i;if(s->page!=page)continue;
        [sampleColor(s->pr,s->pg,s->pb,255) set];NSRectFill(NSMakeRect(s->x-8,s->y-8,s->w+16,s->h+16));
    }
}
@end

@interface ColorWellController : NSObject {
    NSWindow *window;
    ColorWellCanvas *canvas;
    NSMutableArray *wells;
    NSTextField *entry,*after,*status;
    unsigned actionCount,menuCount;
}
- (void)showPage:(int)page;
- (void)showBehavior;
- (void)recordState;
- (void)checkCMYK;
- (void)checkDisabledPress;
- (void)benchmark;
- (void)open;
@end
static ColorWellController *controller;
@interface ColorWellApplication : NSApplication
@end
@implementation ColorWellApplication
- (void)sendEvent:(NSEvent *)event
{
    if([event type]==NSKeyDown){
        NSString *text=[event charactersIgnoringModifiers];
        if([text length]==1){
            unichar c=[text characterAtIndex:0];
            if(c>='0'&&c<='9'){[controller showPage:c-'0'];return;}
            if(c=='b'){[controller showBehavior];return;}
            if(c=='s'){[controller recordState];return;}
            if(c=='m'){[controller checkCMYK];return;}
            if(c=='a'){[controller checkDisabledPress];return;}
            if(c=='t'){[controller benchmark];return;}
            if(c=='q'){[NSApp terminate:nil];return;}
        }
    }
    [super sendEvent:event];
}
@end

@implementation ColorWellController
- (void)changed:(NSColorWell *)well
{
    actionCount++;
    fprintf(stdout,"action %lu %s\n",(unsigned long)[wells indexOfObjectIdenticalTo:well],[[[well color] description] UTF8String]);fflush(stdout);
    [self recordState];
}
- (void)setTexture:(BOOL)textured
{
    BOOL oldTextured=([window styleMask]&NSTexturedBackgroundWindowMask)!=0;
    if(textured==oldTextured)return;
    NSRect frame=[window frame];NSRect content=[NSWindow contentRectForFrameRect:frame styleMask:[window styleMask]];
    NSWindow *old=window;
    unsigned style=NSTitledWindowMask|NSClosableWindowMask;
    if(textured)style|=NSTexturedBackgroundWindowMask;
    [old orderOut:nil];
    [old setContentView:[[[NSView alloc] initWithFrame:[canvas bounds]] autorelease]];
    window=[[NSWindow alloc] initWithContentRect:content styleMask:style backing:NSBackingStoreBuffered defer:NO];
    [window setTitle:@"Stock NSColorWell 8H1619"];[window setContentView:canvas];[old release];
}
- (void)showPage:(int)page
{
    [entry removeFromSuperview];[after removeFromSuperview];[status removeFromSuperview];
    [entry release];[after release];[status release];entry=after=status=nil;
    if([NSColorPanel sharedColorPanelExists])[[NSColorPanel sharedColorPanel] close];
    NSEnumerator *old=[wells objectEnumerator];NSColorWell *well;
    while((well=[old nextObject])){[well deactivate];[well removeFromSuperview];}
    [wells removeAllObjects];[canvas setPage:page];
    BOOL textured=NO;
    for(unsigned i=0;i<sizeof(samples)/sizeof(samples[0]);i++)if(samples[i].page==page){textured=samples[i].textured;break;}
    [self setTexture:textured];
    NSColorWell *focused=nil;
    for(unsigned i=0;i<sizeof(samples)/sizeof(samples[0]);i++){
        const Sample *s=samples+i;if(s->page!=page)continue;
        well=[[NSColorWell alloc] initWithFrame:NSMakeRect(s->x,s->y,s->w,s->h)];
        NSColor *ink=s->deviceMark?sampleColor(s->r,s->g,s->b,s->a):
            [NSColor colorWithCalibratedRed:s->r/255.0 green:s->g/255.0 blue:s->b/255.0 alpha:s->a/255.0];
        [well setBordered:s->bordered];[well setColor:ink];
        [well setTarget:self];[well setAction:@selector(changed:)];[canvas addSubview:well];[wells addObject:well];
        if(s->active){[[NSColorPanel sharedColorPanel] setShowsAlpha:YES];[well activate:NO];}
        [well setEnabled:s->enabled];if(s->focused)focused=well;
        [well release];
    }
    if([NSColorPanel sharedColorPanelExists])[[NSColorPanel sharedColorPanel] orderOut:nil];
    [NSApp activateIgnoringOtherApps:YES];[window makeKeyAndOrderFront:nil];
    if(focused){[focused setFocusRingType:NSFocusRingTypeExterior];[window makeFirstResponder:focused];}
    else [window makeFirstResponder:window];
    [window displayIfNeeded];[window flushWindow];
    fprintf(stdout,"page %d tint=%d key=%d focus=%d ring=%d controls=%lu\n",page,(int)[NSColor currentControlTint],[window isKeyWindow],focused&&[window firstResponder]==focused,focused?(int)[focused focusRingType]:-1,(unsigned long)[wells count]);fflush(stdout);
    unsigned wellIndex=0;
    for(unsigned i=0;i<sizeof(samples)/sizeof(samples[0]);i++){
        const Sample *s=samples+i;if(s->page!=page)continue;
        NSColor *actual=[[wells objectAtIndex:wellIndex++] color];
        fprintf(stdout,"%s space=%s alpha=%.6f ",s->name,[[actual colorSpaceName] UTF8String],[actual alphaComponent]);
        NSRect rect=[canvas convertRect:NSMakeRect(s->x,s->y,s->w,s->h) toView:nil];
        NSPoint point=[window convertBaseToScreen:rect.origin];
        fprintf(stdout,"%s screen %.0f %.0f %d %d\n",s->name,point.x,[[window screen] frame].size.height-point.y-s->h,s->w,s->h);
    }
    fflush(stdout);
}
- (void)menuAction:(id)sender
{
    menuCount++;[self recordState];
}
- (void)recordState
{
    if(!status)return;
    NSMutableString *text=[NSMutableString stringWithFormat:@"actions=%u  menu=%u  panel=%d",actionCount,menuCount,
        [NSColorPanel sharedColorPanelExists]&&[[NSColorPanel sharedColorPanel] isVisible]];
    NSEnumerator *enumerator=[wells objectEnumerator];NSColorWell *well;
    while((well=[enumerator nextObject])){
        NSColor *ink=[[well color] colorUsingColorSpaceName:NSDeviceRGBColorSpace];
        if(ink)[text appendFormat:@"\n%lu active=%d enabled=%d focus=%d RGBA %.0f %.0f %.0f %.0f",
            (unsigned long)[wells indexOfObjectIdenticalTo:well],[well isActive],[well isEnabled],[window firstResponder]==well,
            [ink redComponent]*255,[ink greenComponent]*255,[ink blueComponent]*255,[ink alphaComponent]*255];
        [text appendFormat:@"  %@",[well accessibilityAttributeValue:NSAccessibilityRoleAttribute]];
        fprintf(stdout,"AX %lu value=%s actions=%s settable=%d\n",(unsigned long)[wells indexOfObjectIdenticalTo:well],
            [[[well accessibilityAttributeValue:NSAccessibilityValueAttribute] description] UTF8String],
            [[[well accessibilityActionNames] description] UTF8String],
            [well accessibilityIsAttributeSettable:NSAccessibilityValueAttribute]);
    }
    [status setStringValue:text];[status displayIfNeeded];[window flushWindow];
    fprintf(stdout,"%s\n",[text UTF8String]);fflush(stdout);
}
- (void)checkCMYK
{
    if(!status)return;
    [[wells objectAtIndex:0] setColor:[NSColor colorWithDeviceCyan:.2 magenta:.4 yellow:.6 black:.1 alpha:.75]];
    [self recordState];
}
- (void)checkDisabledPress
{
    if(!status)return;
    NSColorWell *well=[wells objectAtIndex:3];
    [well accessibilityPerformAction:NSAccessibilityPressAction];
    [self recordState];
}
- (void)benchmark
{
    [self showPage:11];
    NSColorWell *well=[[NSColorWell alloc] initWithFrame:NSMakeRect(24,32,44,23)];
    [well setColor:sampleColor(0,0,0,255)];[canvas addSubview:well];[wells addObject:well];
    [canvas displayIfNeeded];[window flushWindow];
    NSTimeInterval elapsed[2];
    for(int repeat=0;repeat<2;repeat++){
        NSTimeInterval start=[NSDate timeIntervalSinceReferenceDate];
        for(int i=0;i<30;i++){
            [well setColor:sampleColor((13+71*i)%256,(29+43*i)%256,(47+97*i)%256,255)];
            [canvas displayIfNeeded];[window flushWindow];
        }
        elapsed[repeat]=[NSDate timeIntervalSinceReferenceDate]-start;
    }
    [well setColor:sampleColor(0,0,0,255)];[canvas displayIfNeeded];[window flushWindow];
    [well release];
    fprintf(stdout,"original benchmark 44x23 30 draws new %.9f seconds repeated %.9f seconds\n",elapsed[0],elapsed[1]);fflush(stdout);
}
- (void)showBehavior
{
    [self showPage:10];actionCount=0;menuCount=0;
    for(int i=0;i<4;i++){
        NSColorWell *well=[[NSColorWell alloc] initWithFrame:NSMakeRect(28+110*i,57,68,28)];
        [well setColor:i==0?sampleColor(43,121,201,255):sampleColor(214,42,88,255)];
        [well setTarget:self];[well setAction:@selector(changed:)];[well setBordered:i!=2];[well setEnabled:i!=3];
        [canvas addSubview:well];[wells addObject:well];[well release];
    }
    NSColorWell *first=[wells objectAtIndex:0];
    NSMenu *menu=[[NSMenu alloc] initWithTitle:@"Color Well"];
    NSMenuItem *item=[[NSMenuItem alloc] initWithTitle:@"Original Well Item" action:@selector(menuAction:) keyEquivalent:@""];
    [item setTarget:self];[item setEnabled:YES];[menu setAutoenablesItems:NO];[menu addItem:item];[item release];[[wells objectAtIndex:1] setMenu:menu];[menu release];
    entry=[[NSTextField alloc] initWithFrame:NSMakeRect(28,16,155,24)];[entry setStringValue:@"Before well"];[canvas addSubview:entry];
    after=[[NSTextField alloc] initWithFrame:NSMakeRect(238,16,155,24)];[after setStringValue:@"After well"];[canvas addSubview:after];
    status=[[NSTextField alloc] initWithFrame:NSMakeRect(24,118,508,212)];
    [status setEditable:NO];[status setSelectable:NO];[status setBordered:NO];[status setDrawsBackground:NO];
    [status setFont:[NSFont systemFontOfSize:12]];[canvas addSubview:status];
    [entry setNextKeyView:first];[first setNextKeyView:after];[after setNextKeyView:entry];
    [window makeFirstResponder:entry];[self recordState];[window displayIfNeeded];[window flushWindow];
}
- (void)open
{
    window=[[NSWindow alloc] initWithContentRect:NSMakeRect(128,100,560,398) styleMask:NSTitledWindowMask|NSClosableWindowMask backing:NSBackingStoreBuffered defer:NO];
    [window setTitle:@"Stock NSColorWell 8H1619"];
    canvas=[[ColorWellCanvas alloc] initWithFrame:[[window contentView] bounds]];[window setContentView:canvas];
    wells=[NSMutableArray new];[self showPage:0];
    NSColorWell *stock=[[NSColorWell alloc] initWithFrame:NSMakeRect(0,0,44,23)];
    fprintf(stdout,"default color=%s bordered=%d enabled=%d active=%d continuous=%d\n",[[[stock color] description] UTF8String],[stock isBordered],[stock isEnabled],[stock isActive],[stock isContinuous]);
    [stock sizeToFit];fprintf(stdout,"size after sizeToFit=%.0fx%.0f\n",[stock frame].size.width,[stock frame].size.height);
    [stock release];fflush(stdout);
}
@end

int main(void)
{
    NSAutoreleasePool *pool=[[NSAutoreleasePool alloc] init];
    [ColorWellApplication sharedApplication];
    NSMenu *menu=[[NSMenu alloc] initWithTitle:@"Color Well Check"];
    NSMenuItem *appItem=[menu addItemWithTitle:@"Reference" action:NULL keyEquivalent:@""];
    NSMenu *appMenu=[[NSMenu alloc] initWithTitle:@"Reference"];[menu setSubmenu:appMenu forItem:appItem];
    [[appMenu addItemWithTitle:@"Quit" action:@selector(terminate:) keyEquivalent:@"q"] setTarget:NSApp];
    [NSApp setMainMenu:menu];[appMenu release];[menu release];
    controller=[[ColorWellController alloc] init];[controller open];[NSApp activateIgnoringOtherApps:YES];
    [NSApp run];[pool release];return 0;
}
