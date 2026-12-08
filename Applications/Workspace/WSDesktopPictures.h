#import <Foundation/Foundation.h>
@class WSShellConnection;

@interface WSDesktopPictures : NSObject
{
  WSShellConnection *connection;
  NSMutableDictionary *settings, *rendered, *timers;
}
- (id)initWithConnection:(WSShellConnection *)shell;
- (NSDictionary *)preferences:(NSDictionary *)request;
- (void)updateOutputs;
- (void)advanceOnLogin;
- (void)invalidate;
@end
