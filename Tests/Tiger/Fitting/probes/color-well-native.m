#import <AppKit/AppKit.h>
#include <fcntl.h>
#include <dlfcn.h>
#include <unistd.h>
#include <math.h>
#include <stdio.h>

@interface NSApplication (KeyboardAccess)
- (BOOL)isFullKeyboardAccessEnabled;
- (void)setFullKeyboardAccessEnabled:(BOOL)value;
@end
@interface NSColorWell (Qualification)
- (NSString *)accessibilityRole;
- (NSArray *)accessibilityActionNames;
- (id)accessibilityValue;
- (BOOL)accessibilityIsAttributeSettable:(NSString *)name;
@end

static void emit(NSDictionary *event)
{
  NSData *data=[NSJSONSerialization dataWithJSONObject:event options:0 error:NULL];
  fwrite([data bytes],1,[data length],stdout);fputc('\n',stdout);fflush(stdout);
}
@interface WellProbeApplication : NSApplication
@end
@implementation WellProbeApplication
- (void)sendEvent:(NSEvent *)event
{
  if([event type]==NSKeyDown)
    emit(@{@"event":@"key",@"flags":@([event modifierFlags]),@"characters":[event charactersIgnoringModifiers]?:@""});
  [super sendEvent:event];
}
@end
static NSColor *color(double r,double g,double b,double a)
{
  return [NSColor colorWithDeviceRed:r/255. green:g/255. blue:b/255. alpha:a/255.];
}
static NSArray *components(NSColor *ink)
{
  ink=[ink colorUsingColorSpaceName:NSDeviceRGBColorSpace];
  if(!ink)return @[];
  return @[@((int)round([ink redComponent]*255)),@((int)round([ink greenComponent]*255)),
    @((int)round([ink blueComponent]*255)),@((int)round([ink alphaComponent]*255))];
}

@interface WellPaper : NSView {NSColor *paper;}
- (void)setPaper:(NSColor *)color;
@end
@implementation WellPaper
- (BOOL)isFlipped{return YES;}
- (BOOL)isOpaque{return YES;}
- (void)setPaper:(NSColor *)ink{[ink retain];[paper release];paper=ink;[self setNeedsDisplay:YES];}
- (void)drawRect:(NSRect)rect{[(paper?:[NSColor whiteColor]) set];NSRectFill(rect);}
- (void)dealloc{[paper release];[super dealloc];}
@end

@interface WellProbe : NSObject <NSWindowDelegate> {
    NSWindow *window;
    WellPaper *paper;
    NSMutableArray *wells,*actions;
    NSTextField *entry,*next;
    NSMutableData *input;
    id initialKeyboard;
    int menuCalls;
}
@end
@implementation WellProbe
- (void)picked:(NSColorWell *)well
{
  NSDictionary *event=@{@"event":@"action",@"index":@([wells indexOfObjectIdenticalTo:well]),@"rgba":components([well color])};
  [actions addObject:event];emit(event);
}
- (void)menuPicked:(id)sender {menuCalls++;emit(@{@"event":@"menu",@"count":@(menuCalls)});}
- (NSDictionary *)info:(NSColorWell *)well
{
  NSRect f=[well frame];NSString *space=[[well color] colorSpaceName];
  BOOL device=[space isEqual:NSDeviceRGBColorSpace]||[space isEqual:NSDeviceWhiteColorSpace]||[space isEqual:NSDeviceCMYKColorSpace];
  return @{@"x":@(NSMinX(f)),@"y":@(NSMinY(f)),@"w":@(NSWidth(f)),@"h":@(NSHeight(f)),
    @"rgba":components([well color]),@"space":space?:@"",@"deviceMark":@(device),@"enabled":@([well isEnabled]),@"bordered":@([well isBordered]),
    @"active":@([well isActive]),@"continuous":@([well isContinuous]),@"flipped":@([well isFlipped]),
    @"focused":@([window firstResponder]==well&&[window isKeyWindow]),@"focusable":@([well acceptsFirstResponder]),
    @"hidden":@([well isHidden]),@"opaque":@([well isOpaque]),@"axRole":[well accessibilityRole]?:@"",
    @"axActions":[well accessibilityActionNames]?:@[],@"axValue":[well accessibilityValue]?:@"",
    @"axValueSettable":@([well accessibilityIsAttributeSettable:NSAccessibilityValueAttribute]),
    @"tooltip":[well toolTip]?:@"",@"identity":[NSString stringWithFormat:@"%p",well]};
}
- (void)state
{
  [window displayIfNeeded];[window flushWindow];
  NSMutableArray *controls=[NSMutableArray array];for(NSColorWell *well in wells)[controls addObject:[self info:well]];
  NSResponder *responder=[window firstResponder];
  NSString *first=responder==entry||responder==[entry currentEditor]?@"entry":responder==next||responder==[next currentEditor]?@"next":
    [wells containsObject:responder]?@"well":@"other";
  NSColorPanel *panel=[NSColorPanel sharedColorPanelExists]?[NSColorPanel sharedColorPanel]:nil;
  emit(@{@"event":@"state",@"controls":controls,@"first":first,@"scale":@([window backingScaleFactor]),
    @"actions":actions,@"menus":@(menuCalls),@"panelVisible":@([panel isVisible]),@"panelColor":panel?components([panel color]):@[],
    @"windowKey":@([window isKeyWindow]),@"textured":@(([window styleMask]&NSTexturedBackgroundWindowMask)!=0),
    @"alternate_key":[[NSUserDefaults standardUserDefaults] stringForKey:@"GSFirstAlternateKey"]?:@"Super_L"});
}
- (void)wireKeyViews
{
  [entry setNextKeyView:wells[0]];[wells[0] setNextKeyView:next];[next setNextKeyView:entry];
}
- (void)restoreKeyboard
{
  NSUserDefaults *defaults=[NSUserDefaults standardUserDefaults];
  NSMutableDictionary *domain=[NSMutableDictionary dictionaryWithDictionary:[defaults persistentDomainForName:NSGlobalDomain]?:@{}];
  if(initialKeyboard)[domain setObject:initialKeyboard forKey:@"NSKeyboardUIMode"];else [domain removeObjectForKey:@"NSKeyboardUIMode"];
  [defaults setPersistentDomain:domain forName:NSGlobalDomain];[defaults synchronize];
}
- (void)closePanel
{
  if([NSColorPanel sharedColorPanelExists])[[NSColorPanel sharedColorPanel] close];
  for(NSColorWell *well in wells)if([well isActive])[well deactivate];
}
- (void)clear
{
  [self closePanel];
  for(NSColorWell *well in wells){[well setHidden:YES];[well setMenu:nil];[[well cell] setMenu:nil];}
  [window makeKeyAndOrderFront:nil];[window makeFirstResponder:entry];
}
- (void)setTexture:(BOOL)textured
{
  BOOL wasTextured=([window styleMask]&NSTexturedBackgroundWindowMask)!=0;
  if(textured==wasTextured)return;
  [self clear];
  NSRect content=[NSWindow contentRectForFrameRect:[window frame] styleMask:[window styleMask]];
  NSUInteger style=NSTitledWindowMask|NSClosableWindowMask|NSResizableWindowMask;
  if(textured)style|=NSTexturedBackgroundWindowMask;
  NSWindow *old=window;[old setDelegate:nil];[old orderOut:nil];
  [old setContentView:[[[NSView alloc] initWithFrame:[paper bounds]] autorelease]];
  window=[[NSWindow alloc] initWithContentRect:content styleMask:style backing:NSBackingStoreBuffered defer:NO];
  [window setTitle:@"Color Well Qualification GNUstep"];[window setDelegate:self];[window setContentView:paper];
  [window makeKeyAndOrderFront:nil];[self wireKeyViews];[window makeFirstResponder:entry];[old release];
}
- (void)configure:(NSArray *)parts
{
  int slot=[parts[1] intValue];if(slot<0||slot>=[wells count])return;
  NSColorWell *well=wells[slot];
  int width=[parts[2] intValue],height=[parts[3] intValue];
  int x=24+124*(slot%3),y=32+59*(slot/3);
  if([well isActive])[well deactivate];
  [well setHidden:YES];[well setEnabled:YES];[well setFrame:NSMakeRect(x,y,width,height)];
  [well setBordered:[parts[4] boolValue]];[well setContinuous:YES];
  double r=[parts[8] doubleValue],g=[parts[9] doubleValue],b=[parts[10] doubleValue],a=[parts[11] doubleValue];
  [well setColor:[parts[12] boolValue]?color(r,g,b,a):[NSColor colorWithCalibratedRed:r/255. green:g/255. blue:b/255. alpha:a/255.]];
  [[well cell] setControlTint:[parts[7] boolValue]?NSGraphiteControlTint:NSBlueControlTint];
  if([parts[6] boolValue]){
    [well activate:NO];[[NSColorPanel sharedColorPanel] orderOut:nil];
    [window makeKeyAndOrderFront:nil];
  }
  [well setEnabled:[parts[5] boolValue]];[well setFocusRingType:NSFocusRingTypeDefault];
  [well setHidden:NO];[well setNeedsDisplay:YES];
}
- (void)installMenu:(BOOL)cell
{
  NSColorWell *well=wells[0];NSMenu *menu=[[[NSMenu alloc] initWithTitle:@"Well menu"] autorelease];
  id<NSMenuItem> item=[menu addItemWithTitle:cell?@"Cell choice":@"View choice" action:@selector(menuPicked:) keyEquivalent:@""];
  [item setTarget:self];[menu setAutoenablesItems:NO];
  if(cell)[[well cell] setMenu:menu];else [well setMenu:menu];
}
- (void)handle:(NSString *)line
{
  NSArray *parts=[line componentsSeparatedByString:@" "];NSColorWell *well=wells[0];
  if([line isEqual:@"state"]){[self state];return;}
  if([line isEqual:@"clear"]){[self clear];return;}
  if([line isEqual:@"quit"]){[self closePanel];[self restoreKeyboard];[NSApp stop:nil];return;}
  if([line isEqual:@"focus-entry"]){[self wireKeyViews];[window makeKeyAndOrderFront:nil];[window makeFirstResponder:entry];}
  else if([line isEqual:@"full-keyboard"])[NSApp setFullKeyboardAccessEnabled:YES];
  else if([line isEqual:@"restricted-keyboard"])[NSApp setFullKeyboardAccessEnabled:NO];
  else if([line isEqual:@"restore-keyboard"])[self restoreKeyboard];
  else if([line isEqual:@"reset-actions"]){[actions removeAllObjects];menuCalls=0;}
  else if([line isEqual:@"stock-defaults"]){
    NSColorWell *sample=[[NSColorWell alloc] initWithFrame:NSMakeRect(24,32,44,23)];
    NSDictionary *before=[self info:sample];[sample sizeToFit];
    emit(@{@"event":@"defaults",@"before":before,@"after":[self info:sample]});[sample release];return;
  }
  else if([line isEqual:@"archive-roundtrip"]){
    NSColorWell *sample=[[NSColorWell alloc] initWithFrame:NSMakeRect(24,32,44,23)];
    [sample setColor:color(43,121,201,128)];[sample setBordered:NO];[sample setContinuous:NO];
    [sample activate:NO];[sample setEnabled:NO];[[NSColorPanel sharedColorPanel] orderOut:nil];
    NSDictionary *before=[self info:sample];
    NSData *encoded=[NSKeyedArchiver archivedDataWithRootObject:sample];
    [sample deactivate];[sample release];
    NSColorWell *decoded=[NSKeyedUnarchiver unarchiveObjectWithData:encoded];
    NSDictionary *after=[self info:decoded];BOOL panelVisible=[[NSColorPanel sharedColorPanel] isVisible];
    [decoded deactivate];
    emit(@{@"event":@"archive",@"before":before,@"after":after,@"panelVisible":@(panelVisible),
           @"deactivated":@(![decoded isActive])});return;
  }
  else if([line isEqual:@"benchmark"]){
    NSColor *original=[[well color] retain];
    NSTimeInterval timings[2];
    for(int repeat=0;repeat<2;repeat++){
      NSTimeInterval started=[NSDate timeIntervalSinceReferenceDate];
      for(int i=0;i<30;i++){
        [well setColor:color((13+71*i)%256,(29+43*i)%256,(47+97*i)%256,255)];
        [paper displayIfNeeded];[window flushWindow];
      }
      timings[repeat]=[NSDate timeIntervalSinceReferenceDate]-started;
    }
    [well setColor:original];[original release];[paper displayIfNeeded];[window flushWindow];
    emit(@{@"event":@"benchmark",@"draws":@30,@"seconds":@(timings[0]),@"repeatSeconds":@(timings[1]),
        @"scale":@([window backingScaleFactor])});return;
  }
  else if([line isEqual:@"panel-close"])[self closePanel];
  else if([line isEqual:@"panel-hide"]){if([NSColorPanel sharedColorPanelExists])[[NSColorPanel sharedColorPanel] orderOut:nil];[window makeKeyAndOrderFront:nil];}
  else if([line isEqual:@"menu-view"])[self installMenu:NO];
  else if([line isEqual:@"menu-cell"])[self installMenu:YES];
  else if([line isEqual:@"menu-clear"]){[well setMenu:nil];[[well cell] setMenu:nil];}
  else if([line isEqual:@"menu-query"]){NSMenu *menu=[well menuForEvent:nil];emit(@{@"event":@"menu-query",@"title":[[menu itemAtIndex:0] title]?:@"",@"actions":[well accessibilityActionNames]?:@[]});return;}
  else if([line hasPrefix:@"texture "]&&parts.count==2)[self setTexture:[parts[1] boolValue]];
  else if([line hasPrefix:@"move-size "]&&parts.count==5)
    [well setFrame:NSMakeRect([parts[1] intValue],[parts[2] intValue],[parts[3] intValue],[parts[4] intValue])];
  else if([line hasPrefix:@"hide "]&&parts.count==2)[well setHidden:[parts[1] boolValue]];
  else if([line hasPrefix:@"slot "]&&parts.count==13)[self configure:parts];
  else if([line hasPrefix:@"paper "]&&parts.count==4)[paper setPaper:color([parts[1] intValue],[parts[2] intValue],[parts[3] intValue],255)];
  else if([line hasPrefix:@"enabled "]&&parts.count==2)[well setEnabled:[parts[1] boolValue]];
  else if([line hasPrefix:@"continuous "]&&parts.count==2)[well setContinuous:[parts[1] boolValue]];
  else if([line hasPrefix:@"panel-continuous "]&&parts.count==2)[[NSColorPanel sharedColorPanel] setContinuous:[parts[1] boolValue]];
  else if([line isEqual:@"cmyk"])
    [well setColor:[NSColor colorWithDeviceCyan:.2 magenta:.4 yellow:.6 black:.1 alpha:.75]];
  else if(([line hasPrefix:@"panel-color "]||[line hasPrefix:@"color "])&&parts.count==5){
    NSColor *ink=color([parts[1] intValue],[parts[2] intValue],[parts[3] intValue],[parts[4] intValue]);
    if([line hasPrefix:@"panel-color "])[[NSColorPanel sharedColorPanel] setColor:ink];else [well setColor:ink];
  }
  [window displayIfNeeded];[window flushWindow];
}
- (void)poll:(NSTimer *)timer
{
  unsigned char bytes[8192];ssize_t count=read(STDIN_FILENO,bytes,sizeof(bytes));
  if(count<=0)return;[input appendBytes:bytes length:count];
  for(;;){
    const char *data=[input bytes];const char *end=memchr(data,'\n',[input length]);if(!end)break;
    NSUInteger len=end-data;
    NSString *line=[[[NSString alloc] initWithBytes:data length:len encoding:NSUTF8StringEncoding] autorelease];
    [input replaceBytesInRange:NSMakeRange(0,len+1) withBytes:NULL length:0];
    if(line)[self handle:line];
  }
}
- (void)open
{
  window=[[NSWindow alloc] initWithContentRect:NSMakeRect(100,100,414,300) styleMask:NSTitledWindowMask|NSClosableWindowMask|NSResizableWindowMask backing:NSBackingStoreBuffered defer:NO];
  [window setTitle:@"Color Well Qualification GNUstep"];[window setDelegate:self];
  paper=[[WellPaper alloc] initWithFrame:[[window contentView] bounds]];[window setContentView:paper];[paper setPaper:color(237,237,237,255)];
  wells=[NSMutableArray new];actions=[NSMutableArray new];
  for(int i=0;i<12;i++){
    NSColorWell *well=[[NSColorWell alloc] initWithFrame:NSMakeRect(24+124*(i%3),32+59*(i/3),44,23)];
    [well setTarget:self];[well setAction:@selector(picked:)];[well setToolTip:[NSString stringWithFormat:@"Qualification color well %d",i]];
    [paper addSubview:well];[wells addObject:well];[well setHidden:i!=0];[well release];
  }
  entry=[[NSTextField alloc] initWithFrame:NSMakeRect(24,4,140,22)];[entry setStringValue:@"Before well"];[paper addSubview:entry];
  next=[[NSTextField alloc] initWithFrame:NSMakeRect(192,4,140,22)];[next setStringValue:@"After well"];[paper addSubview:next];
  initialKeyboard=[[[[NSUserDefaults standardUserDefaults] persistentDomainForName:NSGlobalDomain] objectForKey:@"NSKeyboardUIMode"] retain];
  input=[NSMutableData new];fcntl(STDIN_FILENO,F_SETFL,fcntl(STDIN_FILENO,F_GETFL)|O_NONBLOCK);
  [NSTimer scheduledTimerWithTimeInterval:.02 target:self selector:@selector(poll:) userInfo:nil repeats:YES];
  [window center];[window makeKeyAndOrderFront:nil];[self wireKeyViews];[window makeFirstResponder:entry];
}
- (void)windowWillClose:(NSNotification *)note{[self closePanel];[self restoreKeyboard];[NSApp stop:nil];}
@end
int main(int argc,char **argv)
{
  NSAutoreleasePool *pool=[NSAutoreleasePool new];
  if(argc==3&&!strcmp(argv[1],"--settings-request")){
    [NSWorkspace sharedWorkspace];
    void *library=dlopen("libSystemKit.so",RTLD_NOW|RTLD_LOCAL);
    NSDictionary *(*request)(NSDictionary *)=library?dlsym(library,"OSERequestSessionSettings"):NULL;
    if(!request){[pool drain];return 2;}
    NSData *bytes=[[NSString stringWithUTF8String:argv[2]] dataUsingEncoding:NSUTF8StringEncoding];
    NSDictionary *input=[NSJSONSerialization JSONObjectWithData:bytes options:0 error:NULL];
    NSDictionary *reply=request(input);
    if(!reply){[pool drain];return 3;}
    emit(reply);[pool drain];return 0;
  }
  [WellProbeApplication sharedApplication];WellProbe *probe=[WellProbe new];[probe open];[NSApp run];[pool drain];return 0;
}
