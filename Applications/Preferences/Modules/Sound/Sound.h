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

#import <AppKit/AppKit.h>
#import <pulse/pulseaudio.h>
#import <Preferences.h>

@class OSEDefaults;

@interface Sound : NSObject <PrefsModule, NSTableViewDataSource, NSTableViewDelegate, NSTabViewDelegate>
{
  OSEDefaults *defaults;
  NSImage *image;
  NSView *view;
  NSTabView *tabs;
  NSTableView *alerts, *outputs, *inputs;
  NSPopUpButton *effectsDevice;
  NSSlider *alertVolume, *outputVolume, *balance, *inputVolume;
  NSButton *mute, *uiEffects, *volumeFeedback;
  NSView *inputMeter;
  NSTextField *outputNotice, *inputNotice;
  NSArray *sounds, *outputRows, *inputRows;
  NSMutableArray *newOutputs, *newInputs;
  NSString *defaultOutput, *defaultInput;
  NSString *meterSource;
  NSTimer *audioTimer;
  NSTask *previewSound;
  pa_mainloop *audioLoop;
  pa_context *audioContext;
  pa_stream *meterStream;
  NSUInteger pendingRequests;
  NSTimeInterval nextReconnect;
  BOOL refreshPending, updatingControls, paneVisible;
}
@end
