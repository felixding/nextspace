/* SPDX-License-Identifier: GPL-2.0-or-later */

#import <AppKit/NSView.h>

// Place below the window's fixed controls. Panes keep their laid-out size.
@interface NXTPaneView : NSView

@property (readonly) NSView *contentView;
- (void)setContentView:(NSView *)view animated:(BOOL)animated;

// Supply an application's fitted window frame. Completion runs with the pane
// installed and is discarded if another selection supersedes it.
- (void)setContentView:(NSView *)view windowFrame:(NSRect)frame animated:(BOOL)animated
            completion:(void (^)(void))completion;

@end
