/* Ordinary GNUstep Cancel control, native target/action, and service probes. */
#import <AppKit/AppKit.h>
#include <stdio.h>
#include <unistd.h>
#include <fcntl.h>
#include <time.h>

@interface NSApplication (NEXTSPACEKeyboardAccess)
- (BOOL)isFullKeyboardAccessEnabled;
@end
@interface NSButton (NEXTSPACEAccessibility)
- (NSArray *)accessibilityAttributeNames;
- (id)accessibilityAttributeValue:(NSString *)attribute;
- (BOOL)accessibilityIsAttributeSettable:(NSString *)attribute;
- (NSArray *)accessibilityActionNames;
- (BOOL)accessibilityPerformPress;
- (BOOL)accessibilityPerformShowMenu;
@end

static NSNumber *boolValue(BOOL v) { return [NSNumber numberWithBool:v]; }
static NSNumber *timeValue(void) {
  struct timespec now;clock_gettime(CLOCK_MONOTONIC,&now);
  return [NSNumber numberWithLongLong:(long long)now.tv_sec*1000000+now.tv_nsec/1000];
}
static void emit(NSDictionary *record) {
  NSData *data=[NSJSONSerialization dataWithJSONObject:record options:0 error:NULL];
  fwrite([data bytes],1,[data length],stdout);fputc('\n',stdout);fflush(stdout);
}

@interface CancelProbe : NSObject <NSWindowDelegate>
{
  NSWindow *window;
  NSButton *cancel,*save,*disabled;
  NSTextField *entry;
  NSMutableData *input;
  unsigned actions,menuActions;
  BOOL appMenu;
  id initialKeyboardMode;
}
- (void)open;
@end

@implementation CancelProbe
- (void)clicked:(NSButton *)sender {
  actions++;
  emit(@{@"event":@"action",@"name":[sender title],@"held":boolValue([[sender cell] isHighlighted]),
       @"actions":@(actions),@"menu_actions":@(menuActions),@"time_us":timeValue()});
}
- (void)menuAction:(id)sender {
  menuActions++;
  emit(@{@"event":@"menu-action",@"name":[sender title],@"actions":@(actions),@"menu_actions":@(menuActions),@"time_us":timeValue()});
}
- (void)accessibilityState:(NSButton *)button press:(BOOL)press {
  BOOL available=[button respondsToSelector:@selector(accessibilityAttributeNames)] &&
                 [button respondsToSelector:@selector(accessibilityPerformPress)];
  if (!available) {emit(@{@"event":@"accessibility",@"available":@NO});return;}
  NSArray *attributes=[button accessibilityAttributeNames];
  NSArray *actions=[button accessibilityActionNames];
  BOOL accepted=press?[button accessibilityPerformPress]:NO;
  emit(@{@"event":@"accessibility",@"available":@YES,
         @"role":[button accessibilityAttributeValue:NSAccessibilityRoleAttribute]?:@"",
         @"name":[button accessibilityAttributeValue:NSAccessibilityTitleAttribute]?:@"",
         @"enabled":[button accessibilityAttributeValue:NSAccessibilityEnabledAttribute]?:@NO,
         @"focused":[button accessibilityAttributeValue:NSAccessibilityFocusedAttribute]?:@NO,
         @"button_role":boolValue([[button accessibilityAttributeValue:NSAccessibilityRoleAttribute] isEqual:NSAccessibilityButtonRole]),
         @"has_value":boolValue([attributes containsObject:NSAccessibilityValueAttribute]),
         @"value_writable":boolValue([button accessibilityIsAttributeSettable:NSAccessibilityValueAttribute]),
         @"press_action":boolValue([actions containsObject:NSAccessibilityPressAction]),
         @"show_menu_action":boolValue([actions containsObject:NSAccessibilityShowMenuAction]),
         @"accepted":boolValue(accepted)});
}
- (void)accessibilityFocus:(NSNotification *)note {
  if([note object]==cancel || [note object]==save || [note object]==disabled)
    emit(@{@"event":@"accessibility-focus",@"name":[[note object] title],@"notification":[note name]});
}
- (NSButton *)button:(NSString *)title x:(int)x {
  NSButton *w=[[[NSButton alloc] initWithFrame:NSMakeRect(x,95,96,34)] autorelease];
  [w setButtonType:NSMomentaryPushInButton];[w setTitle:title];
  [[w cell] setControlSize:NSControlSizeRegular];[w setTarget:self];[w setAction:@selector(clicked:)];
  [[window contentView] addSubview:w];return w;
}
- (NSDictionary *)buttonState:(NSButton *)w {
  NSRect frame=[w frame];NSSize natural=[[w cell] cellSize];CGFloat height=[[window contentView] bounds].size.height;
  BOOL focus=([window firstResponder]==w);
  return @{@"x":@(frame.origin.x),@"y":@(height-NSMaxY(frame)),@"w":@(frame.size.width),@"h":@(frame.size.height),
           @"natural_w":@(natural.width),@"natural_h":@(natural.height),@"focused":boolValue(focus),
           @"enabled":boolValue([w isEnabled]),@"default":boolValue([window defaultButtonCell]==[w cell]),
           @"key_view":boolValue([w canBecomeKeyView]),
           @"visible":boolValue(![w isHidden]),@"tooltip":boolValue([[w toolTip] isEqual:@"Cancel test tooltip"]),
           @"key_equivalent":[w keyEquivalent]?:@"",@"identity":[NSString stringWithFormat:@"%p",w]};
}
- (void)state {
  id responder=[window firstResponder];
  NSRect frame=[entry frame];CGFloat height=[[window contentView] bounds].size.height;
  id mode=[[[NSUserDefaults standardUserDefaults] persistentDomainForName:NSGlobalDomain] objectForKey:@"NSKeyboardUIMode"];
  emit(@{@"event":@"state",@"actions":@(actions),@"menu_actions":@(menuActions),@"app_menu":boolValue(appMenu),
    @"cancel":[self buttonState:cancel],@"save":[self buttonState:save],@"disabled":[self buttonState:disabled],
    @"unsaved_preserved":boolValue([[entry stringValue] isEqual:@"Unsaved text"]),
    @"entry_focused":boolValue(responder==entry || (responder==[entry currentEditor] && responder!=nil)),
    @"entry":@{@"x":@(NSMinX(frame)),@"y":@(height-NSMaxY(frame)),@"w":@(NSWidth(frame)),@"h":@(NSHeight(frame))},
    @"keyboard_access_available":boolValue([NSApp respondsToSelector:@selector(isFullKeyboardAccessEnabled)]),
    @"full_keyboard_access":boolValue([NSApp respondsToSelector:@selector(isFullKeyboardAccessEnabled)] && [NSApp isFullKeyboardAccessEnabled]),
    @"keyboard_ui_mode":mode?:[NSNull null],
    @"backing_scale":@([window backingScaleFactor])});
}
- (NSMenu *)appMenu:(NSString *)title {
  NSMenu *menu=[[[NSMenu alloc] initWithTitle:title] autorelease];
  NSMenuItem *item=[[[NSMenuItem alloc] initWithTitle:title action:@selector(menuAction:) keyEquivalent:@""] autorelease];
  [item setTarget:self];[menu addItem:item];return menu;
}
- (void)handle:(NSString *)line {
  if ([line isEqual:@"state"]) [self state];
  else if ([line isEqual:@"activate"]) [cancel performClick:nil];
  else if ([line isEqual:@"activate-disabled"]) [disabled performClick:nil];
  else if ([line isEqual:@"disable-cancel"]) [cancel setEnabled:NO];
  else if ([line isEqual:@"enable-cancel"]) [cancel setEnabled:YES];
  else if ([line isEqual:@"ax-cancel"]) [self accessibilityState:cancel press:YES];
  else if ([line isEqual:@"ax-disabled"]) [self accessibilityState:disabled press:YES];
  else if ([line isEqual:@"ax-state"]) [self accessibilityState:cancel press:NO];
  else if ([line isEqual:@"ax-show-menu"] && [cancel respondsToSelector:@selector(accessibilityPerformShowMenu)]) [cancel accessibilityPerformShowMenu];
  else if ([line isEqual:@"promote"]) [window setDefaultButtonCell:[cancel cell]];
  else if ([line isEqual:@"demote"]) [window setDefaultButtonCell:[save cell]];
  else if ([line isEqual:@"disable-save"]) [save setEnabled:NO];
  else if ([line isEqual:@"enable-save"]) [save setEnabled:YES];
  else if ([line isEqual:@"menu-on"]) {
    appMenu=YES;[cancel setMenu:[self appMenu:@"Application view menu"]];
    if ([[cancel cell] respondsToSelector:@selector(setMenu:)]) [[cancel cell] setMenu:[self appMenu:@"Application cell menu"]];
  }
  else if ([line isEqual:@"menu-off"]) {appMenu=NO;[cancel setMenu:nil];if ([[cancel cell] respondsToSelector:@selector(setMenu:)]) [[cancel cell] setMenu:nil];}
  else if ([line isEqual:@"tooltip-on"]) [cancel setToolTip:@"Cancel test tooltip"];
  else if ([line isEqual:@"tooltip-off"]) [cancel setToolTip:nil];
  else if ([line isEqual:@"hide"]) [cancel setHidden:YES];
  else if ([line isEqual:@"show"]) [cancel setHidden:NO];
  else if ([line isEqual:@"focus-entry"]) [window makeFirstResponder:entry];
  else if ([line isEqual:@"focus-cancel"]) [window makeFirstResponder:cancel];
  else if ([line isEqual:@"restore-keyboard"]) {
    NSUserDefaults *defaults=[NSUserDefaults standardUserDefaults];[defaults synchronize];
    NSMutableDictionary *global=[NSMutableDictionary dictionaryWithDictionary:[defaults persistentDomainForName:NSGlobalDomain]?:@{}];
    if(initialKeyboardMode)global[@"NSKeyboardUIMode"]=initialKeyboardMode;
    else [global removeObjectForKey:@"NSKeyboardUIMode"];
    [defaults setPersistentDomain:global forName:NSGlobalDomain];[defaults synchronize];
  }
  else if ([line isEqual:@"quit"]) [NSApp stop:nil];
}
- (void)poll:(NSTimer *)timer {
  char buf[8192];ssize_t n=read(STDIN_FILENO,buf,sizeof(buf));
  if(n>0) [input appendBytes:buf length:n];
  if(![input length])return;
  while(1){
    const char *bytes=[input bytes];NSUInteger length=[input length];
    const char *end=memchr(bytes,'\n',length);if(!end)break;
    NSUInteger count=end-bytes;
    NSString *line=[[[NSString alloc] initWithBytes:bytes length:count encoding:NSUTF8StringEncoding] autorelease];
    [input replaceBytesInRange:NSMakeRange(0,count+1) withBytes:NULL length:0];
    [self handle:line];
  }
}
- (void)open {
  initialKeyboardMode=[[[[NSUserDefaults standardUserDefaults] persistentDomainForName:NSGlobalDomain] objectForKey:@"NSKeyboardUIMode"] retain];
  window=[[NSWindow alloc] initWithContentRect:NSMakeRect(0,0,340,150)
    styleMask:NSTitledWindowMask|NSClosableWindowMask backing:NSBackingStoreBuffered defer:NO];
  [window setTitle:@"Cancel Qualification GNUstep"];[window setDelegate:self];
  cancel=[self button:@"Cancel" x:12];save=[self button:@"Save" x:122];disabled=[self button:@"Disabled" x:232];
  [save setFrameSize:NSMakeSize(91,34)];
  [disabled setEnabled:NO];[window setDefaultButtonCell:[save cell]];
  [cancel setKeyEquivalent:@"\e"];
  entry=[[NSTextField alloc] initWithFrame:NSMakeRect(12,45,310,24)];[entry setStringValue:@"Unsaved text"];
  [[window contentView] addSubview:entry];
  [entry setNextKeyView:cancel];[cancel setNextKeyView:save];[save setNextKeyView:disabled];[disabled setNextKeyView:entry];
  [[NSNotificationCenter defaultCenter] addObserver:self selector:@selector(accessibilityFocus:)
    name:NSAccessibilityFocusedUIElementChangedNotification object:nil];
  input=[NSMutableData new];fcntl(STDIN_FILENO,F_SETFL,fcntl(STDIN_FILENO,F_GETFL)|O_NONBLOCK);
  [NSTimer scheduledTimerWithTimeInterval:.02 target:self selector:@selector(poll:) userInfo:nil repeats:YES];
  [window center];[window makeKeyAndOrderFront:nil];
}
- (void)windowWillClose:(NSNotification *)note { [NSApp stop:nil]; }
@end

int main(void) {
  NSAutoreleasePool *pool=[NSAutoreleasePool new];[NSApplication sharedApplication];
  CancelProbe *probe=[CancelProbe new];[probe open];[NSApp run];[pool drain];return 0;
}
