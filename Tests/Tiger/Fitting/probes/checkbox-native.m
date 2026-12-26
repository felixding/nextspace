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
- (BOOL)accessibilityPerformPress;
- (BOOL)accessibilityIsAttributeSettable:(NSString *)attribute;
@end

static void emit(NSDictionary *value) {
  NSData *bytes=[NSJSONSerialization dataWithJSONObject:value options:0 error:NULL];
  fwrite([bytes bytes],1,[bytes length],stdout);fputc('\n',stdout);fflush(stdout);
}

// A column of shared cells alongside the standalone controls. A dark grid
// line borders each colored row, just as it would in a narrow table column.
static NSRect rowIndicator(int row) { return NSMakeRect(208,32+32*row,18,18); }

@interface CheckBacking : NSView { BOOL disabledMixed; }
- (void)setDisabledMixed:(BOOL)value;
@end
@implementation CheckBacking
- (BOOL)isFlipped { return YES; }
- (BOOL)isOpaque { return YES; }
- (void)setDisabledMixed:(BOOL)value {disabledMixed=value;[self setNeedsDisplay:YES];}
- (void)drawRect:(NSRect)rect {
  for(int y=(int)floor(NSMinY(rect));y<(int)ceil(NSMaxY(rect));y++) {
    int phase=y%4;
    CGFloat shade=phase==0||phase==3?240:236;
    if(y>=62&&y<86) shade=disabledMixed?(phase<2?236:240):(phase==0||phase==3?232:228);
    if(y>=94&&y<118) shade=phase<2?236:240;
    CGFloat gray=shade/255;
    [[NSColor colorWithDeviceWhite:gray alpha:1] set];
    NSRectFill(NSMakeRect(NSMinX(rect),y,NSWidth(rect),1));
  }
  NSButtonCell *shared=[[[NSButtonCell alloc] init] autorelease];
  [shared setButtonType:NSSwitchButton];
  [shared setTitle:@""];
  [shared setAllowsMixedState:YES];
  for(int row=0;row<3;row++) {
    NSRect box=rowIndicator(row);
    if(!NSIntersectsRect(rect,box))continue;
    [[NSColor blackColor] set];
    NSRectFill(NSMakeRect(NSMinX(box)-8,NSMinY(box)-1,6,20));
    [[NSColor colorWithDeviceRed:row==0?.85:.52 green:.74 blue:row==0?.58:.93 alpha:1] set];
    NSRectFill(NSInsetRect(box,-2,-1));
    [shared setState:row==2?NSMixedState:row];
    [shared setEnabled:row!=2];
    [shared drawWithFrame:box inView:self];
  }
}
@end

@interface CheckboxProbe : NSObject <NSWindowDelegate> {
  NSWindow *window; NSButton *check,*disabled,*mixed;
  NSTextField *entry; NSMutableData *input;
  NSInteger actions,menuActions; id initialKeyboard;
}
- (void)open;
@end

@implementation CheckboxProbe
- (NSButton *)checkbox:(NSString *)title y:(int)y value:(NSInteger)value {
  NSButton *button=[[[NSButton alloc] initWithFrame:NSMakeRect(40,y-2,150,22)] autorelease];
  [button setButtonType:NSSwitchButton];[button setTitle:title];
  [[button cell] setControlSize:NSControlSizeRegular];
  [button setState:value];[button setTarget:self];[button setAction:@selector(clicked:)];
  [[window contentView] addSubview:button];return button;
}
- (void)clicked:(NSButton *)sender {
  actions++;emit(@{@"event":@"action",@"title":[sender title],@"value":@([sender state]),@"actions":@(actions)});
}
- (void)menuAction:(id)sender {menuActions++;emit(@{@"event":@"menu",@"actions":@(menuActions)});}
- (NSDictionary *)info:(NSButton *)button {
  NSRect r=[button frame];NSSize natural=[[button cell] cellSize];
  return @{@"x":@(r.origin.x),@"y":@(r.origin.y),@"w":@(r.size.width),@"h":@(r.size.height),
           @"natural_w":@(natural.width),@"natural_h":@(natural.height),@"value":@([button state]),
           @"enabled":@([button isEnabled]),@"focused":@([window firstResponder]==button),
           @"identity":[NSString stringWithFormat:@"%p",button]};
}
- (void)state {
  NSMutableArray *indicators=[NSMutableArray array];
  for(int row=0;row<3;row++) {
    NSRect r=rowIndicator(row);
    [indicators addObject:@{@"x":@(NSMinX(r)),@"y":@(NSMinY(r)),@"w":@(NSWidth(r)),@"h":@(NSHeight(r))}];
  }
  emit(@{@"event":@"state",@"actions":@(actions),@"menu_actions":@(menuActions),
         @"row_indicators":indicators,
         @"check":[self info:check],@"disabled":[self info:disabled],@"mixed":[self info:mixed],
         @"scale":@([window backingScaleFactor]),@"keyboard":@([NSApp isFullKeyboardAccessEnabled]),
         @"entry_focused":@([window firstResponder]==[entry currentEditor])});
}
- (void)restoreKeyboard {
  NSUserDefaults *defaults=[NSUserDefaults standardUserDefaults];
  NSMutableDictionary *domain=[NSMutableDictionary dictionaryWithDictionary:[defaults persistentDomainForName:NSGlobalDomain]?:@{}];
  if(initialKeyboard)[domain setObject:initialKeyboard forKey:@"NSKeyboardUIMode"];
  else [domain removeObjectForKey:@"NSKeyboardUIMode"];
  [defaults setPersistentDomain:domain forName:NSGlobalDomain];[defaults synchronize];
}
- (void)handle:(NSString *)line {
  if ([line isEqual:@"state"]) [self state];
  else if ([line isEqual:@"off"]) {[check setState:NSOffState];[window makeFirstResponder:entry];}
  else if ([line isEqual:@"on"]) {[check setState:NSOnState];[window makeFirstResponder:entry];}
  else if ([line isEqual:@"disabled-mixed"]) {[(CheckBacking *)[window contentView] setDisabledMixed:YES];[[disabled cell] setAllowsMixedState:YES];[disabled setState:NSMixedState];}
  else if ([line isEqual:@"disabled-on"]) {[(CheckBacking *)[window contentView] setDisabledMixed:NO];[disabled setState:NSOnState];}
  else if ([line isEqual:@"mixed-reset"]) [mixed setState:NSMixedState];
  else if ([line isEqual:@"focus-entry"]) [window makeFirstResponder:entry];
  else if ([line isEqual:@"full-keyboard"]) [NSApp setFullKeyboardAccessEnabled:YES];
  else if ([line isEqual:@"restore-keyboard"]) [self restoreKeyboard];
  else if ([line isEqual:@"ax"]) {
    NSString *role=[check accessibilityAttributeValue:NSAccessibilityRoleAttribute]?:@"";
    NSArray *actions=[check accessibilityActionNames]?:@[];
    emit(@{@"event":@"ax",@"role":role,@"checkbox_role":@([role isEqual:NSAccessibilityCheckBoxRole]),
      @"value":[check accessibilityAttributeValue:NSAccessibilityValueAttribute]?:[NSNull null],
      @"value_settable":@([check accessibilityIsAttributeSettable:NSAccessibilityValueAttribute]),
      @"actions":actions,@"press_action":@([actions containsObject:NSAccessibilityPressAction])});
  }
  else if ([line isEqual:@"menu-on"]) {
    NSMenu *menu=[[[NSMenu alloc] initWithTitle:@"Checkbox Menu"] autorelease];
    NSMenuItem *item=[[[NSMenuItem alloc] initWithTitle:@"Checkbox Menu Item" action:@selector(menuAction:) keyEquivalent:@""] autorelease];
    [item setTarget:self];[menu addItem:item];[[check cell] setMenu:menu];
  }
  else if ([line isEqual:@"menu-off"]) [[check cell] setMenu:nil];
  else if ([line isEqual:@"quit"]) {[self restoreKeyboard];[NSApp stop:nil];}
  [window displayIfNeeded];
}
- (void)poll:(NSTimer *)timer {
  char buffer[1024];ssize_t count=read(STDIN_FILENO,buffer,sizeof(buffer));
  if(count==0){[self restoreKeyboard];[NSApp stop:nil];return;}
  if(count>0)[input appendBytes:buffer length:count];
  for(;;){const char *bytes=[input bytes];NSUInteger length=[input length];const char *end=memchr(bytes,'\n',length);if(!end)break;
    NSUInteger n=end-bytes;NSString *line=[[[NSString alloc] initWithBytes:bytes length:n encoding:NSUTF8StringEncoding] autorelease];
    [input replaceBytesInRange:NSMakeRange(0,n+1) withBytes:NULL length:0];[self handle:line];}
}
- (void)open {
  initialKeyboard=[[[[NSUserDefaults standardUserDefaults] persistentDomainForName:NSGlobalDomain] objectForKey:@"NSKeyboardUIMode"] retain];
  window=[[NSWindow alloc] initWithContentRect:NSMakeRect(0,0,264,188) styleMask:NSTitledWindowMask|NSClosableWindowMask backing:NSBackingStoreBuffered defer:NO];
  [window setTitle:@"Checkbox Qualification GNUstep"];[window setDelegate:self];
  [window setBackgroundColor:[NSColor colorWithDeviceWhite:236./255 alpha:1]];
  CheckBacking *backing=[[[CheckBacking alloc] initWithFrame:NSMakeRect(0,0,264,188)] autorelease];[window setContentView:backing];
  check=[self checkbox:@"Ignore Case" y:32 value:NSOffState];
  disabled=[self checkbox:@"Disabled" y:64 value:NSOnState];[disabled setEnabled:NO];
  mixed=[self checkbox:@"Mixed State" y:96 value:NSMixedState];[[mixed cell] setAllowsMixedState:YES];[mixed setState:NSMixedState];
  entry=[[NSTextField alloc] initWithFrame:NSMakeRect(40,132,180,24)];[entry setStringValue:@"Find text"];[backing addSubview:entry];
  [entry setNextKeyView:check];[check setNextKeyView:mixed];[mixed setNextKeyView:entry];
  input=[NSMutableData new];fcntl(STDIN_FILENO,F_SETFL,fcntl(STDIN_FILENO,F_GETFL)|O_NONBLOCK);
  [NSTimer scheduledTimerWithTimeInterval:.02 target:self selector:@selector(poll:) userInfo:nil repeats:YES];
  [window center];[window makeKeyAndOrderFront:nil];[window makeFirstResponder:entry];
}
- (void)windowWillClose:(NSNotification *)note {[self restoreKeyboard];[NSApp stop:nil];}
@end
int main(void) {NSAutoreleasePool *pool=[NSAutoreleasePool new];[NSApplication sharedApplication];CheckboxProbe *probe=[CheckboxProbe new];[probe open];[NSApp run];[pool drain];return 0;}
