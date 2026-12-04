/* Shared Workspace icon artwork. SPDX-License-Identifier: GPL-2.0-or-later */
#import <AppKit/AppKit.h>

@interface WSIconTileView : NSView
{
  NSCell *_imageCell;
  NSCell *_tileCell;
  NSImage *_thumbnail;
  BOOL _livePreview;
}
- (void)setImage:(NSImage *)image;
- (void)setLivePreview:(BOOL)enabled;
- (void)setThumbnailData:(NSData *)data;
@end
