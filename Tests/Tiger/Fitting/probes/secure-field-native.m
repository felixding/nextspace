#import <AppKit/AppKit.h>
#import <Foundation/Foundation.h>
#include <fcntl.h>
#include <unistd.h>
#include <stdint.h>
#include <string.h>
#include <math.h>
#import "secure-archive-fixture.h"

@interface NSSecureTextField (SecureFixtureAccessibility)
- (NSString *)accessibilitySubrole;
- (id)accessibilityValue;
- (BOOL)isAccessibilityFocused;
@end
@interface NSSecureTextFieldCell (SecureFixtureAccessibility)
- (NSArray *)accessibilityAttributeNames;
- (NSArray *)accessibilityParameterizedAttributeNames;
- (id)accessibilityAttributeValue:(NSString *)attribute;
@end
@interface NSTextView (SecureFixtureGeometry)
- (NSInteger)nxsTigerCaretXInField:(NSView *)field;
- (BOOL)nxsSecureCapsLockVisible;
- (BOOL)isAccessibilityElement;
- (id)accessibilityValue;
- (NSArray *)accessibilityAttributeNames;
@end
@interface NSLayoutManager (SecureFixtureAdvance)
- (NSSize)advancementForGlyphAtIndex:(unsigned int)glyph;
@end

static void emit(NSDictionary *data)
{
    NSData *json=[NSJSONSerialization dataWithJSONObject:data options:0 error:NULL];
    fwrite([json bytes],1,[json length],stdout);fputc('\n',stdout);fflush(stdout);
}
// The fixture owns every input. Report only synthetic equality fingerprints,
// counts and geometry; never emit a committed or entered password string.
static uint32_t fingerprint(NSString *value)
{
    uint32_t hash=2166136261u;
    for(NSUInteger i=0;i<[value length];i++)hash=(hash^[value characterAtIndex:i])*16777619u;
    return hash;
}
/* Pasteboard types/data can arrive through GNUstep's distributed-object
 * server. Store independent values so restoring and logging never invokes
 * the server's objects after the original pasteboard ownership is lost. */
static NSString *localString(NSString *string)
{
    if(![string isProxy])return [[string copy] autorelease];
    NSMutableString *value=[NSMutableString string];
    for(NSUInteger index=0;index<[string length];index++)
        [value appendFormat:@"%C",[string characterAtIndex:index]];
    return value;
}
static NSArray *localTypes(NSPasteboard *board)
{
    NSArray *types=[board types];NSMutableArray *values=[NSMutableArray array];
    for(NSUInteger index=0;index<[types count];index++)
        [values addObject:localString([types objectAtIndex:index])];
    return values;
}
static NSData *localData(NSData *data)
{
    if(!data)return nil;
    if(![data isProxy])return [[data copy] autorelease];
    NSString *encoded=localString([data base64EncodedStringWithOptions:0]);
    return [[[NSData alloc] initWithBase64EncodedString:encoded options:0] autorelease];
}

static NSDictionary *saveBoard(NSPasteboard *board)
{
    NSArray *types=localTypes(board);NSMutableDictionary *values=[NSMutableDictionary dictionary];
    for(NSString *type in types){NSData *data=localData([board dataForType:type]);if(data)values[type]=data;}
    return @{@"types":types,@"values":values};
}
static BOOL boardMatches(NSPasteboard *board,NSDictionary *saved)
{
    if(![[NSSet setWithArray:localTypes(board)] isEqual:[NSSet setWithArray:saved[@"types"]]])return NO;
    for(NSString *type in saved[@"types"]){
        NSData *expected=saved[@"values"][type],*actual=localData([board dataForType:type]);
        if(expected!=actual&&![actual isEqual:expected])return NO;
    }
    return YES;
}
static BOOL restoreBoard(NSPasteboard *board,NSDictionary *saved)
{
    if(!saved||boardMatches(board,saved))return YES;
    [board declareTypes:saved[@"types"] owner:nil];
    for(NSString *type in saved[@"values"])[board setData:saved[@"values"][type] forType:type];
    return boardMatches(board,saved);
}
static void seedBoard(NSPasteboard *board,NSString *value)
{
    [board declareTypes:@[NSStringPboardType] owner:nil];[board setString:value forType:NSStringPboardType];
}

static NSUInteger nativeModifierFlags;
@interface SecureApplication : NSApplication @end
@implementation SecureApplication
- (void)sendEvent:(NSEvent *)event
{
    NSEventType type=[event type];
    if(type==NSKeyDown||type==NSKeyUp||type==NSFlagsChanged||type==NSLeftMouseDown||type==NSLeftMouseUp)
        nativeModifierFlags=[event modifierFlags];
    if(type==NSKeyDown||type==NSFlagsChanged)
      emit(@{@"event":@"key",@"code":@([event keyCode]),@"flags":@([event modifierFlags]),@"type":@([event type])});
    [super sendEvent:event];
}
@end
@interface SecurePaper : NSView {NSColor *paper;}
- (void)setPaper:(NSColor *)value;
@end
@implementation SecurePaper
- (BOOL)isFlipped{return YES;}
- (BOOL)isOpaque{return YES;}
- (void)setPaper:(NSColor *)value{[value retain];[paper release];paper=value;[self setNeedsDisplay:YES];}
- (void)drawRect:(NSRect)rect{[paper set];NSRectFill(rect);}
- (void)dealloc{[paper release];[super dealloc];}
@end

// A client drawing its own cell at a non-zero origin. The stock cell and
// field editor handle editing, clipping, keyboard dispatch and masking.
@interface SecureCellHost : NSControl <NSTextViewDelegate>
{
  NSRect content;
  NSUInteger edits;
}
- (void)start:(BOOL)select editor:(NSText *)proposed event:(NSEvent *)event;
- (NSDictionary *)report;
@end

@implementation SecureCellHost
- (BOOL)isFlipped { return YES; }
- (void)setCellFrame:(NSRect)frame { content=frame; [self setNeedsDisplay:YES]; }
- (void)drawRect:(NSRect)rect { [[self cell] drawWithFrame:content inView:self]; }
- (BOOL)acceptsFirstResponder { return [self isEnabled] && [[self cell] isSelectable]; }
- (void)mouseDown:(NSEvent *)event
{
    NSPoint p=[self convertPoint:[event locationInWindow] fromView:nil];
    if (!NSPointInRect(p,content) || ![self acceptsFirstResponder]) return;
    [self start:NO editor:[[self window] fieldEditor:YES forObject:self] event:event];
}
- (void)start:(BOOL)select editor:(NSText *)proposed event:(NSEvent *)event
{
    if (![self acceptsFirstResponder] || ![[self window] makeFirstResponder:self]) return;
    NSSecureTextFieldCell *cell=[self cell];
    if (select) [cell selectWithFrame:content inView:self editor:proposed delegate:self
                                 start:0 length:[[cell stringValue] length]];
    else [cell editWithFrame:content inView:self editor:proposed delegate:self event:event];
}
- (void)textDidChange:(NSNotification *)notification { edits++; [self setNeedsDisplay:YES]; }
- (NSDictionary *)report
{
    NSSecureTextFieldCell *cell=[self cell];
    NSTextView *editor=(NSTextView *)[self currentEditor];
    NSText *ordinary=[[self window] fieldEditor:NO forObject:nil];
    NSString *value=editor?[editor string]:[cell stringValue];
    NSRange selected=editor?[editor selectedRange]:NSMakeRange(0,0);
    BOOL ax=[[cell accessibilityAttributeValue:NSAccessibilitySubroleAttribute] isEqual:NSAccessibilitySecureTextFieldSubrole]
         && [cell accessibilityAttributeValue:NSAccessibilityValueAttribute]==nil
         && ![[cell accessibilityParameterizedAttributeNames] count];
    return @{@"x":@(NSMinX([self frame])+content.origin.x),@"y":@(NSMinY([self frame])+content.origin.y),
      @"w":@(content.size.width),@"h":@(content.size.height),@"length":@([value length]),
      @"fingerprint":@(fingerprint(value)),@"focused":@(editor!=nil),
      @"class":NSStringFromClass([editor class])?:@"",@"secure":@([editor isKindOfClass:NSClassFromString(@"NSSecureTextView")]),
      @"selection":@[@(selected.location),@(selected.length)],@"plain":@(editor!=ordinary&& ![[ordinary string] length]),
      @"enabled":@([cell isEnabled]),@"editable":@([cell isEditable]),
      @"private_ax":@(ax&&(!editor||(![editor accessibilityValue]&&![editor isAccessibilityElement]))),
      @"cell_focus":@([[cell accessibilityAttributeValue:NSAccessibilityFocusedAttribute] boolValue]),
      @"delegate":@([editor delegate]==self),@"undo":@([[editor undoManager] canUndo]),@"changes":@(edits)};
}
@end

@interface NativeSecureClientCell : NSSecureTextFieldCell { @public NSInteger setups, drawings; } @end
@implementation NativeSecureClientCell
- (NSText *)setUpFieldEditorAttributes:(NSText *)proposal
{
    setups++;
    NSText *editor=[super setUpFieldEditorAttributes:proposal];
    [editor setTextColor:[NSColor blueColor]];
    return editor;
}
- (void)drawWithFrame:(NSRect)frame inView:(NSView *)view
{
    drawings++;
    [super drawWithFrame:frame inView:view];
    [[NSColor colorWithDeviceRed:.18 green:.43 blue:.64 alpha:1] set];
    NSRectFill(NSMakeRect(frame.origin.x+1,frame.origin.y,2,frame.size.height));
}
@end

static NSColor *deviceColor(int ink)
{
    return [NSColor colorWithDeviceRed:(ink>>16&255)/255. green:(ink>>8&255)/255.
                                  blue:(ink&255)/255. alpha:1.];
}

@interface SecureProbe : NSObject <NSTextFieldDelegate,NSWindowDelegate> {
    NSWindow *window,*other;SecurePaper *paper;NSSecureTextField *field,*second;NSTextField *sink;BOOL reenterAction;
    NSMutableData *input;NSDictionary *generalBefore,*selectionBefore;NSUInteger actions,changes;
    PDFDisplayView *pdfOwner;NSArray *pdfObjects;BOOL pdfLoaded;unsigned int afpCount;
    SecureCellHost *host; NSInteger customPoints;
    NSView *pdfParent;NSRect pdfFrame;BOOL archiveVisible;
}
@end
@implementation SecureProbe
- (void)action:(id)sender
{
    actions++;
    if(reenterAction&&sender==field){
        reenterAction=NO;[second setStringValue:@"other"];
        [window makeFirstResponder:second];[second selectText:nil];
    }
}
- (void)controlTextDidChange:(NSNotification *)note{if([note object]==field)changes++;}
- (NSDictionary *)info:(NSTextField *)control
{
    NSTextView *editor=(NSTextView *)[control currentEditor];NSRect rect=[control frame];
    NSString *value=editor?[editor string]:[control stringValue];NSRange selection=editor?[editor selectedRange]:NSMakeRange(0,0);
    NSRect clip=editor?[[editor superview] frame]:NSZeroRect;CGFloat advance=0;
    if(editor&&[value length]){
        NSLayoutManager *layout=[editor layoutManager];[layout ensureLayoutForTextContainer:[editor textContainer]];
        if([layout numberOfGlyphs])advance=[layout advancementForGlyphAtIndex:0].width;
    }
    NSInteger capsX=-1;
    if([editor respondsToSelector:@selector(nxsSecureCapsLockVisible)]&&[editor nxsSecureCapsLockVisible]){
      NSRect bounds=[editor visibleRect];NSPoint badge=[editor convertPoint:NSMakePoint(NSMaxX(bounds)-18,NSMinY(bounds)) toView:control];
      capsX=round(badge.x)+3;
    }
    NSTextFieldCell *c=(NSTextFieldCell *)[control cell];
    int edge=[c isBezeled]?([(NSTextFieldCell *)c bezelStyle]==NSTextFieldRoundedBezel?1:0):
        [c isBordered]?2:([c drawsBackground]?3:4);
    return @{@"edge":@(edge),@"x":@(NSMinX(rect)),@"y":@(NSMinY(rect)),@"w":@(NSWidth(rect)),@"h":@(NSHeight(rect)),
      @"length":@([value length]),@"fingerprint":@(fingerprint(value)),@"selection":@[@(selection.location),@(selection.length)],
      @"focused":@(editor!=nil),@"enabled":@([control isEnabled]),@"editable":@([control isEditable]),
      @"can_undo":@(editor&&[[editor undoManager] canUndo]),
      @"identity":[NSString stringWithFormat:@"%p",control],@"editor":[NSString stringWithFormat:@"%p",editor],
      @"cellClass":NSStringFromClass([[control cell] class]),@"editorClass":editor?NSStringFromClass([editor class]):@"",
      @"clip":@[@(NSMinX(clip)),@(NSMinY(clip)),@(NSWidth(clip)),@(NSHeight(clip))],
      @"scroll":@(editor?MAX(0,NSMinX([editor visibleRect])-NSMinX([editor bounds])):0),@"advance":@(advance),@"caps_x":@(capsX),
      @"caret":@(editor&&[editor respondsToSelector:@selector(nxsTigerCaretXInField:)]?[editor nxsTigerCaretXInField:control]:-1),
      @"font":[[control font] fontName]?:@"",@"fontSize":@([[control font] pointSize]),
      @"nativeAX":@([control isKindOfClass:[NSSecureTextField class]]&&
        [[(NSSecureTextField *)control accessibilitySubrole] isEqual:NSAccessibilitySecureTextFieldSubrole])};
}
- (void)state
{
    emit(@{@"event":@"state",@"field":[self info:field],@"second":[self info:second],@"sink":[self info:sink],@"actions":@(actions),@"changes":@(changes),
      @"active":@([window isKeyWindow]),@"scale":@([window backingScaleFactor]),@"caps_key":@((nativeModifierFlags&NSAlphaShiftKeyMask)!=0),
      @"system_font_size":@([NSFont systemFontSize]),
      @"archive":archiveVisible?[self info:pdfOwner->_passwordField]:@{},@"archive_actions":@(pdfOwner?pdfOwner->received:0),
      @"command_key":[[NSUserDefaults standardUserDefaults] stringForKey:@"GSFirstCommandKey"]?:@"Alt_L"});
}
- (void)configure:(NSArray *)args
{
    [other orderOut:nil];[window makeKeyAndOrderFront:nil];[window makeFirstResponder:sink];
    [second setStringValue:@""];
    [field setEnabled:YES];[field setEditable:YES];[field setSelectable:YES];
    [field setFrame:NSMakeRect(28,40,[args[1] intValue],[args[2] intValue])];
    [field setFont:[NSFont systemFontOfSize:customPoints?:([args[11] boolValue]?0:13)]];
    [field setStringValue:[@"" stringByPaddingToLength:[args[3] intValue] withString:@"q" startingAtIndex:0]];
    [field setEchosBullets:[args[4] boolValue]];[[field cell] setControlTint:[args[5] boolValue]?NSGraphiteControlTint:NSBlueControlTint];
    [field setEditable:[args[7] boolValue]];[field setSelectable:[args[6] boolValue]];[field setEnabled:[args[6] boolValue]];
    [paper setPaper:[NSColor colorWithDeviceRed:[args[8] intValue]/255. green:[args[9] intValue]/255. blue:[args[10] intValue]/255. alpha:1]];
}
- (void)inactive
{
    NSRect frame=[window frame];[other setFrameOrigin:NSMakePoint(NSMaxX(frame)-112,NSMinY(frame)+4)];
    [other makeKeyAndOrderFront:nil];[window display];
}
- (void)archives
{
    if(!pdfLoaded){
        pdfLoaded=LoadPDFPasswordView(@"private-reference",&pdfOwner,&pdfObjects);
        afpCount=LoadAFPPasswordView(@"private-reference");
    }
    [window makeKeyAndOrderFront:nil];
    NSSecureTextField *sample=[[NSSecureTextField alloc] initWithFrame:NSMakeRect(0,0,160,22)];
    NSSecureTextFieldCell *cell=[[NSSecureTextFieldCell alloc] initTextCell:@"synthetic"];
    BOOL constructor=StockSecureField(sample)&&[cell echosBullets];[cell release];
    [sample setEchosBullets:NO];NSData *encoded=[NSKeyedArchiver archivedDataWithRootObject:sample];
    NSSecureTextField *decoded=[NSKeyedUnarchiver unarchiveObjectWithData:encoded];
    BOOL roundtrip=[decoded class]==[NSSecureTextField class]&&[[decoded cell] class]==[NSSecureTextFieldCell class]&&![decoded echosBullets];
    NSTextField *normal=[[NSTextField alloc] initWithFrame:NSMakeRect(0,0,160,22)];
    NSTextField *decodedNormal=[NSKeyedUnarchiver unarchiveObjectWithData:[NSKeyedArchiver archivedDataWithRootObject:normal]];
    BOOL ordinary=[[decodedNormal cell] class]==[NSTextFieldCell class];
    [normal release];[sample release];
    emit(@{@"event":@"archives",@"pdf":@(pdfLoaded),@"afp_count":@(afpCount),@"constructor":@(constructor),@"roundtrip":@(roundtrip),@"ordinary":@(ordinary)});
}
- (void)showArchive
{
    if(!pdfLoaded||archiveVisible)return;
    [window makeFirstResponder:sink];NSTextField *real=pdfOwner->_passwordField;
    pdfParent=[[real superview] retain];pdfFrame=[real frame];[real retain];[real removeFromSuperview];
    [real setFrame:NSMakeRect(28,80,NSWidth(pdfFrame),NSHeight(pdfFrame))];[real setStringValue:@""];
    [paper addSubview:real];[real release];archiveVisible=YES;
}
- (void)hideArchive
{
    if(!archiveVisible)return;
    [window makeFirstResponder:sink];NSTextField *real=[pdfOwner->_passwordField retain];
    [real setStringValue:@""];[real removeFromSuperview];[real setFrame:pdfFrame];[pdfParent addSubview:real];
    [real release];[pdfParent release];pdfParent=nil;archiveVisible=NO;
}
- (void)nativeServices
{
    NSTextView *editor=(NSTextView *)[field currentEditor];NSSecureTextFieldCell *cell=[field cell];
    uint32_t before=fingerprint([editor string]);
    [editor setMarkedText:@"temporary" selectedRange:NSMakeRange(1,0)];
    BOOL marked=!([editor hasMarkedText])&&before==fingerprint([editor string]);
    NSRange originalSelection=[editor selectedRange];[editor cut:nil];
    BOOL directCut=before==fingerprint([editor string])&&NSEqualRanges(originalSelection,[editor selectedRange]);
    NSPasteboard *private=[NSPasteboard pasteboardWithUniqueName];seedBoard(private,@"public");
    BOOL write=![editor writeSelectionToPasteboard:private type:NSStringPboardType]&&
        ![editor writeSelectionToPasteboard:private types:@[NSStringPboardType]]&&
        [[private stringForType:NSStringPboardType] isEqual:@"public"];
    NSArray *attributes=[cell accessibilityAttributeNames],*parameterized=[cell accessibilityParameterizedAttributeNames];
    BOOL nativeAX=[[cell accessibilityAttributeValue:NSAccessibilitySubroleAttribute] isEqual:NSAccessibilitySecureTextFieldSubrole]&&
        [cell accessibilityAttributeValue:NSAccessibilityValueAttribute]==nil&&[field accessibilityValue]==nil&&
        ![attributes containsObject:NSAccessibilitySelectedTextAttribute]&&![attributes containsObject:NSAccessibilitySelectedTextRangeAttribute]&&
        ![attributes containsObject:NSAccessibilityNumberOfCharactersAttribute]&&![attributes containsObject:NSAccessibilityVisibleCharacterRangeAttribute]&&
        ![attributes containsObject:NSAccessibilityInsertionPointLineNumberAttribute]&&
        ![parameterized count]&&[field isAccessibilityFocused]&&![editor isAccessibilityElement]&&[editor accessibilityValue]==nil&&![[editor accessibilityAttributeNames] count];
    NSMenu *menu=[editor menuForEvent:nil];NSMutableArray *titles=[NSMutableArray array],*validation=[NSMutableArray array];
    for(id item in [menu itemArray]){[titles addObject:[item title]];[validation addObject:@([editor validateUserInterfaceItem:item])];}
    emit(@{@"event":@"services",@"marked":@(marked),@"direct_cut_blocked":@(directCut),@"pasteboard":@(write),@"writable":@([[editor writablePasteboardTypes] count]),
      @"requestor":@([editor validRequestorForSendType:NSStringPboardType returnType:nil]==nil),
      @"native_ax":@(nativeAX),@"menu":titles,@"validation":validation,@"spell":@([editor isContinuousSpellCheckingEnabled]),
      @"smart_editing":@([editor smartInsertDeleteEnabled])});
}
- (void)killRing
{
    [window makeFirstResponder:sink];[sink setStringValue:@"public history"];[sink selectText:nil];
    NSTextView *ordinary=(NSTextView *)[sink currentEditor];[ordinary selectAll:nil];[ordinary deleteToEndOfLine:nil];
    BOOL erasedOrdinary=[[ordinary string] length]==0;
    [window makeFirstResponder:field];[field setStringValue:@"synthetic"];[field selectText:nil];
    NSTextView *secure=(NSTextView *)[field currentEditor];[secure deleteToEndOfLine:nil];
    BOOL erasedSecure=[[secure string] length]==0;
    [window makeFirstResponder:sink];[sink setStringValue:@""];[sink selectText:nil];
    ordinary=(NSTextView *)[sink currentEditor];[ordinary yank:nil];
    BOOL preserved=[[ordinary string] isEqual:@"public history"];
    [sink setStringValue:@""];
    // The ordinary editor legitimately owns primary selection while testing
    // its public kill ring. Restore the public selection sentinel afterward.
    seedBoard([NSPasteboard pasteboardWithName:@"Selection"],@"public primary");
    emit(@{@"event":@"kill-ring",@"ordinary_erased":@(erasedOrdinary),@"secure_erased":@(erasedSecure),@"ordinary_public_preserved":@(preserved)});
}
- (void)finishEditor:(NSString *)route
{
    NSTextView *editor=[(NSTextView *)[field currentEditor] retain];
    if([route isEqual:@"end"])[window endEditingFor:field];
    else if([route isEqual:@"abort"])[field abortEditing];
    else if([route isEqual:@"disable"])[field setEnabled:NO];
    else if([route isEqual:@"remap"]){[field removeFromSuperview];[[other contentView] addSubview:field];[field removeFromSuperview];[paper addSubview:field];}
    else [window makeFirstResponder:sink];
    BOOL cleaned=editor&&![editor superview]&&![editor delegate]&&[[editor string] length]==0&&
      ![[editor undoManager] canUndo]&&[window firstResponder]!=editor&&![field currentEditor];
    emit(@{@"event":@"teardown",@"route":route,@"cleaned":@(cleaned),@"detached":@(![editor superview]),
      @"empty":@([[editor string] length]==0),@"no_undo":@(![[editor undoManager] canUndo])});[editor release];
    [field setEnabled:YES];
}
- (void)directHost:(NSArray *)options
{
    [window makeKeyAndOrderFront:nil];
    [window makeFirstResponder:sink];
    [sink setStringValue:@""];
    [field setHidden:YES];
    [host removeFromSuperview];
    [host release];
    host=nil;
    NSInteger style=[options[1] integerValue],height=[options[2] integerValue],count=[options[3] integerValue];
    host=[[SecureCellHost alloc] initWithFrame:NSMakeRect(16,32,188,height+16)];
    [host setCellFrame:NSMakeRect(12,8,160,height)];
    Class factory=style==19?[NativeSecureClientCell class]:[NSSecureTextFieldCell class];
    NSSecureTextFieldCell *cell=[[factory alloc] initTextCell:@""];
    [cell setEditable:YES];[cell setSelectable:YES];[cell setBezeled:YES];[cell setDrawsBackground:YES];
    [cell setScrollable:YES];[cell setAllowsUndo:YES];[cell setControlTint:NSBlueControlTint];
    [cell setFont:[NSFont systemFontOfSize:13]];
    [cell setStringValue:[@"" stringByPaddingToLength:count withString:@"q" startingAtIndex:0]];
    if (style>=0&&style<9) {
        int size=style%3;
        [cell setControlSize:size];
        [cell setFont:[NSFont systemFontOfSize:size==1?11:size==2?9:13]];
        if (style>=6) [cell setBezelStyle:NSTextFieldRoundedBezel];
    }
    if(style==9){[cell setBezeled:NO];[cell setBordered:YES];}
    if(style==10||style==11)[cell setBezeled:NO];
    if(style==11)[cell setDrawsBackground:NO];
    if(style==12)[cell setAlignment:NSCenterTextAlignment];
    if(style==13)[cell setAlignment:NSRightTextAlignment];
    if(style==14)[cell setTextColor:[NSColor colorWithDeviceRed:.2 green:.4 blue:.6 alpha:1]];
    if(style==15)[cell setBackgroundColor:[NSColor colorWithDeviceRed:.8 green:.6 blue:.4 alpha:1]];
    if(style==16||style==17)[cell setFont:[NSFont systemFontOfSize:17]];
    if(style==20)[cell setEnabled:NO];
    if(style==21)[cell setEditable:NO];
    if(style==22)[cell setEchosBullets:NO];
    [host setCell:cell];[cell release];[paper addSubview:host];
    [host setToolTip:@"Disposable secure cell"];[paper setNeedsDisplay:YES];[window display];
}
- (void)hostServices
{
    NSTextView *editor=(NSTextView *)[host currentEditor];
    NSPasteboard *p=[NSPasteboard pasteboardWithUniqueName];
    [editor selectAll:nil];
    BOOL noExport=editor && ![editor writeSelectionToPasteboard:p types:@[NSStringPboardType]]
      && ![[editor writablePasteboardTypes] count] && ![editor validRequestorForSendType:NSStringPboardType returnType:nil];
    NSUInteger length=[[editor string] length];
    [editor setMarkedText:@"temp" selectedRange:NSMakeRange(0,0)];
    BOOL masked=![editor hasMarkedText] && [[editor string] length]==length;
    [editor selectAll:nil]; [editor copy:nil];[editor cut:nil];
    BOOL blocked=[[editor string] length]==length&&![p stringForType:NSStringPboardType];
    NSMenu *menu=[editor menuForEvent:nil];BOOL copyDenied=NO,cutDenied=NO;
    for (NSMenuItem *item in [menu itemArray]) {
        if(sel_isEqual([item action],@selector(copy:)))copyDenied=![editor validateUserInterfaceItem:item];
        if(sel_isEqual([item action],@selector(cut:)))cutDenied=![editor validateUserInterfaceItem:item];
    }
    NativeSecureClientCell *custom=[[host cell] isKindOfClass:[NativeSecureClientCell class]]?[host cell]:nil;
    emit(@{@"event":@"host-services",@"blocked":@(blocked&&cutDenied&&copyDenied),@"masked":@(masked),
      @"private":@(noExport),@"overrides":@(!custom||(custom->setups==1&&custom->drawings>0&&[[editor textColor] isEqual:[NSColor blueColor]]))});
    [p releaseGlobally];
}
- (void)hostDone:(NSString *)route
{
    NSTextView *saved=(NSTextView *)[[host currentEditor] retain];
    NSClipView *clip=[(NSClipView *)[saved superview] retain];
    if([route isEqual:@"window"])[window endEditingFor:host];
    if([route isEqual:@"focus"])[window makeFirstResponder:sink];
    if([route isEqual:@"cell"])[[host cell] endEditing:saved];
    if([route isEqual:@"abort"])[host abortEditing];
    if([route isEqual:@"reuse"])[window makeFirstResponder:second];
    if([route isEqual:@"remove"])[host removeFromSuperview];
    if([route isEqual:@"replace"])[host setCell:[[[NSTextFieldCell alloc] initTextCell:@""] autorelease]];
    BOOL reused=[route isEqual:@"reuse"]&&[second currentEditor]==saved;
    BOOL transferred=reused && [saved delegate]==second && ![host currentEditor]
        && ![[saved string] length] && ![[saved undoManager] canUndo] && ![[saved undoManager] canRedo];
    if(reused)[window endEditingFor:second];
    BOOL done=saved&&![host currentEditor]&&![[saved string] length]&&![[saved undoManager] canUndo]&&![[saved undoManager] canRedo];
    emit(@{@"event":@"host-ended",@"route":route,@"cleared":@(done),@"reused":@(reused),@"transferred":@(transferred),
      @"detached":@(![saved superview]&&![saved delegate]&&![clip superview]&&![clip documentView]),@"responder":@([window firstResponder]==saved)});
    [clip release];
    [saved release];
}

- (void)handle:(NSString *)line
{
    if([line isEqual:@"state"]){[self state];return;}
    if([line hasPrefix:@"stock-"]){
        [window makeFirstResponder:sink];
        NSArray *a=[line componentsSeparatedByString:@" "];
        BOOL defaults=[a count]==1;
        int bezel=defaults?0:[a[3] intValue],ink=defaults?0:[a[5] intValue],fill=defaults?-1:[a[6] intValue];
        NSSecureTextFieldCell *cell=[field cell];
        [cell setControlSize:defaults?NSRegularControlSize:[a[2] intValue]];
        [cell setBezeled:bezel<2];
        if(bezel>=2)[cell setBordered:bezel==2];
        [cell setBezelStyle:bezel==1?NSTextFieldRoundedBezel:NSTextFieldSquareBezel];
        [cell setDrawsBackground:bezel!=4];
        [cell setTextColor:ink?deviceColor(ink):[NSColor blackColor]];
        [cell setBackgroundColor:fill<0?[NSColor whiteColor]:deviceColor(fill)];
        [cell setAlignment:defaults?NSLeftTextAlignment:([a[4] intValue]==1?NSCenterTextAlignment:
          [a[4] intValue]==2?NSRightTextAlignment:NSLeftTextAlignment)];
        customPoints=defaults?0:[a[1] intValue];
        if(defaults)[field setFont:[NSFont systemFontOfSize:13]];
    }
    else if([line hasPrefix:@"host "]) [self directHost:[line componentsSeparatedByString:@" "]];
    else if([line isEqual:@"host-select"]||[line isEqual:@"host-event"]||[line isEqual:@"host-nil"])
        [host start:![line isEqual:@"host-event"] editor:[line isEqual:@"host-nil"]?nil:
          [window fieldEditor:YES forObject:host] event:nil];
    else if([line isEqual:@"host-info"]){emit(@{@"event":@"host-info",@"host":[host report]});return;}
    else if([line isEqual:@"host-services"]){[self hostServices];return;}
    else if([line isEqual:@"host-hide"]){[window makeFirstResponder:sink];[host removeFromSuperview];
        [host release];host=nil;[field setHidden:NO];[window display];}
    else if([line hasPrefix:@"host-done-"]){[self hostDone:[line substringFromIndex:10]];return;}
    else if([line hasPrefix:@"config "]){[self configure:[line componentsSeparatedByString:@" "]];}
    else if([line isEqual:@"active"]){[other orderOut:nil];[window makeKeyAndOrderFront:nil];}
    else if([line isEqual:@"inactive"])[self inactive];
    else if([line isEqual:@"focus-sink"])[window makeFirstResponder:sink];
    else if([line isEqual:@"resize"])[field setFrameSize:NSMakeSize(225,24)];
    else if([line isEqual:@"echo-off"])[field setEchosBullets:NO];
    else if([line isEqual:@"echo-on"])[field setEchosBullets:YES];
    else if([line isEqual:@"focus-select"]){[window makeFirstResponder:field];[field selectText:nil];}
    else if([line isEqual:@"focus-end"]){[window makeFirstResponder:field];NSText *e=[field currentEditor];[e setSelectedRange:NSMakeRange([[e string] length],0)];}
    else if ([line isEqual:@"select-part"])[[field currentEditor] setSelectedRange:NSMakeRange(1,1)];
    else if ([line isEqual:@"caret-middle"])[[field currentEditor] setSelectedRange:NSMakeRange(1,0)];
    else if([line hasPrefix:@"set-"])[field setStringValue:[line substringFromIndex:4]];
    else if([line isEqual:@"ordinary-clipboard-check"]){emit(@{@"event":@"ordinary-clipboard",@"copied":@([[[NSPasteboard generalPasteboard] stringForType:NSStringPboardType] isEqual:@"x"])});}
    else if([line isEqual:@"clipboard-check"]){emit(@{@"event":@"clipboard",@"sentinel":@([[[NSPasteboard generalPasteboard] stringForType:NSStringPboardType] isEqual:@"public paste"]),@"primary":@([[[NSPasteboard pasteboardWithName:@"Selection"] stringForType:NSStringPboardType] isEqual:@"public primary"])});}
    else if([line isEqual:@"clipboard-seed"]){seedBoard([NSPasteboard generalPasteboard],@"public paste");seedBoard([NSPasteboard pasteboardWithName:@"Selection"],@"public primary");}
    else if([line isEqual:@"clipboard-restore"]){BOOL restored=[self restorePasteboard];emit(@{@"event":@"clipboard-restored",@"restored":@(restored)});}
    else if([line isEqual:@"hide-fixture"]){
        [window makeFirstResponder:window];
        seedBoard([NSPasteboard generalPasteboard],@"public paste");seedBoard([NSPasteboard pasteboardWithName:@"Selection"],@"public primary");
        [other orderOut:nil];[window orderOut:nil];emit(@{@"event":@"fixture-hidden"});
    }
    else if([line isEqual:@"show-fixture"]){
        [other orderOut:nil];[window makeKeyAndOrderFront:nil];[window makeFirstResponder:window];emit(@{@"event":@"fixture-visible"});
    }
    else if([line isEqual:@"archives"])[self archives];
    else if([line isEqual:@"show-archive"])[self showArchive];
    else if([line isEqual:@"hide-archive"])[self hideArchive];
    else if([line isEqual:@"services"])[self nativeServices];
    else if([line isEqual:@"kill-ring"])[self killRing];
    else if([line isEqual:@"reenter-end"]){
        reenterAction=YES;[[field cell] setSendsActionOnEndEditing:YES];
        [window endEditingFor:field];[[field cell] setSendsActionOnEndEditing:NO];reenterAction=NO;
    }
    else if([line hasPrefix:@"finish-"])[self finishEditor:[line substringFromIndex:7]];
    else if([line isEqual:@"quit"]){[self hideArchive];[self restorePasteboard];[NSApp stop:nil];return;}
    [field setNeedsDisplay:YES];[window displayIfNeeded];[window flushWindow];
}
- (BOOL)restorePasteboard
{
    if(!generalBefore)return YES;
    NSPasteboard *general=[NSPasteboard generalPasteboard],*selection=[NSPasteboard pasteboardWithName:@"Selection"];
    BOOL generalRestored=restoreBoard(general,generalBefore);
    BOOL selectionRestored=restoreBoard(selection,selectionBefore);
    BOOL restored=generalRestored&&selectionRestored;
    if(!restored)return NO;
    [generalBefore release];generalBefore=nil;[selectionBefore release];selectionBefore=nil;
    return YES;
}
- (void)poll:(NSTimer *)timer
{
    char buffer[2048];ssize_t count=read(STDIN_FILENO,buffer,sizeof(buffer));
    if(count==0){[self restorePasteboard];[NSApp stop:nil];return;}if(count>0)[input appendBytes:buffer length:count];
    while(input.length){const char *bytes=input.bytes,*end=memchr(bytes,'\n',input.length);if(!end)break;
        NSUInteger n=end-bytes;NSString *line=[[[NSString alloc] initWithBytes:bytes length:n encoding:NSUTF8StringEncoding] autorelease];
        [input replaceBytesInRange:NSMakeRange(0,n+1) withBytes:NULL length:0];[self handle:line];}
}
- (void)open
{
    generalBefore=[saveBoard([NSPasteboard generalPasteboard]) retain];selectionBefore=[saveBoard([NSPasteboard pasteboardWithName:@"Selection"]) retain];
    NSSize size=NSMakeSize(530,156);window=[[NSWindow alloc] initWithContentRect:NSMakeRect(0,0,size.width,size.height)
        styleMask:NSTitledWindowMask|NSClosableWindowMask backing:NSBackingStoreBuffered defer:NO];
    [window setTitle:@"Secure Field Qualification GNUstep"];[window setDelegate:self];[window setReleasedWhenClosed:NO];
    paper=[[[SecurePaper alloc] initWithFrame:NSMakeRect(0,0,size.width,size.height)] autorelease];[paper setPaper:[NSColor colorWithDeviceWhite:236./255 alpha:1]];[window setContentView:paper];
    field=[[NSSecureTextField alloc] initWithFrame:NSMakeRect(28,40,160,22)];[field setToolTip:@"Qualification password field"];
    [field setFont:[NSFont systemFontOfSize:13]];[field setBezeled:YES];[[field cell] setScrollable:YES];[[field cell] setAllowsUndo:YES];[[field cell] setSendsActionOnEndEditing:NO];
    [field setDelegate:self];[field setTarget:self];[field setAction:@selector(action:)];[paper addSubview:field];
    sink=[[NSTextField alloc] initWithFrame:NSMakeRect(28,108,160,22)];[sink setToolTip:@"Other field"];[paper addSubview:sink];
    second=[[NSSecureTextField alloc] initWithFrame:NSMakeRect(278,108,160,22)];[second setToolTip:@"Second password field"];
    [second setFont:[NSFont systemFontOfSize:13]];[[second cell] setAllowsUndo:YES];[[second cell] setSendsActionOnEndEditing:NO];[paper addSubview:second];
    [field setNextKeyView:sink];[sink setNextKeyView:field];
    other=[[NSWindow alloc] initWithContentRect:NSMakeRect(0,0,100,28) styleMask:NSTitledWindowMask backing:NSBackingStoreBuffered defer:NO];[other setTitle:@"Inactive field target"];
    input=[NSMutableData new];fcntl(STDIN_FILENO,F_SETFL,fcntl(STDIN_FILENO,F_GETFL)|O_NONBLOCK);
    [NSTimer scheduledTimerWithTimeInterval:.02 target:self selector:@selector(poll:) userInfo:nil repeats:YES];
    [window center];[window makeKeyAndOrderFront:nil];[window makeFirstResponder:sink];
}
- (void)windowWillClose:(NSNotification *)note{[self restorePasteboard];[NSApp stop:nil];}
@end

int main(void)
{
    NSAutoreleasePool *pool=[NSAutoreleasePool new];[SecureApplication sharedApplication];
    NSMenu *main=[[NSMenu alloc] initWithTitle:@"Secure Field Qualification"];
    id<NSMenuItem> item=[main addItemWithTitle:@"Edit" action:NULL keyEquivalent:@""];NSMenu *edit=[[NSMenu alloc] initWithTitle:@"Edit"];[main setSubmenu:edit forItem:item];[edit setAutoenablesItems:YES];
    for(NSArray *entry in @[@[@"Undo",@"undo:",@"z"],@[@"Cut",@"cut:",@"x"],@[@"Copy",@"copy:",@"c"],@[@"Paste",@"paste:",@"v"],@[@"Select All",@"selectAll:",@"a"]])
        [edit addItemWithTitle:entry[0] action:NSSelectorFromString(entry[1]) keyEquivalent:entry[2]];
    [NSApp setMainMenu:main];SecureProbe *probe=[SecureProbe new];[probe open];[NSApp run];[pool drain];return 0;
}
