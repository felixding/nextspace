#!/usr/bin/env python3
"""Run pinned original Tiger replays before changing native controls."""
import argparse
import errno
from hashlib import sha256
import json
import os
import runpy
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
PRIVATE = ROOT / '.build/tiger'
REFERENCE = PRIVATE / 'reference'
EVIDENCE = REFERENCE / '.aqua-tab-input'
TASKS = {
    'stock-date-picker-reference': 'stock-date-picker/replay.py',
    'stock-disclosure-reference': 'stock-disclosure/replay.py',
    'stock-token-field-reference': 'stock-token-field/replay.py',
    'stock-token-field-quartz': 'stock-token-field/quartz.py',
    'ordinary-push-button-intel': 'ordinary-push-button-intel/verify.py',
    'ordinary-push-button-reference': 'ordinary-push-button-reference/verify.py',
    'ordinary-push-button-layout': 'ordinary-push-button-reference/layout.py',
    'ordinary-push-button-hit-geometry': 'ordinary-push-button-reference/hit_geometry.py',
    'ordinary-push-button-services-reference': 'ordinary-push-button-services/replay.py',
    'shared-appkit-small-button-layout': 'shared-general-caption/small_button_layout.py',
    'default-button-intel-timing': 'default-button-intel-qa/gate.py',
    'shared-caption-scale': 'shared-caption-scale/verify.py',
    'regular-checkbox-appkit': 'checkbox-draw-trace/appkit.py',
    'regular-checkbox-input': 'stock-checkbox/input-reference.py',
    'regular-checkbox-services': 'stock-checkbox/services.py',
    'regular-radio-intel-reference': 'radio-intel-reference/verify.py',
    'stock-radio-size-reference': 'radio-intel-reference/sizes.py',
    'stock-radio-action-reference': 'radio-intel-reference/action-reentry.py',
    'stock-radio-caption-reference': 'radio-intel-reference/captions.py',
    'stock-radio-constrained-caption-reference': 'radio-intel-reference/constrained-caption.py',
    'stock-radio-grid-reference': 'radio-intel-reference/grid.py',
    'stock-radio-horizontal-reference': 'radio-intel-reference/horizontal.py',
    'stock-radio-navigation-reference': 'radio-intel-reference/navigation.py',
    'regular-field-intel-reference': 'field-intel-reference/verify.py',
    'regular-area-intel-reference': 'area-intel-reference/verify.py',
    'regular-scroller-intel-reference': 'scroller-intel-reference/verify.py',
    'stock-search-field-reference': 'stock-search-field/replay.py',
    'stock-search-field-accessibility': 'stock-search-field/accessibility.py',
    'stock-search-field-default-font': 'stock-search-field/replay.py',
    'stock-search-field-editor-reference': 'stock-search-field/verify-active-editor.py',
    'stock-combo-box-reference': 'stock-combo-box/replay.py',
    'stock-secure-field-reference': 'stock-secure-field/replay.py',
    'stock-stepper-reference': 'stock-stepper/replay.py',
    'stock-progress-reference': 'stock-progress/replay.py',
    'stock-progress-services': 'stock-progress/accessibility.py',
    'stock-spinner-reference': 'stock-progress/spinner.py',
    'stock-image-well-reference': 'stock-image-well/replay.py',
    'stock-level-reference': 'stock-level/replay.py',
    'stock-level-services': 'stock-level/accessibility.py',
    'stock-color-well-reference': 'stock-color-well/replay.py',
    'regular-segment-intel-reference': 'segment-intel-reference/verify.py',
    'regular-slider-intel-reference': 'slider-intel-reference/gate.py',
    'regular-popup-intel-reference': 'popup-choice-intel-reference/verify.py',
    'closed-popup-caption-reference': 'closed-popup-caption/verify.py',
    'closed-popup-state-reference': 'closed-popup-state-reference/verify.py',
    'stock-closed-popup-reference': 'stock-closed-popup/original.py',
    'stock-popup-focus-reference': 'stock-popup-focus/original.py',
    'popup-native-dismissal-reference': 'popup-native-dismissal/verify.py',
    'popup-native-work-area-reference': 'popup-native-work-area/verify.py',
    'open-menu-caption-reference': 'menu-caption-reference/verify.py',
    'popup-viewport-reference': 'popup-viewport-intel/verify.py',
}
PANE_TASKS = {
    'shared-appkit-pane-orientations': 'shared-general-caption/pane_orientations.py',
    'shared-appkit-general-pane-layout': 'shared-general-caption/pane_layout.py',
    'regular-pane-tabs': 'pane-tab-layout/verify.py',
    'regular-pane-composition': 'pane-tab-composition/replay.py',
    'regular-pane-refined-stock': 'pane-owner-refinement-installed/gate.py',
    'shared-appkit-pane-keyboard': 'shared-general-caption/pane_keyboard.py',
    'stock-tab-view-reference': 'stock-tab-view/replay.py',
    'stock-tab-view-services': 'stock-tab-view/services.py',
}
TASKS.update(PANE_TASKS)
PANE_INPUTS = (
    '.aqua-tab-input/gtk4/pane-allocation/run-probe.py',
    '.aqua-tab-input/gtk4/provider/src/tiger/tabs.rgba',
    '.aqua-tab-input/pane-caption-proof/native-samples.json',
    '.aqua-tab-input/pane-owner-adapters/verify-host.py',
    '.aqua-tab-input/pane-owner-adapters/verify-installed.py',
    '.aqua-tab-input/pane-owner-refinement-installed/core/core-captures.sha256',
    '.aqua-tab-input/pane-owner-refinement-installed/core/installed.sha256',
    '.aqua-tab-input/pane-owner-refinement-installed/core/source.sha256',
    '.aqua-tab-input/pane-owner-refinement-installed/gate.py',
    '.aqua-tab-input/pane-owner-refinement-installed/guest-release.log',
    '.aqua-tab-input/pane-owner-refinement-installed/installed-primary.json',
    '.aqua-tab-input/pane-owner-refinement-installed/stage/candidate.sha256',
    '.aqua-tab-input/pane-tab-composition/commands.py',
    '.aqua-tab-input/pane-tab-composition/replay.py',
    '.aqua-tab-input/pane-tab-installed-qa/evidence/final-panes/120/gtk2-fitted-inactive-strip.png',
    '.aqua-tab-input/pane-tab-installed-qa/evidence/final-panes/120/gtk2-fitted-initial-strip.png',
    '.aqua-tab-input/pane-tab-installed-qa/evidence/final-panes/120/gtk3-fitted-inactive-strip.png',
    '.aqua-tab-input/pane-tab-installed-qa/evidence/final-panes/120/gtk3-fitted-initial-strip.png',
    '.aqua-tab-input/pane-tab-installed-qa/evidence/final-panes/120/gtk4-fitted-inactive-strip.png',
    '.aqua-tab-input/pane-tab-installed-qa/evidence/final-panes/120/gtk4-fitted-initial-strip.png',
    '.aqua-tab-input/pane-tab-installed-qa/evidence/final-panes/120/provider-fitted-active.png',
    '.aqua-tab-input/pane-tab-installed-qa/evidence/final-panes/120/provider-mouse-inactive.png',
    '.aqua-tab-input/pane-tab-installed-qa/evidence/final-panes/120/qt-fitted-inactive-strip.png',
    '.aqua-tab-input/pane-tab-installed-qa/evidence/final-panes/120/qt-fitted-initial-strip.png',
    '.aqua-tab-input/pane-tab-layout/build/pane-glyphs.bin',
    '.aqua-tab-input/pane-tab-layout/check-pixels.py',
    '.aqua-tab-input/pane-tab-layout/native.py',
    '.aqua-tab-input/pane-tab-layout/run-gtk.py',
    '.aqua-tab-input/pane-tab-layout/verify.py',
    '.aqua-tab-input/shared-general-caption/pane-orientations.json',
    '.aqua-tab-input/shared-general-caption/pane-reference.json',
    '.aqua-tab-input/shared-general-caption/pane_keyboard.py',
    '.aqua-tab-input/shared-general-caption/pane_layout.py',
    '.aqua-tab-input/shared-general-caption/pane_orientations.py',
    '.aqua-tab-input/stock-pane-keyboard/split-focus.json',
    '.aqua-tab-input/stock-pane-keyboard/split_focus.py',
    '.aqua-tab-input/stock-pane-tabs/ink.py',
    '.aqua-tab-input/stock-pane-tabs/native-ink.json',
    '.aqua-tab-input/stock-pane-tabs/original.py',
    '.aqua-tab-input/stock-pane-tabs/reference.json',
    '.aqua-tab-input/stock-tab-view/Measurement.m',
    '.aqua-tab-input/stock-tab-view/cases.json',
    '.aqua-tab-input/stock-tab-view/replay.py',
    '.aqua-tab-input/stock-tab-view/screen/left-0-00.npz',
    '.aqua-tab-input/stock-tab-view/screen/left-0-01.npz',
    '.aqua-tab-input/stock-tab-view/screen/left-0-02.npz',
    '.aqua-tab-input/stock-tab-view/screen/left-0-03.npz',
    '.aqua-tab-input/stock-tab-view/screen/left-1-04.npz',
    '.aqua-tab-input/stock-tab-view/screen/left-1-05.npz',
    '.aqua-tab-input/stock-tab-view/screen/left-1-06.npz',
    '.aqua-tab-input/stock-tab-view/screen/left-1-07.npz',
    '.aqua-tab-input/stock-tab-view/screen/left-2-08.npz',
    '.aqua-tab-input/stock-tab-view/screen/left-2-09.npz',
    '.aqua-tab-input/stock-tab-view/screen/left-2-10.npz',
    '.aqua-tab-input/stock-tab-view/screen/left-2-11.npz',
    '.aqua-tab-input/stock-tab-view/screen/measured-held-mini-left-graphite.png',
    '.aqua-tab-input/stock-tab-view/screen/measured-held-mini-left-narrow.png',
    '.aqua-tab-input/stock-tab-view/screen/measured-held-mini-right-graphite.png',
    '.aqua-tab-input/stock-tab-view/screen/measured-held-mini-right-narrow.png',
    '.aqua-tab-input/stock-tab-view/screen/measured-held-regular-left-graphite.png',
    '.aqua-tab-input/stock-tab-view/screen/measured-held-regular-left-narrow.png',
    '.aqua-tab-input/stock-tab-view/screen/measured-held-regular-right-graphite.png',
    '.aqua-tab-input/stock-tab-view/screen/measured-held-regular-right-narrow.png',
    '.aqua-tab-input/stock-tab-view/screen/measured-held-small-left-graphite.png',
    '.aqua-tab-input/stock-tab-view/screen/measured-held-small-left-narrow.png',
    '.aqua-tab-input/stock-tab-view/screen/measured-held-small-right-graphite.png',
    '.aqua-tab-input/stock-tab-view/screen/measured-held-small-right-narrow.png',
    '.aqua-tab-input/stock-tab-view/screen/measured-mini-left-fitted.png',
    '.aqua-tab-input/stock-tab-view/screen/measured-mini-left-narrow.png',
    '.aqua-tab-input/stock-tab-view/screen/measured-mini-right-fitted.png',
    '.aqua-tab-input/stock-tab-view/screen/measured-mini-right-narrow.png',
    '.aqua-tab-input/stock-tab-view/screen/measured-regular-left-fitted.png',
    '.aqua-tab-input/stock-tab-view/screen/measured-regular-left-narrow.png',
    '.aqua-tab-input/stock-tab-view/screen/measured-regular-right-fitted.png',
    '.aqua-tab-input/stock-tab-view/screen/measured-regular-right-narrow.png',
    '.aqua-tab-input/stock-tab-view/screen/measured-rotations-held.json',
    '.aqua-tab-input/stock-tab-view/screen/measured-rotations.json',
    '.aqua-tab-input/stock-tab-view/screen/measured-small-left-fitted.png',
    '.aqua-tab-input/stock-tab-view/screen/measured-small-left-narrow.png',
    '.aqua-tab-input/stock-tab-view/screen/measured-small-right-fitted.png',
    '.aqua-tab-input/stock-tab-view/screen/measured-small-right-narrow.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-mini-active-disabled.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-mini-active-held.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-mini-bottom-clear.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-mini-bottom-fitted.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-mini-bottom-focus.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-mini-bottom-graphite-appearance-focus.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-mini-bottom-graphite.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-mini-bottom-inactive.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-mini-bottom-narrow.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-mini-bottom-selected-disabled.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-mini-bottom-selected-focus.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-mini-clear.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-mini-left-clear-selected-focus.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-mini-left-clear.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-mini-left-fitted.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-mini-left-focus.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-mini-left-graphite-appearance-focus.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-mini-left-graphite.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-mini-left-inactive.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-mini-left-narrow.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-mini-left-selected-disabled.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-mini-left-selected-focus.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-mini-minimum-label.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-mini-right-clear.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-mini-right-fitted.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-mini-right-focus.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-mini-right-graphite-appearance-focus.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-mini-right-graphite.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-mini-right-inactive.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-mini-right-narrow.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-mini-right-selected-disabled.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-mini-right-selected-focus-last.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-mini-right-selected-focus.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-mini-single.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-mini-top-fitted.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-mini-top-focus.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-mini-top-graphite-appearance-focus.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-mini-top-graphite.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-mini-top-inactive.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-mini-top-narrow.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-mini-top-selected-disabled.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-mini-top-selected-focus.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-regular-active-disabled.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-regular-active-held.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-regular-blue-in-graphite-focus.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-regular-bottom-clear.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-regular-bottom-fitted.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-regular-bottom-focus.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-regular-bottom-graphite-appearance-focus.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-regular-bottom-graphite.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-regular-bottom-inactive.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-regular-bottom-narrow.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-regular-bottom-selected-disabled.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-regular-bottom-selected-focus.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-regular-clear.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-regular-clipped.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-regular-connection-prefix.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-regular-default-blue-focus.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-regular-four-fitted.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-regular-four-narrow.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-regular-graphite-focus.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-regular-left-clear.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-regular-left-fitted.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-regular-left-focus.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-regular-left-graphite-appearance-focus.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-regular-left-graphite.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-regular-left-inactive.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-regular-left-narrow.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-regular-left-selected-disabled.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-regular-left-selected-focus.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-regular-preferences-large-0.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-regular-preferences-large-1.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-regular-preferences-two-0.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-regular-preferences-two-1.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-regular-right-clear.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-regular-right-fitted.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-regular-right-focus.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-regular-right-graphite-appearance-focus.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-regular-right-graphite.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-regular-right-inactive.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-regular-right-narrow.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-regular-right-selected-disabled.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-regular-right-selected-focus.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-regular-single.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-regular-top-clear-selected-focus.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-regular-top-fitted.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-regular-top-focus-last.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-regular-top-focus.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-regular-top-graphite-appearance-focus.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-regular-top-graphite-appearance-selected-focus.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-regular-top-graphite-selected-focus.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-regular-top-graphite.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-regular-top-inactive.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-regular-top-narrow.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-regular-top-selected-disabled.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-regular-top-selected-focus-last.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-regular-top-selected-focus-middle.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-regular-top-selected-focus.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-regular-two.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-small-active-disabled.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-small-active-held.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-small-bottom-clear.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-small-bottom-fitted.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-small-bottom-focus.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-small-bottom-graphite-appearance-focus.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-small-bottom-graphite.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-small-bottom-inactive.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-small-bottom-narrow.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-small-bottom-selected-disabled.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-small-bottom-selected-focus.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-small-clear.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-small-left-clear.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-small-left-fitted.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-small-left-focus-first.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-small-left-focus.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-small-left-graphite-appearance-focus.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-small-left-graphite.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-small-left-inactive.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-small-left-narrow.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-small-left-selected-disabled.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-small-left-selected-focus.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-small-right-clear.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-small-right-fitted.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-small-right-focus.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-small-right-graphite-appearance-focus.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-small-right-graphite.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-small-right-inactive.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-small-right-narrow.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-small-right-selected-disabled.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-small-right-selected-focus.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-small-single.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-small-top-fitted.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-small-top-focus.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-small-top-graphite-appearance-focus.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-small-top-graphite.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-small-top-inactive.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-small-top-narrow.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-small-top-selected-disabled.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-small-top-selected-focus.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-tabless-4-0.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-tabless-4-1.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-tabless-5-0.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-tabless-5-1.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-tabless-6-0.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-tabless-6-1.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-tabless-default-4-0.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-tabless-default-4-1.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-tabless-default-5-0.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-tabless-default-5-1.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-tabless-default-6-0.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-tabless-default-6-1.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-tabless-default-flat-5-1.png',
    '.aqua-tab-input/stock-tab-view/screen/pane-tabless-default-flat-6-1.png',
    '.aqua-tab-input/stock-tab-view/screen/right-0-00.npz',
    '.aqua-tab-input/stock-tab-view/screen/right-0-01.npz',
    '.aqua-tab-input/stock-tab-view/screen/right-0-02.npz',
    '.aqua-tab-input/stock-tab-view/screen/right-0-03.npz',
    '.aqua-tab-input/stock-tab-view/screen/right-1-04.npz',
    '.aqua-tab-input/stock-tab-view/screen/right-1-05.npz',
    '.aqua-tab-input/stock-tab-view/screen/right-1-06.npz',
    '.aqua-tab-input/stock-tab-view/screen/right-1-07.npz',
    '.aqua-tab-input/stock-tab-view/screen/right-2-08.npz',
    '.aqua-tab-input/stock-tab-view/screen/right-2-09.npz',
    '.aqua-tab-input/stock-tab-view/screen/right-2-10.npz',
    '.aqua-tab-input/stock-tab-view/screen/right-2-11.npz',
    '.aqua-tab-input/stock-tab-view/screen/right-tight-0-01.npz',
    '.aqua-tab-input/stock-tab-view/screen/right-tight-0-03.npz',
    '.aqua-tab-input/stock-tab-view/screen/right-tight-1-05.npz',
    '.aqua-tab-input/stock-tab-view/screen/right-tight-1-07.npz',
    '.aqua-tab-input/stock-tab-view/screen/right-tight-2-09.npz',
    '.aqua-tab-input/stock-tab-view/screen/right-tight-2-11.npz',
    '.aqua-tab-input/stock-tab-view/screen/vm-cleanup.json',
    '.aqua-tab-input/stock-tab-view/services.py',
    '.aqua-tab-input/tiger-intel-reference/8h1619-boot/gpt-usb-dvd/intel-keyboard-mouse.png',
    '.aqua-tab-input/tiger-intel-reference/8h1619-boot/gpt-usb-dvd/intel-keyboard-mouse.ppm',
    '.aqua-tab-input/tiger-intel-reference/8h1619-boot/gpt-usb-dvd/intel-mouse-pane-inactive-clear.png',
    '.aqua-tab-input/tiger-intel-reference/8h1619-boot/gpt-usb-dvd/intel-mouse-pane-inactive-clear.ppm',
    '.aqua-tab-input/tiger-intel-reference/8h1619-boot/gpt-usb-dvd/intel-regular-pane-1x.json',
)
VERDICT = 'Tiger trace verified'
INPUTS = ROOT / 'docs/tiger/reference-inputs.json'


def verify_pin(name):
    entry = json.loads(INPUTS.read_text())['inputs'][name]
    path = REFERENCE / name
    actual = sha256(path.read_bytes()).hexdigest()
    if actual != entry['sha256']:
        raise RuntimeError(f'Original verifier changed: {name}')
    if entry.get('tracked') and sha256((ROOT / entry['tracked']).read_bytes()).hexdigest() != actual:
        raise RuntimeError(f'Relocated verifier differs from the pinned input: {name}')


def probe_read_only():
    try:
        fd = os.open(__file__, os.O_WRONLY)
    except OSError as error:
        if error.errno in (errno.EACCES, errno.EPERM, errno.EROFS):
            return
        raise
    os.close(fd)
    raise RuntimeError('Reference verifier has write access to source')


def run_sandbox(command):
    PRIVATE.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='replay-', dir=PRIVATE) as temporary:
        scratch = Path(temporary).resolve()
        profile = ('(version 1) (allow default) (deny file-write*) (deny network*) '
                   f'(deny file-read* (subpath {json.dumps(str(ROOT.parent / "aquaos"))})) '
                   f'(allow file-write* (subpath {json.dumps(str(scratch))})) '
                   '(allow file-write-data (literal "/dev/null"))')
        env = {**os.environ, 'TMPDIR': str(scratch), 'XDG_CACHE_HOME': str(scratch),
               'PYTHONDONTWRITEBYTECODE': '1'}
        env.pop('PYTHONOPTIMIZE', None)
        result = subprocess.run(['/usr/bin/sandbox-exec', '-p', profile, *command],
                                cwd=REFERENCE if REFERENCE.is_dir() else ROOT, env=env,
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, timeout=300)
    print(result.stdout, end='', flush=True)
    if result.returncode or result.stdout.splitlines()[-1:] != [VERDICT]:
        print('Tiger verification failed.', file=sys.stderr)
        return 1
    return 0


def verify(name):
    probe_read_only()
    if name == '--probe':
        with tempfile.TemporaryFile() as scratch:
            scratch.write(b'reference scratch probe')
    elif name in ('stock-controls-coverage', 'stock-controls-milestone'):
        check = 'coverage' if name.endswith('coverage') else 'milestone'
        subprocess.run([sys.executable, '-I', '-B', str(ROOT / 'Tests/Tiger/stock-controls.py'), check], check=True)
    elif name == "stock-disclosure-reference":
        for item in ("stock-disclosure/replay.py","pane-caption-proof/machine.py","pane-caption-proof/trace.py",
                     "checkbox-draw-trace/appkit.py","ordinary-push-button-reference/original.py",
                     "ordinary-push-button-reference/push_replay.py","ordinary-push-button-reference/events.py",
                     "ordinary-push-button-services/replay.py","appearance-tint-trace/native_checks.py"):
            verify_pin(".aqua-tab-input/"+item)
        verify_pin("preview/extract-artwork.py")
        if runpy.run_path(str(EVIDENCE/TASKS[name]))["verify"]() is not True:
            raise RuntimeError("Original disclosure and outline routes did not pass")
    elif name in PANE_TASKS:
        for item in PANE_INPUTS:
            verify_pin(item)
        os.environ.setdefault("LIBUNICORN_PATH", str(EVIDENCE / "scroller-trace"))
        script = EVIDENCE / PANE_TASKS[name]
        if name == "regular-pane-refined-stock":
            if runpy.run_path(str(script))["verify"]() is not True:
                raise RuntimeError("Original pane refinement replay did not pass")
        else:
            subprocess.run([sys.executable, '-I', '-B', str(script)], check=True)
    elif name in ('stock-token-field-reference','stock-token-field-quartz'):
        for item in ('replay.py','quartz.py'):
            verify_pin('.aqua-tab-input/stock-token-field/'+item)
        if runpy.run_path(str(EVIDENCE/TASKS[name]))['verify'](REFERENCE) is not True:
            raise RuntimeError('Original stock token field replay did not pass')
    elif name in ("default-button-intel-timing", "regular-slider-intel-reference"):
        verify_pin(".aqua-tab-input/" + TASKS[name])
        if runpy.run_path(str(EVIDENCE / TASKS[name]))["verify"]() is not True:
            raise RuntimeError("Original control replay did not pass")
    elif name in ("stock-search-field-reference", "stock-search-field-default-font"):
        for item in ("replay.py", "native-aqua-idle.ppm.gz", "native-aqua-focus.ppm.gz", "native-graphite-focus.ppm.gz"):
            verify_pin(".aqua-tab-input/stock-search-field/"+item)
        verify_pin(".aqua-tab-input/stock-field-focus/replay.py")
        os.environ.setdefault("LIBUNICORN_PATH", str(EVIDENCE / "scroller-trace"))
        if name == "stock-search-field-default-font":
            verify_pin(".aqua-tab-input/stock-search-field/gtk3-height/native-active.png")
        if runpy.run_path(str(EVIDENCE / TASKS[name]))["verify"](default_font=name=="stock-search-field-default-font") is not True:
            raise RuntimeError("Original search field replay did not pass")
    elif name == "stock-search-field-editor-reference":
        for item in ("verify-active-editor.py", "active-editor-native.log"):
            verify_pin(".aqua-tab-input/stock-search-field/"+item)
        subprocess.run([sys.executable, '-I', '-B', str(EVIDENCE / TASKS[name]), str(EVIDENCE/'stock-search-field/active-editor-native.log')], check=True)
    elif name == "stock-combo-box-reference":
        for item in ("stock-combo-box/replay.py","pane-caption-proof/trace.py","pane-caption-proof/machine.py",
                     "tiger-square-field-provider/source_replay.py","text-field-trace/native.py","stock-progress/replay.py"):
            verify_pin(".aqua-tab-input/"+item)
        verify_pin("preview/extract-artwork.py")
        if runpy.run_path(str(EVIDENCE / TASKS[name]))["verify"]() is not True:
            raise RuntimeError("Original combo-box replay did not pass")
    elif name == "stock-image-well-reference":
        for item in ("stock-image-well/replay.py", "pane-caption-proof/machine.py", "pane-caption-proof/trace.py"):
            verify_pin(".aqua-tab-input/"+item)
        verify_pin("preview/extract-artwork.py")
        if runpy.run_path(str(EVIDENCE / TASKS[name]))["replay"](REFERENCE) is not True:
            raise RuntimeError("Original image-well replay did not pass")
    elif name == "stock-secure-field-reference":
        for item in ("stock-secure-field/replay.py", "stock-secure-field/caps_reference.py", "text-field-trace/native.py",
                     "pane-caption-proof/trace.py", "pane-caption-proof/machine.py"):
            verify_pin(".aqua-tab-input/"+item)
        if runpy.run_path(str(EVIDENCE / TASKS[name]))["verify"]() is not True:
            raise RuntimeError("Original secure field replay did not pass")
    elif name == "stock-date-picker-reference":
        for path in ("stock-date-picker/replay.py", "pane-caption-proof/machine.py", "pane-caption-proof/trace.py",
                     "brushed-metal/unfocused-shadow/inspect-macho.py"):
            verify_pin(".aqua-tab-input/"+path)
        verify_pin("preview/tiger_iso.py")
        for pane_input in ("DateTime.macho", "TimePref.keyedobjects.nib", "blue-native.log",
                           "graphite-native.log", "blue-title-audit.json", "graphite-title-audit.json",
                           "original-graphical-visual-states.json"):
            verify_pin(".aqua-tab-input/stock-date-picker/"+pane_input)
        for capture in sorted((EVIDENCE/"stock-date-picker").glob("*.png")):
            verify_pin(".aqua-tab-input/stock-date-picker/"+capture.name)
        os.environ.setdefault("LIBUNICORN_PATH", str(EVIDENCE / "scroller-trace"))
        replay = Path(__file__).resolve().parent / "Tools/replays/stock-date-picker/replay.py"
        if runpy.run_path(str(replay))["verify"](REFERENCE) is not True:
            raise RuntimeError("Original date picker replay did not pass")
    elif name == "stock-level-reference":
        for item in ("replay.py","verify-fixture.py","shadow-replay.py","intel-8h1619-levels.ppm",
                     "intel-8h1619-levels-extended.ppm.gz","intel-8h1619-level-key.ppm.gz"):
            verify_pin(".aqua-tab-input/stock-level/"+item)
        verify_pin(".aqua-tab-input/stock-progress/replay.py")
        for item in ("original.py","shadow.py"):
            verify_pin(".aqua-tab-input/iterm-caption-reference/"+item)
        os.environ.setdefault("LIBUNICORN_PATH", str(EVIDENCE / "scroller-trace"))
        if runpy.run_path(str(EVIDENCE / TASKS[name]))["verify"]() is not True:
            raise RuntimeError("Original level and rating replay did not pass")
    elif name == "open-menu-caption-reference":
        verify_pin(".aqua-tab-input/" + TASKS[name])
        if runpy.run_path(str(EVIDENCE / TASKS[name]))["verify"](Path(os.environ["TMPDIR"])) is not True:
            raise RuntimeError("Original menu caption replay did not pass")
    else:
        verify_pin(".aqua-tab-input/" + TASKS[name])
        script = EVIDENCE / TASKS[name]
        if name in ("stock-progress-reference", "stock-spinner-reference"):
            verify_pin(".aqua-tab-input/stock-progress/replay.py")
            os.environ.setdefault("LIBUNICORN_PATH", str(EVIDENCE / "scroller-trace"))
        subprocess.run([sys.executable, '-I', '-B', str(script)], check=True)
    print(VERDICT)


def command(*args):
    return [sys.executable, '-I', '-B', str(Path(__file__).resolve()), *args]


def self_test():
    if run_sandbox(command('--verify', '--probe')):
        raise RuntimeError('Read-only verifier isolation failed')
    for failure in (['/usr/bin/true'], command('--verify', 'missing-original')):
        if not run_sandbox(failure):
            raise RuntimeError('Accepted a missing verification verdict')
    print('Read-only and missing-verdict checks passed.')


def main():
    if len(sys.argv) == 3 and sys.argv[1] == '--verify':
        verify(sys.argv[2])
        return 0
    if sys.argv[1:] == ['--self-test']:
        self_test()
        return 0
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('task', choices=[*TASKS, 'stock-controls-coverage', 'stock-controls-milestone'])
    options = parser.parse_args()
    return run_sandbox(command('--verify', options.task))


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (KeyError, OSError, RuntimeError, subprocess.SubprocessError) as error:
        sys.exit(str(error))
