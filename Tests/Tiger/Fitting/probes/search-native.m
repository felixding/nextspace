#import <AppKit/AppKit.h>
#import <Foundation/Foundation.h>
#include <fcntl.h>
#include <unistd.h>
#include <string.h>
#include <time.h>

@interface NSSearchField (Qualification)
- (NSString *)accessibilityRole;
- (NSString *)accessibilitySubrole;
- (NSArray *)accessibilityChildren;
- (id)accessibilitySearchButton;
- (id)accessibilityClearButton;
@end
@interface NSObject (QualificationSearchButton)
- (BOOL)clearsSearch;
- (NSString *)accessibilityRole;
- (NSArray *)accessibilityActionNames;
- (BOOL)accessibilityPerformPress;
@end

static void emit(NSDictionary *row)
{
    NSData *json=[NSJSONSerialization dataWithJSONObject:row options:0 error:nil];
    fwrite([json bytes],1,[json length],stdout);fputc('\n',stdout);fflush(stdout);
}
static NSArray *rectArray(NSRect r){return @[@(r.origin.x),@(r.origin.y),@(r.size.width),@(r.size.height)];}
static NSArray *sizeArray(NSSize s){return @[@(s.width),@(s.height)];}
static double monotonicSeconds(void)
{
    struct timespec stamp;
    clock_gettime(CLOCK_MONOTONIC,&stamp);
    return (double)stamp.tv_sec+(double)stamp.tv_nsec/1000000000.;
}
@interface SearchApplication : NSApplication @end
@implementation SearchApplication
- (void)sendEvent:(NSEvent *)event
{
    if([event type]==NSKeyDown||[event type]==NSFlagsChanged)
        emit(@{ @"event":@"key",@"code":@([event keyCode]),@"flags":@([event modifierFlags]),
                @"characters":[event characters]?:@"" });
    [super sendEvent:event];
}
@end
@interface SearchPaper : NSView { NSColor *paper; BOOL stripes; }
- (void)setPaper:(NSColor *)color stripes:(BOOL)pattern;
@end
@implementation SearchPaper
- (BOOL)isFlipped{return YES;}
- (BOOL)isOpaque{return YES;}
- (void)setPaper:(NSColor *)color stripes:(BOOL)pattern{[paper release];paper=[color retain];stripes=pattern;[self setNeedsDisplay:YES];}
- (void)drawRect:(NSRect)rect
{
    if(!stripes){[(paper?:[NSColor whiteColor]) set];NSRectFill(rect);return;}
    for(int y=(int)floor(NSMinY(rect));y<(int)ceil(NSMaxY(rect));y++){
        [[NSColor colorWithDeviceWhite:(y%4<2?236.:240.)/255. alpha:1] set];
        NSRectFill(NSMakeRect(NSMinX(rect),y,NSWidth(rect),1));
    }
}
- (void)dealloc{[paper release];[super dealloc];}
@end

@interface SearchProbe : NSObject <NSWindowDelegate,NSTextFieldDelegate> {
    NSWindow *window,*other;
    SearchPaper *paper;
    NSSearchField *field;
    NSTextField *sink;
    NSMenu *template,*context;
    NSButtonCell *searchButton,*clearButton;
    NSMutableData *input;
    NSUInteger actions,changes,custom;
}
@end
@implementation SearchProbe
- (NSString *)query
{
    NSText *editor=[field currentEditor];return editor?[editor string]:[field stringValue];
}
- (void)search:(id)sender
{
    actions++;
    emit(@{@"event":@"action",@"value":[self query]?:@"",@"recents":[field recentSearches]?:@[],
           @"time":@(monotonicSeconds()),@"count":@(actions),@"sender":@(sender==field)});
}
- (void)option:(id)sender {custom++;emit(@{@"event":@"custom",@"count":@(custom)});}
- (void)controlTextDidChange:(NSNotification *)note
{
    if([note object]!=field)return;
    changes++;emit(@{@"event":@"change",@"value":[self query]?:@"",@"time":@(monotonicSeconds()),@"count":@(changes)});
}
- (NSDictionary *)info:(NSTextField *)view
{
    NSRect r=[view frame];NSTextView *editor=(NSTextView *)[view currentEditor];
    NSRange selection=editor?[editor selectedRange]:NSMakeRange(0,0);
    NSMutableDictionary *row=[NSMutableDictionary dictionaryWithDictionary:@{
        @"x":@(r.origin.x),@"y":@(r.origin.y),@"w":@(r.size.width),@"h":@(r.size.height),
        @"focused":@(editor!=nil),@"value":editor?[editor string]:[view stringValue],
        @"selection":@[@(selection.location),@(selection.length)],@"enabled":@([view isEnabled]),@"editable":@([view isEditable]),
        @"clip":rectArray(editor?[[editor superview] frame]:NSZeroRect),@"identity":[NSString stringWithFormat:@"%p",view]}];
    if(view==field){
        NSSearchFieldCell *cell=[field cell];NSRect bounds=[field bounds];
        row[@"text"]=rectArray([cell searchTextRectForBounds:bounds]);
        row[@"find"]=rectArray([cell searchButtonRectForBounds:bounds]);
        row[@"clear"]=rectArray([cell cancelButtonRectForBounds:bounds]);
        row[@"natural"]=sizeArray([cell cellSize]);row[@"preferred"]=sizeArray([cell cellSizeForBounds:bounds]);
        row[@"hasFind"]=@([cell searchButtonCell]!=nil);row[@"hasClear"]=@([cell cancelButtonCell]!=nil);
        row[@"menu"]=@([cell searchMenuTemplate]!=nil);row[@"size"]=@([cell controlSize]);
        row[@"recents"]= [field recentSearches]?:@[];
        row[@"canUndo"]=@(editor&&[[editor undoManager] canUndo]);
        row[@"padding"]=@(editor?[[editor textContainer] lineFragmentPadding]:0);
        row[@"fieldEditorFlipped"]=@(editor&&[editor isFlipped]);
        row[@"axRole"]=@([[field accessibilityRole] isEqual:NSAccessibilityTextFieldRole]);
        row[@"axSearch"]=@([[field accessibilitySubrole] isEqual:NSAccessibilitySearchFieldSubrole]);
        row[@"axChildren"]=@([[field accessibilityChildren] count]);
    }
    return row;
}
- (void)state
{
    emit(@{@"event":@"state",@"field":[self info:field],@"sink":[self info:sink],
        @"actions":@(actions),@"changes":@(changes),@"custom":@(custom),@"active":@([window isKeyWindow]),
        @"scale":@([window backingScaleFactor]),@"command_key":[[NSUserDefaults standardUserDefaults] stringForKey:@"GSFirstCommandKey"]?:@"Alt_L"});
}
- (NSMenu *)makeTemplate
{
    NSMenu *menu=[[NSMenu alloc] initWithTitle:@"Search"];
    NSArray *labels=@[@"Recent Searches",@"Recent Item",@"Clear Recent Searches",@"No Recent Searches"];
    for(NSUInteger i=0;i<labels.count;i++){
        id<NSMenuItem> item=[menu addItemWithTitle:labels[i] action:NULL keyEquivalent:@""];
        [item setTag:1000+i];
    }
    [menu addItem:[NSMenuItem separatorItem]];
    id<NSMenuItem> option=[menu addItemWithTitle:@"Search Options" action:@selector(option:) keyEquivalent:@""];
    [option setTarget:self];return menu;
}
- (void)configureWidth:(int)width height:(int)height size:(int)size enabled:(BOOL)enabled
             editable:(BOOL)editable menu:(BOOL)hasMenu find:(BOOL)find clear:(BOOL)clear
             nonempty:(BOOL)nonempty graphite:(BOOL)graphite red:(int)red green:(int)green blue:(int)blue
             font:(int)font stripes:(BOOL)stripes
{
    [other orderOut:nil];[window makeKeyAndOrderFront:nil];[window makeFirstResponder:sink];
    NSSearchFieldCell *cell=[field cell];
    [field setEnabled:YES];[field setEditable:YES];[field setSelectable:YES];
    [searchButton setEnabled:YES];[clearButton setEnabled:YES];
    [cell setSearchButtonCell:find?searchButton:nil];[cell setCancelButtonCell:clear?clearButton:nil];
    [cell setSearchMenuTemplate:hasMenu?template:nil];
    [cell setControlSize:size];[cell setControlTint:graphite?NSGraphiteControlTint:NSBlueControlTint];
    [field setFont:[NSFont systemFontOfSize:font]];
    [field setFrameSize:NSMakeSize(width,height)];
    [field setFocusRingType:NSFocusRingTypeDefault];[cell setFocusRingType:NSFocusRingTypeDefault];
    [cell setSendsWholeSearchString:YES];[cell setSendsSearchStringImmediately:NO];
    [field setStringValue:nonempty?@" ":@""];
    [field setEditable:editable];[field setSelectable:YES];[field setEnabled:enabled];
    NSColor *color=[NSColor colorWithDeviceRed:red/255. green:green/255. blue:blue/255. alpha:1];
    [paper setPaper:color stripes:stripes];[window setBackgroundColor:color];
}
- (void)handle:(NSString *)line
{
    NSSearchFieldCell *cell=[field cell];
    if([line isEqual:@"state"]){[window displayIfNeeded];[window flushWindow];[self state];return;}
    int width,height,size,enabled,editable,menu,find,clear,nonempty,graphite,r,g,b,font,stripes;
    if(sscanf([line UTF8String],"configure %d %d %d %d %d %d %d %d %d %d %d %d %d %d %d",&width,&height,&size,&enabled,&editable,&menu,&find,&clear,&nonempty,&graphite,&r,&g,&b,&font,&stripes)==15)
        [self configureWidth:width height:height size:size enabled:enabled editable:editable menu:menu find:find clear:clear nonempty:nonempty graphite:graphite red:r green:g blue:b font:font stripes:stripes];
    else if([line isEqual:@"active"]){[other orderOut:nil];[window makeKeyAndOrderFront:nil];[window makeFirstResponder:sink];}
    else if([line isEqual:@"inactive"]){[other makeKeyAndOrderFront:nil];[window display];}
    else if([line isEqual:@"focus-sink"])[window makeFirstResponder:sink];
    else if([line isEqual:@"whole"]){[cell setSendsWholeSearchString:YES];[cell setSendsSearchStringImmediately:NO];}
    else if([line isEqual:@"partial"]){[cell setSendsWholeSearchString:NO];[cell setSendsSearchStringImmediately:NO];}
    else if([line isEqual:@"immediate"]){[cell setSendsWholeSearchString:NO];[cell setSendsSearchStringImmediately:YES];}
    else if([line isEqual:@"program-submit"])[field performClick:nil];
    else if([line isEqual:@"program-clear"])[[cell cancelButtonCell] performClickWithFrame:[cell cancelButtonRectForBounds:[field bounds]] inView:field];
    else if([line isEqual:@"no-ring"]){[field setFocusRingType:NSFocusRingTypeNone];[cell setFocusRingType:NSFocusRingTypeNone];}
    else if([line isEqual:@"ring"]){[field setFocusRingType:NSFocusRingTypeDefault];[cell setFocusRingType:NSFocusRingTypeDefault];}
    else if([line isEqual:@"recents"]){[cell setMaximumRecents:2];[field setRecentSearches:@[@"Alpha",@"Beta"]];}
    else if([line isEqual:@"empty-recents"])[field setRecentSearches:@[]];
    else if([line isEqual:@"autosave-test"]){
        NSString *name=@"NEXTSPACE.Tiger.Search.Qualification";NSUserDefaults *defaults=[NSUserDefaults standardUserDefaults];
        id saved=[[defaults objectForKey:name] retain];
        NSSearchField *peer=[[[NSSearchField alloc] initWithFrame:NSMakeRect(0,0,120,22)] autorelease];
        [field setRecentsAutosaveName:name];[peer setRecentsAutosaveName:name];
        [field setRecentSearches:@[@"Saved One",@"Saved Two"]];
        BOOL shared=[[peer recentSearches] isEqual:@[@"Saved One",@"Saved Two"]];
        [peer setRecentSearches:@[]];BOOL cleared=[[field recentSearches] count]==0&&[defaults objectForKey:name]==nil;
        [peer setRecentsAutosaveName:nil];[field setRecentsAutosaveName:nil];
        if(saved)[defaults setObject:saved forKey:name];else [defaults removeObjectForKey:name];[saved release];
        emit(@{@"event":@"autosave",@"shared":@(shared),@"cleared":@(cleared)});
    }
    else if([line isEqual:@"custom-context"])[cell setMenu:context];
    else if([line isEqual:@"stock-context"])[cell setMenu:nil];
    else if([line isEqual:@"size-to-fit"])[field sizeToFit];
    else if([line isEqual:@"wide"])[field setFrameSize:NSMakeSize(199,[field frame].size.height)];
    else if([line isEqual:@"narrow"])[field setFrameSize:NSMakeSize(64,[field frame].size.height)];
    else if([line hasPrefix:@"value-"]){[window makeFirstResponder:sink];[field setStringValue:[line substringFromIndex:6]];}
    else if([line isEqual:@"quit"])[NSApp stop:nil];
    [field setNeedsDisplay:YES];[window displayIfNeeded];[window flushWindow];
}
- (void)poll:(NSTimer *)timer
{
    char buffer[2048];ssize_t count=read(STDIN_FILENO,buffer,sizeof(buffer));
    if(count==0){[NSApp stop:nil];return;}if(count>0)[input appendBytes:buffer length:count];
    while(input.length){const char *bytes=input.bytes,*end=memchr(bytes,'\n',input.length);if(!end)break;
        NSUInteger n=end-bytes;NSString *line=[[[NSString alloc] initWithBytes:bytes length:n encoding:NSUTF8StringEncoding] autorelease];
        [input replaceBytesInRange:NSMakeRange(0,n+1) withBytes:NULL length:0];[self handle:line];}
}
- (void)open
{
    NSSize size=NSMakeSize(462,182);window=[[NSWindow alloc] initWithContentRect:NSMakeRect(0,0,size.width,size.height)
        styleMask:NSTitledWindowMask|NSClosableWindowMask|NSResizableWindowMask backing:NSBackingStoreBuffered defer:NO];
    [window setTitle:@"Search Qualification GNUstep"];[window setDelegate:self];
    paper=[[[SearchPaper alloc] initWithFrame:NSMakeRect(0,0,size.width,size.height)] autorelease];[window setContentView:paper];
    field=[[NSSearchField alloc] initWithFrame:NSMakeRect(32,36,120,22)];
    [field setToolTip:@"Qualification search field"];[field setDelegate:self];[field setTarget:self];[field setAction:@selector(search:)];
    [paper addSubview:field];
    NSSearchFieldCell *cell=[field cell];searchButton=[[cell searchButtonCell] retain];clearButton=[[cell cancelButtonCell] retain];
    sink=[[NSTextField alloc] initWithFrame:NSMakeRect(32,140,156,22)];[sink setToolTip:@"Other field"];[paper addSubview:sink];
    [field setNextKeyView:sink];[sink setNextKeyView:field];
    template=[self makeTemplate];context=[[NSMenu alloc] initWithTitle:@"Application Search Menu"];
    [[context addItemWithTitle:@"Application Search Command" action:@selector(option:) keyEquivalent:@""] setTarget:self];
    NSRect screen=[[NSScreen mainScreen] visibleFrame];
    other=[[NSWindow alloc] initWithContentRect:NSMakeRect(NSMinX(screen)+4,NSMinY(screen)+4,92,44)
        styleMask:NSTitledWindowMask backing:NSBackingStoreBuffered defer:NO];
    [other setTitle:@"Inactive search target"];
    input=[NSMutableData new];fcntl(STDIN_FILENO,F_SETFL,fcntl(STDIN_FILENO,F_GETFL)|O_NONBLOCK);
    [NSTimer scheduledTimerWithTimeInterval:.02 target:self selector:@selector(poll:) userInfo:nil repeats:YES];
    [window center];[window makeKeyAndOrderFront:nil];[window makeFirstResponder:sink];
    [self configureWidth:120 height:22 size:0 enabled:YES editable:YES menu:NO find:YES clear:YES nonempty:NO graphite:NO red:237 green:237 blue:237 font:13 stripes:NO];
}
- (void)windowWillClose:(NSNotification *)note {[NSApp stop:nil];}
@end
int main(void)
{
    NSAutoreleasePool *pool=[NSAutoreleasePool new];[SearchApplication sharedApplication];
    NSMenu *main=[[NSMenu alloc] initWithTitle:@"Search Qualification"];
    id<NSMenuItem> item=[main addItemWithTitle:@"Edit" action:NULL keyEquivalent:@""];
    NSMenu *edit=[[NSMenu alloc] initWithTitle:@"Edit"];[main setSubmenu:edit forItem:item];[edit setAutoenablesItems:NO];
    for(NSArray *command in @[@[@"Undo",@"undo:",@"z"],@[@"Cut",@"cut:",@"x"],@[@"Copy",@"copy:",@"c"],@[@"Paste",@"paste:",@"v"],@[@"Select All",@"selectAll:",@"a"]])
        [edit addItemWithTitle:command[0] action:NSSelectorFromString(command[1]) keyEquivalent:command[2]];
    [NSApp setMainMenu:main];SearchProbe *probe=[SearchProbe new];[probe open];[NSApp run];[pool drain];return 0;
}
