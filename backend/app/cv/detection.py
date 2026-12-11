from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path
from threading import Lock

import cv2
import numpy as np

from .config import PairConfig, ROOT


@dataclass
class Detection:
    box: tuple[int, int, int, int]
    mask: np.ndarray
    kind: str
    confidence: float

    @property
    def center(self):
        x, y, w, h = self.box
        return x + w / 2, y + h / 2


@lru_cache(maxsize=4)
def _model(weights):
    from ultralytics import YOLO

    path = ROOT / weights
    if not path.is_file():
        raise FileNotFoundError(path)
    return YOLO(str(path))


_predict_lock = Lock()


def _predict(frames, weights, imgsz, conf, device, **kwargs):
    # The cached Ultralytics predictor keeps mutable inference state.
    with _predict_lock:
        return _model(weights).predict(list(frames), imgsz=imgsz, conf=conf,
                                       device=device, verbose=False, **kwargs)


def detect_frames(frames, cfg: PairConfig):
    results = _predict(frames, cfg.segment_weights, max(cfg.imgsz, 1280), cfg.conf,
                       cfg.device, retina_masks=True)
    detections = []
    for frame, result in zip(frames, results):
        lights = []
        height, width = frame.shape[:2]
        if result.masks is not None:
            for mask, (x1, y1, x2, y2, confidence, kind) in zip(
                    result.masks.data, result.boxes.data.cpu().tolist()):
                left, top = max(int(x1), 0), max(int(y1), 0)
                right, bottom = min(int(np.ceil(x2)), width), min(int(np.ceil(y2)), height)
                pixels = mask[top:bottom, left:right].cpu().numpy().astype(np.uint8)
                if pixels.any():
                    lights.append(Detection((left, top, right-left, bottom-top), pixels,
                                            "car" if kind == 1 else "pedestrian", confidence))
        detections.append(sorted(lights, key=lambda light: light.center))
    return detections


def moving_boxes(frames, cfg: PairConfig):
    results = _predict(frames, cfg.moving_weights, cfg.moving_imgsz, cfg.moving_conf,
                       cfg.device, classes=[0, 1, 2, 3, 5, 7])
    return [[tuple(map(int, box)) for box in result.boxes.xyxy.cpu().tolist()] for result in results]


def recover_lights(frame, missing_lights, cfg):
    """Put zoomed search regions on one inference image and map them back."""
    tile = 256
    grid = max(cfg.imgsz, 1280) // tile
    size = tile * grid
    height, width = frame.shape[:2]
    searches = [(light, span) for light in missing_lights for span in (1., .68)]
    recovered = []
    for offset in range(0, len(searches), grid**2):
        canvas = np.full((size, size, 3), 114, np.uint8)
        regions = []
        for i, (light, scale) in enumerate(searches[offset:offset+grid**2]):
            cx, cy = light.center
            span = round(max(tile / cfg.local_zoom, max(light.box[2:]) * 2.4) * scale)
            left, top = max(0, round(cx-span/2)), max(0, round(cy-span/2))
            right, bottom = min(left+span, width), min(top+span, height)
            tx, ty = i % grid * tile, i // grid * tile
            canvas[ty:ty+tile, tx:tx+tile] = cv2.resize(frame[top:bottom, left:right],
                                                        (tile, tile), interpolation=cv2.INTER_CUBIC)
            regions.append((left, top, (right-left)/tile, (bottom-top)/tile))
        found, = detect_frames([canvas], replace(cfg, conf=cfg.local_conf))
        for light in found:
            cx, cy = light.center
            col, row = int(cx)//tile, int(cy)//tile
            index = row * grid + col
            if index >= len(regions):
                continue
            x, y, sx, sy = regions[index]
            matrix = np.array([[sx, 0, x-col*tile*sx], [0, sy, y-row*tile*sy], [0, 0, 1.]])
            candidate = warp_light(light, matrix, frame.shape)
            if candidate is not None:
                target = searches[offset+index][0]
                dx, dy = np.subtract(target.center, candidate.center)
                if abs(dx) <= max(6, target.box[2] * .6) and abs(dy) <= max(6, target.box[3] * .6):
                    recovered.append(candidate)
    return sorted(recovered, key=lambda light: -light.confidence)


def warp_light(light, matrix, shape):
    x, y, w, h = light.box
    corners = np.float32([[[x, y], [x+w, y], [x+w, y+h], [x, y+h]]])
    mapped = cv2.perspectiveTransform(corners, matrix)[0]
    height, width = shape[:2]
    left, top = np.maximum(np.floor(mapped.min(axis=0)).astype(int), 0)
    right, bottom = np.minimum(np.ceil(mapped.max(axis=0)).astype(int), (width, height))
    if right <= left or bottom <= top:
        return None
    local = np.array([[1, 0, -left], [0, 1, -top], [0, 0, 1]]) @ matrix
    local = local @ np.array([[1, 0, x], [0, 1, y], [0, 0, 1]])
    pixels = cv2.warpPerspective(light.mask, local, (int(right-left), int(bottom-top)),
                                 flags=cv2.INTER_NEAREST)
    if not pixels.any():
        return None
    return Detection(tuple(map(int, (left, top, right-left, bottom-top))), pixels,
                     light.kind, light.confidence)


def read_image(path):
    return cv2.imdecode(np.frombuffer(Path(path).read_bytes(), np.uint8), cv2.IMREAD_COLOR)


def write_image(path, image):
    extension = Path(path).suffix or ".jpg"
    ok, encoded = cv2.imencode(extension, image)
    if not ok:
        raise ValueError(f"Cannot encode {path}")
    Path(path).write_bytes(encoded.tobytes())
