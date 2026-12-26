#import <AppKit/AppKit.h>
#import <Preferences.h>

@interface Date : NSObject <PrefsModule>
- (void)selectTimeZone:(NSString *)identifier;
@end
