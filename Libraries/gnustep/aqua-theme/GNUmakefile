include $(GNUSTEP_MAKEFILES)/common.make

PACKAGE_NAME = Aqua
BUNDLE_NAME = Aqua
BUNDLE_EXTENSION = .theme
VERSION = 0.1
Aqua_INSTALL_DIR = $(GNUSTEP_LIBRARY)/Themes
Aqua_PRINCIPAL_CLASS = NXTAquaTheme
Aqua_OBJC_FILES = NXTAquaTheme.m NXTAquaAccessibility.m
Aqua_C_FILES = TigerPushButton.c Fitted/FittedButton.c Fitted/ProceduralButton.c \
  Fitted/ProceduralCaption.c Fitted/hidpi/LogicalReconstruction.c \
  Fitted/hidpi/SmoothConservation.c Fitted/hidpi/HidpiButton.c \
  Fitted/hidpi/sharpness/SharpCaption.c
Aqua_RESOURCE_FILES = Resources/Go-Medium.ttf Resources/Go-Regular.ttf Resources/Go-Fonts-LICENSE.txt
ADDITIONAL_GUI_LIBS += -ldl -lfontconfig $(shell pkg-config --libs gio-2.0)
ADDITIONAL_INCLUDE_DIRS += $(shell pkg-config --cflags gio-2.0 atspi-2)

include $(GNUSTEP_MAKEFILES)/bundle.make
