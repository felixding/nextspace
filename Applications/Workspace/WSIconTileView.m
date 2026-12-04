/* Copyright (C) 2014-2021 Sergii Stoian; 2026 NEXTSPACE contributors.
   SPDX-License-Identifier: GPL-2.0-or-later */
#import "WSIconTileView.h"
#import <GNUstepGUI/GSDisplayServer.h>
#include <math.h>

@implementation WSIconTileView
- (id)initWithFrame:(NSRect)frame
{
  if (!(self = [super initWithFrame:frame])) return nil;
  _imageCell = [[NSCell alloc] initImageCell:nil];
  [_imageCell setBordered:NO];
  NSImage *tile = [[GSCurrentServer() iconTileImage] copy];
  [tile setScalesWhenResized:NO];
  [tile setSize:frame.size];
  _tileCell = [[NSCell alloc] initImageCell:tile];
  [_tileCell setBordered:NO];
  [tile release];
  return self;
}
- (void)dealloc
{
  [_imageCell release]; [_tileCell release];
  [_thumbnail release];
  [super dealloc];
}
- (void)setImage:(NSImage *)image
{
  if ([_imageCell image] == image) return;
  [_imageCell setImage:image];
  [self setNeedsDisplay:YES];
}
- (void)setThumbnailData:(NSData *)data
{
  if (_thumbnail || ![data length]) return;
  _thumbnail = [[NSImage alloc] initWithData:data];
  [self setNeedsDisplay:YES];
}
- (void)setLivePreview:(BOOL)enabled
{
  _livePreview = enabled;
  [self setNeedsDisplay:YES];
}
- (void)drawRect:(NSRect)rect
{
  NSRect bounds = [self bounds];
  [_tileCell drawWithFrame:bounds inView:self];
  NSSize size = [_thumbnail size];
  BOOL hasThumbnail = !_livePreview && size.width > 0 && size.height > 0;
  if (!_livePreview && !hasThumbnail) {
    [_imageCell drawWithFrame:bounds inView:self];
    return;
  }
  [NSGraphicsContext saveGraphicsState];
  [[NSGraphicsContext currentContext] setImageInterpolation:NSImageInterpolationHigh];
  if (hasThumbnail) {
    NSRect area = NSInsetRect(bounds, 6, 6);
    CGFloat scale = MIN(area.size.width / size.width, area.size.height / size.height);
    NSRect image = NSMakeRect(round(NSMidX(area) - size.width * scale / 2),
      round(NSMidY(area) - size.height * scale / 2), round(size.width * scale), round(size.height * scale));
    [_thumbnail drawInRect:image fromRect:NSZeroRect operation:NSCompositeSourceOver fraction:1.0];
  }
  [[_imageCell image] drawInRect:NSMakeRect(NSMaxX(bounds) - 20, NSMinY(bounds) + 4, 16, 16)
    fromRect:NSZeroRect operation:NSCompositeSourceOver fraction:1.0];
  [NSGraphicsContext restoreGraphicsState];
}
@end
