#import <AppKit/AppKit.h>

@class Date;

// The system time-zone database supplies the city positions and identifiers.
@interface TimeView : NSView
- (instancetype)initWithFrame:(NSRect)frame owner:(Date *)owner;
- (NSArray *)timeZones;
- (void)setSelectedZone:(NSString *)identifier;
- (void)setEnabled:(BOOL)enabled;
@end
