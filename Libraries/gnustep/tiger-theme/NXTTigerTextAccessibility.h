#import <AppKit/AppKit.h>
#include <gio/gio.h>

NSSecureTextFieldCell *NXTTigerSecureCell(id object);
BOOL NXTTigerAccessibleText(id object);
BOOL NXTTigerTextEditable(id object);
BOOL NXTTigerTextFocused(id object);
NSString *NXTTigerTextName(id object);
GVariant *NXTTigerTextProperty(id object,const gchar *name);
GVariant *NXTTigerTextMethod(id object,const gchar *interface,const gchar *name,GVariant *parameters);
