"""Read and write the common JSON hash/array atlas formats. All coordinates are native pixels."""
from __future__ import annotations

import json
import os
from pathlib import Path

from PIL import Image

from .sheet import frame_grid


def export(image, output, frame, dialect, layout, count, duration, tag, margin, spacing):
    image, output = Path(image), Path(output)
    if output.resolve() == image.resolve():
        raise ValueError("metadata output must differ from the texture")
    with Image.open(image) as im:
        width, height = im.size
    fw, fh, cols, rows = frame_grid((width, height), frame, None, None, margin, spacing)
    count = cols * rows if count is None else count
    if not 1 <= count <= cols * rows:
        raise ValueError("frame count exceeds the sheet grid")
    if tag and dialect != "aseprite":
        raise ValueError("frame tags require Aseprite format")
    records = {}
    for i in range(count):
        x = margin + (i % cols) * (fw + spacing)
        y = margin + (i // cols) * (fh + spacing)
        size = {"w": fw, "h": fh}
        record = {"frame": {"x": x, "y": y, **size}, "rotated": False, "trimmed": False,
                  "spriteSourceSize": {"x": 0, "y": 0, **size}, "sourceSize": size}
        if dialect == "aseprite":
            record["duration"] = duration
        else:
            record["pivot"] = {"x": 0.5, "y": 0.5}
        records[f"{image.stem}_{i:02d}"] = record
    meta = {"app": "lnpx", "image": Path(os.path.relpath(image, output.parent)).as_posix(),
            "size": {"w": width, "h": height}, "scale": "1", "format": "RGBA8888"}
    if dialect == "aseprite":
        meta["frameTags"] = [{"name": tag, "from": 0, "to": count - 1, "direction": "forward"}] if tag else []
    frames = records if layout == "hash" else [dict(filename=k, **v) for k, v in records.items()]
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps({"frames": frames, "meta": meta}, indent=2) + "\n", encoding="utf-8")
    return {"output": str(output), "format": dialect, "layout": layout, "frames": count}


def _integers(obj, keys):
    if not isinstance(obj, dict) or any(type(obj.get(k)) is not int for k in keys):
        raise ValueError(f"expected integer fields {', '.join(keys)}")
    return tuple(obj[k] for k in keys)


def _rect(obj):
    x, y, w, h = _integers(obj, ("x", "y", "w", "h"))
    if min(x, y) < 0 or min(w, h) <= 0:
        raise ValueError("invalid rectangle")
    return x, y, w, h


def _frame(record, dialect, texture):
    x, y, w, h = _rect(record.get("frame"))
    for flag in ("trimmed", "rotated"):
        if type(record.get(flag)) is not bool:
            raise ValueError(f"{flag} must be a boolean")
    # frame.w/h is the unrotated sprite size; a rotated sprite occupies h x w on the texture.
    pw, ph = (h, w) if record["rotated"] else (w, h)
    if x + pw > texture[0] or y + ph > texture[1]:
        raise ValueError("frame outside texture")
    sx, sy, sw, sh = _rect(record.get("spriteSourceSize"))
    full = _integers(record.get("sourceSize"), ("w", "h"))
    if sx + sw > full[0] or sy + sh > full[1]:
        raise ValueError("trim rectangle outside source")
    if (sw, sh) != (w, h):
        raise ValueError("source rectangle does not match packed size")
    if not record["trimmed"] and (sx or sy or (sw, sh) != full):
        raise ValueError("untrimmed frame must cover source")
    if dialect == "aseprite" and (type(record.get("duration")) is not int or record["duration"] <= 0):
        raise ValueError("duration must be positive milliseconds")
    if "pivot" in record:
        pivot = record["pivot"]
        if not isinstance(pivot, dict) or any(type(pivot.get(k)) not in (int, float) for k in ("x", "y")):
            raise ValueError("pivot needs numeric x and y")
    return x, y, x + pw, y + ph


def _unique_keys(pairs):
    obj = {}
    for key, val in pairs:
        if key in obj:
            raise ValueError(f"duplicate JSON key {key}")
        obj[key] = val
    return obj


def _records(frames):
    if isinstance(frames, dict):
        return list(frames.items())
    if isinstance(frames, list) and all(isinstance(r, dict) for r in frames):
        return [(r.get("filename"), r) for r in frames]
    raise ValueError("frames must be a hash or array of frame records")


def timing(path, min_ms=None, max_ms=None, tick_ms=None):
    if min_ms is not None and max_ms is not None and min_ms > max_ms:
        raise ValueError("--min-ms must not exceed --max-ms")
    doc = json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=_unique_keys)
    if not isinstance(doc, dict) or not doc.get("frames"):
        raise ValueError("expected an atlas with frames")
    elapsed = 0
    frames = []
    for index, (name, record) in enumerate(_records(doc["frames"])):
        if not isinstance(record, dict):
            raise ValueError(f"frame {index} must be an object")
        duration = record.get("duration")
        issues = []
        start, ticks = elapsed, None
        if type(duration) is not int or duration <= 0:
            issues.append("invalid_duration")
            duration = elapsed = None
        else:
            if min_ms is not None and duration < min_ms:
                issues.append("below_min")
            if max_ms is not None and duration > max_ms:
                issues.append("above_max")
            if tick_ms is not None:
                if duration % tick_ms:
                    issues.append("off_tick")
                else:
                    ticks = duration // tick_ms
            if elapsed is not None:
                elapsed += duration
        frames.append({"index": index, "name": name, "start_ms": start, "duration_ms": duration,
                       "ticks": ticks, "issues": issues})
    return {"pass": all(not f["issues"] for f in frames), "total_ms": elapsed, "frames": frames}


def validate(path, image=None, dialect=None, frame=None, margin=0, spacing=0, expected_count=None):
    path = Path(path)
    errors, boxes = [], {}
    count = 0
    try:
        doc = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_keys)
        meta, frames = doc["meta"], doc["frames"]
        texture = _integers(meta.get("size"), ("w", "h"))
        with Image.open(image or path.parent / meta["image"]) as im:
            im.load()
            if im.size != texture:
                errors.append("meta.size differs from texture")
        records = _records(frames)
        count = len(records)
        if expected_count is not None and count != expected_count:
            errors.append(f"expected {expected_count} frames, found {count}")
        if frame:
            frame_grid(texture, frame, None, None, margin, spacing)
        if not count:
            errors.append("atlas has no frames")
        if dialect is None:
            ase = ("frameTags" in meta or "aseprite" in str(meta.get("app", "")).lower()
                   or any("duration" in r for _, r in records))
            dialect = "aseprite" if ase else "texturepacker"
        names = set()
        for i, (name, record) in enumerate(records):
            if not isinstance(name, str) or not name or name in names:
                errors.append(f"frame {i} needs a unique name")
                continue
            names.add(name)
            try:
                x, y, right, bottom = _frame(record, dialect, texture)
            except (ValueError, AttributeError) as exc:
                errors.append(f"{name}: {exc}")
                continue
            if frame:
                fw, fh = frame
                if ((right - x, bottom - y) != frame or x < margin or y < margin
                        or right > texture[0] - margin or bottom > texture[1] - margin
                        or (x - margin) % (fw + spacing) or (y - margin) % (fh + spacing)):
                    errors.append(f"{name} is off the declared frame grid")
            for other, (ox, oy, ex, ey) in boxes.items():
                if x < ex and ox < right and y < ey and oy < bottom:
                    errors.append(f"{name} overlaps {other}")
                    break
            boxes[name] = (x, y, right, bottom)
        for tag in meta.get("frameTags", []):
            start, end = _integers(tag, ("from", "to"))
            if not 0 <= start <= end < count or not tag.get("name"):
                errors.append("invalid frame tag name or range")
    except (OSError, TypeError, KeyError, AttributeError, ValueError) as exc:
        errors.append(str(exc))
    return {"pass": not errors, "errors": errors, "frames": count, "format": dialect}
