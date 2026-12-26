/* Stock NSImageView fixture for the Intel 8H1619 reference guest. */
#import <AppKit/AppKit.h>

@interface ImageWellPaper : NSView { NSColor *paper; }
- (void)setPaper:(NSColor *)color;
@end
@implementation ImageWellPaper
- (BOOL)isFlipped { return YES; }
- (BOOL)isOpaque { return YES; }
- (void)setPaper:(NSColor *)color { [color retain];[paper release];paper=color;[self setNeedsDisplay:YES]; }
- (void)drawRect:(NSRect)rect { [paper set];NSRectFill(rect); }
- (void)dealloc { [paper release];[super dealloc]; }
@end

@interface ImageWellFlippedReference : NSImageView @end
@implementation ImageWellFlippedReference
- (BOOL)isFlipped { return YES; }
@end

static NSImage *picture(int width,int height,BOOL alternate)
{
    NSBitmapImageRep *rep=[[[NSBitmapImageRep alloc] initWithBitmapDataPlanes:NULL
        pixelsWide:width pixelsHigh:height bitsPerSample:8 samplesPerPixel:4 hasAlpha:YES
        isPlanar:NO colorSpaceName:NSDeviceRGBColorSpace bytesPerRow:width*4 bitsPerPixel:32] autorelease];
    unsigned char *bytes=[rep bitmapData];
    for(int y=0;y<height;y++)for(int x=0;x<width;x++){
        unsigned char *p=bytes+4*(y*width+x);
        p[0]=alternate?17:255;p[1]=alternate?205:0;p[2]=alternate?87:255;p[3]=255;
    }
    NSImage *image=[[[NSImage alloc] initWithSize:NSMakeSize(width,height)] autorelease];
    [image addRepresentation:rep];[image setCacheMode:NSImageCacheNever];
    return image;
}

@interface ImageWellDragSource : NSView { NSImage *image; }
- (void)setImage:(NSImage *)value;
@end
@implementation ImageWellDragSource
- (void)setImage:(NSImage *)value { [value retain];[image release];image=value;[self setNeedsDisplay:YES]; }
- (void)dealloc { [image release];[super dealloc]; }
- (void)drawRect:(NSRect)rect { [image compositeToPoint:NSZeroPoint operation:NSCompositeSourceOver]; }
- (void)mouseDown:(NSEvent *)event
{
    NSPasteboard *board=[NSPasteboard pasteboardWithName:NSDragPboard];
    [board declareTypes:[NSArray arrayWithObject:NSTIFFPboardType] owner:self];
    [board setData:[image TIFFRepresentation] forType:NSTIFFPboardType];
    NSPoint origin=[self convertPoint:NSZeroPoint toView:nil];
    [self dragImage:image at:origin offset:NSZeroSize event:event pasteboard:board source:self slideBack:YES];
}
- (NSDragOperation)draggingSourceOperationMaskForLocal:(BOOL)local { return NSDragOperationCopy; }
@end

@interface ImageWellReference : NSObject {
    NSWindow *window;
    ImageWellPaper *paper;
    NSMutableArray *wells;
    NSTextField *entry,*status;
    NSImage *small,*large,*sourceImage;
    NSString *defaultSummary;
    BOOL images,showDefaults;
    int actions,customActions;
}
- (void)open;
@end

@implementation ImageWellReference
- (void)change:(id)sender { actions++; }
- (void)custom:(id)sender { customActions++; }
- (void)updateStatus:(id)timer
{
    if(showDefaults){[status setStringValue:defaultSummary];return;}
    id first=[window firstResponder];
    int index=(int)[wells indexOfObjectIdenticalTo:first];
    if(first==[entry currentEditor]||first==entry)index=-1;
    id image=[first isKindOfClass:[NSImageView class]]?[first image]:nil;
    NSSize size=image?[image size]:NSZeroSize;
    [status setStringValue:[NSString stringWithFormat:@"focus %d   image %.0fx%.0f   actions %d   menu %d",
        index,size.width,size.height,actions,customActions]];
}
- (void)toggleDefaults:(id)sender {showDefaults=!showDefaults;}
- (void)paperColor:(id)sender
{
    int colors[4][3]={{237,237,237},{0,0,0},{255,255,255},{79,122,166}};
    int i=[sender tag];
    NSColor *color=[NSColor colorWithDeviceRed:colors[i][0]/255. green:colors[i][1]/255. blue:colors[i][2]/255. alpha:1];
    [paper setPaper:color];[window setBackgroundColor:color];[window makeFirstResponder:entry];
}
- (void)toggleImages:(id)sender
{
    images=!images;
    for(int row=0;row<6;row++)for(int style=0;style<5;style++){
        NSImageView *view=[wells objectAtIndex:row*5+style];
        [view setImage:images&&row<4?(row==0?small:large):nil];
        [view setImageAlignment:row==0?NSImageAlignCenter:row==1?NSImageAlignTopLeft:row==2?NSImageAlignBottomRight:
            row==3?NSImageAlignLeft:row==4?NSImageAlignTop:NSImageAlignBottom];
        [view setImageScaling:row%3==0?NSScaleProportionally:row%3==1?NSScaleToFit:NSScaleNone];
    }
    [window makeFirstResponder:entry];
}
- (void)toggleMenu:(id)sender
{
    NSImageView *well=[wells objectAtIndex:2];
    if([well menu]){[well setMenu:nil];return;}
    NSMenu *menu=[[[NSMenu alloc] initWithTitle:@"Image actions"] autorelease];
    NSMenuItem *item=[menu addItemWithTitle:@"Fixture action" action:@selector(custom:) keyEquivalent:@""];
    [item setTarget:self];[well setMenu:menu];
}
- (void)button:(NSString *)title tag:(int)tag action:(SEL)action x:(int)x width:(int)width
{
    NSButton *button=[[[NSButton alloc] initWithFrame:NSMakeRect(x,488,width,25)] autorelease];
    [button setTitle:title];[button setBezelStyle:NSRoundedBezelStyle];[button setTarget:self];
    [button setAction:action];[button setTag:tag];[paper addSubview:button];
}
- (void)open
{
    window=[[NSWindow alloc] initWithContentRect:NSMakeRect(178,110,620,525)
        styleMask:NSTitledWindowMask|NSClosableWindowMask backing:NSBackingStoreBuffered defer:NO];
    [window setTitle:@"Original Tiger Image Wells"];
    paper=[[ImageWellPaper alloc] initWithFrame:NSMakeRect(0,0,620,525)];[window setContentView:paper];
    small=[picture(23,17,NO) retain];large=[picture(103,67,NO) retain];sourceImage=[picture(31,21,YES) retain];
    [small setName:@"Qualification picture"];[large setName:@"Large qualification picture"];
    wells=[NSMutableArray new];
    NSImageView *stock=[[NSImageView alloc] initWithFrame:NSMakeRect(0,0,72,52)];
    defaultSummary=[[NSString alloc] initWithFormat:@"Defaults: frame %d scale %d align %d edit %d enabled %d copy %d anim %d focus %d",
        (int)[stock imageFrameStyle],(int)[stock imageScaling],(int)[stock imageAlignment],[stock isEditable],
        [stock isEnabled],[stock allowsCutCopyPaste],[stock animates],[stock acceptsFirstResponder]];
    [stock release];
    for(int row=0;row<6;row++)for(int style=0;style<5;style++){
        int width=72,height=52;
        if(row==3){width=51;height=37;}
        if(row==4){
            const int minimum[5][2]={{20,20},{6,6},{18,21},{4,4},{4,4}};
            width=minimum[style][0];height=minimum[style][1];
        }
        if(row==5){width=13;height=17;}
        Class wellClass=row==3?[ImageWellFlippedReference class]:[NSImageView class];
        NSImageView *well=[[[wellClass alloc] initWithFrame:NSMakeRect(24+style*118,20+row*67,width,height)] autorelease];
        [well setImageFrameStyle:style];[well setEditable:row==0||row==2||row>=4];[well setEnabled:row!=2];
        [well setAllowsCutCopyPaste:YES];[well setTarget:self];[well setAction:@selector(change:)];
        [[well cell] setHighlighted:row==1];[paper addSubview:well];[wells addObject:well];
    }
    entry=[[[NSTextField alloc] initWithFrame:NSMakeRect(24,432,160,22)] autorelease];
    [paper addSubview:entry];[entry setStringValue:@"Focus entry"];
    [entry setNextKeyView:[wells objectAtIndex:0]];
    for(int i=0;i<4;i++)[[wells objectAtIndex:i] setNextKeyView:[wells objectAtIndex:i+1]];
    [[wells objectAtIndex:4] setNextKeyView:entry];
    ImageWellDragSource *source=[[[ImageWellDragSource alloc] initWithFrame:NSMakeRect(220,432,31,21)] autorelease];
    [source setImage:sourceImage];[paper addSubview:source];
    status=[[[NSTextField alloc] initWithFrame:NSMakeRect(24,460,568,20)] autorelease];
    [status setEditable:NO];[status setSelectable:NO];[status setBordered:NO];[status setDrawsBackground:NO];[paper addSubview:status];
    [self button:@"Neutral" tag:0 action:@selector(paperColor:) x:24 width:78];
    [self button:@"Black" tag:1 action:@selector(paperColor:) x:102 width:68];
    [self button:@"White" tag:2 action:@selector(paperColor:) x:170 width:68];
    [self button:@"Color" tag:3 action:@selector(paperColor:) x:238 width:74];
    [self button:@"Images" tag:4 action:@selector(toggleImages:) x:320 width:88];
    [self button:@"Menu" tag:5 action:@selector(toggleMenu:) x:415 width:78];
    [self button:@"Defaults" tag:6 action:@selector(toggleDefaults:) x:497 width:88];
    [window setAutorecalculatesKeyViewLoop:NO];
    NSColor *color=[NSColor colorWithDeviceWhite:237./255 alpha:1];
    [paper setPaper:color];[window setBackgroundColor:color];
    [window makeKeyAndOrderFront:nil];[window makeFirstResponder:entry];
    [NSApp activateIgnoringOtherApps:YES];
    [NSTimer scheduledTimerWithTimeInterval:.15 target:self selector:@selector(updateStatus:) userInfo:nil repeats:YES];
}
@end

int main(int argc,const char **argv)
{
    NSAutoreleasePool *pool=[[NSAutoreleasePool alloc] init];
    [NSApplication sharedApplication];
    NSMenu *main=[[[NSMenu alloc] initWithTitle:@"Main"] autorelease];
    NSMenuItem *app=[main addItemWithTitle:@"Image wells" action:NULL keyEquivalent:@""];
    NSMenu *application=[[[NSMenu alloc] initWithTitle:@"Image wells"] autorelease];
    [application addItemWithTitle:@"Quit" action:@selector(terminate:) keyEquivalent:@"q"];[app setSubmenu:application];
    NSMenuItem *editItem=[main addItemWithTitle:@"Edit" action:NULL keyEquivalent:@""];
    NSMenu *edit=[[[NSMenu alloc] initWithTitle:@"Edit"] autorelease];
    [edit addItemWithTitle:@"Cut" action:@selector(cut:) keyEquivalent:@"x"];
    [edit addItemWithTitle:@"Copy" action:@selector(copy:) keyEquivalent:@"c"];
    [edit addItemWithTitle:@"Paste" action:@selector(paste:) keyEquivalent:@"v"];
    [edit addItemWithTitle:@"Delete" action:@selector(delete:) keyEquivalent:@""];
    [editItem setSubmenu:edit];[NSApp setMainMenu:main];
    ImageWellReference *probe=[ImageWellReference new];[probe open];[NSApp run];[pool drain];return 0;
}
