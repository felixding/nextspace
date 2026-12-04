#!/usr/bin/env python3
"""Compile the shared polygon title glyphs to native Cairo paths."""
from pathlib import Path
import math
import re
import sys
import xml.etree.ElementTree as ET

TOKEN = r'[MLHVZ]|[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?'


def path_commands(data):
    if re.sub(TOKEN, '', data).replace(',', '').strip():
        raise ValueError('Title controls support absolute M/L/H/V/Z paths only')
    tokens = re.findall(TOKEN, data)
    command, x, y, start = None, 0, 0, None
    index = 0
    while index < len(tokens):
        if tokens[index] in ('M', 'L', 'H', 'V', 'Z'):
            command = tokens[index]
            index += 1
        if command == 'Z':
            assert start is not None, 'Path must start with M'
            yield ('CLOSE_PATH',)
            x, y = start
            command = None
            continue
        assert command is not None and (start is not None or command == 'M'), 'Path must start with M'
        count = 2 if command in ('M', 'L') else 1
        values = tuple(map(float, tokens[index:index+count]))
        assert len(values) == count and all(math.isfinite(v) for v in values), 'Invalid path coordinate'
        index += count
        if command in ('M', 'L'):
            x, y = values
        elif command == 'H':
            x = values[0]
        else:
            y = values[0]
        if command == 'M':
            start = (x, y)
        yield ('MOVE_TO' if command == 'M' else 'LINE_TO', x, y)
        if command == 'M':
            command = 'L'


def outline_metrics(commands):
    """Recognize two nested rectangles with equal left, right and bottom strokes."""
    if [command for command, *_ in commands] != ['MOVE_TO', 'LINE_TO', 'LINE_TO', 'LINE_TO', 'CLOSE_PATH'] * 2:
        return None
    bounds = []
    for start in (0, 5):
        points = {tuple(point) for _, *point in commands[start:start + 4]}
        left, right = min(x for x, _ in points), max(x for x, _ in points)
        top, bottom = min(y for _, y in points), max(y for _, y in points)
        if points != {(left, top), (right, top), (right, bottom), (left, bottom)}:
            return None
        bounds.append((left, top, right, bottom))
    (left, top, right, bottom), (inner_left, inner_top, inner_right, inner_bottom) = bounds
    side = right - left
    rim = inner_left - left
    heading = inner_top - top
    if (side != bottom - top or left + right != 12 or top + bottom != 12 or
            rim <= 0 or rim != right - inner_right or rim != bottom - inner_bottom or heading < rim):
        return None
    return side, rim, heading


def main(destination, source):
    root = ET.parse(source).getroot()
    assert root.get('viewBox') == '0 0 12 12'
    lines = ['/* Generated from WindowControls.svg; do not edit. */']
    for name in ('window_maker_close', 'window_maker_close_edited', 'window_maker_minimize'):
        node = root.find(f'.//{{http://www.w3.org/2000/svg}}path[@id="{name}"]')
        assert node is not None and set(node.attrib) == {'id', 'd', 'fill', 'shape-rendering'}
        assert node.get('shape-rendering') == 'crispEdges' and node.get('fill') == '#000'
        commands = list(path_commands(node.get('d')))
        outline = outline_metrics(commands)
        if outline:
            side, rim, heading = outline
            lines.append(f'static const struct title_glyph {name} = {{'
                         f'.side = {side:g}, .rim = {rim:g}, .heading = {heading:g}}};')
            continue
        lines.append(f'static cairo_path_data_t {name}_data[] = {{')
        for operation, *point in commands:
            lines.append(f'  {{.header = {{CAIRO_PATH_{operation}, {2 if point else 1}}}}},')
            if point:
                lines.append('  {.point = {' + ', '.join(f'{v:g}' for v in point) + '}},')
        lines += ['};', f'static const struct title_glyph {name} = {{.path = {{CAIRO_STATUS_SUCCESS, '
            + f'{name}_data, sizeof({name}_data) / sizeof({name}_data[0])' + '}};']
    Path(destination).write_text('\n'.join(lines) + '\n')


if __name__ == '__main__':
    main(*sys.argv[1:])
