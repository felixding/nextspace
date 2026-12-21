"""Read the Intel Tiger binaries and reference tools from local saved inputs."""

from pathlib import Path
import plistlib
import sys

HERE = Path(__file__).resolve().parent
SCRATCH = HERE.parent
PROJECT = SCRATCH.parent
sys.path[:0] = [str(SCRATCH / name) for name in (
    "pane-caption-proof", "tiger-title-text", "safari-tab-captions")]
from trace import DVD, INPUTS, TigerDVD, annotated, parse_image

CARBON = "Frameworks/CoreServices.framework/Versions/A/Frameworks/CarbonCore.framework/Versions/A/"
HITOOLBOX = INPUTS["HIToolbox"].removesuffix("HIToolbox")
INPUTS = {**INPUTS, "CarbonCore": CARBON + "CarbonCore",
          "Extras2.rsrc": HITOOLBOX + "Resources/Extras2.rsrc",
          "AppleMenus": HITOOLBOX + "Resources/English.lproj/StandardMenus.nib/objects.xib",
          "HIServices": INPUTS["CoreGraphics"].replace("CoreGraphics", "HIServices"),
          "QD": INPUTS["CoreGraphics"].replace("CoreGraphics", "QD"),
          "libRIP.A.dylib": INPUTS["libCGATS.A.dylib"].replace("libCGATS", "libRIP")}


def read_dvd(*names):
    with DVD.open("rb") as stream:
        dvd = TigerDVD(stream)
        version = plistlib.loads(dvd.file("CoreServices/SystemVersion.plist"))
        assert (version["ProductVersion"], version["ProductBuildVersion"]) == ("10.4.5", "8H1619")
        return {name: dvd.file(INPUTS[name]) for name in names}
