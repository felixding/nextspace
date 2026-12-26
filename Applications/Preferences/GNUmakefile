# -*- mode: makefile-gmake -*-

GNUSTEP_INSTALLATION_DOMAIN = LOCAL
include $(GNUSTEP_MAKEFILES)/common.make

#GNUSTEP_BUILD_DIR = /Users/me/Projects/==BUILD==/Preferences.build

#
# Application
#
VERSION = 0.5
PACKAGE_NAME = Preferences
APP_NAME = Preferences
$(APP_NAME)_APPLICATION_ICON = Mask.tiff

PANES = Localization Date Font Display Screen Keyboard Mouse Trackpad Printers \
	Network Bluetooth Sharing Accounts Sound Services Expert
SUBPROJECTS = $(addprefix Modules/,$(PANES))

#
# Resource files
#
$(APP_NAME)_RESOURCE_FILES = PaneIcons $(foreach pane,$(PANES),Modules/$(pane)/$(pane).preferences)

#
# Localization
#
$(APP_NAME)_LANGUAGES = English
$(APP_NAME)_LOCALIZED_RESOURCE_FILES = \
	Preferences.gorm \
	InfoPanel.gorm \
	Preferences.tiff \
	Preferences.png \
	ClockViewTile.tiff \
	WorldMap.tiff

#
# Header files
#
$(APP_NAME)_HEADER_FILES = Preferences.h
$(APP_NAME)_HEADER_FILES_INSTALL_DIR = $(GNUSTEP_SYSTEM_HEADERS)/apps

#
# Class files
#
$(APP_NAME)_OBJC_FILES = AppController.m PrefsController.m PrefsControls.m Preferences_main.m

#
# Makefiles
#
-include GNUmakefile.preamble
include $(GNUSTEP_MAKEFILES)/aggregate.make
include $(GNUSTEP_MAKEFILES)/application.make
-include GNUmakefile.postamble
