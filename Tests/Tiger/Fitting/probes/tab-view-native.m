#import <AppKit/AppKit.h>
#include <fcntl.h>
#include <unistd.h>
#include <string.h>
#include <time.h>

@interface NSApplication (PaneKeyboardAccess)
- (BOOL)isFullKeyboardAccessEnabled;
- (void)setFullKeyboardAccessEnabled:(BOOL)value;
@end

@interface NSTabView (PaneQualification)
- (BOOL)nxsThemedPane;
- (BOOL)nxsPaneHasKeyboardFocus;
- (NSTabViewItem *)nxsFocusedPaneItem;
- (NSTabViewItem *)nxsPressedPaneItem;
- (NSRect)nxsPaneRectForItem:(NSTabViewItem *)item;
- (id)accessibilityValue;
- (NSString *)accessibilityRole;
- (id)accessibilityFocusedUIElement;
- (id)accessibilityAttributeValue:(NSString *)attribute;
@end
@interface NSTabViewItem (PaneQualification)
- (BOOL)_isTabEnabled;
- (void)_setTabEnabled:(BOOL)enabled;
- (BOOL)isAccessibilityFocused;
- (BOOL)isAccessibilitySelected;
- (BOOL)isAccessibilityEnabled;
- (NSString *)accessibilityRole;
- (NSArray *)accessibilityActionNames;
- (BOOL)accessibilityPerformPress;
- (BOOL)accessibilityIsAttributeSettable:(NSString *)attribute;
@end

static NSArray *rectArray(NSRect rect)
{
  return @[@(rect.origin.x),@(rect.origin.y),@(rect.size.width),@(rect.size.height)];
}
static void emit(NSDictionary *record)
{
  NSData *data=[NSJSONSerialization dataWithJSONObject:record options:0 error:NULL];
  if(!data){fprintf(stderr,"Invalid pane qualification record\n");return;}
  fwrite([data bytes],1,[data length],stdout);fputc('\n',stdout);fflush(stdout);
}

// Tracking owns the nested run loop until mouse-up. Observe the ordinary
// window flush so the operator can sample a completed held face at any DPI.
/* The independent bare-window exposure is a private calibration input
 * of the same kind as the ordinary four-phase parent backing. It is
 * acquired with the pane hidden. Only this test host owns the brush. */
@interface PaneMaterial : NSColor {
  NSData *paper;
}
@end
enum { PaperWidth=193, PaperHeight=106 };
@implementation PaneMaterial
- (id)init
{
  if((self=[super init])){
    NSString *path=[[[[NSProcessInfo processInfo] arguments][0] stringByDeletingLastPathComponent]
      stringByAppendingPathComponent:@"private-reference/window-paper.rgb"];
    paper=[[NSData dataWithContentsOfFile:path] retain];
    if(paper.length!=PaperWidth*PaperHeight*3)[NSException raise:@"PaneMaterial" format:@"Missing independent window measurement"];
  }
  return self;
}
- (NSString *)colorSpaceName {return NSDeviceRGBColorSpace;}
- (CGFloat)alphaComponent {return 1;}
- (NSColor *)colorUsingColorSpaceName:(NSString *)name device:(NSDictionary *)description
{
  return [[NSColor windowBackgroundColor] colorUsingColorSpaceName:name device:description];
}
- (void)set {[[NSColor windowBackgroundColor] set];}
- (void)setFill {[[NSColor windowBackgroundColor] setFill];}
- (void)setStroke {[[NSColor windowBackgroundColor] setStroke];}
- (void)getRed:(CGFloat *)red green:(CGFloat *)green blue:(CGFloat *)blue alpha:(CGFloat *)alpha
{
  [[NSColor windowBackgroundColor] getRed:red green:green blue:blue alpha:alpha];
}
- (void)dealloc {[paper release];[super dealloc];}
- (void)drawSwatchInRect:(NSRect)bounds
{
  const unsigned char *field=[paper bytes];
  for(int y=0;y<PaperHeight;y++)for(int x=0;x<PaperWidth;x++){
    int at=3*(y*PaperWidth+x);
    [[NSColor colorWithDeviceRed:field[at]/255. green:field[at+1]/255. blue:field[at+2]/255. alpha:1] setFill];
    NSRectFill(NSMakeRect(NSMinX(bounds)+21+x,NSMinY(bounds)+17+y,1,1));
  }
}
@end

@interface PaneWindow : NSWindow
@property(assign) NSTabView *observedTabs;
@property(retain) NSColor *material;
@end

@implementation PaneWindow
@synthesize observedTabs,material;
- (NSColor *)backgroundColor {return material?:[super backgroundColor];}
- (void)dealloc {[material release];[super dealloc];}
- (void)flushWindow
{
  [super flushWindow];
  NSTabViewItem *item=[observedTabs nxsPressedPaneItem];
  if(item)emit(@{@"event":@"pressed-frame",@"item":[item identifier]?:@""});
}
@end

@interface PanePaper : NSView { BOOL flat; }
- (void)setFlat:(BOOL)enabled;
@end
@implementation PanePaper
- (void)setFlat:(BOOL)enabled {flat=enabled;[self setNeedsDisplay:YES];}
- (BOOL)isFlipped {return YES;}
- (BOOL)isOpaque {return YES;}
- (void)drawRect:(NSRect)rect
{
  // Independent calibrated test backing. The phase repeats every four
  // logical rows and is also visible beside the subject control.
  for(int y=(int)floor(NSMinY(rect));y<ceil(NSMaxY(rect));y++){
    int shade=flat?170:(((y+2)&3)<2?240:236);
    [[NSColor colorWithDeviceWhite:shade/255.0 alpha:1] set];
    NSRectFill(NSMakeRect(NSMinX(rect),y,NSWidth(rect),1));
  }
}
@end

@interface PaneDragSource : NSView @end
@implementation PaneDragSource
- (BOOL)isFlipped {return YES;}
- (void)drawRect:(NSRect)rect
{
  [[NSColor controlShadowColor] set];NSRectFill([self bounds]);
  [@"Drag" drawInRect:NSInsetRect([self bounds],4,2) withAttributes:@{NSFontAttributeName:[NSFont systemFontOfSize:11],
      NSForegroundColorAttributeName:[NSColor whiteColor]}];
}
- (NSDragOperation)draggingSourceOperationMaskForLocal:(BOOL)local {return NSDragOperationCopy;}
- (void)draggedImage:(NSImage *)image endedAt:(NSPoint)point operation:(NSDragOperation)operation
{
  emit(@{@"event":@"drag-ended",@"operation":@(operation)});
}
- (void)mouseDown:(NSEvent *)event
{
  NSPasteboard *board=[NSPasteboard pasteboardWithName:NSDragPboard];
  [board declareTypes:@[NSStringPboardType] owner:nil];[board setString:@"Pane drag qualification" forType:NSStringPboardType];
  NSImage *image=[[[NSImage alloc] initWithSize:NSMakeSize(32,18)] autorelease];
  [image lockFocus];[[NSColor grayColor] set];NSRectFill(NSMakeRect(0,0,32,18));[image unlockFocus];
  NSPoint point=[self convertPoint:[event locationInWindow] fromView:nil];
  [self dragImage:image at:point offset:NSZeroSize event:event pasteboard:board source:self slideBack:NO];
}
@end

@interface PaneProbe : NSObject <NSWindowDelegate,NSTabViewDelegate> {
  NSWindow *window,*other;
  PanePaper *paper;
  NSTabView *pane;
  PaneDragSource *dragSource;
  NSTextField *entry,*after;
  NSMutableData *input;
  NSMutableArray *events;
  NSString *veto;
  NSArray *titles;
  id initialKeyboard;
  BOOL pages,preventReplacement;
  NSUInteger menuActions;
}
@end

@implementation PaneProbe
- (NSInteger)index:(NSTabViewItem *)item
{
  NSUInteger index=item?[[pane tabViewItems] indexOfObjectIdenticalTo:item]:NSNotFound;
  return index==NSNotFound?-1:(NSInteger)index;
}
- (void)note:(NSString *)name item:(NSTabViewItem *)item
{
  struct timespec now;
  clock_gettime(CLOCK_MONOTONIC,&now);
  NSEvent *event=[NSApp currentEvent];
  BOOL space=[event type]==NSKeyDown && [[event charactersIgnoringModifiers] isEqual:@" "];
  [events addObject:@{@"kind":name,@"item":[item identifier]?:@"",
    @"selected":@([self index:[pane selectedTabViewItem]]),@"count":@([pane numberOfTabViewItems]),
    @"space":@(space),@"time":@(now.tv_sec+now.tv_nsec/1e9)}];
  emit(@{@"event":@"delegate",@"record":[events lastObject]});
}
- (BOOL)tabView:(NSTabView *)view shouldSelectTabViewItem:(NSTabViewItem *)item
{
  [self note:@"should" item:item];
  return !preventReplacement&&(!veto||![veto isEqual:[item identifier]]);
}
- (void)tabView:(NSTabView *)view willSelectTabViewItem:(NSTabViewItem *)item {[self note:@"will" item:item];}
- (void)tabView:(NSTabView *)view didSelectTabViewItem:(NSTabViewItem *)item {[self note:@"did" item:item];}
- (void)tabViewDidChangeNumberOfTabViewItems:(NSTabView *)view {[self note:@"count" item:nil];}
- (void)menuAction:(id)sender {menuActions++;}

- (void)accessibilityEvent:(NSNotification *)note
{
  id object=[note object];
  if(object==pane)
    emit(@{@"event":@"native-accessibility",@"name":[note name],@"selected":@([self index:[pane selectedTabViewItem]])});
  else if([object isKindOfClass:[NSTabViewItem class]]&&[object tabView]==pane)
    emit(@{@"event":@"native-accessibility",@"name":[note name],@"item":[object label]?:@""});
}

- (NSTabViewItem *)item:(NSString *)identifier title:(NSString *)title
{
  NSTabViewItem *item=[[[NSTabViewItem alloc] initWithIdentifier:identifier] autorelease];
  [item setLabel:title];
  if(pages){
    NSView *page=[[[NSView alloc] initWithFrame:NSMakeRect(0,0,140,60)] autorelease];
    NSTextField *edit=[[[NSTextField alloc] initWithFrame:NSMakeRect(12,8,116,24)] autorelease];
    [edit setAutoresizingMask:NSViewWidthSizable];
    [edit setStringValue:[NSString stringWithFormat:@"Page %@",identifier]];
    [page addSubview:edit];[item setView:page];[item setInitialFirstResponder:edit];
    [edit setNextKeyView:after];
  }
  return item;
}

- (void)configure:(NSDictionary *)spec
{
  BOOL textured=[spec[@"textured"] boolValue];
  if(textured!=(([window styleMask]&NSTexturedBackgroundWindowMask)!=0)){
    NSRect frame=[NSWindow contentRectForFrameRect:[window frame] styleMask:[window styleMask]];
    NSWindow *previous=window;
    NSUInteger mask=NSTitledWindowMask|NSClosableWindowMask|NSResizableWindowMask;
    if(textured)mask|=NSTexturedBackgroundWindowMask;
    [previous setDelegate:nil];[previous orderOut:nil];
    [previous setContentView:[[[NSView alloc] initWithFrame:NSZeroRect] autorelease]];
    window=[[PaneWindow alloc] initWithContentRect:frame styleMask:mask backing:NSBackingStoreBuffered defer:NO];
    [window setTitle:@"Pane Tabs Qualification GNUstep"];[window setDelegate:self];
    [window setContentView:paper];[(PaneWindow *)window setObservedTabs:pane];
    if(textured)[(PaneWindow *)window setMaterial:[[[PaneMaterial alloc] init] autorelease]];
    [previous release];
  }
  [window makeKeyAndOrderFront:nil];[other orderOut:nil];[window makeFirstResponder:entry];
  [pane setDelegate:nil];[veto release];veto=nil;
  BOOL content=[spec[@"pages"] boolValue];
  NSArray *labels=spec[@"titles"];
  BOOL matches=![spec[@"textured"] boolValue]&&[spec[@"color"] intValue]>=0&&
    [pane numberOfTabViewItems]==[labels count];
  if(matches)for(NSUInteger i=0;i<[labels count];i++){
    NSTabViewItem *old=[pane tabViewItemAtIndex:i];
    if(![[old label] isEqual:labels[i]]||![[old identifier] isEqual:[NSString stringWithFormat:@"%lu",(unsigned long)i]]){
      matches=NO;break;
    }
  }
  if(!matches||![titles isEqual:labels]||pages!=content){
    pages=content;[titles release];titles=[labels copy];
    for(NSTabViewItem *item in [[[pane tabViewItems] copy] autorelease])[pane removeTabViewItem:item];
    for(NSUInteger i=0;i<[labels count];i++)
      [pane addTabViewItem:[self item:[NSString stringWithFormat:@"%lu",(unsigned long)i] title:labels[i]]];
  }
  [pane setTabViewType:[spec[@"type"] integerValue]];
  int size=[spec[@"size"] intValue];CGFloat points[]={13,11,9};
  [pane setControlSize:size];[pane setFont:[NSFont systemFontOfSize:points[size]]];
  if([spec[@"custom"] boolValue]){
    NSFont *font=[NSFont fontWithName:@"Courier" size:12];
    if(!font)[NSException raise:@"NativePane" format:@"Missing application Courier mapping"];
    [pane setFont:font];
  }
  [pane setControlTint:[spec[@"tint"] intValue]];
  NSUserDefaults *preferences=[NSUserDefaults standardUserDefaults];
  NSMutableDictionary *arguments=[NSMutableDictionary dictionaryWithDictionary:
    [preferences volatileDomainForName:NSArgumentDomain]?:@{}];
  arguments[@"AppleAquaColorVariant"]=spec[@"focus_tint"];
  [preferences removeVolatileDomainForName:NSArgumentDomain];[preferences setVolatileDomain:arguments forName:NSArgumentDomain];
  [pane setAllowsTruncatedLabels:[spec[@"truncated"] boolValue]];
  [pane setDrawsBackground:[spec[@"draws_background"] boolValue]];
  [pane setFocusRingType:[spec[@"focused"] integerValue]>=0||content?NSFocusRingTypeDefault:NSFocusRingTypeNone];
  [pane setFrame:NSMakeRect(24,20,[spec[@"width"] doubleValue],[spec[@"height"] doubleValue])];
  int disabled=[spec[@"disabled"] intValue],color=[spec[@"color"] intValue];
  NSInteger selected=[spec[@"selected"] integerValue];
  for(NSInteger i=0;i<[pane numberOfTabViewItems];i++){
    NSTabViewItem *item=[pane tabViewItemAtIndex:i];[item _setTabEnabled:i!=disabled||i==selected];
    if(color==-4)[item setColor:[NSColor controlColor]];
    if([pane tabViewType]>=NSNoTabsLineBorder&&color>=0)[item setColor:[NSColor colorWithDeviceRed:((color>>16)&255)/255.0
      green:((color>>8)&255)/255.0 blue:(color&255)/255.0 alpha:1]];
  }
  if(selected>=0&&selected<[pane numberOfTabViewItems])[pane selectTabViewItemAtIndex:selected];
  if(disabled==selected&&selected>=0&&selected<[pane numberOfTabViewItems]){
    // The measured selected-disabled state uses a delegate veto on both systems.
    preventReplacement=YES;[pane setDelegate:self];
    [[pane tabViewItemAtIndex:selected] _setTabEnabled:NO];
    preventReplacement=NO;[pane setDelegate:nil];
  }
  [entry setNextKeyView:pane];[pane setNextKeyView:after];[after setNextKeyView:entry];
  [pane setMenu:nil];[pane setDelegate:self];[events removeAllObjects];menuActions=0;
  if(![spec[@"active"] boolValue])[other makeKeyAndOrderFront:nil];
  [paper setFlat:[spec[@"background"] isKindOfClass:[NSArray class]]];
  [pane setNeedsDisplay:YES];[paper setNeedsDisplay:YES];
  // This may be a newly ordered window with a different material.
  // Finish its initial draw before reporting the new geometry.
  [window displayIfNeeded];
}
- (void)state
{
  NSRect r=[pane frame];NSMutableArray *items=[NSMutableArray array];
  for(NSTabViewItem *item in [pane tabViewItems]){
    NSView *page=[item view];NSTextField *field=pages?[[page subviews] firstObject]:nil;
    [items addObject:@{@"identity":[NSString stringWithFormat:@"%p",item],
      @"identifier":[item identifier]?:@"",@"title":[item label]?:@"",
      @"rect":rectArray([pane nxsThemedPane]?[pane nxsPaneRectForItem:item]:[item _tabRect]),@"view":rectArray([page frame]),
      @"view_identity":[NSString stringWithFormat:@"%p",page],@"value":field?[field stringValue]:@"",
      @"enabled":@([item _isTabEnabled]),@"attached":@([page superview]==pane),
      @"control_color":@([[item color] isEqual:[NSColor controlColor]]),
      @"window_color":@([[item color] isEqual:[NSColor windowBackgroundColor]]),
      @"ax_role":[item accessibilityRole]?:@"",@"ax_value":@([item isAccessibilitySelected]),
      @"ax_enabled":@([item isAccessibilityEnabled]),@"ax_focus":@([item isAccessibilityFocused]),
      @"ax_focus_settable":@([item accessibilityIsAttributeSettable:NSAccessibilityFocusedAttribute]),
      @"ax_actions":[item accessibilityActionNames]?:@[]}];
  }
  NSResponder *responder=[window firstResponder];
  NSView *page=[[pane selectedTabViewItem] view];
  NSTextField *edit=pages?[[page subviews] firstObject]:nil;
  NSString *first=responder==pane?@"pane":[entry currentEditor]?@"entry":
    [after currentEditor]?@"after":[edit currentEditor]||([responder isKindOfClass:[NSView class]]&&
      page&&[(NSView *)responder isDescendantOf:page])?@"page":@"other";
  id keyboard=[[[NSUserDefaults standardUserDefaults] persistentDomainForName:NSGlobalDomain] objectForKey:@"NSKeyboardUIMode"];
  NSSize minimum=[pane minimumSize];
  emit(@{@"event":@"state",@"pane":@{@"x":@(r.origin.x),@"y":@(r.origin.y),
    @"w":@(r.size.width),@"h":@(r.size.height),@"identity":[NSString stringWithFormat:@"%p",pane],
    @"textured":@(([window styleMask]&NSTexturedBackgroundWindowMask)!=0),
      @"themed":@([pane nxsThemedPane]),@"opaque":@([pane isOpaque]),@"content":rectArray([pane contentRect]),@"minimum":@[@(minimum.width),@(minimum.height)],
    @"selected":@([self index:[pane selectedTabViewItem]]),@"focused":@([pane nxsPaneHasKeyboardFocus]),
    @"focus_index":@([self index:[pane nxsFocusedPaneItem]]),@"pressed":@([self index:[pane nxsPressedPaneItem]]),
    @"type":@([pane tabViewType]),@"size":@([pane controlSize]),@"tint":@([pane controlTint]),
    @"focus_tint":@([NSColor currentControlTint]),@"items":items},
    @"scale":@([window backingScaleFactor]),@"active":@([window isKeyWindow]),@"first":first,@"events":events,
    @"menuActions":@(menuActions),@"ax_role":[pane accessibilityRole]?:@"",
    @"ax_group_focused":[pane accessibilityAttributeValue:NSAccessibilityFocusedAttribute]?:@NO,
    @"ax_group_focus_index":@([self index:[pane accessibilityFocusedUIElement]]),@"drag_source":rectArray([dragSource frame]),
    @"keyboard_mode":keyboard?:[NSNull null],@"full_keyboard":@([NSApp isFullKeyboardAccessEnabled])});
}
- (void)restoreKeyboard
{
  NSUserDefaults *defaults=[NSUserDefaults standardUserDefaults];
  NSMutableDictionary *domain=[NSMutableDictionary dictionaryWithDictionary:
    [defaults persistentDomainForName:NSGlobalDomain]?:@{}];
  if(initialKeyboard)domain[@"NSKeyboardUIMode"]=initialKeyboard;else [domain removeObjectForKey:@"NSKeyboardUIMode"];
  [defaults setPersistentDomain:domain forName:NSGlobalDomain];[defaults synchronize];
}
- (void)handle:(NSString *)line
{
  if([line isEqual:@"state"]){[self state];return;}
  if([line hasPrefix:@"configure "]){
    NSData *data=[[line substringFromIndex:10] dataUsingEncoding:NSUTF8StringEncoding];
    NSDictionary *spec=[NSJSONSerialization JSONObjectWithData:data options:0 error:NULL];
    if(spec)[self configure:spec];
  }else if([line isEqual:@"full-keyboard"])[NSApp setFullKeyboardAccessEnabled:YES];
  else if([line isEqual:@"restricted-keyboard"])[NSApp setFullKeyboardAccessEnabled:NO];
  else if([line isEqual:@"restore-keyboard"])[self restoreKeyboard];
  else if([line isEqual:@"focus-entry"])[window makeFirstResponder:entry];
  else if([line isEqual:@"focus-after"])[window makeFirstResponder:after];
  else if([line isEqual:@"active"]){[other orderOut:nil];[window makeKeyAndOrderFront:nil];}
  else if([line isEqual:@"inactive"])[other makeKeyAndOrderFront:nil];
  else if([line isEqual:@"reset-events"])[events removeAllObjects];
  else if([line hasPrefix:@"select "])[pane selectTabViewItemAtIndex:[[line substringFromIndex:7] integerValue]];
  else if([line hasPrefix:@"veto "]){
    [veto release];NSString *value=[line substringFromIndex:5];veto=[value isEqual:@"none"]?nil:[value copy];
  }else if([line hasPrefix:@"remove "]){
    NSInteger i=[[line substringFromIndex:7] integerValue];
    if(i>=0&&i<[pane numberOfTabViewItems])[pane removeTabViewItem:[pane tabViewItemAtIndex:i]];
  }else if([line hasPrefix:@"insert "]){
    NSInteger i=[[line substringFromIndex:7] integerValue];
    if(i>=0&&i<=[pane numberOfTabViewItems])[pane insertTabViewItem:[self item:@"inserted" title:@"Sound"] atIndex:i];
  }else if([line hasPrefix:@"disable "]){
    NSInteger i=[[line substringFromIndex:8] integerValue];
    if(i>=0&&i<[pane numberOfTabViewItems])[[pane tabViewItemAtIndex:i] _setTabEnabled:NO];
  }else if([line hasPrefix:@"resize "]){
    NSArray *fields=[[line substringFromIndex:7] componentsSeparatedByString:@" "];
    if(fields.count==2)[pane setFrameSize:NSMakeSize([fields[0] doubleValue],[fields[1] doubleValue])];
  }else if([line isEqual:@"custom-menu"]){
    NSMenu *menu=[[[NSMenu alloc] initWithTitle:@"Pane Context"] autorelease];
    id<NSMenuItem> item=[menu addItemWithTitle:@"Pane Action" action:@selector(menuAction:) keyEquivalent:@""];
    [item setTarget:self];[pane setMenu:menu];
  }else if([line isEqual:@"quit"]){[self restoreKeyboard];[NSApp stop:nil];}
  [window displayIfNeeded];[window flushWindow];
}
- (void)poll:(NSTimer *)timer
{
  char buffer[4096];ssize_t count=read(STDIN_FILENO,buffer,sizeof(buffer));
  if(!count){[self restoreKeyboard];[NSApp stop:nil];return;}
  if(count>0)[input appendBytes:buffer length:count];
  for(;;){
    const char *bytes=[input bytes];const char *end=memchr(bytes,'\n',[input length]);
    if(!end)break;
    NSUInteger length=end-bytes;
    NSString *line=[[[NSString alloc] initWithBytes:bytes length:length encoding:NSUTF8StringEncoding] autorelease];
    [input replaceBytesInRange:NSMakeRange(0,length+1) withBytes:NULL length:0];[self handle:line];
  }
}
- (void)open
{
  NSUserDefaults *defaults=[NSUserDefaults standardUserDefaults];
  initialKeyboard=[[[defaults persistentDomainForName:NSGlobalDomain] objectForKey:@"NSKeyboardUIMode"] retain];
  // At 200% the preview has a 960 x 540 point work area. Put the
  // keyboard neighbors beside the unscaled 642 x 479 point allocation.
  NSRect canvas=NSMakeRect(0,0,832,504);
  window=[[PaneWindow alloc] initWithContentRect:canvas
    styleMask:NSTitledWindowMask|NSClosableWindowMask|NSResizableWindowMask backing:NSBackingStoreBuffered defer:NO];
  [window setTitle:@"Pane Tabs Qualification GNUstep"];[window setDelegate:self];
  paper=[[PanePaper alloc] initWithFrame:canvas];[window setContentView:paper];
  pane=[[NSTabView alloc] initWithFrame:NSMakeRect(24,20,340,92)];
  [pane setAutoresizingMask:NSViewWidthSizable|NSViewHeightSizable];[paper addSubview:pane];
  [(PaneWindow *)window setObservedTabs:pane];
  [pane registerForDraggedTypes:@[NSStringPboardType]];
  dragSource=[[PaneDragSource alloc] initWithFrame:NSMakeRect(690,15,42,22)];[paper addSubview:dragSource];
  entry=[[NSTextField alloc] initWithFrame:NSMakeRect(680,56,136,24)];[entry setStringValue:@"Before tabs"];[paper addSubview:entry];
  after=[[NSTextField alloc] initWithFrame:NSMakeRect(680,92,136,24)];[after setStringValue:@"After tabs"];[paper addSubview:after];
  NSRect screen=[[NSScreen mainScreen] frame];
  other=[[NSWindow alloc] initWithContentRect:NSMakeRect(NSMaxX(screen)-125,NSMinY(screen)+20,100,55)
    styleMask:NSTitledWindowMask backing:NSBackingStoreBuffered defer:NO];[other setTitle:@"Inactive pane target"];
  input=[NSMutableData new];events=[NSMutableArray new];fcntl(STDIN_FILENO,F_SETFL,fcntl(STDIN_FILENO,F_GETFL)|O_NONBLOCK);
  NSNotificationCenter *center=[NSNotificationCenter defaultCenter];
  [center addObserver:self selector:@selector(accessibilityEvent:) name:NSAccessibilityFocusedUIElementChangedNotification object:nil];
  [center addObserver:self selector:@selector(accessibilityEvent:) name:NSAccessibilityValueChangedNotification object:nil];
  [NSTimer scheduledTimerWithTimeInterval:.02 target:self selector:@selector(poll:) userInfo:nil repeats:YES];
  [window center];[window makeKeyAndOrderFront:nil];[window makeFirstResponder:entry];
}
- (void)windowWillClose:(NSNotification *)note {[self restoreKeyboard];[NSApp stop:nil];}
@end
int main(void)
{
  NSAutoreleasePool *pool=[NSAutoreleasePool new];[NSApplication sharedApplication];
  PaneProbe *probe=[PaneProbe new];[probe open];[NSApp run];[pool drain];return 0;
}
