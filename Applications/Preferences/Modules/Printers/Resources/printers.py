"""Read the local CUPS server; authorize administrative changes with cups-pk-helper."""
import json
import hashlib
import os
import re
import subprocess
import sys
from urllib.parse import quote, unquote, urlsplit

import cups
import dbus

MECHANISM = "org.opensuse.CupsPkHelper.Mechanism"


def admin(method, *args):
    interface = dbus.Interface(dbus.SystemBus().get_object(MECHANISM, "/"), MECHANISM)
    result = getattr(interface, method)(*args, timeout=120)
    if isinstance(result, tuple):
        error, value = result
    else:
        error, value = result, None
    if error:
        raise RuntimeError(str(error))
    return value


def queue_name(name):
    # CUPS names have no spaces or slash, and are case-insensitive.
    title = name.strip()
    if not title:
        raise ValueError("Enter a printer name.")
    identifier = re.sub(r"[^a-zA-Z0-9_.-]+", "_", title).strip("_.-")
    if not identifier or len(identifier) > 127:
        identifier = (identifier[:110] or "Printer") + "_" + hashlib.sha256(title.encode()).hexdigest()[:12]
    return identifier


def multiple(value):
    if value is None:
        return []
    return value if isinstance(value, (list, tuple)) else [value]


def destinations(conn):
    printers = conn.getPrinters()
    for name in conn.getClasses():
        if name not in printers:
            printers[name] = queue_attributes(conn, name, True)
    return printers


def queue_attributes(conn, name, is_class=None):
    if is_class is None:
        is_class = name in conn.getClasses()
    if is_class:
        return conn.getPrinterAttributes(uri="ipp://localhost/classes/" + quote(name, safe=""))
    return conn.getPrinterAttributes(name=name)


def is_fax(attrs):
    return bool(attrs.get("printer-type", 0) & getattr(cups, "CUPS_PRINTER_FAX", 0x40000))


def status(attrs):
    reasons = multiple(attrs.get("printer-state-reasons"))
    state = attrs.get("printer-state", 3)
    if any(reason.startswith(("offline", "connecting-to-device", "timed-out")) for reason in reasons):
        return "Offline"
    if state == 5:
        return "Paused"
    if state == 4:
        return "Printing"
    return "Idle" if state == 3 else "Unavailable"


def user_default(name):
    # libcups' per-user default is also used by GNUstep.
    subprocess.run(["/usr/bin/lpoptions", "-d", name], check=True, capture_output=True, text=True)


def paper_options(conn, name, user_options):
    if not name:
        return [], "", ""
    try:
        path = conn.getPPD(name)
    except cups.IPPError:
        # A class or a queue without a PPD may expose IPP media attributes.
        attrs = queue_attributes(conn, name)
        items = multiple(attrs.get("media-supported"))
        return [{"id": item, "title": item} for item in items], user_options.get("media", attrs.get("media-default", "")), "media"
    try:
        ppd = cups.PPD(path)
        option = ppd.findOption("PageSize")
        if option:
            return [{"id": choice["choice"], "title": choice["text"]} for choice in option.choices
                    if choice["choice"] != "Custom"], user_options.get("PageSize", option.defchoice), "PageSize"
        return [], "", ""
    finally:
        os.unlink(path)


def snapshot(conn):
    printers = destinations(conn)
    classes = conn.getClasses()
    dests = conn.getDests()
    default = next((name for (name, instance), dest in dests.items()
                    if name and instance is None and dest.is_default), "") or conn.getDefault() or ""
    rows = []
    for name, attrs in printers.items():
        if is_fax(attrs):
            continue
        model = attrs.get("printer-make-and-model") or ""
        if name in classes and isinstance(classes[name], list):
            members = [printers.get(member, {}).get("printer-info") or member for member in classes[name]]
            model = "Printer pool: " + ", ".join(members)
        rows.append({"id": name, "name": attrs.get("printer-info") or name,
                     "location": attrs.get("printer-location") or "",
                     "model": model,
                     "status": status(attrs), "state": attrs.get("printer-state", 3),
                     "shared": bool(attrs.get("printer-is-shared", False)),
                     "uri": attrs.get("device-uri", ""),
                     "class": name in classes, "default": name == default})
    rows.sort(key=lambda row: (row["name"].casefold(), row["id"]))
    if default not in {row["id"] for row in rows}:
        default = ""
    dest = dests.get((default, None))
    papers, paper, paper_option = paper_options(conn, default, dest.options if dest else {})
    try:
        sharing = conn.adminGetServerSettings().get("_share_printers", "1") == "1"
    except (cups.IPPError, cups.HTTPError, RuntimeError):
        sharing = True
    return {"printers": rows, "default": default, "papers": papers, "paper": paper,
            "paperOption": paper_option, "sharing": sharing}


def installed_drivers(conn):
    driver_values = conn.getPPDs()
    drivers = [{"id": name, "name": attrs.get("ppd-make-and-model", name)}
               for name, attrs in driver_values.items() if not attrs.get("ppd-make-and-model", "").lower().startswith("fax")]
    drivers.sort(key=lambda driver: driver["name"].casefold())
    return drivers


def discover(conn):
    drivers = installed_drivers(conn)
    devices = []
    # Use the same authorized discovery API as the desktop printer tools. CUPS
    # returns a flattened dictionary indexed by device number.
    try:
        found = admin("DevicesGet", 8, 0, dbus.Array([], signature="s"),
                      dbus.Array(["file", "beh", "cups-pdf", "fax", "hpfax"], signature="s"))
    except dbus.DBusException as exc:
        return {"drivers": drivers, "devices": devices, "discoveryError": str(exc)}
    except RuntimeError as exc:
        return {"drivers": drivers, "devices": devices, "discoveryError": str(exc)}
    installed = {attrs.get("device-uri") for attrs in destinations(conn).values()}
    for key, uri in found.items():
        if not key.startswith("device-uri:") or ":" not in uri or uri in installed:
            continue
        index = key.split(":")[1]
        info = found.get("device-info:" + index, "")
        if info.endswith(" (driverless)"):
            info = info[:-len(" (driverless)")]
        model = found.get("device-make-and-model:" + index, "")
        if not uri.partition(":")[2] or uri.startswith(("fax:", "hpfax:", "file:")):
            continue
        devices.append({"uri": str(uri), "name": str(info or model or uri),
                        "model": str(model), "location": str(found.get("device-location:" + index, ""))})
    devices.sort(key=lambda device: device["name"].casefold())
    return {"drivers": drivers, "devices": devices}


def printer_details(conn, name):
    attrs = queue_attributes(conn, name)
    supplies = []
    for label, level in zip(multiple(attrs.get("marker-names")), multiple(attrs.get("marker-levels"))):
        supplies.append({"name": label, "level": level})
    options = []
    try:
        path = conn.getPPD(name)
    except cups.IPPError:
        path = None
    if path:
        try:
            ppd = cups.PPD(path)
            for group in ppd.optionGroups:
                if group.name != "InstallableOptions":
                    continue
                for option in group.options:
                    if option.choices:
                        options.append({"id": option.keyword, "title": option.text,
                                        "value": option.defchoice,
                                        "choices": [{"id": c["choice"], "title": c["text"]} for c in option.choices]})
        finally:
            os.unlink(path)
    return {"options": options, "supplies": supplies,
            "drivers": [] if name in conn.getClasses() else installed_drivers(conn)}


def jobs(conn, name):
    attrs = queue_attributes(conn, name)
    result = []
    requested = ["job-id", "job-name", "job-state", "job-originating-user-name", "job-printer-uri"]
    pending = conn.getJobs(which_jobs="not-completed", requested_attributes=requested)
    # CUPS exposes private job attributes only to their owner or an admin.
    pending.update(conn.getJobs(which_jobs="not-completed", my_jobs=True, requested_attributes=requested))
    for ident, job in pending.items():
        if unquote(urlsplit(job.get("job-printer-uri", "")).path.rsplit("/", 1)[-1]) != name:
            continue
        state = job.get("job-state", 3)
        result.append({"id": ident, "name": job.get("job-name", "Document"),
                       "user": job.get("job-originating-user-name", ""),
                       "state": state, "status": {3: "Waiting", 4: "Held", 5: "Printing",
                                                 6: "Stopped"}.get(state, "Waiting")})
    return {"jobs": result, "paused": attrs.get("printer-state") == 5}


def run(conn, action, data):
    name = data.get("id", "")
    if action == "status":
        return snapshot(conn)
    if action == "discover":
        return discover(conn)
    if action == "details":
        return printer_details(conn, name)
    if action == "queue":
        return jobs(conn, name)
    if action in ("add", "pool"):
        identifier = queue_name(data["name"])
        existing = destinations(conn)
        if identifier.casefold() in {item.casefold() for item in existing}:
            raise ValueError("A printer with this name already exists.")
        if action == "add":
            uri = data["uri"].strip()
            if not re.match(r"^(ipp|ipps|socket|lpd|smb|usb|dnssd|hp|parallel|serial|cups-brf):", uri, re.I):
                raise ValueError("Enter a valid printer address.")
            endpoint = urlsplit(uri)
            if not endpoint.netloc and endpoint.scheme in ("ipp", "ipps", "socket", "lpd", "smb"):
                raise ValueError("Enter the printer's host name or IP address.")
            admin("PrinterAdd", identifier, uri, data["driver"], data["name"], data["location"])
            # New queues should immediately accept jobs. If either call fails,
            # retain the created queue and expose its actual state on refresh.
        else:
            for member in data["members"]:
                admin("ClassAddPrinter", identifier, member)
            admin("PrinterSetInfo", identifier, data["name"])
        admin("PrinterSetEnabled", identifier, True)
        admin("PrinterSetAcceptJobs", identifier, True, "")
        admin("PrinterSetShared", identifier, False)
        if not existing:
            user_default(identifier)
        return {"selected": identifier}
    if action in ("remove", "reset"):
        items = destinations(conn)
        classes = conn.getClasses()
        if action == "reset":
            names = [item for item in list(classes) + [p for p in items if p not in classes]
                     if not is_fax(items[item])]
        else:
            names = data["names"]
        for item in names:
            admin("ClassDelete" if item in classes else "PrinterDelete", item)
            subprocess.run(["/usr/bin/lpoptions", "-x", item], capture_output=True)
    elif action == "default":
        user_default(name)
    elif action == "last":
        installed = destinations(conn)
        history = conn.getJobs(which_jobs="all", my_jobs=True,
                               requested_attributes=["job-id", "job-printer-uri"])
        for ident in sorted(history, reverse=True):
            previous = unquote(urlsplit(history[ident].get("job-printer-uri", "")).path.rsplit("/", 1)[-1])
            if previous in installed and not is_fax(installed[previous]):
                user_default(previous)
                break
    elif action == "paper":
        option = data["option"]
        if option not in ("PageSize", "media"):
            raise ValueError("The printer does not report supported paper sizes.")
        subprocess.run(["/usr/bin/lpoptions", "-p", name, "-o", option + "=" + data["value"]],
                       check=True, capture_output=True, text=True)
    elif action == "share":
        enable_sharing = False
        if data["value"]:
            settings = admin("ServerGetSettings")
            if settings.get("_share_printers") != "1":
                if not data.get("enableSharing"):
                    return {"needsSharing": True}
                enable_sharing = True
        admin("PrinterSetShared", name, data["value"])
        if enable_sharing:
            admin("ServerSetSettings", dbus.Dictionary({"_share_printers": "1"}, signature="ss"))
    elif action == "options":
        if data.get("driver"):
            # The same add/modify operation replaces the driver on an existing
            # queue while keeping its address and other queue settings.
            admin("PrinterAdd", name, data["uri"], data["driver"], "", "")
        if data["name"] != data["oldName"]:
            admin("PrinterSetInfo", name, data["name"])
        if data["location"] != data["oldLocation"]:
            admin("PrinterSetLocation", name, data["location"])
        if not data.get("driver"):
            for option, value in data["options"].items():
                # Installable options must also be reflected in the PPD.
                admin("PrinterAddOption", name, option, dbus.Array([value], signature="s"))
    elif action == "pause":
        admin("PrinterSetEnabled", name, not data["value"])
    elif action == "test":
        conn.printTestPage(name)
    elif action == "job":
        ident = data["job"]
        if data["operation"] == "cancel":
            admin("JobCancel", ident)
        else:
            admin("JobSetHoldUntil", ident, "hold" if data["operation"] == "hold" else "no-hold")
    else:
        raise ValueError("Unknown printing operation.")
    return {}


def main():
    # Use the local scheduler for administration and discovery.
    cups.setServer("/run/cups/cups.sock")
    os.environ["CUPS_SERVER"] = "/run/cups/cups.sock"
    cups.setPasswordCB(lambda prompt: None)
    action = sys.argv[1]
    data = json.load(sys.stdin)
    try:
        conn = cups.Connection()
        response = run(conn, action, data)
    except (cups.IPPError, cups.HTTPError, dbus.DBusException, RuntimeError, ValueError, OSError,
            subprocess.CalledProcessError) as exc:
        response = {"error": str(exc)}
    print(json.dumps(response))


if __name__ == "__main__":
    main()
