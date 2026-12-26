#import <AppKit/AppKit.h>
#import <Foundation/Foundation.h>
#include <fcntl.h>
#include <unistd.h>
#include <string.h>
#import <objc/runtime.h>

@interface NSTokenFieldCell (TokenQualification)
- (NSRect)nxsTokenRectAtCharacterIndex:(NSUInteger)index inBounds:(NSRect)bounds;
- (NSUInteger)nxsHoveredToken;
@end

@interface NSTextView (TokenQualificationHover)
- (NSUInteger)hoverIndex;
@end
@interface NSTextView (TokenQualificationCaret)
- (NSRect)nxsTokenCaretRectInField:(NSView *)field;
@end
@interface NSObject (TokenQualificationAX)
- (NSString *)accessibilityRole;
- (NSString *)accessibilityValue;
- (NSArray *)accessibilityChildren;
- (NSRange)accessibilitySelectedTextRange;
@end

static void emit(NSDictionary *row)
{
    NSData *json=[NSJSONSerialization dataWithJSONObject:row options:0 error:NULL];
    if(!json) { fprintf(stderr,"Unable to encode fixture observation\n"); abort(); }
    fwrite([json bytes],1,[json length],stdout);fputc('\n',stdout);fflush(stdout);
}
static NSArray *rectArray(NSRect r) {return @[@(r.origin.x),@(r.origin.y),@(r.size.width),@(r.size.height)];}
static NSArray *sizeArray(NSSize s) {return @[@(s.width),@(s.height)];}
static NSTableView *completionTable(NSView *view)
{
    if([view isKindOfClass:[NSTableView class]])return (NSTableView *)view;
    for(NSView *child in [view subviews]){
        NSTableView *table=completionTable(child);if(table)return table;
    }
    return nil;
}
@interface TokenQualifiedValue : NSObject <NSCoding>
{
    NSString *_label;
}
- (id)initWithLabel:(NSString *)value;
- (NSString *)label;
@end
@implementation TokenQualifiedValue
- (id)initWithLabel:(NSString *)value {if((self=[super init]))_label=[value copy];return self;}
- (void)dealloc {[_label release];[super dealloc];}
- (NSString *)label {return _label;}
- (NSString *)description {return _label;}
- (BOOL)isEqual:(id)object {return [object isKindOfClass:[TokenQualifiedValue class]]&&[_label isEqual:[object label]];}
- (NSUInteger)hash {return [_label hash];}
- (void)encodeWithCoder:(NSCoder *)coder
{
    if([coder allowsKeyedCoding])[coder encodeObject:_label forKey:@"label"];
    else [coder encodeObject:_label];
}
- (id)initWithCoder:(NSCoder *)coder
{
    return [self initWithLabel:[coder allowsKeyedCoding]?[coder decodeObjectForKey:@"label"]:[coder decodeObject]];
}
@end
static NSString *label(id object)
{
    return [object isKindOfClass:[NSDictionary class]]?[object objectForKey:@"label"]:([object isKindOfClass:[NSString class]]?object:[object description]);
}
static id qualifiedValue(id object)
{
    return [object isKindOfClass:[TokenQualifiedValue class]]?@{@"label":[object label],@"kind":@"Coded"}:object;
}
static NSArray *qualifiedValues(NSArray *objects)
{
    if(objects&&![objects isKindOfClass:[NSArray class]])return @[qualifiedValue(objects)];
    NSMutableArray *values=[NSMutableArray array];
    for(id object in objects)[values addObject:qualifiedValue(object)];
    return values;
}

@interface TokenPaper : NSView { NSColor *paper; }
- (void)setPaper:(NSColor *)color;
@end
@implementation TokenPaper
- (BOOL)isFlipped {return YES;}
- (BOOL)isOpaque {return YES;}
- (void)setPaper:(NSColor *)color {[paper release];paper=[color retain];[self setNeedsDisplay:YES];}
- (void)drawRect:(NSRect)rect
{
    [(paper?:[NSColor colorWithDeviceWhite:236./255 alpha:1]) set];NSRectFill(rect);
}
- (void)dealloc {[paper release];[super dealloc];}
@end

@interface TokenApplication : NSApplication
@end
@implementation TokenApplication
- (void)sendEvent:(NSEvent *)event
{
    if([event type]==NSKeyDown||[event type]==NSFlagsChanged)
        emit(@{@"event":@"key",@"code":@([event keyCode]),@"flags":@([event modifierFlags]),
          @"characters":[event characters]?:@""});
    [super sendEvent:event];
}
@end

@interface TokenProbe : NSObject <NSWindowDelegate,NSTextFieldDelegate> {
    NSWindow *window,*other;
    TokenPaper *paper;
    NSTokenField *field,*peer;
    NSTextField *sink;
    NSMenu *tokenMenu,*contextMenu;
    NSMutableData *input;
    BOOL menus,completing,nestedCompletions,longCompletions,repeatedCompletions,editing,represented,paste,rejectBeginEditing,reenterEditing;
    BOOL reenterPasteRead,reenterPasteWrite;
    NSUInteger actions,changes,menuActions;
}
@end
@implementation TokenProbe
- (BOOL)respondsToSelector:(SEL)selector
{
    if(sel_isEqual(selector,@selector(tokenField:completionsForSubstring:indexOfToken:indexOfSelectedItem:)))return completing;
    if(sel_isEqual(selector,@selector(tokenField:writeRepresentedObjects:toPasteboard:))||
       sel_isEqual(selector,@selector(tokenField:readFromPasteboard:)))return paste;
    return [super respondsToSelector:selector];
}
- (NSString *)tokenField:(NSTokenField *)sender displayStringForRepresentedObject:(id)object
{
    NSString *text=label(object);
    if([text hasPrefix:@"@blank"])return @"    ";
    if([text hasSuffix:@"Menu"])return [text substringToIndex:[text length]-4];
    return text;
}
- (NSString *)tokenField:(NSTokenField *)sender editingStringForRepresentedObject:(id)object
{
    emit(@{@"event":@"editing",@"sender":@(sender==field),@"object":qualifiedValue(object)});
    return editing?label(object):nil;
}
- (id)tokenField:(NSTokenField *)sender representedObjectForEditingString:(NSString *)string
{
    emit(@{@"event":@"represented",@"sender":@(sender==field),@"string":string});
    if([string isEqual:@"Unmapped"])return nil;
    return represented?@{@"label":string,@"kind":@"Qualified"}:string;
}
- (NSArray *)tokenField:(NSTokenField *)sender shouldAddObjects:(NSArray *)objects atIndex:(NSUInteger)index
{
    emit(@{@"event":@"add",@"sender":@(sender==field),@"objects":qualifiedValues(objects),@"index":@(index)});
    NSMutableArray *accepted=[NSMutableArray array];
    for(id object in objects)if(![label(object) isEqual:@"Reject"])[accepted addObject:object];
    return accepted;
}
- (NSTokenStyle)tokenField:(NSTokenField *)sender styleForRepresentedObject:(id)object
{
    NSTokenStyle style=[label(object) hasPrefix:@"raw"]?NSPlainTextTokenStyle:[sender tokenStyle];
    emit(@{@"event":@"token-style",@"sender":@(sender==field),@"object":qualifiedValue(object)?:[NSNull null],@"style":@(style)});
    return style;
}
- (BOOL)tokenField:(NSTokenField *)sender hasMenuForRepresentedObject:(id)object
{
    return menus&&[label(object) hasSuffix:@"Menu"];
}
- (NSMenu *)tokenField:(NSTokenField *)sender menuForRepresentedObject:(id)object
{
    emit(@{@"event":@"token-menu",@"sender":@(sender==field),@"object":qualifiedValue(object)});
    return tokenMenu;
}
- (NSArray *)tokenField:(NSTokenField *)sender completionsForSubstring:(NSString *)substring
    indexOfToken:(NSInteger)index indexOfSelectedItem:(NSInteger *)selected
{
    if(!completing)return nil;
    if(selected)*selected=1;
    emit(@{@"event":@"completion",@"sender":@(sender==field),@"partial":substring,
      @"index":@(index),@"selection":@(selected?*selected:-1)});
    if(![[substring lowercaseString] hasPrefix:@"a"])return @[];
    if(repeatedCompletions){
        NSArray *captions=@[@"Alpha",@"Alpine",@"Albatross"];
        NSMutableArray *items=[NSMutableArray array];
        for(NSUInteger i=0;i<24;i++)[items addObject:captions[i%3]];
        return items;
    }
    if(longCompletions){
        NSMutableArray *items=[NSMutableArray array];
        for(NSUInteger i=0;i<24;i++)[items addObject:i==21?
           [@"Alpha " stringByPaddingToLength:100 withString:@"completion " startingAtIndex:0]:
           [NSString stringWithFormat:@"Alpha %02lu",(unsigned long)i]];
        return items;
    }
    return nestedCompletions?@[@[@"Alpha",@"First"],@[@"Alpine",@"Second"],@"Albatross"]:
      @[@"Alpha",@"Alpine",@"Albatross"];
}
- (BOOL)tokenField:(NSTokenField *)sender writeRepresentedObjects:(NSArray *)objects toPasteboard:(NSPasteboard *)board
{
    if(!paste)return NO;
    emit(@{@"event":@"write",@"sender":@(sender==field),@"objects":qualifiedValues(objects),@"types":[board types]?:@[],
      @"defaultString":[board stringForType:NSStringPboardType]?:[NSNull null],
      @"defaultArchiveBytes":@([[board dataForType:@"NSTokenFieldPboardType"] length])});
    [board addTypes:@[@"org.nextspace.qualification.tokens"] owner:nil];
    BOOL written=[board setPropertyList:objects forType:@"org.nextspace.qualification.tokens"];
    if(sender==field&&reenterPasteWrite){
        reenterPasteWrite=NO;
        [peer setObjectValue:@[@"Destination"]];
        [window makeFirstResponder:peer];
        [[peer currentEditor] setSelectedRange:NSMakeRange(0,1)];
    }
    return written;
}
- (NSArray *)tokenField:(NSTokenField *)sender readFromPasteboard:(NSPasteboard *)board
{
    if(!paste)return nil;
    emit(@{@"event":@"read",@"sender":@(sender==field),@"types":[board types]?:@[]});
    if(sender==field&&reenterPasteRead){
        reenterPasteRead=NO;
        [peer setObjectValue:@[@"Destination"]];
        [window makeFirstResponder:peer];
        [[peer currentEditor] setSelectedRange:NSMakeRange(0,1)];
    }
    return [board propertyListForType:@"org.nextspace.qualification.tokens"];
}
- (void)menuChoice:(id)sender
{
    menuActions++;emit(@{@"event":@"menu-choice",@"title":[sender title],@"count":@(menuActions)});
}
- (void)action:(id)sender
{
    actions++;emit(@{@"event":@"action",@"sender":@(sender==field),@"objects":qualifiedValues([sender objectValue]),@"count":@(actions)});
}
- (void)controlTextDidChange:(NSNotification *)note
{
    changes++;
    NSTokenField *sender=[note object];
    emit(@{@"event":@"change",@"sender":@(sender==field),@"objects":qualifiedValues([sender objectValue]),@"count":@(changes)});
}
- (BOOL)control:(NSControl *)sender textShouldBeginEditing:(NSText *)editor
{
    if(sender==field&&rejectBeginEditing){emit(@{@"event":@"editing-denied"});return NO;}
    return YES;
}
- (void)controlTextDidBeginEditing:(NSNotification *)note
{
    emit(@{@"event":@"begin",@"sender":@([note object]==field)});
}
- (void)controlTextDidEndEditing:(NSNotification *)note
{
    emit(@{@"event":@"end",@"sender":@([note object]==field)});
    if(reenterEditing&&[note object]==field){
        reenterEditing=NO;
        [peer setObjectValue:@[@"Destination"]];
        [window makeFirstResponder:peer];
    }
}

- (NSDictionary *)info:(NSTokenField *)control
{
    NSRect r=[control frame];NSTextView *editor=(NSTextView *)[control currentEditor];
    NSTokenFieldCell *cell=[control cell];NSAttributedString *content=editor?[editor textStorage]:[control attributedStringValue];
    NSRange selection=editor?[editor selectedRange]:NSMakeRange(0,0);
    NSUInteger hover=editor&&[editor respondsToSelector:@selector(hoverIndex)]?[editor hoverIndex]:[cell nxsHoveredToken];
    NSMutableArray *attachments=[NSMutableArray array];
    for(NSUInteger index=0;index<[content length];index++){
        NSTextAttachment *attachment=[content attribute:NSAttachmentAttributeName atIndex:index effectiveRange:NULL];
        if(!attachment)continue;
        id<NSTextAttachmentCell> token=[attachment attachmentCell];
        NSRect local=[cell nxsTokenRectAtCharacterIndex:index inBounds:[control bounds]];
        NSRect rect=[paper convertRect:local fromView:control];
        NSPoint baseline=[token cellBaselineOffset];
        [attachments addObject:@{@"index":@(index),@"x":@(rect.origin.x),@"y":@(rect.origin.y),
           @"w":@(rect.size.width),@"h":@(rect.size.height),@"natural":sizeArray([token cellSize]),
           @"baseline":@[@(baseline.x),@(baseline.y)]}];
    }
    NSCharacterSet *separators=[control tokenizingCharacterSet];
    NSArray *objects=[control objectValue]?:@[];
    NSMutableArray *identities=[NSMutableArray array],*classes=[NSMutableArray array];
    for(id object in objects){[identities addObject:[NSString stringWithFormat:@"%p",object]];
        [classes addObject:NSStringFromClass([object class])];}
    return @{@"x":@(r.origin.x),@"y":@(r.origin.y),@"w":@(r.size.width),@"h":@(r.size.height),
      @"focused":@(editor!=nil),@"enabled":@([control isEnabled]),@"editable":@([control isEditable]),
      @"value":qualifiedValues(objects),@"objectIdentities":identities,@"objectClasses":classes,@"raw":[content string]?:@"",
      @"selection":@[@(selection.location),@(selection.length)],@"attachments":attachments,
      @"hovered":hover==NSNotFound?[NSNull null]:@(hover),
      @"style":@([control tokenStyle]),@"delay":@([control completionDelay]),
      @"comma":@([separators characterIsMember:',']),@"semicolon":@([separators characterIsMember:';']),
      @"clip":rectArray(editor?[[editor superview] frame]:NSZeroRect),
      @"titleRect":rectArray([cell titleRectForBounds:[control bounds]]),
      @"identity":[NSString stringWithFormat:@"%p",control],
      @"canUndo":@(editor&&[[editor undoManager] canUndo]),
      @"editorClass":editor?NSStringFromClass([editor class]):@"",
      @"editorIdentity":editor?[NSString stringWithFormat:@"%p",editor]:@"",
      @"windowOwnsEditor":@(editor&&[[control window] fieldEditor:NO forObject:control]==editor),
      @"caret":rectArray(editor&&[editor respondsToSelector:@selector(nxsTokenCaretRectInField:)]?
          [editor nxsTokenCaretRectInField:control]:NSZeroRect),
      @"font":[[control font] fontName]?:@"",
      @"axRole":[control respondsToSelector:@selector(accessibilityRole)]?([control accessibilityRole]?:@""):@"",
      @"axChildren":[control respondsToSelector:@selector(accessibilityChildren)]?@([[control accessibilityChildren] count]):@0};
}
- (void)state
{
    emit(@{@"event":@"state",@"field":[self info:field],@"peer":[self info:peer],
        @"first":@([window firstResponder]==[sink currentEditor]),
        @"active":@([window isKeyWindow]),@"actions":@(actions),@"changes":@(changes),@"menuActions":@(menuActions),
        @"identity":[NSString stringWithFormat:@"%p",window]});
}
- (void)setCompletionCaptureAlpha:(CGFloat)alpha
{
    for(NSWindow *popup in [NSApp windows]){
        if(popup==window||popup==other||![popup isVisible]||!completionTable([popup contentView]))continue;
        [popup setAlphaValue:alpha];
        emit(@{@"event":@"completion-alpha",@"available":@YES,@"alpha":@([popup alphaValue])});
        return;
    }
    emit(@{@"event":@"completion-alpha",@"available":@NO});
}
- (void)completionGeometry
{
    for(NSWindow *popup in [NSApp windows]){
        if(popup==window||popup==other||![popup isVisible])continue;
        NSTableView *table=completionTable([popup contentView]);if(!table)continue;
        NSTableColumn *column=[[table tableColumns] firstObject];
        NSRect frame=[popup frame];frame=[window convertRectFromScreen:frame];
        frame=[paper convertRect:frame fromView:nil];
        NSScrollView *scroll=[table enclosingScrollView];
        NSRect panel=[popup convertRectToScreen:[scroll convertRect:[scroll bounds] toView:nil]];
        panel=[paper convertRect:[window convertRectFromScreen:panel] fromView:nil];
        NSScroller *scroller=[scroll verticalScroller];
        NSClipView *clip=[scroll contentView];
        NSRect viewport=[popup convertRectToScreen:[clip convertRect:[clip bounds] toView:nil]];
        viewport=[paper convertRect:[window convertRectFromScreen:viewport] fromView:nil];
        viewport.origin.x-=panel.origin.x;viewport.origin.y-=panel.origin.y;
        NSRect mappedLane=NSZeroRect;
        if(scroller){
            mappedLane=[popup convertRectToScreen:[scroller convertRect:[scroller bounds] toView:nil]];
            mappedLane=[paper convertRect:[window convertRectFromScreen:mappedLane] fromView:nil];
            mappedLane.origin.x-=panel.origin.x;mappedLane.origin.y-=panel.origin.y;
        }
        NSRect lane=scroller?[scroller frame]:NSZeroRect;
        NSDictionary *laneGeometry=@{@"frame":rectArray(lane),@"enabled":@([scroller isEnabled]),
           @"flipped":@([scroller isFlipped]),@"value":@([scroller floatValue]),
           @"proportion":@([scroller knobProportion]),
           @"slot":rectArray(scroller?[scroller rectForPart:NSScrollerKnobSlot]:NSZeroRect),
           @"knob":rectArray(scroller?[scroller rectForPart:NSScrollerKnob]:NSZeroRect),
           @"decrement":rectArray(scroller?[scroller rectForPart:NSScrollerDecrementLine]:NSZeroRect),
           @"increment":rectArray(scroller?[scroller rectForPart:NSScrollerIncrementLine]:NSZeroRect)};
        emit(@{@"event":@"completion-geometry",@"available":@YES,@"frame":rectArray(frame),
          @"panel":rectArray(panel),@"visible":rectArray([table visibleRect]),
          @"alpha":@([popup alphaValue]),@"shadow":@([popup hasShadow]),@"rows":@([table numberOfRows]),
          @"columns":@([[table tableColumns] count]),@"row_height":@([table rowHeight]),
          @"spacing":sizeArray([table intercellSpacing]),@"selected":@([table selectedRow]),
          @"vertical_scroller":@([[table enclosingScrollView] hasVerticalScroller]),
          @"font_points":@([[[column dataCell] font] pointSize]),@"column_width":@([column width]),
          @"first_row":rectArray([table rectOfRow:0]),@"first_cell":rectArray([table frameOfCellAtColumn:0 row:0]),
          @"scroller":laneGeometry,@"viewport":rectArray(viewport),@"lane_frame":rectArray(mappedLane),
          @"title_rect":rectArray([[column dataCell] titleRectForBounds:[table frameOfCellAtColumn:0 row:0]])});
        return;
    }
    emit(@{@"event":@"completion-geometry",@"available":@NO});
}
- (NSArray *)population:(int)kind
{
    switch(kind){
        case 1:return @[@"@blankMenu"];
        case 2:return @[@"AlphaMenu"];
        case 3:return @[@"@blankOneMenu",@"@blankTwoMenu",@"@blankThreeMenu"];
        case 4:return @[@"AlphaMenu",@"Beta",@"Gamma"];
        case 5:return @[@"rawOne",@"rawTwo",@"Beta"];
        case 6:return @[@{@"label":@"Alpha",@"kind":@"Qualified"},@{@"label":@"Beta",@"kind":@"Qualified"}];
        case 7:return @[[[[TokenQualifiedValue alloc] initWithLabel:@"Alpha"] autorelease],
                        [[[TokenQualifiedValue alloc] initWithLabel:@"Beta"] autorelease]];
        case 8:return @[@"Beta"];
        case 9:return @[@"Gamma"];
        case 10:return @[@"Alpine"];
        case 11:return @[@"Albatross"];
        case 12:return @[@"Quito 17"];
        case 13:return @[@"Québec 42"];
        case 14:return @[@"München & Co."];
        default:return @[];
    }
}
- (void)configureWidth:(int)width height:(int)height size:(int)size enabled:(BOOL)enabled
    editable:(BOOL)editable tint:(int)tint style:(int)style population:(int)population menus:(BOOL)hasMenu
{
    reenterEditing=NO;reenterPasteRead=NO;reenterPasteWrite=NO;
    [window makeFirstResponder:sink];[field abortEditing];
    menus=hasMenu;editing=NO;completing=NO;nestedCompletions=NO;longCompletions=NO;repeatedCompletions=NO;represented=NO;paste=NO;rejectBeginEditing=NO;
    [field setEnabled:YES];[field setEditable:YES];[field setSelectable:YES];
    [[field cell] setControlSize:size];[field setFont:[NSFont systemFontOfSize:(size==0?13:size==1?11:9)]];
    [field setBezeled:YES];[field setBezelStyle:NSTextFieldSquareBezel];[field setDrawsBackground:YES];
    [field setBackgroundColor:[NSColor whiteColor]];[field setTextColor:[NSColor blackColor]];
    [field setFrame:NSMakeRect(32,36,width,height)];
    [[field cell] setControlTint:tint==6?NSGraphiteControlTint:NSBlueControlTint];
    [field setFocusRingType:NSFocusRingTypeDefault];[[field cell] setFocusRingType:NSFocusRingTypeDefault];
    [field setCompletionDelay:0];[field setTokenizingCharacterSet:[NSTokenField defaultTokenizingCharacterSet]];
    [field setTokenStyle:style];[field setObjectValue:[self population:population]];
    [field setEnabled:enabled];[field setEditable:editable];[field setSelectable:enabled];
    [field setMenu:nil];[peer setObjectValue:@[]];
}
- (void)handle:(NSString *)line
{
    if([line isEqual:@"state"]){[self state];return;}
    if([line isEqual:@"completion-geometry"]){[self completionGeometry];return;}
    if([line isEqual:@"completion-capture-backdrop"]){[self setCompletionCaptureAlpha:0.];return;}
    if([line isEqual:@"completion-capture-restore"]){[self setCompletionCaptureAlpha:.88];return;}
    if([line hasPrefix:@"configure "]){
        int w,h,size,enabled,editable,tint,style,population,hasMenu;
        if(sscanf([line UTF8String],"configure %d %d %d %d %d %d %d %d %d",&w,&h,&size,&enabled,&editable,&tint,&style,&population,&hasMenu)!=9)
            abort();
        [self configureWidth:w height:h size:size enabled:enabled editable:editable tint:tint style:style population:population menus:hasMenu];
    }
    else if([line isEqual:@"focus-sink"])[window makeFirstResponder:sink];
    else if([line isEqual:@"focus-field"])[window makeFirstResponder:field];
    else if([line isEqual:@"focus-peer"])[window makeFirstResponder:peer];
    else if([line isEqual:@"end-editor-reenter"]){reenterEditing=YES;[window endEditingFor:nil];}
    else if([line isEqual:@"paste-read-reenter"]){paste=YES;reenterPasteRead=YES;}
    else if([line isEqual:@"paste-write-reenter"]){paste=YES;reenterPasteWrite=YES;}
    else if([line isEqual:@"inactive"])[other makeKeyAndOrderFront:nil];
    else if([line isEqual:@"active"]){[other orderOut:nil];[window makeKeyAndOrderFront:nil];}
    else if([line isEqual:@"completion"]){completing=YES;[field setCompletionDelay:0];}
    else if([line isEqual:@"completion-delay"]){completing=YES;[field setCompletionDelay:.35];}
    else if([line isEqual:@"completion-optics"]){completing=YES;[field setCompletionDelay:1.0];}
    else if([line isEqual:@"completion-long-optics"]){completing=YES;repeatedCompletions=YES;[field setCompletionDelay:1.0];}
    else if([line isEqual:@"completion-disabled"]){completing=YES;[field setCompletionDelay:-1];}
    else if([line isEqual:@"completion-nested"]){completing=YES;nestedCompletions=YES;[field setCompletionDelay:0];}
    else if([line isEqual:@"completion-long"]){completing=YES;longCompletions=YES;[field setCompletionDelay:0];}
    else if([line isEqual:@"completion-off"]){completing=NO;[field setCompletionDelay:-1];}
    else if([line isEqual:@"editing"])editing=YES;
    else if([line isEqual:@"reject-begin-editing"])rejectBeginEditing=YES;
    else if([line isEqual:@"allow-begin-editing"])rejectBeginEditing=NO;
    else if([line isEqual:@"represented"])represented=YES;
    else if([line isEqual:@"custom-paste"])paste=YES;
    else if([line isEqual:@"custom-context"])[field setMenu:contextMenu];
    else if([line isEqual:@"stock-context"])[field setMenu:nil];
    else if([line isEqual:@"paper-colored"])[paper setPaper:[NSColor colorWithDeviceRed:64./255 green:96./255 blue:128./255 alpha:1]];
    else if([line isEqual:@"paper-standard"])[paper setPaper:nil];
    else if([line isEqual:@"semicolon"])[field setTokenizingCharacterSet:[NSCharacterSet characterSetWithCharactersInString:@";"]];
    else if([line isEqual:@"narrow"])[field setFrameSize:NSMakeSize(94,54)];
    else if([line isEqual:@"clipped"])[field setFrameSize:NSMakeSize(94,22)];
    else if([line isEqual:@"wide"])[field setFrameSize:NSMakeSize(300,54)];
    else if([line isEqual:@"clear"])[field setObjectValue:@[]];
    else if([line isEqual:@"peer-reset"])[peer setObjectValue:@[]];
    else if([line isEqual:@"populated"])[field setObjectValue:[self population:4]];
    else if([line isEqual:@"defaults"]){
        NSTokenFieldCell *cell=[[[NSTokenFieldCell alloc] init] autorelease];
        emit(@{@"event":@"defaults",@"style":@([cell tokenStyle]),@"delay":@([cell completionDelay]),
          @"comma":@([[cell tokenizingCharacterSet] characterIsMember:',']),@"fontSize":@([[cell font] pointSize]),
          @"allowsEditingTextAttributes":@([cell allowsEditingTextAttributes])});
    }
    else if([line isEqual:@"fresh-styles"]){
        NSTokenField *plain=[[[NSTokenField alloc] initWithFrame:NSMakeRect(0,0,160,22)] autorelease];
        [plain setDelegate:self];[plain setTokenStyle:NSPlainTextTokenStyle];
        [plain setObjectValue:@[@"rawOne",@"rawTwo"]];
        NSTokenField *mixed=[[[NSTokenField alloc] initWithFrame:NSMakeRect(0,0,160,22)] autorelease];
        [mixed setDelegate:self];[mixed setObjectValue:@[@"rawOne",@"rawTwo",@"Beta"]];
        emit(@{@"event":@"fresh-styles",@"plainRaw":[plain stringValue],@"plainValues":qualifiedValues([plain objectValue]),
               @"mixedRaw":[mixed stringValue],@"mixedValues":qualifiedValues([mixed objectValue])});
    }
    else if([line isEqual:@"encoded-values"]){
        // Exercise the stock coder and copy paths without changing the live field.
        NSTokenFieldCell *copy=nil;
        @try {
            NSTokenFieldCell *cell=[field cell];
            copy=[cell copy];
            NSData *archive=[NSKeyedArchiver archivedDataWithRootObject:cell];
            NSTokenFieldCell *restored=[NSKeyedUnarchiver unarchiveObjectWithData:archive];
            NSTokenField *legacy=[[[NSTokenField alloc] initWithFrame:NSMakeRect(0,0,120,22)] autorelease];
            NSTextFieldCell *old=[[[NSTextFieldCell alloc] initTextCell:@"legacy text"] autorelease];
            [old setControlSize:NSSmallControlSize];[old setFont:[NSFont systemFontOfSize:11]];
            [old setPlaceholderString:@"Archived hint"];[old setTag:37];[old setSendsActionOnEndEditing:YES];
            [legacy setCell:old];
            NSData *legacyArchive=[NSKeyedArchiver archivedDataWithRootObject:legacy];
            NSTokenField *migrated=[NSKeyedUnarchiver unarchiveObjectWithData:legacyArchive];
            NSTokenFieldCell *migratedCell=[migrated cell];
            NSDictionary *legacyState=@{@"cell":NSStringFromClass([migratedCell class]),
              @"value":[migrated objectValue]?:@[],@"size":@([migratedCell controlSize]),
              @"font":@([[migratedCell font] pointSize]),@"tag":@([migratedCell tag]),
              @"placeholder":[migratedCell placeholderString]?:@"",@"imports":@([migratedCell importsGraphics]),
              @"endAction":@([migratedCell sendsActionOnEndEditing]),
              @"stringDrag":@([[migrated registeredDraggedTypes] containsObject:NSStringPboardType])};
            emit(@{@"event":@"encoding",@"copy":[copy objectValue]?:@[],@"decoded":[restored objectValue]?:@[],
               @"style":@([restored tokenStyle]),@"delay":@([restored completionDelay]),@"legacy":legacyState});
        } @catch(NSException *error) {
            emit(@{@"event":@"encoding",@"error":[error reason]?:@"Archive failed"});
        } @finally { [copy release]; }
    }
    else if([line hasPrefix:@"value-"])[field setStringValue:[line substringFromIndex:6]];
    else if([line hasPrefix:@"select "]){
        NSUInteger start,length;
        if(sscanf([line UTF8String],"select %lu %lu",&start,&length)==2)
            [(NSTextView *)[field currentEditor] setSelectedRange:NSMakeRange(start,length)];
    }
    else if([line isEqual:@"quit"])[NSApp stop:nil];
    [field setNeedsDisplay:YES];[peer setNeedsDisplay:YES];[window displayIfNeeded];[window flushWindow];
}
- (void)poll:(NSTimer *)timer
{
    char buffer[4096];ssize_t count=read(STDIN_FILENO,buffer,sizeof(buffer));
    if(count==0){[NSApp stop:nil];return;}if(count>0)[input appendBytes:buffer length:count];
    while(input.length){
        const char *bytes=input.bytes,*end=memchr(bytes,'\n',input.length);if(!end)break;
        NSUInteger n=end-bytes;
        NSString *line=[[[NSString alloc] initWithBytes:bytes length:n encoding:NSUTF8StringEncoding] autorelease];
        [input replaceBytesInRange:NSMakeRange(0,n+1) withBytes:NULL length:0];[self handle:line];
    }
}
- (void)open
{
    NSSize size=NSMakeSize(450,235);
    window=[[NSWindow alloc] initWithContentRect:NSMakeRect(0,0,size.width,size.height)
       styleMask:NSTitledWindowMask|NSClosableWindowMask|NSResizableWindowMask backing:NSBackingStoreBuffered defer:NO];
    [window setTitle:@"Token Field Qualification GNUstep"];[window setDelegate:self];
    paper=[[[TokenPaper alloc] initWithFrame:NSMakeRect(0,0,size.width,size.height)] autorelease];[window setContentView:paper];
    field=[[NSTokenField alloc] initWithFrame:NSMakeRect(32,36,132,22)];
    [field setToolTip:@"Qualification token field"];[field setDelegate:self];[field setTarget:self];[field setAction:@selector(action:)];
    [paper addSubview:field];
    peer=[[NSTokenField alloc] initWithFrame:NSMakeRect(32,174,260,30)];[peer setDelegate:self];
    [peer setToolTip:@"Qualification token destination"];[peer setTarget:self];[peer setAction:@selector(action:)];[paper addSubview:peer];
    sink=[[NSTextField alloc] initWithFrame:NSMakeRect(32,210,180,20)];[sink setToolTip:@"Other field"];[paper addSubview:sink];
    [field setNextKeyView:peer];[peer setNextKeyView:sink];[sink setNextKeyView:field];
    tokenMenu=[[NSMenu alloc] initWithTitle:@"Token choices"];
    [[tokenMenu addItemWithTitle:@"Inspect Token" action:@selector(menuChoice:) keyEquivalent:@""] setTarget:self];
    [[tokenMenu addItemWithTitle:@"Alternate Token" action:@selector(menuChoice:) keyEquivalent:@""] setTarget:self];
    contextMenu=[[NSMenu alloc] initWithTitle:@"Application token menu"];
    [[contextMenu addItemWithTitle:@"Application Token Command" action:@selector(menuChoice:) keyEquivalent:@""] setTarget:self];
    NSRect screen=[[NSScreen mainScreen] visibleFrame];
    other=[[NSWindow alloc] initWithContentRect:NSMakeRect(NSMinX(screen)+3,NSMinY(screen)+3,96,48)
        styleMask:NSTitledWindowMask backing:NSBackingStoreBuffered defer:NO];[other setTitle:@"Inactive token target"];
    input=[NSMutableData new];fcntl(STDIN_FILENO,F_SETFL,fcntl(STDIN_FILENO,F_GETFL)|O_NONBLOCK);
    [NSTimer scheduledTimerWithTimeInterval:.02 target:self selector:@selector(poll:) userInfo:nil repeats:YES];
    [window center];[window makeKeyAndOrderFront:nil];[window makeFirstResponder:sink];
    [self configureWidth:132 height:22 size:0 enabled:YES editable:YES tint:0 style:NSDefaultTokenStyle population:0 menus:YES];
}
- (void)windowWillClose:(NSNotification *)note {[NSApp stop:nil];}
@end

int main(void)
{
    NSAutoreleasePool *pool=[NSAutoreleasePool new];[TokenApplication sharedApplication];
    NSMenu *main=[[NSMenu alloc] initWithTitle:@"Token Qualification"];
    id<NSMenuItem> item=[main addItemWithTitle:@"Edit" action:NULL keyEquivalent:@""];
    NSMenu *edit=[[NSMenu alloc] initWithTitle:@"Edit"];[main setSubmenu:edit forItem:item];[edit setAutoenablesItems:NO];
    for(NSArray *command in @[@[@"Undo",@"undo:",@"z"],@[@"Cut",@"cut:",@"x"],@[@"Copy",@"copy:",@"c"],@[@"Paste",@"paste:",@"v"],@[@"Select All",@"selectAll:",@"a"]])
        [edit addItemWithTitle:command[0] action:NSSelectorFromString(command[1]) keyEquivalent:command[2]];
    [NSApp setMainMenu:main];TokenProbe *probe=[TokenProbe new];[probe open];[NSApp run];[pool drain];return 0;
}
