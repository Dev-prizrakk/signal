import csv
import json
import logging
import re
from collections import defaultdict
from datetime import datetime
from pathlib import Path


IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tif", ".tiff"}
ROLES = {"ref": "ref", "cur": "cur", "эталон": "ref", "текущий": "cur"}
ROLE_TOKEN = re.compile(r"(?:^|[_. -])(ref|cur|эталон|текущий)(?=$|[_. -])", re.I)
TIMESTAMP = re.compile(
    r"(?<!\d)(\d{4})[-_.]?(\d{2})[-_.]?(\d{2})[T_ .-]?"
    r"(\d{2})[-_.:]?(\d{2})(?:[-_.:]?(\d{2}))?(?!\d)", re.I
)
CAMERA_HASH = re.compile(r"^[0-9a-f]{8}-(?=[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$)", re.I)


def _relative_images(folder):
    return {path.relative_to(folder): path for path in sorted(folder.rglob("*"))
            if path.suffix.lower() in IMAGE_SUFFIXES and path.is_file()
            and path.resolve().is_relative_to(folder.resolve())}


def _manifest_pairs(folder, images):
    for path in sorted(folder.iterdir(), key=lambda path: (path.stem.casefold() != "manifest", path.name)):
        if not path.is_file() or path.suffix.lower() not in {".csv", ".json"}:
            continue
        explicit = path.stem.casefold() == "manifest"
        with path.open(encoding="utf-8-sig", newline="") as file:
            if path.suffix.lower() == ".csv":
                reader = csv.DictReader(file)
                fields = set(reader.fieldnames or ())
                if {"ref", "cur"} <= fields and not {"alignment_ok", "extra_lights"} <= fields:
                    return _manifest_rows(list(reader), images, path)
            else:
                try:
                    rows = json.load(file)
                except ValueError:
                    if explicit:
                        raise
                    continue
                if isinstance(rows, dict):
                    rows = rows.get("pairs", [rows])
                if isinstance(rows, list) and (explicit or any(
                    isinstance(row, dict) and {"ref", "cur"} <= row.keys()
                    and not {"alignment", "error"} & row.keys() for row in rows
                )):
                    return _manifest_rows(rows, images, path)
        if explicit:
            raise ValueError(f"{path.name}: expected ref and cur columns")
    return None


def _manifest_rows(rows, images, path):
    pairs = []
    for index, row in enumerate(rows, 1):
        if not isinstance(row, dict):
            raise ValueError(f"{path.name}, row {index}: expected ref and cur paths")
        try:
            ref, cur = (images[Path(row[key])] for key in ("ref", "cur"))
        except (KeyError, TypeError):
            raise ValueError(f"{path.name}, row {index}: ref and cur must name images inside the batch folder") from None
        if ref == cur:
            raise ValueError(f"{path.name}, row {index}: ref and cur must be distinct images")
        pairs.append((str(row.get("pair") or row.get("name") or f"{index}-{cur.stem}"), ref, cur))
    return pairs


def _role_key(relative):
    for index, part in enumerate(relative.parent.parts):
        role = ROLES.get(part.casefold())
        if role:
            key = Path(*relative.parts[:index], *relative.parts[index + 1:]).with_suffix("")
            return key.as_posix(), role
    for index, part in reversed(list(enumerate(relative.with_suffix("").parts))):
        match = ROLE_TOKEN.search(part)
        if match:
            cleaned = (part[:match.start()] + part[match.end():]).strip("_. -")
            return Path(*relative.parts[:index], cleaned, *relative.with_suffix("").parts[index + 1:]).as_posix(), ROLES[match[1].casefold()]
    return None


def _dated_frame(relative):
    match = TIMESTAMP.search(relative.stem)
    if not match:
        return None
    try:
        date = datetime(*(int(value or 0) for value in match.groups()))
    except ValueError:
        return None
    camera = (relative.stem[:match.start()].rstrip("_. -") + " " +
              relative.stem[match.end():].lstrip("_. -")).strip()
    camera = CAMERA_HASH.sub("", camera)
    return (relative.parent / camera).as_posix(), date


def _infer_pairs(images):
    roles = defaultdict(lambda: defaultdict(list))
    dated = defaultdict(list)
    for relative, image in images.items():
        role_key = _role_key(relative)
        if role_key:
            name, role = role_key
            roles[name.casefold()][role].append((name, image))
        elif frame := _dated_frame(relative):
            camera, date = frame
            dated[camera.casefold()].append((date, camera, image))
    pairs = []
    for slots in roles.values():
        if len(slots["ref"]) == len(slots["cur"]) == 1:
            name, ref = slots["ref"][0]
            pairs.append((name, ref, slots["cur"][0][1]))
    for frames in dated.values():
        (first, camera, ref), *later = sorted(frames)
        pairs.extend((camera if len(later) == 1 else f"{camera}/{cur.stem}", ref, cur)
                     for date, _, cur in later if date > first)
    return sorted(pairs)


def pair_files(folder, *, warn=None):
    """Return pairs and report every unused image through the supplied warning callback."""
    if not folder.is_dir():
        raise ValueError(f"Not a directory: {folder}")
    images = _relative_images(folder)
    pairs = _manifest_pairs(folder, images)
    if pairs is None:
        pairs = _infer_pairs(images)
    used = {image for _, ref, cur in pairs for image in (ref, cur)}
    for relative, path in images.items():
        if path not in used:
            (warn or logging.getLogger(__name__).warning)(f"Unpaired image: {relative}")
    return pairs
