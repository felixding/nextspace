/* Read and switch the active Workspace session mode via its public settings API. */
#import <AppKit/AppKit.h>
#include <dlfcn.h>
#include <stdio.h>
#include <string.h>

extern NSString *GSSessionServiceName(NSString *) __attribute__((weak));
@interface NSApplication (KeyboardAccess)
- (BOOL)isFullKeyboardAccessEnabled;
- (void)setFullKeyboardAccessEnabled:(BOOL)value;
@end

static NSDictionary *textEditState(void) {
  NSString *name=GSSessionServiceName?GSSessionServiceName(@"TextEdit"):@"TextEdit";
  NSConnection *connection=[NSConnection connectionWithRegisteredName:name host:@""];
  [connection setRequestTimeout:3];[connection setReplyTimeout:3];
  id app=[connection rootProxy];if(!app)return nil;
  NSMutableDictionary *state=[NSMutableDictionary dictionary];
  id windows=[app windows];
  for(NSUInteger i=0;i<[windows count];i++) {
    id window=[windows objectAtIndex:i];if(![window isVisible])continue;
    id document=[window delegate];
    if([document respondsToSelector:@selector(firstTextView)]) {
      id textView=[document firstTextView];NSString *text=[textView string];
      if(text) state[@"document"]=@{@"client_id":@([window windowNumber]),@"title":[window title],
        @"edited":@([window isDocumentEdited]),@"text":text};
    }
  }
  return state;
}

static int emit(NSDictionary *reply) {
  if(!reply)return 3;
  NSData *data=[NSJSONSerialization dataWithJSONObject:reply options:0 error:NULL];
  if(!data)return 4;
  fwrite([data bytes],1,[data length],stdout);fputc('\n',stdout);return 0;
}

int main(int argc,char **argv) {
  NSAutoreleasePool *pool=[NSAutoreleasePool new];
  [NSWorkspace sharedWorkspace];
  if(argc>1 && !strcmp(argv[1],"--textedit-state")) {
    int status=emit(textEditState());[pool drain];return status;
  }
  if(argc>1 && !strcmp(argv[1],"--keyboard-access")) {
    [NSApplication sharedApplication];
    NSUserDefaults *defaults=[NSUserDefaults standardUserDefaults];[defaults synchronize];
    if(argc>2) {
      if(!strcmp(argv[2],"full") || !strcmp(argv[2],"restricted"))
        [NSApp setFullKeyboardAccessEnabled:!strcmp(argv[2],"full")];
      else {
        NSMutableDictionary *global=[NSMutableDictionary dictionaryWithDictionary:
          [defaults persistentDomainForName:NSGlobalDomain]?:@{}];
        if(!strcmp(argv[2],"unset"))[global removeObjectForKey:@"NSKeyboardUIMode"];
        else global[@"NSKeyboardUIMode"]=@(strtol(argv[2],NULL,10));
        [defaults setPersistentDomain:global forName:NSGlobalDomain];[defaults synchronize];
      }
    }
    id mode=[[defaults persistentDomainForName:NSGlobalDomain] objectForKey:@"NSKeyboardUIMode"];
    int status=emit(@{@"full":@([NSApp isFullKeyboardAccessEnabled]),@"mode":mode?:[NSNull null]});
    [pool drain];return status;
  }
  void *library=dlopen("libSystemKit.so",RTLD_NOW|RTLD_LOCAL);
  if(!library) {fprintf(stderr,"%s\n",dlerror());return 1;}
  NSDictionary *(*request)(NSDictionary *)=dlsym(library,"OSERequestSessionSettings");
  if(!request)return 2;
  NSMutableDictionary *value=[NSMutableDictionary dictionaryWithObject:@"shell-mode" forKey:@"action"];
  if(argc>1) {
    NSString *mode=[NSString stringWithUTF8String:argv[1]];[value setObject:mode forKey:@"mode"];
    if([mode isEqual:@"aqua"])[value setObject:@"tiger" forKey:@"theme"];
  }
  int status=emit(request(value));[pool drain];return status;
}
