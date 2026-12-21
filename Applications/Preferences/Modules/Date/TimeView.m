#import "TimeView.h"
#import "Date.h"
#include <math.h>

@implementation TimeView
{
  Date *owner;
  NSBezierPath *land;
  NSMutableDictionary *cities;
  NSString *selectedZone;
  BOOL enabled;
}

// ISO 6709 coordinates in zone.tab are +/-DDMM[SS] and +/-DDDMM[SS].
static double degrees(NSString *value, NSUInteger digits)
{
  if ([value length] < digits + 3) return 0;
  double result = [[value substringWithRange:NSMakeRange(1, digits)] intValue];
  result += [[value substringWithRange:NSMakeRange(digits + 1, 2)] intValue] / 60.0;
  if ([value length] == digits + 5)
    result += [[value substringFromIndex:digits + 3] intValue] / 3600.0;
  return [value hasPrefix:@"-"] ? -result : result;
}

- (instancetype)initWithFrame:(NSRect)frame owner:(Date *)pane
{
  if ((self = [super initWithFrame:frame])) {
    owner = pane;
    land = [[NSBezierPath alloc] init];
    [land setWindingRule:NSEvenOddWindingRule];
    NSString *geography = [NSString stringWithContentsOfFile:[[NSBundle bundleForClass:[self class]]
        pathForResource:@"land" ofType:@"txt"] encoding:NSUTF8StringEncoding error:NULL];
    for (NSString *ring in [geography componentsSeparatedByString:@"\n"]) {
      if ([ring hasPrefix:@"#"] || ![ring length]) continue;
      BOOL first = YES;
      for (NSString *pair in [ring componentsSeparatedByString:@" "]) {
        NSArray *coordinates = [pair componentsSeparatedByString:@","];
        if ([coordinates count] != 2) continue;
        NSPoint point = NSMakePoint(([[coordinates firstObject] doubleValue] + 180) / 360,
                                   ([[coordinates lastObject] doubleValue] + 90) / 180);
        if (first) [land moveToPoint:point]; else [land lineToPoint:point];
        first = NO;
      }
      if (!first) [land closePath];
    }
    cities = [[NSMutableDictionary alloc] init];
    NSString *table = [NSString stringWithContentsOfFile:@"/usr/share/zoneinfo/zone.tab"
                                                 encoding:NSUTF8StringEncoding error:NULL];
    for (NSString *line in [table componentsSeparatedByString:@"\n"]) {
      if ([line hasPrefix:@"#"]) continue;
      NSArray *fields = [line componentsSeparatedByString:@"\t"];
      if ([fields count] < 3) continue;
      NSString *coordinates = [fields objectAtIndex:1];
      if ([coordinates length] < 11) continue;
      NSRange split = [coordinates rangeOfCharacterFromSet:[NSCharacterSet characterSetWithCharactersInString:@"+-"]
                                                    options:0 range:NSMakeRange(1, [coordinates length] - 1)];
      if (split.location == NSNotFound) continue;
      double lat = degrees([coordinates substringToIndex:split.location], 2);
      double lon = degrees([coordinates substringFromIndex:split.location], 3);
      [cities setObject:[NSValue valueWithPoint:NSMakePoint(lon, lat)] forKey:[fields objectAtIndex:2]];
    }
  }
  return self;
}

- (void)dealloc
{
  [land release];
  [cities release];
  [selectedZone release];
  [super dealloc];
}

- (NSArray *)timeZones { return [[cities allKeys] sortedArrayUsingSelector:@selector(localizedCaseInsensitiveCompare:)]; }

- (void)setSelectedZone:(NSString *)identifier
{
  ASSIGN(selectedZone, identifier);
  [self setNeedsDisplay:YES];
}

- (void)setEnabled:(BOOL)value { enabled = value; [self setNeedsDisplay:YES]; }

// Both land and city positions use the same equirectangular projection.
- (NSPoint)mapPoint:(NSPoint)position
{
  NSRect bounds = [self bounds];
  return NSMakePoint(NSWidth(bounds) * (position.x + 180) / 360,
                    NSHeight(bounds) * (position.y + 90) / 180);
}

- (void)drawRect:(NSRect)dirty
{
  [[NSColor colorWithCalibratedRed:0.79 green:0.85 blue:0.89 alpha:1] set];
  NSRectFill([self bounds]);
  NSBezierPath *coasts = [[land copy] autorelease];
  NSAffineTransform *projection = [NSAffineTransform transform];
  [projection scaleXBy:NSWidth([self bounds]) yBy:NSHeight([self bounds])];
  [coasts transformUsingAffineTransform:projection];
  [[NSColor colorWithCalibratedRed:0.57 green:0.64 blue:0.58 alpha:1] set];
  [coasts fill];
  NSValue *coordinate = [cities objectForKey:selectedZone];
  if (coordinate) {
    NSPoint point = [self mapPoint:[coordinate pointValue]];
    NSBezierPath *pin = [NSBezierPath bezierPathWithOvalInRect:NSMakeRect(point.x - 4, point.y - 4, 8, 8)];
    [[NSColor whiteColor] set]; [pin fill];
    [[NSColor redColor] set]; [pin stroke];
    NSRectFill(NSMakeRect(point.x - 1, point.y - 1, 2, 2));
  }
  [[NSColor controlShadowColor] set];
  NSFrameRect([self bounds]);
}

- (void)mouseDown:(NSEvent *)event
{
  if (!enabled) return;
  NSPoint click = [self convertPoint:[event locationInWindow] fromView:nil];
  NSRect bounds = [self bounds];
  double longitude = click.x / NSWidth(bounds) * 360 - 180;
  double latitude = click.y / NSHeight(bounds) * 180 - 90;
  double nearest = HUGE_VAL;
  NSString *zone = nil;
  for (NSString *identifier in cities) {
    NSPoint position = [[cities objectForKey:identifier] pointValue];
    double delta = fabs(position.x - longitude);
    double distance = hypot((position.y - latitude), MIN(delta, 360 - delta) * cos(latitude * M_PI / 180));
    if (distance < nearest) { nearest = distance; zone = identifier; }
  }
  if (zone) [owner selectTimeZone:zone];
}
@end
