#import <AppKit/AppKit.h>
#include <stdio.h>

@interface NSTabViewItem (ReferencePrivate)
- (void)_setTabEnabled:(BOOL)enabled;
@end
@interface NSTabView (ReferenceGeometry)
- (NSRect)_tabRectForTabViewItem:(NSTabViewItem *)item;
@end


/* These calibration actions change the drawing substrate, never the stock
   AppKit font, text renderer, tab geometry, or event machinery. */
static BOOL paperMode, preventReplacement, menuMode;
@interface MeasurementItem : NSTabViewItem
@end
@implementation MeasurementItem
- (void)drawLabel:(BOOL)shorten inRect:(NSRect)rect
{
    if(paperMode){
        [NSGraphicsContext saveGraphicsState];
        [[NSColor whiteColor] set];NSRectFill(rect);
        [NSGraphicsContext restoreGraphicsState];
    }
    [super drawLabel:shorten inRect:rect];
}
@end
@interface ReferencePaper : NSView {
    int caseNumber;
    BOOL flat;
}
- (void)setCaseNumber:(int)n;
- (void)setFlat:(BOOL)enabled;
@end
@implementation ReferencePaper
- (BOOL)isFlipped {return YES;}
- (BOOL)isOpaque {return YES;}
- (void)setCaseNumber:(int)n {caseNumber=n;[self setNeedsDisplay:YES];}
- (void)setFlat:(BOOL)enabled {flat=enabled;[self setNeedsDisplay:YES];}
- (void)drawRect:(NSRect)rect
{
    int y0=(int)floor(NSMinY(rect)),y1=(int)ceil(NSMaxY(rect));
    for(int y=y0;y<y1;y++){
        int shade=flat?170:(((y+2)&3)<2?240:236);
        [[NSColor colorWithDeviceWhite:shade/255.0 alpha:1] set];
        NSRectFill(NSMakeRect(NSMinX(rect),y,NSWidth(rect),1));
    }
    [[NSColor colorWithDeviceRed:73./255 green:103./255 blue:147./255 alpha:1] set];
    NSRectFill(NSMakeRect(4,4,12,12));
    for(int bit=0;bit<8;bit++){
        [(caseNumber&(1<<bit)?[NSColor blackColor]:[NSColor whiteColor]) set];
        NSRectFill(NSMakeRect(20+bit*4,4,4,12));
    }
}
@end

@interface ReferenceDriver : NSObject {
    NSWindow *window,*other;
    ReferencePaper *paper;
    NSTextField *entry,*after,*caseLabel;
    NSTabView *pane;
    NSArray *cases;
    int current;
}
- (id)initWithCases:(NSArray *)records;
- (void)configure;
- (void)next:(id)sender;
- (void)previous:(id)sender;
- (void)reset:(id)sender;
@end
@implementation ReferenceDriver
- (id)initWithCases:(NSArray *)records
{
    if((self=[super init])){
        cases=[records retain];
        window=[[NSWindow alloc] initWithContentRect:NSMakeRect(40,90,742,568)
          styleMask:NSTitledWindowMask|NSClosableWindowMask backing:NSBackingStoreBuffered defer:NO];
        [window setTitle:@"Intel Tiger AppKit Pane Reference"];
        paper=[[ReferencePaper alloc] initWithFrame:NSMakeRect(0,0,742,568)];[window setContentView:paper];
        entry=[[NSTextField alloc] initWithFrame:NSMakeRect(24,22,136,22)];[entry setStringValue:@"Before tabs"];[paper addSubview:entry];
        after=[[NSTextField alloc] initWithFrame:NSMakeRect(200,22,136,22)];[after setStringValue:@"After tabs"];[paper addSubview:after];
        caseLabel=[[NSTextField alloc] initWithFrame:NSMakeRect(350,12,374,30)];[caseLabel setEditable:NO];
        [caseLabel setSelectable:NO];[caseLabel setBordered:NO];[caseLabel setDrawsBackground:NO];[paper addSubview:caseLabel];
        pane=[[NSTabView alloc] initWithFrame:NSMakeRect(24,56,340,92)];[paper addSubview:pane];
        other=[[NSWindow alloc] initWithContentRect:NSMakeRect(816,90,150,72)
          styleMask:NSTitledWindowMask backing:NSBackingStoreBuffered defer:NO];[other setTitle:@"Inactive target"];
        [self configure];
    }
    return self;
}
- (void)configure
{
    NSDictionary *record=[cases objectAtIndex:current];
    NSDictionary *spec=[record objectForKey:@"reference"];
    [other orderOut:nil];[window makeKeyAndOrderFront:nil];[window makeFirstResponder:entry];
    [pane setDelegate:nil];
    NSArray *old=[[pane tabViewItems] copy];
    for(unsigned i=0;i<[old count];i++)[pane removeTabViewItem:[old objectAtIndex:i]];
    [old release];
    NSArray *titles=[spec objectForKey:@"titles"];
    int disabled=[[spec objectForKey:@"disabled"] intValue];
    int selected=[[spec objectForKey:@"selected"] intValue];
    for(unsigned i=0;i<[titles count];i++){
        NSTabViewItem *item=[[MeasurementItem alloc] initWithIdentifier:[NSNumber numberWithInt:i]];
        [item setLabel:[titles objectAtIndex:i]];
        [pane addTabViewItem:item];[item _setTabEnabled:(int)i!=disabled||(int)i==selected];[item release];
    }
    int size=[[spec objectForKey:@"size"] intValue];
    static const float pointSizes[]={13,11,9};
    [pane setTabViewType:[[spec objectForKey:@"type"] intValue]];
    [pane setControlSize:size];[pane setFont:[NSFont systemFontOfSize:pointSizes[size]]];
    [pane setControlTint:[[spec objectForKey:@"tint"] intValue]];
    [pane setAllowsTruncatedLabels:[[spec objectForKey:@"truncated"] boolValue]];
    [pane setDrawsBackground:[[spec objectForKey:@"draws_background"] boolValue]];
    int color=[[spec objectForKey:@"color"] intValue];
    if([pane tabViewType]>=NSNoTabsLineBorder&&color>=0){
        NSColor *background=[NSColor colorWithDeviceRed:((color>>16)&255)/255.0 green:((color>>8)&255)/255.0 blue:(color&255)/255.0 alpha:1];
        for(unsigned i=0;i<[pane numberOfTabViewItems];i++)[[pane tabViewItemAtIndex:i] setColor:background];
    }
    [pane setFrame:NSMakeRect(24,56,[[spec objectForKey:@"width"] floatValue],[[spec objectForKey:@"height"] floatValue])];
    [pane selectTabViewItemAtIndex:selected];
    if(preventReplacement)[pane setDelegate:self];
    if(disabled==selected&&selected>=0&&selected<(int)[pane numberOfTabViewItems])
        [[pane tabViewItemAtIndex:selected] _setTabEnabled:NO];
    [pane setDelegate:nil];
    [pane setFocusRingType:[[spec objectForKey:@"focused"] intValue]>=0?NSFocusRingTypeDefault:NSFocusRingTypeNone];
    [entry setNextKeyView:pane];[pane setNextKeyView:after];[after setNextKeyView:entry];
    [window makeFirstResponder:entry];
    [caseLabel setStringValue:[NSString stringWithFormat:@"%d  %@",current+1,[record objectForKey:@"name"]]];
    [paper setFlat:[[spec objectForKey:@"background"] isKindOfClass:[NSArray class]]];
    [paper setCaseNumber:current];[pane setNeedsDisplay:YES];[window displayIfNeeded];[window flushWindow];
    if(![[spec objectForKey:@"active"] boolValue]){[other makeKeyAndOrderFront:nil];[window displayIfNeeded];[window flushWindow];}
    fprintf(stdout,"PANE %d SELECTED %d KEYBOARD %d LABEL-MEASURE %d VETO %d\n",current,
        [pane indexOfTabViewItem:[pane selectedTabViewItem]],(int)[[NSUserDefaults standardUserDefaults] integerForKey:@"AppleKeyboardUIMode"],paperMode,preventReplacement);
    NSRect c=[pane contentRect];NSSize m=[pane minimumSize];
    fprintf(stdout,"CASE %d %s GLOBAL %d CONTENT %.0f %.0f %.0f %.0f MIN %.0f %.0f\n",current,[[record objectForKey:@"id"] UTF8String],(int)[NSColor currentControlTint],
        c.origin.x,c.origin.y,c.size.width,c.size.height,m.width,m.height);
    for(unsigned i=0;i<[pane numberOfTabViewItems];i++){
        NSRect tab=[pane _tabRectForTabViewItem:[pane tabViewItemAtIndex:i]];
        fprintf(stdout,"TAB %d %u %.0f %.0f %.0f %.0f\n",current,i,tab.origin.x,tab.origin.y,tab.size.width,tab.size.height);
    }
    fflush(stdout);
}
- (BOOL)tabView:(NSTabView *)v shouldSelectTabViewItem:(NSTabViewItem *)item
{
    fprintf(stdout,"SELECT-REQUEST %d FROM %d TO %d VETO %d\n",current,
        [pane indexOfTabViewItem:[pane selectedTabViewItem]],[pane indexOfTabViewItem:item],preventReplacement);
    return !preventReplacement;
}
- (void)measure:(id)sender {paperMode=!paperMode;[self configure];}
- (void)veto:(id)sender {preventReplacement=!preventReplacement;[self configure];}
- (void)startAppearance:(id)sender {current=90;[self configure];}
- (void)startBehavior:(id)sender {current=26;[self configure];}
- (void)startDisabled:(id)sender {current=121;[self configure];}
- (void)startLeft:(id)sender {current=2;[self configure];}
- (void)startLabels:(id)sender {current=0;[self configure];}
- (void)contextAction:(id)sender { [caseLabel setStringValue:@"Context action received"]; }
- (void)context:(id)sender {
    menuMode=!menuMode;
    if(!menuMode){[pane setMenu:nil];return;}
    NSMenu *menu=[[NSMenu alloc] initWithTitle:@"Pane Actions"];
    [[menu addItemWithTitle:@"Inspect Tab" action:@selector(contextAction:) keyEquivalent:@""] setTarget:self];
    [pane setMenu:menu];[menu release];
}
- (void)next:(id)sender {if(current+1<[cases count])current++;[self configure];}
- (void)previous:(id)sender {if(current>0)current--;[self configure];}
- (void)reset:(id)sender {[self configure];}
@end

int main(void)
{
    NSAutoreleasePool *pool=[[NSAutoreleasePool alloc] init];[NSApplication sharedApplication];
    NSArray *cases=[NSArray arrayWithContentsOfFile:@"cases.plist"];
    if(![cases count]||[cases count]>255){fprintf(stderr,"Missing case registration\n");return 2;}
    ReferenceDriver *driver=[[ReferenceDriver alloc] initWithCases:cases];
    NSMenu *menu=[[NSMenu alloc] initWithTitle:@"Pane Check"];
    NSMenuItem *item=[menu addItemWithTitle:@"Cases" action:NULL keyEquivalent:@""];
    NSMenu *commands=[[NSMenu alloc] initWithTitle:@"Cases"];
    [menu setSubmenu:commands forItem:item];
    [[commands addItemWithTitle:@"Next Case" action:@selector(next:) keyEquivalent:@"n"] setTarget:driver];
    [[commands addItemWithTitle:@"Previous Case" action:@selector(previous:) keyEquivalent:@"p"] setTarget:driver];
    [[commands addItemWithTitle:@"Reset Case" action:@selector(reset:) keyEquivalent:@"r"] setTarget:driver];
    [[commands addItemWithTitle:@"measure" action:@selector(measure:) keyEquivalent:@"b"] setTarget:driver];
    [[commands addItemWithTitle:@"veto" action:@selector(veto:) keyEquivalent:@"e"] setTarget:driver];
    [[commands addItemWithTitle:@"startAppearance" action:@selector(startAppearance:) keyEquivalent:@"g"] setTarget:driver];
    [[commands addItemWithTitle:@"startBehavior" action:@selector(startBehavior:) keyEquivalent:@"s"] setTarget:driver];
    [[commands addItemWithTitle:@"startDisabled" action:@selector(startDisabled:) keyEquivalent:@"d"] setTarget:driver];
    [[commands addItemWithTitle:@"startLeft" action:@selector(startLeft:) keyEquivalent:@"j"] setTarget:driver];
    [[commands addItemWithTitle:@"startLabels" action:@selector(startLabels:) keyEquivalent:@"l"] setTarget:driver];
    [[commands addItemWithTitle:@"context" action:@selector(context:) keyEquivalent:@"x"] setTarget:driver];
    [[commands addItemWithTitle:@"Quit" action:@selector(terminate:) keyEquivalent:@"q"] setTarget:NSApp];
    [NSApp setMainMenu:menu];[NSApp activateIgnoringOtherApps:YES];
    [NSCursor hide];[NSApp run];[NSCursor unhide];[pool drain];return 0;
}
