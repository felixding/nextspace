/* AT-SPI text operations are backed by the stock AppKit field editor and text storage. */
#import "NXTTigerTextAccessibility.h"
#include <string.h>

@interface NSTextView (NXTCharacterGeometry)
- (NSRect)rectForCharacterRange:(NSRange)range;
@end

@interface NSTokenFieldCell (NXTTigerTokenAccessibilityGeometry)
- (NSRect)nxsTokenTextRectForRange:(NSRange)range bounds:(NSRect)bounds;
@end

NSSecureTextFieldCell *NXTTigerSecureCell(id object)
{
  if (![object isKindOfClass:[NSControl class]]) return nil;
  id cell = [(NSControl *)object cell];
  return [cell isKindOfClass:[NSSecureTextFieldCell class]] ? cell : nil;
}

static BOOL field(id object) {return [object isKindOfClass:[NSTextField class]];}
BOOL NXTTigerAccessibleText(id object)
{
  if(NXTTigerSecureCell(object)||[object isKindOfClass:[NSSecureTextField class]])return NO;
  if(field(object))return
    ([object isBezeled]||[object isEditable]||[object isSelectable]);
  return [object isKindOfClass:[NSTextView class]]&&![object isFieldEditor];
}
BOOL NXTTigerTextEditable(id object)
{
  return NXTTigerAccessibleText(object)&&[object isEditable]&&(!field(object)||[object isEnabled]);
}
static NSTextView *editor(id object,BOOL focus)
{
  if(!field(object)&&!NXTTigerSecureCell(object))return object;
  if(focus&&![object currentEditor])[[object window] makeFirstResponder:object];
  return (NSTextView *)[object currentEditor];
}
BOOL NXTTigerTextFocused(id object)
{
  NSTextView *view=editor(object,NO);
  return view&&[[view window] isKeyWindow]&&[[view window] firstResponder]==view;
}
NSString *NXTTigerTextName(id object)
{
  NSString *name=[object respondsToSelector:@selector(accessibilityLabel)]?[object accessibilityLabel]:nil;
  if(!name.length)name=[object toolTip];
  if(name.length)return name;
  NSSecureTextFieldCell *secure=NXTTigerSecureCell(object);
  if(secure)return [secure placeholderString] ?: @"Password field";
  if(field(object)){
    name=[[object cell] placeholderString];if(name.length)return name;
    if([object isKindOfClass:[NSSecureTextField class]])return @"Password field";
    return [object isKindOfClass:[NSComboBox class]]?@"Combo box":@"Text field";
  }
  return @"Text area";
}
static NSString *value(id object)
{
  NSTextView *active=editor(object,NO);
  return active?[active string]:[object stringValue];
}
static BOOL high(unichar u){return u>=0xd800&&u<=0xdbff;}
static BOOL low(unichar u){return u>=0xdc00&&u<=0xdfff;}
static NSUInteger utf16Offset(NSString *text,gint offset)
{
  NSUInteger length=text.length,index=0;
  if(offset<0)return length;
  while(offset>0&&index<length){
    unichar c=[text characterAtIndex:index++];
    if(high(c)&&index<length&&low([text characterAtIndex:index]))index++;
    offset--;
  }
  return index;
}
static gint scalarOffset(NSString *text,NSUInteger end)
{
  NSUInteger length=MIN(text.length,end);gint count=0;
  for(NSUInteger index=0;index<length;index++,count++){
    if(high([text characterAtIndex:index])&&index+1<length&&low([text characterAtIndex:index+1]))index++;
  }
  return count;
}
static NSRange nativeRange(NSString *text,gint start,gint end)
{
  NSUInteger a=utf16Offset(text,MAX(start,0)),b=utf16Offset(text,end);
  return NSMakeRange(a,b>=a?b-a:0);
}
static NSRange selection(id object)
{
  NSTextView *active=editor(object,NO);
  return active?[active selectedRange]:NSMakeRange(0,0);
}
static GVariant *rangeResult(NSString *text,NSRange range)
{
  return g_variant_new("(sii)",[[text substringWithRange:range] UTF8String],
    scalarOffset(text,range.location),scalarOffset(text,NSMaxRange(range)));
}
static BOOL selectRange(id object,NSRange range)
{
  if(![object isSelectable]||(field(object)&&![object isEnabled]))return NO;
  NSTextView *active=editor(object,YES);
  if(!active)return NO;
  [active setSelectedRange:range];[active scrollRangeToVisible:range];return YES;
}
static BOOL replace(id object,NSRange range,NSString *replacement)
{
  if(!NXTTigerTextEditable(object))return NO;
  NSTextView *active=editor(object,YES);
  if(!active)return NO;
  if([object isKindOfClass:[NSTokenField class]])[active setSelectedRange:range];
  if(![active shouldChangeTextInRange:range replacementString:replacement])return NO;
  [active replaceCharactersInRange:range withString:replacement];
  [active setSelectedRange:NSMakeRange(range.location+replacement.length,0)];[active didChangeText];return YES;
}
GVariant *NXTTigerTextProperty(id object,const gchar *name)
{
  if(!NXTTigerAccessibleText(object))return NULL;
  NSString *text=value(object);
  if(!strcmp(name,"CharacterCount"))return g_variant_new_int32(scalarOffset(text,text.length));
  if(!strcmp(name,"CaretOffset"))return g_variant_new_int32(scalarOffset(text,NSMaxRange(selection(object))));
  return NULL;
}
static NSRect extents(id object,NSRange range,guint coord)
{
  if([object isKindOfClass:[NSTokenField class]]&&range.length){
    NSTokenFieldCell *cell=[object cell];
    NSRect rect=[cell nxsTokenTextRectForRange:range bounds:[object bounds]];
    rect=[object convertRect:rect toView:nil];
    return coord==0?[[object window] convertRectToScreen:rect]:rect;
  }
  NSTextView *active=editor(object,NO);
  if(active){
    [[active layoutManager] ensureLayoutForTextContainer:[active textContainer]];
    NSRect rect=[active rectForCharacterRange:range];rect=[active convertRect:rect toView:nil];
    return coord==0?[[active window] convertRectToScreen:rect]:rect;
  }
  if(!field(object))return NSZeroRect;
  NSFont *font=[object font]?:[NSFont systemFontOfSize:13];NSString *text=value(object);
  NSRect bounds=[[object cell] titleRectForBounds:[object bounds]];
  NSRect rect=NSMakeRect(NSMinX(bounds)+2+[font widthOfString:[text substringToIndex:range.location]],NSMinY(bounds),
    [font widthOfString:[text substringWithRange:range]],NSHeight(bounds));
  rect=[object convertRect:rect toView:nil];return coord==0?[[object window] convertRectToScreen:rect]:rect;
}
static NSRange stringGranularity(id object,NSString *text,gint offset,guint granularity)
{
  NSUInteger index=utf16Offset(text,offset);if(index>=text.length)return NSMakeRange(text.length,0);
  if(granularity==0)return NSMakeRange(index,utf16Offset(text,offset+1)-index);
  if(granularity==1){
    NSTextView *active=editor(object,NO);
    if(active)return [active selectionRangeForProposedRange:NSMakeRange(index,0) granularity:NSSelectByWord];
    NSCharacterSet *space=[NSCharacterSet whitespaceAndNewlineCharacterSet];
    NSUInteger start=index,end=index+1;
    while(start&&![space characterIsMember:[text characterAtIndex:start-1]])start--;
    while(end<text.length&&![space characterIsMember:[text characterAtIndex:end]])end++;
    return NSMakeRange(start,end-start);
  }
  if(granularity==3)return [text lineRangeForRange:NSMakeRange(index,0)];
  return [text paragraphRangeForRange:NSMakeRange(index,0)];
}
GVariant *NXTTigerTextMethod(id object,const gchar *interface,const gchar *name,GVariant *parameters)
{
  if(!NXTTigerAccessibleText(object))return NULL;
  NSString *text=value(object);gint start=0,end=0,index=0;guint coord=0;
  if(!strcmp(interface,"org.a11y.atspi.Text")){
    if(!strcmp(name,"GetText")){
      g_variant_get(parameters,"(ii)",&start,&end);return g_variant_new("(s)",[[text substringWithRange:nativeRange(text,start,end)] UTF8String]);
    }
    if(!strcmp(name,"GetCharacterAtOffset")){
      g_variant_get(parameters,"(i)",&index);NSUInteger at=utf16Offset(text,index);guint scalar=0;
      if(index>=0&&at<text.length){scalar=[text characterAtIndex:at];if(high(scalar)&&at+1<text.length&&low([text characterAtIndex:at+1]))scalar=0x10000+((scalar-0xd800)<<10)+[text characterAtIndex:at+1]-0xdc00;}
      return g_variant_new("(i)",(gint)scalar);
    }
    if(!strcmp(name,"GetStringAtOffset")){
      g_variant_get(parameters,"(iu)",&index,&coord);return rangeResult(text,stringGranularity(object,text,index,coord));
    }
    if(!strcmp(name,"SetCaretOffset")){
      g_variant_get(parameters,"(i)",&index);return g_variant_new("(b)",index>=0&&selectRange(object,nativeRange(text,index,index)));
    }
    if(!strcmp(name,"GetNSelections"))return g_variant_new("(i)",selection(object).length?1:0);
    if(!strcmp(name,"GetSelection")){
      g_variant_get(parameters,"(i)",&index);NSRange range=selection(object);
      return g_variant_new("(ii)",index==0?scalarOffset(text,range.location):-1,index==0?scalarOffset(text,NSMaxRange(range)):-1);
    }
    if(!strcmp(name,"AddSelection")||!strcmp(name,"SetSelection")){
      if(!strcmp(name,"SetSelection"))g_variant_get(parameters,"(iii)",&index,&start,&end);
      else g_variant_get(parameters,"(ii)",&start,&end);
      return g_variant_new("(b)",index==0&&start>=0&&end>=start&&selectRange(object,nativeRange(text,start,end)));
    }
    if(!strcmp(name,"RemoveSelection")){
      g_variant_get(parameters,"(i)",&index);return g_variant_new("(b)",index==0&&selectRange(object,NSMakeRange(NSMaxRange(selection(object)),0)));
    }
    if(!strcmp(name,"GetCharacterExtents")||!strcmp(name,"GetRangeExtents")){
      if(!strcmp(name,"GetCharacterExtents")){g_variant_get(parameters,"(iu)",&start,&coord);end=start+1;}
      else g_variant_get(parameters,"(iiu)",&start,&end,&coord);
      NSRect r=extents(object,nativeRange(text,start,end),coord);
      return g_variant_new("(iiii)",(gint)NSMinX(r),(gint)NSMinY(r),(gint)NSWidth(r),(gint)NSHeight(r));
    }
    if(!strcmp(name,"GetOffsetAtPoint")){
      gint x,y;g_variant_get(parameters,"(iiu)",&x,&y,&coord);gint found=-1;
      NSPoint point=NSMakePoint(x,y);NSTextView *active=editor(object,NO);
      if(active){
        NSPoint base=coord==0?[[active window] convertRectFromScreen:NSMakeRect(x,y,0,0)].origin:point;
        NSPoint local=[active convertPoint:base fromView:nil],origin=[active textContainerOrigin];
        local.x-=origin.x;local.y-=origin.y;
        NSLayoutManager *layout=[active layoutManager];NSTextContainer *container=[active textContainer];
        [layout ensureLayoutForTextContainer:container];
        NSUInteger glyph=[layout glyphIndexForPoint:local inTextContainer:container fractionOfDistanceThroughGlyph:NULL];
        if(glyph<[layout numberOfGlyphs]){
          NSRange range=[layout characterRangeForGlyphRange:NSMakeRange(glyph,1) actualGlyphRange:NULL];
          if(NSPointInRect(point,extents(object,range,coord)))found=scalarOffset(text,range.location);
        }
      }else{
        gint count=scalarOffset(text,text.length);
        for(gint i=0;i<count;i++)if(NSPointInRect(point,extents(object,nativeRange(text,i,i+1),coord))){found=i;break;}
      }
      return g_variant_new("(i)",found);
    }
  }else if(!strcmp(interface,"org.a11y.atspi.EditableText")){
    const gchar *utf8=NULL;
    if(!strcmp(name,"SetTextContents")){g_variant_get(parameters,"(&s)",&utf8);return g_variant_new("(b)",replace(object,NSMakeRange(0,text.length),[NSString stringWithUTF8String:utf8]));}
    if(!strcmp(name,"InsertText")){
      g_variant_get(parameters,"(i&si)",&start,&utf8,&end);NSString *insert=[NSString stringWithUTF8String:utf8];
      if(end>=0)insert=[insert substringToIndex:utf16Offset(insert,end)];
      return g_variant_new("(b)",start>=0&&replace(object,nativeRange(text,start,start),insert));
    }
    if(!strcmp(name,"DeleteText")){
      g_variant_get(parameters,"(ii)",&start,&end);return g_variant_new("(b)",start>=0&&end>=start&&replace(object,nativeRange(text,start,end),@""));
    }
    if(!strcmp(name,"CopyText")||!strcmp(name,"CutText")){
      g_variant_get(parameters,"(ii)",&start,&end);BOOL valid=start>=0&&end>=start&&selectRange(object,nativeRange(text,start,end));
      if(!strcmp(name,"CopyText")){if(valid)[editor(object,NO) copy:nil];return g_variant_new("()");}
      if(valid&&NXTTigerTextEditable(object)){[editor(object,NO) cut:nil];return g_variant_new("(b)",TRUE);}return g_variant_new("(b)",FALSE);
    }
    if(!strcmp(name,"PasteText")){
      g_variant_get(parameters,"(i)",&start);BOOL valid=NXTTigerTextEditable(object)&&start>=0&&selectRange(object,nativeRange(text,start,start));
      if(valid)[editor(object,NO) paste:nil];return g_variant_new("(b)",valid);
    }
  }
  return NULL;
}
