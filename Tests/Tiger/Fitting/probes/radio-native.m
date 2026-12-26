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

@interface RadioBacking : NSView { BOOL disabledMixed; NSInteger pattern; }
- (void)setDisabledMixed:(BOOL)value;
- (void)setPattern:(NSInteger)value;
@end
@implementation RadioBacking
- (BOOL)isFlipped { return YES; }
- (BOOL)isOpaque { return YES; }
- (void)setDisabledMixed:(BOOL)value {disabledMixed=value;[self setNeedsDisplay:YES];}
- (void)setPattern:(NSInteger)value {pattern=value;[self setNeedsDisplay:YES];}
- (void)drawRect:(NSRect)rect {
  for(int y=(int)floor(NSMinY(rect));y<(int)ceil(NSMaxY(rect));y++) {
    CGFloat shade=170;
    if (pattern) { int phase=(y+pattern-1)%4; shade=phase<2?240:236; }
    CGFloat gray=shade/255;
    [[NSColor colorWithDeviceWhite:gray alpha:1] set];
    NSRectFill(NSMakeRect(NSMinX(rect),y,NSWidth(rect),1));
  }
}
@end

@interface RadioProbe : NSObject <NSWindowDelegate> {
  NSWindow *window; NSButton *check,*disabled,*mixed; NSMatrix *group; NSWindow *other;
  NSTextField *entry; NSMutableData *input;
  NSInteger actions,menuActions; id initialKeyboard;
}
- (void)open;
@end

@implementation RadioProbe
- (NSButton *)radio:(NSString *)title y:(int)y value:(NSInteger)value {
  NSButton *button=[[[NSButton alloc] initWithFrame:NSMakeRect(40,y-2,150,22)] autorelease];
  [button setButtonType:NSRadioButton];[button setTitle:title];
  [[button cell] setControlSize:NSControlSizeRegular];
  [button setState:value];[button setTarget:self];[button setAction:@selector(clicked:)];
  [[window contentView] addSubview:button];return button;
}
- (void)clicked:(NSButton *)sender {
  actions++;emit(@{@"event":@"action",@"title":[sender title],@"value":@([sender state]),@"actions":@(actions)});
}
- (void)groupClicked:(NSMatrix *)sender {
  actions++;emit(@{@"event":@"action",@"row":@([sender selectedRow]),@"actions":@(actions),
    @"group_states":@[@([[sender cellAtRow:0 column:0] state]),@([[sender cellAtRow:1 column:0] state])]});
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
  emit(@{@"event":@"state",@"actions":@(actions),@"menu_actions":@(menuActions),
         @"check":[self info:check],@"disabled":[self info:disabled],@"mixed":[self info:mixed],
         @"scale":@([window backingScaleFactor]),@"keyboard":@([NSApp isFullKeyboardAccessEnabled]),
         @"entry_focused":@([window firstResponder]==[entry currentEditor]),
         @"group_focused":@([window firstResponder]==group),@"active":@([window isKeyWindow]),
         @"command_key":[[NSUserDefaults standardUserDefaults] stringForKey:@"GSFirstCommandKey"]?:@"Alt_L",
         @"group_row":@([group selectedRow]),@"group_key":@([[group cells] indexOfObjectIdenticalTo:[group keyCell]]),
         @"group_states":@[@([[group cellAtRow:0 column:0] state]),@([[group cellAtRow:1 column:0] state])],
         @"group":@{@"x":@([group frame].origin.x),@"y":@([group frame].origin.y),@"w":@([group frame].size.width),@"h":@([group frame].size.height)}});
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
  else if ([line isEqual:@"disabled-mixed"]) {[(RadioBacking *)[window contentView] setDisabledMixed:YES];[[disabled cell] setAllowsMixedState:YES];[disabled setState:NSMixedState];}
  else if ([line isEqual:@"disabled-on"]) {[(RadioBacking *)[window contentView] setDisabledMixed:NO];[disabled setState:NSOnState];}
  else if ([line isEqual:@"pattern-off"]) [(RadioBacking *)[window contentView] setPattern:1];
  else if ([line isEqual:@"pattern-on"]) [(RadioBacking *)[window contentView] setPattern:2];
  else if ([line isEqual:@"pattern-neutral"]) [(RadioBacking *)[window contentView] setPattern:0];
  else if ([line isEqual:@"inactive"]) {[other makeKeyAndOrderFront:nil];[window display];}
  else if ([line isEqual:@"active"]) {[other orderOut:nil];[window makeKeyAndOrderFront:nil];[window makeFirstResponder:entry];}
  else if ([line isEqual:@"group-first"]) {[group selectCellAtRow:0 column:0];[window makeFirstResponder:entry];}
  else if ([line isEqual:@"disabled-off"]) [disabled setState:NSOffState];
  else if ([line isEqual:@"focus-entry"]) [window makeFirstResponder:entry];
  else if ([line isEqual:@"full-keyboard"]) [NSApp setFullKeyboardAccessEnabled:YES];
  else if ([line isEqual:@"restore-keyboard"]) [self restoreKeyboard];
  else if ([line isEqual:@"ax"]) {
    NSString *role=[check accessibilityAttributeValue:NSAccessibilityRoleAttribute]?:@"";
    NSArray *actions=[check accessibilityActionNames]?:@[];
    emit(@{@"event":@"ax",@"role":role,@"radio_role":@([role isEqual:NSAccessibilityRadioButtonRole]),
      @"value":[check accessibilityAttributeValue:NSAccessibilityValueAttribute]?:[NSNull null],
      @"value_settable":@([check accessibilityIsAttributeSettable:NSAccessibilityValueAttribute]),
      @"actions":actions,@"press_action":@([actions containsObject:NSAccessibilityPressAction])});
  }
  else if ([line isEqual:@"menu-on"]) {
    NSMenu *menu=[[[NSMenu alloc] initWithTitle:@"Radio Menu"] autorelease];
    NSMenuItem *item=[[[NSMenuItem alloc] initWithTitle:@"Radio Menu Item" action:@selector(menuAction:) keyEquivalent:@""] autorelease];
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
  window=[[NSWindow alloc] initWithContentRect:NSMakeRect(0,0,300,212) styleMask:NSTitledWindowMask|NSClosableWindowMask backing:NSBackingStoreBuffered defer:NO];
  [window setTitle:@"Radio Qualification GNUstep"];[window setDelegate:self];
  [window setBackgroundColor:[NSColor colorWithDeviceWhite:170./255 alpha:1]];
  RadioBacking *backing=[[[RadioBacking alloc] initWithFrame:NSMakeRect(0,0,300,212)] autorelease];[window setContentView:backing];
  check=[self radio:@"Together" y:32 value:NSOffState];
  disabled=[self radio:@"Disabled" y:64 value:NSOnState];[disabled setEnabled:NO];
  NSButtonCell *prototype=[[[NSButtonCell alloc] init] autorelease];
  [prototype setButtonType:NSRadioButton];[prototype setControlSize:NSControlSizeRegular];
  group=[[NSMatrix alloc] initWithFrame:NSMakeRect(40,94,139,42) mode:NSRadioModeMatrix prototype:prototype numberOfRows:2 numberOfColumns:1];
  [group setIntercellSpacing:NSZeroSize];[group setCellSize:NSMakeSize(139,21)];[group setDrawsBackground:NO];[group setDrawsCellBackground:NO];
  [[group cellAtRow:0 column:0] setTitle:@"At top and bottom"];[[group cellAtRow:1 column:0] setTitle:@"Together"];
  [group setAllowsEmptySelection:NO];[group selectCellAtRow:0 column:0];[group setTarget:self];[group setAction:@selector(groupClicked:)];[backing addSubview:group];
  mixed=check;
  other=[[NSWindow alloc] initWithContentRect:NSMakeRect(80,80,100,60) styleMask:NSTitledWindowMask backing:NSBackingStoreBuffered defer:NO];
  [other setTitle:@"Inactive radio focus target"];
  entry=[[NSTextField alloc] initWithFrame:NSMakeRect(40,166,180,24)];[entry setStringValue:@"Find text"];[backing addSubview:entry];
  [entry setNextKeyView:check];[check setNextKeyView:group];[group setNextKeyView:entry];
  input=[NSMutableData new];fcntl(STDIN_FILENO,F_SETFL,fcntl(STDIN_FILENO,F_GETFL)|O_NONBLOCK);
  [NSTimer scheduledTimerWithTimeInterval:.02 target:self selector:@selector(poll:) userInfo:nil repeats:YES];
  [window center];[window makeKeyAndOrderFront:nil];[window makeFirstResponder:entry];
}
- (void)windowWillClose:(NSNotification *)note {[self restoreKeyboard];[NSApp stop:nil];}
@end
int main(void) {NSAutoreleasePool *pool=[NSAutoreleasePool new];[NSApplication sharedApplication];RadioProbe *probe=[RadioProbe new];[probe open];[NSApp run];[pool drain];return 0;}
