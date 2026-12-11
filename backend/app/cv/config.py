from dataclasses import dataclass
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[3]


@dataclass(frozen=True)
class PairConfig:
    segment_weights: str = "task-source/example work/Hackathon/data/10.12/model/best_segment.pt"
    moving_weights: str = "backend/weights/yolo11n.pt"
    device: str | None = None
    imgsz: int = 1280
    conf: float = .25
    local_conf: float = .12
    local_zoom: float = 2.8
    moving_imgsz: int = 960
    moving_conf: float = .25
    feature_size: int = 1280
    feature_count: int = 3500
    feature_ratio: float = .73
    ransac_px: float = 3
    min_inliers: int = 12
    min_homography_inliers: int = 24
    min_inlier_fraction: float = .23
    min_background_span: float = .12
    camera_shift_px: float = 3
    camera_rotation_deg: float = .35
    camera_scale_delta: float = .008
    match_radius: float = .8
    match_min_px: float = 12
    match_iou_weight: float = .35
    tilt_warn_deg: float = 10
    tilt_alert_deg: float = 13
    shift_warn_ratio: float = .13
    shift_alert_ratio: float = .20
    shift_min_px: float = 3
    rotation_warn_ratio: float = .76
    rotation_alert_ratio: float = .62
    rotation_axis_deg: float = 11
    profile_min_edge: float = 8
    profile_min_coverage: float = .50
    broken_warn_area: float = .70
    broken_alert_area: float = .49
    replace_warn_sim: float = .40
    replace_alert_sim: float = .16
    door_side_min: float = .48
    door_side_delta: float = .62
    dark_mean: float = 36
    low_contrast: float = 13
    occlusion_fraction: float = .30
    unchanged_error: float = .25
    phase_unchanged_error: float = .42
    housing_edge_similarity: float = .79
    exposure_delta: float = 30
    glare_fraction: float = .13
    fragment_keep_error: float = 13
    fragment_loss_error: float = 23
    template_similarity: float = .84
    template_improvement: float = .18
    vegetation_fraction: float = .30
    vegetation_texture: float = 400
    added_confidence: float = .75
    added_min_px: float = 8
    added_ref_similarity: float = .5
    reliable_confidence: float = .45
    same_structure: float = .60
    strong_change: float = .2272
    housing_visible: float = .40
    residual_max: float = .65
    blur_ratio: float = .25
    hanging_enabled: bool = True
    hanging_max_y: float = .65

    @classmethod
    def from_yaml(cls, path: str | Path = ROOT / "backend/config.yaml") -> "PairConfig":
        with Path(path).open(encoding="utf-8-sig") as file:
            config = yaml.safe_load(file) or {}
        return cls(**(config.get("pairs") or {}))
