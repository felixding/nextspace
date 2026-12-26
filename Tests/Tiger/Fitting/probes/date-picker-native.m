#import <AppKit/AppKit.h>
#include <fcntl.h>
#include <unistd.h>
#include <string.h>
#include <math.h>

@interface NSGraphicsContext (DateQualificationBacking)
- (BOOL)GSBackingAlignedRect:(NSRect)rectangle result:(NSRect *)aligned;
- (NSDictionary *)GSReadRectAtBackingScale:(NSRect)rectangle;
@end

@interface NSApplication (DateQualificationKeyboard)
- (void)setFullKeyboardAccessEnabled:(BOOL)value;
@end

@interface NSDatePicker (DateQualification)
- (BOOL)nxsThemedDatePicker;
- (NSString *)accessibilityRole;
- (NSArray *)accessibilityActionNames;
- (id)accessibilityAttributeValue:(NSString *)attribute;
- (BOOL)accessibilityIsAttributeSettable:(NSString *)attribute;
- (void)accessibilitySetValue:(id)value forAttribute:(NSString *)attribute;
@end

@interface NSDatePickerCell (DateQualificationGeometry)
- (NSRect)_textFrameForFrame:(NSRect)frame;
- (NSRect)_stepperFrameForFrame:(NSRect)frame;
- (NSArray *)_nxsDateSubfieldsSize:(NSSize *)size;
- (NSArray *)_editableFields;
- (CGFloat)_nxsTextAlignmentOffset:(NSRect)frame preferred:(NSSize)preferred;
- (NSInteger)_selectedFieldIndex;
- (NSDate *)_nxsDisplayedDate;
- (BOOL)_showsCalendar;
- (BOOL)_showsClock;
- (NSRect)_calendarFrameForFrame:(NSRect)frame;
- (NSRect)_clockFrameForFrame:(NSRect)frame;
- (NSRect)_nxsCalendarButton:(NSInteger)button frame:(NSRect)frame view:(NSView *)view;
- (NSRect)_dayCellRectAtRow:(NSInteger)row column:(NSInteger)column inFrame:(NSRect)frame ofView:(NSView *)view;
- (NSInteger)_dayAtRow:(NSInteger)row column:(NSInteger)column;
- (NSRect)_nxsClockMeridiemRect:(NSRect)clock view:(NSView *)view;
- (id)accessibilityAttributeValue:(NSString *)attribute;
- (void)setAllowsEmptyDate:(BOOL)flag;
@end

static void emit(NSDictionary *value)
{
    NSData *data=[NSJSONSerialization dataWithJSONObject:value options:0 error:NULL];
    fwrite([data bytes],1,[data length],stdout);fputc('\n',stdout);fflush(stdout);
}
@interface DateProbeApplication : NSApplication @end
@implementation DateProbeApplication
- (void)sendEvent:(NSEvent *)event
{
    if([event type]==NSKeyDown||[event type]==NSFlagsChanged)
        emit(@{@"event":@"key",@"flags":@([event modifierFlags]),@"code":@([event keyCode]),@"characters":[event characters]?:@""});
    [super sendEvent:event];
}
@end
static id epoch(NSDate *date){return date?@([date timeIntervalSince1970]):(id)[NSNull null];}
static NSDate *date(id value){return value&&value!=[NSNull null]?[NSDate dateWithTimeIntervalSince1970:[value doubleValue]]:nil;}
static NSArray *rect(NSRect value){return @[@(NSMinX(value)),@(NSMinY(value)),@(NSWidth(value)),@(NSHeight(value))];}
static NSArray *size(NSSize value){return @[@(value.width),@(value.height)];}
static NSDictionary *components(NSDatePicker *picker,NSDate *value)
{
    if(!value)return @{};
    NSCalendar *cal=[[([picker calendar]?:[NSCalendar currentCalendar]) copy] autorelease];
    [cal setTimeZone:[picker timeZone]?:[NSTimeZone defaultTimeZone]];
    NSDateComponents *parts=[cal components:NSCalendarUnitYear|NSCalendarUnitMonth|NSCalendarUnitDay|NSCalendarUnitHour|NSCalendarUnitMinute|NSCalendarUnitSecond fromDate:value];
    return @{@"year":@([parts year]),@"month":@([parts month]),@"day":@([parts day]),@"hour":@([parts hour]),@"minute":@([parts minute]),@"second":@([parts second])};
}

@interface DatePaper : NSView {NSColor *background;NSUInteger serial;}
- (void)setPaper:(NSColor *)value;
- (void)advancePresentation;
- (NSArray *)presentationColor;
@end
@implementation DatePaper
- (BOOL)isFlipped{return YES;}
- (BOOL)isOpaque{return YES;}
- (void)setPaper:(NSColor *)value{[background release];background=[value retain];[self setNeedsDisplay:YES];}
- (NSArray *)presentationColor
{
    return @[@(17+(serial*37)%211),@(19+(serial*59)%211),@(23+(serial*83)%211)];
}
- (void)advancePresentation{serial++;[self setNeedsDisplayInRect:NSMakeRect(635,405,10,8)];}
- (void)drawRect:(NSRect)region
{
    [(background?:[NSColor colorWithDeviceWhite:237./255 alpha:1]) set];NSRectFill(region);
    NSArray *color=[self presentationColor];
    [[NSColor colorWithDeviceRed:[color[0] doubleValue]/255 green:[color[1] doubleValue]/255
        blue:[color[2] doubleValue]/255 alpha:1] set];
    NSRectFill(NSMakeRect(635,405,10,8));
}
- (void)dealloc{[background release];[super dealloc];}
@end

@interface DateProbe : NSObject <NSWindowDelegate>
{
    NSWindow *window;
    DatePaper *paper;
    NSMutableArray *pickers,*actions,*validations;
    NSTextField *entry,*next;
    NSMutableData *input;
    id initialKeyboard;
    NSInteger menuActions;
    BOOL adjustDelegate;
}
@end

@implementation DateProbe
- (void)changed:(NSDatePicker *)sender
{
    NSDictionary *action=@{@"event":@"action",@"index":@([pickers indexOfObjectIdenticalTo:sender]),@"value":epoch([sender dateValue]),@"interval":@([sender timeInterval])};
    [actions addObject:action];emit(action);
}
- (void)datePickerCell:(NSDatePickerCell *)cell validateProposedDateValue:(NSDate **)value timeInterval:(NSTimeInterval *)interval
{
    [validations addObject:@{@"value":epoch(*value),@"interval":@(*interval)}];
    if(adjustDelegate&&*value){*value=[*value dateByAddingTimeInterval:1];*interval=3600;}
}
- (void)menuAction:(id)sender{menuActions++;}
- (void)wireKeyViews
{
    /* Reparenting a material in a clipping view severs its predecessor.
     * Rebuild both directions after the ordinary test hierarchy returns.
     * Reassigning the old successor alone can leave a stale reverse link. */
    [entry setNextKeyView:nil];
    for(NSView *picker in pickers)[picker setNextKeyView:nil];
    [next setNextKeyView:nil];
    [entry setNextKeyView:pickers[0]];[pickers[0] setNextKeyView:pickers[1]];
    [pickers[1] setNextKeyView:pickers[2]];[pickers[2] setNextKeyView:pickers[3]];
    [pickers[3] setNextKeyView:next];[next setNextKeyView:entry];
}
- (void)restoreKeyboard
{
    NSUserDefaults *defaults=[NSUserDefaults standardUserDefaults];
    NSMutableDictionary *domain=[NSMutableDictionary dictionaryWithDictionary:[defaults persistentDomainForName:NSGlobalDomain]?:@{}];
    if(initialKeyboard)[domain setObject:initialKeyboard forKey:@"NSKeyboardUIMode"];
    else [domain removeObjectForKey:@"NSKeyboardUIMode"];
    [defaults setPersistentDomain:domain forName:NSGlobalDomain];[defaults synchronize];
}
- (NSDictionary *)info:(NSDatePicker *)picker
{
    NSDatePickerCell *cell=[picker cell];NSRect f=[picker convertRect:[picker bounds] toView:paper];NSSize natural=[cell cellSize];
    NSMutableDictionary *row=[NSMutableDictionary dictionaryWithDictionary:@{
        @"x":@(NSMinX(f)),@"y":@(NSMinY(f)),@"w":@(NSWidth(f)),@"h":@(NSHeight(f)),@"natural":size(natural),
        @"style":@([picker datePickerStyle]),@"elements":@([picker datePickerElements]),@"mode":@([picker datePickerMode]),
        @"value":epoch([picker dateValue]),@"components":components(picker,[picker dateValue]),@"interval":@([picker timeInterval]),
        @"min":epoch([picker minDate]),@"max":epoch([picker maxDate]),@"locale":[[picker locale] localeIdentifier]?:@"",
        @"zone":[[picker timeZone] name]?:@"",@"string":[picker stringValue]?:@"",@"enabled":@([picker isEnabled]),
        @"focused":@([window firstResponder]==picker&&[window isKeyWindow]),@"focusable":@([picker acceptsFirstResponder]),
        @"flipped":@([picker isFlipped]),@"hidden":@([picker isHidden]),@"themed":@([picker nxsThemedDatePicker]),
        @"drawsBackground":@([picker drawsBackground]),@"bezeled":@([picker isBezeled]),@"bordered":@([picker isBordered]),
        @"identity":[NSString stringWithFormat:@"%p",picker],@"cellIdentity":[NSString stringWithFormat:@"%p",cell],
        @"axRole":[picker accessibilityRole]?:@"",@"axActions":[picker accessibilityActionNames]?:@[],
        @"axShowMenuConstant":NSAccessibilityShowMenuAction,
        @"axValue":epoch([cell accessibilityAttributeValue:NSAccessibilityValueAttribute]),
        @"axMin":epoch([cell accessibilityAttributeValue:NSAccessibilityMinValueAttribute]),
        @"axMax":epoch([cell accessibilityAttributeValue:NSAccessibilityMaxValueAttribute]),
        @"axComponents":[cell accessibilityAttributeValue:@"AXDateTimeComponents"]?:@0,
        @"axSettable":@([picker accessibilityIsAttributeSettable:NSAccessibilityValueAttribute]),@"menu":@([picker menu]!=nil)
    }];
    if([picker nxsThemedDatePicker]&&[picker datePickerStyle]==NSTextFieldAndStepperDatePickerStyle){
        NSRect text=[cell _textFrameForFrame:[picker bounds]];NSSize naturalText;
        NSArray *subfields=[cell _nxsDateSubfieldsSize:&naturalText];
        CGFloat offset=[cell _nxsTextAlignmentOffset:text preferred:naturalText];
        NSMutableArray *fields=[NSMutableArray array];
        for(NSDictionary *part in subfields){
            NSInteger index=[part[@"field"] integerValue];if(index<0)continue;
            NSRect box=[part[@"rect"] rectValue];box.origin.x+=NSMinX(text)+offset;
            box.origin.y=[picker isFlipped]?NSMaxY(text)-NSMinY(box)-NSHeight(box):NSMinY(text)+NSMinY(box);
            [fields addObject:@{@"index":@(index),@"pattern":[[cell _editableFields] objectAtIndex:index],
                @"text":part[@"text"],@"rect":rect([picker convertRect:box toView:paper])}];
        }
        row[@"textArea"]=rect([picker convertRect:text toView:paper]);
        row[@"stepper"]=rect([picker convertRect:[cell _stepperFrameForFrame:[picker bounds]] toView:paper]);
        row[@"fields"]=fields;row[@"selected"]=@([cell _selectedFieldIndex]);
    }
    if([picker nxsThemedDatePicker]&&[picker datePickerStyle]==NSClockAndCalendarDatePickerStyle){
        row[@"display"]=components(picker,[cell _nxsDisplayedDate]);
        if([cell _showsCalendar]){
            row[@"calendar"]=rect([picker convertRect:[cell _calendarFrameForFrame:[picker bounds]] toView:paper]);
            NSMutableArray *buttons=[NSMutableArray array],*days=[NSMutableArray array];
            for(NSInteger i=0;i<3;i++)[buttons addObject:rect([picker convertRect:[cell _nxsCalendarButton:i frame:[picker bounds] view:picker] toView:paper])];
            for(NSInteger y=0;y<6;y++)for(NSInteger x=0;x<7;x++){
                NSInteger day=[cell _dayAtRow:y column:x];if(!day)continue;
                NSRect box=[cell _dayCellRectAtRow:y column:x inFrame:[picker bounds] ofView:picker];
                [days addObject:@{@"day":@(day),@"rect":rect([picker convertRect:box toView:paper])}];
            }
            row[@"navigation"]=buttons;row[@"days"]=days;
        }
        if([cell _showsClock]){
            NSRect clock=[cell _clockFrameForFrame:[picker bounds]];
            row[@"clock"]=rect([picker convertRect:clock toView:paper]);
            if([picker dateValue])row[@"meridiem"]=rect([picker convertRect:[cell _nxsClockMeridiemRect:clock view:picker] toView:paper]);
        }
    }
    return row;
}
- (void)state
{
    [window displayIfNeeded];[window flushWindow];
    NSMutableArray *controls=[NSMutableArray array];for(NSDatePicker *picker in pickers)[controls addObject:[self info:picker]];
    NSResponder *first=[window firstResponder];
    NSString *focus=first==[entry currentEditor]||first==entry?@"entry":first==[next currentEditor]||first==next?@"next":[pickers containsObject:first]?@"picker":@"other";
    emit(@{@"event":@"state",@"controls":controls,@"first":focus,@"actions":actions,@"validations":validations,
        @"menuActions":@(menuActions),@"scale":@([window backingScaleFactor]),@"active":@([window isKeyWindow]),
        @"presentation":[paper presentationColor],
        @"command_key":[[NSUserDefaults standardUserDefaults] stringForKey:@"GSFirstCommandKey"]?:@"Alt_L",
        @"alternate_key":[[NSUserDefaults standardUserDefaults] stringForKey:@"GSFirstAlternateKey"]?:@"Super_L"});
}
- (void)defaults
{
    NSDatePicker *view=[[[NSDatePicker alloc] initWithFrame:NSMakeRect(0,0,100,30)] autorelease];
    NSDatePickerCell *cell=[[[NSDatePickerCell alloc] init] autorelease];
    emit(@{@"event":@"defaults",@"view":@{@"value":epoch([view dateValue]),@"bezeled":@([view isBezeled]),@"drawsBackground":@([view drawsBackground]),@"elements":@([view datePickerElements]),@"style":@([view datePickerStyle])},
        @"cell":@{@"value":epoch([cell dateValue]),@"bezeled":@([cell isBezeled]),@"drawsBackground":@([cell drawsBackground]),@"elements":@([cell datePickerElements])}});
}
- (void)archive
{
    NSDatePickerCell *cell=[pickers[0] cell];
    NSDatePickerCell *clone=[cell copy];
    NSData *data=[NSKeyedArchiver archivedDataWithRootObject:cell];
    NSDatePickerCell *decoded=[NSKeyedUnarchiver unarchiveObjectWithData:data];
    NSMutableDictionary *result=[NSMutableDictionary dictionaryWithDictionary:
        @{@"event":@"archive",@"copy":epoch([clone dateValue]),@"decoded":epoch([decoded dateValue]),
          @"copyElements":@([clone datePickerElements]),@"decodedElements":@([decoded datePickerElements]),
          @"copyInterval":@([clone timeInterval]),@"decodedInterval":@([decoded timeInterval]),
          @"decodedMin":epoch([decoded minDate]),@"decodedMax":epoch([decoded maxDate]),
          @"copyDetached":@([clone controlView]==nil),
          @"decodedTargetConditional":@([decoded target]==nil),
          @"decodedAction":@( [decoded action]==[cell action] ),
          @"decodedDrawsBackground":@([decoded drawsBackground])}];
    [clone release];
    result[@"originalAfterCopy"]=epoch([cell dateValue]);
    result[@"originalTarget"] = @([cell target]==self);
    emit(result);
}
/* A material fixture measures the visible bezel independently of the
 * adjacent stepper, using the normal clipping behavior of AppKit views.
 * Complete-control and interaction fixtures use the unmodified hierarchy. */
- (void)removeMaterialClip:(NSDatePicker *)picker
{
    if([picker superview]==paper)return;
    NSView *clip=[[picker superview] retain];
    NSRect frame=[picker convertRect:[picker bounds] toView:paper];
    [picker retain];[picker removeFromSuperview];[clip removeFromSuperview];
    [picker setFrame:frame];[paper addSubview:picker];[picker release];[clip release];
}
- (void)clipAfterText:(NSDatePicker *)picker
{
    NSRect frame=[picker frame],text=[[picker cell] _textFrameForFrame:[picker bounds]];
    CGFloat density=[window backingScaleFactor];
    /* Isolate the stepper horizontally. The material capture includes
     * the entire optical halo, including both outward-rounded edges. */
    NSRect visible=NSInsetRect(frame,0,-4);
    NSRect aligned=frame;
    [paper lockFocus];
    @try {
        NSGraphicsContext *context=[NSGraphicsContext currentContext];
        NSRect physical;
        if([context GSBackingAlignedRect:frame result:&physical])aligned=physical;
    } @finally { [paper unlockFocus]; }
    visible.size.width=NSMinX(aligned)+ceil(NSWidth(text)*density)/density-NSMinX(visible);
    NSView *clip=[[[NSView alloc] initWithFrame:visible] autorelease];
    [picker retain];[picker removeFromSuperview];[picker setFrameOrigin:NSMakePoint(0,4)];
    [clip addSubview:picker];[paper addSubview:clip];[picker release];
}
- (void)configure:(NSDictionary *)config
{
    NSInteger index=[config[@"index"] integerValue];if(index<0||index>=(NSInteger)pickers.count)return;
    NSDatePicker *picker=pickers[index];NSDatePickerCell *cell=[picker cell];
    [self removeMaterialClip:picker];
    if(config[@"delegate"]){adjustDelegate=[config[@"delegate"] integerValue]==2;[picker setDelegate:[config[@"delegate"] boolValue]?self:nil];}
    if(config[@"style"])[picker setDatePickerStyle:[config[@"style"] integerValue]];
    if(config[@"elements"])[picker setDatePickerElements:[config[@"elements"] integerValue]];
    if(config[@"mode"])[picker setDatePickerMode:[config[@"mode"] integerValue]];
    if(config[@"empty"])[cell setAllowsEmptyDate:[config[@"empty"] boolValue]];
    if(config[@"locale"])[picker setLocale:[[[NSLocale alloc] initWithLocaleIdentifier:config[@"locale"]] autorelease]];
    if(config[@"calendar"]||config[@"firstWeekday"]){
        NSCalendar *calendar=config[@"calendar"]?[[NSCalendar alloc] initWithCalendarIdentifier:config[@"calendar"]]:
            [[picker calendar] copy];
        if(config[@"firstWeekday"])[calendar setFirstWeekday:[config[@"firstWeekday"] integerValue]];
        [picker setCalendar:calendar];[calendar release];
    }
    if(config[@"zone"])[picker setTimeZone:[NSTimeZone timeZoneForSecondsFromGMT:[config[@"zone"] integerValue]]];
    if(config[@"min"])[picker setMinDate:date(config[@"min"])];
    if(config[@"max"])[picker setMaxDate:date(config[@"max"])];
    if(config[@"value"])[picker setDateValue:date(config[@"value"])];
    if(config[@"interval"])[picker setTimeInterval:[config[@"interval"] doubleValue]];
    if(config[@"enabled"])[picker setEnabled:[config[@"enabled"] boolValue]];
    if(config[@"editable"])[cell setEditable:[config[@"editable"] boolValue]];
    if(config[@"tint"])[cell setControlTint:[config[@"tint"] boolValue]?NSGraphiteControlTint:NSBlueControlTint];
    if([config[@"border"] boolValue])[picker setBordered:YES];
    else {
        if(config[@"border"])[picker setBordered:NO];
        if(config[@"bezel"])[picker setBezeled:[config[@"bezel"] boolValue]];
    }
    if(config[@"draws"])[picker setDrawsBackground:[config[@"draws"] boolValue]];
    if(config[@"background"]){NSArray *v=config[@"background"];[picker setBackgroundColor:[NSColor colorWithDeviceRed:[v[0] doubleValue]/255 green:[v[1] doubleValue]/255 blue:[v[2] doubleValue]/255 alpha:1]];}
    if(config[@"ink"])[picker setTextColor:[config[@"ink"] boolValue]?[NSColor controlTextColor]:[NSColor clearColor]];
    if(config[@"controlSize"])[cell setControlSize:[config[@"controlSize"] integerValue]];
    if(config[@"font"])[picker setFont:[NSFont systemFontOfSize:[config[@"font"] doubleValue]]];
    if(config[@"alignment"])[picker setAlignment:[config[@"alignment"] integerValue]];
    if(config[@"frame"]){NSArray *v=config[@"frame"];[picker setFrame:NSMakeRect([v[0] doubleValue],[v[1] doubleValue],[v[2] doubleValue],[v[3] doubleValue])];}
    if(config[@"natural"]&&[config[@"natural"] boolValue])[picker sizeToFit];
    if(config[@"hidden"])[picker setHidden:[config[@"hidden"] boolValue]];
    if(config[@"menu"]){
        NSMenu *menu=nil;
        if([config[@"menu"] boolValue]){
            menu=[[[NSMenu alloc] initWithTitle:@"Date options"] autorelease];
            NSMenuItem *item=[[[NSMenuItem alloc] initWithTitle:@"Date menu action" action:@selector(menuAction:) keyEquivalent:@""] autorelease];
            [item setTarget:self];[menu addItem:item];
        }
        [picker setMenu:menu];
    }
    if([config[@"clipAfterText"] boolValue])[self clipAfterText:picker];
    [picker setNeedsDisplay:YES];
}
/* Read the device pixels emitted by an ordinary redraw in AppKit,
 * independently of the compositor screenshot used for comparison. */
- (void)renderCapture:(NSDictionary *)request
{
    NSArray *box=request[@"rect"];
    NSRect area=NSMakeRect([box[0] doubleValue],[box[1] doubleValue],[box[2] doubleValue],[box[3] doubleValue]);
    CGFloat density=[window backingScaleFactor];
    NSInteger width=ceil(NSWidth(area)*density),height=ceil(NSHeight(area)*density);
    [paper setNeedsDisplay:YES];[window displayIfNeeded];
    NSDictionary *read=nil;
    [paper lockFocus];
    @try {
        NSGraphicsContext *context=[NSGraphicsContext currentContext];
        NSRect aligned;
        if([context GSBackingAlignedRect:area result:&aligned])area.origin=aligned.origin;
        area.size=NSMakeSize((width+.0001)/density,(height+.0001)/density);
        read=[context GSReadRectAtBackingScale:area];
    } @finally { [paper unlockFocus]; }
    NSSize measured=[[read objectForKey:@"Size"] sizeValue];
    NSData *pixels=[read objectForKey:@"Data"];
    BOOL ok=measured.width==width&&measured.height==height&&pixels.length==(NSUInteger)width*height*4;
    if(ok)ok=[pixels writeToFile:request[@"path"] atomically:NO];
    [window flushWindow];
    emit(@{@"event":@"native-render",@"ok":@(ok),@"size":size(measured),@"scale":@(density)});
}

- (void)handle:(NSString *)line
{
    if([line isEqual:@"state"]){[self state];return;}
    if([line isEqual:@"defaults"]){[self defaults];return;}
    if([line isEqual:@"archive"]){[self archive];return;}
    if([line isEqual:@"invalid-ax"]){
        id exceptionName=@"";NSInteger errorCode=0;
        @try { [pickers[0] accessibilitySetValue:@"invalid" forAttribute:NSAccessibilityValueAttribute]; }
        @catch(NSException *exception){
            exceptionName=[exception name];errorCode=[[[exception userInfo] objectForKey:NSAccessibilityErrorCodeExceptionInfo] integerValue];
        }
        emit(@{@"event":@"invalid-ax",@"name":exceptionName,@"code":@(errorCode)});return;
    }
    if([line hasPrefix:@"render "]){
        NSData *json=[[line substringFromIndex:7] dataUsingEncoding:NSUTF8StringEncoding];
        [self renderCapture:[NSJSONSerialization JSONObjectWithData:json options:0 error:NULL]];return;
    }
    if([line isEqual:@"quit"]){[self restoreKeyboard];[NSApp stop:nil];return;}
    if([line isEqual:@"focus-entry"]){[self wireKeyViews];[window makeFirstResponder:entry];}
    else if([line isEqual:@"full-keyboard"])[NSApp setFullKeyboardAccessEnabled:YES];
    else if([line isEqual:@"restore-keyboard"])[self restoreKeyboard];
    else if([line isEqual:@"reset-actions"]){[actions removeAllObjects];[validations removeAllObjects];menuActions=0;}
    else if([line hasPrefix:@"config "]){NSData *json=[[line substringFromIndex:7] dataUsingEncoding:NSUTF8StringEncoding];[self configure:[NSJSONSerialization JSONObjectWithData:json options:0 error:NULL]];}
    else if([line hasPrefix:@"paper "]){NSArray *v=[line componentsSeparatedByString:@" "];NSColor *color=[NSColor colorWithDeviceRed:[v[1] doubleValue]/255 green:[v[2] doubleValue]/255 blue:[v[3] doubleValue]/255 alpha:1];[paper setPaper:color];[window setBackgroundColor:color];}
    if([line hasPrefix:@"config "]||[line hasPrefix:@"paper "]||[line isEqual:@"focus-entry"])
        [paper advancePresentation];
    [window displayIfNeeded];[window flushWindow];
}
- (void)poll:(NSTimer *)timer
{
    char buffer[4096];ssize_t count=read(STDIN_FILENO,buffer,sizeof(buffer));
    if(count==0){[self restoreKeyboard];[NSApp stop:nil];return;}
    if(count>0)[input appendBytes:buffer length:count];
    while(input.length){const char *bytes=input.bytes,*end=memchr(bytes,'\n',input.length);if(!end)break;
        NSUInteger n=end-bytes;NSString *line=[[[NSString alloc] initWithBytes:bytes length:n encoding:NSUTF8StringEncoding] autorelease];
        [input replaceBytesInRange:NSMakeRange(0,n+1) withBytes:NULL length:0];[self handle:line];}
}
- (void)open
{
    NSSize allocation=NSMakeSize(650,415);
    window=[[NSWindow alloc] initWithContentRect:NSMakeRect(0,0,allocation.width,allocation.height) styleMask:NSTitledWindowMask|NSClosableWindowMask backing:NSBackingStoreBuffered defer:NO];
    [window setTitle:@"Date Picker Qualification GNUstep"];[window setDelegate:self];
    paper=[[[DatePaper alloc] initWithFrame:NSMakeRect(0,0,allocation.width,allocation.height)] autorelease];[window setContentView:paper];
    pickers=[NSMutableArray new];actions=[NSMutableArray new];validations=[NSMutableArray new];
    const NSRect frames[]={{{148,18},{280,28}},{{32,90},{277,148}},{{350,90},{139,148}},{{509,90},{122,123}},{{32,272},{250,26}}};
    const NSDatePickerStyle styles[]={0,1,1,1,2};const NSDatePickerElementFlags flags[]={0xee,0xee,0xe0,0xe,0xe0};
    for(NSInteger i=0;i<5;i++){
        NSDatePicker *picker=[[[NSDatePicker alloc] initWithFrame:frames[i]] autorelease];
        [picker setDatePickerStyle:styles[i]];[picker setDatePickerElements:flags[i]];
        [picker setLocale:[[[NSLocale alloc] initWithLocaleIdentifier:@"en_US"] autorelease]];[picker setTimeZone:[NSTimeZone timeZoneForSecondsFromGMT:0]];
        [picker setDateValue:[NSDate dateWithTimeIntervalSince1970:1139912494]];[picker setTarget:self];[picker setAction:@selector(changed:)];
        [picker setToolTip:[NSString stringWithFormat:@"Qualification date %ld",(long)i]];
        [paper addSubview:picker];[pickers addObject:picker];
    }
    entry=[[[NSTextField alloc] initWithFrame:NSMakeRect(32,18,100,24)] autorelease];[entry setStringValue:@"Before"];[paper addSubview:entry];
    next=[[[NSTextField alloc] initWithFrame:NSMakeRect(466,18,160,24)] autorelease];[next setStringValue:@"After"];[paper addSubview:next];
    [self wireKeyViews];
    initialKeyboard=[[[[NSUserDefaults standardUserDefaults] persistentDomainForName:NSGlobalDomain] objectForKey:@"NSKeyboardUIMode"] retain];
    input=[NSMutableData new];fcntl(STDIN_FILENO,F_SETFL,O_NONBLOCK);
    [NSTimer scheduledTimerWithTimeInterval:.025 target:self selector:@selector(poll:) userInfo:nil repeats:YES];
    [window center];[window makeKeyAndOrderFront:nil];[window makeFirstResponder:entry];
}
- (void)windowWillClose:(NSNotification *)notification{[self restoreKeyboard];[NSApp stop:nil];}
@end

int main(void)
{
    @autoreleasepool {[NSTimeZone setDefaultTimeZone:[NSTimeZone timeZoneWithName:@"America/Los_Angeles"]];
        [DateProbeApplication sharedApplication];DateProbe *probe=[DateProbe new];[probe open];[NSApp run];[probe release];}
    return 0;
}
