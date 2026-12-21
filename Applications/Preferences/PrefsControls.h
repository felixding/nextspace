// Private controls shared by the built-in Preferences panes.
#import <AppKit/AppKit.h>

enum { PrefsPaneWidth = 668 };

NSTextField *PrefsLabel(NSView *parent, NSRect frame, NSString *title, NSTextAlignment alignment);
NSButton *PrefsButton(NSView *parent, NSRect frame, NSString *title, id target, SEL action);
NSButton *PrefsCheckbox(NSView *parent, NSRect frame, NSString *title, id target, SEL action);
NSTabView *PrefsTabs(NSView *parent, CGFloat bottom);
NSView *PrefsTab(NSTabView *tabs, NSString *title);
NSSlider *PrefsSpeedSlider(NSView *parent, CGFloat x, CGFloat y, CGFloat width,
                           NSString *title, NSInteger steps, NSArray *captions, id target, SEL action);

@interface PrefsLockButton : NSButton
+ (instancetype)lockInView:(NSView *)parent target:(id)target action:(SEL)action;
- (void)setUnlocked:(BOOL)open message:(NSString *)message;
- (void)setMessage:(NSString *)message;
@end
