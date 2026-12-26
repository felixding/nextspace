#import <AppKit/AppKit.h>
#import <Foundation/Foundation.h>
#include <fcntl.h>
#include <unistd.h>
#include <string.h>

@interface NSComboBox (ComboQualification)
- (BOOL)nxsThemedComboBox;
- (BOOL)nxsComboExpanded;
- (BOOL)nxsSetComboExpanded:(BOOL)expanded;
- (NSRect)nxsComboButtonRect;
- (NSRect)nxsComboListRect;
- (NSRect)nxsComboItemRect:(NSInteger)row;
- (NSString *)accessibilityRole;
- (NSArray *)accessibilityChildren;
@end
@interface NSComboBoxCell (ComboQualification)
- (id)accessibilityExpandedAttribute;
- (BOOL)accessibilityIsExpandedAttributeSettable;
- (void)accessibilitySetExpandedAttribute:(id)value;
@end
@interface NSObject (ComboQualificationPart)
- (NSString *)accessibilityRole;
- (NSArray *)accessibilityChildren;
- (NSString *)accessibilityLabel;
@end
@interface NSScroller (CompactQualification)
- (BOOL)nxsThemedScroller;
@end
@interface NSWindow (ComboListQualification)
- (BOOL)nxsComboPopup;
- (BOOL)nxsComboPopupAbove;
@end

static NSArray *rectArray(NSRect rect)
{
    return @[@(rect.origin.x),@(rect.origin.y),@(rect.size.width),@(rect.size.height)];
}

static void emit(NSDictionary *record)
{
    NSData *json=[NSJSONSerialization dataWithJSONObject:record options:0 error:NULL];
    if(!json){fprintf(stderr,"Invalid qualification record\n");return;}
    fwrite([json bytes],1,[json length],stdout);fputc('\n',stdout);fflush(stdout);
}

@interface ComboApplication : NSApplication @end
@implementation ComboApplication
- (void)sendEvent:(NSEvent *)event
{
    if([event type]==NSKeyDown||[event type]==NSFlagsChanged)
        emit(@{@"event":@"key",@"code":@([event keyCode]),@"flags":@([event modifierFlags]),
            @"characters":[event characters]?:@"",@"type":@([event type])});
    [super sendEvent:event];
}
@end

@interface ComboPaper : NSView { NSColor *color; }
- (void)setPaperColor:(NSColor *)value;
@end
@implementation ComboPaper
- (BOOL)isFlipped {return YES;}
- (BOOL)isOpaque {return YES;}
- (void)setPaperColor:(NSColor *)value
{
    [value retain];[color release];color=value;[self setNeedsDisplay:YES];
}
- (void)drawRect:(NSRect)rect {[(color?:[NSColor whiteColor]) set];NSRectFill(rect);}
- (void)dealloc {[color release];[super dealloc];}
@end

@interface ComboProbe : NSObject <NSComboBoxDelegate,NSComboBoxDataSource,NSWindowDelegate> {
    NSWindow *window,*other;
    ComboPaper *paper;
    NSComboBox *combo;
    NSScroller *compact;
    NSTextField *sink;
    NSMutableData *input;
    NSDictionary *defaults;
    NSArray *items;
    NSInteger actions,changes,willOpen,willClose,selectionChanging,selectionChanged,menuActions;
    BOOL held;
}
@end
@implementation ComboProbe
- (void)action:(id)sender {actions++;}
- (void)customAction:(id)sender {menuActions++;}
- (void)compactAction:(NSScroller *)sender
{
    emit(@{ @"event":@"compact-action", @"part":@([sender hitPart]), @"value":@([sender floatValue]) });
}
- (void)controlTextDidChange:(NSNotification *)note {if([note object]==combo)changes++;}
- (void)comboBoxWillPopUp:(NSNotification *)note {willOpen++;}
- (void)comboBoxWillDismiss:(NSNotification *)note {willClose++;}
- (void)comboBoxSelectionIsChanging:(NSNotification *)note {selectionChanging++;}
- (void)comboBoxSelectionDidChange:(NSNotification *)note {selectionChanged++;}
- (NSInteger)numberOfItemsInComboBox:(NSComboBox *)sender {return [items count];}
- (id)comboBox:(NSComboBox *)sender objectValueForItemAtIndex:(NSInteger)index {return [items objectAtIndex:index];}
- (NSUInteger)comboBox:(NSComboBox *)sender indexOfItemWithStringValue:(NSString *)value {return [items indexOfObject:value];}
- (NSString *)comboBox:(NSComboBox *)sender completedString:(NSString *)value
{
    for(NSString *item in items)if([item hasPrefix:value])return item;
    return value;
}
- (NSDictionary *)scrollerInfo:(NSScroller *)scroller
{
    if(!scroller)return @{};
    NSRect frame=[scroller frame];NSMutableArray *parts=[NSMutableArray array];
    for(int part=1;part<=6;part++)[parts addObject:rectArray([scroller rectForPart:part])];
    NSRect screen=[[scroller window] convertRectToScreen:[scroller convertRect:[scroller bounds] toView:nil]];
    return @{@"x":@(NSMinX(frame)),@"y":@(NSMinY(frame)),@"w":@(NSWidth(frame)),@"h":@(NSHeight(frame)),
        @"screen":rectArray(screen),@"parts":parts,@"enabled":@([scroller isEnabled]),
        @"value":@([scroller floatValue]),@"proportion":@([scroller knobProportion]),
        @"size":@([scroller controlSize]),@"usable":@([scroller usableParts]),
        @"widthAPI":@([NSScroller scrollerWidthForControlSize:[scroller controlSize]]),@"themed":@([scroller nxsThemedScroller])};
}
- (NSDictionary *)popupInfo
{
    for(NSWindow *candidate in [NSApp windows]){
        if(![candidate isVisible]||![candidate respondsToSelector:@selector(nxsComboPopup)]||![candidate nxsComboPopup])continue;
        for(NSView *view in [[candidate contentView] subviews])
            if([view isKindOfClass:[NSScrollView class]]){
                NSScroller *bar=[(NSScrollView *)view verticalScroller];
                return @{@"surface":rectArray([candidate frame]),@"above":@([candidate nxsComboPopupAbove]),
                         @"scroller":[self scrollerInfo:bar]};
            }
    }
    return @{};
}
- (void)publishState
{
    NSTextView *editor=(NSTextView *)[combo currentEditor];NSRect frame=[combo frame];
    NSRect screen=[window convertRectToScreen:[combo convertRect:[combo bounds] toView:nil]];
    NSRange selection=editor?[editor selectedRange]:NSMakeRange(0,0);
    NSRect clip=editor?[[editor superview] frame]:NSZeroRect;
    NSComboBoxCell *cell=[combo cell];NSSize natural=[cell cellSize];
    NSInteger selected=[combo indexOfSelectedItem];BOOL expanded=[combo nxsComboExpanded];
    NSMutableArray *rows=[NSMutableArray array];
    if(expanded)for(NSInteger row=0;row<[combo numberOfItems];row++)[rows addObject:rectArray([combo nxsComboItemRect:row])];
    NSDictionary *info=@{@"x":@(frame.origin.x),@"y":@(frame.origin.y),@"w":@(frame.size.width),@"h":@(frame.size.height),
        @"natural":@[@(natural.width),@(natural.height)],@"screen":rectArray(screen),@"title":rectArray([cell titleRectForBounds:[combo bounds]]),
        @"button":rectArray([combo nxsComboButtonRect]),@"clip":rectArray(clip),@"selection":@[@(selection.location),@(selection.length)],
        @"value":editor?[editor string]:[combo stringValue],@"selected":@(selected),
        @"enabled":@([combo isEnabled]),@"editable":@([combo isEditable]),@"focused":@(editor!=nil),
        @"bordered":@([combo isButtonBordered]),@"held":@(held),@"expanded":@(expanded),@"hasUndo":@(editor&&[[editor undoManager] canUndo]),
        @"visibleItems":@([combo numberOfVisibleItems]),@"itemHeight":@([combo itemHeight]),@"size":@([cell controlSize]),
        @"itemCount":@([combo numberOfItems]),@"usesDataSource":@([combo usesDataSource]),@"tint":@([cell controlTint]),@"themed":@([combo nxsThemedComboBox]),
        @"identity":[NSString stringWithFormat:@"%p",combo]};
    NSMutableArray *nativeParts=[NSMutableArray array];
    for(id part in [combo accessibilityChildren])[nativeParts addObject:@{@"role":[part accessibilityRole],
        @"label":[part accessibilityLabel],@"children":@([[part accessibilityChildren] count])}];
    NSDictionary *nativeAX=@{@"role":[combo accessibilityRole],@"expanded":[cell accessibilityExpandedAttribute],
        @"settable":@([cell accessibilityIsExpandedAttributeSettable]),@"parts":nativeParts};
    emit(@{@"event":@"state",@"combo":info,@"compact":[self scrollerInfo:compact],@"popup":[self popupInfo],@"nativeAX":nativeAX,@"sinkFocused":@([sink currentEditor]!=nil),@"list":rectArray([combo nxsComboListRect]),@"rows":rows,
        @"active":@([window isKeyWindow]),@"scale":@([window backingScaleFactor]),@"globalTint":@([NSColor currentControlTint]),
        @"actions":@(actions),@"changes":@(changes),@"willOpen":@(willOpen),@"willClose":@(willClose),
        @"selectionChanging":@(selectionChanging),@"selectionChanged":@(selectionChanged),@"menuActions":@(menuActions),
        @"command_key":[[NSUserDefaults standardUserDefaults] stringForKey:@"GSFirstCommandKey"]?:@"Alt_L"});
}
- (void)highlight:(BOOL)flag
{
    held=flag;[[combo cell] highlight:flag withFrame:[combo bounds] inView:combo];[combo setNeedsDisplay:YES];
}
- (void)globalTint:(NSNumber *)tint
{
    NSMutableDictionary *args=[NSMutableDictionary dictionaryWithDictionary:defaults];
    args[@"AppleAquaColorVariant"]=tint;
    NSUserDefaults *preferences=[NSUserDefaults standardUserDefaults];
    [preferences removeVolatileDomainForName:NSArgumentDomain];[preferences setVolatileDomain:args forName:NSArgumentDomain];
}
- (void)configure:(NSDictionary *)settings
{
    [combo nxsSetComboExpanded:NO];
    [compact setHidden:YES];
    BOOL active=[settings[@"active"] boolValue];
    if(active){[other orderOut:nil];[window makeKeyAndOrderFront:nil];}
    [window makeFirstResponder:sink];
    [self highlight:NO];[combo setEnabled:YES];[combo setEditable:YES];[combo setSelectable:YES];[combo setCompletes:NO];
    [[combo cell] setMenu:nil];[combo setMenu:nil];
    NSInteger chosen=[combo indexOfSelectedItem];if(chosen>=0)[combo deselectItemAtIndex:chosen];
    if([combo usesDataSource]){[combo setDataSource:nil];[combo setUsesDataSource:NO];}
    NSComboBoxCell *cell=[combo cell];
    int size=[settings[@"size"] intValue];CGFloat fonts[]={13,11,9};
    [cell setControlSize:size];[combo setFont:[NSFont systemFontOfSize:fonts[size]]];
    [combo setFrame:NSMakeRect(36,50,[settings[@"width"] doubleValue],[settings[@"height"] doubleValue])];
    [combo setButtonBordered:[settings[@"bordered"] boolValue]];
    [combo setEditable:[settings[@"editable"] boolValue]];[combo setSelectable:YES];
    [combo setEnabled:[settings[@"enabled"] boolValue]];[combo setStringValue:settings[@"value"]?:@""];
    [cell setControlTint:[settings[@"tint"] intValue]];
    [self globalTint:settings[@"focus_tint"]];
    NSArray *rgb=settings[@"background"];
    [paper setPaperColor:[NSColor colorWithDeviceRed:[rgb[0] doubleValue]/255.0 green:[rgb[1] doubleValue]/255.0 blue:[rgb[2] doubleValue]/255.0 alpha:1]];
    if(!active)[other makeKeyAndOrderFront:nil];
    [self highlight:[settings[@"held"] boolValue]];
}
- (void)configureCompact:(NSDictionary *)settings
{
    [combo nxsSetComboExpanded:NO];[compact setHidden:NO];
    [self globalTint:settings[@"tint"]];
    [paper setPaperColor:[NSColor whiteColor]];
    [compact setFrame:NSMakeRect(440,45,11,[settings[@"length"] doubleValue])];
    [compact setFloatValue:[settings[@"value"] floatValue] knobProportion:[settings[@"proportion"] floatValue]];
    [compact setEnabled:[settings[@"enabled"] boolValue]];[compact setNeedsDisplay:YES];
    if([settings[@"active"] boolValue]){[other orderOut:nil];[window makeKeyAndOrderFront:nil];}
    else [other makeKeyAndOrderFront:nil];
}
- (void)handle:(NSString *)line
{
    if([line isEqual:@"state"]){[self publishState];return;}
    if([line hasPrefix:@"configure "]){
        NSData *data=[[line substringFromIndex:10] dataUsingEncoding:NSUTF8StringEncoding];
        NSDictionary *settings=[NSJSONSerialization JSONObjectWithData:data options:0 error:NULL];
        if(settings)[self configure:settings];
    }else if([line hasPrefix:@"compact "]){
        NSData *data=[[line substringFromIndex:8] dataUsingEncoding:NSUTF8StringEncoding];
        NSDictionary *settings=[NSJSONSerialization JSONObjectWithData:data options:0 error:NULL];
        if(settings)[self configureCompact:settings];
    }else if([line isEqual:@"position-bottom"]||[line isEqual:@"position-top"]){
        [combo setFrameOrigin:NSMakePoint(36,[line isEqual:@"position-bottom"]?255:50)];
        [paper setNeedsDisplay:YES];
    }
    else if([line isEqual:@"focus-sink"])[window makeFirstResponder:sink];
    else if([line isEqual:@"active"]){[other orderOut:nil];[window makeKeyAndOrderFront:nil];}
    else if([line isEqual:@"inactive"])[other makeKeyAndOrderFront:nil];
    else if([line isEqual:@"held"])[self highlight:YES];
    else if([line isEqual:@"released"])[self highlight:NO];
    else if([line isEqual:@"disable"])[combo setEnabled:NO];
    else if([line isEqual:@"enable"])[combo setEnabled:YES];
    else if([line isEqual:@"complete-on"])[combo setCompletes:YES];
    else if([line isEqual:@"complete-off"])[combo setCompletes:NO];
    else if([line isEqual:@"source-on"]){[window makeFirstResponder:sink];[combo setUsesDataSource:YES];[combo setDataSource:self];[combo reloadData];}
    else if([line isEqual:@"source-off"]){[window makeFirstResponder:sink];[combo setDataSource:nil];[combo setUsesDataSource:NO];[combo reloadData];}
    else if([line hasPrefix:@"select "])[combo selectItemAtIndex:[[line substringFromIndex:7] integerValue]];
    else if([line hasPrefix:@"visible "])[combo setNumberOfVisibleItems:[[line substringFromIndex:8] integerValue]];
    else if([line hasPrefix:@"row-height "])[combo setItemHeight:[[line substringFromIndex:11] doubleValue]];
    else if([line isEqual:@"custom-menu"]){
        NSMenu *menu=[[[NSMenu alloc] initWithTitle:@"Combo Context"] autorelease];
        id<NSMenuItem> item=[menu addItemWithTitle:@"Custom Choice" action:@selector(customAction:) keyEquivalent:@""];[item setTarget:self];
        [[combo cell] setMenu:menu];
    }else if([line isEqual:@"resize"]){[combo setFrameSize:NSMakeSize(197,33)];}
    else if([line isEqual:@"narrow"]){[combo setFrameSize:NSMakeSize(62,26)];}
    else if([line isEqual:@"native-open"])[[combo cell] accessibilitySetExpandedAttribute:@(YES)];
    else if([line isEqual:@"native-close"])[[combo cell] accessibilitySetExpandedAttribute:@(NO)];
    else if([line isEqual:@"dismiss"])[combo nxsSetComboExpanded:NO];
    else if([line isEqual:@"compact-timing"]){
        NSMutableArray *times=[NSMutableArray array];
        for(int i=0;i<12;i++){
            NSTimeInterval start=[NSDate timeIntervalSinceReferenceDate];
            [compact setFloatValue:(i+.25)/12.];[window displayIfNeeded];[window flushWindow];
            [times addObject:@(([NSDate timeIntervalSinceReferenceDate]-start)*1000)];
        }
        emit(@{@"event":@"compact-timing",@"milliseconds":times});
    }else if([line isEqual:@"timing"]){
        NSMutableArray *times=[NSMutableArray array];
        for(int i=0;i<12;i++){
            NSTimeInterval start=[NSDate timeIntervalSinceReferenceDate];
            [self highlight:i%2];[combo displayIfNeeded];[window flushWindow];
            [times addObject:@(([NSDate timeIntervalSinceReferenceDate]-start)*1000)];
        }
        [self highlight:NO];emit(@{@"event":@"timing",@"milliseconds":times});
    }else if([line isEqual:@"quit"]){[combo nxsSetComboExpanded:NO];[NSApp stop:nil];}
    [combo setNeedsDisplay:YES];[window displayIfNeeded];[window flushWindow];
}
- (void)poll:(NSTimer *)timer
{
    char buffer[4096];ssize_t count=read(STDIN_FILENO,buffer,sizeof(buffer));
    if(count==0){[combo nxsSetComboExpanded:NO];[NSApp stop:nil];return;}
    if(count>0)[input appendBytes:buffer length:count];
    while(input.length){
        const char *bytes=input.bytes,*end=memchr(bytes,'\n',input.length);if(!end)break;
        NSUInteger n=end-bytes;NSString *line=[[[NSString alloc] initWithBytes:bytes length:n encoding:NSUTF8StringEncoding] autorelease];
        [input replaceBytesInRange:NSMakeRange(0,n+1) withBytes:NULL length:0];[self handle:line];
    }
}
- (void)open
{
    window=[[NSWindow alloc] initWithContentRect:NSMakeRect(0,0,680,290)
        styleMask:NSTitledWindowMask|NSClosableWindowMask|NSResizableWindowMask backing:NSBackingStoreBuffered defer:NO];
    [window setTitle:@"Combo Qualification GNUstep"];[window setDelegate:self];
    paper=[[[ComboPaper alloc] initWithFrame:NSMakeRect(0,0,680,290)] autorelease];
    [paper setPaperColor:[NSColor whiteColor]];[window setContentView:paper];
    combo=[[NSComboBox alloc] initWithFrame:NSMakeRect(36,50,120,26)];
    // The stock constructor supplies the default bezel, list and editor.
    [combo setToolTip:@"Qualification combo"];[combo setStringValue:@""];[combo setDelegate:self];[combo setTarget:self];[combo setAction:@selector(action:)];
    [[combo cell] setAllowsUndo:YES];[paper addSubview:combo];
    items=[@[@"Alpha",@"Beta",@"Gamma",@"Delta",@"Epsilon",@"Zeta",@"Eta"] retain];[combo addItemsWithObjectValues:items];
    compact=[[NSScroller alloc] initWithFrame:NSMakeRect(440,45,11,80)];
    [compact setControlSize:NSSmallControlSize];[compact setArrowsPosition:NSScrollerArrowsMaxEnd];
    [compact setFrame:NSMakeRect(440,45,11,80)];[compact setTarget:self];[compact setAction:@selector(compactAction:)];
    [compact setHidden:YES];[paper addSubview:compact];
    sink=[[NSTextField alloc] initWithFrame:NSMakeRect(36,225,125,22)];[sink setToolTip:@"Other field"];[paper addSubview:sink];
    [combo setNextKeyView:sink];[sink setNextKeyView:combo];
    other=[[NSWindow alloc] initWithContentRect:NSMakeRect(0,0,90,54) styleMask:NSTitledWindowMask backing:NSBackingStoreBuffered defer:NO];
    [other setTitle:@"Inactive combo target"];
    defaults=[[[NSUserDefaults standardUserDefaults] volatileDomainForName:NSArgumentDomain] copy];
    input=[NSMutableData new];fcntl(STDIN_FILENO,F_SETFL,fcntl(STDIN_FILENO,F_GETFL)|O_NONBLOCK);
    NSTimer *timer=[NSTimer timerWithTimeInterval:.02 target:self selector:@selector(poll:) userInfo:nil repeats:YES];
    [[NSRunLoop currentRunLoop] addTimer:timer forMode:NSDefaultRunLoopMode];
    [[NSRunLoop currentRunLoop] addTimer:timer forMode:NSEventTrackingRunLoopMode];
    [window center];[window makeKeyAndOrderFront:nil];[window makeFirstResponder:sink];
}
- (void)windowWillClose:(NSNotification *)note {[combo nxsSetComboExpanded:NO];[NSApp stop:nil];}
@end

int main(void)
{
    NSAutoreleasePool *pool=[NSAutoreleasePool new];[ComboApplication sharedApplication];
    NSMenu *main=[[NSMenu alloc] initWithTitle:@"Combo Qualification"];
    id<NSMenuItem> item=[main addItemWithTitle:@"Edit" action:NULL keyEquivalent:@""];
    NSMenu *edit=[[NSMenu alloc] initWithTitle:@"Edit"];[main setSubmenu:edit forItem:item];[edit setAutoenablesItems:NO];
    for(NSArray *command in @[@[@"Undo",@"undo:",@"z"],@[@"Cut",@"cut:",@"x"],@[@"Copy",@"copy:",@"c"],@[@"Paste",@"paste:",@"v"],@[@"Select All",@"selectAll:",@"a"]])
        [edit addItemWithTitle:command[0] action:NSSelectorFromString(command[1]) keyEquivalent:command[2]];
    [NSApp setMainMenu:main];ComboProbe *probe=[ComboProbe new];[probe open];[NSApp run];[pool drain];return 0;
}
