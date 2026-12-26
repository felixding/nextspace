#import <AppKit/AppKit.h>
#import <Foundation/Foundation.h>
#include <fcntl.h>
#include <unistd.h>
#include <string.h>

@interface NSApplication (DisclosureKeyboard)
- (BOOL)isFullKeyboardAccessEnabled;
- (void)setFullKeyboardAccessEnabled:(BOOL)value;
@end
@interface NSButton (DisclosureNative)
- (BOOL)_nxsDisclosureButton;
- (NSString *)accessibilityRole;
- (NSArray *)accessibilityActionNames;
@end
@interface NSButtonCell (DisclosureNative)
- (NSString *)accessibilityRoleAttribute;
- (NSArray *)accessibilityAttributeNames;
- (NSArray *)accessibilityActionNames;
- (BOOL)accessibilityIsValueAttributeSettable;
- (void)accessibilityPerformAction:(NSString *)name;
@end
@interface NSOutlineView (DisclosureNative)
- (BOOL)nxsThemedOutlineDisclosure;
- (NSArray *)accessibilityRows;
@end
@interface NSObject (DisclosureNativeRow)
- (id)nxsOutlineItem;
- (NSString *)accessibilityRole;
- (NSString *)accessibilitySubrole;
- (NSNumber *)accessibilityDisclosingAttribute;
- (NSNumber *)accessibilityDisclosureLevelAttribute;
- (BOOL)accessibilityIsDisclosingAttributeSettable;
- (void)accessibilitySetDisclosingAttribute:(id)value;
- (NSArray *)accessibilityDisclosedRowsAttribute;
- (id)accessibilityDisclosedByRowAttribute;
@end

static NSArray *rectArray(NSRect r) {return @[@(r.origin.x),@(r.origin.y),@(r.size.width),@(r.size.height)];}
static NSDictionary *rectRecord(NSRect r)
{return @{@"x":@(r.origin.x),@"y":@(r.origin.y),@"w":@(r.size.width),@"h":@(r.size.height)};}

static void emit(NSDictionary *value)
{
    NSData *data=[NSJSONSerialization dataWithJSONObject:value options:0 error:NULL];
    if(data){fwrite([data bytes],1,[data length],stdout);fputc('\n',stdout);fflush(stdout);}
}

@interface DisclosureApplication : NSApplication @end
@implementation DisclosureApplication
- (void)sendEvent:(NSEvent *)event
{
    if([event type]==NSKeyDown||[event type]==NSFlagsChanged)
        emit(@{@"event":@"key",@"code":@([event keyCode]),@"flags":@([event modifierFlags]),
          @"characters":[event characters]?:@""});
    [super sendEvent:event];
}
@end

@interface DisclosurePaper : NSView { NSColor *color; }
- (void)setPaperColor:(NSColor *)value;
@end
@implementation DisclosurePaper
- (BOOL)isFlipped {return YES;}
- (BOOL)isOpaque {return YES;}
- (void)setPaperColor:(NSColor *)value {[value retain];[color release];color=value;[self setNeedsDisplay:YES];}
- (void)drawRect:(NSRect)rect {[(color?:[NSColor whiteColor]) set];NSRectFill(rect);}
- (void)dealloc {[color release];[super dealloc];}
@end

// These project-owned primitives are intentionally different from the stock
// indicator. Transparent corners expose any second marker underneath.
static NSInteger primaryCalls,alternateCalls,interiorCalls,bezelCalls,delegateCalls;
static NSRect lastArt;
static CGFloat lastOpacity;
static BOOL lastHeld;
static void clientMark(NSRect r,BOOL alternate)
{
    lastArt=r;
    NSColor *ink=alternate?[NSColor magentaColor]:[NSColor blueColor];
    [ink set];
    NSRectFill(NSMakeRect(NSMinX(r),NSMinY(r),4,12));
    NSRectFill(NSMakeRect(NSMinX(r)+4,NSMinY(r)+4,8,4));
    [[NSColor blackColor] set];
    NSRectFill(NSMakeRect(NSMinX(r)+4,NSMinY(r)+4,4,4));
}

@interface CallerMarker : NSImage {
    BOOL alternate,oversize;
}
- (instancetype)initAlternate:(BOOL)second oversize:(BOOL)bleed;
@end
@implementation CallerMarker
- (instancetype)initAlternate:(BOOL)second oversize:(BOOL)bleed
{
    if((self=[super initWithSize:NSMakeSize(12,12)])){alternate=second;oversize=bleed;}
    return self;
}
- (void)drawInRect:(NSRect)r fromRect:(NSRect)source operation:(NSCompositingOperation)op
          fraction:(CGFloat)opacity respectFlipped:(BOOL)flipped hints:(NSDictionary *)hints
{
    if(alternate)alternateCalls++;else primaryCalls++;
    lastOpacity=opacity;
    if(oversize){
        [[NSColor redColor] set];
        NSRectFill(NSInsetRect(r,-12,-12));
    }
    clientMark(r,alternate);
}
@end

@interface ClientDisclosureCell : NSButtonCell @end
@implementation ClientDisclosureCell
- (void)drawBezelWithFrame:(NSRect)r inView:(NSView *)view
{
    bezelCalls++;
    lastHeld=[self isHighlighted];
}
- (void)drawInteriorWithFrame:(NSRect)r inView:(NSView *)view
{
    interiorCalls++;
    clientMark(NSMakeRect(NSMidX(r)-6,NSMidY(r)-6,12,12),[self state]!=NSOffState);
}
@end

@interface DisclosureProbe : NSObject <NSWindowDelegate> {
    NSWindow *window,*other;
    DisclosurePaper *paper;
    NSButton *button;
    NSOutlineView *outline;
    NSScrollView *scroll;
    NSTableColumn *column;
    NSTextField *sink,*label;
    NSArray *roots,*branch,*nested,*otherChildren;
    NSDictionary *initialArguments,*stockDefaults;
    id initialKeyboard;
    NSMutableData *input;
    NSInteger actions,menuActions,viewMenuActions,expansions,collapses,selectionChanges,vetoes;
    BOOL configuring,restored;
    NSString *clientMode;
    CallerMarker *primary,*alternate,*oversized;
    NSButton *custom;
}
@end

@implementation DisclosureProbe
- (NSArray *)children:(id)item
{
    if(!item)return roots;
    if([item isEqual:@"Root"])return branch;
    if([item isEqual:@"Branch"])return nested;
    if([item isEqual:@"Other"])return otherChildren;
    return @[];
}
- (NSInteger)outlineView:(NSOutlineView *)sender numberOfChildrenOfItem:(id)item{return [[self children:item] count];}
- (id)outlineView:(NSOutlineView *)sender child:(NSInteger)index ofItem:(id)item{return [self children:item][index];}
- (BOOL)outlineView:(NSOutlineView *)sender isItemExpandable:(id)item{return [[self children:item] count]>0;}
- (id)outlineView:(NSOutlineView *)sender objectValueForTableColumn:(NSTableColumn *)col byItem:(id)item{return item;}
- (BOOL)outlineView:(NSOutlineView *)sender shouldExpandItem:(id)item
{
    if([item isEqual:@"Other"]){if(!configuring)vetoes++;return NO;}
    return YES;
}
- (void)outlineViewItemDidExpand:(NSNotification *)note
{
    if(!configuring){expansions++;emit(@{@"event":@"expand",@"item":note.userInfo[@"NSObject"]?:@""});}
}
- (void)outlineViewItemDidCollapse:(NSNotification *)note
{
    if(!configuring){collapses++;emit(@{@"event":@"collapse",@"item":note.userInfo[@"NSObject"]?:@""});}
}
- (void)outlineViewSelectionDidChange:(NSNotification *)note {if(!configuring)selectionChanges++;}
- (void)outlineView:(NSOutlineView *)sender willDisplayOutlineCell:(NSCell *)cell
     forTableColumn:(NSTableColumn *)tableColumn item:(id)item
{
    if(clientMode&&[item isEqual:@"Root"]){
        NSButtonCell *buttonCell=(NSButtonCell *)cell;
        delegateCalls++;
        lastHeld=[cell isHighlighted];
        if([clientMode isEqual:@"none"])[cell setImage:nil];
        else if([clientMode isEqual:@"hide"])[buttonCell setImagePosition:NSNoImage];
        else if([clientMode isEqual:@"pair"]){
            [cell setImage:primary];[buttonCell setAlternateImage:alternate];
        }else if([clientMode isEqual:@"replacement"])[cell setImage:alternate];
        else if([clientMode isEqual:@"clipped"])[cell setImage:oversized];
        else if([clientMode isEqual:@"primary"]||[clientMode isEqual:@"disabled"]){
            [cell setImage:primary];
            if([clientMode isEqual:@"disabled"])[cell setEnabled:NO];
        }
    }
    if(!configuring&&[cell isHighlighted])emit(@{@"event":@"marker-highlighted",@"item":item});
}
- (void)action:(id)sender
{
    actions++;emit(@{@"event":@"action",@"count":@(actions),@"state":@([sender state]),
        @"held":@([[sender cell] isHighlighted]),@"sender":@(sender==button||sender==custom)});
}
- (void)menuAction:(id)sender
{
    if([sender tag]==1)viewMenuActions++;else menuActions++;
    emit(@{@"event":@"menu-action",@"tag":@([sender tag])});
}
- (NSMenu *)menu:(NSString *)title tag:(NSInteger)tag
{
    NSMenu *menu=[[[NSMenu alloc] initWithTitle:title] autorelease];
    id<NSMenuItem> item=[menu addItemWithTitle:title action:@selector(menuAction:) keyEquivalent:@""];
    [item setTarget:self];[item setTag:tag];return menu;
}
- (NSString *)first
{
    id focus=[window firstResponder];
    return focus==button?@"button":focus==outline?@"outline":(focus==sink||focus==[sink currentEditor])?@"sink":@"other";
}
- (NSArray *)nativeRows
{
    NSMutableArray *rows=[NSMutableArray array];
    for(id row in [outline accessibilityRows]){
        NSMutableArray *children=[NSMutableArray array];
        for(id child in [row accessibilityDisclosedRowsAttribute])[children addObject:[child nxsOutlineItem]];
        id parent=[row accessibilityDisclosedByRowAttribute];
        [rows addObject:@{@"item":[row nxsOutlineItem],@"role":[row accessibilityRole],
          @"subrole":[row accessibilitySubrole],@"expanded":[row accessibilityDisclosingAttribute],
          @"level":[row accessibilityDisclosureLevelAttribute],@"settable":@([row accessibilityIsDisclosingAttributeSettable]),
          @"parent":parent?[parent nxsOutlineItem]:NSNull.null,@"children":children}];
    }
    return rows;
}
- (void)publishState
{
    NSButtonCell *cell=[button cell];NSSize natural=[cell cellSize];
    NSMutableDictionary *buttonState=[NSMutableDictionary dictionaryWithDictionary:rectRecord([button frame])];
    [buttonState addEntriesFromDictionary:@{@"style":@([cell bezelStyle]),@"size":@([cell controlSize]),
      @"tint":@([cell controlTint]),@"enabled":@([button isEnabled]),@"expanded":@([button state]!=NSOffState),
      @"held":@([cell isHighlighted]),@"focused":@([window firstResponder]==button),
      @"showsFirstResponder":@([cell showsFirstResponder]),@"themed":@([button _nxsDisclosureButton]),
      @"natural":@[@(natural.width),@(natural.height)],@"identity":[NSString stringWithFormat:@"%p",button],
      @"cellRole":[cell accessibilityRoleAttribute]?:@"",@"cellAttributes":[cell accessibilityAttributeNames]?:@[],
      @"cellActions":[cell accessibilityActionNames]?:@[],@"cellValueSettable":@([cell accessibilityIsValueAttributeSettable]),
      @"role":[button accessibilityRole]?:@"",@"actions":[button accessibilityActionNames]?:@[]}];
    NSMutableArray *rows=[NSMutableArray array],*selected=[NSMutableArray array];
    for(NSInteger row=0;row<[outline numberOfRows];row++){
        id item=[outline itemAtRow:row];
        NSRect mark=[outline frameOfOutlineCellAtRow:row],content=[outline frameOfCellAtColumn:0 row:row],line=[outline rectOfRow:row];
        [rows addObject:@{@"item":item,@"expanded":@([outline isItemExpanded:item]),@"expandable":@([outline isExpandable:item]),
          @"level":@([outline levelForRow:row]),@"row":rectArray(line),@"marker":rectArray(mark),
          @"content":rectArray(content),@"paperMarker":rectRecord([outline convertRect:mark toView:paper]),
          @"paperRow":rectRecord([outline convertRect:line toView:paper])}];
        if([outline isRowSelected:row])[selected addObject:item];
    }
    NSSize spacing=[outline intercellSpacing];NSRect columnRect=[outline rectOfColumn:0];
    NSDictionary *tree=@{@"rows":rows,@"selected":selected,@"focus":@([window firstResponder]==outline),
      @"enabled":@([outline isEnabled]),@"themed":@([outline nxsThemedOutlineDisclosure]),
      @"indent":@([outline indentationPerLevel]),@"follows":@([outline indentationMarkerFollowsCell]),
      @"rowHeight":@([outline rowHeight]),@"spacing":@[@(spacing.width),@(spacing.height)],
      @"column":rectArray(columnRect),@"visible":rectArray([outline visibleRect]),@"scroll":@([scroll hasVerticalScroller]),
      @"identity":[NSString stringWithFormat:@"%p",outline],@"nativeAX":[self nativeRows]};
    NSText *editor=[sink currentEditor];NSRange selection=editor?[editor selectedRange]:NSMakeRange(0,0);
    emit(@{@"event":@"state",@"button":buttonState,@"tree":tree,@"first":[self first],@"stockDefaults":stockDefaults,
      @"client":@{@"mode":clientMode?:@"stock",@"primary":@(primaryCalls),@"alternate":@(alternateCalls),
        @"interior":@(interiorCalls),@"bezel":@(bezelCalls),@"delegate":@(delegateCalls),
        @"frame":rectArray(lastArt),@"fraction":@(lastOpacity),@"held":@(lastHeld),
        @"customFrame":rectRecord([custom frame]),@"customFocused":@([window firstResponder]==custom),
        @"customState":@([custom state]),@"customHeld":@([[custom cell] isHighlighted])},
      @"sinkValue":editor?[editor string]:[sink stringValue],@"sinkSelection":@[@(selection.location),@(selection.length)],
      @"sink":rectRecord([sink frame]),@"active":@([window isKeyWindow]),@"globalTint":@([NSColor currentControlTint]),
      @"scale":@([window backingScaleFactor]),@"actions":@(actions),@"menuActions":@(menuActions),
      @"viewMenuActions":@(viewMenuActions),@"expansions":@(expansions),@"collapses":@(collapses),
      @"selectionChanges":@(selectionChanges),@"vetoes":@(vetoes),@"keyboard":@([NSApp isFullKeyboardAccessEnabled]),
      @"command_key":[[NSUserDefaults standardUserDefaults] stringForKey:@"GSFirstCommandKey"]?:@"Alt_L",
      @"alternate_key":[[NSUserDefaults standardUserDefaults] stringForKey:@"GSFirstAlternateKey"]?:@"Super_L"});
}
- (void)paper:(NSArray *)rgb
{
    NSColor *color=[NSColor colorWithDeviceRed:[rgb[0] doubleValue]/255 green:[rgb[1] doubleValue]/255
        blue:[rgb[2] doubleValue]/255 alpha:1];
    [paper setPaperColor:color];[window setBackgroundColor:color];[outline setBackgroundColor:color];
}
- (void)configure:(NSDictionary *)settings
{
    configuring=YES;
    if(clientMode){
        [clientMode release];clientMode=nil;[custom setHidden:YES];
        [button setImage:nil];[button setAlternateImage:nil];[button setImagePosition:NSNoImage];
        [scroll setFrameOrigin:NSMakePoint(36,56)];
    }
    [other orderOut:nil];[window makeKeyAndOrderFront:nil];[window makeFirstResponder:sink];
    NSMutableDictionary *args=[NSMutableDictionary dictionaryWithDictionary:initialArguments];
    args[@"AppleAquaColorVariant"]=settings[@"tint"];
    if(settings[@"highlight"]){args[@"AppleHighlightColor"]=settings[@"highlight"];args[@"NSAlternateListHighlightCompatibility_10_1"]=@NO;}
    NSUserDefaults *defaults=[NSUserDefaults standardUserDefaults];
    [defaults removeVolatileDomainForName:NSArgumentDomain];[defaults setVolatileDomain:args forName:NSArgumentDomain];
    [self paper:settings[@"paper_background"]?:settings[@"background"]?:@[@255,@255,@255]];
    int style=[settings[@"style"] intValue];BOOL active=[settings[@"active"] boolValue];
    [button setHidden:style==0];[scroll setHidden:style!=0];[button setEnabled:YES];
    [[button cell] setHighlighted:NO];[button setMenu:nil];[[button cell] setMenu:nil];[outline setMenu:nil];
    if(style){
        [sink setNextKeyView:button];[button setNextKeyView:sink];
        [button setButtonType:NSPushOnPushOffButton];[button setBezelStyle:style];
        [button setFrame:NSMakeRect(36,56,[settings[@"width"] doubleValue],[settings[@"height"] doubleValue])];
        NSButtonCell *cell=[button cell];[cell setControlSize:[settings[@"size"] intValue]];
        [cell setControlTint:[settings[@"cell_tint"] intValue]];
        [button setState:[settings[@"expanded"] boolValue]?NSOnState:NSOffState];
        [button setEnabled:[settings[@"enabled"] boolValue]];
        if(active&&[settings[@"focused"] boolValue])[window makeFirstResponder:button];
        [cell setHighlighted:[settings[@"held"] boolValue]];
    }else{
        [sink setNextKeyView:outline];[outline setNextKeyView:sink];[outline setEnabled:YES];
        [outline collapseItem:@"Root" collapseChildren:YES];[outline collapseItem:@"Other" collapseChildren:YES];
        [outline deselectAll:nil];[outline setIndentationPerLevel:16];[outline setIndentationMarkerFollowsCell:YES];
        [outline setIntercellSpacing:NSMakeSize(3,0)];[outline setRowHeight:[settings[@"height"] doubleValue]];
        [scroll setFrame:NSMakeRect(36,56,340,132)];[scroll setHasVerticalScroller:NO];[column setWidth:340];
        [[[scroll contentView] documentView] setFrameSize:NSMakeSize(340,132)];
        [outline tile];[outline scrollRowToVisible:0];
        if([settings[@"expanded"] boolValue])[outline expandItem:@"Root"];
        if([settings[@"selected"] boolValue]){
            [outline selectRowIndexes:[NSIndexSet indexSetWithIndex:0] byExtendingSelection:NO];
            [window makeFirstResponder:outline];
        }
        [outline setEnabled:[settings[@"enabled"] boolValue]];
    }
    // The driver waits for this window to own the seat before transferring
    // key status to the inactive-window fixture.
    [label setStringValue:style?@"Native disclosure button":@"Native outline rows"];
    configuring=NO;
}
- (void)restore
{
    if(!restored){
        restored=YES;NSUserDefaults *defaults=[NSUserDefaults standardUserDefaults];
        NSMutableDictionary *domain=[NSMutableDictionary dictionaryWithDictionary:[defaults persistentDomainForName:NSGlobalDomain]?:@{}];
        if(initialKeyboard)domain[@"NSKeyboardUIMode"]=initialKeyboard;else [domain removeObjectForKey:@"NSKeyboardUIMode"];
        [defaults setPersistentDomain:domain forName:NSGlobalDomain];[defaults synchronize];
        [defaults removeVolatileDomainForName:NSArgumentDomain];
        [defaults setVolatileDomain:initialArguments forName:NSArgumentDomain];
    }
    id mode=[[[NSUserDefaults standardUserDefaults] persistentDomainForName:NSGlobalDomain] objectForKey:@"NSKeyboardUIMode"];
    emit(@{@"event":@"restored",@"keyboardRestored":@(mode==initialKeyboard||[mode isEqual:initialKeyboard]),
      @"argumentsRestored":@([[[NSUserDefaults standardUserDefaults] volatileDomainForName:NSArgumentDomain] isEqual:initialArguments])});
}
- (void)client:(NSString *)mode
{
    [clientMode release];clientMode=[mode copy];
    if(!primary){
        primary=[[CallerMarker alloc] initAlternate:NO oversize:NO];
        alternate=[[CallerMarker alloc] initAlternate:YES oversize:NO];
        oversized=[[CallerMarker alloc] initAlternate:NO oversize:YES];
    }
    if([scroll isHidden]){
        BOOL drawn=[mode isEqual:@"interior"];
        if(!custom){
            custom=[[NSButton alloc] initWithFrame:NSMakeRect(36,56,28,28)];
            ClientDisclosureCell *cell=[[[ClientDisclosureCell alloc] init] autorelease];
            [custom setCell:cell];[custom setTitle:@""];[custom setButtonType:NSPushOnPushOffButton];
            [custom setTarget:self];[custom setAction:@selector(action:)];
            [custom setToolTip:@"Application disclosure"];[paper addSubview:custom];
        }
        [custom setHidden:!drawn];[button setHidden:drawn];
        if(drawn){
            [custom setBezelStyle:[button bezelStyle]];[custom setState:NSOffState];
            [sink setNextKeyView:custom];[custom setNextKeyView:sink];
        }else{
            [button setFrame:NSMakeRect(36,56,28,28)];
            [button setButtonType:NSToggleButton];
            [button setHighlightsBy:NSContentsCellMask];
            [button setState:NSOffState];
            [button setImage:[mode isEqual:@"none"]?nil:([mode isEqual:@"replacement"]?alternate:primary)];
            [button setAlternateImage:[mode isEqual:@"pair"]?alternate:nil];
            [button setImagePosition:NSImageOnly];
        }
    }else{
        [scroll setFrameOrigin:NSMakePoint(38,56)];
        [outline setRowHeight:20];[outline tile];[outline scrollRowToVisible:0];
    }
    [paper setNeedsDisplay:YES];[outline setNeedsDisplay:YES];
}
- (void)handle:(NSString *)line
{
    if([line hasPrefix:@"client "]){
        [self client:[line substringFromIndex:7]];
    }else if([line isEqual:@"client-disable"]){
        [outline setEnabled:NO];[button setEnabled:NO];[custom setEnabled:NO];
        [window displayIfNeeded];[window flushWindow];return;
    }else if([line isEqual:@"client-enable"]){
        [outline setEnabled:YES];[button setEnabled:YES];[custom setEnabled:YES];
        [window displayIfNeeded];[window flushWindow];return;
    }else if([line isEqual:@"client-paint"]){
        // Count a single native paint pass apart from invalidations due to
        // tracking, changing first responder or accessibility requests.
        primaryCalls=alternateCalls=interiorCalls=bezelCalls=delegateCalls=0;
        lastArt=NSZeroRect;lastOpacity=0;lastHeld=NO;
        NSView *target=[scroll isHidden]?([button isHidden]?custom:button):outline;
        [target displayRect:[target bounds]];[window flushWindow];[self publishState];return;
    }else if([line isEqual:@"client-replace"]){
        if([scroll isHidden]){
            [button setImage:alternate];[button setAlternateImage:nil];
        }else{
            [clientMode release];clientMode=[@"replacement" copy];
            [outline setNeedsDisplayInRect:[outline rectOfRow:0]];
        }
        [window displayIfNeeded];[window flushWindow];return;
    }else if([line isEqual:@"client-omit"]){
        [clientMode release];clientMode=[@"none" copy];
        if([scroll isHidden]){
            [button setImage:nil];[button setAlternateImage:nil];
        }else [outline setNeedsDisplayInRect:[outline rectOfRow:0]];
        [window displayIfNeeded];[window flushWindow];return;
    }
    if([line isEqual:@"state"]){[self publishState];return;}
    if([line hasPrefix:@"configure "]){
        NSDictionary *settings=[NSJSONSerialization JSONObjectWithData:[[line substringFromIndex:10] dataUsingEncoding:NSUTF8StringEncoding] options:0 error:NULL];
        if(settings)[self configure:settings];
    }else if([line isEqual:@"active"]){[other orderOut:nil];[window makeKeyAndOrderFront:nil];}
    else if([line isEqual:@"inactive"])[other makeKeyAndOrderFront:nil];
    else if([line isEqual:@"focus-sink"])[window makeFirstResponder:sink];
    else if([line isEqual:@"focus-outline"])[window makeFirstResponder:outline];
    else if([line hasPrefix:@"button-geometry "]){
        NSString *operation=[line substringFromIndex:16];NSRect frame=[button frame];
        if([operation isEqual:@"move"])[button setFrameOrigin:NSMakePoint(112,88)];
        else if([operation isEqual:@"grow"])[button setFrameSize:NSMakeSize(frame.size.width+12,frame.size.height+8)];
        else if([operation isEqual:@"shrink"])[button setFrameSize:NSMakeSize(frame.size.width-12,frame.size.height-8)];
        else if([operation isEqual:@"return"]){frame.origin=NSMakePoint(36,56);[button setFrame:frame];}
        // Exercise native view invalidation without forcing the paper to repaint.
        [window displayIfNeeded];[window flushWindow];return;
    }
    else if([line isEqual:@"full-keyboard"]){if(![NSApp isFullKeyboardAccessEnabled])[NSApp setFullKeyboardAccessEnabled:YES];}
    else if([line isEqual:@"keyboard-off"])[NSApp setFullKeyboardAccessEnabled:NO];
    else if([line isEqual:@"button-menu"]){
        [[button cell] setMenu:[self menu:@"Cell fixture action" tag:0]];[button setMenu:[self menu:@"View fixture action" tag:1]];
    }else if([line isEqual:@"outline-menu"])[outline setMenu:[self menu:@"Outline fixture action" tag:2]];
    else if([line isEqual:@"cell-press"])[[button cell] accessibilityPerformAction:NSAccessibilityPressAction];
    else if([line isEqual:@"programmatic"])[button performClick:nil];
    else if([line isEqual:@"expand-native"])[outline expandItem:@"Root"];
    else if([line isEqual:@"collapse-native"])[outline collapseItem:@"Root" collapseChildren:YES];
    else if([line isEqual:@"ax-expand"])[[outline accessibilityRows][0] accessibilitySetDisclosingAttribute:@YES];
    else if([line isEqual:@"ax-collapse"])[[outline accessibilityRows][0] accessibilitySetDisclosingAttribute:@NO];
    else if([line hasPrefix:@"select "]){
        NSInteger row=[[line substringFromIndex:7] integerValue];
        [outline selectRowIndexes:[NSIndexSet indexSetWithIndex:row] byExtendingSelection:NO];
    }else if([line hasPrefix:@"geometry "]){
        NSArray *parts=[line componentsSeparatedByString:@" "];
        [outline setIndentationPerLevel:[parts[1] doubleValue]];
        [outline setIndentationMarkerFollowsCell:[parts[2] boolValue]];
        [outline setRowHeight:[parts[3] doubleValue]];[outline setIntercellSpacing:NSMakeSize(3,[parts[4] doubleValue])];
        [column setWidth:[parts[5] doubleValue]];[outline expandItem:@"Root"];[outline expandItem:@"Branch"];
    }else if([line isEqual:@"viewport-small"]){
        [scroll setFrameSize:NSMakeSize(250,60)];[scroll setHasVerticalScroller:YES];
        [outline expandItem:@"Root"];[outline expandItem:@"Branch"];[outline tile];
    }else if([line isEqual:@"viewport-reset"]){
        [scroll setFrameSize:NSMakeSize(340,132)];[scroll setHasVerticalScroller:NO];[outline tile];[outline scrollRowToVisible:0];
    }else if([line isEqual:@"restore"]){[self restore];return;}
    else if([line isEqual:@"quit"]){[self restore];[NSApp stop:nil];return;}
    [paper setNeedsDisplay:YES];[outline setNeedsDisplay:YES];[button setNeedsDisplay:YES];
    [window displayIfNeeded];[window flushWindow];
}
- (void)poll:(NSTimer *)timer
{
    char buffer[4096];ssize_t count=read(STDIN_FILENO,buffer,sizeof(buffer));
    if(!count){[self restore];[NSApp stop:nil];return;}
    if(count>0)[input appendBytes:buffer length:count];
    while(input.length){
        const char *bytes=input.bytes,*end=memchr(bytes,'\n',input.length);if(!end)break;
        NSUInteger n=end-bytes;NSString *line=[[[NSString alloc] initWithBytes:bytes length:n encoding:NSUTF8StringEncoding] autorelease];
        [input replaceBytesInRange:NSMakeRange(0,n+1) withBytes:NULL length:0];[self handle:line];
    }
}
- (void)open
{
    roots=[@[@"Root",@"Other",@"Leaf"] retain];branch=[@[@"Branch",@"First child"] retain];
    nested=[@[@"Grandchild"] retain];otherChildren=[@[@"Other child"] retain];
    window=[[NSWindow alloc] initWithContentRect:NSMakeRect(0,0,520,272)
        styleMask:NSTitledWindowMask|NSClosableWindowMask|NSResizableWindowMask backing:NSBackingStoreBuffered defer:NO];
    [window setTitle:@"Disclosure Qualification GNUstep"];[window setDelegate:self];
    paper=[[[DisclosurePaper alloc] initWithFrame:NSMakeRect(0,0,520,272)] autorelease];[window setContentView:paper];
    button=[[NSButton alloc] initWithFrame:NSMakeRect(36,56,13,13)];[button setTitle:@""];
    [button setButtonType:NSPushOnPushOffButton];[button setBezelStyle:NSDisclosureBezelStyle];
    [button setTarget:self];[button setAction:@selector(action:)];[button setToolTip:@"Qualification disclosure"];[paper addSubview:button];
    scroll=[[NSScrollView alloc] initWithFrame:NSMakeRect(36,56,340,132)];[scroll setBorderType:NSNoBorder];
    outline=[[NSOutlineView alloc] initWithFrame:NSMakeRect(0,0,340,132)];
    NSSize defaultSpacing=[outline intercellSpacing];
    stockDefaults=[@{@"rowHeight":@([outline rowHeight]),@"spacing":@[@(defaultSpacing.width),@(defaultSpacing.height)],
        @"indent":@([outline indentationPerLevel]),@"follows":@([outline indentationMarkerFollowsCell])} retain];
    column=[[NSTableColumn alloc] initWithIdentifier:@"Label"];[column setWidth:340];
    [outline addTableColumn:column];[outline setOutlineTableColumn:column];[outline setHeaderView:nil];[outline setCornerView:nil];
    [outline setDrawsGrid:NO];[outline setAllowsEmptySelection:YES];[outline setAllowsMultipleSelection:YES];
    [outline setIndentationPerLevel:16];[outline setIndentationMarkerFollowsCell:YES];[outline setIntercellSpacing:NSMakeSize(3,0)];
    [outline setRowHeight:17];[outline setDataSource:self];[outline setDelegate:self];[outline setToolTip:@"Qualification outline"];
    [scroll setDocumentView:outline];[paper addSubview:scroll];[scroll setHidden:YES];
    sink=[[NSTextField alloc] initWithFrame:NSMakeRect(36,208,250,22)];[sink setStringValue:@"Unchanged field"];[paper addSubview:sink];
    [sink setNextKeyView:button];[button setNextKeyView:sink];
    label=[[NSTextField alloc] initWithFrame:NSMakeRect(24,239,472,20)];
    [label setEditable:NO];[label setSelectable:NO];[label setBordered:NO];[label setDrawsBackground:NO];[paper addSubview:label];
    other=[[NSWindow alloc] initWithContentRect:NSMakeRect(0,0,80,54) styleMask:NSTitledWindowMask backing:NSBackingStoreBuffered defer:NO];
    [other setTitle:@"Inactive disclosure target"];
    initialArguments=[[[NSUserDefaults standardUserDefaults] volatileDomainForName:NSArgumentDomain] copy];
    initialKeyboard=[[[[NSUserDefaults standardUserDefaults] persistentDomainForName:NSGlobalDomain] objectForKey:@"NSKeyboardUIMode"] retain];
    input=[NSMutableData new];fcntl(STDIN_FILENO,F_SETFL,fcntl(STDIN_FILENO,F_GETFL)|O_NONBLOCK);
    NSTimer *timer=[NSTimer timerWithTimeInterval:.02 target:self selector:@selector(poll:) userInfo:nil repeats:YES];
    [[NSRunLoop currentRunLoop] addTimer:timer forMode:NSDefaultRunLoopMode];
    [[NSRunLoop currentRunLoop] addTimer:timer forMode:NSEventTrackingRunLoopMode];
    [window setAutorecalculatesKeyViewLoop:NO];[window center];[window makeKeyAndOrderFront:nil];[window makeFirstResponder:sink];
}
- (void)windowWillClose:(NSNotification *)note {[self restore];[NSApp stop:nil];}
@end

int main(void)
{
    NSAutoreleasePool *pool=[NSAutoreleasePool new];[DisclosureApplication sharedApplication];
    NSMenu *main=[[NSMenu alloc] initWithTitle:@"Disclosure Qualification"];
    [NSApp setMainMenu:main];DisclosureProbe *probe=[DisclosureProbe new];[probe open];[NSApp run];[pool drain];return 0;
}
