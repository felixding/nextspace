"""Verify archived normal stock-widget observations against the Tiger plan."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / ".build/tiger/reference/.aqua-tab-input"
RECEIPTS = EVIDENCE / "stock-control-proof"
TOOLKITS = ("GTK 2", "GTK 3", "GTK 4", "Qt Widgets", "GNUstep")
BASELINE = ".build-zfdl7n47"
BASELINE_SHA = "a51cb29096791b10173c4f3a384bb98c55788d0e0d3ea8e4b4f778cac1dfea55"
BUILD = ".build-7c4xdarb"
MANIFEST_SHA = "ea6124ecfb352dc33fac3f5a37e07f407eca84a1470b13856146f6c66acc0f26"
PIXEL_STATES = ("idle", "focused-empty", "focused-query", "clear-held", "clear-released")


def stock_roles(plan):
    start = "| Control family | Roles to cover |\n| --- | --- |\n"
    table = plan.split(start, 1)[1].split("\n\n", 1)[0]
    roles = {}
    for line in table.splitlines():
        family, cells = line.strip("|").split("|")
        for role in cells.strip().split("<br>"):
            if not role or role in roles:
                raise ValueError(f"Invalid or duplicate stock role in docs/tiger.md: {role!r}")
            roles[role] = family.strip()
    return roles


def natural_search_height(measurement):
    """The regular stock field must fit the complete 22-point AppKit face at 1×."""
    return (
        measurement["mode"] == "natural"
        and measurement["request"] == [-1, -1]
        and measurement["scale"] == 120
        and measurement["height_from_appkit"] == measurement["allocation"][1] == 22
        and measurement["minimum"][1] == measurement["natural"][1] == 22
        and measurement["allocation"] == measurement["natural"]
        and measurement["bezel_y"] == 0
    )


def require(condition, description):
    if not condition:
        raise ValueError(description)


def installed_observations():
    """Recheck the raw harness observations for the exact selected install."""
    manifest = EVIDENCE / "stock-label/gtk3-receipt/selected-manifest.json"
    require(sha256(manifest.read_bytes()).hexdigest() == MANIFEST_SHA, "Selected install manifest changed.")
    log = (RECEIPTS / "installed.log").read_text().splitlines()
    require(log[-1:] == [f"SELECTION VERIFIED {BUILD}"], "Preview selection or cleanup was unverified.")
    for build, checksum in ((BASELINE, BASELINE_SHA), (BUILD, MANIFEST_SHA)):
        require(any(line.startswith(f"VERIFIED MANIFEST {build} {checksum} ") for line in log),
                f"Missing binary manifest verification for {build}.")

    def section(header):
        require(log.count(header) == 1, f"Missing or duplicate harness section: {header}")
        start = log.index(header) + 1
        end = next((i for i in range(start, len(log))
                    if log[i].startswith(("SEARCH GTK", "SEARCH QT", "PROGRESS GTK3 .build-"))),
                   len(log))
        return log[start:end]

    def search(toolkit, build, mode, renderer, expected):
        lines = section(f"SEARCH GTK{toolkit} {build} {mode} {renderer}")
        values = [json.loads(line.removeprefix("GEOMETRY ")) for line in lines if line.startswith("GEOMETRY ")]
        require(len(values) == 1, "Search needs exactly one stock measurement.")
        geometry, = values
        require(geometry["entry"] == "gtk_search_entry_new" and geometry["parent"] == "GtkFixed"
                and geometry["mode"] == mode and geometry["height_from_appkit"] == 22
                and geometry["measure"] == ("gtk_widget_get_preferred_height_and_baseline_for_width"
                                           if toolkit == 3 else "gtk_widget_measure")
                and geometry["renderer"] == (renderer if toolkit == 4 else None)
                and geometry["scale"] == 120, "Unexpected stock search route or scale.")
        require(natural_search_height(geometry) == (expected == "pass" and mode == "natural"),
                "Stock search qualification disagrees with the measured allocation.")
        require(f"RESULT {expected}" in lines, "Missing actual search verdict.")
        if expected == "pass":
            exact = [line.split()[1:] for line in lines if line.startswith("EXACT ")]
            require([row[0] for row in exact] == list(PIXEL_STATES)
                    and all(int(row[1]) > 0 for row in exact)
                    and int(exact[0][1]) == (geometry["allocation"][0] + 6) * 28
                    and "SEARCH SIGNALS PASSED" in lines, "Missing stock search paint or input evidence.")
        return geometry

    before = search(3, BASELINE, "natural", "cairo", "reject")
    forced = search(3, BASELINE, "constrained", "cairo", "pass")
    search(3, BUILD, "natural", "cairo", "pass")
    require(before["request"] == [-1, -1] and before["natural"][1] == before["allocation"][1] == 21
            and before["bezel_y"] == -1
            and any(re.fullmatch(r"PAINT MISMATCHES [1-9]\d*", line)
                    for line in section(f"SEARCH GTK3 {BASELINE} natural cairo")),
            "The known 21-pixel defect did not reproduce.")
    require(forced["request"] == [120, 22] and forced["allocation"] == [120, 22],
            "The constrained control did not reproduce the former passing fixture.")
    gtk4 = [search(4, BUILD, "natural", renderer, "reject") for renderer in ("cairo", "ngl")]
    require(all(geometry["request"] == [-1, -1] for geometry in gtk4),
            "GTK 4 size was constrained.")
    for renderer, geometry in zip(("cairo", "ngl"), gtk4):
        require(geometry["natural"][1] == geometry["allocation"][1] == 34 and geometry["bezel_y"] == 6
                and "PAINT MISMATCHES 0" in section(f"SEARCH GTK4 {BUILD} natural {renderer}"),
                f"Missing GTK 4 {renderer} allocation and paint mismatch control.")

    progress = section(f"PROGRESS GTK3 {BUILD}")
    measured = [re.fullmatch(r"PROGRESS GTK3 natural (\d+)x20 allocated (\d+)x20 AppKit height 20", line)
                for line in progress]
    width, = [match[1] for match in measured if match and match[1] == match[2]]
    require(f"Stock GTK 3 maximum matched {int(width) * 20} opaque Quartz pixels and kept notify::fraction."
            in progress and "Stock GTK 3 entered busy animation while preserving its model fraction." in progress,
            "Missing stock progress paint or state evidence.")
    require("LABEL GTK3 natural 57x16 allocated 57x16 baseline unset"
            in section(f"SEARCH GTK3 {BUILD} natural cairo"), "Missing stock label measurement.")
    gtk2 = section(f"SEARCH GTK2 {BUILD}")
    require("GTK2 search requested 199x-1, requisition 199x22" in gtk2
            and "GTK2 search requested 183x25, requisition 183x25" in gtk2
            and sum(bool(re.fullmatch(r"XWayland route [0-2] state [0-3]: 0 interior and 0 exterior mismatches",
                                     line)) for line in gtk2) == 24, "Missing GTK 2 height and pixel evidence.")
    qt = section(f"SEARCH QT {BUILD}")
    require(any(match[1] == match[2] for line in qt
                if (match := re.fullmatch(r"QT search sizeHint (\d+)x22 allocated (\d+)x22, minimum 0x0", line)))
            and "PREVIEW CLEAN" in qt, "Missing Qt stock size hint or preview cleanup.")


# The verifier for each completed role must exercise its original replay,
# natural allocation, paint and applicable action cases on the same manifest.
# Partial receipts below deliberately cannot supply a complete role verifier.
COMPLETE_ROUTES = {}

ABSENT_ROUTES = {
    ("Spinning indicators", "Qt Widgets"): "Qt Widgets has no stock spinner (Tiger plan, Progress indicators).",
    ("Level indicators", "GTK 2"): "GTK 2 has no GtkLevelBar (Tiger plan, Level indicators).",
    ("Level indicators", "Qt Widgets"): "Qt Widgets has no stock level bar (Tiger plan, Level indicators).",
}

FALLBACK_ROUTES = {
    ("Checkboxes", "GTK 2"): "Toolkit requisition, caption and pointer tracking. Xwayland uses a 1× client buffer.",
    ("Checkboxes", "GTK 3"): "Toolkit gadget layout and caption. Checkbox artwork is requested at 1× on the integer-scale client.",
    ("Checkboxes", "GTK 4"): "Toolkit child layout, caption and input. Indicator CSS uses 1× checkbox artwork.",
    ("Checkboxes", "Qt Widgets"): "Toolkit layout and caption. The checkbox indicator still uses 1× artwork.",
    ("Radio groups", "GTK 2"): "Groups beyond aligned pairs use toolkit input. GTK action callbacks clear the peer before dispatch. Xwayland uses a 1× buffer.",
    ("Radio groups", "GTK 3"): "Groups beyond aligned pairs use toolkit input. GTK owns action ordering and presents integer client buffers.",
    ("Radio groups", "GTK 4"): "Groups beyond aligned pairs use toolkit input. GTK owns action ordering. The CSS indicator still uses 1× artwork.",
    ("Radio groups", "Qt Widgets"): "Qt owns callback ordering. The regular indicator still uses 1× artwork, and scaled captions use toolkit text.",
    ("Search fields", "GTK 3"): "GTK still owns natural width, baseline and active editor decisions.",
    ("Search fields", "GTK 4"): "GtkSearchEntry measures with toolkit defaults.",
    ("Search fields", "Qt Widgets"): "QProxyStyle still supplies natural width.",
    ("Spinning indicators", "GTK 2"): "GtkSpinner GTK requisition feeds the AppKit painter.",
    ("Spinning indicators", "GTK 3"): "GtkSpinner keeps toolkit natural size with a 16-point minimum.",
    ("Spinning indicators", "GTK 4"): "GtkSpinner takes its size from CSS with a 16-point floor.",
    ("Level indicators", "GTK 3"): "GtkLevelBar places CSS gadgets before shared block paint.",
    ("Level indicators", "GTK 4"): "GtkLevelBar places stock children before shared block paint.",
    **{("Labels", tool): "The toolkit draws stock labels." for tool in ("GTK 2", "GTK 4", "Qt Widgets")},
}


def coverage():
    roles = stock_roles((ROOT / "docs/tiger/stock-controls.md").read_text())
    for role, toolkit in ABSENT_ROUTES.keys() | FALLBACK_ROUTES.keys() | COMPLETE_ROUTES.keys():
        require(role in roles and toolkit in TOOLKITS, f"Unknown stock route: {role}, {toolkit}.")
    try:
        installed_observations()
        observed = True
    except (OSError, ValueError, KeyError) as error:
        observed = False
        print(f"Partial installed evidence unavailable: {error}")
    partial = {
        ("Search fields", "GTK 2"): "regular 1× natural height and four painted states at app-supplied width",
        ("Search fields", "GTK 3"): "regular 1× height, bezel and sampled Clear/Return/typing on Wayland",
        ("Search fields", "GTK 4"): "regular 1× defaults allocated 34 px under Cairo and ngl",
        ("Search fields", "Qt Widgets"): "regular 1× QLineEdit sizeHint and QVBoxLayout allocation",
        ("Labels", "GTK 3"): "regular 1× unwrapped natural 57×16",
        ("Determinate progress bars", "GTK 3"): "regular 1× height, maximum pixels and fraction notification",
        ("Indeterminate progress bars", "GTK 3"): "regular 1× height and busy transition",
    } if observed else {}
    print(f"Historical AquaOS receipt {BUILD} / {MANIFEST_SHA}")
    pending = 0
    for role, family in roles.items():
        for toolkit in TOOLKITS:
            route = role, toolkit
            if route in ABSENT_ROUTES:
                status = f"ABSENT ({ABSENT_ROUTES[route]})"
            elif route in COMPLETE_ROUTES and COMPLETE_ROUTES[route](MANIFEST_SHA) is True:
                status = "QUALIFIED"
            else:
                pending += 1
                status = "OPEN"
                if route in FALLBACK_ROUTES:
                    status += f" fallback ({FALLBACK_ROUTES[route]})"
                if route in partial:
                    status += f" · observed {partial[route]}"
            print(f"{family} | {role} | {toolkit} | {status}")
    print(f"{len(roles)} roles × {len(TOOLKITS)} toolkits · {pending} open · {len(ABSENT_ROUTES)} absent")
    return pending == 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("check", choices=("coverage", "milestone", "search-regression"))
    options = parser.parse_args()
    if options.check == "search-regression":
        installed_observations()
        print("GTK 3 before-fix allocation and constrained evidence rejected by the natural-height gate.")
        print("Selected GTK 2/3 and Qt search height, GTK 3 label geometry and GTK 3 progress checks passed.")
        print("GTK 4 natural search remains open at 34 px (Cairo and ngl).")
        return 0
    complete = coverage()
    return int(options.check == "milestone" and not complete)


if __name__ == "__main__":
    raise SystemExit(main())
