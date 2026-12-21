/* Geometry assertions derived from the original 8H1619 replay. */
#include "../../Libraries/NativeUI/Tiger/TigerPushButton.h"
#include <assert.h>
#include <stdio.h>

int main(void)
{
  NXTTigerButtonMetrics regular = NXTTigerPushButtonMetrics(false);
  NXTTigerButtonMetrics small = NXTTigerPushButtonMetrics(true);
  assert(regular.height == 32 && regular.horizontalInset == 14);
  assert(small.height == 28 && small.horizontalInset == 13);
  NXTTigerRect face = NXTTigerPushButtonFace((NXTTigerRect){0,0,96,34},false);
  assert(face.x == 6 && face.y == 5 && face.width == 84 && face.height == 21);
  face = NXTTigerPushButtonFace((NXTTigerRect){0,0,68,28},true);
  assert(face.x == 5 && face.y == 4 && face.width == 58 && face.height == 18);
  NXTTigerRect hit = NXTTigerPushButtonHitRect((NXTTigerRect){0,0,96,34});
  assert(hit.x == 5 && hit.y == 3 && hit.width == 86 && hit.height == 24);
  hit = NXTTigerPushButtonHitRect((NXTTigerRect){7.25,11.5,68.5,30.5});
  assert(hit.x == 12.25 && hit.y == 13.5 && hit.width == 58.5 && hit.height == 22.5);
  hit = NXTTigerPushButtonHitRect((NXTTigerRect){0,0,9,17});
  assert(hit.width == 0 && hit.height == 17);
  puts("Tiger push-button metrics passed.");
}
