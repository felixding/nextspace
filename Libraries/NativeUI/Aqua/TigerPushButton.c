/* Dimensions from the Intel Tiger AppKit layout and tracking replays.
 * GPL-2.0-or-later. */
#include "TigerPushButton.h"
#include <math.h>
#include <stdlib.h>
#include <string.h>

NXTTigerButtonMetrics NXTTigerPushButtonMetrics(bool small)
{
  return small ? (NXTTigerButtonMetrics){28, 13, 18}
               : (NXTTigerButtonMetrics){32, 14, 21};
}

NXTTigerRect NXTTigerPushButtonFace(NXTTigerRect bounds, bool small)
{
  NXTTigerButtonMetrics metrics = NXTTigerPushButtonMetrics(small);
  double height = fmin(fmax(0, bounds.height-2), metrics.faceHeight);
  double inset = small ? 5 : 6;
  return (NXTTigerRect){bounds.x+inset, bounds.y+fmax(0,floor((bounds.height-height)/2)-1),
                        fmax(0,bounds.width-2*inset), height};
}

NXTTigerRect NXTTigerPushButtonHitRect(NXTTigerRect bounds)
{
  double inset = fmax(0,ceil((bounds.height-24)/2));
  return (NXTTigerRect){bounds.x+5, bounds.y+inset-(inset>0 ? 2 : 0),
                        fmax(0,bounds.width-10), fmax(0,bounds.height-2*inset)};
}

/* Independent gel lighting model. Sample a fixed grid in physical pixels,
 * composite in premultiplied integer color, then round to the image bytes. */
enum { PointUnit = 1024, ColorUnit = 65535, Samples = 4 };

typedef struct {
  int32_t left, top, right, bottom, radius;
} RoundedRect;

typedef struct {
  uint32_t r, g, b, a;
} Color;

typedef struct {
  int32_t position;
  Color color;
} Stop;

typedef struct {
  Stop rim[3], face[7];
  Color innerCap, outerCap, shadow[3], focus;
  int32_t innerReach, outerReach;
} Lighting;

static uint32_t component(double value)
{
  return (uint32_t)llround(fmin(fmax(value,0),1)*ColorUnit);
}

static Color rgba(double r, double g, double b, double a)
{
  return (Color){component(r),component(g),component(b),component(a)};
}

static Color gray(double value, double alpha)
{
  return rgba(value,value,value,alpha);
}

static uint32_t multiply(uint32_t a, uint32_t b)
{
  return (uint32_t)(((uint64_t)a*b+ColorUnit/2)/ColorUnit);
}

static uint32_t blendChannel(uint32_t a, uint32_t b, uint32_t weight)
{
  return (uint32_t)(((uint64_t)a*(ColorUnit-weight)+(uint64_t)b*weight+ColorUnit/2)/ColorUnit);
}

static Color blend(Color a, Color b, uint32_t weight)
{
  return (Color){blendChannel(a.r,b.r,weight),blendChannel(a.g,b.g,weight),
                 blendChannel(a.b,b.b,weight),blendChannel(a.a,b.a,weight)};
}

/* The destination is already premultiplied; the lighting color is straight. */
static Color over(Color destination, Color source)
{
  if (!source.a) return destination;
  if (source.a == ColorUnit) return source;
  uint32_t remain = ColorUnit-source.a;
  return (Color){blendChannel(destination.r,source.r,source.a),
                 blendChannel(destination.g,source.g,source.a),
                 blendChannel(destination.b,source.b,source.a),
                 source.a+multiply(destination.a,remain)};
}

static int32_t fixed(double points)
{
  return (int32_t)llround(points*PointUnit);
}

static RoundedRect rounded(NXTTigerRect rect, bool small)
{
  RoundedRect result = {fixed(rect.x),fixed(rect.y),fixed(rect.x+rect.width),
                        fixed(rect.y+rect.height),0};
  int32_t width = result.right-result.left;
  int32_t height = result.bottom-result.top;
  int32_t shortSide = width < height ? width : height;
  if (shortSide > 0)
    result.radius = shortSide*(small ? 43 : 50)/100;
  return result;
}

static NXTTigerRect expanded(NXTTigerRect rect, double outset, double down)
{
  return (NXTTigerRect){rect.x-outset,rect.y-outset+down,
                        rect.width+2*outset,rect.height+2*outset};
}

static bool inside(RoundedRect rect, int32_t x, int32_t y)
{
  if (x < rect.left || x >= rect.right || y < rect.top || y >= rect.bottom)
    return false;
  int32_t dx = 0, dy = 0;
  if (x < rect.left+rect.radius) dx = rect.left+rect.radius-x;
  else if (x > rect.right-rect.radius) dx = x-(rect.right-rect.radius);
  if (y < rect.top+rect.radius) dy = rect.top+rect.radius-y;
  else if (y > rect.bottom-rect.radius) dy = y-(rect.bottom-rect.radius);
  return (int64_t)dx*dx+(int64_t)dy*dy <= (int64_t)rect.radius*rect.radius;
}

static Color gradient(const Stop *stops, size_t count, RoundedRect rect, int32_t y)
{
  if (y <= rect.top) return stops[0].color;
  if (y >= rect.bottom) return stops[count-1].color;
  int32_t position = (int32_t)((int64_t)(y-rect.top)*ColorUnit/(rect.bottom-rect.top));
  for (size_t i=1; i<count; i++) {
    if (position <= stops[i].position) {
      uint32_t weight = (uint32_t)((int64_t)(position-stops[i-1].position)*ColorUnit/
                                  (stops[i].position-stops[i-1].position));
      return blend(stops[i-1].color,stops[i].color,weight);
    }
  }
  return stops[count-1].color;
}

static Color capColor(Color shade, RoundedRect rect, int32_t reach, int32_t x)
{
  int32_t distance = x-rect.left;
  if (rect.right-x < distance) distance = rect.right-x;
  if (reach > (rect.right-rect.left)/2) reach = (rect.right-rect.left)/2;
  if (reach <= 0 || distance >= reach) return (Color){0};
  if (distance < 0) distance = 0;
  shade.a = multiply(shade.a,(uint32_t)((int64_t)(reach-distance)*ColorUnit/reach));
  return shade;
}

static Lighting lightingFor(const NXTTigerButtonRaster *button, double height)
{
  bool accent = button->accent && button->enabled;
  double tint = fmin(fmax(button->pulse,0),1);
  double opacity = button->enabled ? 1 : .65;
  Color rimTop = gray(.32,opacity), rimMiddle = gray(.48,opacity), rimBottom = gray(.28,opacity);
  Color top = gray(.88,opacity), glint = gray(.985,opacity);
  Color shoulder = gray(button->small ? .885 : .91,opacity);
  Color belt = gray(button->small ? .90 : .865,opacity);
  Color bottom = gray(.99,opacity), foot = gray(.99,opacity);
  Color innerCap = gray(.20,(button->small ? .24 : .20)*opacity);
  Color outerCap = button->small || !button->enabled ? (Color){0} : gray(.15,.12);
  double innerReach = button->small ? .48 : .36;
  double outerReach = .40;
  double highlight = button->small && button->enabled && !accent ? .78 : .82;
  if (accent) {
    rimTop = rgba(.18-.07*tint,.23-.06*tint,.57-.07*tint,1);
    rimMiddle = rgba(.27-.08*tint,.43-.07*tint,.66-.07*tint,1);
    rimBottom = rgba(.32-.08*tint,.43-.10*tint,.50-.08*tint,1);
    outerCap = rgba(.09,.16,.38,.35);
    outerReach = .55;
    top = rgba(.585-.08*tint,.71-.06*tint,.885-.02*tint,1);
    glint = rgba(.75-.09*tint,.84-.07*tint,.95,1);
    shoulder = rgba(.528-.15*tint,.716-.12*tint,.926,1);
    belt = rgba(.46-.17*tint,.70-.12*tint,.98,1);
    bottom = rgba(.66-.15*tint,.91-.08*tint,1,1);
    foot = rgba(.676-.12*tint,.934-.10*tint,.995,1);
    innerCap = rgba(.13,.30,.61,.30);
    innerReach = .44;
    if (button->small) {
      top = rgba(.60-.03*tint,.71-.04*tint,.905-.01*tint,1);
      glint = rgba(.76-.03*tint,.82-.04*tint,.925-.02*tint,1);
      shoulder = rgba(.485-.14*tint,.695-.12*tint,.91-.04*tint,1);
      belt = rgba(.50-.20*tint,.705-.17*tint,.98-.12*tint,1);
      bottom = rgba(.685-.18*tint,.92-.15*tint,1-.14*tint,1);
      foot = rgba(.705-.10*tint,.87-.15*tint,.98-.12*tint,1);
      innerCap = rgba(.09,.22,.52,.48);
      innerReach = .65;
    }
  } else if (!button->enabled) {
    top = gray(.89,opacity);
    shoulder = gray(.91,opacity);
    belt = gray(.87,opacity);
    innerCap = gray(.38,.13);
    innerReach = .30;
  }
  return (Lighting){
    .rim = {{0,rimTop},{component(.45),rimMiddle},{ColorUnit,rimBottom}},
    .face = {{0,top},{component(.14),glint},{component(.42),shoulder},
             {component(.46),shoulder},{component(.49),belt},
             {component(highlight),bottom},{ColorUnit,foot}},
    .innerCap = innerCap, .outerCap = outerCap,
    .shadow = {gray(.23,.04*opacity),gray(.23,.085*opacity),gray(.23,.13*opacity)},
    .focus = rgba(.54,.76,.96,1),
    .innerReach = fixed(fmax(0,height-2)*innerReach),
    .outerReach = fixed(height*outerReach),
  };
}

static uint8_t averageByte(uint32_t sum)
{
  const uint32_t total = Samples*Samples*ColorUnit;
  return (uint8_t)((sum*255+total/2)/total);
}

bool NXTTigerRasterPushButton(const NXTTigerButtonRaster *button,
                              size_t width, size_t height,
                              size_t stride, uint8_t *pixels)
{
  if (!button || !pixels || !width || !height || width > 8192 || height > 8192 ||
      width*height > 8*1024*1024 || stride < width*4 || stride > SIZE_MAX/height ||
      !isfinite(button->scaleX) || !isfinite(button->scaleY) || button->scaleX < .25 ||
      button->scaleY < .25 || button->scaleX > 8 || button->scaleY > 8 ||
      !isfinite(button->pulse)) return false;
  NXTTigerRect cell = button->cell;
  if (!isfinite(cell.x) || !isfinite(cell.y) || !isfinite(cell.width) ||
      !isfinite(cell.height) || cell.x < 0 || cell.y < 0 || cell.width < 0 ||
      cell.height < 0 || cell.x+cell.width > 32768 || cell.y+cell.height > 32768)
    return false;
  NXTTigerRect local = {0,0,cell.width,cell.height};
  NXTTigerRect face = NXTTigerPushButtonFace(local,button->small);
  if (face.width <= 0 || face.height <= 0) {
    for (size_t y=0; y<height; y++) memset(pixels+y*stride,0,width*4);
    return true;
  }
  int32_t *sampleX = malloc(width*Samples*sizeof(*sampleX));
  if (!sampleX) return false;
  for (size_t x=0; x<width*Samples; x++)
    sampleX[x] = fixed((x+.5)/(Samples*button->scaleX)-cell.x);

  RoundedRect clip = rounded(local,false);
  clip.radius = 0;
  RoundedRect outer = rounded(face,button->small);
  RoundedRect inner = rounded(expanded(face,-1,0),button->small);
  RoundedRect shadows[3];
  for (int i=0; i<3; i++) {
    int step = 3-i;
    shadows[i] = rounded(expanded(face,step*.17,step*.65),button->small);
  }
  RoundedRect halos[7];
  uint32_t haloAlpha[7];
  for (int i=0; i<7; i++) {
    halos[i] = rounded(expanded(face,(7-i)*.55,0),button->small);
    haloAlpha[i] = component(.06+.075*i);
  }
  Lighting light = lightingFor(button,face.height);
  for (size_t y=0; y<height; y++) {
    int32_t sampleY[Samples];
    Color rowRim[Samples], rowFace[Samples];
    for (int k=0; k<Samples; k++) {
      sampleY[k] = fixed((y*Samples+k+.5)/(Samples*button->scaleY)-cell.y);
      rowRim[k] = gradient(light.rim,3,outer,sampleY[k]);
      rowFace[k] = gradient(light.face,7,inner,sampleY[k]);
    }
    for (size_t x=0; x<width; x++) {
      Color sum = {0};
      for (int v=0; v<Samples; v++) for (int u=0; u<Samples; u++) {
        int32_t px = sampleX[x*Samples+u], py = sampleY[v];
        if (!inside(clip,px,py)) continue;
        Color sample = {0};
        bool onFace = inside(outer,px,py);
        if (button->focused && button->enabled && !onFace) {
          for (int i=6; i>=0; i--) {
            if (inside(halos[i],px,py)) {
              Color halo = light.focus;
              halo.a = haloAlpha[i];
              sample = over(sample,halo);
              break;
            }
          }
        }
        if (!onFace || !button->enabled)
          for (int i=0; i<3; i++)
            if (inside(shadows[i],px,py)) sample = over(sample,light.shadow[i]);
        if (onFace) {
          sample = over(sample,rowRim[v]);
          sample = over(sample,capColor(light.outerCap,outer,light.outerReach,px));
          if (inside(inner,px,py)) {
            sample = over(sample,rowFace[v]);
            sample = over(sample,capColor(light.innerCap,inner,light.innerReach,px));
          }
        }
        sum.r += sample.r; sum.g += sample.g; sum.b += sample.b; sum.a += sample.a;
      }
      uint8_t *pixel = pixels+y*stride+x*4;
      pixel[0] = averageByte(sum.r); pixel[1] = averageByte(sum.g);
      pixel[2] = averageByte(sum.b); pixel[3] = averageByte(sum.a);
    }
  }
  free(sampleX);
  return true;
}
