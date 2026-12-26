#import <AppKit/AppKit.h>
#import <Foundation/Foundation.h>
#include <fcntl.h>
#include <unistd.h>
#include <string.h>

static void emit(NSDictionary *d)
{
    NSData *json=[NSJSONSerialization dataWithJSONObject:d options:0 error:nil];
    fwrite([json bytes],1,[json length],stdout);fputc('\n',stdout);fflush(stdout);
}
@interface FieldApplication : NSApplication @end
@implementation FieldApplication
- (void)sendEvent:(NSEvent *)event
{
    if([event type]==NSKeyDown||[event type]==NSFlagsChanged)
        emit(@{@"event":@"key",@"code":@([event keyCode]),@"flags":@([event modifierFlags]),
            @"characters":[event characters]?:@"",@"type":@([event type])});
    [super sendEvent:event];
}
@end
@interface Paper : NSView @end
@implementation Paper
- (BOOL)isFlipped {return YES;}
- (BOOL)isOpaque {return YES;}
- (void)drawRect:(NSRect)rect {[[NSColor colorWithDeviceWhite:236./255 alpha:1] set];NSRectFill(rect);}
@end

@interface FieldProbe : NSObject <NSWindowDelegate,NSTextFieldDelegate> {
    NSWindow *window,*other;NSTextField *field,*sink;NSMutableData *input;NSInteger changes,actions;
}
@end
@implementation FieldProbe
- (void)changed:(NSNotification *)note {changes++;}
- (void)action:(id)sender {actions++;}
- (void)controlTextDidChange:(NSNotification *)note {if([note object]==field)changes++;}
- (NSDictionary *)info:(NSTextField *)control
{
    NSTextView *editor=(NSTextView *)[control currentEditor];NSRect rect=[control frame];
    NSRange selection=editor?[editor selectedRange]:NSMakeRange(0,0);
    NSRect clip=editor?[[editor superview] frame]:NSZeroRect;
    return @{@"x":@(NSMinX(rect)),@"y":@(NSMinY(rect)),@"w":@(NSWidth(rect)),@"h":@(NSHeight(rect)),
        @"value":editor?[editor string]:[control stringValue],@"selection":@[@(selection.location),@(selection.length)],
        @"canUndo":@(editor&&[[editor undoManager] canUndo]),@"focused":@(editor!=nil),@"enabled":@([control isEnabled]),@"editable":@([control isEditable]),
        @"clip":@[@(clip.origin.x),@(clip.origin.y),@(clip.size.width),@(clip.size.height)],
        @"identity":[NSString stringWithFormat:@"%p",control]};
}
- (void)state
{
    emit(@{@"event":@"state",@"field":[self info:field],@"sink":[self info:sink],
        @"actions":@(actions),@"changes":@(changes),@"active":@([window isKeyWindow]),@"scale":@([window backingScaleFactor]),
        @"command_key":[[NSUserDefaults standardUserDefaults] stringForKey:@"GSFirstCommandKey"]?:@"Alt_L"});
}
- (void)handle:(NSString *)line
{
    if([line isEqual:@"state"]){[self state];return;}
    if([line isEqual:@"active"]){[other orderOut:nil];[window makeKeyAndOrderFront:nil];[window makeFirstResponder:sink];}
    else if([line isEqual:@"inactive"]){[other makeKeyAndOrderFront:nil];[window display];}
    else if([line isEqual:@"focus-sink"])[window makeFirstResponder:sink];
    else if([line isEqual:@"normal"]){[field setEnabled:YES];[field setEditable:YES];[field setSelectable:YES];}
    else if([line isEqual:@"readonly"]){[window makeFirstResponder:sink];[field setEditable:NO];[field setSelectable:YES];[field setEnabled:YES];}
    else if([line isEqual:@"disabled"]){[window makeFirstResponder:sink];[field setEnabled:NO];}
    else if([line hasPrefix:@"value-"]){[window makeFirstResponder:sink];[field setStringValue:[line substringFromIndex:6]];}
    else if([line isEqual:@"quit"])[NSApp stop:nil];
    [field setNeedsDisplay:YES];[window displayIfNeeded];[window flushWindow];
}
- (void)poll:(NSTimer *)timer
{
    char buffer[1024];ssize_t count=read(STDIN_FILENO,buffer,sizeof(buffer));
    if(count==0){[NSApp stop:nil];return;}if(count>0)[input appendBytes:buffer length:count];
    while(input.length){const char *bytes=input.bytes,*end=memchr(bytes,'\n',input.length);if(!end)break;
        NSUInteger n=end-bytes;NSString *line=[[[NSString alloc] initWithBytes:bytes length:n encoding:NSUTF8StringEncoding] autorelease];
        [input replaceBytesInRange:NSMakeRange(0,n+1) withBytes:NULL length:0];[self handle:line];}
}
- (NSTextField *)newField:(NSRect)rect name:(NSString *)name paper:(NSView *)paper
{
    NSTextField *control=[[NSTextField alloc] initWithFrame:rect];[control setToolTip:name];
    [[control cell] setBezelStyle:NSTextFieldSquareBezel];[[control cell] setControlSize:NSRegularControlSize];
    [control setBezeled:YES];[control setDrawsBackground:YES];[control setBackgroundColor:[NSColor whiteColor]];
    [control setEditable:YES];[control setSelectable:YES];[[control cell] setAllowsUndo:YES];[[control cell] setScrollable:YES];[[control cell] setWraps:NO];
    [control setFont:[NSFont systemFontOfSize:13]];[paper addSubview:control];return control;
}
- (void)open
{
    NSSize size=NSMakeSize(450,200);window=[[NSWindow alloc] initWithContentRect:NSMakeRect(0,0,size.width,size.height)
        styleMask:NSTitledWindowMask|NSClosableWindowMask backing:NSBackingStoreBuffered defer:NO];
    [window setTitle:@"Field Qualification GNUstep"];[window setDelegate:self];
    Paper *paper=[[[Paper alloc] initWithFrame:NSMakeRect(0,0,size.width,size.height)] autorelease];[window setContentView:paper];
    [window setBackgroundColor:[NSColor colorWithDeviceWhite:236./255 alpha:1]];
    field=[self newField:NSMakeRect(40,40,160,22) name:@"Qualification field" paper:paper];
    sink=[self newField:NSMakeRect(40,120,160,22) name:@"Other field" paper:paper];
    [field setDelegate:self];[field setTarget:self];[field setAction:@selector(action:)];
    [field setNextKeyView:sink];[sink setNextKeyView:field];
    other=[[NSWindow alloc] initWithContentRect:NSMakeRect(120,120,100,60) styleMask:NSTitledWindowMask backing:NSBackingStoreBuffered defer:NO];
    [other setTitle:@"Inactive field target"];
    input=[NSMutableData new];fcntl(STDIN_FILENO,F_SETFL,fcntl(STDIN_FILENO,F_GETFL)|O_NONBLOCK);
    [NSTimer scheduledTimerWithTimeInterval:.02 target:self selector:@selector(poll:) userInfo:nil repeats:YES];
    [window center];[window makeKeyAndOrderFront:nil];[window makeFirstResponder:sink];
}
- (void)windowWillClose:(NSNotification *)note {[NSApp stop:nil];}
@end
int main(void)
{
    NSAutoreleasePool *pool=[NSAutoreleasePool new];[FieldApplication sharedApplication];
    NSMenu *main=[[NSMenu alloc] initWithTitle:@"Field Qualification"];
    NSMenuItem *item=[main addItemWithTitle:@"Edit" action:NULL keyEquivalent:@""];
    NSMenu *edit=[[NSMenu alloc] initWithTitle:@"Edit"];[main setSubmenu:edit forItem:item];[edit setAutoenablesItems:NO];
    NSArray *commands=@[@[@"Undo",@"undo:",@"z"],@[@"Cut",@"cut:",@"x"],@[@"Copy",@"copy:",@"c"],
        @[@"Paste",@"paste:",@"v"],@[@"Select All",@"selectAll:",@"a"]];
    for(NSArray *command in commands)[edit addItemWithTitle:command[0] action:NSSelectorFromString(command[1]) keyEquivalent:command[2]];
    [NSApp setMainMenu:main];
    FieldProbe *probe=[FieldProbe new];[probe open];[NSApp run];[pool drain];return 0;
}
