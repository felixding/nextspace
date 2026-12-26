#import <AppKit/AppKit.h>
#include <fcntl.h>
#include <unistd.h>
#include <string.h>
#include <math.h>

@interface NSApplication (KeyboardAccess)
- (void)setFullKeyboardAccessEnabled:(BOOL)value;
@end
@interface NSImageView (ImageWellQualification)
- (NSString *)accessibilityRole;
- (NSString *)accessibilityLabel;
- (NSArray *)accessibilityAttributeNames;
- (NSArray *)accessibilityActionNames;
- (BOOL)accessibilityIsAttributeSettable:(NSString *)attribute;
@end

static void emit(NSDictionary *value)
{
    NSData *json=[NSJSONSerialization dataWithJSONObject:value options:0 error:nil];
    fwrite([json bytes],1,[json length],stdout);fputc('\n',stdout);fflush(stdout);
}
static NSArray *rectArray(NSRect r){ return @[@(r.origin.x),@(r.origin.y),@(r.size.width),@(r.size.height)]; }
static NSArray *sizeArray(NSSize s){ return @[@(s.width),@(s.height)]; }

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

@interface ImageWellApplication : NSApplication @end
@implementation ImageWellApplication
- (void)sendEvent:(NSEvent *)event
{
    if([event type]==NSKeyDown||[event type]==NSFlagsChanged)
        emit(@{@"event":@"key",@"code":@([event keyCode]),@"flags":@([event modifierFlags])});
    [super sendEvent:event];
}
@end

@interface ImageWellPaper : NSView { NSColor *paper; }
- (void)setPaper:(NSColor *)color;
@end
@implementation ImageWellPaper
- (BOOL)isFlipped {return YES;}
- (BOOL)isOpaque {return YES;}
- (void)setPaper:(NSColor *)color {[color retain];[paper release];paper=color;[self setNeedsDisplay:YES];}
- (void)drawRect:(NSRect)rect {[paper set];NSRectFill(rect);}
- (void)dealloc {[paper release];[super dealloc];}
@end

@interface ImageWellFlippedView : NSImageView @end
@implementation ImageWellFlippedView
- (BOOL)isFlipped {return YES;}
@end

static NSImage *picture(int width,int height,int kind)
{
    NSBitmapImageRep *rep=[[[NSBitmapImageRep alloc] initWithBitmapDataPlanes:NULL
        pixelsWide:width pixelsHigh:height bitsPerSample:8 samplesPerPixel:4 hasAlpha:YES
        isPlanar:NO colorSpaceName:NSDeviceRGBColorSpace bytesPerRow:width*4 bitsPerPixel:32] autorelease];
    unsigned char *bytes=[rep bitmapData];
    for(int y=0;y<height;y++)for(int x=0;x<width;x++){
        unsigned char *pixel=bytes+4*(y*width+x);
        if(kind==2){
            pixel[0]=x<width/2?231:21;pixel[1]=y<height/2?42:208;pixel[2]=x<width/2?32:217;
        }else{
            pixel[0]=kind?17:255;pixel[1]=kind?205:0;pixel[2]=kind?87:255;
        }
        pixel[3]=255;
    }
    NSImage *image=[[[NSImage alloc] initWithSize:NSMakeSize(width,height)] autorelease];
    [image addRepresentation:rep];[image setCacheMode:NSImageCacheNever];
    return image;
}

static NSArray *sample(NSImage *image)
{
    if(!image)return @[];
    NSBitmapImageRep *rep=[NSBitmapImageRep imageRepWithData:[image TIFFRepresentation]];
    NSColor *c=[[rep colorAtX:0 y:0] colorUsingColorSpaceName:NSDeviceRGBColorSpace];
    return c?@[@(lround([c redComponent]*255)),@(lround([c greenComponent]*255)),@(lround([c blueComponent]*255))]:@[];
}

@interface ImageWellDragSource : NSView { NSImage *image; NSInteger mode; NSUInteger mask; }
- (void)setImage:(NSImage *)value;
- (void)setMode:(NSInteger)value mask:(NSUInteger)operations;
@end
static NSString *callerFile(void)
{
    return [[[NSFileManager defaultManager] currentDirectoryPath] stringByAppendingPathComponent:@"image-well-caller.tiff"];
}
@implementation ImageWellDragSource
- (void)setImage:(NSImage *)value {[value retain];[image release];image=value;[self setNeedsDisplay:YES];}
- (void)setMode:(NSInteger)value mask:(NSUInteger)operations {mode=value;mask=operations;}
- (void)dealloc {[image release];[super dealloc];}
- (void)drawRect:(NSRect)rect {[image drawInRect:[self bounds] fromRect:NSZeroRect operation:NSCompositeSourceOver fraction:1];}
- (void)mouseDown:(NSEvent *)event
{
    NSPasteboard *board=[NSPasteboard pasteboardWithName:NSDragPboard];
    if(mode==1){[board declareTypes:@[NSStringPboardType] owner:self];[board setString:@"Not an image" forType:NSStringPboardType];}
    else if(mode==2){[board declareTypes:@[NSFilenamesPboardType] owner:self];[board setPropertyList:@[callerFile()] forType:NSFilenamesPboardType];}
    else{[board declareTypes:@[NSTIFFPboardType] owner:self];[board setData:[image TIFFRepresentation] forType:NSTIFFPboardType];}
    [self dragImage:image at:[self convertPoint:NSZeroPoint toView:nil] offset:NSZeroSize
        event:event pasteboard:board source:self slideBack:YES];
}
- (NSDragOperation)draggingSourceOperationMaskForLocal:(BOOL)local {return mask;}
@end

/* Expose only public bitmap properties and view state. The guest examines
 * live playback through the actual window surface at the device density. */
static void inspectMovie(NSString *path)
{
    NSData *data=[NSData dataWithContentsOfFile:path];
    NSBitmapImageRep *bitmap=[NSBitmapImageRep imageRepWithData:data];
    if (!bitmap) {
        emit(@{@"event":@"decoded",@"readable":@(NO)}); return;
    }
    NSUInteger count=[[bitmap valueForProperty:NSImageFrameCount] unsignedIntegerValue];
    NSMutableArray *delays=[NSMutableArray array];
    NSBitmapImageRep *other=[bitmap copy];
    BOOL independent=[other bitmapData]!=[bitmap bitmapData];
    for (NSUInteger index=0;index<count;index++) {
        [other setProperty:NSImageCurrentFrame withValue:@(index)];
        independent&=[[bitmap valueForProperty:NSImageCurrentFrame] integerValue]==0;
        independent&=[[other valueForProperty:NSImageCurrentFrame] integerValue]==index;
        [delays addObject:[other valueForProperty:NSImageCurrentFrameDuration]];
        if ([other pixelsWide]==8 && [other pixelsHigh]==8 && index<4) {
            NSString *file=[path stringByAppendingFormat:@"-%ld.raw",(long)index];
            NSData *pixels=[NSData dataWithBytes:[other bitmapData] length:8*[other bytesPerRow]];
            if (![pixels writeToFile:file atomically:YES])abort();
        }
    }
    [other setProperty:NSImageCurrentFrame withValue:@(-1)];
    [other setProperty:NSImageCurrentFrame withValue:@(count)];
    BOOL bounded=[[other valueForProperty:NSImageCurrentFrame] integerValue]==count-1;
    [other release];
    emit(@{@"event":@"decoded",@"readable":@(YES),@"count":@(count),
           @"independent":@(independent),@"bounded":@(bounded),@"delays":delays,
           @"loops":[bitmap valueForProperty:NSImageLoopCount]?:[NSNull null],
           @"size":sizeArray([bitmap size]),@"samples":@([bitmap samplesPerPixel])});
}

@interface ImageWellProbe : NSObject <NSWindowDelegate> {
    NSWindow *window,*inactiveWindow;
    ImageWellPaper *paper;
    NSMutableArray *wells,*actions;
    NSTextField *entry,*next;
    ImageWellDragSource *source;
    NSImage *small,*large,*sourceImage,*pattern;
    id initialKeyboard;
    NSMutableDictionary *initialClipboard;
    NSArray *initialTypes;
    NSMutableData *input;
    NSDictionary *restorationReceipt;
    NSDictionary *stockDefaults;
    NSInteger menuActions;
    BOOL restored;
}
- (void)open;
@end

@implementation ImageWellProbe
- (void)changed:(NSImageView *)sender
{
    NSImage *image=[sender image];
    NSDictionary *row=@{@"event":@"action",@"index":@([wells indexOfObjectIdenticalTo:sender]),
        @"hasImage":@(image!=nil),@"size":sizeArray(image?[image size]:NSZeroSize),@"sample":sample(image)};
    [actions addObject:row];emit(row);
}
- (void)custom:(id)sender {menuActions++;emit(@{@"event":@"menu-action",@"count":@(menuActions)});}
- (NSImage *)imageForCode:(int)code
{
    switch(code){case 1:return small;case 2:return large;case 3:return sourceImage;case 4:return pattern;default:return nil;}
}
- (NSArray *)validation:(NSImageView *)well
{
    SEL selectors[]={@selector(copy:),@selector(cut:),@selector(paste:),@selector(delete:)};
    NSMutableArray *flags=[NSMutableArray array];
    for(int i=0;i<4;i++){
        NSMenuItem *item=[[[NSMenuItem alloc] initWithTitle:@"" action:selectors[i] keyEquivalent:@""] autorelease];
        [flags addObject:@([well validateMenuItem:item])];
    }
    return flags;
}
- (NSDictionary *)info:(NSImageView *)view
{
    NSImageCell *cell=[view cell];NSRect f=[view frame],b=[view bounds];NSImage *image=[view image];
    NSString *role=[view respondsToSelector:@selector(accessibilityRole)]?[view accessibilityRole]:nil;
    NSArray *attributes=[view respondsToSelector:@selector(accessibilityAttributeNames)]?[view accessibilityAttributeNames]:nil;
    NSArray *axActions=[view respondsToSelector:@selector(accessibilityActionNames)]?[view accessibilityActionNames]:nil;
    return @{@"x":@(NSMinX(f)),@"y":@(NSMinY(f)),@"w":@(NSWidth(f)),@"h":@(NSHeight(f)),
        @"windowY":@(lround(NSMaxY([view convertRect:b toView:nil]))-1),
        @"style":@([view imageFrameStyle]),@"enabled":@([view isEnabled]),@"editable":@([view isEditable]),
        @"animates":@([view animates]),@"allows":@([view allowsCutCopyPaste]),@"highlighted":@([cell isHighlighted]),@"opaque":@([view isOpaque]),
        @"focused":@([window isKeyWindow]&&[window firstResponder]==view),@"focusable":@([view acceptsFirstResponder]),
        @"flipped":@([view isFlipped]),@"hidden":@([view isHidden]),@"natural":sizeArray([cell cellSizeForBounds:b]),
        @"drawing":rectArray([cell drawingRectForBounds:b]),@"imageBounds":rectArray([cell imageRectForBounds:b]),
        @"alignment":@([view imageAlignment]),@"scaling":@([view imageScaling]),
        @"hasImage":@(image!=nil),@"imageSize":sizeArray(image?[image size]:NSZeroSize),@"sample":sample(image),
        @"axRole":role?:@"",@"axImageRole":@([role isEqual:NSAccessibilityImageRole]),
        @"axTitle":[view respondsToSelector:@selector(accessibilityLabel)]?([view accessibilityLabel]?:@""):@"",
        @"axAttributes":attributes?:@[],@"axTitleAttribute":@([attributes containsObject:NSAccessibilityTitleAttribute]),
        @"axHasValue":@([attributes containsObject:NSAccessibilityValueAttribute]),
        @"axTitleSettable":@([view respondsToSelector:@selector(accessibilityIsAttributeSettable:)]&&[view accessibilityIsAttributeSettable:NSAccessibilityTitleAttribute]),
        @"axActions":axActions?:@[],@"axShowMenu":@([axActions containsObject:NSAccessibilityShowMenuAction]),
        @"axValueSettable":@([view respondsToSelector:@selector(accessibilityIsAttributeSettable:)]&&[view accessibilityIsAttributeSettable:NSAccessibilityValueAttribute]),
        @"validation":[self validation:view],@"respondsCopy":@([view respondsToSelector:@selector(copy:)]),
        @"identity":[NSString stringWithFormat:@"%p",view]};
}
- (void)state
{
    [window displayIfNeeded];[window flushWindow];
    NSMutableArray *controls=[NSMutableArray array];for(NSImageView *well in wells)[controls addObject:[self info:well]];
    NSResponder *first=[window firstResponder];
    NSString *focus=first==[entry currentEditor]||first==entry?@"entry":first==[next currentEditor]||first==next?@"next":
        [wells containsObject:first]?@"well":@"other";
    NSPasteboard *board=[NSPasteboard generalPasteboard];NSImage *clipboard=nil;
    if([NSImage canInitWithPasteboard:board])clipboard=[[[NSImage alloc] initWithPasteboard:board] autorelease];
    emit(@{@"event":@"state",@"controls":controls,@"stockDefaults":stockDefaults,@"active":@([window isKeyWindow]),@"scale":@([window backingScaleFactor]),
        @"first":focus,@"actions":actions,@"menuActions":@(menuActions),@"source":rectArray([source frame]),
        @"clipboardImage":@(clipboard!=nil),@"clipboardSize":sizeArray(clipboard?[clipboard size]:NSZeroSize),@"clipboardSample":sample(clipboard),
        @"command_key":[[NSUserDefaults standardUserDefaults] stringForKey:@"GSFirstCommandKey"]?:@"Alt_L"});
}
- (void)restore
{
    if(restored){emit(restorationReceipt);return;}restored=YES;
    NSUserDefaults *defaults=[NSUserDefaults standardUserDefaults];
    NSMutableDictionary *domain=[NSMutableDictionary dictionaryWithDictionary:[defaults persistentDomainForName:NSGlobalDomain]?:@{}];
    if(initialKeyboard)[domain setObject:initialKeyboard forKey:@"NSKeyboardUIMode"];else [domain removeObjectForKey:@"NSKeyboardUIMode"];
    [defaults setPersistentDomain:domain forName:NSGlobalDomain];[defaults synchronize];
    NSPasteboard *board=[NSPasteboard generalPasteboard];[board declareTypes:initialTypes?:@[] owner:nil];
    for(NSString *type in initialClipboard)[board setData:initialClipboard[type] forType:type];
    BOOL clipboardRestored=[[NSSet setWithArray:localTypes(board)] isEqual:[NSSet setWithArray:initialTypes?:@[]]];
    for(NSString *type in initialClipboard)clipboardRestored&=[localData([board dataForType:type]) isEqual:initialClipboard[type]];
    id keyboard=[[defaults persistentDomainForName:NSGlobalDomain] objectForKey:@"NSKeyboardUIMode"];
    BOOL keyboardRestored=keyboard==initialKeyboard||[keyboard isEqual:initialKeyboard];
    restorationReceipt=[@{@"event":@"restored",@"clipboardTypes":initialTypes?:@[],@"clipboardRestored":@(clipboardRestored),@"keyboardRestored":@(keyboardRestored)} retain];
    emit(restorationReceipt);
}
- (void)wireKeyViews
{
    [entry setNextKeyView:wells[0]];[wells[0] setNextKeyView:next];[next setNextKeyView:entry];
}
- (void)configure:(NSArray *)parts
{
    int slot=[parts[1] intValue];if(slot<0||slot>=[wells count])return;
    NSImageView *well=wells[slot];
    BOOL flipped=[parts[13] boolValue];
    if(flipped!=[well isFlipped]){
        Class cls=flipped?[ImageWellFlippedView class]:[NSImageView class];
        NSImageView *replacement=[[[cls alloc] initWithFrame:[well frame]] autorelease];
        [replacement setTarget:self];[replacement setAction:@selector(changed:)];[replacement setToolTip:[well toolTip]];
        [well removeFromSuperview];[paper addSubview:replacement];[wells replaceObjectAtIndex:slot withObject:replacement];well=replacement;
    }
    [well setHidden:YES];[well setMenu:nil];
    [well setImageFrameStyle:[parts[2] intValue]];
    [well setFrame:NSMakeRect(18+(slot%3)*110,18+(slot/3)*82,[parts[3] intValue],[parts[4] intValue])];
    if([well imageFrameStyle]==NSImageFramePhoto){
        int current=lround(NSMaxY([well convertRect:[well bounds] toView:nil]))-1;
        int requested=[parts[14] intValue];
        int shift=((current-requested)%4+4)%4;
        NSPoint origin=[well frame].origin;origin.y+=shift;[well setFrameOrigin:origin];
    }
    [well setEditable:[parts[5] boolValue]];[well setEnabled:[parts[6] boolValue]];
    [well setAllowsCutCopyPaste:[parts[8] boolValue]];
    [[well cell] setHighlighted:[parts[7] boolValue]];
    [[well cell] setControlTint:[parts[9] boolValue]?NSGraphiteControlTint:NSBlueControlTint];
    [well setImage:[self imageForCode:[parts[10] intValue]]];
    [well setImageAlignment:[parts[11] intValue]];[well setImageScaling:[parts[12] intValue]];
    [well setHidden:NO];[well setNeedsDisplay:YES];[self wireKeyViews];
}
- (void)handle:(NSString *)line
{
    NSImageView *well=wells[0];NSArray *parts=[line componentsSeparatedByString:@" "];
    if([line isEqual:@"state"]){[self state];return;}
    if([line isEqual:@"restore"]){[self restore];return;}
    if([line isEqual:@"quit"]){[self restore];[NSApp stop:nil];return;}
    if([line isEqual:@"full-keyboard"])[NSApp setFullKeyboardAccessEnabled:YES];
    else if([line isEqual:@"focus-entry"]){[self wireKeyViews];[window makeFirstResponder:entry];}
    else if([line isEqual:@"clear"]){for(NSImageView *v in wells)[v setHidden:YES];}
    else if([line isEqual:@"reset-actions"]){[actions removeAllObjects];menuActions=0;}
    else if([line isEqual:@"natural"])[well sizeToFit];
    else if([line isEqual:@"show-inactive"]){[inactiveWindow orderFront:nil];}
    else if([line isEqual:@"inactive"]){[inactiveWindow makeKeyAndOrderFront:nil];}
    else if([line isEqual:@"active"]){[inactiveWindow orderOut:nil];[window makeKeyAndOrderFront:nil];}
    else if([line isEqual:@"menu"]){
        NSMenu *menu=[[[NSMenu alloc] initWithTitle:@"Image actions"] autorelease];
        id<NSMenuItem> item=[menu addItemWithTitle:@"Fixture action" action:@selector(custom:) keyEquivalent:@""];
        [item setTarget:self];[well setMenu:menu];
    }else if([line isEqual:@"no-menu"])[well setMenu:nil];
    else if([parts[0] isEqual:@"paper"]&&parts.count==4){
        NSColor *color=[NSColor colorWithDeviceRed:[parts[1] doubleValue]/255. green:[parts[2] doubleValue]/255.
          blue:[parts[3] doubleValue]/255. alpha:1];[paper setPaper:color];[window setBackgroundColor:color];
    }else if([parts[0] isEqual:@"slot"]&&parts.count==15)[self configure:parts];
    else if([parts[0] isEqual:@"image"]&&parts.count==2)[well setImage:[self imageForCode:[parts[1] intValue]]];
    else if([parts[0] isEqual:@"decode"] && parts.count==2) {
        inspectMovie(parts[1]);return;
    } else if([parts[0] isEqual:@"movie"] && parts.count==4) {
        NSImage *gif=[[[NSImage alloc] initWithContentsOfFile:parts[1]] autorelease];
        [well setFrameOrigin:NSMakePoint(20,20)];
        [well setAnimates:[parts[2] boolValue]];
        if([parts[3] intValue]) [gif setSize:NSMakeSize(72,52)];
        [well setImage:gif];
        [well setNeedsDisplay:YES];
    } else if([parts[0] isEqual:@"play"] && parts.count==2) {
        [well setAnimates:[parts[1] boolValue]];
    } else if([parts[0] isEqual:@"seek"] && parts.count==2) {
        NSBitmapImageRep *rep=(NSBitmapImageRep *)[[well image] bestRepresentationForDevice:nil];
        [rep setProperty:NSImageCurrentFrame withValue:@([parts[1] integerValue])];
    } else if([line isEqual:@"detach"]) {
        [well removeFromSuperview];
    } else if([line isEqual:@"attach"]) {
        [paper addSubview:well];[self wireKeyViews];
    } else if([parts[0] isEqual:@"lifetime"] && parts.count==2) {
        NSAutoreleasePool *pool=[NSAutoreleasePool new];
        NSImage *caller=[[NSImage alloc] initWithContentsOfFile:parts[1]];
        NSMutableArray *temporary=[NSMutableArray new];
        for(int i=0;i<12;i++){
            NSImageView *view=[[NSImageView alloc] initWithFrame:NSMakeRect(20,20,72,52)];
            [paper addSubview:view];[view setImage:caller];[temporary addObject:view];[view release];
        }
        [window display];
        for(NSImageView *view in temporary)[view removeFromSuperview];
        [temporary release];[pool drain];
        NSUInteger owners=[caller retainCount];[caller release];
        emit(@{@"event":@"lifetime",@"owners":@(owners),@"instances":@12});return;
    }
    else if([parts[0] isEqual:@"resize"]&&parts.count==3){
        NSRect frame=[well frame];frame.size=NSMakeSize([parts[1] doubleValue],[parts[2] doubleValue]);[well setFrame:frame];
    }
    else if([parts[0] isEqual:@"hidden"]&&parts.count==2)[well setHidden:[parts[1] boolValue]];
    else if([parts[0] isEqual:@"editable"]&&parts.count==2)[well setEditable:[parts[1] boolValue]];
    else if([parts[0] isEqual:@"enabled"]&&parts.count==2)[well setEnabled:[parts[1] boolValue]];
    else if([parts[0] isEqual:@"allows"]&&parts.count==2)[well setAllowsCutCopyPaste:[parts[1] boolValue]];
    else if([parts[0] isEqual:@"source"]&&parts.count==3)[source setMode:[parts[1] intValue] mask:[parts[2] intValue]];
    else if([parts[0] isEqual:@"invoke"]&&parts.count==2){
        SEL action=NSSelectorFromString([parts[1] stringByAppendingString:@":"]);[well performSelector:action withObject:nil];
    }else if([line isEqual:@"clipboard-file"]){
        NSPasteboard *board=[NSPasteboard generalPasteboard];[board declareTypes:@[NSFilenamesPboardType] owner:nil];
        [board setPropertyList:@[callerFile()] forType:NSFilenamesPboardType];
    }else if([parts[0] isEqual:@"clipboard"]&&parts.count==2){
        NSPasteboard *board=[NSPasteboard generalPasteboard];NSImage *image=[self imageForCode:[parts[1] intValue]];
        if(image){[board declareTypes:@[NSTIFFPboardType] owner:nil];[board setData:[image TIFFRepresentation] forType:NSTIFFPboardType];}
        else{[board declareTypes:@[NSStringPboardType] owner:nil];[board setString:@"Invalid image paste" forType:NSStringPboardType];}
    }
    [window displayIfNeeded];[window flushWindow];
}
- (void)poll:(NSTimer *)timer
{
    char buffer[8192];ssize_t count=read(STDIN_FILENO,buffer,sizeof(buffer));
    if(count==0){[self restore];[NSApp stop:nil];return;}
    if(count>0)[input appendBytes:buffer length:count];
    while(input.length){const char *bytes=input.bytes,*end=memchr(bytes,'\n',input.length);if(!end)break;
      NSUInteger n=end-bytes;NSString *line=[[[NSString alloc] initWithBytes:bytes length:n encoding:NSUTF8StringEncoding] autorelease];
      [input replaceBytesInRange:NSMakeRange(0,n+1) withBytes:NULL length:0];[self handle:line];}
}
- (void)open
{
    window=[[NSWindow alloc] initWithContentRect:NSMakeRect(0,0,365,300)
        styleMask:NSTitledWindowMask|NSClosableWindowMask backing:NSBackingStoreBuffered defer:NO];
    [window setTitle:@"Image Well Qualification GNUstep"];[window setDelegate:self];
    paper=[[[ImageWellPaper alloc] initWithFrame:NSMakeRect(0,0,365,300)] autorelease];[window setContentView:paper];
    [paper setPaper:[NSColor colorWithDeviceWhite:237./255 alpha:1]];
    small=[picture(23,17,0) retain];large=[picture(103,67,0) retain];sourceImage=[picture(31,21,1) retain];pattern=[picture(35,19,2) retain];
    [small setName:@"Qualification picture"];[large setName:@"Large qualification picture"];[pattern setName:@"Pattern qualification picture"];
    wells=[NSMutableArray new];actions=[NSMutableArray new];
    NSImageView *stock=[[[NSImageView alloc] initWithFrame:NSMakeRect(0,0,72,52)] autorelease];
    stockDefaults=[@{@"style":@([stock imageFrameStyle]),@"scaling":@([stock imageScaling]),@"alignment":@([stock imageAlignment]),
        @"editable":@([stock isEditable]),@"enabled":@([stock isEnabled]),@"allows":@([stock allowsCutCopyPaste]),
        @"animates":@([stock animates]),@"focusable":@([stock acceptsFirstResponder])} retain];
    for(int i=0;i<6;i++){
        NSImageView *well=[[[NSImageView alloc] initWithFrame:NSMakeRect(18+(i%3)*110,18+(i/3)*82,72,52)] autorelease];
        [well setImageFrameStyle:NSImageFrameGrayBezel];[well setEditable:YES];[well setAllowsCutCopyPaste:YES];
        [well setTarget:self];[well setAction:@selector(changed:)];
        [well setToolTip:[NSString stringWithFormat:@"Qualification well %d",i]];
        [paper addSubview:well];[wells addObject:well];[well setHidden:i!=0];
    }
    source=[[[ImageWellDragSource alloc] initWithFrame:NSMakeRect(190,252,31,21)] autorelease];
    [source setImage:sourceImage];[source setMode:0 mask:NSDragOperationCopy];[paper addSubview:source];
    if(![[sourceImage TIFFRepresentation] writeToFile:callerFile() atomically:YES])abort();
    entry=[[[NSTextField alloc] initWithFrame:NSMakeRect(18,252,150,22)] autorelease];[paper addSubview:entry];
    next=[[[NSTextField alloc] initWithFrame:NSMakeRect(230,252,100,22)] autorelease];[paper addSubview:next];
    [entry setStringValue:@"Focus entry"];[next setStringValue:@"Next"];
    inactiveWindow=[[NSWindow alloc] initWithContentRect:NSMakeRect(0,0,110,35) styleMask:NSTitledWindowMask
        backing:NSBackingStoreBuffered defer:NO];[inactiveWindow setTitle:@"Image Well Inactive"];
    [window setAutorecalculatesKeyViewLoop:NO];[self wireKeyViews];
    initialKeyboard=[[[[NSUserDefaults standardUserDefaults] persistentDomainForName:NSGlobalDomain] objectForKey:@"NSKeyboardUIMode"] retain];
    NSPasteboard *board=[NSPasteboard generalPasteboard];initialTypes=[localTypes(board) copy];initialClipboard=[NSMutableDictionary new];
    for(NSString *type in initialTypes){NSData *data=localData([board dataForType:type]);if(data)initialClipboard[type]=data;}
    input=[NSMutableData new];fcntl(STDIN_FILENO,F_SETFL,fcntl(STDIN_FILENO,F_GETFL)|O_NONBLOCK);
    [NSTimer scheduledTimerWithTimeInterval:.02 target:self selector:@selector(poll:) userInfo:nil repeats:YES];
    [window center];[window makeKeyAndOrderFront:nil];[self wireKeyViews];[window makeFirstResponder:entry];
}
- (void)windowWillClose:(NSNotification *)note {[self restore];[NSApp stop:nil];}
@end

int main(void)
{
    NSAutoreleasePool *pool=[NSAutoreleasePool new];[ImageWellApplication sharedApplication];
    NSMenu *menu=[[[NSMenu alloc] initWithTitle:@"Main"] autorelease];
    id<NSMenuItem> editItem=[menu addItemWithTitle:@"Edit" action:NULL keyEquivalent:@""];
    NSMenu *edit=[[[NSMenu alloc] initWithTitle:@"Edit"] autorelease];
    [edit addItemWithTitle:@"Cut" action:@selector(cut:) keyEquivalent:@"x"];
    [edit addItemWithTitle:@"Copy" action:@selector(copy:) keyEquivalent:@"c"];
    [edit addItemWithTitle:@"Paste" action:@selector(paste:) keyEquivalent:@"v"];
    [edit addItemWithTitle:@"Delete" action:@selector(delete:) keyEquivalent:@""];
    [editItem setSubmenu:edit];[NSApp setMainMenu:menu];
    ImageWellProbe *probe=[ImageWellProbe new];[probe open];[NSApp run];[pool drain];return 0;
}
