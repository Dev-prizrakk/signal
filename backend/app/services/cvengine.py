"""Обёртка над CV-движком (app.cv) для приложения «Сигнал».

Движок загружается один раз и работает под глобальным замком:
инференс на CPU тяжёлый, параллельные вызовы лишь конкурировали бы
за ядра. Порог уверенности берётся из таблицы settings.
"""
import logging
from dataclasses import replace
from threading import Lock

import cv2
import numpy as np

from ..db import get_setting
from .. import cv

logger = logging.getLogger(__name__)

ENGINE_LOCK = Lock()
ENGINE_READY = False


def pair_config(conf: float | None = None):
    cfg = cv.PairConfig.from_yaml()
    # Пороги наклона переопределяются настройками оператора (раздел «Настройки»).
    tilt_warn = get_setting("tilt_warn_deg")
    tilt_alert = get_setting("tilt_alert_deg")
    overrides = {}
    if tilt_warn is not None:
        overrides["tilt_warn_deg"] = float(tilt_warn)
    if tilt_alert is not None:
        overrides["tilt_alert_deg"] = float(tilt_alert)
    if overrides:
        cfg = replace(cfg, **overrides)
    if conf is not None:
        cfg = replace(cfg, conf=float(conf))
    return cfg


def analyze_pair(ref_img: np.ndarray, cur_img: np.ndarray):
    """Сравнение эталона и текущего кадра. Возвращает cv.PairResult."""
    conf = get_setting("model_conf")
    cfg = pair_config(conf)
    with ENGINE_LOCK:
        global ENGINE_READY
        if not ENGINE_READY:
            logger.info("Первый запуск CV-движка, загрузка весов модели")
        result = cv.analyze_pair(ref_img, cur_img, cfg)
        ENGINE_READY = True
    return result


def detect_lights(image: np.ndarray):
    """Обнаружение светофоров на одном изображении (без сравнения)."""
    conf = get_setting("model_conf")
    cfg = pair_config(conf)
    with ENGINE_LOCK:
        found, = cv.detection.detect_frames([image], cfg)
    return found


def draw_boxes(image: np.ndarray, boxes: list[tuple], labels: list[str]) -> np.ndarray:
    """Рамки обнаружения для отображения. boxes — (x, y, w, h)."""
    canvas = image.copy()
    for (x, y, w, h), label in zip(boxes, labels):
        cv2.rectangle(canvas, (x, y), (x + w, y + h), (246, 130, 59), 2)
        (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
        cv2.rectangle(canvas, (x, y - th - 8), (x + tw + 6, y), (246, 130, 59), -1)
        cv2.putText(canvas, label, (x + 3, y - 5), cv2.FONT_HERSHEY_SIMPLEX,
                    0.5, (11, 17, 32), 1, cv2.LINE_AA)
    return canvas
