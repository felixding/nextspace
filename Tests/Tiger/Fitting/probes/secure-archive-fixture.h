/* Load untouched private Tiger NIBs in the test process with inert owners.
 * These owners keep the original outlets/actions without doing application work. */
@interface PDFDisplayView : NSView {
@public NSTextField *_passwordField,*_passwordPrompt;NSView *_passwordView;unsigned int received;
}
- (void)passwordEntered:(id)sender;
@end
@implementation PDFDisplayView
- (void)passwordEntered:(id)sender {if(sender==_passwordField)received++;}
@end

@interface pwController : NSWindowController {
@public id InfoButton,SecurityButton,ServerIcon,AddToKeychainCheckbox,CancelButton,ConnectButton;
 id RadioMatrix,RegisteredRadio,GuestRadio,PromptText,UsernameEdit,PasswordEdit;
 id SecuritySheet,OptionsSheet,InfoSheet,UsernameLabel,PasswordLabel,changePWSheet,actionPulldown;
}
@end
@implementation pwController
- (void)CloseSheet:(id)sender {}
- (void)ShowSecurity:(id)sender {}
- (void)AddToKeychain:(id)sender {}
- (void)ToggleUser:(id)sender {}
- (void)Cancel:(id)sender {}
- (void)Connect:(id)sender {}
- (void)ShowInfo:(id)sender {}
@end

@interface infoController : NSWindowController {
@public id serverNameText,preferredAddressText,authBrowser,protocolBrowser,addressBrowser,kerberosPrincipalText,systemTypeText;
}
@end
@implementation infoController
- (void)closeButtonAction:(id)sender {}
@end

@interface optController : NSWindowController {
@public id OKButton,CancelButton,PromptText,AllowSSHCheck,ClearTextCheck,ClearTextWarnCheck,HelpButton;
 id OwningController,changePWButton,sshWarnCheck;
}
@end
@implementation optController
- (void)OKAction:(id)sender {}
- (void)CancelAction:(id)sender {}
- (void)ToggleCleartext:(id)sender {}
- (void)changePWAction:(id)sender {}
- (void)ToggleSSHWarning:(id)sender {}
@end

@interface changePWController : NSObject {
@public id verifyPassword,newPassword,oldPassword,cancelButton,okButton,owningController,promptTextField;
}
@end
@implementation changePWController
- (void)cancelAction:(id)sender {}
- (void)okAction:(id)sender {}
@end

static BOOL StockSecureField(id field)
{
    return [field class]==[NSSecureTextField class] && [[field cell] class]==[NSSecureTextFieldCell class] &&
        [[field cell] echosBullets] && [field isEnabled] && [field isEditable] && [field isSelectable] && [field isBezeled];
}

static unsigned int CountSecureViews(NSView *view)
{
    unsigned int count=StockSecureField(view)?1:0;
    NSEnumerator *enumerator=[[view subviews] objectEnumerator];NSView *child;
    while((child=[enumerator nextObject]))count+=CountSecureViews(child);
    return count;
}

static BOOL LoadPDFPasswordView(NSString *directory,PDFDisplayView **ownerOut,NSArray **objectsOut)
{
    PDFDisplayView *owner=[[PDFDisplayView alloc] initWithFrame:NSZeroRect];NSArray *objects=nil;
    NSNib *nib=[[NSNib alloc] initWithContentsOfURL:[NSURL fileURLWithPath:[directory stringByAppendingPathComponent:@"PasswordView.nib"]]];
    BOOL loaded=NO;
    @try{loaded=[nib instantiateNibWithOwner:owner topLevelObjects:&objects];}
    @catch(NSException *exception){fprintf(stderr,"PDFKit NIB: %s\n",[[exception name] UTF8String]);}
    [nib release];
    NSTextField *field=owner->_passwordField;
    BOOL correct=loaded&&StockSecureField(field)&&NSWidth([field frame])==155&&NSHeight([field frame])==22&&
        [field target]==owner&&[NSStringFromSelector([field action]) isEqualToString:@"passwordEntered:"];
    if(correct){
        [NSApp sendAction:[field action] to:[field target] from:field];correct=owner->received==1;
    }
    if(correct&&ownerOut&&objectsOut){*ownerOut=owner;*objectsOut=[objects retain];}
    else [owner release];
    return correct;
}

static unsigned int LoadAFPPasswordView(NSString *directory)
{
    NSArray *before=[[NSApp windows] copy],*objects=nil;
    pwController *owner=[[pwController alloc] initWithWindow:nil];
    NSNib *nib=[[NSNib alloc] initWithContentsOfURL:[NSURL fileURLWithPath:[directory stringByAppendingPathComponent:@"Password.nib"]]];
    BOOL loaded=NO;unsigned int count=0;
    @try{loaded=[nib instantiateNibWithOwner:owner topLevelObjects:&objects];}
    @catch(NSException *exception){fprintf(stderr,"AFP NIB: %s\n",[[exception name] UTF8String]);}
    if(loaded&&StockSecureField(owner->PasswordEdit)){
        NSMutableSet *windows=[NSMutableSet set];NSEnumerator *list=[objects objectEnumerator];id object;
        while((object=[list nextObject])){
            if([object isKindOfClass:[NSWindow class]])[windows addObject:object];
            else if([object isKindOfClass:[NSView class]])count+=CountSecureViews(object);
        }
        list=[[NSApp windows] objectEnumerator];
        while((object=[list nextObject]))if(![before containsObject:object])[windows addObject:object];
        list=[windows objectEnumerator];while((object=[list nextObject]))count+=CountSecureViews([object contentView]);
    }
    NSArray *after=[[NSApp windows] copy];NSEnumerator *list=[after objectEnumerator];NSWindow *window;
    while((window=[list nextObject]))if(![before containsObject:window])[window orderOut:nil];
    [after release];[before release];[nib release];[owner release];return count;
}
