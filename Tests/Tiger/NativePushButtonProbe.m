/* Native stock buttons used for the installed Tiger round-trip. GPL-2.0-or-later. */
#import <AppKit/AppKit.h>
#include <stdio.h>
#include <stdlib.h>

@interface ButtonProbe : NSObject <NSWindowDelegate>
{
  NSWindow *window;
  NSMutableArray *buttons;
  NSTextField *count;
  unsigned actions;
  NSFont *regularCaption;
  NSFont *smallCaption;
}
- (void)open;
@end

@implementation ButtonProbe
- (void)clicked:(NSButton *)sender
{
  actions++;
  [count setStringValue:[NSString stringWithFormat:@"Actions: %u",actions]];
  printf("action %u %s held=%d\n",actions,[[sender title] UTF8String],[[sender cell] isHighlighted]);
  fflush(stdout);
}
- (NSButton *)button:(NSString *)title frame:(NSRect)frame small:(BOOL)small
{
  NSButton *button=[[[NSButton alloc] initWithFrame:frame] autorelease];
  [button setTitle:title];
  [button setButtonType:NSMomentaryPushInButton];
  [[button cell] setControlSize:small?NSControlSizeSmall:NSControlSizeRegular];
  NSFont *caption=small?smallCaption:regularCaption;
  if (caption) [button setFont:caption];
  [button setTarget:self];[button setAction:@selector(clicked:)];
  [[window contentView] addSubview:button];
  [buttons addObject:button];
  return button;
}
- (void)recordSizes:(NSNotification *)note
{
  printf("backing-scale %.6g\n",[window backingScaleFactor]);
  for (NSButton *button in buttons) {
    NSSize size=[[button cell] cellSize];
    printf("size %p %s %g %g\n",button,[[button title] UTF8String],size.width,size.height);
    NSRect frame=[button convertRect:[button bounds] toView:nil];
    printf("frame %p %.6g %.6g %.6g %.6g\n",button,frame.origin.x,frame.origin.y,
           frame.size.width,frame.size.height);
  }
  fflush(stdout);
}
- (void)open
{
  NSArray *arguments=[[NSProcessInfo processInfo] arguments];
  BOOL compareDisabled=[arguments containsObject:@"--disabled-cancel"];
  BOOL compareSmallDisabled=[arguments containsObject:@"--disabled-small-cancel"];
  BOOL smallDefault=[arguments containsObject:@"--small-default"];
  BOOL localized=[arguments containsObject:@"--localized"];
  BOOL blankBezel=[arguments containsObject:@"--blank-bezel"];
  NSUInteger fontArgument=[arguments indexOfObject:@"--font"];
  if (fontArgument!=NSNotFound) {
    if (fontArgument+3>=[arguments count]) {
      NSLog(@"Pass a font name and regular and small point sizes.");
      exit(2);
    }
    NSString *name=[arguments objectAtIndex:fontArgument+1];
    regularCaption=[[NSFont fontWithName:name size:[[arguments objectAtIndex:fontArgument+2] doubleValue]] retain];
    smallCaption=[[NSFont fontWithName:name size:[[arguments objectAtIndex:fontArgument+3] doubleValue]] retain];
    if (!regularCaption || !smallCaption) {
      NSLog(@"Could not load the requested comparison font %@.",name);
      exit(2);
    }
  }
  buttons=[NSMutableArray new];
  window=[[NSWindow alloc] initWithContentRect:NSMakeRect(0,0,340,190)
    styleMask:NSTitledWindowMask|NSClosableWindowMask backing:NSBackingStoreBuffered defer:NO];
  [window setTitle:@"Tiger Native Buttons"];[window setDelegate:self];
  NSButton *cancel=[self button:localized ? @"キャンセル" : @"Cancel"
                         frame:NSMakeRect(20,140,96,34) small:NO];
  NSButton *save=[self button:localized ? @"Speichern" : @"Save"
                       frame:NSMakeRect(130,140,91,34) small:NO];
  [cancel setKeyEquivalent:@"\e"];
  [[self button:compareDisabled ? @"Cancel" : @"Disabled"
            frame:NSMakeRect(235,140,compareDisabled ? 96 : 91,34) small:NO] setEnabled:NO];
  NSButton *smallCancel=[self button:localized ? @"取消" : @"Cancel"
                              frame:NSMakeRect(20,100,68,28) small:YES];
  if (blankBezel) {
    [cancel setTitle:@""];
    [smallCancel setTitle:@""];
  }
  if (compareSmallDisabled) [smallCancel setEnabled:NO];
  NSButton *smallOK=[self button:@"OK" frame:NSMakeRect(104,100,68,28) small:YES];
  NSButton *defaultButton=smallDefault ? smallOK : save;
  [window setDefaultButtonCell:[defaultButton cell]];[defaultButton setKeyEquivalent:@"\r"];
  NSButton *check=[[[NSButton alloc] initWithFrame:NSMakeRect(200,102,130,24)] autorelease];
  [check setButtonType:NSSwitchButton];[check setTitle:@"Other control"];[[window contentView] addSubview:check];
  NSTextField *text=[[[NSTextField alloc] initWithFrame:NSMakeRect(20,55,300,24)] autorelease];
  [text setStringValue:@"Unsaved text"];[[window contentView] addSubview:text];
  count=[[NSTextField alloc] initWithFrame:NSMakeRect(20,18,300,24)];
  [count setStringValue:@"Actions: 0"];[count setEditable:NO];[count setBezeled:NO];[count setDrawsBackground:NO];
  [[window contentView] addSubview:count];
  [[NSNotificationCenter defaultCenter] addObserver:self selector:@selector(recordSizes:)
    name:@"NXTAquaButtonAppearanceDidChange" object:nil];
  [[NSNotificationCenter defaultCenter] addObserver:self selector:@selector(recordSizes:)
    name:@"NSWindowDidChangeBackingPropertiesNotification" object:window];
  [window center];[window makeKeyAndOrderFront:nil];[self recordSizes:nil];
}
- (void)windowWillClose:(NSNotification *)note { [NSApp stop:nil]; }
@end

int main(void)
{
  NSAutoreleasePool *pool=[NSAutoreleasePool new];
  [NSApplication sharedApplication];
  ButtonProbe *probe=[ButtonProbe new];[probe open];[NSApp run];
  [pool drain];return 0;
}
