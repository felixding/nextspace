"""Checks that can be repeated from the installed compositor observations."""
import math


def native_device_rect(rect,ticks,window=None,*,bottom_origin=False):
    """Align the native client buffer, then project its viewport onto the output."""
    x,y,w,h=rect
    scale=ticks/120
    def aligned(value):return math.floor(value*scale+.5)
    left,top=aligned(x),aligned(y)
    source=window.get('viewport_source') if window else None
    if source and len(source)==4 and window.get('server_decorated'):
        # GNUstep draws in the independently aligned decorated buffer. The
        # compositor places its cropped client surface on the output grid.
        left=aligned(window['x']+window['frame_left'])+aligned(x-window['x'])-round(source[0])
        top=aligned(window['y']+window['frame_top'])+aligned(y-window['y'])-round(source[1])
    width,height=math.ceil(w*scale),math.ceil(h*scale)
    if bottom_origin:
        # The native image alignment rounds its extent. A nonflipped view
        # retains that bottom origin when the drawn allocation rounds up.
        top+=aligned(h)-height
    return left,top,width,height


def neutral_layer_capture(image,rect,ticks,backing_x,window=None):
    """Measure a layer and neutral backing in the same compositor capture."""
    left,top,width,height=native_device_rect(rect,ticks,window)
    scale=ticks/120
    strip=native_device_rect((backing_x,rect[1],1,1),ticks,window)[0]
    crop=image.crop((left,top,left+width,top+height))
    paper=[]
    for row in range(int(rect[3])):
        py=top+min(height-1,int(math.floor((row+.5)*scale)))
        color=image.getpixel((strip,py))
        if not color[0]==color[1]==color[2]:raise ValueError('Layer backing is not neutral')
        paper.append(color[0])
    return crop,{'rect':list(rect),'scale':ticks,'pixel_size':list(crop.size),
                 'backing':paper,'crop_origin':[left,top]}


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
    assert native_device_rect((1314,849,18,18),150)==(1643,1061,23,23)
    window={'x':1273,'y':794,'frame_left':1,'frame_top':23,'server_decorated':True,
            'viewport_source':[1,29,330,235]}
    assert native_device_rect((1311,846,24,24),150,window)==(1640,1057,30,30)
    assert native_device_rect((1335,849,76,18),150,window)==(1670,1061,95,23)
    stepper={"x":588,"y":352,"frame_left":1,"frame_top":23,"server_decorated":True,
             "viewport_source":[2,40,700,525]}
    assert native_device_rect((629,415,19,27),210,stepper,bottom_origin=True)==(1101,725,34,48)
    assert native_device_rect((629,487,15,22),210,stepper,bottom_origin=True)==(1101,852,27,39)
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


def rgb_layer_capture(image,rect,ticks,backing_rect,window=None,*,bottom_origin=False):
    """Measure an RGB layer and a corresponding exposed substrate allocation."""
    left,top,width,height=native_device_rect(rect,ticks,window,bottom_origin=bottom_origin)
    bx,by,bw,bh=native_device_rect(backing_rect,ticks,window,bottom_origin=bottom_origin)
    scale=ticks/120
    crop=image.crop((left,top,left+width,top+height))
    backing=[]
    for y in range(int(rect[3])):
        py=by+min(bh-1,int(math.floor((y+.5)*scale)))
        backing.append([image.getpixel((bx+min(bw-1,int(math.floor((x+.5)*scale))),py))[:3]
                        for x in range(int(rect[2]))])
    return crop,{'rect':list(rect),'scale':ticks,'pixel_size':list(crop.size),
                 'backing_rgb':backing,'crop_origin':[left,top],'bottom_origin':bottom_origin}
