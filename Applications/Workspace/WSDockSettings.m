/* SPDX-License-Identifier: GPL-2.0-or-later */
#import "WSDockSettings.h"

static id propertyListCopy(id value, NSPropertyListReadOptions options)
{
  if (!value || ![NSPropertyListSerialization propertyList:value isValidForFormat:NSPropertyListBinaryFormat_v1_0]) return nil;
  NSData *data = [NSPropertyListSerialization dataWithPropertyList:value
    format:NSPropertyListBinaryFormat_v1_0 options:0 error:NULL];
  return data ? [NSPropertyListSerialization propertyListWithData:data options:options format:NULL error:NULL] : nil;
}
static NSString *applicationName(id entry)
{
  id name = [entry isKindOfClass:[NSDictionary class]] ? [entry objectForKey:@"Name"] : nil;
  return [name isKindOfClass:[NSString class]] ? name : nil;
}

NSInteger WSDockSlot(NSDictionary *entry)
{
  id position = [entry objectForKey:@"Position"];
  if (![position isKindOfClass:[NSString class]]) return -1;
  NSScanner *scanner = [NSScanner scannerWithString:position];
  int x, y;
  if (![scanner scanInt:&x] || ![scanner scanString:@"," intoString:NULL] ||
      ![scanner scanInt:&y] || ![scanner isAtEnd] || x != 0 || y < 0 || y > 1024) return -1;
  return y;
}

@implementation WSDockSettings
+ (NSString *)legacyDirectory
{ return [GSDefaultsRootForUser(NSUserName()) stringByAppendingPathComponent:@".NextSpace"]; }
- (id)initWithDefaults:(NSUserDefaults *)defaults domain:(NSString *)domain legacyDirectory:(NSString *)directory
{
  if (!(self = [super init])) return nil;
  _defaults = [defaults retain]; _domain = [domain copy]; _legacyDirectory = [directory copy];
  return self;
}
- (void)dealloc
{
  [_defaults release]; [_domain release]; [_legacyDirectory release];
  [super dealloc];
}
- (id)storedValue:(NSString *)key
{ return [[_defaults persistentDomainForName:_domain] objectForKey:key]; }
- (BOOL)store:(id)value forKey:(NSString *)key
{
  NSDictionary *previous = [[[_defaults persistentDomainForName:_domain] copy] autorelease];
  id snapshot = propertyListCopy(value, NSPropertyListImmutable);
  if (!snapshot) return NO;
  NSMutableDictionary *domain = previous ? [[previous mutableCopy] autorelease] : [NSMutableDictionary dictionary];
  [domain setObject:snapshot forKey:key];
  [_defaults setPersistentDomain:domain forName:_domain];
  if ([_defaults synchronize]) return YES;
  if (previous) [_defaults setPersistentDomain:previous forName:_domain];
  else [_defaults removePersistentDomainForName:_domain];
  return NO;
}
- (NSDictionary *)dock
{
  id dock = [self storedValue:@"WaylandDock"];
  if (![dock isKindOfClass:[NSDictionary class]]) {
    NSString *path = [_legacyDirectory stringByAppendingPathComponent:@"WMState.plist"];
    if (![[NSFileManager defaultManager] fileExistsAtPath:path])
      path = [[NSBundle mainBundle] pathForResource:@"WMState" ofType:@"plist"];
    dock = [[NSDictionary dictionaryWithContentsOfFile:path] objectForKey:@"Dock"];
  }
  if ([dock isKindOfClass:[NSDictionary class]]) return propertyListCopy(dock, NSPropertyListImmutable);
  NSDictionary *workspace = [NSDictionary dictionaryWithObjectsAndKeys:@"Workspace.GNUstep", @"Name",
    @"0,0", @"Position", @"Yes", @"Lock", @"Yes", @"AutoLaunch",
    @"NEXTSPACE internal: don't edit it!", @"Command", nil];
  return [NSDictionary dictionaryWithObject:[NSArray arrayWithObject:workspace] forKey:@"Applications"];
}
- (NSDictionary *)legacyPreferences
{ return [NSDictionary dictionaryWithContentsOfFile:[_legacyDirectory stringByAppendingPathComponent:@"WM.plist"]]; }
- (BOOL)showsDockOnDisplay:(NSString *)key
{
  if (![key length]) return YES;
  id settings = [self storedValue:@"WaylandDockDisplays"];
  id value = [settings isKindOfClass:[NSDictionary class]] ? [settings objectForKey:key] : nil;
  return ![value isKindOfClass:[NSNumber class]] || [value boolValue];
}
- (BOOL)setShowsDock:(BOOL)visible onDisplay:(NSString *)key
{
  if (![key length]) return NO;
  id stored = [self storedValue:@"WaylandDockDisplays"];
  NSMutableDictionary *settings = [stored isKindOfClass:[NSDictionary class]] ?
    [[stored mutableCopy] autorelease] : [NSMutableDictionary dictionary];
  [settings setObject:@(visible) forKey:key];
  return [self store:settings forKey:@"WaylandDockDisplays"];
}
- (NSTimeInterval)delayForRaising:(BOOL)raising
{
  NSDictionary *preferences = [self legacyPreferences];
  id value = [preferences objectForKey:raising ? @"ClipAutoraiseDelay" : @"ClipAutolowerDelay"];
  NSInteger delay = [value respondsToSelector:@selector(integerValue)] ? [value integerValue] : (raising ? 600 : 1000);
  return MAX(0, MIN(60000, delay)) / 1000.0;
}
- (NSArray *)windowInsetsForDockWidth:(NSInteger)width
{
  id dock = [[self legacyPreferences] objectForKey:@"NoWindowOverDock"];
  NSInteger right = width > 0 && (![dock respondsToSelector:@selector(boolValue)] || [dock boolValue])
    ? width + 3 : 0;
  return @[@0, @0, @(right), @0];
}
- (NSUInteger)maximizedDragMode
{
  NSDictionary *preferences = [self legacyPreferences];
  id value = [preferences objectForKey:@"DragMaximizedWindow"];
  if (![value isKindOfClass:[NSString class]]) return 0;
  NSArray *names = [NSArray arrayWithObjects:@"Move", @"RestoreGeometry", @"Unmaximize", @"NoMove", nil];
  for (NSUInteger mode = 0; mode < [names count]; mode++)
    if ([value caseInsensitiveCompare:[names objectAtIndex:mode]] == NSOrderedSame) return mode;
  return 0;
}
- (NSDictionary *)titleAppearance
{
  NSDictionary *preferences = [self legacyPreferences];
  id font = [preferences objectForKey:@"WindowTitleFont"];
  if (![font isKindOfClass:[NSString class]] || ![font length]) font = @"Helvetica:bold:pixelsize=12";
  id antialiased = [preferences objectForKey:@"UseAntialiasedText"];
  id justification = [preferences objectForKey:@"TitleJustify"];
  NSArray *names = [NSArray arrayWithObjects:@"center", @"left", @"right", nil];
  justification = [justification isKindOfClass:[NSString class]] ? [justification lowercaseString] : @"center";
  if (![names containsObject:justification]) justification = @"center";
  return [NSDictionary dictionaryWithObjectsAndKeys:font, @"font", justification, @"justification",
    [NSNumber numberWithBool:[antialiased respondsToSelector:@selector(boolValue)] && [antialiased boolValue]], @"antialiased", nil];
}
- (NSArray *)applicationsInDock:(NSDictionary *)dock height:(NSInteger)height
{
  id applications = [dock objectForKey:@"UnifiedApplications"];
  if (![applications isKindOfClass:[NSArray class]])
    applications = [dock objectForKey:[NSString stringWithFormat:@"Applications%ld", (long)height]];
  if (![applications isKindOfClass:[NSArray class]]) applications = [dock objectForKey:@"Applications"];
  return [applications isKindOfClass:[NSArray class]] ? applications : [NSArray array];
}
- (NSArray *)applicationsForHeight:(NSInteger)height
{ return [self applicationsInDock:[self dock] height:height]; }
- (BOOL)storeApplications:(NSArray *)applications inDock:(NSMutableDictionary *)dock
{
  [dock setObject:applications forKey:@"UnifiedApplications"];
  return [self store:dock forKey:@"WaylandDock"];
}
- (BOOL)migrateApplicationsForHeight:(NSInteger)height
{
  NSDictionary *dock = [self dock];
  if ([[dock objectForKey:@"UnifiedApplications"] isKindOfClass:[NSArray class]]) return YES;
  return [self storeApplications:[self applicationsInDock:dock height:height]
    inDock:[[dock mutableCopy] autorelease]];
}
- (BOOL)setDockLevel:(NSInteger)level
{
  if (level != -1000 && level != 0 && level != 5) return NO;
  NSMutableDictionary *dock = propertyListCopy([self dock], NSPropertyListMutableContainers);
  [dock setObject:level == 5 ? @"No" : @"Yes" forKey:@"Lowered"];
  [dock setObject:level == -1000 ? @"Yes" : @"No" forKey:@"AutoRaiseLower"];
  return [self store:dock forKey:@"WaylandDock"];
}
- (BOOL)setDockValue:(NSString *)value forKey:(NSString *)key
{
  if (![value isKindOfClass:[NSString class]] || ![[NSArray arrayWithObjects:@"Collapsed", @"Lowered",
      @"Position", nil] containsObject:key]) return NO;
  NSMutableDictionary *dock = propertyListCopy([self dock], NSPropertyListMutableContainers);
  [dock setObject:value forKey:key];
  return [self store:dock forKey:@"WaylandDock"];
}
- (BOOL)setValue:(NSString *)value forKey:(NSString *)key application:(NSString *)name height:(NSInteger)height
{
  if (![value isKindOfClass:[NSString class]] || ![[NSArray arrayWithObjects:@"Command", @"PasteCommand",
      @"DropCommand", @"AutoLaunch", @"Lock", nil] containsObject:key]) return NO;
  NSMutableDictionary *dock = propertyListCopy([self dock], NSPropertyListMutableContainers);
  NSMutableArray *applications = [NSMutableArray arrayWithArray:[self applicationsInDock:dock height:height]];
  for (NSMutableDictionary *application in applications) {
    if (![name isEqual:applicationName(application)]) continue;
    [application setObject:value forKey:key];
    return [self storeApplications:applications inDock:dock];
  }
  return NO;
}
- (BOOL)addApplication:(NSDictionary *)application atSlot:(NSInteger)slot height:(NSInteger)height
{
  if (![application isKindOfClass:[NSDictionary class]]) return NO;
  NSString *name = [application objectForKey:@"Name"], *command = [application objectForKey:@"Command"];
  if (slot < 1 || slot > 1024 || ![name isKindOfClass:[NSString class]] || ![name length] ||
      ![command isKindOfClass:[NSString class]] ||
      (![command length] && ![[name pathExtension] isEqualToString:@"desktop"]) ||
      [name isEqualToString:@"Workspace.GNUstep"] || [name isEqualToString:@"Recycler.GNUstep"]) return NO;
  NSMutableDictionary *dock = propertyListCopy([self dock], NSPropertyListMutableContainers);
  NSMutableArray *applications = [NSMutableArray arrayWithArray:[self applicationsInDock:dock height:height]];
  NSMutableIndexSet *occupied = [NSMutableIndexSet indexSet];
  for (id entry in applications) {
    NSString *other = applicationName(entry);
    if ([name isEqual:other]) return NO;
    if (![other length] || [other isEqualToString:@"Recycler.GNUstep"]) continue;
    NSInteger position = WSDockSlot(entry);
    if (position > 0) [occupied addIndex:position];
  }
  NSInteger free = slot;
  while ([occupied containsIndex:free]) free++;
  if (free > 1024) return NO;
  for (id entry in applications) {
    NSString *other = applicationName(entry);
    if (![other length] || [other isEqualToString:@"Recycler.GNUstep"]) continue;
    NSInteger position = WSDockSlot(entry);
    if (position >= slot && position < free)
      [entry setObject:[NSString stringWithFormat:@"0,%ld", (long)position + 1] forKey:@"Position"];
  }
  NSMutableDictionary *entry = [[application mutableCopy] autorelease];
  [entry setObject:[NSString stringWithFormat:@"0,%ld", (long)slot] forKey:@"Position"];
  [applications addObject:entry];
  return [self storeApplications:applications inDock:dock];
}
- (BOOL)removeApplication:(NSString *)name height:(NSInteger)height
{
  if (![name isKindOfClass:[NSString class]] || ![name length]) return NO;
  if ([name isEqualToString:@"Workspace.GNUstep"] || [name isEqualToString:@"Recycler.GNUstep"]) return NO;
  NSMutableDictionary *dock = propertyListCopy([self dock], NSPropertyListMutableContainers);
  NSMutableArray *applications = [NSMutableArray arrayWithArray:[self applicationsInDock:dock height:height]];
  NSUInteger index = 0;
  for (NSDictionary *entry in applications) {
    if ([name isEqual:applicationName(entry)]) {
      if ([[entry objectForKey:@"Lock"] boolValue]) return NO;
      [applications removeObjectAtIndex:index];
      return [self storeApplications:applications inDock:dock];
    }
    index++;
  }
  return NO;
}
- (BOOL)moveApplication:(NSString *)name toSlot:(NSInteger)slot height:(NSInteger)height
{
  if (slot < 1 || slot > 1024 || ![name isKindOfClass:[NSString class]] ||
      [name isEqualToString:@"Workspace.GNUstep"] || [name isEqualToString:@"Recycler.GNUstep"]) return NO;
  NSMutableDictionary *dock = propertyListCopy([self dock], NSPropertyListMutableContainers);
  NSArray *applications = [self applicationsInDock:dock height:height];
  NSMutableDictionary *source = nil, *destination = nil;
  NSString *position = [NSString stringWithFormat:@"0,%ld", (long)slot];
  for (NSMutableDictionary *entry in applications) {
    if (![entry isKindOfClass:[NSDictionary class]]) continue;
    NSString *other = applicationName(entry);
    if ([name isEqual:other]) source = entry;
    if (![other isEqualToString:@"Recycler.GNUstep"] && WSDockSlot(entry) == slot) destination = entry;
  }
  if (!source || ![[source objectForKey:@"Position"] isKindOfClass:[NSString class]] ||
      [[source objectForKey:@"Lock"] boolValue] ||
      [[destination objectForKey:@"Lock"] boolValue]) return NO;
  NSString *previous = [[source objectForKey:@"Position"] copy];
  if (destination) [destination setObject:previous forKey:@"Position"];
  [source setObject:position forKey:@"Position"];
  [previous release];
  return [self storeApplications:applications inDock:dock];
}
- (NSString *)iconPathForApplication:(NSString *)name
{
  if (![name isKindOfClass:[NSString class]] || ![name length]) return nil;
  id icons = [self storedValue:@"WaylandDockIcons"];
  id path = [icons isKindOfClass:[NSDictionary class]] ? [icons objectForKey:name] : nil;
  if (!path) {
    id attributes = [[NSDictionary dictionaryWithContentsOfFile:
      [_legacyDirectory stringByAppendingPathComponent:@"WMWindowAttributes.plist"]] objectForKey:name];
    if ([attributes isKindOfClass:[NSDictionary class]]) path = [attributes objectForKey:@"Icon"];
  }
  return [path isKindOfClass:[NSString class]] && [path length] ? path : nil;
}
- (BOOL)setIconPath:(NSString *)path forApplication:(NSString *)name
{
  if (![name isKindOfClass:[NSString class]] || ![name length] || (path && ![path isKindOfClass:[NSString class]])) return NO;
  id stored = [self storedValue:@"WaylandDockIcons"];
  NSMutableDictionary *icons = [stored isKindOfClass:[NSDictionary class]] ?
    [[stored mutableCopy] autorelease] : [NSMutableDictionary dictionary];
  [icons setObject:path ?: @"" forKey:name];
  return [self store:icons forKey:@"WaylandDockIcons"];
}
@end
