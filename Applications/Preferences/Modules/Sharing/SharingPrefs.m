#import <AppKit/AppKit.h>
#import <Block.h>
#import "Preferences.h"

enum { ScreenSharing, FileSharing, RemoteLogin, ServiceCount };
enum { PaneWidth = 566, PaneHeight = 322, DetailX = 200, DetailWidth = 350 };
enum { ComputerNameOperation = -1, HostnameOperation = -2, StatusError = -3 };
typedef enum { NameInput, VNCPasswordInput, SMBPasswordInput } SharingInputKind;

static const struct {
  NSString *title;
  NSString *identifier;
  NSString *action;
} Services[ServiceCount] = {
  {@"Screen Sharing", @"screen-sharing", @"screen"},
  {@"File Sharing", @"file-sharing", @"files"},
  {@"Remote Login", @"remote-login", @"login"},
};
static NSString *const VNCPunctuation = @"!$&()*+,-./:;=?@[]^_{|}~";

@class SharingPrefs;

@interface SharingServiceList : NSTableView
{
  SharingPrefs *owner;
}
- (void)setOwner:(SharingPrefs *)value;
@end

@interface SharingInputPanel : NSPanel <NSTextFieldDelegate>
{
  NSTextField *input, *feedback;
  SharingInputKind inputKind;
}
- (void)setInput:(NSTextField *)field feedback:(NSTextField *)message kind:(SharingInputKind)kind;
@end

@interface SharingPrefs : NSObject <PrefsModule, NSTableViewDataSource, NSTableViewDelegate, NSTextFieldDelegate>
{
  NSView *pane, *folderDetails;
  SharingServiceList *serviceList;
  NSTableView *folderList;
  NSTextField *computer, *hostname, *status, *summary, *connection, *account, *message;
  NSImageView *indicator;
  NSImage *statusOn, *statusOff;
  NSButton *editHostname, *options, *add, *remove, *access;
  NSWindow *paneWindow;
  NSTimer *timer;
  NSDictionary *snapshot;
  NSString *requestError;
  void (^actionAfterNameSave)(void);
  NSUInteger requestID;
  NSInteger operationService, errorService;
  BOOL updating, reading, rendering;
}
- (void)toggleServiceAtRow:(NSInteger)row;
@end

@implementation SharingServiceList
- (void)setOwner:(SharingPrefs *)value { owner = value; }

- (void)mouseDown:(NSEvent *)event
{
  NSPoint point = [self convertPoint:[event locationInWindow] fromView:nil];
  NSInteger row = [self rowAtPoint:point];
  if (row >= 0 && [self columnAtPoint:point] == 0) {
    [[self window] makeFirstResponder:self];
    [self selectRowIndexes:[NSIndexSet indexSetWithIndex:row] byExtendingSelection:NO];
    if ([event clickCount] == 1) [owner toggleServiceAtRow:row];
    return;
  }
  [super mouseDown:event];
}

- (void)keyDown:(NSEvent *)event
{
  if ([[event characters] isEqualToString:@" "] && [self selectedRow] >= 0) {
    [owner toggleServiceAtRow:[self selectedRow]];
    return;
  }
  [super keyDown:event];
}
@end

@implementation SharingInputPanel
- (void)setInput:(NSTextField *)field feedback:(NSTextField *)message kind:(SharingInputKind)kind
{
  input = field;
  feedback = message;
  inputKind = kind;
  if (feedback) [input setDelegate:self];
}

- (void)controlTextDidChange:(NSNotification *)notification { [feedback setStringValue:@""]; }
- (void)cancelOperation:(id)sender { [NSApp stopModalWithCode:NSCancelButton]; }
- (void)accept:(id)sender
{
  NSString *value = [[input currentEditor] string] ?: [input stringValue];
  NSString *error = nil;
  if (inputKind == VNCPasswordInput) {
    NSString *allowed = [@"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
      stringByAppendingString:VNCPunctuation];
    NSCharacterSet *unsupported = [[NSCharacterSet characterSetWithCharactersInString:allowed] invertedSet];
    if ([value length] < 8 || [value length] > 64) error = @"Enter a password with 8–64 characters.";
    else if ([value rangeOfCharacterFromSet:unsupported].location != NSNotFound)
      error = [NSString stringWithFormat:@"Use letters, numbers or these symbols without spaces.\n%@", VNCPunctuation];
  } else if (inputKind == SMBPasswordInput) {
    NSUInteger count = [value lengthOfBytesUsingEncoding:NSUTF32LittleEndianStringEncoding] / 4;
    if (count < 8 || count > 128) error = @"Enter a password with 8–128 characters.";
  }
  if (error) {
    [feedback setStringValue:error];
    [self makeFirstResponder:input];
    return;
  }
  [NSApp stopModalWithCode:NSOKButton];
}
@end

static NSTextField *Label(NSView *parent, NSRect frame, NSString *title, BOOL bold)
{
  NSTextField *field = [[[NSTextField alloc] initWithFrame:frame] autorelease];
  [field setBezeled:NO];
  [field setDrawsBackground:NO];
  [field setEditable:NO];
  [field setSelectable:NO];
  [field setFont:bold ? [NSFont boldSystemFontOfSize:12] : [NSFont systemFontOfSize:12]];
  [field setStringValue:title];
  [parent addSubview:field];
  return field;
}

static NSButton *Button(NSView *parent, NSRect frame, NSString *title, id target, SEL action)
{
  NSButton *button = [[[NSButton alloc] initWithFrame:frame] autorelease];
  [button setTitle:title];
  [button setFont:[NSFont systemFontOfSize:12]];
  [button setTarget:target];
  [button setAction:action];
  [parent addSubview:button];
  return button;
}

static NSScrollView *ListFrame(NSView *parent, NSRect frame, BOOL scrolls)
{
  NSScrollView *scroll = [[[NSScrollView alloc] initWithFrame:frame] autorelease];
  [scroll setBorderType:NSBezelBorder];
  [scroll setHasVerticalScroller:scrolls];
  [scroll setAutohidesScrollers:YES];
  [parent addSubview:scroll];
  return scroll;
}

static NSTableColumn *Column(NSString *identifier, NSString *title, CGFloat width)
{
  NSTableColumn *column = [[[NSTableColumn alloc] initWithIdentifier:identifier] autorelease];
  [[column headerCell] setStringValue:title];
  [[column headerCell] setFont:[NSFont systemFontOfSize:11]];
  [[column dataCell] setFont:[NSFont systemFontOfSize:12]];
  [column setEditable:NO];
  [column setWidth:width];
  return column;
}

static void Divider(NSView *parent, CGFloat y)
{
  NSBox *line = [[[NSBox alloc] initWithFrame:NSMakeRect(16, y, PaneWidth - 32, 2)] autorelease];
  [line setBoxType:NSBoxSeparator];
  [parent addSubview:line];
}

@implementation SharingPrefs

- (NSString *)buttonCaption { return @"Sharing"; }
- (NSImage *)buttonImage
{
  NSString *path = [[NSBundle mainBundle] pathForResource:@"Sharing" ofType:@"png" inDirectory:@"PaneIcons"];
  return path ? [[[NSImage alloc] initWithContentsOfFile:path] autorelease] : nil;
}

- (NSArray *)searchTargets
{
  return @[
    @{@"id": Services[ScreenSharing].identifier, @"title": Services[ScreenSharing].title, @"aliases": @[@"VNC", @"remote desktop"]},
    @{@"id": Services[FileSharing].identifier, @"title": Services[FileSharing].title, @"aliases": @[@"SMB", @"Samba", @"shared folders"]},
    @{@"id": Services[RemoteLogin].identifier, @"title": Services[RemoteLogin].title, @"aliases": @[@"SSH", @"OpenSSH"]},
  ];
}

- (NSView *)revealSearchTarget:(NSString *)identifier
{
  for (NSInteger row = 0; row < ServiceCount; row++) {
    if ([identifier isEqualToString:Services[row].identifier]) {
      [serviceList selectRowIndexes:[NSIndexSet indexSetWithIndex:row] byExtendingSelection:NO];
      return serviceList;
    }
  }
  return nil;
}

- (NSView *)view
{
  if (pane) return pane;
  pane = [[NSView alloc] initWithFrame:NSMakeRect(0, 0, PaneWidth, PaneHeight)];
  [Label(pane, NSMakeRect(16, 282, 112, 20), @"Computer Name:", NO) setAlignment:NSRightTextAlignment];
  computer = [[[NSTextField alloc] initWithFrame:NSMakeRect(134, 281, 416, 24)] autorelease];
  [computer setFont:[NSFont systemFontOfSize:12]];
  [computer setSelectable:YES];
  [computer setDelegate:self];
  [pane addSubview:computer];
  hostname = Label(pane, NSMakeRect(134, 246, 340, 31), @"", NO);
  [hostname setFont:[NSFont systemFontOfSize:11]];
  [hostname setSelectable:YES];
  [[hostname cell] setWraps:YES];
  editHostname = Button(pane, NSMakeRect(486, 253, 64, 23), @"Edit…", self, @selector(editHostname:));
  [editHostname setToolTip:@"Edit the local hostname"];
  Divider(pane, 244);

  NSScrollView *services = ListFrame(pane, NSMakeRect(16, 50, 168, 184), NO);
  serviceList = [[[SharingServiceList alloc] initWithFrame:[[services contentView] bounds]] autorelease];
  [serviceList setOwner:self];
  NSTableColumn *enabledColumn = Column(@"on", @"On", 28);
  NSButtonCell *checkbox = [[[NSButtonCell alloc] initTextCell:@""] autorelease];
  [checkbox setButtonType:NSSwitchButton];
  [checkbox setImagePosition:NSImageOnly];
  [enabledColumn setDataCell:checkbox];
  [serviceList addTableColumn:enabledColumn];
  NSTableColumn *serviceColumn = Column(@"service", @"Service", 136);
  [[serviceColumn headerCell] setAlignment:NSLeftTextAlignment];
  [serviceList addTableColumn:serviceColumn];
  [serviceList setAllowsEmptySelection:NO];
  [serviceList setAllowsColumnReordering:NO];
  [serviceList setAllowsColumnResizing:NO];
  [serviceList setRowHeight:19];
  [serviceList setDataSource:self];
  [serviceList setDelegate:self];
  [services setDocumentView:serviceList];
  [serviceList sizeLastColumnToFit];
  [serviceList selectRowIndexes:[NSIndexSet indexSetWithIndex:ScreenSharing] byExtendingSelection:NO];

  NSBundle *bundle = [NSBundle bundleForClass:[self class]];
  statusOn = [[NSImage alloc] initWithContentsOfFile:[bundle pathForResource:@"SharingOn" ofType:@"tiff"]];
  statusOff = [[NSImage alloc] initWithContentsOfFile:[bundle pathForResource:@"SharingOff" ofType:@"tiff"]];
  indicator = [[[NSImageView alloc] initWithFrame:NSMakeRect(DetailX, 218, 12, 12)] autorelease];
  [indicator setImageScaling:NSImageScaleNone];
  [pane addSubview:indicator];
  status = Label(pane, NSMakeRect(DetailX + 18, 214, DetailWidth - 110, 20), @"", YES);
  [status setFont:[NSFont boldSystemFontOfSize:13]];
  options = Button(pane, NSMakeRect(462, 212, 88, 24), @"Options…", self, @selector(setSMBPassword:));
  summary = Label(pane, NSMakeRect(DetailX, 173, DetailWidth, 36), @"", NO);
  [summary setFont:[NSFont systemFontOfSize:11]];
  [[summary cell] setWraps:YES];
  connection = Label(pane, NSMakeRect(DetailX, 152, DetailWidth, 18), @"", NO);
  [connection setSelectable:YES];
  [[connection cell] setLineBreakMode:NSLineBreakByTruncatingTail];

  folderDetails = [[[NSView alloc] initWithFrame:NSMakeRect(DetailX, 49, DetailWidth, 101)] autorelease];
  [pane addSubview:folderDetails];
  [Label(folderDetails, NSMakeRect(0, 83, 160, 17), @"Shared Folders:", NO) setFont:[NSFont systemFontOfSize:11]];
  [Label(folderDetails, NSMakeRect(174, 83, 176, 17), @"Users:", NO) setFont:[NSFont systemFontOfSize:11]];
  NSScrollView *folders = ListFrame(folderDetails, NSMakeRect(0, 25, 160, 57), YES);
  folderList = [[[NSTableView alloc] initWithFrame:[[folders contentView] bounds]] autorelease];
  [folderList addTableColumn:Column(@"folder", @"", 156)];
  [folderList setHeaderView:nil];
  [folderList setRowHeight:19];
  [folderList setDataSource:self];
  [folderList setDelegate:self];
  [folders setDocumentView:folderList];
  [folderList sizeLastColumnToFit];
  add = Button(folderDetails, NSMakeRect(0, 1, 26, 22), @"+", self, @selector(addFolder:));
  [add setToolTip:@"Add a shared folder"];
  remove = Button(folderDetails, NSMakeRect(26, 1, 26, 22), @"−", self, @selector(removeFolder:));
  [remove setToolTip:@"Remove the selected share"];

  NSScrollView *users = ListFrame(folderDetails, NSMakeRect(174, 25, 176, 57), NO);
  NSView *userRow = [[[NSView alloc] initWithFrame:[[users contentView] bounds]] autorelease];
  [users setDocumentView:userRow];
  account = Label(userRow, NSMakeRect(3, 31, 64, 18), @"", NO);
  [[account cell] setLineBreakMode:NSLineBreakByTruncatingTail];
  access = Button(userRow, NSMakeRect(68, 29, 102, 22), @"Read & Write", self, @selector(changeAccess:));
  [access setButtonType:NSSwitchButton];
  [access setFont:[NSFont systemFontOfSize:11]];
  [access setToolTip:@"Allow changes to files in this folder"];

  Divider(pane, 42);
  message = Label(pane, NSMakeRect(16, 5, PaneWidth - 32, 34), @"", NO);
  [[message cell] setWraps:YES];
  [message setSelectable:YES];
  [self render];
  return pane;
}

- (NSDictionary *)serviceAtRow:(NSInteger)row
{
  NSArray *services = [snapshot objectForKey:@"services"];
  return row >= 0 && row < (NSInteger)[services count] ? [services objectAtIndex:row] : nil;
}

- (NSArray *)folders { return [[self serviceAtRow:FileSharing] objectForKey:@"shares"]; }

- (NSDictionary *)selectedFolder
{
  NSArray *folders = [self folders];
  NSInteger row = [folderList selectedRow];
  return row >= 0 && row < (NSInteger)[folders count] ? [folders objectAtIndex:row] : nil;
}

- (NSInteger)numberOfRowsInTableView:(NSTableView *)table
{
  return table == serviceList ? ServiceCount : [[self folders] count];
}

- (id)tableView:(NSTableView *)table objectValueForTableColumn:(NSTableColumn *)column row:(NSInteger)row
{
  if (table != serviceList) return [[[self folders] objectAtIndex:row] objectForKey:@"name"];
  if ([[column identifier] isEqualToString:@"on"])
    return @([[[self serviceAtRow:row] objectForKey:@"state"] isEqual:@"on"]);
  return Services[row].title;
}

- (void)tableView:(NSTableView *)table willDisplayCell:(id)cell forTableColumn:(NSTableColumn *)column row:(NSInteger)row
{
  if (table == serviceList && [[column identifier] isEqualToString:@"on"])
    [cell setEnabled:!updating && [[[self serviceAtRow:row] objectForKey:@"canChange"] boolValue]];
}

- (void)tableViewSelectionDidChange:(NSNotification *)notification
{
  if (!rendering) [self render];
}

- (void)renderFolder
{
  NSDictionary *folder = [self selectedFolder];
  BOOL editable = !updating && [[[self serviceAtRow:FileSharing] objectForKey:@"canChange"] boolValue];
  [account setStringValue:folder ? [snapshot objectForKey:@"user"] : @""];
  [account setToolTip:folder ? [snapshot objectForKey:@"user"] : nil];
  [access setHidden:folder == nil];
  [access setEnabled:editable && folder != nil];
  [access setState:[[folder objectForKey:@"writable"] boolValue] ? NSOnState : NSOffState];
  [add setEnabled:editable];
  [remove setEnabled:editable && folder != nil];
}

- (void)render
{
  if (!pane || rendering) return;
  rendering = YES;
  NSInteger row = MAX(0, [serviceList selectedRow]);
  NSDictionary *service = [self serviceAtRow:row];
  NSString *state = [service objectForKey:@"state"];
  BOOL on = [state isEqual:@"on"];
  NSDictionary *stateLabels = @{@"on": @"On", @"off": @"Off", @"starting": @"Starting…",
                                @"stopping": @"Stopping…", @"unavailable": @"Unavailable"};
  NSString *label = updating && operationService == row ? @"Updating…" :
    (state ? [stateLabels objectForKey:state] : @"Reading…");
  [status setStringValue:[NSString stringWithFormat:@"%@: %@", Services[row].title, label]];
  [indicator setImage:on ? statusOn : statusOff];
  BOOL changeNames = !updating && [[snapshot objectForKey:@"canChangeNames"] boolValue];
  NSString *name = [snapshot objectForKey:@"computerName"] ?: @"";
  if (!updating && ![computer currentEditor] && ![[computer stringValue] isEqualToString:name])
    [computer setStringValue:name];
  if ([computer isEditable] != changeNames) [computer setEditable:changeNames];
  [editHostname setEnabled:changeNames];
  NSString *localName = [snapshot objectForKey:@"host"];
  NSString *localNameText = [localName length] ?
    [NSString stringWithFormat:@"This computer’s hostname on the local network is %@", localName] : @"";
  if (![[hostname stringValue] isEqualToString:localNameText]) {
    [hostname setStringValue:localNameText];
    [hostname setToolTip:localName];
  }
  NSString *address = [snapshot objectForKey:@"address"];
  NSString *user = [snapshot objectForKey:@"user"];
  NSString *host = [address containsString:@":"] ? [NSString stringWithFormat:@"[%@]", address] : address;
  [options setHidden:row != FileSharing];
  [options setEnabled:!updating && [[service objectForKey:@"canChange"] boolValue]];
  [folderDetails setHidden:row != FileSharing];

  NSString *description = @"", *endpoint = @"";
  switch (row) {
    case ScreenSharing:
      description = on ? [NSString stringWithFormat:@"Use TigerVNC or another RSA-AES viewer with the session password and the name %@.", user] :
        @"Share your unlocked desktop. You’ll set a VNC password when you turn sharing on.";
      if (on && [host length]) endpoint = [NSString stringWithFormat:@"vnc://%@:5900", host];
      break;
    case FileSharing: {
      description = [[service objectForKey:@"shares"] count] ?
        @"Connect over SMB using your login name and the password set in Options." :
        @"Add a folder with + and set an SMB password in Options.";
      NSDictionary *folder = [self selectedFolder];
      NSString *share = [[folder objectForKey:@"name"]
        stringByAddingPercentEncodingWithAllowedCharacters:[NSCharacterSet URLPathAllowedCharacterSet]];
      if (on && [host length] && [share length]) {
        endpoint = [NSString stringWithFormat:@"smb://%@/%@", host, share];
      }
      break;
    }
    case RemoteLogin:
      description = on ? @"Connect from a terminal using an authorized SSH key for your account." :
        @"Allow remote shell access with an authorized SSH key.";
      if (on && [address length]) endpoint = [NSString stringWithFormat:@"ssh %@@%@", user, address];
      break;
  }
  [summary setStringValue:description];
  if (![[connection stringValue] isEqualToString:endpoint]) [connection setStringValue:endpoint];
  [connection setToolTip:[endpoint length] ? endpoint : nil];
  NSString *notice = (errorService == row || errorService < 0) && [requestError length] ?
    requestError : [service objectForKey:@"error"];
  if (![notice length] && on && ![address length])
    notice = @"No network address is available.";
  if (![notice length] && [[service objectForKey:@"external"] boolValue])
    notice = row == RemoteLogin ? @"The system OpenSSH service is also running." : @"The system Samba service is also running.";
  [message setStringValue:notice ?: @""];
  [message setToolTip:notice];
  [self renderFolder];
  [serviceList setNeedsDisplay:YES];
  rendering = NO;
}

- (void)afterComputerNameEditing:(void (^)(void))action
{
  // Buttons can send their actions while the text field still has focus.
  if ([computer currentEditor] && ![paneWindow makeFirstResponder:nil]) return;
  if (!updating) action();
  else if (operationService == ComputerNameOperation && !actionAfterNameSave)
    actionAfterNameSave = Block_copy(action);
}

- (void)performRequest:(NSString *)action values:(NSDictionary *)values
{
  BOOL statusOnly = [action isEqualToString:@"status"];
  if (updating || (statusOnly && reading)) return;
  if (statusOnly) reading = YES;
  else {
    updating = YES;
    reading = NO;
    if ([action isEqual:@"set-computer-name"]) operationService = ComputerNameOperation;
    else if ([action isEqual:@"set-hostname"]) operationService = HostnameOperation;
    else operationService = [serviceList selectedRow];
    [self render];
  }
  NSDictionary *work = @{@"action": action, @"data": values ?: @{}, @"id": @(++requestID)};
  [NSThread detachNewThreadSelector:@selector(runRequest:) toTarget:self withObject:work];
}

- (void)runRequest:(NSDictionary *)work
{
  NSAutoreleasePool *pool = [NSAutoreleasePool new];
  NSString *resultError = @"Couldn’t read Sharing settings.";
  NSDictionary *result = nil;
  @try {
    NSTask *task = [[[NSTask alloc] init] autorelease];
    NSPipe *input = [NSPipe pipe], *output = [NSPipe pipe];
    NSString *helper = [[NSBundle bundleForClass:[self class]] pathForResource:@"sharing" ofType:@"py"];
    [task setLaunchPath:@"/usr/bin/python3"];
    [task setArguments:@[@"-I", helper, [work objectForKey:@"action"]]];
    [task setStandardInput:input];
    [task setStandardOutput:output];
    [task setStandardError:[NSFileHandle fileHandleWithNullDevice]];
    [task launch];
    [[input fileHandleForWriting] writeData:[NSJSONSerialization dataWithJSONObject:[work objectForKey:@"data"]
                                                                          options:0 error:NULL]];
    [[input fileHandleForWriting] closeFile];
    NSData *data = [[output fileHandleForReading] readDataToEndOfFile];
    [task waitUntilExit];
    if ([task terminationStatus] == 0) {
      id value = [NSJSONSerialization JSONObjectWithData:data options:0 error:NULL];
      if ([value isKindOfClass:[NSDictionary class]]) {
        result = value;
        resultError = [result objectForKey:@"error"] ?: @"";
      }
    }
  } @catch (NSException *exception) {
    NSLog(@"Sharing helper failed: %@", [exception name]);
  }
  NSDictionary *reply = @{@"id": [work objectForKey:@"id"], @"result": result ?: @{}, @"error": resultError};
  [self performSelectorOnMainThread:@selector(finishRequest:) withObject:reply waitUntilDone:NO];
  [pool drain];
}

- (void)finishRequest:(NSDictionary *)reply
{
  if ([[reply objectForKey:@"id"] unsignedIntegerValue] != requestID) return;
  NSString *error = [reply objectForKey:@"error"];
  NSDictionary *result = [reply objectForKey:@"result"];
  BOOL hadStatusError = errorService == StatusError && [requestError length];
  if (!updating && !hadStatusError && ![error length] && [result isEqual:snapshot]) {
    reading = NO;
    return;
  }
  BOOL nameChanged = updating && (operationService == ComputerNameOperation || operationService == HostnameOperation);
  if (updating || hadStatusError || ([error length] && ![requestError length])) {
    [requestError release];
    requestError = [error copy];
    errorService = updating ? operationService : StatusError;
  }
  if ([result count]) {
    NSString *name = [[[self selectedFolder] objectForKey:@"name"] retain];
    NSArray *oldFolders = [[self folders] retain];
    [snapshot release];
    snapshot = [result retain];
    NSArray *folders = [self folders];
    if (![oldFolders isEqual:folders]) {
      rendering = YES;
      [folderList reloadData];
      NSInteger selected = -1;
      for (NSInteger i = 0; i < (NSInteger)[folders count]; i++) {
        if ([[[folders objectAtIndex:i] objectForKey:@"name"] isEqual:name]) selected = i;
      }
      if (selected < 0 && [folders count]) selected = 0;
      if (selected >= 0) [folderList selectRowIndexes:[NSIndexSet indexSetWithIndex:selected] byExtendingSelection:NO];
      rendering = NO;
    }
    [oldFolders release];
    [name release];
  }
  if (nameChanged) [self showSavedComputerName];
  updating = reading = NO;
  [self render];
  void (^action)(void) = actionAfterNameSave;
  actionAfterNameSave = NULL;
  if (action) {
    if (![error length] && [paneWindow isKeyWindow]) {
      [paneWindow displayIfNeeded];
      action();
    }
    Block_release(action);
  }
}

- (void)refresh:(NSTimer *)sender { [self performRequest:@"status" values:nil]; }

- (void)windowBecameKey:(NSNotification *)notification
{
  if (timer) return;
  [self refresh:nil];
  timer = [NSTimer scheduledTimerWithTimeInterval:6 target:self selector:@selector(refresh:) userInfo:nil repeats:YES];
}

- (void)windowWillClose:(NSNotification *)notification
{
  Block_release(actionAfterNameSave);
  actionAfterNameSave = NULL;
  if ([computer currentEditor]) [paneWindow makeFirstResponder:nil];
  [timer invalidate];
  timer = nil;
}

- (void)setPaneWindow:(NSWindow *)window
{
  if (window == paneWindow) return;
  if (paneWindow) [[NSNotificationCenter defaultCenter] removeObserver:self name:nil object:paneWindow];
  [self windowWillClose:nil];
  paneWindow = window;
  if (window) {
    NSNotificationCenter *notifications = [NSNotificationCenter defaultCenter];
    [notifications addObserver:self selector:@selector(windowBecameKey:) name:NSWindowDidBecomeKeyNotification object:window];
    [notifications addObserver:self selector:@selector(windowWillClose:) name:NSWindowWillCloseNotification object:window];
    [self windowBecameKey:nil];
  }
}

- (NSString *)askForValue:(NSString *)title instruction:(NSString *)instruction
                   initial:(NSString *)initial kind:(SharingInputKind)kind
{
  BOOL secure = kind != NameInput;
  CGFloat feedbackHeight = secure ? 38 : 0;
  SharingInputPanel *panel = [[[SharingInputPanel alloc] initWithContentRect:NSMakeRect(0, 0, 352, 136 + feedbackHeight)
    styleMask:NSTitledWindowMask backing:NSBackingStoreBuffered defer:NO] autorelease];
  [panel setReleasedWhenClosed:NO];
  [panel setTitle:title];
  NSView *content = [panel contentView];
  NSTextField *prompt = Label(content, NSMakeRect(16, 87 + feedbackHeight, 320, 33), instruction, NO);
  [[prompt cell] setWraps:YES];
  Class fieldClass = secure ? [NSSecureTextField class] : [NSTextField class];
  NSTextField *field = [[[fieldClass alloc] initWithFrame:NSMakeRect(16, 57 + feedbackHeight, 320, 24)] autorelease];
  [field setStringValue:initial ?: @""];
  [field setTarget:panel];
  [field setAction:@selector(accept:)];
  [content addSubview:field];
  NSTextField *feedback = secure ? Label(content, NSMakeRect(16, 44, 320, 38), @"", NO) : nil;
  [[feedback cell] setWraps:YES];
  [panel setInput:field feedback:feedback kind:kind];
  NSButton *cancel = Button(content, NSMakeRect(158, 14, 84, 26), @"Cancel", panel, @selector(cancelOperation:));
  [cancel setKeyEquivalent:@"\e"];
  NSString *confirm = kind == VNCPasswordInput ? @"Start" : @"OK";
  NSButton *ok = Button(content, NSMakeRect(252, 14, 84, 26), confirm, panel, @selector(accept:));
  [ok setKeyEquivalent:@"\r"];
  [panel setDefaultButtonCell:[ok cell]];
  [panel setInitialFirstResponder:field];
  [panel center];
  [panel setLevel:NSModalPanelWindowLevel];
  NSWindow *parent = paneWindow;
  [parent addChildWindow:panel ordered:NSWindowAbove];
  NSInteger result = [NSApp runModalForWindow:panel];
  [panel makeFirstResponder:nil];
  [parent removeChildWindow:panel];
  [panel orderOut:nil];
  [parent makeKeyWindow];
  return result == NSOKButton ? [[[field stringValue] copy] autorelease] : nil;
}

- (void)showSavedComputerName
{
  rendering = YES;
  if ([computer currentEditor]) {
    [computer abortEditing];
    [paneWindow makeFirstResponder:nil];
  }
  [computer setStringValue:[snapshot objectForKey:@"computerName"] ?: @""];
  rendering = NO;
}

- (BOOL)control:(NSControl *)control textView:(NSTextView *)editor doCommandBySelector:(SEL)selector
{
  if (control != computer || !sel_isEqual(selector, @selector(cancelOperation:))) return NO;
  [self showSavedComputerName];
  return YES;
}

- (void)controlTextDidEndEditing:(NSNotification *)notification
{
  if ([notification object] != computer || rendering || updating) return;
  if ([[[notification userInfo] objectForKey:@"NSTextMovement"] integerValue] == NSCancelTextMovement) {
    [self showSavedComputerName];
    return;
  }
  NSString *name = [computer stringValue];
  NSString *savedName = [snapshot objectForKey:@"computerName"] ?: @"";
  if (![name isEqualToString:savedName]) [self performRequest:@"set-computer-name" values:@{@"name": name}];
}

- (void)editHostname:(id)sender
{
  [self afterComputerNameEditing:^{
    NSString *savedName = [snapshot objectForKey:@"host"];
    NSString *name = [self askForValue:@"Local Hostname"
      instruction:@"Enter the system hostname using letters, numbers, hyphens or dots."
      initial:savedName kind:NameInput];
    if (name && ![name isEqualToString:savedName]) [self performRequest:@"set-hostname" values:@{@"name": name}];
  }];
}

- (void)toggleServiceAtRow:(NSInteger)row
{
  NSDictionary *service = [self serviceAtRow:row];
  if (![[service objectForKey:@"canChange"] boolValue]) return;
  NSString *state = [service objectForKey:@"state"];
  if (![state isEqual:@"on"] && ![state isEqual:@"off"]) return;
  BOOL on = [state isEqual:@"on"];
  [self afterComputerNameEditing:^{
    if (row == ScreenSharing && !on) {
      NSString *password = [self askForValue:@"Screen Sharing"
        instruction:@"Set a VNC password for this session. Use 8–64 characters without spaces."
        initial:nil kind:VNCPasswordInput];
      if (password) [self performRequest:@"screen-on" values:@{@"password": password}];
    } else {
      [self performRequest:[Services[row].action stringByAppendingString:on ? @"-off" : @"-on"] values:nil];
    }
  }];
}

- (void)setSMBPassword:(id)sender
{
  [self afterComputerNameEditing:^{
    NSString *password = [self askForValue:@"File Sharing"
      instruction:@"Set the SMB password for your account (8–128 characters)." initial:nil kind:SMBPasswordInput];
    if (password) [self performRequest:@"smb-password" values:@{@"password": password}];
  }];
}

- (void)addFolder:(id)sender
{
  [self afterComputerNameEditing:^{ [self chooseFolderToShare]; }];
}

- (void)chooseFolderToShare
{
  NSOpenPanel *panel = [NSOpenPanel openPanel];
  [panel setTitle:@"Choose a Folder to Share"];
  [panel setPrompt:@"Add"];
  [panel setCanChooseDirectories:YES];
  [panel setCanChooseFiles:NO];
  [panel setAllowsMultipleSelection:NO];
  NSInteger level = [panel level];
  NSWindow *parent = paneWindow;
  [panel setLevel:NSModalPanelWindowLevel];
  [parent addChildWindow:panel ordered:NSWindowAbove];
  NSInteger result = [panel runModal];
  [parent removeChildWindow:panel];
  [panel setLevel:level];
  if (result == NSOKButton && [[panel filenames] count])
    [self performRequest:@"add-folder" values:@{@"path": [[panel filenames] firstObject]}];
}

- (void)removeFolder:(id)sender
{
  NSString *name = [[self selectedFolder] objectForKey:@"name"];
  if (name) [self afterComputerNameEditing:^{
    [self performRequest:@"remove-folder" values:@{@"name": name}];
  }];
}

- (void)changeAccess:(id)sender
{
  NSString *name = [[self selectedFolder] objectForKey:@"name"];
  NSNumber *writable = [NSNumber numberWithBool:[access state] == NSOnState];
  if (name) [self afterComputerNameEditing:^{
    [self performRequest:@"folder-access" values:@{@"name": name, @"writable": writable}];
  }];
}

- (void)dealloc
{
  [self setPaneWindow:nil];
  [snapshot release];
  [requestError release];
  [statusOn release];
  [statusOff release];
  [pane release];
  [super dealloc];
}
@end
