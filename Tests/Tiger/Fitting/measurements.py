"""Checks that can be repeated from the installed compositor observations."""


def backing_measurement(window, ticks):
    # Server-decorated buffers can include the frame insets. The viewport
    # identifies the sampled client area in device pixels.
    source = window.get("viewport_source")
    if source and source[2] > 0 and source[3] > 0:
        width, height = source[2:4]
    else:
        width, height = window["buffer_width"], window["buffer_height"]
    logical_width, logical_height = window["surface_width"], window["surface_height"]
    ratio = [width / max(1, logical_width), height / max(1, logical_height)]
    scale = ticks / 120
    direct = (logical_width > 0 and logical_height > 0 and
              abs(width - logical_width * scale) <= 1 and
              abs(height - logical_height * scale) <= 1)
    return {"status": "passed" if direct else "open", "output_scale": scale,
            "client_buffer_scale": ratio, "sampled_device_size": [width, height], "window": window}


def check_recorded_backing(checks):
    for row in checks:
        if row["operation"] != "native_backing" or "window" not in row:
            continue
        # Keep the original capture and the reported output scale as evidence.
        # Recompute the device measurement independently on the host.
        scale_case = row["scale_case"].split("-")[0]
        ticks = round(int(scale_case) * 120 / 100)
        if row.get("output_scale") != ticks / 120:
            row.update(status="failed", error="Captured output scale differs from the requested density")
            continue
        try:
            row.update(backing_measurement(row["window"], ticks))
        except (KeyError, TypeError, ValueError) as error:
            row.update(status="failed", error=f"Incomplete viewport measurement: {error}")


def self_test():
    framed = {"surface_width": 340, "surface_height": 150,
              "buffer_width": 599, "buffer_height": 305,
              "viewport_source": [2, 40, 595, 263]}
    assert backing_measurement(framed, 210)["status"] == "passed"
    framed["viewport_source"][2:] = [340, 150]
    assert backing_measurement(framed, 210)["status"] == "open"
    wrong_scale = {"operation": "native_backing", "scale_case": "175",
                   "window": framed, "output_scale": 2}
    check_recorded_backing([wrong_scale])
    assert wrong_scale["status"] == "failed"
