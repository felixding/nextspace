/* Native reference carrier. All controls are original stock AppKit objects. */
#import <AppKit/AppKit.h>
#import <objc/objc-class.h>
#include <stdio.h>
#include <stdlib.h>
#include <math.h>
#include <stdint.h>

static NSMutableArray *fields;
static NSWindow *window;
static NSTextField *sink;
static NSView *fixturePaper;
static NSMutableArray *frames;
static BOOL measuringFrames;
static BOOL opticalPaper;
static BOOL measurementCursorHidden;
static int referencePage;
static void (*originalAttachmentDraw)(id,SEL,NSRect,NSView *);

@interface TokenGeometry : NSView { NSData *packet; }
- (void)setPacket:(NSData *)data;
@end
static TokenGeometry *metrics,*completionMetrics;

@implementation TokenGeometry
- (BOOL)isFlipped{return YES;}
- (BOOL)isOpaque{return YES;}
- (void)setPacket:(NSData *)data {[packet release];packet=[data retain];[self setNeedsDisplay:YES];}
- (void)drawRect:(NSRect)rect
{
    [[NSColor whiteColor] set];NSRectFill([self bounds]);
    [[NSColor blackColor] set];
    const unsigned char *bytes=[packet bytes];
    unsigned int i,b,columns=(unsigned int)(NSWidth([self bounds])/2);
    for(i=0;i<[packet length];i++)for(b=0;b<8;b++)if(bytes[i]&(1<<b)){
        unsigned int position=i*8+b;
        NSRectFill(NSMakeRect(2*(position%columns),2*(position/columns),2,2));
    }
}
@end

static void append16(NSMutableData *packet,int value)
{
    unsigned char bytes[2]={(unsigned char)value,(unsigned char)(value>>8)};
    [packet appendBytes:bytes length:2];
}

static void appendRect16(NSMutableData *packet,NSRect rect)
{
    append16(packet,round(rect.origin.x*16));append16(packet,round(rect.origin.y*16));
    append16(packet,round(rect.size.width*16));append16(packet,round(rect.size.height*16));
}

static void measuredAttachmentDraw(id self,SEL method,NSRect frame,NSView *view)
{
    if(measuringFrames&&view&&fixturePaper){
        NSView *owner=view;
        while(owner&&![owner isKindOfClass:[NSTokenField class]])owner=[owner superview];
        if(owner){
            NSRect actual=[fixturePaper convertRect:frame fromView:view];
            NSArray *record=[NSArray arrayWithObjects:[NSNumber numberWithInt:[(NSTokenField *)owner tag]],
                [NSValue valueWithRect:actual],[NSValue valueWithPointer:self],nil];
            unsigned int index;
            for(index=0;index<[frames count];index++){
                NSArray *previous=[frames objectAtIndex:index];
                if([[previous objectAtIndex:0] isEqual:[record objectAtIndex:0]]&&
                   [[previous objectAtIndex:2] isEqual:[record objectAtIndex:2]])break;
            }
            if(index<[frames count])[frames replaceObjectAtIndex:index withObject:record];
            else [frames addObject:record];
        }
    }
    originalAttachmentDraw(self,method,frame,view);
}

static void installMeasurement(void)
{
    Class type=NSClassFromString(@"NSTokenAttachmentCell");
    SEL selector=@selector(drawWithFrame:inView:);
    Method original=class_getInstanceMethod(type,selector);
    if(!original){fprintf(stderr,"Original token attachment drawing method missing\n");abort();}
    originalAttachmentDraw=(void (*)(id,SEL,NSRect,NSView *))original->method_imp;
    struct objc_method_list *list=calloc(1,sizeof(*list));
    list->method_count=1;list->method_list[0]=*original;
    list->method_list[0].method_imp=(IMP)measuredAttachmentDraw;
    class_addMethods(type,list);
}

@interface TokenPaper : NSView
@end
@implementation TokenPaper
- (BOOL)isOpaque {return YES;}
- (BOOL)isFlipped {return YES;}
- (void)drawRect:(NSRect)rect
{
    [(opticalPaper?[NSColor colorWithDeviceRed:64./255 green:96./255 blue:128./255 alpha:1]:
      [NSColor colorWithDeviceWhite:236.0/255 alpha:1]) set];NSRectFill(rect);
    [[NSColor colorWithDeviceRed:73./255 green:103./255 blue:147./255 alpha:1] set];
    NSRectFill(NSMakeRect(698,498,35,24));
}
@end

static NSString *name(id object)
{
    if ([object isKindOfClass:[NSDictionary class]]) return [object objectForKey:@"label"];
    return [object isKindOfClass:[NSString class]]?object:[object description];
}
static void show(NSString *label,id value)
{
    const char *content=[[value description] UTF8String];
    fprintf(stdout,"%s %s\n",[label UTF8String],content?content:"(nil)");fflush(stdout);
}
static void printRect(const char *label,NSRect rect)
{
    fprintf(stdout,"%s %.3f %.3f %.3f %.3f\n",label,
        rect.origin.x,rect.origin.y,rect.size.width,rect.size.height);
}

static NSTableView *completionTable(NSView *view)
{
    if([view isKindOfClass:[NSTableView class]])return (NSTableView *)view;
    NSView *child;NSEnumerator *views=[[view subviews] objectEnumerator];
    while((child=[views nextObject])){
        NSTableView *table=completionTable(child);if(table)return table;
    }
    return nil;
}

@interface TokenReference : NSObject {
    NSMenu *tokenMenu,*contextMenu;
    BOOL editing, completing, nestedCompletions, longCompletions, repeatedCompletions, represented, customPaste;
    unsigned int actions,changes,menuActions,completionCalls,representedCalls,addCalls,writeCalls,readCalls;
    unsigned int lastAddIndex,lastCompletionIndex;
}
- (void)dump:(id)sender;
- (void)reset:(id)sender;
- (void)fieldPage:(id)sender;
- (void)blankPage:(id)sender;
- (void)captionPage:(id)sender;
- (void)joinedPage:(id)sender;
- (void)behaviorPage:(id)sender;
- (void)prepareCompletion:(id)sender;
- (void)prepareCompletionOptics:(id)sender;
- (void)prepareLongCompletionOptics:(id)sender;
- (void)prepareMenuOptics:(id)sender;
- (void)toggleOpticalPaper:(id)sender;
- (void)toggleMeasurementCursor:(id)sender;
- (void)prepareWrapping:(id)sender;
- (void)narrowWrapping:(id)sender;
- (void)clipWrapping:(id)sender;
- (void)restoreWrapping:(id)sender;
- (void)toggleContextMenu:(id)sender;
- (void)sampleCompletion:(NSTimer *)timer;
@end
@implementation TokenReference
- (BOOL)respondsToSelector:(SEL)selector
{
    if(selector==@selector(tokenField:writeRepresentedObjects:toPasteboard:)||
       selector==@selector(tokenField:readFromPasteboard:))return customPaste;
    return [super respondsToSelector:selector];
}
- (id)init
{
    if((self=[super init])){
        tokenMenu=[[NSMenu alloc] initWithTitle:@"Token choices"];
        [[tokenMenu addItemWithTitle:@"Inspect Token" action:@selector(menuChoice:) keyEquivalent:@""] setTarget:self];
        [[tokenMenu addItemWithTitle:@"Alternate Token" action:@selector(menuChoice:) keyEquivalent:@""] setTarget:self];
        contextMenu=[[NSMenu alloc] initWithTitle:@"Application token menu"];
        [[contextMenu addItemWithTitle:@"Application Token Command" action:@selector(menuChoice:) keyEquivalent:@""] setTarget:self];
    }
    return self;
}
- (NSString *)tokenField:(NSTokenField *)field displayStringForRepresentedObject:(id)object
{
    NSString *label=name(object);
    if([label hasPrefix:@"@blank"])return @"    ";
    if([label hasSuffix:@"Menu"])return [label substringToIndex:[label length]-4];
    return label;
}
- (NSString *)tokenField:(NSTokenField *)field editingStringForRepresentedObject:(id)object
{
    show(@"editing",object);return editing?name(object):nil;
}
- (id)tokenField:(NSTokenField *)field representedObjectForEditingString:(NSString *)string
{
    representedCalls++;show(@"represented",string);
    if(represented)return [NSDictionary dictionaryWithObjectsAndKeys:string,@"label",@"Qualified",@"kind",nil];
    return string;
}
- (NSArray *)tokenField:(NSTokenField *)field shouldAddObjects:(NSArray *)objects atIndex:(unsigned)index
{
    addCalls++;lastAddIndex=index;fprintf(stdout,"add %u ",index);show(@"objects",objects);
    NSMutableArray *result=[NSMutableArray array];
    unsigned int i;
    for(i=0;i<[objects count];i++){
        id object=[objects objectAtIndex:i];
        if(![name(object) isEqual:@"Reject"])[result addObject:object];
    }
    return result;
}
- (NSTokenStyle)tokenField:(NSTokenField *)field styleForRepresentedObject:(id)object
{
    if([name(object) hasPrefix:@"raw"])return NSPlainTextTokenStyle;
    return [field tokenStyle];
}
- (BOOL)tokenField:(NSTokenField *)field hasMenuForRepresentedObject:(id)object
{
    return [name(object) hasSuffix:@"Menu"];
}
- (NSMenu *)tokenField:(NSTokenField *)field menuForRepresentedObject:(id)object
{
    show(@"token-menu",object);return tokenMenu;
}
- (NSArray *)tokenField:(NSTokenField *)field completionsForSubstring:(NSString *)substring
            indexOfToken:(int)index indexOfSelectedItem:(int *)selected
{
    if(!completing)return nil;
    completionCalls++;lastCompletionIndex=(unsigned int)index;fprintf(stdout,"completion %d ",index);show(@"partial",substring);
    if(selected)*selected=1;
    if(nestedCompletions)return [NSArray arrayWithObjects:
         [NSArray arrayWithObjects:@"Alpha",@"First",nil],
         [NSArray arrayWithObjects:@"Alpine",@"Second",nil],@"Albatross",nil];
    if(repeatedCompletions){
        NSArray *captions=[NSArray arrayWithObjects:@"Alpha",@"Alpine",@"Albatross",nil];
        NSMutableArray *items=[NSMutableArray array];unsigned int i;
        for(i=0;i<24;i++)[items addObject:[captions objectAtIndex:i%3]];
        return items;
    }
    if(longCompletions){
        NSMutableArray *items=[NSMutableArray array];unsigned int i;
        for(i=0;i<24;i++)[items addObject:i==21?
          [@"Alpha " stringByPaddingToLength:100 withString:@"completion " startingAtIndex:0]:
          [NSString stringWithFormat:@"Alpha %02u",i]];
        return items;
    }
    return [NSArray arrayWithObjects:@"Alpha",@"Alpine",@"Albatross",nil];
}
- (BOOL)tokenField:(NSTokenField *)field writeRepresentedObjects:(NSArray *)objects toPasteboard:(NSPasteboard *)board
{
    writeCalls++;show(@"write",objects);show(@"pasteboard types before delegate",[board types]);
    if(!customPaste)return NO;
    [board addTypes:[NSArray arrayWithObject:@"org.nextspace.qualification.tokens"] owner:nil];
    return [board setPropertyList:objects forType:@"org.nextspace.qualification.tokens"];
}
- (NSArray *)tokenField:(NSTokenField *)field readFromPasteboard:(NSPasteboard *)board
{
    readCalls++;show(@"read",[board types]);
    return customPaste?[board propertyListForType:@"org.nextspace.qualification.tokens"]:nil;
}
- (void)menuChoice:(id)sender {menuActions++;show(@"menu selection",[sender title]);}
- (void)action:(id)sender {actions++;show(@"action",[sender objectValue]);}
- (void)controlTextDidBeginEditing:(NSNotification *)note {show(@"begin",[[note object] objectValue]);}
- (void)controlTextDidChange:(NSNotification *)note {changes++;show(@"change",[[note object] objectValue]);}
- (void)controlTextDidEndEditing:(NSNotification *)note {show(@"end",[[note object] objectValue]);}
- (void)editing:(id)sender {editing=!editing;show(@"editing enabled",[NSNumber numberWithBool:editing]);}
- (void)completion:(id)sender {completing=!completing;show(@"completion enabled",[NSNumber numberWithBool:completing]);}
- (void)nestedCompletion:(id)sender {nestedCompletions=!nestedCompletions;show(@"nested completion rows",[NSNumber numberWithBool:nestedCompletions]);}
- (void)longCompletion:(id)sender {longCompletions=!longCompletions;show(@"long completion list",[NSNumber numberWithBool:longCompletions]);}
- (void)toggleCompletionDelay:(id)sender
{
    NSTokenField *field=[fields lastObject];
    [field setCompletionDelay:[field completionDelay]<0?0:-1];
    show(@"completion delay",[NSNumber numberWithDouble:[field completionDelay]]);
}
- (void)represented:(id)sender {represented=!represented;show(@"represented enabled",[NSNumber numberWithBool:represented]);}
- (void)paste:(id)sender {customPaste=!customPaste;show(@"paste enabled",[NSNumber numberWithBool:customPaste]);}
- (void)reset:(id)sender
{
    [window makeFirstResponder:sink];
    NSTokenField *field=[fields lastObject];
    [field setObjectValue:[NSArray arrayWithObjects:@"AlphaMenu",@"Beta",@"rawTail",@"Delta",@"Echo",nil]];
    [field setNeedsDisplay:YES];[self dump:nil];
}
- (void)configurePage:(int)page
{
    referencePage=page;
    [window makeFirstResponder:sink];
    unsigned int i;
    for(i=0;i<[fields count];i++){
        NSTokenField *field=[fields objectAtIndex:i];
        [field setHidden:YES];[field setEnabled:YES];[field setEditable:YES];[field setSelectable:YES];
        [field setMenu:nil];
        [[field cell] setControlTint:NSBlueControlTint];[field setTokenStyle:NSDefaultTokenStyle];
        [field setObjectValue:[NSArray array]];
        if(i<15){
            int size=i/5,column=i%5;
            int h=size==0?22:17,w=size==0?132:96;
            [field setFrame:NSMakeRect(20+146*column,30+72*size,w,h)];
            if(page==0){
                [field setHidden:NO];[field setEnabled:column!=1];[field setEditable:column!=1&&column!=2];
                [field setSelectable:column!=1];
                if(column==4)[[field cell] setControlTint:NSGraphiteControlTint];
            }
            else if(page==1||page==2){
                NSString *normal=page==1?@"@blank":@"Alpha";
                NSString *menu=page==1?@"@blankMenu":@"AlphaMenu";
                [field setFrame:NSMakeRect(20+146*column,30+72*size,132,48)];
                [field setHidden:NO];[field setObjectValue:[NSArray arrayWithObject:column==1?menu:normal]];
                [field setEnabled:column!=2];[field setEditable:column!=2&&column!=3];[field setSelectable:column!=2];
            }
            else if(page==3&&column==0){
                [field setFrame:NSMakeRect(20,30+72*size,300,48)];[field setHidden:NO];
                [field setObjectValue:[NSArray arrayWithObjects:@"@blankOneMenu",@"@blankTwoMenu",@"@blankThreeMenu",nil]];
            }
            else if(page==3&&size==0){
                NSArray *captions=[NSArray arrayWithObjects:@"Beta",@"Gamma",@"Alpine",@"Albatross",nil];
                [field setFrame:NSMakeRect(20+146*(column-1),264,132,48)];[field setHidden:NO];
                [field setObjectValue:[NSArray arrayWithObject:[captions objectAtIndex:column-1]]];
            }
        }
        else if(i==15&&page==0){
            [field setHidden:NO];[field setFrame:NSMakeRect(20,264,176,48)];
        }
        else if(i==16&&page==4){
            [field setHidden:NO];[field setFrame:NSMakeRect(220,264,176,48)];
            [field setTokenStyle:NSPlainTextTokenStyle];[field setObjectValue:[NSArray arrayWithObjects:@"rawOne",@"rawTwo",nil]];
        }
        else if(i==17&&page==4){
            [field setHidden:NO];[field setFrame:NSMakeRect(20,342,320,58)];
            [field setObjectValue:[NSArray arrayWithObjects:@"AlphaMenu",@"Beta",@"rawTail",@"Delta",@"Echo",nil]];
        }
    }
    [self dump:nil];
}
- (void)fieldPage:(id)sender {[self configurePage:0];}
- (void)blankPage:(id)sender {[self configurePage:1];}
- (void)captionPage:(id)sender {[self configurePage:2];}
- (void)joinedPage:(id)sender {[self configurePage:3];}
- (void)behaviorPage:(id)sender {[self configurePage:4];}
- (void)prepareCompletion:(id)sender
{
    NSTokenField *field=[fields lastObject];
    [window makeFirstResponder:sink];
    [field setFrame:NSMakeRect(20,342,300,54)];
    [field setCompletionDelay:0];
    [field setObjectValue:[NSArray array]];
    [self dump:nil];
}
- (void)prepareCompletionOptics:(id)sender
{
    repeatedCompletions=NO;
    [completionMetrics setPacket:nil];[completionMetrics displayIfNeeded];
    NSTokenField *field=[fields lastObject];
    [window makeFirstResponder:sink];
    [field setFrame:NSMakeRect(20,180,300,22)];
    [field setCompletionDelay:1.0];
    [field setObjectValue:[NSArray array]];
    [self dump:nil];
}
- (void)prepareLongCompletionOptics:(id)sender
{
    [self prepareCompletionOptics:sender];
    repeatedCompletions=YES;
    [[fields lastObject] setFrameOrigin:NSMakePoint(20,36)];
    [self dump:nil];
}
- (void)prepareMenuOptics:(id)sender
{
    [self prepareCompletionOptics:sender];
    NSTokenField *field=[fields lastObject];
    [field setObjectValue:[NSArray arrayWithObject:@"@blankMenu"]];
    [self dump:nil];
}
- (void)toggleOpticalPaper:(id)sender
{
    opticalPaper=!opticalPaper;
    [fixturePaper setNeedsDisplay:YES];[window displayIfNeeded];[window flushWindow];
}
- (void)toggleMeasurementCursor:(id)sender
{
    measurementCursorHidden=!measurementCursorHidden;
    if(measurementCursorHidden)[NSCursor hide];else [NSCursor unhide];
}
- (void)prepareWrapping:(id)sender
{
    NSTokenField *field=[fields lastObject];
    [window makeFirstResponder:sink];
    [field setFrame:NSMakeRect(20,342,300,54)];
    [field setObjectValue:[NSArray arrayWithObjects:@"AlphaMenu",@"Beta",@"Gamma",nil]];
    [self dump:nil];
}
- (void)narrowWrapping:(id)sender
{
    [[fields lastObject] setFrameSize:NSMakeSize(94,54)];
    [self dump:nil];
}
- (void)clipWrapping:(id)sender
{
    [[fields lastObject] setFrameSize:NSMakeSize(94,22)];
    [self dump:nil];
}
- (void)restoreWrapping:(id)sender
{
    [[fields lastObject] setFrameSize:NSMakeSize(300,54)];
    [self dump:nil];
}
- (void)toggleContextMenu:(id)sender
{
    NSTokenField *field=[fields lastObject];
    [field setMenu:[field menu]==contextMenu?nil:contextMenu];
}
static NSRect popupViewInPaper(NSWindow *popup,NSView *view)
{
    if(!view)return NSZeroRect;
    NSRect rect=[view convertRect:[view bounds] toView:nil];
    rect.origin=[window convertScreenToBase:[popup convertBaseToScreen:rect.origin]];
    return [fixturePaper convertRect:rect fromView:nil];
}
- (void)sampleCompletion:(NSTimer *)timer
{
    if(!completing)return;
    NSEnumerator *windows=[[NSApp windows] objectEnumerator];NSWindow *popup;
    while((popup=[windows nextObject])){
        if(popup==window||![popup isVisible]||[popup alphaValue]>=1)continue;
        NSTableView *table=completionTable([popup contentView]);if(!table)continue;
        NSRect frame=[popup frame];
        NSPoint base=[window convertScreenToBase:frame.origin];frame.origin=base;
        frame=[fixturePaper convertRect:frame fromView:nil];
        NSSize spacing=[table intercellSpacing];
        NSMutableData *packet=[NSMutableData dataWithBytes:"NTCP" length:4];
        append16(packet,round(frame.origin.x*16));append16(packet,round(frame.origin.y*16));
        append16(packet,round(frame.size.width*16));append16(packet,round(frame.size.height*16));
        append16(packet,round([popup alphaValue]*10000));append16(packet,[popup hasShadow]);
        append16(packet,[table numberOfRows]);append16(packet,[[table tableColumns] count]);
        append16(packet,round([table rowHeight]*16));append16(packet,round(spacing.width*16));append16(packet,round(spacing.height*16));
        append16(packet,[table selectedRow]);append16(packet,[[table enclosingScrollView] hasVerticalScroller]);
        NSTableColumn *column=[[table tableColumns] objectAtIndex:0];
        NSRect row=[table rectOfRow:0],cell=[table frameOfCellAtColumn:0 row:0];
        append16(packet,round([[[column dataCell] font] pointSize]*16));
        append16(packet,round([column width]*16));
        append16(packet,round(row.origin.x*16));append16(packet,round(row.origin.y*16));
        append16(packet,round(row.size.width*16));append16(packet,round(row.size.height*16));
        append16(packet,round(cell.origin.x*16));append16(packet,round(cell.origin.y*16));
        append16(packet,round(cell.size.width*16));append16(packet,round(cell.size.height*16));
        NSRect visible=[table visibleRect];
        append16(packet,round(visible.origin.x*16));append16(packet,round(visible.origin.y*16));
        append16(packet,round(visible.size.width*16));append16(packet,round(visible.size.height*16));
        NSScroller *scroller=[[table enclosingScrollView] verticalScroller];
        append16(packet,[scroller isEnabled]);append16(packet,[scroller isFlipped]);
        append16(packet,round([scroller floatValue]*10000));
        append16(packet,round([scroller knobProportion]*10000));
        appendRect16(packet,scroller?[scroller frame]:NSZeroRect);
        appendRect16(packet,scroller?[scroller rectForPart:NSScrollerKnobSlot]:NSZeroRect);
        appendRect16(packet,scroller?[scroller rectForPart:NSScrollerKnob]:NSZeroRect);
        appendRect16(packet,scroller?[scroller rectForPart:NSScrollerDecrementLine]:NSZeroRect);
        appendRect16(packet,scroller?[scroller rectForPart:NSScrollerIncrementLine]:NSZeroRect);
        appendRect16(packet,[[column dataCell] titleRectForBounds:cell]);
        NSRect viewport=popupViewInPaper(popup,[[table enclosingScrollView] contentView]);
        NSRect lane=popupViewInPaper(popup,scroller);
        viewport.origin.x-=frame.origin.x;viewport.origin.y-=frame.origin.y;
        if(scroller){lane.origin.x-=frame.origin.x;lane.origin.y-=frame.origin.y;}
        appendRect16(packet,viewport);appendRect16(packet,lane);
        [completionMetrics setPacket:packet];[completionMetrics displayIfNeeded];[window flushWindow];
        return;
    }
}
- (void)dump:(id)sender
{
    unsigned int i,j;
    measuringFrames=YES;[frames removeAllObjects];[window display];measuringFrames=NO;
    NSMutableData *packet=[NSMutableData dataWithBytes:"NTOK" length:4];
    append16(packet,referencePage);append16(packet,[frames count]);
    for(i=0;i<[frames count];i++){
        NSArray *record=[frames objectAtIndex:i];NSRect rect=[[record objectAtIndex:1] rectValue];
        append16(packet,[[record objectAtIndex:0] intValue]);
        append16(packet,(int)round(rect.origin.x*16));append16(packet,(int)round(rect.origin.y*16));
        append16(packet,(int)round(rect.size.width*16));append16(packet,(int)round(rect.size.height*16));
        printRect("native attachment frame",rect);
    }
    unsigned int visible=0;
    for(i=0;i<[fields count];i++)if(![[fields objectAtIndex:i] isHidden])visible++;
    append16(packet,visible);
    for(i=0;i<[fields count];i++){
        NSTokenField *field=[fields objectAtIndex:i];if([field isHidden])continue;
        NSTextView *editor=(NSTextView *)[field currentEditor];
        NSRange selection=editor?[editor selectedRange]:NSMakeRange(0xffff,0);
        NSArray *attributes=[field accessibilityAttributeNames];
        id value=[attributes containsObject:NSAccessibilityValueAttribute]?[field accessibilityAttributeValue:NSAccessibilityValueAttribute]:nil;
        id children=[attributes containsObject:NSAccessibilityChildrenAttribute]?[field accessibilityAttributeValue:NSAccessibilityChildrenAttribute]:nil;
        unsigned int ax=0;
        if([[field accessibilityAttributeValue:NSAccessibilityRoleAttribute] isEqual:NSAccessibilityTextFieldRole])ax|=1;
        if([attributes containsObject:NSAccessibilitySelectedTextRangeAttribute])ax|=2;
        if([attributes containsObject:NSAccessibilitySelectedTextAttribute])ax|=4;
        unichar attachment=NSAttachmentCharacter;
        NSString *marker=[NSString stringWithCharacters:&attachment length:1];
        if([value isKindOfClass:[NSString class]]){
            if([value rangeOfString:marker].location!=NSNotFound)ax|=8;
            if([value isEqual:[field stringValue]])ax|=16;
        }
        id selectedText=[attributes containsObject:NSAccessibilitySelectedTextAttribute]?
            [field accessibilityAttributeValue:NSAccessibilitySelectedTextAttribute]:nil;
        if([selectedText isKindOfClass:[NSString class]]&&[selectedText rangeOfString:marker].location!=NSNotFound)ax|=32;
        append16(packet,[field tag]);append16(packet,[[field objectValue] count]);append16(packet,[[field stringValue] length]);
        append16(packet,selection.location);append16(packet,selection.length);
        append16(packet,([field isEnabled]?1:0)|([field isEditable]?2:0)|(editor?4:0)|([window isKeyWindow]?8:0));
        append16(packet,ax);append16(packet,[value respondsToSelector:@selector(length)]?[value length]:0xffff);
        append16(packet,[children respondsToSelector:@selector(count)]?[children count]:0xffff);
    }
    append16(packet,actions);append16(packet,changes);append16(packet,menuActions);
    append16(packet,completionCalls);append16(packet,representedCalls);append16(packet,addCalls);append16(packet,writeCalls);
    append16(packet,readCalls);append16(packet,lastAddIndex);append16(packet,lastCompletionIndex);
    NSPasteboard *board=[NSPasteboard generalPasteboard];NSArray *types=[board types];
    unsigned int pasteFlags=([types containsObject:NSStringPboardType]?1:0)|
        ([types containsObject:@"NSTokenFieldPboardType"]?2:0)|
        ([types containsObject:@"org.nextspace.qualification.tokens"]?4:0);
    unsigned int archiveLength=(pasteFlags&2)?[[board dataForType:@"NSTokenFieldPboardType"] length]:0;
    NSString *pasteString=(pasteFlags&1)?[board stringForType:NSStringPboardType]:nil;
    NSArray *objects=[[fields lastObject] objectValue];
    unsigned int copiedFlags=0;
    if([objects count]>1){id first=[objects objectAtIndex:0],last=[objects lastObject];
        if([first isEqual:last])copiedFlags|=1;if(first!=last)copiedFlags|=2;}
    append16(packet,pasteFlags);append16(packet,MIN(65535,archiveLength));append16(packet,copiedFlags);
    append16(packet,pasteString?MIN(65534,[pasteString length]):0xffff);
    [metrics setPacket:packet];[metrics displayIfNeeded];[window flushWindow];
    for(i=0;i<[fields count];i++){
        NSTokenField *field=[fields objectAtIndex:i];if([field isHidden])continue;
        NSTokenFieldCell *cell=[field cell];
        NSTextView *editor=(NSTextView *)[field currentEditor];
        fprintf(stdout,"field tag=%d size=%d style=%d active=%d focused=%d enabled=%d editable=%d delay=%.3f\n",
           [field tag],[cell controlSize],[cell tokenStyle],[window isKeyWindow],editor!=nil,[field isEnabled],[field isEditable],[field completionDelay]);
        printRect("field frame",[field frame]);
        printRect("title rect",[cell titleRectForBounds:[field bounds]]);
        show(@"objects",[field objectValue]);show(@"raw",[field stringValue]);
        NSAttributedString *storage=editor?[editor textStorage]:[field attributedStringValue];
        NSLayoutManager *layout=editor?[editor layoutManager]:nil;
        NSTextContainer *container=editor?[editor textContainer]:nil;
        if(!layout)object_getInstanceVariable(cell,"_layoutManager",(void **)&layout);
        if(!container)object_getInstanceVariable(cell,"_textContainer",(void **)&container);
        if(editor){
            printRect("editor clip",[[editor superview] frame]);
            NSRange range=[editor selectedRange];fprintf(stdout,"selection %u %u\n",range.location,range.length);
            NSPoint o=[editor textContainerOrigin];fprintf(stdout,"container origin %.3f %.3f\n",o.x,o.y);
        }
        if(container)fprintf(stdout,"container %.3f %.3f padding %.3f\n",[container containerSize].width,[container containerSize].height,[container lineFragmentPadding]);
        for(j=0;j<[storage length];j++){
            NSTextAttachment *attachment=[storage attribute:NSAttachmentAttributeName atIndex:j effectiveRange:NULL];
            if(!attachment)continue;
            id<NSTextAttachmentCell> token=[attachment attachmentCell];
            NSSize size=[token cellSize];NSPoint baseline=[token cellBaselineOffset];
            fprintf(stdout,"attachment %u %.2f %.2f baseline %.2f %.2f\n",j,size.width,size.height,baseline.x,baseline.y);
            if(layout&&container&&[layout numberOfGlyphs]>j){
                NSRange glyph=[layout glyphRangeForCharacterRange:NSMakeRange(j,1) actualCharacterRange:NULL];
                NSRect line=[layout lineFragmentRectForGlyphAtIndex:glyph.location effectiveRange:NULL];
                NSPoint position=[layout locationForGlyphAtIndex:glyph.location];
                printRect("line fragment",line);fprintf(stdout,"glyph position %.3f %.3f\n",position.x,position.y);
            }
        }
        if([field respondsToSelector:@selector(accessibilityAttributeNames)]){
            NSArray *attributes=[field accessibilityAttributeNames];show(@"AX names",attributes);
            NSArray *probe=[NSArray arrayWithObjects:NSAccessibilityRoleAttribute,NSAccessibilityValueAttribute,
                NSAccessibilityEnabledAttribute,NSAccessibilityFocusedAttribute,NSAccessibilitySelectedTextRangeAttribute,
                NSAccessibilityChildrenAttribute,nil];
            for(j=0;j<[probe count];j++){
                NSString *attribute=[probe objectAtIndex:j];
                if([attributes containsObject:attribute])show(attribute,[field accessibilityAttributeValue:attribute]);
            }
            show(@"AX actions",[field accessibilityActionNames]);
        }
    }
    fflush(stdout);
}
@end

static NSTokenField *makeField(TokenPaper *paper,TokenReference *owner,NSRect frame,int size,
    int tag,BOOL enabled,BOOL editable,NSArray *values)
{
    NSTokenField *field=[[NSTokenField alloc] initWithFrame:frame];
    [field setTag:tag];[field setDelegate:owner];[field setTarget:owner];[field setAction:@selector(action:)];
    [[field cell] setControlSize:size];[field setFont:[NSFont systemFontOfSize:(size==0?13:size==1?11:9)]];
    [field setBezeled:YES];[field setBezelStyle:NSTextFieldSquareBezel];[field setDrawsBackground:YES];
    [field setEnabled:enabled];[field setEditable:editable];[field setSelectable:enabled];
    [field setCompletionDelay:0];[field setFrame:frame];[field setObjectValue:values];
    [paper addSubview:field];[fields addObject:field];
    return field;
}
int main(void)
{
    NSAutoreleasePool *pool=[[NSAutoreleasePool alloc] init];[NSApplication sharedApplication];
    NSFont *system=[NSFont systemFontOfSize:0],*message=[NSFont messageFontOfSize:-1];
    fprintf(stdout,"context standard font %s %.2f message %s %.2f equal %d\n",
       [[system fontName] UTF8String],[system pointSize],[[message fontName] UTF8String],
       [message pointSize],[system isEqualTo:message]);
    NSTokenField *defaults=[[NSTokenField alloc] initWithFrame:NSMakeRect(0,0,100,22)];
    fprintf(stdout,"default delay %.3f style %d editable %d selectable %d bezeled %d wraps %d\n",
       [defaults completionDelay],[defaults tokenStyle],[defaults isEditable],[defaults isSelectable],
       [defaults isBezeled],[[defaults cell] wraps]);
    show(@"default object",[defaults objectValue]);
    show(@"default comma",[NSNumber numberWithBool:[[defaults tokenizingCharacterSet] characterIsMember:',']]);
    [defaults release];
    fields=[[NSMutableArray alloc] init];frames=[[NSMutableArray alloc] init];installMeasurement();
    window=[[NSWindow alloc] initWithContentRect:NSMakeRect(104,80,756,540)
      styleMask:NSTitledWindowMask|NSClosableWindowMask backing:NSBackingStoreBuffered defer:NO];
    [window setTitle:@"Tiger AppKit Token Field Reference"];
    TokenPaper *paper=[[TokenPaper alloc] initWithFrame:NSMakeRect(0,0,756,540)];[window setContentView:paper];fixturePaper=paper;
    metrics=[[TokenGeometry alloc] initWithFrame:NSMakeRect(20,478,660,60)];[paper addSubview:metrics];
    completionMetrics=[[TokenGeometry alloc] initWithFrame:NSMakeRect(490,450,192,24)];[paper addSubview:completionMetrics];
    TokenReference *owner=[[TokenReference alloc] init];
    NSArray *empty=[NSArray array];NSArray *blank=[NSArray arrayWithObject:@"@blankMenu"];
    int size,column;
    for(size=0;size<3;size++){
        int y=30+72*size,h=size==0?22:size==1?17:17,w=size==0?132:96;
        for(column=0;column<5;column++){
            NSArray *values=column==3?blank:column==4?[NSArray arrayWithObject:@"AlphaMenu"]:empty;
            NSTokenField *field=makeField(paper,owner,NSMakeRect(20+146*column,y,w,h),size,
              10*size+column,column!=1,column!=2,values);
            if(column==4)[[field cell] setControlTint:NSGraphiteControlTint];
        }
    }
    makeField(paper,owner,NSMakeRect(20,264,176,48),0,30,YES,YES,
       [NSArray arrayWithObjects:@"@blank",@"@blankMenu",@"@blank",@"@blank",nil]);
    NSTokenField *plain=makeField(paper,owner,NSMakeRect(220,264,176,48),0,31,YES,YES,
       [NSArray arrayWithObjects:@"rawOne",@"rawTwo",nil]);
    [plain setTokenStyle:NSPlainTextTokenStyle];
    makeField(paper,owner,NSMakeRect(20,342,320,58),0,34,YES,YES,
       [NSArray arrayWithObjects:@"AlphaMenu",@"Beta",@"rawTail",@"Delta",@"Echo",nil]);
    sink=[[NSTextField alloc] initWithFrame:NSMakeRect(20,450,200,22)];[paper addSubview:sink];
    NSTokenField *last=[fields lastObject];[last setNextKeyView:sink];[sink setNextKeyView:last];
    NSMenu *main=[[NSMenu alloc] initWithTitle:@"Token Check"];
    NSMenuItem *file=[main addItemWithTitle:@"Reference" action:NULL keyEquivalent:@""];
    NSMenu *reference=[[NSMenu alloc] initWithTitle:@"Reference"];[main setSubmenu:reference forItem:file];
    [[reference addItemWithTitle:@"Dump metrics" action:@selector(dump:) keyEquivalent:@"d"] setTarget:owner];
    [[reference addItemWithTitle:@"Reset" action:@selector(reset:) keyEquivalent:@"r"] setTarget:owner];
    [[reference addItemWithTitle:@"Toggle editable tokens" action:@selector(editing:) keyEquivalent:@"1"] setTarget:owner];
    [[reference addItemWithTitle:@"Toggle completions" action:@selector(completion:) keyEquivalent:@"2"] setTarget:owner];
    [[reference addItemWithTitle:@"Prepare completion measurement" action:@selector(prepareCompletion:) keyEquivalent:@"p"] setTarget:owner];
    [[reference addItemWithTitle:@"Measure completion optics" action:@selector(prepareCompletionOptics:) keyEquivalent:@"o"] setTarget:owner];
    [[reference addItemWithTitle:@"Measure scrolling completion optics" action:@selector(prepareLongCompletionOptics:) keyEquivalent:@"t"] setTarget:owner];
    [[reference addItemWithTitle:@"Measure menu optics" action:@selector(prepareMenuOptics:) keyEquivalent:@"b"] setTarget:owner];
    [[reference addItemWithTitle:@"Toggle measurement backing" action:@selector(toggleOpticalPaper:) keyEquivalent:@"u"] setTarget:owner];
    [[reference addItemWithTitle:@"Toggle measurement cursor" action:@selector(toggleMeasurementCursor:) keyEquivalent:@"s"] setTarget:owner];
    [[reference addItemWithTitle:@"Prepare multiple tokens" action:@selector(prepareWrapping:) keyEquivalent:@"f"] setTarget:owner];
    [[reference addItemWithTitle:@"Narrow token field" action:@selector(narrowWrapping:) keyEquivalent:@"n"] setTarget:owner];
    [[reference addItemWithTitle:@"Clip token field" action:@selector(clipWrapping:) keyEquivalent:@"k"] setTarget:owner];
    [[reference addItemWithTitle:@"Restore token field size" action:@selector(restoreWrapping:) keyEquivalent:@"g"] setTarget:owner];
    [[reference addItemWithTitle:@"Toggle application context menu" action:@selector(toggleContextMenu:) keyEquivalent:@"j"] setTarget:owner];
    [[reference addItemWithTitle:@"Toggle nested completion rows" action:@selector(nestedCompletion:) keyEquivalent:@"0"] setTarget:owner];
    [[reference addItemWithTitle:@"Toggle long completion list" action:@selector(longCompletion:) keyEquivalent:@"m"] setTarget:owner];
    [[reference addItemWithTitle:@"Toggle negative completion delay" action:@selector(toggleCompletionDelay:) keyEquivalent:@"l"] setTarget:owner];
    [[reference addItemWithTitle:@"Toggle represented objects" action:@selector(represented:) keyEquivalent:@"3"] setTarget:owner];
    [[reference addItemWithTitle:@"Toggle custom pasteboard" action:@selector(paste:) keyEquivalent:@"4"] setTarget:owner];
    [[reference addItemWithTitle:@"Empty field surfaces" action:@selector(fieldPage:) keyEquivalent:@"5"] setTarget:owner];
    [[reference addItemWithTitle:@"Blank caption tokens" action:@selector(blankPage:) keyEquivalent:@"6"] setTarget:owner];
    [[reference addItemWithTitle:@"Named caption tokens" action:@selector(captionPage:) keyEquivalent:@"7"] setTarget:owner];
    [[reference addItemWithTitle:@"Joined token selection" action:@selector(joinedPage:) keyEquivalent:@"8"] setTarget:owner];
    [[reference addItemWithTitle:@"Editing and delegate behavior" action:@selector(behaviorPage:) keyEquivalent:@"9"] setTarget:owner];
    NSMenuItem *editItem=[main addItemWithTitle:@"Edit" action:NULL keyEquivalent:@""];
    NSMenu *edit=[[NSMenu alloc] initWithTitle:@"Edit"];[main setSubmenu:edit forItem:editItem];
    [edit addItemWithTitle:@"Undo" action:@selector(undo:) keyEquivalent:@"z"];
    [edit addItemWithTitle:@"Cut" action:@selector(cut:) keyEquivalent:@"x"];
    [edit addItemWithTitle:@"Copy" action:@selector(copy:) keyEquivalent:@"c"];
    [edit addItemWithTitle:@"Paste" action:@selector(paste:) keyEquivalent:@"v"];
    [edit addItemWithTitle:@"Select All" action:@selector(selectAll:) keyEquivalent:@"a"];
    [NSApp setMainMenu:main];[window makeKeyAndOrderFront:nil];[window makeFirstResponder:sink];
    [NSApp activateIgnoringOtherApps:YES];[owner fieldPage:nil];
    NSTimer *timer=[NSTimer timerWithTimeInterval:.12 target:owner selector:@selector(sampleCompletion:) userInfo:nil repeats:YES];
    [[NSRunLoop currentRunLoop] addTimer:timer forMode:NSDefaultRunLoopMode];
    [[NSRunLoop currentRunLoop] addTimer:timer forMode:NSModalPanelRunLoopMode];
    [[NSRunLoop currentRunLoop] addTimer:timer forMode:NSEventTrackingRunLoopMode];
    [NSApp run];
    [pool release];return 0;
}
