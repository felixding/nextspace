/* Ordinary Apple AppKit fixture, compiled only inside the private Tiger reference carrier. */
#import <AppKit/AppKit.h>
#include <stdio.h>
#include <string.h>

typedef struct {
    const char *name;
    int style,width,height,size,tint,cellTint,enabled,active,expanded,held,focused,selected;
    int red,green,blue;
} DisclosureCase;
#include "disclosure-original-cases.h"

@interface NSOutlineView (OriginalDisclosureGeometry)
- (NSRect)_frameOfOutlineCellAtRow:(int)row;
@end
@interface NSObject (OriginalDisclosureAccessibility)
- (id)accessibilityAttributeValue:(NSString *)name;
- (NSArray *)accessibilityAttributeNames;
- (NSArray *)accessibilityActionNames;
- (BOOL)accessibilityIsAttributeSettable:(NSString *)name;
- (BOOL)accessibilityIsValueAttributeSettable;
- (void)accessibilitySetValue:(id)value forAttribute:(NSString *)name;
- (NSNumber *)accessibilityDisclosingAttribute;
- (NSNumber *)accessibilityDisclosureLevelAttribute;
- (BOOL)accessibilityIsDisclosingAttributeSettable;
- (void)accessibilitySetDisclosingAttribute:(NSNumber *)value;
- (void)accessibilityPerformAction:(NSString *)action;
@end

@interface DisclosurePaper : NSView { NSColor *color; int caseIndex,caseFlags,behavior[9]; NSRect capture; }
- (void)setPaper:(NSColor *)value;
- (void)setCaseIndex:(int)value;
- (void)setCapture:(NSRect)value;
- (void)setCaseFlags:(int)value;
- (void)setBehavior:(const int *)values;
@end
@implementation DisclosurePaper
- (BOOL)isFlipped {return YES;}
- (BOOL)isOpaque {return YES;}
- (void)setPaper:(NSColor *)value {[value retain];[color release];color=value;[self setNeedsDisplay:YES];}
- (void)setCaseIndex:(int)value {caseIndex=value;[self setNeedsDisplay:YES];}
- (void)setCapture:(NSRect)value {capture=value;[self setNeedsDisplay:YES];}
- (void)setCaseFlags:(int)value {caseFlags=value;[self setNeedsDisplay:YES];}
- (void)setBehavior:(const int *)values
{
    if(memcmp(behavior,values,sizeof(behavior))){
        memcpy(behavior,values,sizeof(behavior));[self setNeedsDisplayInRect:NSMakeRect(8,24,360,10)];
    }
}
- (void)drawRect:(NSRect)rect
{
    [(color?color:[NSColor whiteColor]) set];NSRectFill(rect);
    [[NSColor colorWithDeviceRed:73./255 green:103./255 blue:147./255 alpha:1] set];
    NSRectFill(NSMakeRect(8,8,10,10));
    for(int bit=0;bit<8;bit++){
        [((caseIndex&(1<<bit))?[NSColor blackColor]:[NSColor whiteColor]) set];
        NSRectFill(NSMakeRect(22+5*bit,8,5,10));
    }
    int fields[]={(int)capture.origin.x,(int)capture.origin.y,(int)capture.size.width,(int)capture.size.height};
    for(int n=0;n<4;n++)for(int bit=0;bit<10;bit++){
        [((fields[n]&(1<<bit))?[NSColor blackColor]:[NSColor whiteColor]) set];
        NSRectFill(NSMakeRect(70+4*(n*10+bit),8,4,10));
    }
    for(int bit=0;bit<7;bit++){
        [((caseFlags&(1<<bit))?[NSColor blackColor]:[NSColor whiteColor]) set];
        NSRectFill(NSMakeRect(238+5*bit,8,5,10));
    }
    for(int n=0;n<9;n++)for(int bit=0;bit<8;bit++){
        [((behavior[n]&(1<<bit))?[NSColor blackColor]:[NSColor whiteColor]) set];
        NSRectFill(NSMakeRect(8+5*(n*8+bit),24,5,10));
    }
}
- (void)dealloc {[color release];[super dealloc];}
@end

@interface DisclosureOriginal : NSObject {
    NSWindow *window,*other;
    DisclosurePaper *paper;
    NSButton *button;
    NSOutlineView *outline;
    NSScrollView *scroll;
    NSTableColumn *column;
    NSTextField *sink,*label,*axLabel;
    NSArray *roots,*branch,*nested;
    int currentIndex,actions,menuActions,expansions,collapses,axChecks;
    BOOL suppress;
}
- (void)open;
@end

@implementation DisclosureOriginal
- (NSArray *)children:(id)item
{
    if(!item)return roots;
    if([item isEqual:@"Root"])return branch;
    if([item isEqual:@"Branch"])return nested;
    if([item isEqual:@"Other"])return [NSArray arrayWithObject:@"Other child"];
    return [NSArray array];
}
- (int)outlineView:(NSOutlineView *)view numberOfChildrenOfItem:(id)item {return [[self children:item] count];}
- (id)outlineView:(NSOutlineView *)view child:(int)index ofItem:(id)item {return [[self children:item] objectAtIndex:index];}
- (BOOL)outlineView:(NSOutlineView *)view isItemExpandable:(id)item {return [[self children:item] count]>0;}
- (id)outlineView:(NSOutlineView *)view objectValueForTableColumn:(NSTableColumn *)c byItem:(id)item {return item;}
- (BOOL)outlineView:(NSOutlineView *)view shouldExpandItem:(id)item {return ![item isEqual:@"Other"];}
- (void)outlineViewItemDidExpand:(NSNotification *)note
{
    if(!suppress){expansions++;[self status:nil];}
}
- (void)outlineViewItemDidCollapse:(NSNotification *)note
{
    if(!suppress){collapses++;[self status:nil];}
}
- (void)action:(id)sender
{
    actions++;
    fprintf(stdout,"ACTION %d style=%d state=%d held=%d\n",actions,(int)[[sender cell] bezelStyle],
        (int)[sender state],[[sender cell] isHighlighted]);fflush(stdout);
    [self status:nil];
}
- (void)menuAction:(id)sender {menuActions++;[self status:nil];}
- (void)status:(id)sender
{
    const DisclosureCase *c=&cases[currentIndex];
    id first=[window firstResponder];int flags=([outline isItemExpanded:@"Root"]?1:0)|
        ([outline isItemExpanded:@"Branch"]?2:0)|([[button cell] isHighlighted]?4:0)|
        (first==button?8:0)|(first==outline?16:0)|((first==sink||first==[sink currentEditor])?32:0)|
        ([window isKeyWindow]?64:0);
    int values[]={(int)[button state],actions,(int)[outline numberOfRows],expansions,collapses,
        menuActions,(int)[outline selectedRow]+1,flags,axChecks};
    [paper setBehavior:values];
    [label setStringValue:[NSString stringWithFormat:@"%s  button %d / actions %d   outline %d rows / %d + %d -   menu %d",
        c->name,(int)[button state],actions,(int)[outline numberOfRows],expansions,collapses,menuActions]];
    fprintf(stdout,"STATE %s button=%d held=%d rows=%d root=%d selection=%d focus=%s key=%d menu=%d\n",
        c->name,(int)[button state],[[button cell] isHighlighted],(int)[outline numberOfRows],
        [outline isItemExpanded:@"Root"],(int)[outline selectedRow],
        [[[window firstResponder] description] UTF8String],[window isKeyWindow],menuActions);
    fflush(stdout);
}
- (NSMenu *)contextMenu:(NSString *)title
{
    NSMenu *menu=[[[NSMenu alloc] initWithTitle:title] autorelease];
    [[menu addItemWithTitle:@"Fixture action" action:@selector(menuAction:) keyEquivalent:@""] setTarget:self];
    return menu;
}
- (void)choose:(int)index
{
    currentIndex=index;axChecks=0;suppress=YES;[paper setCaseIndex:index];[axLabel setStringValue:@""];
    const DisclosureCase *c=&cases[index];
    [other orderOut:nil];[window makeKeyAndOrderFront:nil];[window makeFirstResponder:sink];
    NSColor *back=[NSColor colorWithDeviceRed:c->red/255. green:c->green/255. blue:c->blue/255. alpha:1];
    [paper setPaper:back];[window setBackgroundColor:back];
    [button setHidden:c->style==0];[scroll setHidden:c->style!=0];
    if(c->style){
        [button setEnabled:YES];[button setButtonType:NSPushOnPushOffButton];[button setBezelStyle:c->style];
        [button setFrame:NSMakeRect(36,56,c->width,c->height)];
        [[button cell] setControlSize:c->size];[[button cell] setControlTint:c->cellTint];
        [button setState:c->expanded?NSOnState:NSOffState];[button setEnabled:c->enabled];
        if(c->focused&&c->active)[window makeFirstResponder:button];
    }else{
        [outline setEnabled:YES];[outline collapseItem:@"Root" collapseChildren:YES];
        [outline setRowHeight:c->height];[outline setBackgroundColor:back];
        if(c->expanded)[outline expandItem:@"Root"];
        if(c->selected){[outline selectRowIndexes:[NSIndexSet indexSetWithIndex:0] byExtendingSelection:NO];[window makeFirstResponder:outline];}
        else [outline deselectAll:nil];
        [outline setEnabled:c->enabled];
        [outline setNeedsDisplay:YES];
    }
    if(!c->active)[other makeKeyAndOrderFront:nil];
    if(c->style){[[button cell] setHighlighted:c->held];[button setNeedsDisplay:YES];}
    [paper setNeedsDisplay:YES];[window displayIfNeeded];[window flushWindow];
    NSRect allocation;
    if(c->style)allocation=NSInsetRect([button frame],-3,-3);
    else allocation=[outline convertRect:[outline _frameOfOutlineCellAtRow:0] toView:paper];
    BOOL focus=c->style?[window firstResponder]==button:[window firstResponder]==outline;
    int flags=([window isKeyWindow]?1:0)|(focus?2:0)|
        ((c->style?[button isEnabled]:[outline isEnabled])?4:0)|
        ((c->style?[button state]!=NSOffState:[outline isItemExpanded:@"Root"])?8:0)|
        ((c->style&&[[button cell] isHighlighted])?16:0)|
        ((!c->style&&[outline selectedRow]==0)?32:0)|
        ([NSColor currentControlTint]==6?64:0);
    [paper setCapture:allocation];[paper setCaseFlags:flags];[window displayIfNeeded];[window flushWindow];
    NSSize natural=[[button cell] cellSize];
    NSRect marker=[outline _frameOfOutlineCellAtRow:0],content=[outline frameOfCellAtColumn:0 row:0];
    fprintf(stdout,"CASE %s crop %.0f %.0f %.0f %.0f natural %.0f %.0f marker %.0f %.0f %.0f %.0f content %.0f %.0f %.0f %.0f tint %d\n",
        c->name,allocation.origin.x,allocation.origin.y,allocation.size.width,allocation.size.height,
        natural.width,natural.height,marker.origin.x,marker.origin.y,marker.size.width,marker.size.height,
        content.origin.x,content.origin.y,content.size.width,content.size.height,(int)[NSColor currentControlTint]);
    fflush(stdout);suppress=NO;[self status:nil];
}
- (void)next:(id)sender
{
    int tint=(int)[NSColor currentControlTint],count=sizeof(cases)/sizeof(*cases);
    for(int n=currentIndex+1;n<count;n++)if(cases[n].tint==tint){[self choose:n];return;}
}
- (void)previous:(id)sender
{
    int tint=(int)[NSColor currentControlTint];
    for(int n=currentIndex-1;n>=0;n--)if(cases[n].tint==tint){[self choose:n];return;}
}
- (void)behavior:(id)sender
{
    /* Restore the first ordinary disclosure case for real pointer and key input. */
    int tint=(int)[NSColor currentControlTint],count=sizeof(cases)/sizeof(*cases);
    for(int n=0;n<count;n++)if(cases[n].tint==tint&&cases[n].style==5&&cases[n].enabled&&
         !cases[n].held&&!cases[n].focused&&cases[n].active&&!cases[n].expanded){[self choose:n];return;}
}
- (void)rounded:(id)sender
{
    int tint=(int)[NSColor currentControlTint],count=sizeof(cases)/sizeof(*cases);
    for(int n=0;n<count;n++)if(cases[n].tint==tint&&cases[n].style==14&&cases[n].enabled&&
         !cases[n].held&&!cases[n].focused&&cases[n].active&&!cases[n].expanded&&cases[n].width==29){[self choose:n];return;}
}
- (void)tree:(id)sender
{
    int tint=(int)[NSColor currentControlTint],count=sizeof(cases)/sizeof(*cases);
    for(int n=0;n<count;n++)if(cases[n].tint==tint&&cases[n].style==0&&cases[n].enabled&&
         !cases[n].held&&cases[n].active&&!cases[n].expanded&&!cases[n].selected){[self choose:n];return;}
}
- (void)queryAccessibility:(id)sender
{
    if(![button isHidden]){
        id cell=[button cell];
        NSArray *attributes=[cell accessibilityAttributeNames],*allowed=[cell accessibilityActionNames];
        int state=(int)[button state],before=actions;
        [cell accessibilityPerformAction:NSAccessibilityPressAction];
        BOOL changed=[button state]!=state;
        [cell accessibilityPerformAction:NSAccessibilityPressAction];
        BOOL restored=[button state]==state;
        NSArray *buttonAttributes=[NSArray arrayWithObjects:@"AXRole",@"AXRoleDescription",@"AXHelp",@"AXEnabled",
            @"AXFocused",@"AXParent",@"AXWindow",@"AXTopLevelUIElement",@"AXPosition",@"AXSize",@"AXTitle",nil];
        BOOL services=[attributes isEqual:buttonAttributes]&&
                      [[cell accessibilityAttributeValue:NSAccessibilityRoleAttribute] isEqual:@"AXButton"]&&
                      [[cell accessibilityAttributeValue:NSAccessibilityEnabledAttribute] boolValue]&&
                      ![cell accessibilityIsValueAttributeSettable]&&
                      [allowed isEqual:[NSArray arrayWithObjects:@"AXShowMenu",@"AXPress",nil]];
        axChecks=1|(changed?2:0)|(restored?4:0)|(actions-before==2?8:0)|(services?16:0);
        [axLabel setStringValue:[NSString stringWithFormat:@"Native AX %@   pressed %d   restored %d   actions %d",
            [allowed componentsJoinedByString:@", "],changed,restored,actions-before]];
        fprintf(stdout,"AX button attributes=%s actions=%s changed=%d restored=%d actions=%d\n",
            [[attributes description] UTF8String],[[allowed description] UTF8String],changed,[button state]==state,actions-before);
    }else{
        NSArray *rows=[outline accessibilityAttributeValue:NSAccessibilityRowsAttribute];
        if([rows count]){
            id row=[rows objectAtIndex:0];NSNumber *before=[row accessibilityDisclosingAttribute];
            BOOL settable=[row accessibilityIsDisclosingAttributeSettable];
            if(settable){
              [row accessibilitySetDisclosingAttribute:[NSNumber numberWithBool:![before boolValue]]];
              BOOL changed=[[row accessibilityDisclosingAttribute] boolValue]!=[before boolValue];
              [row accessibilitySetDisclosingAttribute:before];
              BOOL restored=[[row accessibilityDisclosingAttribute] boolValue]==[before boolValue];
              axChecks=1|(changed?2:0)|(restored?4:0)|(settable?8:0)|
                  ([[row accessibilityDisclosureLevelAttribute] intValue]==0?16:0);
              [axLabel setStringValue:[NSString stringWithFormat:@"Native AXDisclosing %d  changed %d  restored %d  level %@",
                  settable,changed,restored,[row accessibilityDisclosureLevelAttribute]]];
              fprintf(stdout,"AX expanded=%d settable=%d changed=%d restored=%d level=%d\n",
                  [before boolValue],settable,changed,restored,[[row accessibilityDisclosureLevelAttribute] intValue]);
            }
        }
    }
    fflush(stdout);[self status:nil];
}
- (void)open
{
    roots=[[NSArray alloc] initWithObjects:@"Root",@"Other",@"Leaf",nil];
    branch=[[NSArray alloc] initWithObjects:@"Branch",@"First child",nil];
    nested=[[NSArray alloc] initWithObjects:@"Grandchild",nil];
    window=[[NSWindow alloc] initWithContentRect:NSMakeRect(96,332,520,272)
        styleMask:NSTitledWindowMask|NSClosableWindowMask backing:NSBackingStoreBuffered defer:NO];
    [window setTitle:@"Original Tiger Disclosure"];
    paper=[[DisclosurePaper alloc] initWithFrame:NSMakeRect(0,0,520,272)];[window setContentView:paper];
    other=[[NSWindow alloc] initWithContentRect:NSMakeRect(760,130,180,96)
        styleMask:NSTitledWindowMask|NSClosableWindowMask backing:NSBackingStoreBuffered defer:NO];
    [other setTitle:@"Other key window"];
    button=[[NSButton alloc] initWithFrame:NSMakeRect(36,56,13,13)];[button setTitle:@""];
    [button setTarget:self];[button setAction:@selector(action:)];[[button cell] setMenu:[self contextMenu:@"Disclosure"]];
    [paper addSubview:button];
    scroll=[[NSScrollView alloc] initWithFrame:NSMakeRect(36,56,340,132)];
    [scroll setBorderType:NSNoBorder];[scroll setHasVerticalScroller:NO];[scroll setHasHorizontalScroller:NO];
    outline=[[NSOutlineView alloc] initWithFrame:NSMakeRect(0,0,340,132)];
    NSSize defaultSpacing=[outline intercellSpacing];
    fprintf(stdout,"DEFAULT OUTLINE height=%.0f spacing=%.0f,%.0f indent=%.0f follows=%d\n",
        [outline rowHeight],defaultSpacing.width,defaultSpacing.height,[outline indentationPerLevel],[outline indentationMarkerFollowsCell]);
    fflush(stdout);
    column=[[NSTableColumn alloc] initWithIdentifier:@"Label"];[column setWidth:340];
    [outline addTableColumn:column];[outline setOutlineTableColumn:column];
    [outline setHeaderView:nil];[outline setCornerView:nil];[outline setIndentationPerLevel:16];
    [outline setIndentationMarkerFollowsCell:YES];[outline setIntercellSpacing:NSMakeSize(3,0)];
    [outline setAllowsEmptySelection:YES];[outline setAllowsMultipleSelection:YES];
    [outline setDataSource:self];[outline setDelegate:self];[outline setMenu:[self contextMenu:@"Outline"]];
    [scroll setDocumentView:outline];[paper addSubview:scroll];
    sink=[[NSTextField alloc] initWithFrame:NSMakeRect(36,208,250,22)];
    [sink setStringValue:@"Unchanged field"];[paper addSubview:sink];
    [sink setNextKeyView:button];[button setNextKeyView:outline];[outline setNextKeyView:sink];
    [window setAutorecalculatesKeyViewLoop:NO];
    axLabel=[[NSTextField alloc] initWithFrame:NSMakeRect(20,188,485,20)];
    [axLabel setEditable:NO];[axLabel setSelectable:NO];[axLabel setBordered:NO];[axLabel setDrawsBackground:NO];[paper addSubview:axLabel];
    label=[[NSTextField alloc] initWithFrame:NSMakeRect(20,239,485,20)];
    [label setEditable:NO];[label setSelectable:NO];[label setBordered:NO];[label setDrawsBackground:NO];[paper addSubview:label];
    [NSApp activateIgnoringOtherApps:YES];
    currentIndex=-1;[self next:nil];
}
@end

int main(void)
{
    NSAutoreleasePool *pool=[[NSAutoreleasePool alloc] init];[NSApplication sharedApplication];
    DisclosureOriginal *probe=[[DisclosureOriginal alloc] init];
    NSMenu *main=[[NSMenu alloc] initWithTitle:@"Disclosure Reference"];
    NSMenuItem *item=[main addItemWithTitle:@"Reference" action:NULL keyEquivalent:@""];
    NSMenu *menu=[[NSMenu alloc] initWithTitle:@"Reference"];[main setSubmenu:menu forItem:item];
    [[menu addItemWithTitle:@"Next case" action:@selector(next:) keyEquivalent:@"n"] setTarget:probe];
    [[menu addItemWithTitle:@"Previous case" action:@selector(previous:) keyEquivalent:@"p"] setTarget:probe];
    [[menu addItemWithTitle:@"Behavior" action:@selector(behavior:) keyEquivalent:@"b"] setTarget:probe];
    [[menu addItemWithTitle:@"Rounded behavior" action:@selector(rounded:) keyEquivalent:@"r"] setTarget:probe];
    [[menu addItemWithTitle:@"Outline behavior" action:@selector(tree:) keyEquivalent:@"o"] setTarget:probe];
    [[menu addItemWithTitle:@"Accessibility" action:@selector(queryAccessibility:) keyEquivalent:@"a"] setTarget:probe];
    [[menu addItemWithTitle:@"Print state" action:@selector(status:) keyEquivalent:@"s"] setTarget:probe];
    [[menu addItemWithTitle:@"Quit" action:@selector(terminate:) keyEquivalent:@"q"] setTarget:NSApp];
    [NSApp setMainMenu:main];[probe open];[NSCursor hide];[NSApp run];[NSCursor unhide];[pool drain];return 0;
}
