#import <AppKit/AppKit.h>
#include <stdio.h>
#import "../../../Fitting/probes/secure-archive-fixture.h"

static const struct Sample {
    const char *name;int width,height,enabled,editable,focused,graphite,active,selected,caret,count,echo,scroll,r,g,b,defaultFont;
} samples[]={
#include "samples.inc"
};

@interface Paper : NSView {NSColor *color;}
- (void)setPaperColor:(NSColor *)value;
@end
@implementation Paper
- (BOOL)isFlipped{return YES;}
- (BOOL)isOpaque{return YES;}
- (void)setPaperColor:(NSColor *)value{[value retain];[color release];color=value;[self setNeedsDisplay:YES];}
- (void)drawRect:(NSRect)rect{[color set];NSRectFill(rect);}
@end

@interface SecureFieldCheck : NSObject {
    NSWindow *window,*other;Paper *paper;NSSecureTextField *field,*second;NSTextField *sink,*label,*status;
    PDFDisplayView *pdfOwner;NSArray *pdfObjects;NSView *pdfParent;NSRect pdfFrame;BOOL archiveVisible;
    unsigned int page,actions,changes;NSArray *pasteTypes;NSMutableDictionary *pasteBefore;
}
- (void)open;
- (void)apply:(unsigned int)index;
- (void)next:(id)sender;
- (void)previous:(id)sender;
- (void)report;
- (void)diagnostics;
- (void)toggleArchive;
- (void)seedClipboard;
- (void)restoreClipboard;
@end
static SecureFieldCheck *check;
@interface SecureApplication : NSApplication @end
@implementation SecureApplication
- (void)sendEvent:(NSEvent *)event
{
    if([event type]==NSKeyDown){
        NSString *keys=[event charactersIgnoringModifiers];unichar key=[keys length]?[keys characterAtIndex:0]:0;
        if([event modifierFlags]&NSCommandKeyMask){
            if(key=='1'){[check next:nil];return;}
            if(key=='2'){[check previous:nil];return;}
            if(key=='3'){[check diagnostics];return;}
            if(key=='4'){[check report];return;}
            if(key=='5'){[check toggleArchive];return;}
            if(key=='6'){[check seedClipboard];return;}
            if(key=='7'){[check restoreClipboard];return;}
            if(key=='8'){[check restoreClipboard];[self terminate:nil];return;}
        }
        if(key==NSF6FunctionKey){[check next:nil];return;}
        if(key==NSF7FunctionKey){[check previous:nil];return;}
        if(key==NSF8FunctionKey){[check diagnostics];return;}
        if(key==NSF9FunctionKey){[check report];return;}
        if(key==NSF10FunctionKey){[check toggleArchive];return;}
    }
    [super sendEvent:event];
    if([event type]==NSKeyDown||[event type]==NSLeftMouseUp||[event type]==NSFlagsChanged)[check report];
}
@end

@implementation SecureFieldCheck
- (void)action:(id)sender {actions++;}
- (void)controlTextDidChange:(NSNotification *)note {if([note object]==field)changes++;}
- (void)apply:(unsigned int)index
{
    page=index%(sizeof(samples)/sizeof(samples[0]));const struct Sample *sample=samples+page;
    [other orderOut:nil];[window makeKeyAndOrderFront:nil];[window makeFirstResponder:sink];
    [field setEnabled:YES];[field setEditable:YES];[field setSelectable:YES];
    [field setFrame:NSMakeRect(40,60,sample->width,sample->height)];
    [field setFont:[NSFont systemFontOfSize:sample->defaultFont?0:13]];
    [field setStringValue:[@"" stringByPaddingToLength:sample->count withString:@"q" startingAtIndex:0]];
    [(NSSecureTextFieldCell *)[field cell] setEchosBullets:sample->echo];
    [[field cell] setControlTint:sample->graphite?NSGraphiteControlTint:NSBlueControlTint];
    [field setEditable:sample->editable];[field setSelectable:sample->enabled];[field setEnabled:sample->enabled];
    [paper setPaperColor:[NSColor colorWithDeviceRed:sample->r/255. green:sample->g/255. blue:sample->b/255. alpha:1]];
    [label setStringValue:[NSString stringWithFormat:@"%02lu  %s",(unsigned long)page,sample->name]];
    if(sample->focused||sample->selected){
        [window makeFirstResponder:field];[field selectText:nil];
        NSText *editor=[field currentEditor];
        if(!sample->selected)[editor setSelectedRange:NSMakeRange(sample->count,0)];
    }
    if(!sample->active)[other makeKeyAndOrderFront:nil];
    [window display];[window flushWindow];[self report];
}
- (void)next:(id)sender {[self apply:page+1];}
- (void)previous:(id)sender {[self apply:page+sizeof(samples)/sizeof(samples[0])-1];}
- (void)report
{
    NSText *editor=[field currentEditor];NSRange selection=editor?[editor selectedRange]:NSMakeRange(0,0);
    NSRect rect=[field convertRect:[field bounds] toView:nil];rect.origin=[window convertBaseToScreen:rect.origin];
    [status setStringValue:[NSString stringWithFormat:@"%lu UTF-16 units   Selection %lu,%lu   Key %d   Caps %d   Actions %lu   Font %.0f",
        (unsigned long)[(editor?[editor string]:[field stringValue]) length],(unsigned long)selection.location,
        (unsigned long)selection.length,[window isKeyWindow],
        ([[NSApp currentEvent] modifierFlags]&NSAlphaShiftKeyMask)!=0,(unsigned long)actions,[[field font] pointSize]]];
    if(pasteBefore)[status setStringValue:[NSString stringWithFormat:@"%lu units | Selection %lu,%lu | Clipboard public: %d",
        (unsigned long)[(editor?[editor string]:[field stringValue]) length],(unsigned long)selection.location,
        (unsigned long)selection.length,[[[NSPasteboard generalPasteboard] stringForType:NSStringPboardType] isEqual:@"public paste"]]];
    if(archiveVisible)[status setStringValue:[NSString stringWithFormat:@"Decoded PDFKit field | %lu UTF-16 units | Actions %lu",
        (unsigned long)[[pdfOwner->_passwordField stringValue] length],(unsigned long)pdfOwner->received]];
    printf("SECURE_PAGE %lu %s %.0f %.0f %.0f %.0f length=%lu selection=%lu,%lu editor=%s key=%d actions=%lu changes=%lu\n",
        (unsigned long)page,samples[page].name,NSMinX(rect),NSMinY(rect),NSWidth(rect),NSHeight(rect),
        (unsigned long)[(editor?[editor string]:[field stringValue]) length],(unsigned long)selection.location,(unsigned long)selection.length,
        editor?[NSStringFromClass([editor class]) UTF8String]:"none",[window isKeyWindow],(unsigned long)actions,(unsigned long)changes);fflush(stdout);
}
- (void)diagnostics
{
    [field setEnabled:YES];[field setEditable:YES];[field setSelectable:YES];
    BOOL constructor=StockSecureField(field);
    BOOL pdf=LoadPDFPasswordView(@"private-reference",&pdfOwner,&pdfObjects);
    unsigned int afp=LoadAFPPasswordView(@"private-reference");
    [window makeKeyAndOrderFront:nil];[window makeFirstResponder:sink];[field setEnabled:YES];[field setEditable:YES];[field setSelectable:YES];
    [field setStringValue:@"sample08"];[window makeFirstResponder:field];[field selectText:nil];
    NSTextView *editor=(NSTextView *)[field currentEditor];[editor setSelectedRange:NSMakeRange(2,0)];
    BOOL end=NSEqualRanges([editor selectedRange],NSMakeRange(8,0));[editor setSelectedRange:NSMakeRange(2,1)];
    BOOL all=NSEqualRanges([editor selectedRange],NSMakeRange(0,8));
    NSPasteboard *board=[NSPasteboard pasteboardWithUniqueName];[board declareTypes:[NSArray arrayWithObject:NSStringPboardType] owner:nil];
    [board setString:@"public" forType:NSStringPboardType];
    BOOL privateBoard=![editor writeSelectionToPasteboard:board type:NSStringPboardType]&&
        [[board stringForType:NSStringPboardType] isEqual:@"public"]&&[[editor writablePasteboardTypes] count]==0;
    NSMenu *menu=[editor menuForEvent:nil];BOOL restricted=[menu numberOfItems]==5;
    for(int i=0;i<[menu numberOfItems];i++){
        id item=[menu itemAtIndex:i];if(i<2)restricted&=![editor validateUserInterfaceItem:item];
    }
    id cell=[field cell];NSArray *names=[cell accessibilityAttributeNames];BOOL privacy=[cell accessibilityAttributeValue:NSAccessibilityValueAttribute]==nil&&
        ![names containsObject:NSAccessibilitySelectedTextAttribute]&&![[cell accessibilityParameterizedAttributeNames] count]&&
        [[cell accessibilityAttributeValue:NSAccessibilitySubroleAttribute] isEqual:NSAccessibilitySecureTextFieldSubrole];
    [editor retain];[window endEditingFor:field];BOOL ended=[field currentEditor]==nil;
    [second setStringValue:@"other"];[window makeFirstResponder:second];[second selectText:nil];
    BOOL shared=[second currentEditor]==editor;[window endEditingFor:second];[editor release];
    printf("SECURE_DIAGNOSTICS constructor=%d pdf=%d afp=%lu selection=%d,%d pasteboard=%d menu=%d ax=%d ended=%d shared=%d\n",
        constructor,pdf,(unsigned long)afp,end,all,privateBoard,restricted,privacy,ended,shared);fflush(stdout);
    [label setStringValue:[NSString stringWithFormat:@"PDF:%d AFP:%lu | Selection:%d Privacy:%d Shared:%d",pdf,(unsigned long)afp,end&&all,privateBoard&&restricted&&privacy,shared]];
    [window display];
}
- (void)seedClipboard
{
    if(pasteBefore)return;
    NSPasteboard *board=[NSPasteboard generalPasteboard];pasteTypes=[[board types] copy];pasteBefore=[NSMutableDictionary new];
    NSEnumerator *types=[pasteTypes objectEnumerator];NSString *type;
    while((type=[types nextObject])){NSData *data=[board dataForType:type];if(data)[pasteBefore setObject:data forKey:type];}
    [board declareTypes:[NSArray arrayWithObject:NSStringPboardType] owner:nil];[board setString:@"public paste" forType:NSStringPboardType];[self report];
}
- (void)restoreClipboard
{
    if(!pasteBefore)return;
    NSPasteboard *board=[NSPasteboard generalPasteboard];[board declareTypes:pasteTypes owner:nil];
    NSEnumerator *keys=[pasteBefore keyEnumerator];NSString *key;
    while((key=[keys nextObject]))[board setData:[pasteBefore objectForKey:key] forType:key];
    [pasteTypes release];pasteTypes=nil;[pasteBefore release];pasteBefore=nil;[self report];
}
- (void)toggleArchive
{
    if(!pdfOwner||!pdfOwner->_passwordField)return;
    [window makeFirstResponder:sink];NSTextField *real=[pdfOwner->_passwordField retain];
    if(!archiveVisible){
        pdfParent=[[real superview] retain];pdfFrame=[real frame];[real removeFromSuperview];
        [real setFrame:NSMakeRect(290,60,NSWidth(pdfFrame),NSHeight(pdfFrame))];[real setStringValue:@""];
        [paper addSubview:real];archiveVisible=YES;
    }else{
        [real setStringValue:@""];[real removeFromSuperview];[real setFrame:pdfFrame];[pdfParent addSubview:real];
        [pdfParent release];pdfParent=nil;archiveVisible=NO;
    }
    [real release];[window display];[self report];
}
- (void)open
{
    window=[[NSWindow alloc] initWithContentRect:NSMakeRect(190,360,570,200) styleMask:NSTitledWindowMask|NSClosableWindowMask backing:NSBackingStoreBuffered defer:NO];
    [window setTitle:@"Original Tiger Secure Field"];
    paper=[[Paper alloc] initWithFrame:NSMakeRect(0,0,570,200)];[window setContentView:paper];
    label=[[NSTextField alloc] initWithFrame:NSMakeRect(40,14,500,24)];[label setBezeled:NO];[label setDrawsBackground:NO];[label setEditable:NO];[label setSelectable:NO];[paper addSubview:label];
    field=[[NSSecureTextField alloc] initWithFrame:NSMakeRect(40,60,160,22)];[field setBezeled:YES];[field setFont:[NSFont systemFontOfSize:13]];[[field cell] setScrollable:YES];[field setTarget:self];[field setAction:@selector(action:)];[field setDelegate:(id)self];[paper addSubview:field];
    status=[[NSTextField alloc] initWithFrame:NSMakeRect(40,96,500,20)];[status setBezeled:NO];[status setDrawsBackground:NO];[status setEditable:NO];[status setSelectable:NO];[status setFont:[NSFont systemFontOfSize:11]];[paper addSubview:status];
    sink=[[NSTextField alloc] initWithFrame:NSMakeRect(40,130,160,22)];[paper addSubview:sink];[sink setNextKeyView:field];[field setNextKeyView:sink];
    second=[[NSSecureTextField alloc] initWithFrame:NSMakeRect(290,130,118,22)];[second setFont:[NSFont systemFontOfSize:13]];[paper addSubview:second];
    other=[[NSWindow alloc] initWithContentRect:NSMakeRect(650,220,150,50) styleMask:NSTitledWindowMask backing:NSBackingStoreBuffered defer:NO];[other setTitle:@"Inactive target"];
    NSButton *next=[[NSButton alloc] initWithFrame:NSMakeRect(420,130,90,26)];[next setTitle:@"Next"];[next setTarget:self];[next setAction:@selector(next:)];[paper addSubview:next];[next release];
    [window makeKeyAndOrderFront:nil];[NSApp activateIgnoringOtherApps:YES];[self apply:0];
}
@end

int main(int argc,const char **argv)
{
    NSAutoreleasePool *pool=[[NSAutoreleasePool alloc] init];[SecureApplication sharedApplication];
    NSMenu *main=[[NSMenu alloc] initWithTitle:@"Secure Field Check"];
    NSMenuItem *entry=[main addItemWithTitle:@"Edit" action:NULL keyEquivalent:@""];NSMenu *edit=[[NSMenu alloc] initWithTitle:@"Edit"];[main setSubmenu:edit forItem:entry];
    [edit addItemWithTitle:@"Cut" action:@selector(cut:) keyEquivalent:@"x"];[edit addItemWithTitle:@"Copy" action:@selector(copy:) keyEquivalent:@"c"];
    [edit addItemWithTitle:@"Paste" action:@selector(paste:) keyEquivalent:@"v"];[edit addItemWithTitle:@"Select All" action:@selector(selectAll:) keyEquivalent:@"a"];
    [NSApp setMainMenu:main];check=[[SecureFieldCheck alloc] init];[check open];[NSApp run];[pool release];return 0;
}
