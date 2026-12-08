#define _GNU_SOURCE
#import "WSDesktopPictures.h"
#import "WSShellConnection.h"
#import "Session.h"
#import <DesktopKit/NXTDesktopPicture.h>
#import <SystemKit/OSEDisplayModel.h>
#include <sys/mman.h>
#include <unistd.h>

static NSString *const defaultsKey = @"DesktopPicturesByDisplay";
static NSString *const sharedKey = @"All Displays";

static NSString *displayKey(NSDictionary *head, NSArray *heads)
{
  NSArray *identity = hardwareIdentity(head, NO);
  NSUInteger matches = 0;
  for (NSDictionary *other in heads) if ([hardwareIdentity(other, NO) isEqual:identity]) matches++;
  return [hardwareIdentity(head, matches > 1 || ![[head objectForKey:@"serial"] length]) description];
}

static NSDictionary *initialSettings(void)
{
  CGFloat r, g, b;
  [[OSEScreen sharedScreen] savedBackgroundColorRed:&r green:&g blue:&b];
  return @{@"source":NXTDesktopColors, @"file":@"", @"color":NXTDesktopHex(
    [NSColor colorWithDeviceRed:r green:g blue:b alpha:1]), @"placement":@"Fill Screen",
    @"rotate":@NO, @"interval":@1800, @"random":@NO};
}

static BOOL validSettings(NSDictionary *value)
{
  NSString *source = value[@"source"], *file = value[@"file"], *color = value[@"color"];
  if (![source isKindOfClass:[NSString class]] || ![file isKindOfClass:[NSString class]] ||
      ![color isKindOfClass:[NSString class]] || [color length] != 6 ||
      [color rangeOfCharacterFromSet:[[NSCharacterSet characterSetWithCharactersInString:@"0123456789abcdefABCDEF"] invertedSet]].location != NSNotFound ||
      ![NXTDesktopPlacements() containsObject:value[@"placement"]] ||
      ![NXTDesktopIntervals() containsObject:value[@"interval"]] ||
      ![value[@"rotate"] isKindOfClass:[NSNumber class]] || ![value[@"random"] isKindOfClass:[NSNumber class]]) return NO;
  if ([source isEqual:NXTDesktopColors]) return ![file length] && ![value[@"rotate"] boolValue];
  return NXTDesktopPictureDirectory(source) && [file length] && [file isEqual:[file lastPathComponent]] &&
         ![file hasPrefix:@"."];
}

@implementation WSDesktopPictures
- (id)initWithConnection:(WSShellConnection *)shell
{
  if ((self = [super init])) {
    connection = [shell retain];
    settings = [[[NSUserDefaults standardUserDefaults] dictionaryForKey:defaultsKey] mutableCopy];
    if (!settings) settings = [NSMutableDictionary new];
    timers = [NSMutableDictionary new];
    rendered = [NSMutableDictionary new];
    [[NSNotificationCenter defaultCenter] addObserver:self selector:@selector(didResume:)
      name:WSShellDidResumeNotification object:shell];
  }
  return self;
}
- (void)invalidate
{
  [[NSNotificationCenter defaultCenter] removeObserver:self];
  for (NSTimer *timer in [timers allValues]) [timer invalidate];
  [timers removeAllObjects];
}
- (void)dealloc
{
  [self invalidate];
  [connection release]; [settings release]; [timers release]; [rendered release];
  [super dealloc];
}
- (void)save
{
  NSUserDefaults *defaults = [NSUserDefaults standardUserDefaults];
  [defaults setObject:settings forKey:defaultsKey];
  [defaults synchronize];
}
- (BOOL)render:(NSDictionary *)config head:(NSDictionary *)head
{
  NSString *folder = NXTDesktopPictureDirectory(config[@"source"]);
  NSString *path = [folder stringByAppendingPathComponent:config[@"file"]];
  BOOL rotated = [head[@"transform"] intValue] & 1;
  int width = path ? [head[rotated ? @"height" : @"width"] intValue] : 1;
  int height = path ? [head[rotated ? @"width" : @"height"] intValue] : 1;
  if (width < 1 || height < 1 || (int64_t)width * height > 64000000) return NO;
  NSArray *signature = @[path ?: @"", config[@"placement"], config[@"color"], @(width), @(height)];
  if ([rendered[head[@"id"]] isEqual:signature]) return YES;
  size_t length = (size_t)width * height * 4;
  int fd = memfd_create("nextspace-wallpaper", MFD_CLOEXEC);
  if (fd < 0) return NO;
  BOOL ok = NO;
  if (ftruncate(fd, length) == 0) {
    unsigned char *pixels = mmap(NULL, length, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    if (pixels != MAP_FAILED) {
      ok = NXTDrawDesktopPicture(path, config[@"placement"], config[@"color"], pixels, width, height, NSMakeSize(width, height));
      munmap(pixels, length);
      if (ok) ok = [connection setWallpaperForOutput:head[@"id"] fileDescriptor:fd width:width height:height];
    }
  }
  close(fd);
  if (ok) rendered[head[@"id"]] = signature;
  return ok;
}
- (void)schedule:(NSDictionary *)config forKey:(NSString *)key
{
  NSTimeInterval interval = [config[@"rotate"] boolValue] ? [config[@"interval"] doubleValue] : 0;
  NSTimer *timer = timers[key];
  if (interval > 0 && timer && [[[timer userInfo] objectForKey:@"interval"] doubleValue] == interval) return;
  [timer invalidate]; [timers removeObjectForKey:key];
  if (interval > 0) {
    timer = [NSTimer timerWithTimeInterval:interval target:self selector:@selector(timerFired:)
      userInfo:@{@"key":key, @"interval":@(interval)} repeats:NO];
    for (NSString *mode in @[NSDefaultRunLoopMode, NSModalPanelRunLoopMode, NSConnectionReplyMode, NSEventTrackingRunLoopMode])
      [[NSRunLoop currentRunLoop] addTimer:timer forMode:mode];
    timers[key] = timer;
  }
}
- (BOOL)render:(NSDictionary *)config forKey:(NSString *)key head:(NSDictionary *)head
{
  if (![key isEqual:sharedKey]) return [self render:config head:head];
  for (NSDictionary *output in [connection outputs])
    if ([output[@"enabled"] boolValue] && ![self render:config head:output]) return NO;
  return YES;
}
- (void)advance:(NSString *)key head:(NSDictionary *)head
{
  NSDictionary *config = settings[key];
  if (![config[@"rotate"] boolValue]) return;
  NSArray *files = NXTDesktopPictureFiles(config[@"source"]);
  NSUInteger count = [files count];
  if (!count) return;
  NSUInteger current = [files indexOfObject:config[@"file"]];
  NSMutableArray *candidates = [files mutableCopy];
  if (current != NSNotFound) [candidates removeObjectAtIndex:current];
  NSUInteger index = current == NSNotFound || current >= [candidates count] ? 0 : current;
  while ([candidates count]) {
    if ([config[@"random"] boolValue]) index = arc4random_uniform((uint32_t)[candidates count]);
    NSMutableDictionary *next = [[config mutableCopy] autorelease];
    next[@"file"] = candidates[index];
    if ([self render:next forKey:key head:head]) {
      settings[key] = next;
      [self save];
      [self notifyChange:head];
      break;
    }
    [candidates removeObjectAtIndex:index];
    if (index >= [candidates count]) index = 0;
  }
  [candidates release];
}
- (void)notifyChange:(NSDictionary *)head
{
  [[NSDistributedNotificationCenter defaultCenter] postNotificationName:@"NXTDesktopPictureDidChange"
    object:WSSessionServiceName(@"DesktopPictures") userInfo:@{@"output":settings[sharedKey] ? @"" : head[@"name"]} deliverImmediately:YES];
}
- (void)advanceForEvent:(NSInteger)event timer:(NSString *)timerKey
{
  NSArray *heads = [connection outputs];
  for (NSDictionary *head in heads) {
    if (![head[@"enabled"] boolValue]) continue;
    NSString *key = displayKey(head, heads);
    BOOL shared = settings[sharedKey] != nil;
    if (shared) key = sharedKey;
    if (timerKey ? [timerKey isEqual:key] : [settings[key][@"interval"] integerValue] == event)
      [self advance:key head:head];
    if (shared) break;
  }
}
- (void)timerFired:(NSTimer *)timer
{
  NSString *key = [[[[timer userInfo] objectForKey:@"key"] retain] autorelease];
  if (timers[key] != timer) return;
  [self schedule:nil forKey:key];
  [self advanceForEvent:0 timer:key];
  [self schedule:settings[key] forKey:key];
}
- (void)advanceOnLogin { [self advanceForEvent:-1 timer:nil]; }
- (void)didResume:(NSNotification *)notification { [self advanceForEvent:-2 timer:nil]; }
- (void)updateOutputs
{
  NSArray *heads = [connection outputs];
  NSMutableSet *active = [NSMutableSet set], *ids = [NSMutableSet set];
  for (NSDictionary *head in heads) {
    if (![head[@"enabled"] boolValue]) continue;
    NSString *key = displayKey(head, heads);
    if (settings[sharedKey]) key = sharedKey;
    [active addObject:key]; [ids addObject:head[@"id"]];
    NSDictionary *config = settings[key];
    if (!config || !validSettings(config)) {
      if (rendered[head[@"id"]]) {
        [connection setWallpaperForOutput:head[@"id"] fileDescriptor:-1 width:0 height:0];
        [rendered removeObjectForKey:head[@"id"]];
      }
      continue;
    }
    if (![self render:config head:head]) {
      [self advance:key head:head];
      if (![self render:settings[key] head:head]) [self render:initialSettings() head:head];
    }
    [self schedule:config forKey:key];
  }
  for (NSString *key in [timers allKeys]) if (![active containsObject:key]) [self schedule:nil forKey:key];
  for (NSNumber *identifier in [rendered allKeys]) if (![ids containsObject:identifier]) [rendered removeObjectForKey:identifier];
}
- (NSDictionary *)preferences:(NSDictionary *)request
{
  NSArray *heads = [connection outputs];
  for (NSDictionary *head in heads) {
    if (![head[@"enabled"] boolValue] || ![request[@"output"] isEqual:head[@"name"]]) continue;
    NSString *individual = displayKey(head, heads);
    BOOL shared = settings[sharedKey] != nil;
    NSString *key = shared ? sharedKey : individual;
    NSDictionary *config = settings[key] ?: initialSettings();
    NSDictionary *changes = request[@"changes"];
    if (changes) {
      if (![changes isKindOfClass:[NSDictionary class]]) return nil;
      NSNumber *all = changes[@"allDisplays"];
      if (all && ![all isKindOfClass:[NSNumber class]]) return nil;
      if (all && ![all boolValue] && shared) {
        [settings removeObjectForKey:sharedKey];
        key = individual;
        config = settings[key] ?: initialSettings();
      } else {
        if ([all boolValue]) key = sharedKey;
        NSMutableDictionary *next = [[config mutableCopy] autorelease];
        for (NSString *field in initialSettings()) if (changes[field]) next[field] = changes[field];
        if (!validSettings(next) || ![self render:next forKey:key head:head]) {
          [self updateOutputs];
          return nil;
        }
        settings[key] = next;
        config = next;
      }
      [self save];
      [self updateOutputs];
    }
    NSMutableDictionary *reply = [[config mutableCopy] autorelease];
    reply[@"allDisplays"] = @(settings[sharedKey] != nil);
    return reply;
  }
  return nil;
}
@end
