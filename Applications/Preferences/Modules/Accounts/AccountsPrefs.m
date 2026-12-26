#import "PrefsControls.h"
#import <AppKit/AppKit.h>
#import "Preferences.h"
#include <pwd.h>
#include <grp.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

static NSString *const Helper = @"/usr/NextSpace/libexec/nextspace-accounts";
static NSString *const LoginItemsFile = @"~/Library/Preferences/.NextSpace/LoginItems.plist";
static NSString *const LoginItemDragType = @"org.nextspace.preferences.login-item";

static NSDictionary *Request(NSDictionary *request, BOOL administrator)
{
  NSTask *task = [[[NSTask alloc] init] autorelease];
  NSPipe *input = [NSPipe pipe], *output = [NSPipe pipe];
  [task setLaunchPath:administrator ? @"/usr/bin/pkexec" : Helper];
  if (administrator) [task setArguments:@[Helper]];
  [task setStandardInput:input]; [task setStandardOutput:output];
  [task setStandardError:[NSFileHandle fileHandleWithNullDevice]];
  @try {
    NSData *data = [NSJSONSerialization dataWithJSONObject:request options:0 error:NULL];
    if (!data) return @{@"error": @"Invalid account settings."};
    [task launch];
    [[input fileHandleForWriting] writeData:data];
    [[input fileHandleForWriting] closeFile];
    data = [[output fileHandleForReading] readDataToEndOfFile];
    [task waitUntilExit];
    id result = [NSJSONSerialization JSONObjectWithData:data options:0 error:NULL];
    if ([result isKindOfClass:[NSDictionary class]]) return result;
  } @catch (NSException *exception) {
    return @{@"error": @"The Accounts service is unavailable."};
  }
  return @{@"error": @"The change was cancelled or could not be completed."};
}

static NSTextField *FormLabel(NSView *view, NSRect control, CGFloat width, NSString *title)
{
  return PrefsLabel(view, NSMakeRect(NSMinX(control) - width - 8, NSMinY(control), width, NSHeight(control)),
                    title, NSRightTextAlignment);
}

static NSTextField *Input(NSView *view, NSRect rect, BOOL secure)
{
  Class cls = secure ? [NSSecureTextField class] : [NSTextField class];
  NSTextField *field = [[[cls alloc] initWithFrame:rect] autorelease];
  [view addSubview:field];
  return field;
}

static NSPopUpButton *Popup(NSView *view, NSRect rect, NSArray *titles, id owner, SEL action)
{
  NSPopUpButton *popup = [[[NSPopUpButton alloc] initWithFrame:rect pullsDown:NO] autorelease];
  [popup addItemsWithTitles:titles]; [popup setTarget:owner]; [popup setAction:action];
  [view addSubview:popup];
  return popup;
}

// Leave selection, cell editing and scrolling to NSTableView.
@interface AccountsDetailTable : NSTableView
@end
@implementation AccountsDetailTable
- (void)drawBackgroundInClipRect:(NSRect)rect
{
  [super drawBackgroundInClipRect:rect];
  CGFloat height = [self rowHeight];
  if (height <= 0) return;
  NSColor *stripe = [[self backgroundColor] blendedColorWithFraction:0.08
      ofColor:[NSColor colorWithCalibratedRed:0.25 green:0.43 blue:0.65 alpha:1]];
  [stripe setFill];
  CGFloat y = floor(NSMinY(rect) / (2 * height)) * 2 * height + height;
  for (; y < NSMaxY(rect); y += 2 * height)
    NSRectFill(NSIntersectionRect(rect, NSMakeRect(NSMinX(rect), y, NSWidth(rect), height)));
}
@end

static NSBox *Surface(NSRect rect, NSColor *fill, NSColor *border)
{
  NSBox *box = [[[NSBox alloc] initWithFrame:rect] autorelease];
  [box setBoxType:NSBoxCustom]; [box setTitlePosition:NSNoTitle];
  [box setBorderType:border ? NSLineBorder : NSNoBorder]; [box setBorderWidth:border ? 1 : 0];
  [box setFillColor:fill]; [box setContentViewMargins:NSZeroSize];
  if (border) [box setBorderColor:border];
  return box;
}

static NSTableView *Table(NSView *view, NSRect rect, id owner, BOOL header)
{
  NSScrollView *scroll = [[[NSScrollView alloc] initWithFrame:rect] autorelease];
  [scroll setBorderType:NSBezelBorder]; [scroll setHasVerticalScroller:YES]; [scroll setAutohidesScrollers:YES];
  Class tableClass = header ? [AccountsDetailTable class] : [NSTableView class];
  NSTableView *table = [[[tableClass alloc] initWithFrame:[[scroll contentView] bounds]] autorelease];
  [table setDataSource:owner]; [table setDelegate:owner]; [table setAllowsEmptySelection:YES];
  [table setAllowsColumnReordering:NO]; [table setAllowsColumnResizing:NO];
  [table setBackgroundColor:[NSColor textBackgroundColor]];
  [scroll setBackgroundColor:[NSColor textBackgroundColor]];
  [table setColumnAutoresizingStyle:NSTableViewLastColumnOnlyAutoresizingStyle];
  [table setRowHeight:header ? 19 : 32];
  if (!header) [table setHeaderView:nil];
  [scroll setDocumentView:table]; [view addSubview:scroll];
  return table;
}

static NSTableColumn *Column(NSTableView *table, NSString *name, NSString *title, CGFloat width, BOOL check)
{
  NSTableColumn *column = [[[NSTableColumn alloc] initWithIdentifier:name] autorelease];
  [[column headerCell] setStringValue:title]; [column setWidth:width]; [column setEditable:check];
  if (check) {
    NSButtonCell *cell = [[[NSButtonCell alloc] initTextCell:@""] autorelease];
    [cell setButtonType:NSSwitchButton]; [cell setImagePosition:NSImageOnly];
    [column setDataCell:cell];
  }
  [table addTableColumn:column];
  return column;
}

// A compact source list needs a high-resolution fallback even when a user has
// never selected a photo. Draw these simple glyphs at the current backing scale.
@interface AccountsIcons : NSObject
+ (NSImage *)image:(SEL)selector size:(NSSize)size;
+ (BOOL)drawPerson:(NSCustomImageRep *)rep;
+ (BOOL)drawGuest:(NSCustomImageRep *)rep;
+ (BOOL)drawLogin:(NSCustomImageRep *)rep;
+ (BOOL)drawSelectedLogin:(NSCustomImageRep *)rep;
+ (BOOL)drawKey:(NSCustomImageRep *)rep;
@end
@implementation AccountsIcons
+ (NSImage *)image:(SEL)selector size:(NSSize)size
{
  NSCustomImageRep *rep = [[[NSCustomImageRep alloc] initWithDrawSelector:selector delegate:self] autorelease];
  [rep setSize:size]; NSImage *image = [[[NSImage alloc] initWithSize:size] autorelease];
  [image setCacheMode:NSImageCacheNever]; [image addRepresentation:rep]; return image;
}
+ (BOOL)drawAvatar:(BOOL)guest
{
  if (guest) {
    [[NSColor colorWithCalibratedWhite:0.59 alpha:1] setFill];
    [[NSBezierPath bezierPathWithOvalInRect:NSMakeRect(21,33,22,24)] fill];
    NSBezierPath *body = [NSBezierPath bezierPath];
    [body moveToPoint:NSMakePoint(8,9)];
    [body curveToPoint:NSMakePoint(32,32) controlPoint1:NSMakePoint(8,24) controlPoint2:NSMakePoint(18,32)];
    [body curveToPoint:NSMakePoint(56,9) controlPoint1:NSMakePoint(46,32) controlPoint2:NSMakePoint(56,24)];
    [body closePath]; [body fill];
    return YES;
  }
  NSBezierPath *tile = [NSBezierPath bezierPathWithRoundedRect:NSMakeRect(1,1,62,62) xRadius:8 yRadius:8];
  NSColor *top = [NSColor colorWithCalibratedRed:0.82 green:0.88 blue:0.92 alpha:1];
  NSColor *bottom = [NSColor colorWithCalibratedRed:0.48 green:0.62 blue:0.74 alpha:1];
  NSGradient *gradient = [[[NSGradient alloc] initWithStartingColor:bottom endingColor:top] autorelease];
  [gradient drawInBezierPath:tile angle:90];
  [[NSColor colorWithCalibratedWhite:1 alpha:0.92] setFill];
  [[NSBezierPath bezierPathWithOvalInRect:NSMakeRect(21,34,22,23)] fill];
  NSBezierPath *body = [NSBezierPath bezierPath];
  [body moveToPoint:NSMakePoint(10,9)]; [body curveToPoint:NSMakePoint(32,31) controlPoint1:NSMakePoint(10,23) controlPoint2:NSMakePoint(18,31)];
  [body curveToPoint:NSMakePoint(54,9) controlPoint1:NSMakePoint(46,31) controlPoint2:NSMakePoint(54,23)];
  [body closePath]; [body fill];
  [[NSColor colorWithCalibratedWhite:0.3 alpha:0.35] setStroke]; [tile stroke]; return YES;
}
+ (BOOL)drawPerson:(NSCustomImageRep *)rep { return [self drawAvatar:NO]; }
+ (BOOL)drawGuest:(NSCustomImageRep *)rep { return [self drawAvatar:YES]; }
+ (BOOL)drawHome:(BOOL)selected
{
  NSColor *color = selected ? [NSColor whiteColor] : [NSColor textColor];
  [color setStroke];
  NSBezierPath *home = [NSBezierPath bezierPath];
  [home moveToPoint:NSMakePoint(2,11)]; [home lineToPoint:NSMakePoint(11,20)];
  [home lineToPoint:NSMakePoint(20,11)];
  [home moveToPoint:NSMakePoint(5,13)]; [home lineToPoint:NSMakePoint(5,3)];
  [home lineToPoint:NSMakePoint(17,3)]; [home lineToPoint:NSMakePoint(17,13)];
  [home moveToPoint:NSMakePoint(9,3)]; [home lineToPoint:NSMakePoint(9,9)];
  [home lineToPoint:NSMakePoint(13,9)]; [home lineToPoint:NSMakePoint(13,3)];
  [home setLineWidth:1.6]; [home setLineJoinStyle:NSRoundLineJoinStyle]; [home stroke];
  return YES;
}
+ (BOOL)drawLogin:(NSCustomImageRep *)rep { return [self drawHome:NO]; }
+ (BOOL)drawSelectedLogin:(NSCustomImageRep *)rep { return [self drawHome:YES]; }
+ (BOOL)drawKey:(NSCustomImageRep *)rep
{
  [[NSColor controlTextColor] setStroke];
  NSBezierPath *ring = [NSBezierPath bezierPathWithOvalInRect:NSMakeRect(5.5,11,7,7)];
  [ring setLineWidth:2]; [ring stroke];
  NSBezierPath *stem = [NSBezierPath bezierPath];
  [stem moveToPoint:NSMakePoint(9,11)]; [stem lineToPoint:NSMakePoint(9,3)];
  [stem lineToPoint:NSMakePoint(12,3)]; [stem moveToPoint:NSMakePoint(9,6)];
  [stem lineToPoint:NSMakePoint(12,6)]; [stem setLineWidth:2]; [stem stroke];
  return YES;
}
@end

static NSImage *AccountImage(NSDictionary *row)
{
  NSString *path = row[@"picture"];
  if (row[@"group"]) path = [[NSBundle mainBundle] pathForResource:@"Users & Login" ofType:@"png" inDirectory:@"PaneIcons"];
  NSImage *image = [path length] ? [[[NSImage alloc] initWithContentsOfFile:path] autorelease] : nil;
  return image ?: [AccountsIcons image:row[@"guest"] ? @selector(drawGuest:) : @selector(drawPerson:) size:NSMakeSize(64,64)];
}

static NSColor *SidebarSelection(void)
{
  return [NSColor colorWithCalibratedRed:0.22 green:0.43 blue:0.65 alpha:1];
}

static NSString *FitTitle(NSString *title, CGFloat width, NSDictionary *attributes)
{
  if ([title sizeWithAttributes:attributes].width <= width) return title;
  NSString *shortened = title;
  while ([shortened length] && [[shortened stringByAppendingString:@"…"] sizeWithAttributes:attributes].width > width) {
    NSRange last = [shortened rangeOfComposedCharacterSequenceAtIndex:[shortened length]-1];
    shortened = [shortened substringToIndex:last.location];
  }
  return [shortened stringByAppendingString:@"…"];
}

@interface AccountsListCell : NSTextFieldCell
@end
@implementation AccountsListCell
- (void)drawWithFrame:(NSRect)rect inView:(NSView *)view
{
  NSDictionary *row = [self objectValue];
  if (![row isKindOfClass:[NSDictionary class]]) return;
  BOOL heading = row[@"heading"] != nil;
  NSInteger index = [(NSTableView *)view rowAtPoint:NSMakePoint(NSMidX(rect),NSMidY(rect))];
  BOOL selected = !heading && index >= 0 && [(NSTableView *)view isRowSelected:index];
  NSColor *background = selected ? SidebarSelection() : [NSColor textBackgroundColor];
  [background setFill]; NSRectFill(rect);
  NSColor *nameColor = selected ? [NSColor whiteColor] : [NSColor textColor];
  NSColor *detailColor = selected ? nameColor : [[NSColor textColor] blendedColorWithFraction:0.40 ofColor:[NSColor textBackgroundColor]];
  NSString *title = row[@"heading"] ?: row[@"fullName"] ?: row[@"name"];
  NSString *detail = row[@"detail"];
  CGFloat x = NSMinX(rect) + (heading ? 9 : 38);
  if (!heading) {
    NSRect icon = NSMakeRect(NSMinX(rect)+8,NSMidY(rect)-12,24,24);
    NSImage *image = row[@"image"] ?: AccountImage(row);
    [image drawInRect:icon fromRect:NSZeroRect operation:NSCompositeSourceOver fraction:1 respectFlipped:YES hints:nil];
  }
  NSFont *font = [NSFont systemFontOfSize:heading ? 11 : 13];
  NSDictionary *attrs = @{NSFontAttributeName:font,NSForegroundColorAttributeName:heading ? detailColor : nameColor};
  CGFloat width = MAX(0,NSMaxX(rect)-x-5), top = NSMidY(rect) - (detail ? 14 : 6);
  [FitTitle(title,width,attrs) drawAtPoint:NSMakePoint(x,top) withAttributes:attrs];
  if (detail) [FitTitle(detail,width,@{NSFontAttributeName:[NSFont systemFontOfSize:11]}) drawAtPoint:NSMakePoint(x,top+15)
      withAttributes:@{NSFontAttributeName:[NSFont systemFontOfSize:11],NSForegroundColorAttributeName:detailColor}];
}
@end

// Shared modal form for account creation and password changes. Secrets stay in secure fields.
@interface AccountsDialog : NSPanel <NSTextFieldDelegate>
{
  NSMutableDictionary *fields, *labels;
  CGFloat normalHeight;
  NSTextField *feedback, *nameLabel;
  NSButton *confirmButton, *suggestButton;
  NSString *suggestedName;
}
- (id)initWithTitle:(NSString *)title rows:(NSArray *)rows confirm:(NSString *)confirm;
- (NSDictionary *)values;
@end
@implementation AccountsDialog
- (id)initWithTitle:(NSString *)title rows:(NSArray *)rows confirm:(NSString *)confirm
{
  BOOL deleting = [rows count] == 1 && [rows[0][0] isEqual:@"mode"];
  NSInteger height = deleting ? 198 : 90 + 34 * [rows count];
  self = [super initWithContentRect:NSMakeRect(0,0,430,height) styleMask:NSTitledWindowMask
                            backing:NSBackingStoreBuffered defer:NO];
  if (!self) return nil;
  [self setTitle:title]; [self setReleasedWhenClosed:NO];
  fields = [NSMutableDictionary new]; labels = [NSMutableDictionary new]; normalHeight = height;
  NSView *view = [self contentView];
  CGFloat y = height - 40;
  NSView *first = nil, *previous = nil;
  for (NSArray *row in rows) {
    NSRect fieldFrame = NSMakeRect(158,y,255,24);
    NSTextField *label = FormLabel(view, fieldFrame, 134, row[1]);
    labels[row[0]] = label;
    if ([row[0] isEqual:@"fullName"]) nameLabel = label;
    NSControl *control;
    if (deleting) {
      NSButtonCell *radio = [[[NSButtonCell alloc] initTextCell:@""] autorelease];
      [radio setButtonType:NSRadioButton];
      NSMatrix *matrix = [[[NSMatrix alloc] initWithFrame:NSMakeRect(158,y-70,255,91) mode:NSRadioModeMatrix
                                                 prototype:radio numberOfRows:3 numberOfColumns:1] autorelease];
      [matrix setCellSize:NSMakeSize(255,28)]; [matrix setIntercellSpacing:NSMakeSize(0,2)];
      for (NSInteger i=0;i<3;i++) [[matrix cellAtRow:i column:0] setTitle:row[2][i]];
      [matrix selectCellAtRow:0 column:0]; [view addSubview:matrix]; control = matrix;
    } else if ([row[2] isKindOfClass:[NSArray class]]) {
      control = Popup(view, fieldFrame, row[2], self, @selector(typeChanged:));
    } else {
      BOOL password = [row[0] isEqual:@"password"];
      NSRect inputFrame = fieldFrame;
      if (password) inputFrame.size.width -= 30;
      control = Input(view, inputFrame, [row[2] isEqual:@"secure"]);
      if (password) {
        suggestButton = PrefsButton(view,NSMakeRect(NSMaxX(inputFrame)+5,y,25,NSHeight(fieldFrame)),@"", self,@selector(suggestPassword:));
        [suggestButton setImage:[AccountsIcons image:@selector(drawKey:) size:NSMakeSize(18,20)]];
        [suggestButton setImagePosition:NSImageOnly]; [suggestButton setToolTip:@"Password Assistant"];
      }
      if ([row count] > 3) [(NSTextField *)control setStringValue:row[3]];
      if ([row[0] isEqual:@"fullName"]) {
        [(NSTextField *)control setDelegate:self];
      }
    }
    [fields setObject:control forKey:row[0]];
    if (!first) first = control;
    if (previous) [previous setNextKeyView:control];
    previous = control;
    y -= 34;
  }
  feedback = PrefsLabel(view, NSMakeRect(16,42,397,36), @"", NSLeftTextAlignment);
  [[feedback cell] setWraps:YES]; [feedback setTextColor:[NSColor redColor]];
  NSButton *cancel = PrefsButton(view, NSMakeRect(160,10,88,28), @"Cancel", self,@selector(cancelOperation:));
  [cancel setKeyEquivalent:@"\033"];
  NSButton *ok = PrefsButton(view, NSMakeRect(256,10,157,28), confirm, self,@selector(accept:));
  confirmButton = ok;
  [ok setKeyEquivalent:@"\r"]; [previous setNextKeyView:ok]; [ok setNextKeyView:cancel]; [cancel setNextKeyView:first];
  [self setInitialFirstResponder:first]; [self center];
  return self;
}
- (void)dealloc { [suggestedName release]; [fields release]; [labels release]; [super dealloc]; }
- (void)cancelOperation:(id)sender { [NSApp stopModalWithCode:NSCancelButton]; }
- (void)typeChanged:(id)sender
{
  BOOL group = [[sender titleOfSelectedItem] isEqual:@"Group"];
  for (NSString *key in @[@"name", @"password", @"verify", @"hint"]) {
    [fields[key] setEnabled:!group]; [fields[key] setHidden:group]; [labels[key] setHidden:group];
  }
  [suggestButton setEnabled:!group]; [suggestButton setHidden:group];
  CGFloat height = group ? 158 : normalHeight;
  CGFloat difference = height - NSHeight([[self contentView] bounds]);
  if (difference != 0) {
    for (NSString *key in @[@"kind",@"fullName"]) {
      NSView *control = fields[key], *label = labels[key];
      [control setFrameOrigin:NSMakePoint(NSMinX([control frame]),NSMinY([control frame])+difference)];
      [label setFrameOrigin:NSMakePoint(NSMinX([label frame]),NSMinY([label frame])+difference)];
    }
    NSRect frame = [self frame]; frame.origin.y -= difference; frame.size.height += difference;
    [self setFrame:frame display:YES];
  }
  [fields[@"fullName"] setNextKeyView:group ? confirmButton : fields[@"name"]];
  [nameLabel setStringValue:group ? @"Group name:" : @"Full Name:"];
  [confirmButton setTitle:group ? @"Create Group" : @"Create Account"];
  if (!group) [self controlTextDidChange:[NSNotification notificationWithName:NSControlTextDidChangeNotification object:fields[@"fullName"]]];
  [feedback setStringValue:@""];
}
- (void)controlTextDidChange:(NSNotification *)note
{
  NSTextField *shortName = fields[@"name"];
  if (!shortName || ![shortName isEnabled]) return;
  NSString *name = [[[note object] stringValue] lowercaseString];
  NSMutableString *suggestion = [NSMutableString string];
  NSCharacterSet *letters = [NSCharacterSet characterSetWithCharactersInString:@"abcdefghijklmnopqrstuvwxyz0123456789_"];
  for (NSUInteger i=0; i<[name length] && [suggestion length]<32; i++) {
    unichar c = [name characterAtIndex:i];
    if ([letters characterIsMember:c]) [suggestion appendFormat:@"%C", c];
  }
  // Do not overwrite a short name already edited by the user.
  NSString *last = [shortName objectValue];
  if (![last length] || [last isEqual:suggestedName]) {
    [shortName setStringValue:suggestion]; ASSIGN(suggestedName,suggestion);
  }
}
- (NSDictionary *)values
{
  NSMutableDictionary *values = [NSMutableDictionary dictionary];
  for (NSString *key in fields) {
    NSControl *control = fields[key];
    if ([control isKindOfClass:[NSPopUpButton class]]) values[key] = [(NSPopUpButton *)control titleOfSelectedItem];
    else if ([control isKindOfClass:[NSMatrix class]]) values[key] = [[(NSMatrix *)control selectedCell] title];
    else values[key] = [control stringValue];
  }
  return values;
}
- (void)suggestPassword:(id)sender
{
  const char *sets[] = {"ABCDEFGHJKLMNPQRSTUVWXYZ", "abcdefghijkmnopqrstuvwxyz", "23456789", "!@#$%&*+-="};
  char password[21] = {0};
  for (unsigned i=0;i<20;i++) {
    const char *set = sets[i < 4 ? i : arc4random_uniform(4)];
    password[i] = set[arc4random_uniform((uint32_t)strlen(set))];
  }
  for (unsigned i=19;i>0;i--) {
    unsigned j = arc4random_uniform(i+1); char c=password[i]; password[i]=password[j]; password[j]=c;
  }
  NSString *suggestion = [NSString stringWithUTF8String:password]; explicit_bzero(password,sizeof(password));
  if (NSRunAlertPanel(@"Password Assistant",@"Suggested password:\n%@",@"Use Password",@"Cancel",nil,suggestion) == NSAlertDefaultReturn) {
    [fields[@"password"] setStringValue:suggestion]; [fields[@"verify"] setStringValue:suggestion];
  }
}
- (void)accept:(id)sender
{
  [self makeFirstResponder:nil];
  NSDictionary *values = [self values];
  NSString *error = nil;
  BOOL group = [values[@"kind"] isEqual:@"Group"];
  if (values[@"fullName"] && ![values[@"fullName"] length]) error = @"Enter a name.";
  else if (values[@"kind"]) {
    NSString *name = group ? values[@"fullName"] : values[@"name"];
    NSRange match = [name rangeOfString:@"^[a-z_][a-z0-9_-]{0,31}$" options:NSRegularExpressionSearch];
    if (match.location == NSNotFound || match.length != [name length]) error = @"Use a lowercase short name without spaces or punctuation.";
    else if ((group && getgrnam([name UTF8String])) || (!group && getpwnam([name UTF8String]))) error = @"This account name is already in use.";
  }
  if (!error && !group && values[@"password"] && ![values[@"password"] length]) error = @"Enter a password.";
  else if (!error && !group && values[@"verify"] && ![values[@"password"] isEqual:values[@"verify"]]) error = @"The passwords don’t match.";
  else if (!error && !group && [values[@"hint"] length] && [values[@"hint"] isEqual:values[@"password"]]) error = @"The hint must be different from the password.";
  if (error) [feedback setStringValue:error];
  else [NSApp stopModalWithCode:NSOKButton];
}
@end

static NSDictionary *Dialog(NSString *title, NSArray *rows, NSString *confirm)
{
  AccountsDialog *panel = [[[AccountsDialog alloc] initWithTitle:title rows:rows confirm:confirm] autorelease];
  NSInteger result = [NSApp runModalForWindow:panel relativeToWindow:[NSApp mainWindow]];
  NSDictionary *values = result == NSOKButton ? [panel values] : nil;
  [panel orderOut:nil];
  return values;
}

@interface AccountsPrefs : NSObject <PrefsModule, NSTableViewDataSource, NSTableViewDelegate, NSTextFieldDelegate, NSTabViewDelegate>
{
  NSView *pane, *passwordPage, *itemsPage, *optionsPage, *groupPage, *guestPage;
  NSWindow *paneWindow;
  NSTabView *tabs;
  NSTabViewItem *itemsTab;
  NSSegmentedControl *tabSelector;
  NSTableView *myAccount, *accounts, *items, *members;
  NSTextField *fullName, *shortName, *groupName, *automaticNote;
  NSBox *sidebar, *loginRow, *detailBox;
  PrefsLockButton *lock;
  NSButton *add, *remove, *loginOptions, *admin, *changePassword, *picture, *removeItem;
  NSPopUpButton *automatic;
  NSMatrix *displayAs;
  NSMutableDictionary *optionButtons;
  NSArray *rows, *users, *groups;
  NSMutableArray *loginItems;
  NSDictionary *snapshot, *currentUser, *editingAccount;
  BOOL unlocked, refreshing, showingOptions;
}
@end

@implementation AccountsPrefs
- (NSString *)buttonCaption { return @"Accounts"; }
- (NSImage *)buttonImage
{
  NSString *path = [[NSBundle mainBundle] pathForResource:@"Users & Login" ofType:@"tiff" inDirectory:@"PaneIcons"];
  return [[[NSImage alloc] initWithContentsOfFile:path] autorelease];
}
- (void)dealloc
{
  [pane release]; [itemsTab release]; [rows release]; [users release]; [groups release];
  [loginItems release]; [snapshot release]; [currentUser release]; [editingAccount release]; [optionButtons release]; [super dealloc];
}
- (NSArray *)searchTargets
{
  return @[@{@"id":@"password", @"title":@"Change Password", @"aliases":@[@"account",@"password hint",@"reset password"]},
           @{@"id":@"items", @"title":@"Login Items", @"aliases":@[@"startup applications",@"autostart"]},
           @{@"id":@"options", @"title":@"Login Options", @"aliases":@[@"automatic login",@"login window",@"fast user switching"]},
           @{@"id":@"users", @"title":@"Add or Remove Accounts", @"aliases":@[@"user",@"administrator",@"group",@"guest"]}];
}
- (NSDictionary *)selected
{
  if ([myAccount selectedRow] >= 0) return currentUser;
  NSInteger index = [accounts selectedRow];
  return index >= 0 && index < (NSInteger)[rows count] ? rows[index] : nil;
}
- (BOOL)isCurrent:(NSDictionary *)row { return row[@"uid"] && [row[@"uid"] unsignedIntValue] == getuid(); }
- (BOOL)report:(NSDictionary *)result
{
  if (!result[@"error"]) return YES;
  NSRunAlertPanel(@"Accounts", @"%@", @"OK", nil, nil, result[@"error"]);
  return NO;
}
- (BOOL)change:(NSString *)action values:(NSDictionary *)values privileged:(BOOL)privileged
{
  NSMutableDictionary *request = [NSMutableDictionary dictionaryWithDictionary:values ?: @{}];
  request[@"action"] = action;
  BOOL ok = [self report:Request(request, privileged)];
  [self refresh];
  return ok;
}
- (NSMutableDictionary *)requestForSelected
{
  NSDictionary *row = [self selected];
  return [NSMutableDictionary dictionaryWithDictionary:@{@"name":row[@"name"] ?: @"", @"uid":row[@"uid"] ?: @0}];
}
- (NSView *)view
{
  if (pane) return pane;
  // Natural pane and sidebar geometry are taken from the 10.6 Accounts nib.
  enum { PaneHeight = 477, SidebarX = 20, SidebarY = 101,
         SidebarWidth = 170, SidebarHeight = 352, DetailX = 198, DetailWidth = 446 };
  NSColor *paper = [NSColor textBackgroundColor];
  NSColor *surface = [[NSColor windowBackgroundColor] blendedColorWithFraction:0.78 ofColor:paper];
  NSColor *card = [[NSColor windowBackgroundColor] blendedColorWithFraction:0.66 ofColor:paper];
  NSColor *edge = [paper blendedColorWithFraction:0.27 ofColor:[NSColor textColor]];
  pane = [Surface(NSMakeRect(0,0,PrefsPaneWidth,PaneHeight),surface,nil) retain];
  sidebar = Surface(NSMakeRect(SidebarX,SidebarY,SidebarWidth,SidebarHeight),paper,edge);
  [pane addSubview:sidebar];
  NSTextField *myHeading = PrefsLabel(pane,NSMakeRect(SidebarX+8,SidebarY+SidebarHeight-24,SidebarWidth-16,20),@"My Account", NSLeftTextAlignment);
  [myHeading setFont:[NSFont systemFontOfSize:11]];
  [myHeading setTextColor:[[NSColor textColor] blendedColorWithFraction:0.40 ofColor:paper]];
  myAccount = Table(pane,NSMakeRect(SidebarX+1,SidebarY+293,SidebarWidth-2,34),self,NO);
  [[myAccount enclosingScrollView] setHasVerticalScroller:NO];
  [myAccount setRowHeight:34];
  accounts = Table(pane,NSMakeRect(SidebarX+1,SidebarY+34,SidebarWidth-2,259),self,NO);
  for (NSTableView *list in @[myAccount,accounts]) {
    [[list enclosingScrollView] setBorderType:NSNoBorder];
    [list setDrawsGrid:NO]; [list setIntercellSpacing:NSZeroSize];
    NSTableColumn *col = Column(list,@"account",@"",SidebarWidth-2,NO);
    AccountsListCell *cell = [[[AccountsListCell alloc] initTextCell:@""] autorelease];
    [cell setBordered:NO]; [cell setBezeled:NO]; [col setDataCell:cell];
    [list sizeLastColumnToFit];
  }
  loginRow = Surface(NSMakeRect(SidebarX+1,SidebarY+1,SidebarWidth-2,32),paper,nil);
  [pane addSubview:loginRow];
  [pane addSubview:Surface(NSMakeRect(SidebarX+1,SidebarY+33,SidebarWidth-2,1),edge,nil)];
  loginOptions = PrefsButton(pane,NSMakeRect(SidebarX+6,SidebarY+3,SidebarWidth-12,28),@"Login Options", self,@selector(showOptions:));
  [loginOptions setBordered:NO]; [loginOptions setAlignment:NSLeftTextAlignment];
  [loginOptions setImage:[AccountsIcons image:@selector(drawLogin:) size:NSMakeSize(22,22)]];
  [loginOptions setImagePosition:NSImageLeft];
  add = PrefsButton(pane,NSMakeRect(SidebarX,73,22,22),@"+", self,@selector(addAccount:));
  remove = PrefsButton(pane,NSMakeRect(SidebarX+22,73,22,22),@"−", self,@selector(removeAccount:));
  [add setToolTip:@"Add an account or group"]; [remove setToolTip:@"Delete the selected account or group"];

  detailBox = Surface(NSMakeRect(DetailX,SidebarY,DetailWidth,SidebarHeight-10),card,edge);
  [detailBox setCornerRadius:3]; [pane addSubview:detailBox];
  NSRect detailInterior = NSMakeRect(DetailX+6,SidebarY+6,DetailWidth-12,SidebarHeight-16);
  tabs = [[[NSTabView alloc] initWithFrame:detailInterior] autorelease];
  [tabs setTabViewType:NSNoTabsNoBorder]; [tabs setDelegate:self];
  [pane addSubview:tabs];
  NSTabViewItem *passwordTab = [[[NSTabViewItem alloc] initWithIdentifier:@"password"] autorelease];
  [passwordTab setLabel:@"Password"];
  passwordPage = [[[NSView alloc] initWithFrame:[tabs contentRect]] autorelease];
  [passwordTab setView:passwordPage]; [tabs addTabViewItem:passwordTab];
  itemsTab = [[NSTabViewItem alloc] initWithIdentifier:@"items"]; [itemsTab setLabel:@"Login Items"];
  itemsPage = [[[NSView alloc] initWithFrame:[tabs contentRect]] autorelease];
  [itemsTab setView:itemsPage]; [tabs addTabViewItem:itemsTab];

  tabSelector = [[[NSSegmentedControl alloc] initWithFrame:NSMakeRect(DetailX+(DetailWidth-190)/2,431,190,24)] autorelease];
  [tabSelector setSegmentCount:2];
  [tabSelector setLabel:@"Password" forSegment:0]; [tabSelector setWidth:87 forSegment:0];
  [tabSelector setLabel:@"Login Items" forSegment:1]; [tabSelector setWidth:103 forSegment:1];
  [tabSelector setSelectedSegment:0];
  [tabSelector setTarget:self]; [tabSelector setAction:@selector(selectAccountTab:)];
  [pane addSubview:tabSelector];

  // The portrait, labels, fields and password button share one form column.
  NSRect nameFrame = NSMakeRect(158,205,228,24);
  NSRect pictureFrame = NSMakeRect(NSMinX(nameFrame),249,62,62);
  picture = PrefsButton(passwordPage,pictureFrame,@"", self,@selector(changePicture:));
  [picture setBordered:NO];
  [picture setImagePosition:NSImageOnly]; [picture setToolTip:@"Choose a picture for this account"];
  [[picture cell] setImageScaling:NSImageScaleProportionallyUpOrDown];
  CGFloat passwordX = NSMaxX(pictureFrame)+12;
  changePassword = PrefsButton(passwordPage,NSMakeRect(passwordX,NSMidY(pictureFrame)-NSHeight(nameFrame)/2,
      NSMaxX(nameFrame)-passwordX,NSHeight(nameFrame)),@"Change Password…", self,@selector(changePassword:));
  NSTextField *nameLabel = FormLabel(passwordPage,nameFrame,112,@"Full Name:");
  fullName = Input(passwordPage,nameFrame,NO); [fullName setDelegate:self];
  NSRect accountNameFrame = NSOffsetRect(nameFrame,0,-32);
  FormLabel(passwordPage,accountNameFrame,112,@"Account name:");
  shortName = PrefsLabel(passwordPage,accountNameFrame,@"", NSLeftTextAlignment); [shortName setSelectable:YES];
  admin = PrefsCheckbox(passwordPage,NSMakeRect(NSMinX([nameLabel frame]),125,
      NSMaxX(nameFrame)-NSMinX([nameLabel frame]),NSHeight(nameFrame)),@"Allow user to administer this computer", self,@selector(changeAdmin:));

  PrefsLabel(itemsPage,NSMakeRect(18,304,398,20),@"These items will open automatically when you log in:", NSLeftTextAlignment);
  items = Table(itemsPage,NSMakeRect(18,98,398,198),self,YES);
  [items registerForDraggedTypes:@[NSFilenamesPboardType,LoginItemDragType]];
  [items setDraggingSourceOperationMask:NSDragOperationMove forLocal:YES];
  Column(items,@"hide",@"Hide",42,YES);
  NSTableColumn *itemColumn = Column(items,@"item",@"Item",228,NO);
  NSBrowserCell *itemCell = [[[NSBrowserCell alloc] initTextCell:@""] autorelease];
  [itemCell setLeaf:YES]; [itemCell setBordered:NO]; [itemCell setBezeled:NO];
  [itemColumn setDataCell:itemCell];
  Column(items,@"kind",@"Kind",125,NO);
  [items sizeLastColumnToFit];
  NSTextField *label = PrefsLabel(itemsPage,NSMakeRect(18,56,398,34),@"To hide a native application when you log in, select the checkbox in the Hide column next to the application.", NSLeftTextAlignment);
  [label setFont:[NSFont systemFontOfSize:11]]; [[label cell] setWraps:YES];
  PrefsButton(itemsPage,NSMakeRect(18,31,22,22),@"+", self,@selector(addLoginItem:));
  removeItem = PrefsButton(itemsPage,NSMakeRect(40,31,22,22),@"−", self,@selector(removeLoginItem:));

  optionsPage = [[[NSView alloc] initWithFrame:detailInterior] autorelease]; [pane addSubview:optionsPage];
  NSRect automaticFrame = NSMakeRect(180,301,216,24);
  FormLabel(optionsPage,automaticFrame,154,@"Automatic login:");
  automatic = Popup(optionsPage,automaticFrame,@[@"Off"],self,@selector(changeAutomatic:));
  NSRect radioFrame = NSMakeRect(NSMinX(automaticFrame),241,NSWidth(automaticFrame),46);
  NSRect firstRadio = NSMakeRect(NSMinX(radioFrame),NSMaxY(radioFrame)-22,NSWidth(radioFrame),22);
  FormLabel(optionsPage,firstRadio,154,@"Display login window as:");
  NSButtonCell *radio = [[[NSButtonCell alloc] initTextCell:@""] autorelease]; [radio setButtonType:NSRadioButton];
  displayAs = [[[NSMatrix alloc] initWithFrame:radioFrame mode:NSRadioModeMatrix prototype:radio numberOfRows:2 numberOfColumns:1] autorelease];
  [displayAs setCellSize:NSMakeSize(NSWidth(radioFrame),22)]; [displayAs setIntercellSpacing:NSMakeSize(0,2)];
  [[displayAs cellAtRow:0 column:0] setTitle:@"List of users"];
  [[displayAs cellAtRow:1 column:0] setTitle:@"Name and password"];
  [displayAs setTarget:self]; [displayAs setAction:@selector(changeOption:)]; [optionsPage addSubview:displayAs];
  optionButtons = [NSMutableDictionary new];
  NSArray *options = @[@[@"ShowPowerButtons",@"Show the Restart and Shut Down buttons"],
                       @[@"ShowPasswordHints",@"Show password hints"],
                       @[@"FastUserSwitching",@"Allow fast user switching"]];
  CGFloat y=211;
  for (NSArray *option in options) {
    NSButton *button = PrefsCheckbox(optionsPage,NSMakeRect(18,y,398,24),option[1], self,@selector(changeOption:));
    optionButtons[option[0]] = button; y -= 32;
  }
  automaticNote = PrefsLabel(optionsPage,NSMakeRect(18,16,398,46),@"", NSLeftTextAlignment);
  [automaticNote setFont:[NSFont systemFontOfSize:11]]; [[automaticNote cell] setWraps:YES];

  groupPage = [[[NSView alloc] initWithFrame:[optionsPage frame]] autorelease]; [pane addSubview:groupPage];
  NSRect groupNameFrame = NSMakeRect(100,303,316,24);
  FormLabel(groupPage,groupNameFrame,84,@"Name:");
  groupName = PrefsLabel(groupPage,groupNameFrame,@"", NSLeftTextAlignment); [groupName setSelectable:YES];
  NSRect membershipFrame = NSMakeRect(NSMinX(groupNameFrame),23,NSWidth(groupNameFrame),265);
  FormLabel(groupPage,NSMakeRect(NSMinX(membershipFrame),NSMaxY(membershipFrame)-24,
      NSWidth(membershipFrame),24),84,@"Membership:");
  members = Table(groupPage,membershipFrame,self,YES);
  Column(members,@"member",@"Member",65,YES); Column(members,@"name",@"Name",248,NO);
  [members sizeLastColumnToFit];

  guestPage = [[[NSView alloc] initWithFrame:[optionsPage frame]] autorelease]; [pane addSubview:guestPage];
  NSImageView *guestImage = [[[NSImageView alloc] initWithFrame:NSMakeRect(186,255,62,62)] autorelease];
  [guestImage setImage:AccountImage(@{@"guest":@YES})]; [guestPage addSubview:guestImage];
  NSRect guestControl = NSMakeRect(36,218,380,24);
  NSButton *guest = PrefsCheckbox(guestPage,guestControl,@"Allow guests to log in to this computer", nil,NULL); [guest setEnabled:NO];
  label = PrefsLabel(guestPage,NSMakeRect(NSMinX(guestControl)+19,183,NSWidth(guestControl)-19,28),@"Guest login is unavailable with the current login service.", NSLeftTextAlignment);
  [label setFont:[NSFont systemFontOfSize:12]]; [[label cell] setWraps:YES];
  NSButton *sharing = PrefsCheckbox(guestPage,NSOffsetRect(guestControl,0,-72),@"Allow guests to connect to shared folders", nil,NULL); [sharing setEnabled:NO];

  lock = [PrefsLockButton lockInView:pane target:self action:@selector(toggleLock:)];
  return pane;
}

- (void)setPaneWindow:(NSWindow *)window
{
  if (paneWindow == window) return;
  if (!window) { [paneWindow makeFirstResponder:nil]; unlocked = NO; paneWindow = nil; return; }
  paneWindow = window;
  [self refresh];
}
- (void)refresh
{
  if (!pane || refreshing) return;
  refreshing = YES;
  NSDictionary *previous = [[[self selected] retain] autorelease];
  NSDictionary *result = Request(@{@"action":@"list"},NO);
  ASSIGN(snapshot,result); ASSIGN(users,result[@"users"] ?: @[]); ASSIGN(groups,result[@"groups"] ?: @[]);
  NSMutableArray *list = [NSMutableArray arrayWithObject:@{@"heading":@"Other Accounts"}];
  NSDictionary *current = nil;
  NSMutableArray *others = [NSMutableArray array];
  for (NSDictionary *user in users) {
    NSMutableDictionary *row = [NSMutableDictionary dictionaryWithDictionary:user];
    row[@"detail"] = [user[@"sharing"] boolValue] ? @"Sharing Only" : [user[@"loginDisabled"] boolValue] ? @"Login Disabled" : [user[@"admin"] boolValue] ? @"Admin" : @"Standard";
    NSImage *image = AccountImage(row); if (image) row[@"image"] = image;
    if ([self isCurrent:row]) current = row; else [others addObject:row];
  }
  ASSIGN(currentUser,current);
  [list addObjectsFromArray:others];
  [list addObject:@{@"name":@"Guest Account",@"guest":@YES,@"detail":@"Off"}];
  if ([groups count]) {
    [list addObject:@{@"heading":@"Groups"}];
    for (NSDictionary *group in groups) [list addObject:@{@"name":group[@"name"],@"group":group,@"detail":@"Group"}];
  }
  ASSIGN(rows,list); [myAccount reloadData]; [accounts reloadData];
  NSInteger selection = -1, firstOther = -1;
  for (NSInteger i=0; i<(NSInteger)[rows count]; i++) {
    NSDictionary *row = rows[i];
    if (row[@"heading"]) continue;
    if (firstOther < 0) firstOther = i;
    if ([row[@"name"] isEqual:previous[@"name"]] && !!row[@"group"] == !!previous[@"group"] && !!row[@"guest"] == !!previous[@"guest"]) { selection=i; break; }
  }
  [myAccount deselectAll:nil]; [accounts deselectAll:nil];
  if (!showingOptions) {
    if (selection >= 0) [accounts selectRowIndexes:[NSIndexSet indexSetWithIndex:selection] byExtendingSelection:NO];
    else if (currentUser) [myAccount selectRowIndexes:[NSIndexSet indexSetWithIndex:0] byExtendingSelection:NO];
    else if (firstOther >= 0) [accounts selectRowIndexes:[NSIndexSet indexSetWithIndex:firstOther] byExtendingSelection:NO];
  }
  NSArray *saved = [NSArray arrayWithContentsOfFile:[LoginItemsFile stringByExpandingTildeInPath]] ?: @[];
  NSMutableArray *valid = [NSMutableArray array];
  for (id entry in saved) if ([entry isKindOfClass:[NSDictionary class]] && [entry[@"path"] isKindOfClass:[NSString class]]) [valid addObject:entry];
  ASSIGN(loginItems,valid); [items reloadData];
  refreshing = NO;
  [self updateControls];
}
- (void)updateControls
{
  NSDictionary *row = [self selected];
  BOOL user = row[@"uid"] != nil, group = row[@"group"] != nil, selfAccount = [self isCurrent:row];
  BOOL available = snapshot[@"error"] == nil;
  [tabs setHidden:showingOptions || !user]; [optionsPage setHidden:!showingOptions];
  [groupPage setHidden:showingOptions || !group]; [guestPage setHidden:showingOptions || !row[@"guest"]];
  BOOL showTabs = user && selfAccount && !showingOptions;
  [tabSelector setHidden:!showTabs];
  NSRect cardFrame = [detailBox frame];
  cardFrame.size.height = NSHeight([sidebar frame]) - (showTabs ? 10 : 0);
  [detailBox setFrame:cardFrame];
  [loginRow setFillColor:showingOptions ? SidebarSelection() : [NSColor textBackgroundColor]];
  [loginRow setNeedsDisplay:YES];
  [loginOptions setAttributedTitle:[[[NSAttributedString alloc] initWithString:@"Login Options" attributes:@{NSFontAttributeName:[NSFont systemFontOfSize:13],NSForegroundColorAttributeName:showingOptions ? [NSColor whiteColor] : [NSColor textColor]}] autorelease]];
  [loginOptions setImage:[AccountsIcons image:showingOptions ? @selector(drawSelectedLogin:) : @selector(drawLogin:) size:NSMakeSize(22,22)]];
  [add setEnabled:available && unlocked];
  [remove setEnabled:available && unlocked && (group || (user && !selfAccount && ![row[@"loggedIn"] boolValue]))];
  [lock setEnabled:available];
  [lock setUnlocked:unlocked message:snapshot[@"error"]];
  if (user) {
    if (selfAccount && ![[tabs tabViewItems] containsObject:itemsTab]) [tabs addTabViewItem:itemsTab];
    if (!selfAccount && [[tabs tabViewItems] containsObject:itemsTab]) { [tabs selectFirstTabViewItem:nil]; [tabs removeTabViewItem:itemsTab]; }
    [tabSelector setSelectedSegment:[tabs selectedTabViewItem] == itemsTab ? 1 : 0];
    [fullName setStringValue:row[@"fullName"]]; [shortName setStringValue:row[@"name"]];
    [fullName setEditable:available && (selfAccount || unlocked)]; [fullName setEnabled:available && (selfAccount || unlocked)];
    [picture setImage:row[@"image"]]; [picture setEnabled:available && (selfAccount || unlocked)];
    [changePassword setTitle:selfAccount ? @"Change Password…" : @"Reset Password…"];
    [changePassword setEnabled:available && (selfAccount || unlocked)];
    [admin setState:[row[@"admin"] boolValue] ? NSOnState : NSOffState];
    [admin setEnabled:available && unlocked && !selfAccount && ![row[@"loginDisabled"] boolValue]];
  }
  if (group) { [groupName setStringValue:row[@"name"]]; [members reloadData]; }
  if (showingOptions) {
    [automatic removeAllItems]; [automatic addItemWithTitle:@"Off"]; [[automatic lastItem] setRepresentedObject:@""];
    for (NSDictionary *account in users) if (![account[@"loginDisabled"] boolValue]) {
      [automatic addItemWithTitle:account[@"name"]]; [[automatic lastItem] setRepresentedObject:account[@"name"]];
    }
    for (id<NSMenuItem> item in [automatic itemArray]) if ([[item representedObject] isEqual:snapshot[@"automatic"]]) [automatic selectItem:item];
    [automatic setEnabled:available && unlocked && [snapshot[@"automaticAvailable"] boolValue]];
    NSDictionary *values = snapshot[@"options"];
    [displayAs selectCellAtRow:[values[@"ListUsers"] boolValue] ? 0 : 1 column:0]; [displayAs setEnabled:available && unlocked];
    [automaticNote setStringValue:[snapshot[@"automaticAvailable"] boolValue] ? @"Login window changes take effect at the next login." : @"Automatic login is unavailable with the current login service."];
    for (NSString *key in optionButtons) { [optionButtons[key] setState:[values[key] boolValue] ? NSOnState : NSOffState]; [optionButtons[key] setEnabled:available && unlocked]; }
  }
  [removeItem setEnabled:[items selectedRow]>=0];
}
- (void)selectAccountTab:(id)sender
{
  [tabs selectTabViewItemWithIdentifier:[tabSelector selectedSegment] == 1 ? @"items" : @"password"];
}
- (void)tabView:(NSTabView *)tabView didSelectTabViewItem:(NSTabViewItem *)item
{
  [tabSelector setSelectedSegment:item == itemsTab ? 1 : 0];
}
- (NSInteger)numberOfRowsInTableView:(NSTableView *)table
{
  if (table == myAccount) return currentUser ? 1 : 0;
  return table == accounts ? [rows count] : table == items ? [loginItems count] : [users count];
}
- (id)tableView:(NSTableView *)table objectValueForTableColumn:(NSTableColumn *)column row:(NSInteger)index
{
  NSString *key = [column identifier];
  if (table == myAccount) return currentUser;
  if (table == accounts) return rows[index];
  if (table == members) {
    NSDictionary *user = users[index];
    return [key isEqual:@"name"] ? user[@"fullName"] : @([[self selected][@"group"][@"members"] containsObject:user[@"name"]]);
  }
  NSDictionary *item = loginItems[index]; NSString *path = item[@"path"];
  if ([key isEqual:@"hide"]) return item[@"hide"] ?: @NO;
  if ([key isEqual:@"item"]) return [[NSFileManager defaultManager] displayNameAtPath:path] ?: [path lastPathComponent];
  BOOL directory = NO; [[NSFileManager defaultManager] fileExistsAtPath:path isDirectory:&directory];
  return [@[@"app",@"desktop"] containsObject:[path pathExtension]] ? @"Application" : directory ? @"Folder" : @"Document";
}
- (void)tableView:(NSTableView *)table willDisplayCell:(NSCell *)cell forTableColumn:(NSTableColumn *)column row:(NSInteger)index
{
  if (table != items || ![[column identifier] isEqual:@"item"]) return;
  NSImage *icon = [[[[NSWorkspace sharedWorkspace] iconForFile:loginItems[index][@"path"]] copy] autorelease];
  [icon setSize:NSMakeSize(16,16)];
  [(NSBrowserCell *)cell setImage:icon];
}
- (BOOL)tableView:(NSTableView *)table shouldSelectRow:(NSInteger)row
{
  return table != accounts || rows[row][@"heading"] == nil;
}
- (void)tableViewSelectionDidChange:(NSNotification *)note
{
  if (refreshing) return;
  NSTableView *table = [note object];
  if (table == accounts || table == myAccount) {
    if ([table selectedRow] >= 0) {
      showingOptions = NO;
      refreshing = YES;
      [(table == myAccount ? accounts : myAccount) deselectAll:nil];
      refreshing = NO;
    } else if (!showingOptions && ![self selected] && currentUser) {
      [myAccount selectRowIndexes:[NSIndexSet indexSetWithIndex:0] byExtendingSelection:NO];
      return;
    }
    [self updateControls];
  } else if (table == items) [removeItem setEnabled:[items selectedRow]>=0];
}
- (BOOL)tableView:(NSTableView *)table shouldEditTableColumn:(NSTableColumn *)column row:(NSInteger)index
{
  if (table == members) return unlocked && [[column identifier] isEqual:@"member"];
  return table == items && [[column identifier] isEqual:@"hide"] && [loginItems[index][@"path"] hasSuffix:@".app"];
}
- (void)tableView:(NSTableView *)table setObjectValue:(id)value forTableColumn:(NSTableColumn *)column row:(NSInteger)index
{
  if (table == members && unlocked) {
    [self change:@"membership" values:@{@"name":[self selected][@"name"],@"user":users[index][@"name"],@"member":@([value boolValue])} privileged:YES];
  } else if (table == items && [self tableView:table shouldEditTableColumn:column row:index]) {
    NSMutableDictionary *entry = [NSMutableDictionary dictionaryWithDictionary:loginItems[index]];
    entry[@"hide"] = @([value boolValue]); loginItems[index] = entry; [self saveItems];
  }
}
- (void)showOptions:(id)sender
{
  showingOptions = YES; refreshing = YES;
  [myAccount deselectAll:nil]; [accounts deselectAll:nil];
  refreshing = NO; [self updateControls];
}
- (void)toggleLock:(id)sender
{
  if (unlocked) unlocked = NO;
  else if ([self report:Request(@{@"action":@"unlock"},YES)]) unlocked = YES;
  [self refresh];
}
- (void)controlTextDidBeginEditing:(NSNotification *)note
{
  if ([note object] == fullName) ASSIGN(editingAccount,[self selected]);
}
- (void)controlTextDidEndEditing:(NSNotification *)note
{
  if (refreshing || [note object] != fullName) return;
  NSDictionary *row = [[editingAccount retain] autorelease]; DESTROY(editingAccount);
  NSString *name = [fullName stringValue];
  if (!row[@"uid"] || [name isEqual:row[@"fullName"]] || (![self isCurrent:row] && !unlocked)) return;
  [self change:@"name" values:@{@"name":row[@"name"],@"uid":row[@"uid"],@"fullName":name} privileged:![self isCurrent:row]];
}
- (void)changePicture:(id)sender
{
  BOOL own = [self isCurrent:[self selected]];
  if (!own && !unlocked) return;
  NSOpenPanel *panel = [NSOpenPanel openPanel]; [panel setAllowsMultipleSelection:NO]; [panel setCanChooseDirectories:NO]; [panel setCanChooseFiles:YES];
  if ([panel runModalForDirectory:NSHomeDirectory() file:nil types:[NSImage imageFileTypes]] != NSOKButton) return;
  NSMutableDictionary *request = [self requestForSelected]; request[@"path"] = [panel filename];
  [self change:@"picture" values:request privileged:!own];
}
- (void)changeAdmin:(id)sender
{
  if (!unlocked || [self isCurrent:[self selected]]) return;
  NSMutableDictionary *request = [self requestForSelected]; request[@"admin"] = @([admin state]==NSOnState);
  [self change:@"admin" values:request privileged:YES];
}
- (void)changePassword:(id)sender
{
  NSDictionary *row = [self selected]; BOOL own = [self isCurrent:row];
  if (!own && !unlocked) return;
  NSMutableArray *fields = [NSMutableArray array];
  if (own) [fields addObject:@[@"old",@"Old password:",@"secure"]];
  NSDictionary *hint = Request(@{@"action":@"hint",@"uid":row[@"uid"],@"name":row[@"name"]},NO);
  [fields addObjectsFromArray:@[@[@"password",@"New password:",@"secure"],@[@"verify",@"Verify:",@"secure"],@[@"hint",@"Password hint:",@"text",hint[@"hint"] ?: @""]]];
  NSDictionary *values = Dialog(own ? @"Change Password" : @"Reset Password",fields,own ? @"Change Password" : @"Reset Password");
  if (!values) return;
  NSMutableDictionary *request = [self requestForSelected]; request[@"hint"] = values[@"hint"];
  request[@"password"] = values[@"password"];
  if (own) {
    request[@"action"] = @"change-password"; request[@"old"] = values[@"old"];
    NSDictionary *result = Request(request,NO);
    [self report:result];
    if (result[@"warning"]) NSRunAlertPanel(@"Change Password",@"%@",@"OK",nil,nil,result[@"warning"]);
    [self refresh];
  } else [self change:@"password" values:request privileged:YES];
}
- (void)addAccount:(id)sender
{
  if (!unlocked) return;
  NSMutableArray *kinds = [NSMutableArray arrayWithArray:@[@"Standard",@"Administrator"]];
  if ([snapshot[@"sharingAvailable"] boolValue]) [kinds addObject:@"Sharing Only"];
  [kinds addObject:@"Group"];
  NSArray *fields = @[@[@"kind",@"New Account:",kinds],
                     @[@"fullName",@"Full Name:",@"text"],@[@"name",@"Account name:",@"text"],
                     @[@"password",@"Password:",@"secure"],@[@"verify",@"Verify:",@"secure"],@[@"hint",@"Password hint:",@"text"]];
  NSDictionary *values = Dialog(@"New Account",fields,@"Create Account");
  if (!values) return;
  BOOL group = [values[@"kind"] isEqual:@"Group"];
  NSString *name = group ? values[@"fullName"] : values[@"name"];
  if ([self change:group ? @"create-group" : @"create" values:group ? @{@"name":name} : values privileged:YES]) {
    showingOptions = NO;
    for (NSInteger i=0; i<(NSInteger)[rows count]; i++) if ([rows[i][@"name"] isEqual:name]) {
      [accounts selectRowIndexes:[NSIndexSet indexSetWithIndex:i] byExtendingSelection:NO]; [accounts scrollRowToVisible:i]; break;
    }
  }
}
- (void)removeAccount:(id)sender
{
  NSDictionary *row = [self selected]; if (!unlocked || [self isCurrent:row]) return;
  if (row[@"group"]) {
    if (NSRunAlertPanel(@"Delete Group",@"Delete the group “%@”?",@"Cancel",@"Delete Group",nil,row[@"name"]) == NSAlertAlternateReturn)
      [self change:@"delete-group" values:@{@"name":row[@"name"]} privileged:YES];
    return;
  }
  if (!row[@"uid"] || [row[@"loggedIn"] boolValue]) return;
  if ([row[@"sharing"] boolValue] && [row[@"home"] isEqual:@"/nonexistent"]) {
    if (NSRunAlertPanel(@"Delete Sharing Account",@"Delete the account “%@”?",@"Cancel",@"Delete Account",nil,row[@"name"]) == NSAlertAlternateReturn) {
      NSMutableDictionary *request = [self requestForSelected]; request[@"mode"] = @"keep";
      [self change:@"delete" values:request privileged:YES];
    }
    return;
  }
  NSDictionary *values = Dialog([NSString stringWithFormat:@"Delete “%@”?",row[@"fullName"]],
    @[@[@"mode",@"Home folder:",@[@"Save in an archive",@"Don’t change the home folder",@"Delete the home folder"]]],@"Delete Account");
  if (!values) return;
  NSArray *titles = @[@"Save in an archive",@"Don’t change the home folder",@"Delete the home folder"];
  NSUInteger choice = [titles indexOfObject:values[@"mode"]];
  if (choice >= [titles count]) return;
  NSMutableDictionary *request = [self requestForSelected]; request[@"mode"] = @[@"archive",@"keep",@"remove"][choice];
  [self change:@"delete" values:request privileged:YES];
}
- (void)changeAutomatic:(id)sender
{
  if (!unlocked) return;
  NSString *name = [[automatic selectedItem] representedObject];
  if ([name length] && NSRunAlertPanel(@"Automatic Login",@"Anyone with physical access to this computer will be able to log in as “%@”.",@"Cancel",@"Turn On",nil,name) != NSAlertAlternateReturn) { [self updateControls]; return; }
  [self change:@"automatic" values:@{@"name":name ?: @""} privileged:YES];
}
- (void)changeOption:(id)sender
{
  if (!unlocked) return;
  NSString *key = sender == displayAs ? @"ListUsers" : [[optionButtons allKeysForObject:sender] firstObject];
  BOOL value = sender == displayAs ? [displayAs selectedRow]==0 : [sender state]==NSOnState;
  if (key) [self change:@"options" values:@{@"key":key,@"value":@(value)} privileged:YES];
}
- (void)saveItems
{
  NSString *path = [LoginItemsFile stringByExpandingTildeInPath];
  [[NSFileManager defaultManager] createDirectoryAtPath:[path stringByDeletingLastPathComponent] withIntermediateDirectories:YES attributes:nil error:NULL];
  if (![loginItems writeToFile:path atomically:YES]) {
    NSRunAlertPanel(@"Login Items",@"The login items could not be saved.",@"OK",nil,nil);
    [self refresh];
  } else { [items reloadData]; [removeItem setEnabled:[items selectedRow]>=0]; }
}
- (void)addPaths:(NSArray *)paths atIndex:(NSUInteger)index
{
  if (![self isCurrent:[self selected]]) return;
  NSUInteger insertion = MIN(index,[loginItems count]);
  for (id value in paths) {
    if (![value isKindOfClass:[NSString class]] || ![value isAbsolutePath] ||
        ![[NSFileManager defaultManager] fileExistsAtPath:value]) continue;
    NSString *path = [value stringByStandardizingPath];
    BOOL duplicate = NO;
    for (NSDictionary *item in loginItems) if ([item[@"path"] isEqual:path]) { duplicate=YES; break; }
    if (!duplicate) [loginItems insertObject:@{@"path":path,@"hide":@NO} atIndex:insertion++];
  }
  [self saveItems];
  if (insertion && insertion <= [loginItems count]) {
    [items selectRowIndexes:[NSIndexSet indexSetWithIndex:insertion-1] byExtendingSelection:NO];
    [items scrollRowToVisible:insertion-1];
  }
}
- (void)addLoginItem:(id)sender
{
  if (![self isCurrent:[self selected]]) return;
  NSOpenPanel *panel = [NSOpenPanel openPanel]; [panel setCanChooseFiles:YES]; [panel setCanChooseDirectories:YES]; [panel setAllowsMultipleSelection:YES];
  if ([panel runModalForDirectory:@"/Applications" file:nil types:nil] == NSOKButton)
    [self addPaths:[panel filenames] atIndex:[loginItems count]];
}
- (void)removeLoginItem:(id)sender
{
  if ([items selectedRow] < 0 || ![self isCurrent:[self selected]]) return;
  NSInteger row = [items selectedRow];
  [loginItems removeObjectAtIndex:row]; [self saveItems];
  if ([loginItems count]) [items selectRowIndexes:[NSIndexSet indexSetWithIndex:MIN(row,(NSInteger)[loginItems count]-1)] byExtendingSelection:NO];
}
- (BOOL)tableView:(NSTableView *)table writeRowsWithIndexes:(NSIndexSet *)indexes toPasteboard:(NSPasteboard *)pasteboard
{
  if (table != items || [indexes count] != 1) return NO;
  [pasteboard declareTypes:@[LoginItemDragType] owner:nil];
  return [pasteboard setPropertyList:@([indexes firstIndex]) forType:LoginItemDragType];
}
- (NSDragOperation)tableView:(NSTableView *)table validateDrop:(id<NSDraggingInfo>)info
                  proposedRow:(NSInteger)row proposedDropOperation:(NSTableViewDropOperation)operation
{
  if (table != items || ![self isCurrent:[self selected]]) return NSDragOperationNone;
  [table setDropRow:MAX(0,row) dropOperation:NSTableViewDropAbove];
  if ([info draggingSource] == items) return NSDragOperationMove;
  return [[[info draggingPasteboard] types] containsObject:NSFilenamesPboardType] ? NSDragOperationCopy : NSDragOperationNone;
}
- (BOOL)tableView:(NSTableView *)table acceptDrop:(id<NSDraggingInfo>)info row:(NSInteger)row dropOperation:(NSTableViewDropOperation)operation
{
  if (table != items || ![self isCurrent:[self selected]]) return NO;
  NSPasteboard *pasteboard = [info draggingPasteboard];
  if ([info draggingSource] == items) {
    id index = [pasteboard propertyListForType:LoginItemDragType];
    if (![index isKindOfClass:[NSNumber class]] || [index unsignedIntegerValue] >= [loginItems count]) return NO;
    NSUInteger source = [index unsignedIntegerValue];
    NSUInteger target = MIN((NSUInteger)MAX(0,row),[loginItems count]);
    id entry = [[loginItems[source] retain] autorelease];
    [loginItems removeObjectAtIndex:source];
    if (target > source) target--;
    [loginItems insertObject:entry atIndex:target]; [self saveItems];
    [items selectRowIndexes:[NSIndexSet indexSetWithIndex:target] byExtendingSelection:NO];
  } else {
    id paths = [pasteboard propertyListForType:NSFilenamesPboardType];
    if (![paths isKindOfClass:[NSArray class]]) return NO;
    [self addPaths:paths atIndex:MAX(0,row)];
  }
  return YES;
}
- (NSView *)revealSearchTarget:(NSString *)identifier
{
  if ([identifier isEqual:@"options"]) { [self showOptions:nil]; return automatic; }
  if ([identifier isEqual:@"users"]) return accounts;
  if (currentUser) [myAccount selectRowIndexes:[NSIndexSet indexSetWithIndex:0] byExtendingSelection:NO];
  if ([identifier isEqual:@"items"] && [[tabs tabViewItems] containsObject:itemsTab]) {
    [tabSelector setSelectedSegment:1]; [self selectAccountTab:tabSelector]; return items;
  }
  [tabSelector setSelectedSegment:0]; [self selectAccountTab:tabSelector]; return changePassword;
}
@end
