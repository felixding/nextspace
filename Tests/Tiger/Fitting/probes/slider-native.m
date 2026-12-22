#import <AppKit/AppKit.h>
#include <fcntl.h>
#include <unistd.h>
#include <math.h>

@interface NSApplication (KeyboardAccess)
- (BOOL)isFullKeyboardAccessEnabled;
- (void)setFullKeyboardAccessEnabled:(BOOL)value;
@end
@interface NSSlider (Services)
- (id)accessibilityAttributeValue:(NSString *)attribute;
- (NSArray *)accessibilityActionNames;
- (BOOL)accessibilityIsAttributeSettable:(NSString *)attribute;
@end

static void emit(NSDictionary *value)
{
  NSData *bytes=[NSJSONSerialization dataWithJSONObject:value options:0 error:NULL];
  fwrite([bytes bytes],1,[bytes length],stdout);fputc('\n',stdout);fflush(stdout);
}
@interface SliderBacking : NSView { BOOL stripes; }
- (void)setStripes:(BOOL)value;
@end
@implementation SliderBacking
- (BOOL)isFlipped {return YES;}
- (BOOL)isOpaque {return YES;}
- (void)setStripes:(BOOL)value {stripes=value;[self setNeedsDisplay:YES];}
- (void)drawRect:(NSRect)rect
{
  for(int y=(int)floor(NSMinY(rect));y<(int)ceil(NSMaxY(rect));y++){
    int row=y-57,phase=(row%4+4)%4,shade=stripes?(phase<2?228:232):230;
    [[NSColor colorWithDeviceWhite:shade/255. alpha:1] set];
    NSRectFill(NSMakeRect(NSMinX(rect),y,NSWidth(rect),1));
    int stripe=(row%11+11)%11;
    if(stripes&&phase<2&&(stripe==5||stripe==9)){
      int offset=stripe==5?2:1;
      [[NSColor colorWithDeviceWhite:227./255 alpha:1] set];
      for(int x=37+offset+11*(int)floor((NSMinX(rect)-37-offset)/11);x<NSMaxX(rect);x+=11)
        if(x>=NSMinX(rect))NSRectFill(NSMakeRect(x,y,1,1));
    }
  }
}
@end

@interface SliderProbe : NSObject <NSWindowDelegate> {
  NSWindow *window,*other;NSSlider *slider;NSTextField *entry;
  NSMutableData *input;NSInteger actions;id initialKeyboard;
}
- (void)open;
@end
@implementation SliderProbe
- (void)changed:(NSSlider *)sender
{
  actions++;emit(@{@"event":@"action",@"value":@([sender doubleValue]),@"held":@([[sender cell] isHighlighted]),@"actions":@(actions)});
}
- (void)state
{
  NSRect r=[slider frame];NSRect knob=[[slider cell] knobRectFlipped:YES];
  emit(@{@"event":@"state",@"actions":@(actions),@"value":@([slider doubleValue]),
    @"scale":@([window backingScaleFactor]),@"active":@([window isKeyWindow]),@"slider":@{
      @"x":@(r.origin.x),@"y":@(r.origin.y),@"w":@(r.size.width),@"h":@(r.size.height),
      @"knob_x":@(knob.origin.x),@"knob_width":@(knob.size.width),@"enabled":@([slider isEnabled]),
      @"focused":@([window firstResponder]==slider),@"held":@([[slider cell] isHighlighted]),
      @"identity":[NSString stringWithFormat:@"%p",slider]}});
}
- (void)restoreKeyboard
{
  NSUserDefaults *defaults=[NSUserDefaults standardUserDefaults];
  NSMutableDictionary *domain=[NSMutableDictionary dictionaryWithDictionary:[defaults persistentDomainForName:NSGlobalDomain]?:@{}];
  if(initialKeyboard)[domain setObject:initialKeyboard forKey:@"NSKeyboardUIMode"];else [domain removeObjectForKey:@"NSKeyboardUIMode"];
  [defaults setPersistentDomain:domain forName:NSGlobalDomain];[defaults synchronize];
}
- (void)handle:(NSString *)line
{
  if([line isEqual:@"state"]){[self state];return;}
  if([line hasPrefix:@"value-"])[slider setDoubleValue:[[line substringFromIndex:6] doubleValue]];
  else if([line isEqual:@"focus-entry"])[window makeFirstResponder:entry];
  else if([line isEqual:@"held"])[[slider cell] setHighlighted:YES];
  else if([line isEqual:@"released"])[[slider cell] setHighlighted:NO];
  else if([line isEqual:@"disabled"])[slider setEnabled:NO];
  else if([line isEqual:@"enabled"])[slider setEnabled:YES];
  else if([line isEqual:@"inactive"]){[other makeKeyAndOrderFront:nil];[window display];}
  else if([line isEqual:@"active"]){[other orderOut:nil];[window makeKeyAndOrderFront:nil];[window makeFirstResponder:entry];}
  else if([line isEqual:@"stripes"])[(SliderBacking *)[window contentView] setStripes:YES];
  else if([line isEqual:@"neutral"])[(SliderBacking *)[window contentView] setStripes:NO];
  else if([line isEqual:@"continuous"])[slider setContinuous:YES];
  else if([line isEqual:@"discrete"])[slider setContinuous:NO];
  else if([line isEqual:@"full-keyboard"])[NSApp setFullKeyboardAccessEnabled:YES];
  else if([line isEqual:@"restore-keyboard"])[self restoreKeyboard];
  else if([line isEqual:@"ax"]){
    emit(@{@"event":@"ax",@"role":[slider accessibilityAttributeValue:NSAccessibilityRoleAttribute]?:@"",
      @"value":[slider accessibilityAttributeValue:NSAccessibilityValueAttribute]?:[NSNull null],
      @"min":[slider accessibilityAttributeValue:NSAccessibilityMinValueAttribute]?:[NSNull null],
      @"max":[slider accessibilityAttributeValue:NSAccessibilityMaxValueAttribute]?:[NSNull null],
      @"actions":[slider accessibilityActionNames]?:@[],
      @"settable":@([slider accessibilityIsAttributeSettable:NSAccessibilityValueAttribute])});
  }
  else if([line isEqual:@"quit"]){[self restoreKeyboard];[NSApp stop:nil];}
  [slider setNeedsDisplay:YES];[window displayIfNeeded];[window flushWindow];
}
- (void)poll:(NSTimer *)timer
{
  char buffer[1024];ssize_t count=read(STDIN_FILENO,buffer,sizeof(buffer));
  if(count==0){[self restoreKeyboard];[NSApp stop:nil];return;}if(count>0)[input appendBytes:buffer length:count];
  for(;;){const char *bytes=[input bytes];NSUInteger length=[input length];const char *end=memchr(bytes,'\n',length);if(!end)break;
    NSUInteger n=end-bytes;NSString *line=[[[NSString alloc] initWithBytes:bytes length:n encoding:NSUTF8StringEncoding] autorelease];
    [input replaceBytesInRange:NSMakeRange(0,n+1) withBytes:NULL length:0];[self handle:line];}
}
- (void)open
{
  initialKeyboard=[[[[NSUserDefaults standardUserDefaults] persistentDomainForName:NSGlobalDomain] objectForKey:@"NSKeyboardUIMode"] retain];
  NSSize size=NSMakeSize(410,190);
  window=[[NSWindow alloc] initWithContentRect:NSMakeRect(0,0,size.width,size.height) styleMask:NSTitledWindowMask|NSClosableWindowMask backing:NSBackingStoreBuffered defer:NO];
  [window setTitle:@"Slider Qualification GNUstep"];[window setDelegate:self];[window setBackgroundColor:[NSColor colorWithDeviceWhite:230./255 alpha:1]];
  SliderBacking *backing=[[[SliderBacking alloc] initWithFrame:NSMakeRect(0,0,size.width,size.height)] autorelease];[window setContentView:backing];
  slider=[[NSSlider alloc] initWithFrame:NSMakeRect(40,60,154,21)];
  [[slider cell] setControlSize:NSControlSizeRegular];[slider setMinValue:32];[slider setMaxValue:128];[slider setDoubleValue:64];
  [slider setTarget:self];[slider setAction:@selector(changed:)];[backing addSubview:slider];
  entry=[[NSTextField alloc] initWithFrame:NSMakeRect(40,130,180,24)];[entry setStringValue:@"Other input"];[backing addSubview:entry];
  [entry setNextKeyView:slider];[slider setNextKeyView:entry];
  other=[[NSWindow alloc] initWithContentRect:NSMakeRect(80,80,100,60) styleMask:NSTitledWindowMask backing:NSBackingStoreBuffered defer:NO];[other setTitle:@"Inactive slider target"];
  input=[NSMutableData new];fcntl(STDIN_FILENO,F_SETFL,fcntl(STDIN_FILENO,F_GETFL)|O_NONBLOCK);
  [NSTimer scheduledTimerWithTimeInterval:.02 target:self selector:@selector(poll:) userInfo:nil repeats:YES];
  [window center];[window makeKeyAndOrderFront:nil];[window makeFirstResponder:entry];
}
- (void)windowWillClose:(NSNotification *)note {[self restoreKeyboard];[NSApp stop:nil];}
@end
int main(void){NSAutoreleasePool *pool=[NSAutoreleasePool new];[NSApplication sharedApplication];SliderProbe *probe=[SliderProbe new];[probe open];[NSApp run];[pool drain];return 0;}
