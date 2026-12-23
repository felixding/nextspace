include $(GNUSTEP_MAKEFILES)/common.make

PACKAGE_NAME = Tiger
BUNDLE_NAME = Tiger
BUNDLE_EXTENSION = .theme
VERSION = 0.1
Tiger_INSTALL_DIR = $(GNUSTEP_LIBRARY)/Themes
Tiger_PRINCIPAL_CLASS = NXTTigerTheme
Tiger_OBJC_FILES = NXTTigerTheme.m NXTTigerAccessibility.m NXTTigerTextAccessibility.m
Tiger_C_FILES = TigerPushButton.c Fitted/CapLayer.c Fitted/CapComposition.c Fitted/SliderRenderer.c Fitted/SegmentRenderer.c Fitted/FieldRenderer.c Fitted/AreaRenderer.c Fitted/RectComposition.c Fitted/ScrollerRenderer.c Fitted/PopupRenderer.c Fitted/PeriodicLayer.c Fitted/CoverageTransfer.c Fitted/MenuSurface.c Fitted/TranslucentSurface.c Fitted/Checkbox.c Fitted/CheckboxRenderer.c Fitted/CheckboxFocus.c Fitted/FocusLayer.c Fitted/CaptionLayer.c Fitted/RoundedLayer.c Fitted/RoundedRegistry.c Fitted/hidpi/LayerRaster.c Fitted/FittedButton.c Fitted/ProceduralButton.c \
  Fitted/ProceduralCaption.c Fitted/hidpi/LogicalReconstruction.c \
  Fitted/hidpi/SmoothConservation.c Fitted/hidpi/HidpiButton.c \
  Fitted/hidpi/sharpness/SharpCaption.c
Tiger_RESOURCE_FILES = Resources/Go-Medium.ttf Resources/Go-Regular.ttf Resources/Go-Fonts-LICENSE.txt
ADDITIONAL_GUI_LIBS += -ldl -lfontconfig $(shell pkg-config --libs gio-2.0)
ADDITIONAL_INCLUDE_DIRS += -IFitted $(shell pkg-config --cflags gio-2.0 atspi-2)

include $(GNUSTEP_MAKEFILES)/bundle.make
