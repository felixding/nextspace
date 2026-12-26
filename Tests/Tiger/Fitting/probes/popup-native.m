#import <AppKit/AppKit.h>
#include <fcntl.h>
#include <unistd.h>

@interface NSApplication (KeyboardAccess)
- (BOOL)isFullKeyboardAccessEnabled;
- (void)setFullKeyboardAccessEnabled:(BOOL)value;
@end
@interface NSButton (Services)
- (id)accessibilityAttributeValue:(NSString *)attribute;
- (NSArray *)accessibilityActionNames;
- (BOOL)accessibilityIsAttributeSettable:(NSString *)attribute;
@end
static void emit(NSDictionary *value) {
  NSData *bytes=[NSJSONSerialization dataWithJSONObject:value options:0 error:NULL];
  fwrite([bytes bytes],1,[bytes length],stdout);fputc('\n',stdout);fflush(stdout);
}
@interface PopupBacking : NSView { BOOL stripes, adjacent; }
- (void)setStripes:(BOOL)value;
- (void)setAdjacent:(BOOL)value;
@end
@implementation PopupBacking
- (BOOL)isFlipped {return YES;}
- (BOOL)isOpaque {return YES;}
- (void)setStripes:(BOOL)value {stripes=value;[self setNeedsDisplay:YES];}
- (void)setAdjacent:(BOOL)value {adjacent=value;[self setNeedsDisplay:YES];}
- (void)drawRect:(NSRect)rect {
  for(int y=(int)floor(NSMinY(rect));y<(int)ceil(NSMaxY(rect));y++){
    int shade=stripes?((y+2)%4<2?240:236):170;
    [[NSColor colorWithDeviceWhite:shade/255. alpha:1] set];
    NSRectFill(NSMakeRect(NSMinX(rect),y,NSWidth(rect),1));
  }
  if(adjacent){
    [[NSColor blackColor] setFill];
    NSRectFill(NSMakeRect(32,39,5,1));NSRectFill(NSMakeRect(32,43,5,1));
  }
}
@end
@interface PopupProbe : NSObject <NSWindowDelegate> {
  NSWindow *window,*other;NSPopUpButton *popup;NSTextField *entry;
  NSMutableData *input;NSInteger actions;id initialKeyboard;
}
- (void)open;
@end
@implementation PopupProbe
- (void)selected:(NSPopUpButton *)sender {
  actions++;emit(@{@"event":@"action",@"index":@([sender indexOfSelectedItem]),@"title":[sender titleOfSelectedItem]?:@"",@"actions":@(actions)});
}
- (void)state {
  NSRect r=[popup frame];NSSize natural=[[popup cell] cellSize];NSMenu *menu=[popup menu];
  emit(@{@"event":@"state",@"actions":@(actions),@"index":@([popup indexOfSelectedItem]),@"title":[popup titleOfSelectedItem]?:@"",
    @"scale":@([window backingScaleFactor]),@"active":@([window isKeyWindow]),@"keyboard":@([NSApp isFullKeyboardAccessEnabled]),
    @"menu_visible":@([[menu window] isVisible]),@"popup":@{@"x":@(r.origin.x),@"y":@(r.origin.y),@"w":@(r.size.width),@"h":@(r.size.height),
    @"natural_w":@(natural.width),@"natural_h":@(natural.height),@"enabled":@([popup isEnabled]),@"focused":@([window firstResponder]==popup),
    @"held":@([[popup cell] isHighlighted]),@"identity":[NSString stringWithFormat:@"%p",popup]}});
}
- (void)restoreKeyboard {
  NSUserDefaults *defaults=[NSUserDefaults standardUserDefaults];NSMutableDictionary *domain=[NSMutableDictionary dictionaryWithDictionary:[defaults persistentDomainForName:NSGlobalDomain]?:@{}];
  if(initialKeyboard)[domain setObject:initialKeyboard forKey:@"NSKeyboardUIMode"];else [domain removeObjectForKey:@"NSKeyboardUIMode"];
  [defaults setPersistentDomain:domain forName:NSGlobalDomain];[defaults synchronize];
}
- (void)handle:(NSString *)line {
  if([line isEqual:@"state"]){[self state];return;}
  if([line hasPrefix:@"select-"]){[popup selectItemAtIndex:[[line substringFromIndex:7] intValue]];[window makeFirstResponder:entry];}
  else if([line isEqual:@"focus-entry"])[window makeFirstResponder:entry];
  else if([line isEqual:@"held"])[[popup cell] setHighlighted:YES];
  else if([line isEqual:@"released"])[[popup cell] setHighlighted:NO];
  else if([line isEqual:@"disabled"])[popup setEnabled:NO];
  else if([line isEqual:@"enabled"])[popup setEnabled:YES];
  else if([line isEqual:@"inactive"]){[other makeKeyAndOrderFront:nil];[window display];}
  else if([line isEqual:@"active"]){[other orderOut:nil];[window makeKeyAndOrderFront:nil];[window makeFirstResponder:entry];}
  else if([line isEqual:@"stripes"])[(PopupBacking *)[window contentView] setStripes:YES];
  else if([line isEqual:@"neutral"])[(PopupBacking *)[window contentView] setStripes:NO];
  else if([line isEqual:@"adjacent"])[(PopupBacking *)[window contentView] setAdjacent:YES];
  else if([line isEqual:@"clear-adjacent"])[(PopupBacking *)[window contentView] setAdjacent:NO];
  else if([line isEqual:@"full-keyboard"])[NSApp setFullKeyboardAccessEnabled:YES];
  else if([line isEqual:@"restore-keyboard"])[self restoreKeyboard];
  else if([line isEqual:@"ax"]){
    NSString *role=[popup accessibilityAttributeValue:NSAccessibilityRoleAttribute]?:@"";NSArray *names=[popup accessibilityActionNames]?:@[];
    emit(@{@"event":@"ax",@"role":role,@"popup_role":@([role isEqual:NSAccessibilityPopUpButtonRole]),@"value":[popup accessibilityAttributeValue:NSAccessibilityValueAttribute]?:[NSNull null],
      @"actions":names,@"press_action":@([names containsObject:NSAccessibilityPressAction]),@"value_settable":@([popup accessibilityIsAttributeSettable:NSAccessibilityValueAttribute])});
  }
  else if([line isEqual:@"quit"]){[self restoreKeyboard];[NSApp stop:nil];}
  [popup setNeedsDisplay:YES];[window displayIfNeeded];[window flushWindow];
}
- (void)poll:(NSTimer *)timer {
  char buffer[1024];ssize_t count=read(STDIN_FILENO,buffer,sizeof(buffer));
  if(count==0){[self restoreKeyboard];[NSApp stop:nil];return;}if(count>0)[input appendBytes:buffer length:count];
  for(;;){const char *bytes=[input bytes];NSUInteger length=[input length];const char *end=memchr(bytes,'\n',length);if(!end)break;
    NSUInteger n=end-bytes;NSString *line=[[[NSString alloc] initWithBytes:bytes length:n encoding:NSUTF8StringEncoding] autorelease];
    [input replaceBytesInRange:NSMakeRange(0,n+1) withBytes:NULL length:0];[self handle:line];}
}
- (void)open {
  initialKeyboard=[[[[NSUserDefaults standardUserDefaults] persistentDomainForName:NSGlobalDomain] objectForKey:@"NSKeyboardUIMode"] retain];
  BOOL menuFixture=[[[NSProcessInfo processInfo] environment] objectForKey:@"NXT_OPEN_MENU_FIXTURE"]!=nil;
  NSSize size=menuFixture?NSMakeSize(330,280):NSMakeSize(300,190);
  window=[[NSWindow alloc] initWithContentRect:NSMakeRect(0,0,size.width,size.height) styleMask:NSTitledWindowMask|NSClosableWindowMask backing:NSBackingStoreBuffered defer:NO];
  [window setTitle:@"Popup Qualification GNUstep"];[window setDelegate:self];[window setBackgroundColor:[NSColor colorWithDeviceWhite:170./255 alpha:1]];
  PopupBacking *backing=[[[PopupBacking alloc] initWithFrame:NSMakeRect(0,0,size.width,size.height)] autorelease];[window setContentView:backing];
  popup=[[NSPopUpButton alloc] initWithFrame:menuFixture?NSMakeRect(90,103,94,26):NSMakeRect(40,30,94,26) pullsDown:NO];
  [[popup cell] setControlSize:NSControlSizeRegular];[popup addItemsWithTitles:menuFixture?@[@"None",@"5",@"10",@"15",@"20",@"30",@"50"]:@[@"10",@"15",@"20"]];[popup selectItemAtIndex:menuFixture?2:0];[popup setTarget:self];[popup setAction:@selector(selected:)];[backing addSubview:popup];
  entry=[[NSTextField alloc] initWithFrame:menuFixture?NSMakeRect(220,245,100,24):NSMakeRect(40,145,180,24)];[entry setStringValue:@"Other input"];[backing addSubview:entry];
  [entry setNextKeyView:popup];[popup setNextKeyView:entry];
  other=[[NSWindow alloc] initWithContentRect:NSMakeRect(80,80,100,60) styleMask:NSTitledWindowMask backing:NSBackingStoreBuffered defer:NO];[other setTitle:@"Inactive popup target"];
  input=[NSMutableData new];fcntl(STDIN_FILENO,F_SETFL,fcntl(STDIN_FILENO,F_GETFL)|O_NONBLOCK);
  [NSTimer scheduledTimerWithTimeInterval:.02 target:self selector:@selector(poll:) userInfo:nil repeats:YES];
  [window center];[window makeKeyAndOrderFront:nil];[window makeFirstResponder:entry];
}
- (void)windowWillClose:(NSNotification *)note {[self restoreKeyboard];[NSApp stop:nil];}
@end
int main(void){NSAutoreleasePool *pool=[NSAutoreleasePool new];[NSApplication sharedApplication];PopupProbe *probe=[PopupProbe new];[probe open];[NSApp run];[pool drain];return 0;}
