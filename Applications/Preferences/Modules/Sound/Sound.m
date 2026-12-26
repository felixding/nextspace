/* -*- mode: objc -*- */
//
// Project: Preferences
//
// Copyright (C) 2014-2019 Sergii Stoian
//
// This application is free software; you can redistribute it and/or
// modify it under the terms of the GNU General Public
// License as published by the Free Software Foundation; either
// version 2 of the License, or (at your option) any later version.
//
// This application is distributed in the hope that it will be useful,
// but WITHOUT ANY WARRANTY; without even the implied warranty of
// MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU
// Library General Public License for more details.
//
// You should have received a copy of the GNU General Public
// License along with this library; if not, write to the Free
// Software Foundation, Inc., 59 Temple Place, Suite 330, Boston, MA 02111 USA.
//

#import "PrefsControls.h"
#import "Sound.h"
#import <SystemKit/OSEDefaults.h>
#import <SoundKit/NXTSound.h>
#include <math.h>

// Live PulseAudio notifications may arrive during a slider drag. Keep the
// knob under the user's mouse until tracking ends.
@interface SoundSlider : NSSlider
@property (readonly) BOOL tracking;
@end

@implementation SoundSlider
- (void)mouseDown:(NSEvent *)event
{
  _tracking = YES;
  [super mouseDown:event];
  _tracking = NO;
}
@end

static NSSlider *Slider(NSView *parent, NSRect frame, double min, double max, id target, SEL action)
{
  NSSlider *slider = [[[SoundSlider alloc] initWithFrame:frame] autorelease];
  [slider setMinValue:min];
  [slider setMaxValue:max];
  [slider setContinuous:YES];
  [slider setTarget:target];
  [slider setAction:action];
  [parent addSubview:slider];
  return slider;
}

static NSTableView *DeviceTable(NSView *parent, NSRect frame, id owner)
{
  NSScrollView *scroll = [[[NSScrollView alloc] initWithFrame:frame] autorelease];
  [scroll setBorderType:NSBezelBorder];
  [scroll setHasVerticalScroller:YES];
  NSTableView *table = [[[NSTableView alloc] initWithFrame:[scroll contentView].bounds] autorelease];
  [table setAllowsMultipleSelection:NO];
  [table setAllowsEmptySelection:YES];
  [table setAllowsColumnReordering:NO];
  [table setAllowsColumnResizing:NO];
  [table setRowHeight:19];
  for (NSString *title in @[@"Name", @"Type"]) {
    NSTableColumn *column = [[[NSTableColumn alloc] initWithIdentifier:title] autorelease];
    [[column headerCell] setStringValue:title];
    [column setEditable:NO];
    [column setWidth:[title isEqual:@"Name"] ? floor(NSWidth(frame) * 0.58) : floor(NSWidth(frame) * 0.42) - 20];
    [table addTableColumn:column];
  }
  [table setDataSource:owner];
  [table setDelegate:owner];
  [scroll setDocumentView:table];
  [parent addSubview:scroll];
  return table;
}

static NSString *String(const char *value)
{
  return value ? [NSString stringWithUTF8String:value] ?: @"" : @"";
}

static NSString *DeviceType(pa_proplist *properties)
{
  NSString *bus = String(pa_proplist_gets(properties, PA_PROP_DEVICE_BUS));
  NSString *form = String(pa_proplist_gets(properties, PA_PROP_DEVICE_FORM_FACTOR));
  if ([bus isEqual:@"usb"]) return @"USB";
  if ([bus isEqual:@"bluetooth"] || [bus isEqual:@"bluez"]) return @"Bluetooth";
  if ([form isEqual:@"headphone"] || [form isEqual:@"headset"]) return @"Headphones";
  if ([bus isEqual:@"pci"] || [bus isEqual:@"platform"] || [form isEqual:@"internal"]) return @"Built-in";
  if ([bus isEqual:@"firewire"]) return @"FireWire";
  if ([form length]) return [form capitalizedString];
  return @"Audio device";
}

static NSDictionary *DeviceRow(const char *name, const char *description, pa_proplist *properties,
                               uint32_t index, pa_cvolume volume, pa_channel_map map,
                               BOOL muted, BOOL canVolume)
{
  return @{@"Name":String(description), @"Type":DeviceType(properties), @"device":String(name),
           @"index":@(index), @"volume":[NSValue value:&volume withObjCType:@encode(pa_cvolume)],
           @"map":[NSValue value:&map withObjCType:@encode(pa_channel_map)], @"mute":@(muted),
           @"canVolume":@(canVolume)};
}

// Keep the same device volume when changing balance and vice versa.
static pa_cvolume RowVolume(NSDictionary *row)
{
  pa_cvolume volume;
  pa_cvolume_init(&volume);
  [[row objectForKey:@"volume"] getValue:&volume];
  return volume;
}

static pa_channel_map RowMap(NSDictionary *row)
{
  pa_channel_map map;
  pa_channel_map_init(&map);
  [[row objectForKey:@"map"] getValue:&map];
  return map;
}

static void ReleaseOperation(pa_operation *operation)
{
  if (operation) pa_operation_unref(operation);
}

// The reference meter uses discrete segments. Draw them with the current theme
// colors, so this control remains readable in both NEXTSTEP and Aqua modes.
@interface SoundLevelMeter : NSView
{
  NSInteger level, peak;
  NSTimeInterval peakUntil;
}
- (void)setLevel:(float)value;
- (void)reset;
@end

@implementation SoundLevelMeter
- (void)setLevel:(float)value
{
  NSInteger next = lroundf(fmaxf(0, fminf(1, value)) * 15);
  NSInteger previousPeak = peak;
  NSTimeInterval now = [NSDate timeIntervalSinceReferenceDate];
  if (next >= peak || now >= peakUntil) {
    peak = next;
    peakUntil = now + 1.25;
  }
  if (next != level || previousPeak != peak) {
    level = next;
    [self setNeedsDisplay:YES];
  }
}
- (void)reset
{
  level = peak = 0;
  peakUntil = 0;
  [self setNeedsDisplay:YES];
}
- (void)drawRect:(NSRect)dirty
{
  NSRect bounds = [self bounds];
  CGFloat step = (NSWidth(bounds) - 7) / 14.0;
  for (NSInteger i = 0; i < 15; i++) {
    NSRect segment = NSMakeRect(NSMinX(bounds) + round(i * step),
      NSMidY(bounds) - 8, 7, 16);
    [[NSColor controlShadowColor] set];
    NSRectFill(segment);
    NSColor *color = (i < level || i + 1 == peak) ? [NSColor selectedControlColor] : [NSColor controlBackgroundColor];
    [color set];
    NSRectFill(NSInsetRect(segment, 1, 1));
  }
}
@end

@interface Sound (Audio)
- (void)refreshDevices;
- (void)requestFinished;
- (void)receiveOutput:(const pa_sink_info *)info;
- (void)receiveInput:(const pa_source_info *)info;
- (void)receiveServer:(const pa_server_info *)info;
- (void)audioChanged;
- (void)meterData:(pa_stream *)stream;
@end

static void ServerInfo(pa_context *context, const pa_server_info *info, void *owner)
{
  [(Sound *)owner receiveServer:info];
  [(Sound *)owner requestFinished];
}

static void OutputInfo(pa_context *context, const pa_sink_info *info, int end, void *owner)
{
  if (!end && info) [(Sound *)owner receiveOutput:info];
  else [(Sound *)owner requestFinished];
}

static void InputInfo(pa_context *context, const pa_source_info *info, int end, void *owner)
{
  if (!end && info) [(Sound *)owner receiveInput:info];
  else [(Sound *)owner requestFinished];
}

static void AudioChanged(pa_context *context, pa_subscription_event_type_t event, uint32_t index, void *owner)
{
  [(Sound *)owner audioChanged];
}

static void AudioReady(pa_context *context, void *owner)
{
  if (pa_context_get_state(context) != PA_CONTEXT_READY) return;
  pa_context_set_subscribe_callback(context, AudioChanged, owner);
  ReleaseOperation(pa_context_subscribe(context, PA_SUBSCRIPTION_MASK_SINK |
    PA_SUBSCRIPTION_MASK_SOURCE | PA_SUBSCRIPTION_MASK_SERVER, NULL, NULL));
  [(Sound *)owner refreshDevices];
}

static void MeterRead(pa_stream *stream, size_t bytes, void *owner)
{
  [(Sound *)owner meterData:stream];
}

@implementation Sound

- (void)dealloc
{
  [self setPaneWindow:nil];
  [NSObject cancelPreviousPerformRequestsWithTarget:self];
  [previewSound release];
  [image release];
  [view release];
  [sounds release];
  [outputRows release];
  [inputRows release];
  [super dealloc];
}

- (NSString *)buttonCaption { return @"Sound Preferences"; }

- (NSImage *)buttonImage
{
  if (!image) {
    NSString *path = [[NSBundle bundleForClass:[self class]] pathForResource:@"Sound" ofType:@"tiff"];
    image = [[NSImage alloc] initWithContentsOfFile:path];
  }
  return image;
}

- (NSArray *)loadSounds
{
  NSMutableDictionary *byPath = [NSMutableDictionary dictionary];
  NSFileManager *manager = [NSFileManager defaultManager];
  NSArray *extensions = @[@"snd", @"au", @"aif", @"aiff", @"wav", @"flac", @"ogg"];
  NSArray *libraries = NSStandardLibraryPaths();
  for (NSString *library in libraries) {
    NSString *directory = [library stringByAppendingPathComponent:@"Sounds"];
    NSString *type = [library isEqualToString:@"/usr/NextSpace"] ? @"Built-in" :
      ([library hasPrefix:NSHomeDirectory()] ? @"Custom" : @"System Shared");
    for (NSString *file in [manager contentsOfDirectoryAtPath:directory error:NULL]) {
      if ([file isEqual:@"SystemBeep.snd"] || ![extensions containsObject:[[file pathExtension] lowercaseString]]) continue;
      NSString *path = [directory stringByAppendingPathComponent:file];
      BOOL isDirectory = NO;
      if (![manager fileExistsAtPath:path isDirectory:&isDirectory] || isDirectory) continue;
      NSString *resolved = [path stringByResolvingSymlinksInPath];
      if (![byPath objectForKey:resolved])
        [byPath setObject:@{@"Name":[file stringByDeletingPathExtension], @"Type":type, @"path":path} forKey:resolved];
    }
  }
  return [[byPath allValues] sortedArrayUsingDescriptors:
    @[[NSSortDescriptor sortDescriptorWithKey:@"Name" ascending:YES selector:@selector(localizedCaseInsensitiveCompare:)],
      [NSSortDescriptor sortDescriptorWithKey:@"path" ascending:YES]]];
}

- (void)addIcon:(NSString *)name to:(NSView *)parent at:(NSPoint)origin
{
  NSImageView *icon = [[[NSImageView alloc] initWithFrame:NSMakeRect(origin.x, origin.y, 25, 25)] autorelease];
  NSString *path = [[NSBundle bundleForClass:[self class]] pathForResource:name ofType:@"tiff"];
  [icon setImage:[[[NSImage alloc] initWithContentsOfFile:path] autorelease]];
  [icon setImageScaling:NSImageScaleProportionallyDown];
  [parent addSubview:icon];
}

- (NSView *)view
{
  if (view) return view;
  defaults = [OSEDefaults globalUserDefaults];
  view = [[NSView alloc] initWithFrame:NSMakeRect(0, 0, PrefsPaneWidth, 420)];
  tabs = PrefsTabs(view, 66);

  NSView *effects = PrefsTab(tabs, @"Sound Effects");
  NSView *output = PrefsTab(tabs, @"Output");
  NSView *input = PrefsTab(tabs, @"Input");
  CGFloat width = NSWidth([effects bounds]);
  CGFloat top = NSHeight([effects bounds]);
  NSRect tableFrame = NSMakeRect(20, top - 133, width - 40, 98);
  PrefsLabel(effects, NSMakeRect(18, top - 29, width - 36, 20), @"Select an alert sound:", NSLeftTextAlignment);
  alerts = DeviceTable(effects, tableFrame, self);
  [alerts setTarget:self];
  [alerts setAction:@selector(selectAlert:)];
  PrefsLabel(effects, NSMakeRect(14, top - 169, 193, 22), @"Play sound effects through:", NSRightTextAlignment);
  effectsDevice = [[[NSPopUpButton alloc] initWithFrame:NSMakeRect(214, top - 171, 263, 27) pullsDown:NO] autorelease];
  [effectsDevice setTarget:self];
  [effectsDevice setAction:@selector(changeEffectsDevice:)];
  [effects addSubview:effectsDevice];

  PrefsLabel(effects, NSMakeRect(14, top - 199, 193, 23), @"Alert volume:", NSRightTextAlignment);
  [self addIcon:@"volMute" to:effects at:NSMakePoint(215, top - 201)];
  alertVolume = Slider(effects, NSMakeRect(242, top - 201, 190, 25), 0, PA_VOLUME_NORM, self, @selector(changeAlertVolume:));
  [self addIcon:@"volLoud" to:effects at:NSMakePoint(435, top - 201)];
  uiEffects = PrefsCheckbox(effects, NSMakeRect(214, top - 230, width - 225, 22), @"Play user interface sound effects", self, @selector(changeEffectsOption:));
  volumeFeedback = PrefsCheckbox(effects, NSMakeRect(214, top - 254, width - 225, 22), @"Play feedback when volume is changed", self, @selector(changeEffectsOption:));

  PrefsLabel(output, NSMakeRect(18, top - 29, width - 36, 20), @"Select a device for sound output:", NSLeftTextAlignment);
  outputs = DeviceTable(output, tableFrame, self);
  PrefsLabel(output, NSMakeRect(18, top - 167, width - 36, 20), @"Settings for the selected device:", NSLeftTextAlignment);
  PrefsLabel(output, NSMakeRect(14, top - 203, 193, 23), @"Balance:", NSRightTextAlignment);
  balance = Slider(output, NSMakeRect(242, top - 205, 190, 25), -1, 1, self, @selector(changeBalance:));
  PrefsLabel(output, NSMakeRect(224, top - 225, 60, 20), @"left", NSCenterTextAlignment);
  PrefsLabel(output, NSMakeRect(389, top - 225, 60, 20), @"right", NSCenterTextAlignment);
  outputNotice = PrefsLabel(output, NSMakeRect(14, top - 244, width - 28, 20), @"", NSCenterTextAlignment);

  PrefsLabel(input, NSMakeRect(18, top - 29, width - 36, 20), @"Select a device for sound input:", NSLeftTextAlignment);
  inputs = DeviceTable(input, tableFrame, self);
  PrefsLabel(input, NSMakeRect(18, top - 167, width - 36, 20), @"Settings for the selected device:", NSLeftTextAlignment);
  PrefsLabel(input, NSMakeRect(14, top - 196, 193, 23), @"Input volume:", NSRightTextAlignment);
  [self addIcon:@"micMute" to:input at:NSMakePoint(215, top - 198)];
  inputVolume = Slider(input, NSMakeRect(242, top - 198, 190, 25), 0, PA_VOLUME_NORM, self, @selector(changeVolume:));
  [self addIcon:@"micLoud" to:input at:NSMakePoint(435, top - 198)];
  PrefsLabel(input, NSMakeRect(14, top - 228, 193, 23), @"Input level:", NSRightTextAlignment);
  inputMeter = [[[SoundLevelMeter alloc] initWithFrame:NSMakeRect(215, top - 228, 245, 22)] autorelease];
  [input addSubview:inputMeter];
  inputNotice = PrefsLabel(input, NSMakeRect(14, top - 254, width - 28, 20), @"", NSCenterTextAlignment);

  PrefsLabel(view, NSMakeRect(82, 21, 145, 24), @"Output volume:", NSRightTextAlignment);
  [self addIcon:@"volMute" to:view at:NSMakePoint(234, 21)];
  outputVolume = Slider(view, NSMakeRect(260, 21, 190, 25), 0, PA_VOLUME_NORM, self, @selector(changeVolume:));
  [self addIcon:@"volLoud" to:view at:NSMakePoint(454, 21)];
  mute = PrefsCheckbox(view, NSMakeRect(496, 21, 100, 25), @"Mute", self, @selector(changeMute:));

  NSString *selected = [[NSUserDefaults standardUserDefaults] stringForKey:@"SoundTab"];
  if (selected && [tabs indexOfTabViewItemWithIdentifier:selected] != NSNotFound)
    [tabs selectTabViewItemWithIdentifier:selected];
  [tabs setDelegate:self];
  return view;
}

- (NSArray *)searchTargets
{
  return @[@{@"id":@"alert", @"title":@"Alert sound", @"aliases":@[@"beep", @"sound effects", @"system sounds"]},
           @{@"id":@"alertVolume", @"title":@"Alert volume", @"aliases":@[@"sound effects volume"]},
           @{@"id":@"effectsDevice", @"title":@"Play sound effects through", @"aliases":@[@"alert output"]},
           @{@"id":@"output", @"title":@"Sound output", @"aliases":@[@"speakers", @"headphones", @"output device"]},
           @{@"id":@"volume", @"title":@"Output volume", @"aliases":@[@"mute", @"speaker volume"]},
           @{@"id":@"balance", @"title":@"Balance", @"aliases":@[@"left", @"right", @"stereo"]},
           @{@"id":@"input", @"title":@"Sound input", @"aliases":@[@"microphone", @"input device"]},
           @{@"id":@"inputVolume", @"title":@"Input volume", @"aliases":@[@"microphone level", @"input level"]}];
}

- (NSView *)revealSearchTarget:(NSString *)identifier
{
  if ([identifier isEqual:@"volume"]) return outputVolume;
  if ([identifier isEqual:@"output"] || [identifier isEqual:@"balance"]) {
    [tabs selectTabViewItemWithIdentifier:@"Output"];
    return [identifier isEqual:@"output"] ? outputs : balance;
  }
  if ([identifier hasPrefix:@"input"]) {
    [tabs selectTabViewItemWithIdentifier:@"Input"];
    return [identifier isEqual:@"input"] ? inputs : inputVolume;
  }
  [tabs selectTabViewItemWithIdentifier:@"Sound Effects"];
  if ([identifier isEqual:@"alertVolume"]) return alertVolume;
  if ([identifier isEqual:@"effectsDevice"]) return effectsDevice;
  return alerts;
}

- (NSArray *)rowsForTable:(NSTableView *)table
{
  return table == alerts ? sounds : (table == outputs ? outputRows : inputRows);
}

- (NSInteger)numberOfRowsInTableView:(NSTableView *)table
{
  return [[self rowsForTable:table] count];
}

- (id)tableView:(NSTableView *)table objectValueForTableColumn:(NSTableColumn *)column row:(NSInteger)row
{
  NSArray *rows = [self rowsForTable:table];
  if (row < 0 || row >= (NSInteger)[rows count]) return nil;
  return [[rows objectAtIndex:row] objectForKey:[column identifier]];
}

- (NSInteger)indexOfDefault:(NSArray *)rows name:(NSString *)name
{
  for (NSUInteger i = 0; i < [rows count]; i++) {
    NSDictionary *row = [rows objectAtIndex:i];
    if ([[row objectForKey:@"device"] isEqual:name] &&
        (![row objectForKey:@"port"] || [[row objectForKey:@"active"] boolValue])) return i;
  }
  return -1;
}

- (NSDictionary *)currentDevice:(BOOL)input
{
  NSArray *rows = input ? inputRows : outputRows;
  NSInteger row = [self indexOfDefault:rows name:input ? defaultInput : defaultOutput];
  return row >= 0 ? [rows objectAtIndex:row] : nil;
}

- (void)selectRow:(NSInteger)row ofTable:(NSTableView *)table
{
  if ([table selectedRow] == row) return;
  if (row < 0) [table deselectAll:self];
  else {
    [table selectRowIndexes:[NSIndexSet indexSetWithIndex:row] byExtendingSelection:NO];
    [table scrollRowToVisible:row];
  }
}

- (void)reloadAlerts
{
  [sounds release];
  sounds = [[self loadSounds] retain];
  updatingControls = YES;
  [alerts reloadData];
  NSString *selected = [[NXTSound alertSoundPath] stringByResolvingSymlinksInPath];
  NSInteger match = -1;
  for (NSUInteger i = 0; i < [sounds count]; i++)
    if ([[[[sounds objectAtIndex:i] objectForKey:@"path"] stringByResolvingSymlinksInPath] isEqual:selected]) match = i;
  [self selectRow:match ofTable:alerts];
  updatingControls = NO;
}

- (void)updateEffectsDevice
{
  NSString *chosen = [defaults objectForKey:@"NXSoundEffectsDevice"];
  NSMutableArray *names = [NSMutableArray arrayWithObject:@""];
  NSMutableArray *labels = [NSMutableArray arrayWithObject:@"Selected sound output device"];
  for (NSDictionary *row in outputRows) {
    NSString *name = [row objectForKey:@"device"];
    if (![names containsObject:name] && (![row objectForKey:@"port"] || [[row objectForKey:@"active"] boolValue])) {
      [names addObject:name];
      [labels addObject:[row objectForKey:@"Name"]];
    }
  }
  NSMutableArray *oldNames = [NSMutableArray array], *oldLabels = [NSMutableArray array];
  for (NSMenuItem *item in [effectsDevice itemArray]) {
    [oldNames addObject:[item representedObject] ?: @""];
    [oldLabels addObject:[item title]];
  }
  if (![oldNames isEqual:names] || ![oldLabels isEqual:labels]) {
    [effectsDevice removeAllItems];
    for (NSUInteger i = 0; i < [names count]; i++) {
      NSMenuItem *item = [[[NSMenuItem alloc] initWithTitle:[labels objectAtIndex:i] action:NULL keyEquivalent:@""] autorelease];
      [item setRepresentedObject:[names objectAtIndex:i]];
      [[effectsDevice menu] addItem:item];
    }
  }
  NSUInteger index = [names indexOfObject:chosen ?: @""];
  [effectsDevice selectItemAtIndex:index == NSNotFound ? 0 : index];
  [effectsDevice setEnabled:[outputRows count] > 0];
}

- (void)updateControls
{
  updatingControls = YES;
  NSDictionary *out = [self currentDevice:NO], *in = [self currentDevice:YES];
  BOOL canOutput = [[out objectForKey:@"canVolume"] boolValue], canInput = [[in objectForKey:@"canVolume"] boolValue];
  pa_cvolume outVolume = RowVolume(out), inVolume = RowVolume(in);
  pa_channel_map map = RowMap(out);
  BOOL canBalance = canOutput && pa_channel_map_can_balance(&map);
  [outputVolume setEnabled:canOutput];
  if (![(SoundSlider *)outputVolume tracking])
    [outputVolume setIntegerValue:canOutput ? pa_cvolume_max(&outVolume) : 0];
  [mute setEnabled:out != nil];
  [mute setState:[[out objectForKey:@"mute"] boolValue]];
  [balance setEnabled:canBalance];
  if (![(SoundSlider *)balance tracking])
    [balance setDoubleValue:canBalance ? pa_cvolume_get_balance(&outVolume, &map) : 0];
  [inputVolume setEnabled:canInput];
  if (![(SoundSlider *)inputVolume tracking])
    [inputVolume setIntegerValue:canInput ? pa_cvolume_max(&inVolume) : 0];
  [outputNotice setStringValue:!out ? @"No output devices found" : (!canBalance ? @"The selected device has no balance control" : @"")];
  [inputNotice setStringValue:!in ? @"No input devices found" : (!canInput ? @"The selected device has no input volume control" : @"")];
  [self selectRow:[self indexOfDefault:outputRows name:defaultOutput] ofTable:outputs];
  [self selectRow:[self indexOfDefault:inputRows name:defaultInput] ofTable:inputs];
  [self updateEffectsDevice];
  NSUInteger alert = [NXTSound alertSoundVolume];
  if (![(SoundSlider *)alertVolume tracking]) [alertVolume setIntegerValue:alert];
  [alertVolume setToolTip:[NSString stringWithFormat:@"%lu%% of output volume", (unsigned long)(100 * alert / PA_VOLUME_NORM)]];
  [alertVolume setEnabled:[outputRows count] > 0];
  [uiEffects setState:[NXTSound playsUserInterfaceSounds]];
  [volumeFeedback setState:[NXTSound playsVolumeFeedback]];
  updatingControls = NO;
  [self updateMeter];
}

- (void)tabView:(NSTabView *)tabView didSelectTabViewItem:(NSTabViewItem *)item
{
  [[NSUserDefaults standardUserDefaults] setObject:[item identifier] forKey:@"SoundTab"];
  [self updateMeter];
}

- (void)selectAlert:(id)sender
{
  NSInteger row = [alerts selectedRow];
  if (updatingControls || row < 0 || row >= (NSInteger)[sounds count]) return;
  NSString *path = [[sounds objectAtIndex:row] objectForKey:@"path"];
  if (![[defaults objectForKey:@"NXSystemBeep"] isEqual:path]) {
    [defaults setObject:path forKey:@"NXSystemBeep"];
    [defaults synchronize];
  }
  [NSObject cancelPreviousPerformRequestsWithTarget:self selector:@selector(playAlert) object:nil];
  [self performSelector:@selector(playAlert) withObject:nil afterDelay:0.05];
}

- (void)changeEffectsDevice:(id)sender
{
  NSString *device = [[effectsDevice selectedItem] representedObject];
  if (!device) return;
  [defaults setObject:device forKey:@"NXSoundEffectsDevice"];
  [defaults synchronize];
}

- (void)changeEffectsOption:(NSButton *)sender
{
  [defaults setBool:[sender state] == NSOnState
             forKey:sender == uiEffects ? @"NXPlayUserInterfaceSounds" : @"NXPlayVolumeFeedback"];
  [defaults synchronize];
}

- (void)stopPreviewSound
{
  if ([previewSound isRunning]) [previewSound terminate];
  [previewSound release];
  previewSound = nil;
}

- (void)playAlert
{
  [NSObject cancelPreviousPerformRequestsWithTarget:self selector:@selector(playAlert) object:nil];
  [self stopPreviewSound];
  previewSound = [[NXTSound playSystemAlert] retain];
}

- (void)playFeedback
{
  [self stopPreviewSound];
  previewSound = [[NXTSound playVolumeFeedback] retain];
}

- (void)changeAlertVolume:(NSSlider *)sender
{
  [sender setToolTip:[NSString stringWithFormat:@"%ld%% of output volume", (long)(100 * [sender integerValue] / PA_VOLUME_NORM)]];
  [defaults setInteger:[sender integerValue] forKey:@"NXAlertSoundVolume"];
  [defaults synchronize];
  [NSObject cancelPreviousPerformRequestsWithTarget:self selector:@selector(playAlert) object:nil];
  [self performSelector:@selector(playAlert) withObject:nil afterDelay:0.15];
}

- (void)changeVolume:(NSSlider *)sender
{
  BOOL input = sender == inputVolume;
  NSDictionary *row = [self currentDevice:input];
  if (!row || !audioContext || updatingControls) return;
  pa_cvolume volume = RowVolume(row);
  pa_cvolume_scale(&volume, (pa_volume_t)[sender integerValue]);
  uint32_t index = [[row objectForKey:@"index"] unsignedIntValue];
  if (input) ReleaseOperation(pa_context_set_source_volume_by_index(audioContext, index, &volume, NULL, NULL));
  else {
    ReleaseOperation(pa_context_set_sink_volume_by_index(audioContext, index, &volume, NULL, NULL));
    if ([[row objectForKey:@"mute"] boolValue]) ReleaseOperation(pa_context_set_sink_mute_by_index(audioContext, index, 0, NULL, NULL));
    [NSObject cancelPreviousPerformRequestsWithTarget:self selector:@selector(playFeedback) object:nil];
    if ([NXTSound playsVolumeFeedback])
      [self performSelector:@selector(playFeedback) withObject:nil afterDelay:0.15];
  }
}

- (void)changeBalance:(NSSlider *)sender
{
  NSDictionary *row = [self currentDevice:NO];
  if (!row || !audioContext || updatingControls) return;
  pa_cvolume volume = RowVolume(row);
  pa_channel_map map = RowMap(row);
  if (pa_channel_map_can_balance(&map)) {
    pa_cvolume_set_balance(&volume, &map, [sender doubleValue]);
    ReleaseOperation(pa_context_set_sink_volume_by_index(audioContext, [[row objectForKey:@"index"] unsignedIntValue], &volume, NULL, NULL));
  }
}

- (void)changeMute:(NSButton *)sender
{
  NSDictionary *row = [self currentDevice:NO];
  if (row && audioContext)
    ReleaseOperation(pa_context_set_sink_mute_by_index(audioContext, [[row objectForKey:@"index"] unsignedIntValue], [sender state] == NSOnState, NULL, NULL));
}

- (void)tableViewSelectionDidChange:(NSNotification *)notification
{
  NSTableView *table = [notification object];
  if (updatingControls) return;
  if (table == alerts) { [self selectAlert:table]; return; }
  if (!audioContext) return;
  NSInteger index = [table selectedRow];
  NSArray *rows = [self rowsForTable:table];
  if (index < 0 || index >= (NSInteger)[rows count]) {
    [self updateControls];
    return;
  }
  NSDictionary *row = [rows objectAtIndex:index];
  const char *name = [[row objectForKey:@"device"] UTF8String];
  const char *port = [[row objectForKey:@"port"] UTF8String];
  if (table == outputs) {
    if (port) ReleaseOperation(pa_context_set_sink_port_by_name(audioContext, name, port, NULL, NULL));
    ReleaseOperation(pa_context_set_default_sink(audioContext, name, NULL, NULL));
  } else {
    if (port) ReleaseOperation(pa_context_set_source_port_by_name(audioContext, name, port, NULL, NULL));
    ReleaseOperation(pa_context_set_default_source(audioContext, name, NULL, NULL));
  }
  [self audioChanged];
}

- (void)receiveOutput:(const pa_sink_info *)info
{
  NSDictionary *base = DeviceRow(info->name, info->description, info->proplist, info->index,
    info->volume, info->channel_map, info->mute, pa_cvolume_valid(&info->volume));
  NSUInteger initial = [newOutputs count];
  for (uint32_t i = 0; i < info->n_ports; i++) {
    pa_sink_port_info *port = info->ports[i];
    BOOL active = info->active_port && strcmp(port->name, info->active_port->name) == 0;
    if (!active && port->available == PA_PORT_AVAILABLE_NO) continue;
    NSMutableDictionary *row = [NSMutableDictionary dictionaryWithDictionary:base];
    [row setObject:String(port->description) forKey:@"Name"];
    [row setObject:String(port->name) forKey:@"port"];
    [row setObject:@(active) forKey:@"active"];
    [newOutputs addObject:row];
  }
  if ([newOutputs count] == initial) [newOutputs addObject:base];
}

- (void)receiveInput:(const pa_source_info *)info
{
  if (info->monitor_of_sink != PA_INVALID_INDEX) return;
  NSDictionary *base = DeviceRow(info->name, info->description, info->proplist, info->index,
    info->volume, info->channel_map, info->mute, pa_cvolume_valid(&info->volume));
  NSUInteger initial = [newInputs count];
  for (uint32_t i = 0; i < info->n_ports; i++) {
    pa_source_port_info *port = info->ports[i];
    BOOL active = info->active_port && strcmp(port->name, info->active_port->name) == 0;
    if (!active && port->available == PA_PORT_AVAILABLE_NO) continue;
    NSMutableDictionary *row = [NSMutableDictionary dictionaryWithDictionary:base];
    [row setObject:String(port->description) forKey:@"Name"];
    [row setObject:String(port->name) forKey:@"port"];
    [row setObject:@(active) forKey:@"active"];
    [newInputs addObject:row];
  }
  if ([newInputs count] == initial) [newInputs addObject:base];
}

- (void)receiveServer:(const pa_server_info *)info
{
  if (!info) return;
  [defaultOutput release];
  defaultOutput = [String(info->default_sink_name) copy];
  [defaultInput release];
  defaultInput = [String(info->default_source_name) copy];
}

- (void)refreshDevices
{
  if (!audioContext || pa_context_get_state(audioContext) != PA_CONTEXT_READY) return;
  if (pendingRequests) { refreshPending = YES; return; }
  refreshPending = NO;
  newOutputs = [NSMutableArray new];
  newInputs = [NSMutableArray new];
  pendingRequests = 3;
  pa_operation *operation = pa_context_get_server_info(audioContext, ServerInfo, self);
  if (operation) pa_operation_unref(operation); else [self requestFinished];
  operation = pa_context_get_sink_info_list(audioContext, OutputInfo, self);
  if (operation) pa_operation_unref(operation); else [self requestFinished];
  operation = pa_context_get_source_info_list(audioContext, InputInfo, self);
  if (operation) pa_operation_unref(operation); else [self requestFinished];
}

- (void)replaceRows:(NSArray **)rows with:(NSArray *)replacement table:(NSTableView *)table
{
  BOOL reload = ![[*rows valueForKey:@"Name"] isEqual:[replacement valueForKey:@"Name"]] ||
    ![[*rows valueForKey:@"Type"] isEqual:[replacement valueForKey:@"Type"]] ||
    ![[*rows valueForKey:@"device"] isEqual:[replacement valueForKey:@"device"]];
  [*rows release];
  *rows = [replacement copy];
  if (reload) [table reloadData];
}

- (void)requestFinished
{
  if (!pendingRequests || --pendingRequests) return;
  updatingControls = YES;
  [self replaceRows:&outputRows with:newOutputs table:outputs];
  [self replaceRows:&inputRows with:newInputs table:inputs];
  [newOutputs release]; newOutputs = nil;
  [newInputs release]; newInputs = nil;
  [self updateControls];
  if (refreshPending) [self refreshDevices];
}

- (void)audioChanged { refreshPending = YES; }

- (void)stopMeter
{
  if (meterStream) {
    pa_stream_set_read_callback(meterStream, NULL, NULL);
    pa_stream_disconnect(meterStream);
    pa_stream_unref(meterStream);
    meterStream = NULL;
  }
  [meterSource release];
  meterSource = nil;
  [(SoundLevelMeter *)inputMeter reset];
}

- (void)updateMeter
{
  NSDictionary *source = [self currentDevice:YES];
  NSString *name = [source objectForKey:@"device"];
  BOOL wanted = paneVisible && name && audioContext &&
    pa_context_get_state(audioContext) == PA_CONTEXT_READY &&
    [[[tabs selectedTabViewItem] identifier] isEqual:@"Input"];
  if (!wanted) { [self stopMeter]; return; }
  if (meterStream && [meterSource isEqual:name] && PA_STREAM_IS_GOOD(pa_stream_get_state(meterStream))) return;
  [self stopMeter];
  pa_sample_spec spec = {PA_SAMPLE_FLOAT32NE, 25, 1};
  pa_buffer_attr attr = {.maxlength = (uint32_t)-1, .fragsize = sizeof(float),
                        .tlength = (uint32_t)-1, .prebuf = (uint32_t)-1, .minreq = (uint32_t)-1};
  meterStream = pa_stream_new(audioContext, "Sound Input Level", &spec, NULL);
  if (meterStream) {
    pa_stream_set_read_callback(meterStream, MeterRead, self);
    if (pa_stream_connect_record(meterStream, [name UTF8String], &attr,
          PA_STREAM_PEAK_DETECT | PA_STREAM_ADJUST_LATENCY | PA_STREAM_DONT_MOVE) == 0) {
      meterSource = [name copy];
      return;
    }
  }
  [self stopMeter];
}

- (void)meterData:(pa_stream *)stream
{
  const void *data = NULL;
  size_t bytes = 0;
  float peak = 0;
  if (pa_stream_peek(stream, &data, &bytes) < 0) return;
  if (data)
    for (size_t i = 0; i < bytes / sizeof(float); i++) peak = fmaxf(peak, fabsf(((const float *)data)[i]));
  if (bytes) pa_stream_drop(stream);
  [(SoundLevelMeter *)inputMeter setLevel:peak];
}

- (void)closeAudio
{
  [self stopMeter];
  if (audioContext) {
    pa_context_set_state_callback(audioContext, NULL, NULL);
    pa_context_set_subscribe_callback(audioContext, NULL, NULL);
    pa_context_disconnect(audioContext);
    pa_context_unref(audioContext);
    audioContext = NULL;
  }
  if (audioLoop) { pa_mainloop_free(audioLoop); audioLoop = NULL; }
  [newOutputs release]; newOutputs = nil;
  [newInputs release]; newInputs = nil;
  [outputRows release]; outputRows = nil;
  [inputRows release]; inputRows = nil;
  [defaultOutput release]; defaultOutput = nil;
  [defaultInput release]; defaultInput = nil;
  pendingRequests = 0;
  refreshPending = NO;
}

- (void)openAudio
{
  audioLoop = pa_mainloop_new();
  if (!audioLoop) return;
  audioContext = pa_context_new(pa_mainloop_get_api(audioLoop), "System Preferences");
  if (!audioContext) { [self closeAudio]; return; }
  pa_context_set_state_callback(audioContext, AudioReady, self);
  if (pa_context_connect(audioContext, NULL, PA_CONTEXT_NOAUTOSPAWN, NULL) < 0) [self closeAudio];
}

- (void)audioTick:(NSTimer *)timer
{
  // All callbacks and AppKit updates run on the same thread. No UI polling
  // except the nonblocking audio event loop while this pane is visible.
  if (!audioContext) {
    NSTimeInterval now = [NSDate timeIntervalSinceReferenceDate];
    if (now >= nextReconnect) { nextReconnect = now + 1; [self openAudio]; }
    return;
  }
  int dispatched = 0;
  for (NSUInteger i = 0; i < 12; i++) {
    dispatched = pa_mainloop_iterate(audioLoop, 0, NULL);
    if (dispatched <= 0) break;
  }
  if (dispatched < 0 || !PA_CONTEXT_IS_GOOD(pa_context_get_state(audioContext))) {
    [self closeAudio];
    updatingControls = YES;
    [outputs reloadData];
    [inputs reloadData];
    [self updateControls];
    return;
  }
  if (refreshPending && !pendingRequests) [self refreshDevices];
}

- (void)setPaneWindow:(NSWindow *)window
{
  paneVisible = window != nil;
  if (!paneVisible) {
    [audioTimer invalidate];
    audioTimer = nil;
    [NSObject cancelPreviousPerformRequestsWithTarget:self];
    [self stopPreviewSound];
    [self closeAudio];
    return;
  }
  if (audioTimer) return;
  [defaults synchronize];
  [defaults reload];
  [self reloadAlerts];
  updatingControls = YES;
  [outputs reloadData];
  [inputs reloadData];
  [self updateControls];
  [self openAudio];
  audioTimer = [NSTimer timerWithTimeInterval:0.04 target:self selector:@selector(audioTick:) userInfo:nil repeats:YES];
  [[NSRunLoop currentRunLoop] addTimer:audioTimer forMode:NSDefaultRunLoopMode];
  [[NSRunLoop currentRunLoop] addTimer:audioTimer forMode:NSEventTrackingRunLoopMode];
}

@end
