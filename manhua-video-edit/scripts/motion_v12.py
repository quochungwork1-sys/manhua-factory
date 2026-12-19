"""Strict optional V12 camera geometry and pan-speed checks.

Only shots whose existing ``composition`` field contains
``camera_mode='edge_pan_v12'`` use these rules. Legacy V1 jobs remain untouched.
The library never edits source chapter images, narration, cues, or keyframes.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

VERSION = 1
PAN_DIRECTIONS = {
    'pan_right': (0, 1, None, None),
    'pan_left': (1, 0, None, None),
    'pan_down': (None, None, 0, 1),
    'pan_up': (None, None, 1, 0),
    'pan_down_right': (0, 1, 0, 1),
    'pan_down_left': (1, 0, 0, 1),
    'pan_up_right': (0, 1, 1, 0),
    'pan_up_left': (1, 0, 1, 0),
}


@dataclass(frozen=True)
class View:
    width: int
    height: int
    left: int = 0
    top: int = 0


def _even(n):
    return max(2, int(round(float(n) / 2)) * 2)


def viewport(outer_w: int, outer_h: int, composition: dict) -> View:
    """Return the foreground viewing rectangle inside a fixed 9:16 output.

    A safe-area bbox must be supplied from the actual checked logo/subtitle
    layout. We deliberately do not invent one from an unverified image.
    """
    mode = composition.get('viewport', 'full_frame')
    if mode == 'full_frame':
        return View(outer_w, outer_h)
    if mode != 'safe_area':
        raise ValueError('V12 viewport must be full_frame or safe_area')
    bbox = composition.get('safe_box')
    if not isinstance(bbox, (list, tuple)) or len(bbox) != 4:
        raise ValueError('safe_area requires composition.safe_box [x0,y0,x1,y1] from checked overlay profile')
    x0, y0, x1, y1 = bbox
    if not all(type(v) in (float, int) and math.isfinite(v) for v in bbox):
        raise ValueError('Invalid safe_box coordinates')
    if not (0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1):
        raise ValueError('safe_box must lie inside output frame')
    left = _even(x0 * outer_w)
    top = _even(y0 * outer_h)
    width = _even((x1 - x0) * outer_w)
    height = _even((y1 - y0) * outer_h)
    if min(width, height) < 80 or left + width > outer_w or top + height > outer_h:
        raise ValueError('safe_box must fit inside output and remain readable')
    return View(width, height, left, top)


def canvas_size(view: View, fw: int, fh: int):
    """Aspect-matched transparent canvas: all foreground edges are measurable."""
    g = math.gcd(view.width, view.height)
    unit_w, unit_h = view.width // g, view.height // g
    count = math.ceil(max(fw / unit_w, fh / unit_h,
                          view.width / unit_w, view.height / unit_h))
    return unit_w * count, unit_h * count


def normalized_distance(fw, fh, view: View, x1, y1, x2, y2):
    dx = (max(0, fw - view.width) / view.width) * abs(x2 - x1)
    dy = (max(0, fh - view.height) / view.height) * abs(y2 - y1)
    return math.hypot(dx, dy)


def peak_factor(easing: str):
    # derivative peaks of q, smoothstep, and q-sin(2*pi*q)/(2*pi)
    return {'linear': 1.0, 'smooth': 1.5, 'speed_ramp': 2.0}[easing]


def validate_pan(*, motion, keys, easing, fw, fh, view: View,
                 seconds, max_viewports_per_second=0.60):
    """Refuse a too-fast or non-edge-to-edge authored pan; never change it.

    A far-apart multi-subject panel may pass if narration is long enough.
    Scenery may pan further than a close-up, but is not exempt from speed QC.
    """
    if motion not in PAN_DIRECTIONS:
        return {'peak_vps': 0., 'distance_viewports': 0., 'usable_s': seconds}
    if not (math.isfinite(seconds) and seconds > 0):
        raise ValueError('Pan has no readable time after transition; change shot/cue')
    if easing not in {'linear', 'smooth', 'speed_ramp'}:
        raise ValueError('Unsupported V12 easing')
    if not (.15 <= float(max_viewports_per_second) <= 1.2):
        raise ValueError('max_pan_vps must be 0.15..1.20; tune with actual visual fixture')
    if len(keys) not in (2, 3) or keys[0]['at'] != 0 or keys[-1]['at'] != 1:
        raise ValueError('V12 pan requires two or three full-range keyframes')
    xs, xe, ys, ye = PAN_DIRECTIONS[motion]
    start, end = keys[0], keys[-1]
    tol = 0.0001
    for axis, v0, v1 in [('x',xs,xe), ('y',ys,ye)]:
        if v0 is None:
            if any(abs(k[axis] - start[axis]) > tol for k in keys):
                raise ValueError('Pan shifts a non-traversal axis; use a diagonal motion or revise keys')
            continue
        if abs(start[axis] - v0) > tol or abs(end[axis] - v1) > tol:
            raise ValueError(f'{motion} must travel from real foreground edge to opposite edge on {axis}')
    if xs is not None and fw <= view.width:
        raise ValueError('Horizontal pan has no real extra foreground beyond viewing frame')
    if ys is not None and fh <= view.height:
        raise ValueError('Vertical pan has no real extra foreground beyond viewing frame')
    max_peak = 0.
    total_dist = 0.
    for a, b in zip(keys, keys[1:]):
        t = seconds * (float(b['at']) - float(a['at']))
        if t <= 0: raise ValueError('Keyframe times must increase')
        dist = normalized_distance(fw, fh, view, a['x'],a['y'],b['x'],b['y'])
        peak = dist * peak_factor(easing) / t
        max_peak = max(max_peak, peak)
        total_dist += dist
    if max_peak > float(max_viewports_per_second) + 1e-9:
        raise ValueError(
            f'PAN TOO FAST: {motion} peak {max_peak:.3f} viewport/s > '
            f'{max_viewports_per_second:.3f}; readable time {seconds:.2f}s. '
            'Keep source image and every main subject; reduce ONLY unused crop background, '
            'use profile-verified safe_area fit, or choose another motion/panel/cue. '
            'Never auto-speed-up or rewrite narration.'
        )
    return {'peak_vps': round(max_peak, 6), 'distance_viewports': round(total_dist, 6),
            'usable_s': round(seconds, 6)}


def is_v12(shot):
    c = shot.get('composition')
    return isinstance(c, dict) and c.get('camera_mode') == 'edge_pan_v12'
