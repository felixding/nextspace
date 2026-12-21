/* Verify the self-drawn raster at native and fractional display densities. */
#include "../../Libraries/NativeUI/Tiger/TigerPushButton.h"
#include <assert.h>
#include <inttypes.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static uint64_t checksum = UINT64_C(14695981039346656037);

static void checkRaster(double scale, bool small, bool accent, bool enabled,
                        bool focused, double pulse, double offset)
{
  NXTTigerButtonRaster button = {
    .cell = {offset,offset,small ? 68 : 96,small ? 28 : 34},
    .scaleX = scale,.scaleY = scale,.small = small,.enabled = enabled,
    .accent = accent,.focused = focused,.pulse = pulse
  };
  size_t width = (size_t)ceil((button.cell.x+button.cell.width)*scale);
  size_t height = (size_t)ceil((button.cell.y+button.cell.height)*scale);
  size_t stride = width*4+13;
  uint8_t *first = malloc(stride*height), *second = malloc(stride*height);
  assert(first && second);
  memset(first,0x5a,stride*height);
  memset(second,0x5a,stride*height);
  assert(NXTTigerRasterPushButton(&button,width,height,stride,first));
  assert(NXTTigerRasterPushButton(&button,width,height,stride,second));
  assert(memcmp(first,second,stride*height) == 0);

  size_t transparent = 0, occupied = 0;
  for (size_t y=0; y<height; y++) {
    for (size_t x=0; x<width; x++) {
      uint8_t *pixel = first+y*stride+x*4;
      assert(pixel[0] <= pixel[3] && pixel[1] <= pixel[3] && pixel[2] <= pixel[3]);
      for (size_t channel=0; channel<4; channel++) {
        checksum ^= pixel[channel];
        checksum *= UINT64_C(1099511628211);
      }
      transparent += pixel[3] == 0;
      occupied += pixel[3] > 0;
      if (offset == 0 && width == button.cell.width*scale)
        assert(memcmp(pixel,first+y*stride+(width-1-x)*4,4) == 0);
    }
    for (size_t x=width*4; x<stride; x++) assert(first[y*stride+x] == 0x5a);
  }
  assert(transparent && occupied);
  uint8_t *middle = first+(height/2)*stride+(width/2)*4;
  assert(enabled ? middle[3] == 255 : middle[3] < 255);
  if (accent && enabled) assert(middle[2] > middle[0]);
  if (!accent && enabled) assert(middle[0] == middle[1] && middle[1] == middle[2]);
  free(first);
  free(second);
}

static void checkPixelTranslation(double scale)
{
  NXTTigerButtonRaster button = {.cell={.17,.11,68,28},.scaleX=scale,.scaleY=scale,
    .small=true,.enabled=true,.accent=true,.focused=true,.pulse=.4};
  size_t width=(size_t)ceil((button.cell.x+button.cell.width)*scale);
  size_t height=(size_t)ceil((button.cell.y+button.cell.height)*scale);
  uint8_t *original=malloc(width*height*4);
  uint8_t *translated=malloc((width+1)*(height+1)*4);
  assert(original && translated);
  assert(NXTTigerRasterPushButton(&button,width,height,width*4,original));
  button.cell.x+=1/scale;
  button.cell.y+=1/scale;
  assert(NXTTigerRasterPushButton(&button,width+1,height+1,(width+1)*4,translated));
  for (size_t y=0; y<height; y++)
    assert(memcmp(original+y*width*4,translated+((y+1)*(width+1)+1)*4,width*4)==0);
  free(original);
  free(translated);
}

int main(void)
{
  const double scales[] = {1,1.25,1.5,1.75,2};
  for (size_t i=0; i<sizeof(scales)/sizeof(scales[0]); i++) {
    checkRaster(scales[i],false,false,true,false,0,0);
    checkRaster(scales[i],false,true,true,true,.6,.22);
    checkRaster(scales[i],false,false,false,false,0,0);
    checkRaster(scales[i],true,false,true,false,0,.16);
    checkRaster(scales[i],true,true,true,false,0,0);
    checkRaster(scales[i],true,true,true,false,1,.24);
    checkRaster(scales[i],true,false,false,false,0,.16);
    checkPixelTranslation(scales[i]);
  }
  NXTTigerButtonRaster narrow = {.cell={0,0,5,17},.scaleX=1,.scaleY=1,.enabled=true};
  uint8_t pixels[5*17*4];
  memset(pixels,0xff,sizeof(pixels));
  assert(NXTTigerRasterPushButton(&narrow,5,17,20,pixels));
  for (size_t i=0; i<sizeof(pixels); i++) assert(pixels[i] == 0);
  assert(!NXTTigerRasterPushButton(&narrow,5,17,19,pixels));
  narrow.scaleX = NAN;
  assert(!NXTTigerRasterPushButton(&narrow,5,17,20,pixels));
  printf("Tiger push-button raster passed; five-density RGBA checksum %016" PRIx64 "\n",checksum);
}
