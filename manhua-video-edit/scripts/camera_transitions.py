"""Full-frame camera transitions with reflected overscan and bounded memory.

Each boundary is decoded, processed, and encoded one frame at a time.  Zoom
and directional shutter blur use integer accumulators rather than allocating
large stacks of floating-point samples.
"""

import hashlib
import json
import math
import os
import subprocess
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter


# Bump whenever the transition renderer changes so cached output is invalidated.
VERSION = 5
_RADIAL_OFFSETS = tuple(np.linspace(-0.075, 0.075, 9))
_DIAGONAL_OFFSETS = tuple(np.linspace(-1, 1, 17))


def mirror_transform(image, scale, dx=0, dy=0):
    """Transform an RGB frame with the same reflected overscan as V1."""
    w, h = image.size
    x0=w/2-w/(2*scale)-dx/scale
    y0=h/2-h/(2*scale)-dy/scale
    # Allocate only the reflected border sampled by this transform.
    left=min(w,max(0,math.ceil(-x0)+2))
    right=min(w,max(0,math.ceil(x0+w/scale-w)+2))
    top=min(h,max(0,math.ceil(-y0)+2))
    bottom=min(h,max(0,math.ceil(y0+h/scale-h)+2))
    pad = Image.fromarray(
        np.pad(np.asarray(image), ((top, bottom), (left, right), (0, 0)), mode="reflect")
    )
    try:return pad.transform(
        (w, h),
        Image.Transform.AFFINE,
        (
            1 / scale,
            0,
            left + x0,
            0,
            1 / scale,
            top + y0,
        ),
        Image.Resampling.BILINEAR,
    )
    finally:pad.close()


def linear_blur(image, dx, dy):
    """Motion blur without intermediate float32 image stacks."""
    if max(abs(dx), abs(dy)) < 0.5:
        return image

    pixels = np.asarray(image)  # RGB uint8, a read-only view when possible
    h, w = pixels.shape[:2]

    if abs(dy) < 0.5 or abs(dx) < 0.5:
        horizontal = abs(dx) >= abs(dy)
        radius = max(1, round(abs(dx if horizontal else dy)))
        axis = 1 if horizontal else 0
        padding = (
            ((0, 0), (radius, radius), (0, 0))
            if horizontal
            else ((radius, radius), (0, 0), (0, 0))
        )
        padded = np.pad(pixels, padding, mode="reflect")

        # Integer summed-area line.  This is much smaller than the original
        # float32 pad + concatenate + cumsum + result pipeline.
        shape = list(padded.shape)
        shape[axis] += 1
        integral = np.empty(shape, dtype=np.uint32)
        first = [slice(None)] * 3
        rest = [slice(None)] * 3
        first[axis] = slice(0, 1)
        rest[axis] = slice(1, None)
        integral[tuple(first)] = 0
        np.cumsum(padded, axis=axis, dtype=np.uint32, out=integral[tuple(rest)])

        high = [slice(None)] * 3
        low = [slice(None)] * 3
        high[axis] = slice(2 * radius + 1, None)
        low[axis] = slice(None, -(2 * radius + 1))
        average = (
            integral[tuple(high)] - integral[tuple(low)]
        ) // (2 * radius + 1)
        return Image.fromarray(average.astype(np.uint8))

    # At most 17*255=4335, which fits in uint16 without overflow.
    px, py = math.ceil(abs(dx)), math.ceil(abs(dy))
    padded = np.pad(pixels, ((py, py), (px, px), (0, 0)), mode="reflect")
    total = np.zeros((h, w, 3), dtype=np.uint16)
    for t in _DIAGONAL_OFFSETS:
        x, y = px + round(t * dx), py + round(t * dy)
        np.add(total, padded[y : y + h, x : x + w], out=total)
    total //= len(_DIAGONAL_OFFSETS)
    return Image.fromarray(total.astype(np.uint8))


def wipe_frame(a, b, u, direction):
    """True eight-direction reveal of INCOMING B (not a speed-blur swipe).

    For right/down the revealing frontier moves left->right/top->bottom.
    Diagonals reveal from their named starting corner to the opposite one.
    Foreground frame motion is rendered separately; the wipe only joins A->B.
    """
    import numpy as np
    if a.size != b.size:
        raise ValueError('Wipe frames must match dimensions')
    w, h = a.size
    x = (np.arange(w, dtype=np.float32) + 0.5) / w
    y = (np.arange(h, dtype=np.float32) + 0.5) / h
    # Position increases in the requested wipe/reveal direction.
    vectors = {
        'right': (1, 0), 'left': (-1, 0),
        'down': (0, 1), 'up': (0, -1),
        'down_right': (1, 1), 'down_left': (-1, 1),
        'up_right': (1, -1), 'up_left': (-1, -1),
    }
    if direction not in vectors:
        raise ValueError('Unknown WIPE direction: '+direction)
    vx, vy = vectors[direction]
    # For diagonal wipes, the sum of two normalized coordinates creates a
    # line frontier moving between opposite corners, not an X-shaped effect.
    xx = x if vx >= 0 else 1 - x
    yy = y if vy >= 0 else 1 - y
    if vx and vy: phase = (xx[None, :] + yy[:, None]) / 2
    elif vx: phase = np.broadcast_to(xx[None, :], (h, w))
    else: phase = np.broadcast_to(yy[:, None], (h, w))
    # ~1.5px soft edge prevents aliasing without turning wipe into fade.
    feather = 1.5 / min(w,h)
    mask = np.clip((float(u) - phase) / feather + 0.5, 0, 1)
    return Image.composite(b, a, Image.fromarray((mask*255).astype(np.uint8), mode='L'))


def frame(a, b, u, effect):
    """Render a single transition frame, preserving all existing effects."""
    if effect == "fade":
        return Image.blend(a, b, u)
    if effect.startswith('wipe_'):
        return wipe_frame(a, b, u, effect[len('wipe_'):])

    outgoing = u < 0.5
    image = a if outgoing else b
    phase = 2 * u if outgoing else 2 * (1 - u)
    strength = phase**3
    w, h = image.size

    if effect in ("zoom_in", "zoom_out"):
        if effect == "zoom_in":
            scale = 1 + 1.8 * strength if outgoing else 1 - 0.28 * strength
        else:
            scale = 1 - 0.45 * strength if outgoing else 1 + 1.8 * strength
        if strength < 0.0001:
            return image.copy()

        # Only one transformed sample is held in RAM at a time.  The exact
        # average of nine uint8 samples fits safely in a uint16 accumulator.
        total = np.zeros((h, w, 3), dtype=np.uint16)
        for offset in _RADIAL_OFFSETS:
            sample = mirror_transform(image, scale * (1 + offset * strength))
            try:np.add(total, np.asarray(sample), out=total)
            finally:sample.close()
        total //= len(_RADIAL_OFFSETS)
        return Image.fromarray(total.astype(np.uint8)).filter(
            ImageFilter.GaussianBlur(strength * min(w, h) * 0.004)
        )

    direction = effect.removeprefix("swipe_")
    vectors = {
        "left": (-1, 0),
        "right": (1, 0),
        "up": (0, -1),
        "down": (0, 1),
        "up_left": (-1, -1),
        "up_right": (1, -1),
        "down_left": (-1, 1),
        "down_right": (1, 1),
    }
    if direction not in vectors:
        raise ValueError("Unknown camera transition: " + effect)
    # Names follow camera travel. Foreground travels in the opposite direction,
    # just as it does in the incoming pan. Wipe reveal keeps its own frontier.
    vx, vy = vectors[direction]
    sx, sy = -vx, -vy
    sign = 1 if outgoing else -1
    transformed = mirror_transform(
        image,
        1 + 0.10 * strength,
        sign * sx * w * 0.72 * strength,
        sign * sy * h * 0.72 * strength,
    )
    return linear_blur(transformed, sx * w * 0.075 * strength, sy * h * 0.075 * strength)


def _decoder_command(path, start, count, fps):
    """Produce RGB24 frames on stdout; never buffer the full segment in Python."""
    return [
        "ffmpeg",
        "-hide_banner",
        "-loglevel", "error",
        "-nostdin",
        "-threads", "1",
        "-ss", str(start / fps),
        "-i", str(path),
        "-an", "-sn", "-dn",
        "-frames:v", str(count),
        "-pix_fmt", "rgb24",
        "-f", "rawvideo",
        "pipe:1",
    ]


def _read_frame(process, w, h, source, log_path):
    expected = w * h * 3
    raw = process.stdout.read(expected)
    if len(raw) != expected:
        raise RuntimeError(
            f"Camera transition source {source}: expected {expected} RGB bytes "
            f"per frame, got {len(raw)}. See FFmpeg log: {log_path}"
        )
    return Image.frombytes("RGB", (w, h), raw)


def segment(previous, next_scene, start, count, w, h, fps, effect, target):
    """Render one boundary with streaming decoders and an atomic MP4 cache."""
    target = Path(target)
    if count <= 0 or fps <= 0 or min(w, h) <= 0:
        raise ValueError("Invalid camera transition frame count, FPS, or dimensions")
    signature = hashlib.sha256(
        json.dumps(
            [
                VERSION,
                str(previous), Path(previous).stat().st_mtime_ns,
                str(next_scene), Path(next_scene).stat().st_mtime_ns,
                start, count, w, h, fps, effect,
            ]
        ).encode()
    ).hexdigest()
    sig = target.with_suffix(".signature")
    if (
        target.is_file()
        and target.stat().st_size > 0
        and sig.is_file()
        and sig.read_text(encoding="utf-8") == signature
    ):
        return

    # A valid .mp4 suffix allows FFmpeg to determine the output container.
    temp = target.with_name(target.stem + ".partial" + target.suffix)
    log_path = target.with_suffix(".log")
    temp.unlink(missing_ok=True)  # Stale output from an interrupted render.
    frame_size = w * h * 3
    processes = []

    try:
        with log_path.open("wb") as log:
            a_decoder = subprocess.Popen(
                _decoder_command(previous, start, count, fps),
                stdout=subprocess.PIPE, stderr=log, bufsize=frame_size,
            )
            processes.append(a_decoder)
            b_decoder = subprocess.Popen(
                _decoder_command(next_scene, 0, count, fps),
                stdout=subprocess.PIPE, stderr=log, bufsize=frame_size,
            )
            processes.append(b_decoder)
            encode_cmd = [
                "ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin",
                "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
                "-s", f"{w}x{h}", "-r", str(fps),
                "-i", "pipe:0", "-an", "-frames:v", str(count),
                "-c:v", "libx264", "-threads", "2", "-preset", "ultrafast",
                "-crf", "17", "-pix_fmt", "yuv420p", str(temp),
            ]
            encoder = subprocess.Popen(
                encode_cmd, stdin=subprocess.PIPE, stderr=log, bufsize=frame_size,
            )
            processes.append(encoder)

            for i in range(count):
                first = _read_frame(a_decoder, w, h, previous, log_path)
                second = _read_frame(b_decoder, w, h, next_scene, log_path)
                rendered = frame(first, second, i / max(1, count - 1), effect)
                encoder.stdin.write(rendered.tobytes())

            encoder.stdin.close()
            if encoder.wait() != 0:
                raise RuntimeError(f"FFmpeg camera transition encoder failed; see {log_path}")
            for decoder, source in ((a_decoder, previous), (b_decoder, next_scene)):
                decoder.stdout.close()
                if decoder.wait() != 0:
                    raise RuntimeError(
                        f"FFmpeg camera transition decoder failed for {source}; see {log_path}"
                    )

        os.replace(temp, target)
        sig.write_text(signature, encoding="utf-8")
    except BaseException:
        for proc in processes:
            if proc.poll() is None:
                proc.kill()
            for pipe in (proc.stdin, proc.stdout):
                if pipe is not None and not pipe.closed:
                    try:
                        pipe.close()
                    except OSError:
                        # Encoder stdin may already be a broken pipe.
                        pass
            proc.wait()
        temp.unlink(missing_ok=True)
        raise


def graph(scenes, shots, fps, count, w, h, effects, work):
    """Replace boundaries once; concatenate exact frame ranges; audio untouched."""
    if len(scenes) != len(shots) or len(effects) != len(scenes) - 1:
        raise ValueError("Camera transition scene/shot/effect count mismatch")
    work = Path(work)
    inputs = list(scenes)
    boundaries = []
    counts = list(count) if isinstance(count, (list, tuple)) else [count] * len(effects)
    if len(counts) != len(effects):
        raise ValueError("Transition count mismatch")

    measured_start=time.time(); measured_frames=0; measured_done=0
    total_frames=sum(counts)
    (work/'transition-build.log.started.json').write_text(json.dumps({'started':measured_start,'frames':total_frames}),encoding='utf-8')
    (work/'transition-build.log.progress').write_text('frame=0\n',encoding='utf-8')
    for i, effect in enumerate(effects):
        start = round((shots[i]["end"] - shots[i]["start"]) * fps)
        target = work / f"camera-transition-{i:02}.mp4"
        print(f"Transition {i + 1}/{len(effects)}: {effect}", flush=True)
        cache_signature=target.with_suffix('.json')
        before_when=cache_signature.stat().st_mtime_ns if cache_signature.exists() else None
        segment_started=time.time()
        segment(scenes[i], scenes[i + 1], start, counts[i], w, h, fps, effect, target)
        if cache_signature.exists() and cache_signature.stat().st_mtime_ns!=before_when:
            measured_frames+=counts[i]
            measured_done+=max(.001,time.time()-segment_started)
        (work/'transition-build.log.progress').write_text('frame='+str(sum(counts[:i+1]))+'\nfresh_frames='+str(measured_frames)+'\nfresh_seconds='+str(measured_done)+'\n',encoding='utf-8')
        boundaries.append(len(inputs))
        inputs.append(target)

    (work/'transition-build.log.timing.json').write_text(json.dumps({'started':measured_start,'finished':time.time(),'seconds':measured_done,'frames':measured_frames,'success':True}),encoding='utf-8')
    filters = []
    labels = []
    for i, shot in enumerate(shots):
        begin = counts[i - 1] if i else 0
        end = round((shot["end"] - shot["start"]) * fps)
        if end > begin:
            label = f"body{i}"
            filters.append(
                f"[{i}:v]trim=start_frame={begin}:end_frame={end},"
                f"setpts=PTS-STARTPTS,settb=AVTB[{label}]"
            )
            labels.append(label)
        if i < len(boundaries):
            label = f"edge{i}"
            filters.append(
                f"[{boundaries[i]}:v]setpts=PTS-STARTPTS,settb=AVTB[{label}]"
            )
            labels.append(label)
    filters.append(
        "".join(f"[{name}]" for name in labels)
        + f"concat=n={len(labels)}:v=1:a=0[camera_visual]"
    )
    return inputs, filters, "camera_visual"
