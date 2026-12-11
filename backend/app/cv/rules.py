import cv2
import lap
import numpy as np


def iou(a, b):
    ax, ay, aw, ah = a.box
    bx, by, bw, bh = b.box
    left, top = max(ax, bx), max(ay, by)
    right, bottom = min(ax+aw, bx+bw), min(ay+ah, by+bh)
    intersection = 0
    if right > left and bottom > top:
        intersection = int(np.count_nonzero(
            a.mask[top-ay:bottom-ay, left-ax:right-ax]
            & b.mask[top-by:bottom-by, left-bx:right-bx]))
    return intersection / (int(a.mask.sum()) + int(b.mask.sum()) - intersection)


def match(ref, cur, cfg):
    if not ref or not cur:
        return {}
    cost = np.full((len(ref), len(cur)), np.inf)
    for i, a in enumerate(ref):
        radius = max(cfg.match_min_px, cfg.match_radius * max(a.box[2:]))
        for j, b in enumerate(cur):
            distance = np.linalg.norm(np.subtract(a.center, b.center))
            if distance < radius:
                cost[i, j] = distance / radius + cfg.match_iou_weight * (1 - iou(a, b))
    # Jonker–Volgenant solves the same minimum-cost assignment as Hungarian.
    # A finite limit supplies dummy assignments for gated pairs.
    limit = (1 + cfg.match_iou_weight) * (min(len(ref), len(cur)) + 1)
    _, assignments, _ = lap.lapjv(cost, extend_cost=True, cost_limit=limit)
    return {i: int(j) for i, j in enumerate(assignments) if j >= 0}


def match_parallax(ref, cur, matches, stable, ref_image, cur_image, cfg):
    """Recover unambiguous housing matches beyond the normal position gate."""
    used = set(matches.values())
    candidates = []
    for i, a in enumerate(ref):
        if i in matches or i in stable or a.confidence < cfg.reliable_confidence:
            continue
        for j, b in enumerate(cur):
            if j in used or a.kind != b.kind or b.confidence < cfg.reliable_confidence:
                continue
            if np.linalg.norm(np.subtract(a.center, b.center)) > 2 * max(a.box[2:]):
                continue
            if any(min(u, v) < .70 * max(u, v) for u, v in zip(a.box[2:], b.box[2:])):
                continue
            similarity, _, _ = _appearance(ref_image, cur_image, a, b, unknown=0.)
            if similarity >= .75:
                candidates.append((i, j))
    return {i: j for i, j in candidates
            if sum(u == i for u, _ in candidates) == sum(v == j for _, v in candidates) == 1}


def crop(frame, box):
    x, y, w, h = box
    return frame[y:y+h, x:x+w]


def _lamp_pixels(patch):
    if patch.ndim == 3:
        high, low = patch.max(axis=2), patch.min(axis=2)
        bright = (low >= 205) | ((high >= 165) & (high-low >= 62))
    else:
        bright = patch >= 205
    count, labels, stats, _ = cv2.connectedComponentsWithStats(bright.astype(np.uint8))
    compact = np.zeros(count, dtype=np.uint8)
    compact[1:] = stats[1:, cv2.CC_STAT_AREA] <= bright.size * .31
    return cv2.dilate(compact[labels], np.ones((3, 3), np.uint8)) != 0


def phase_mask(ref, cur, box, support=None):
    a, b = crop(ref, box), crop(cur, box)
    pa, pb = _lamp_pixels(a), _lamp_pixels(b)
    if support is not None:
        pa &= support != 0
        pb &= support != 0
    excluded = pa | pb
    changed = np.any(np.abs(a.astype(np.int16)-b.astype(np.int16)) >= 44, axis=2)
    phase_changed = (pa.any() and pb.any()
                     and np.count_nonzero(excluded & changed) >= max(4, round(excluded.size * .035)))
    return excluded, phase_changed


def strong_exposure_change(ref, cur, visible, cfg):
    valid = visible[::8, ::8] != 0
    if not valid.any():
        return False
    a, b = (float(np.median(gray[::8, ::8][valid])) for gray in (ref, cur))
    return bool(abs(a-b) >= cfg.exposure_delta and min(a, b) < .75 * max(a, b))


def local_exposure_change(ref, cur, box):
    x, y, w, h = box
    pad = max(w, h)
    window = np.s_[max(0, y-pad):y+h+pad, max(0, x-pad):x+w+pad]
    a, b = [float(np.median(gray[window])) for gray in (ref, cur)]
    return abs(a-b) >= 28 and min(a, b) < .76 * max(a, b)


def glare_change(ref, cur, box, cfg):
    x, y, w, h = box
    extent = (slice(max(0, y-h//4), y+h+h//4), slice(max(0, x-w//2), x+w+w//2))
    a, b = (np.min(image[extent], axis=2) >= 222 for image in (ref, cur))
    return abs(float(a.mean())-float(b.mean())) >= cfg.glare_fraction


def mount_type(gray, light, cfg):
    x, y, w, h = light.box
    height, width = gray.shape
    pad = max(2*w, h, 12)
    left, right = max(0, x-pad), min(width, x+w+pad)
    top, bottom = max(0, y-h//2), min(height, y+4*h)
    vicinity = gray[top:bottom, left:right]
    vertical = horizontal = False
    lines = cv2.HoughLinesP(cv2.Canny(vicinity, 40, 110), 1, np.pi/180, 9,
                            minLineLength=max(7, min(w, h)), maxLineGap=5)
    if lines is not None:
        for x1, y1, x2, y2 in lines[:, 0]:
            dx, dy = abs(x1-x2), abs(y1-y2)
            mount_x = (x1+x2)/2 + left
            vertical |= (dy >= .7*h and dy > 4*dx and x-w*.6 <= mount_x <= x+w*1.6
                         and y+.55*h <= min(y1,y2)+top <= y+h*1.35
                         and max(y1,y2)+top >= y+h*1.55)
            horizontal |= (dx >= 2.4*w and dx > 5*dy
                           and min(x1,x2)+left <= x and max(x1,x2)+left >= x+w
                           and y-max(7, h*.24) <= (y1+y2)/2+top < y-1)
    if vertical:
        return "pole"
    if cfg.hanging_enabled and light.kind == "car" and horizontal and y+h <= height * cfg.hanging_max_y:
        return "hanging"
    return "pole" if y+h <= height-3 else "unknown"


def _shape(light):
    y, x = np.nonzero(light.mask)
    points = np.column_stack((x, y)).astype(np.float32)
    width, height = np.ptp(points, axis=0) + 1
    angle, elongation = 0., 1.
    if len(points) > 2:
        _, axes, variance = cv2.PCACompute2(points, None)
        angle = float(np.degrees(np.arctan2(axes[0, 0], axes[0, 1])))
        elongation = float(np.sqrt(variance[0, 0] / max(variance[1, 0], .01)))
    return angle, float(width), float(height), elongation, len(points)


def profile_evidence(light, gray, cfg, full_width=False, excluded=None):
    """Look for a narrow housing with two opposite, persistent side edges."""
    angle, w, h, _, _ = _shape(light)
    angle = (angle+90) % 180-90
    if w < 8 or h < 15 or abs(angle) > 30:
        return {}
    cx, cy = light.center
    half_w, half_h = round(w), round(h*.55)
    if not (half_w <= cx < gray.shape[1]-half_w and half_h <= cy < gray.shape[0]-half_h):
        return {}
    center = (half_w, half_h)
    patch = cv2.getRectSubPix(gray, (2*half_w+1, 2*half_h+1), (cx-.5, cy-.5))
    affine = cv2.getRotationMatrix2D(center, -angle, 1)
    patch = cv2.warpAffine(patch, affine, patch.shape[::-1], borderMode=cv2.BORDER_REPLICATE)
    cut = max(1, round(h*.19))
    dx = cv2.Sobel(patch[cut:-cut], cv2.CV_32F, 1, 0, ksize=3, scale=.125)
    if excluded is not None and excluded.any():
        ignored = np.zeros(patch.shape, dtype=np.uint8)
        left, top = round(half_w-light.box[2]/2), round(half_h-light.box[3]/2)
        dst_x, dst_y = max(left, 0), max(top, 0)
        src_x, src_y = max(-left, 0), max(-top, 0)
        area = ignored[dst_y:top+light.box[3], dst_x:left+light.box[2]]
        area[:] = excluded[src_y:src_y+area.shape[0], src_x:src_x+area.shape[1]]
        ignored = cv2.warpAffine(ignored, affine, patch.shape[::-1], flags=cv2.INTER_NEAREST)
        dx[ignored[cut:-cut] != 0] = 0
    floor = max(cfg.profile_min_edge, float(np.percentile(np.abs(dx[:, :max(2, half_w//2)]), 70)),
                float(np.percentile(np.abs(dx[:, -max(2, half_w//2):]), 70)))
    min_ratio, max_ratio = (.78, 1.24) if full_width else (.25, cfg.rotation_warn_ratio)
    span = .68 if full_width else .47
    coverage_floor = max(cfg.profile_min_coverage, .62) if full_width else cfg.profile_min_coverage
    best = {}
    for left in range(round(half_w-span*w), round(half_w-.12*w)+1):
        for right in range(round(half_w+.12*w), round(half_w+span*w)+1):
            ratio = (right-left)/w
            if not min_ratio <= ratio <= max_ratio or abs(left+right-2*half_w) > .25*w+1:
                continue
            a, b = dx[:, left], dx[:, right]
            coverage = max(np.mean((a > floor) & (b < -floor)), np.mean((a < -floor) & (b > floor)))
            if coverage > max(coverage_floor, best.get("profile_edge_coverage", 0.)):
                best = {"width_ratio": ratio, "profile_edge_coverage": float(coverage)}
    return best


def _appearance(ref_image, cur_image, ref, cur, *, unknown=1.):
    def normalized(image, light):
        original = crop(image, light.box)
        patch = cv2.resize(original, (24, 36), interpolation=cv2.INTER_LINEAR)
        gray = cv2.cvtColor(patch, cv2.COLOR_BGR2GRAY) if patch.ndim == 3 else patch
        mask = cv2.resize(light.mask, (24, 36), interpolation=cv2.INTER_NEAREST) != 0
        lit = cv2.resize(_lamp_pixels(original).astype(np.uint8), (24, 36), interpolation=cv2.INTER_NEAREST)
        mask &= lit == 0
        values = gray[mask]
        if not values.size:
            return np.zeros_like(gray, dtype=np.float32), mask, 0.
        contrast = float(np.std(values))
        normalized = (gray.astype(np.float32) - float(np.median(values))) / max(contrast, 18)
        return np.clip(normalized, -2, 2), mask, contrast

    a, mask_a, contrast_a = normalized(ref_image, ref)
    b, mask_b, contrast_b = normalized(cur_image, cur)
    common = mask_a & mask_b
    if common.sum() < .30 * min(mask_a.sum(), mask_b.sum()) or not common.any() or min(contrast_a, contrast_b) < 8:
        return unknown, 0., 0.
    error = np.abs(a-b)
    interior = cv2.erode(common.astype(np.uint8), np.ones((3, 3), np.uint8)) != 0
    if interior.any():
        edge_error = sum(np.abs(cv2.Sobel(a, cv2.CV_32F, dx, dy, ksize=3, scale=.125)
                                - cv2.Sobel(b, cv2.CV_32F, dx, dy, ksize=3, scale=.125))
                         for dx, dy in ((1, 0), (0, 1)))
        error[interior] = .82*error[interior] + .18*edge_error[interior]
    left, right = common.copy(), common.copy()
    left[:, 12:] = False
    right[:, :12] = False
    side_left = float(error[left].mean()) if left.any() else 0.
    side_right = float(error[right].mean()) if right.any() else 0.
    return max(0., 1 - float(error[common].mean()) / 1.7), min(side_left, side_right), max(side_left, side_right)


def door_panel_evidence(light, current, ref_gray, cur_gray, visible):
    """Find a tall, compact change next to the housing, outside both masks."""
    x, y, w, h = light.box
    if w < 8 or h < 15:
        return {}

    margin = max(2, round(h * .12))
    left, top = max(0, x-w), max(0, y-margin)
    right = min(ref_gray.shape[1], x+2*w)
    bottom = min(ref_gray.shape[0], y+h+margin)
    window = np.s_[top:bottom, left:right]
    ref_mask = np.zeros(ref_gray[window].shape, np.uint8)
    ref_mask[y-top:y-top+h, x-left:x-left+w] = light.mask != 0
    cx, cy, cw, ch = current.box
    cur_mask = np.zeros_like(ref_mask)
    x1, y1 = max(cx, left), max(cy, top)
    x2, y2 = min(cx+cw, right), min(cy+ch, bottom)
    cur_mask[y1-top:y2-top, x1-left:x2-left] = current.mask[y1-cy:y2-cy, x1-cx:x2-cx] != 0

    gap = max(2, round(w * .15))
    adjacent = cv2.dilate(ref_mask, np.ones((1, 2*gap+1), np.uint8)) != 0
    outside = (ref_mask == 0) & (cur_mask == 0) & (visible[window] != 0)
    changed = (cv2.absdiff(ref_gray[window], cur_gray[window]) >= 28) & outside
    connected = cv2.morphologyEx(changed.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    _, labels, stats, centers = cv2.connectedComponentsWithStats(connected * outside)

    best = {}
    housing_center = x-left+w/2
    for index, (_, _, width, height, _) in enumerate(stats[1:], 1):
        if not (max(3, .18*w) <= width <= 1.05*w and .50*h <= height <= 1.05*h and height > width):
            continue
        component = labels == index
        contact = np.any(component & adjacent, axis=1).sum() / h
        fill = np.count_nonzero(component & changed) / (width * height)
        if abs(centers[index, 0] - housing_center) < w/2 or contact < .32 or fill < .60:
            continue
        if contact > best.get("door_panel_contact", 0.):
            best = {"door_panel_contact": float(contact), "door_panel_fill": float(fill)}
    return best


def replacement_evidence(light, ref_gray, cur_gray, cfg):
    similarity, _, _ = _appearance(ref_gray, cur_gray, light, light)
    if similarity >= cfg.replace_warn_sim:
        return {}
    profile = profile_evidence(light, cur_gray, cfg, full_width=True)
    if profile:
        profile["appearance_sim"] = similarity
    return profile


def unchanged(light, ref_gray, cur_gray, cfg, excluded=None):
    # Test the aligned original footprint before trusting a different detector mask.
    area = light.mask != 0
    if excluded is not None:
        area &= ~excluded
    if area.sum() < max(12, light.mask.sum() * .36):
        return False
    ref = crop(ref_gray, light.box)[area].astype(np.float32)
    cur = crop(cur_gray, light.box)[area].astype(np.float32)
    if min(ref.std(), cur.std()) < 11:
        return False
    a = (ref - ref.mean()) / ref.std()
    b = (cur - cur.mean()) / cur.std()
    limit = cfg.phase_unchanged_error if excluded is not None and excluded.any() else cfg.unchanged_error
    return float(np.mean(np.abs(a-b))) <= limit


def same_housing_edges(light, ref_gray, cur_gray, excluded, cfg, threshold=None):
    area = (light.mask != 0) & ~excluded
    if area.sum() < max(30, light.mask.sum() * .45):
        return False
    x, y, w, h = light.box
    left, top = max(x-2, 0), max(y-2, 0)
    window = np.s_[top:y+h+2, left:x+w+2]
    center = np.s_[y-top:y-top+h, x-left:x-left+w]
    patches = [cv2.GaussianBlur(gray[window], (3, 3), .6) for gray in (ref_gray, cur_gray)]

    def agrees(values):
        a, b = [v[center][area].astype(np.float32) for v in values]
        return (min(a.std(), b.std()) > 7 and np.corrcoef(a, b)[0, 1]
                >= (threshold if threshold is not None else cfg.housing_edge_similarity))

    if not agrees(patches):
        return False
    edges = [cv2.magnitude(cv2.Sobel(patch, cv2.CV_32F, 1, 0), cv2.Sobel(patch, cv2.CV_32F, 0, 1))
             for patch in patches]
    return bool(agrees(edges))


def fragment(light, ref_gray, cur_gray, cfg, excluded=None):
    a = crop(ref_gray, light.box).astype(np.float32)
    b = crop(cur_gray, light.box).astype(np.float32)
    x, y, w, h = light.box
    # Estimate the exposure change from a strip around the light.
    region = (slice(max(0, y-4), y+h+4), slice(max(0, x-4), x+w+4))
    ring = np.ones(ref_gray[region].shape, dtype=bool)
    ring[min(y, 4):min(y, 4)+h, min(x, 4):min(x, 4)+w] = False
    if not ring.any():
        return False
    ar, br = ref_gray[region][ring], cur_gray[region][ring]
    ap, bp = np.percentile(ar, (15, 50, 85)), np.percentile(br, (15, 50, 85))
    gain = np.clip((ap[2]-ap[0]) / max(bp[2]-bp[0], 5), .7, 1.4) if np.ptp(bp) > 10 else 1.
    b = (b-bp[1]) * gain + ap[1]
    axis = 0 if h >= w else 1
    mask = light.mask if excluded is None else light.mask & ~excluded
    sections = [np.array_split(layer, 4, axis=axis) for layer in (a, b, mask)]
    kept, lost = [], []
    for ref, cur, mask in zip(*sections):
        area = mask != 0
        if area.sum() < 12:
            kept.append(False)
            lost.append(False)
            continue
        ref, cur = ref[area], cur[area]
        error = float(np.median(np.abs(ref-cur)))
        correlation = float(np.corrcoef(ref, cur)[0, 1]) if min(ref.std(), cur.std()) >= 9 else 0.
        kept.append(correlation >= .74 and error <= cfg.fragment_keep_error)
        lost.append(error >= cfg.fragment_loss_error and correlation < .55)
    return bool((kept[0] and lost[2] and lost[3]) or (kept[3] and lost[0] and lost[1]))


def template_change(light, ref_gray, cur_gray, cfg, excluded=None):
    x, y, w, h = light.box
    slack = min(5, max(2, round(min(w, h)*.12)))
    radius = int(np.ceil(np.hypot(w, h) / 2)) + slack + 3
    size = 2 * radius
    original = crop(ref_gray, light.box)
    housing = light.mask if excluded is None else light.mask & ~excluded
    if housing.sum() < 48 or original[housing != 0].std() < 12:
        return None, 0.
    center = (w/2, h/2)
    cx, cy = round(x+w/2), round(y+h/2)
    if cx < radius or cy < radius or cx+radius > cur_gray.shape[1] or cy+radius > cur_gray.shape[0]:
        return None, 0.
    observed = cur_gray[cy-radius:cy+radius, cx-radius:cx+radius]
    if excluded is not None and excluded.any():
        bright = np.zeros(observed.shape, dtype=np.uint8)
        top, left = y-cy+radius, x-cx+radius
        bright[top:top+h, left:left+w] = excluded
        observed = cv2.inpaint(observed, bright, 2, cv2.INPAINT_TELEA)

    def score(pixels, mask, matrix):
        matrix[:, 2] += (radius-w/2, radius-h/2)
        patch = cv2.warpAffine(pixels, matrix, (size, size), borderMode=cv2.BORDER_REPLICATE)
        mask = cv2.warpAffine(mask, matrix, (size, size), flags=cv2.INTER_NEAREST) != 0
        n = int(mask.sum())
        if n < 48:
            return 0.
        left, top, width, height = cv2.boundingRect(mask.astype(np.uint8))
        window = np.s_[top:top+height, left:left+width]
        a = patch[window].astype(np.float32)
        weight = mask[window].astype(np.float32)
        a = (a - float((a*weight).sum())/n) * weight
        energy = float(np.sum(a*a))
        if energy < 100*n:
            return 0.
        b = observed[top-slack:top+height+slack, left-slack:left+width+slack].astype(np.float32)
        sums = cv2.matchTemplate(b, weight, cv2.TM_CCORR)
        sums_squared = cv2.matchTemplate(b*b, weight, cv2.TM_CCORR)
        variance = sums_squared - sums*sums/n
        numerator = cv2.matchTemplate(b, a, cv2.TM_CCORR)
        return float(np.max(numerator / np.sqrt(energy * np.maximum(variance, 100*n))))

    baseline = score(original, housing, cv2.getRotationMatrix2D(center, 0., 1.))
    best, defect = max(baseline + cfg.template_improvement, cfg.template_similarity), None
    for angle in range(15, 46, 3):
        for sign in (-1, 1):
            candidate = score(original, housing, cv2.getRotationMatrix2D(center, angle*sign, 1.))
            if candidate > best:
                best, defect = candidate, "tilt"
    for direction in (cv2.ROTATE_90_CLOCKWISE, cv2.ROTATE_90_COUNTERCLOCKWISE):
        turn = cv2.rotate(original, direction)
        turn_mask = cv2.rotate(housing, direction)
        matrix = np.float32([[1, 0, round((w-h)/2)], [0, 1, round((h-w)/2)]])
        candidate = score(turn, turn_mask, matrix)
        if candidate > best:
            best, defect = candidate, "rotation"
    for pixels, mask in ((original, housing), (cv2.flip(original, 1), cv2.flip(housing, 1))):
        widths = {round(w*ratio) for ratio in (.35, .40, .45, .50, .55, .60, .65)}
        for width in sorted(widths - {0}):
            profile = cv2.resize(pixels, (width, h), interpolation=cv2.INTER_AREA)
            profile_mask = cv2.resize(mask, (width, h), interpolation=cv2.INTER_NEAREST)
            matrix = np.float32([[1., 0., round((w-width)/2)], [0., 1., 0.]])
            candidate = score(profile, profile_mask, matrix)
            if candidate > best:
                best, defect = candidate, "rotation"
    return defect, min(1., best) if defect else 0.


def assess(ref, cur, ref_image, cur_image, mount, cfg, *, parallax=False):
    a_angle, aw, ah, a_long, aa = _shape(ref)
    b_angle, bw, bh, b_long, ba = _shape(cur)
    angle = abs((b_angle - a_angle + 90) % 180 - 90)
    shift = float(np.linalg.norm(np.subtract(ref.center, cur.center)))
    area, width, height = ba / aa, bw / aw, bh / ah
    profile = min(width, 1 / width)
    sim, quiet_side, changed_side = _appearance(ref_image, cur_image, ref, cur)
    overlap = iou(ref, cur)
    metrics = dict(angle_delta_deg=angle, width_ratio=width, height_ratio=height,
                   aspect_ratio=(bw / bh) / (aw / ah), area_ratio=area, shift_px=shift,
                   iou=overlap, appearance_sim=sim, side_change=changed_side-quiet_side)
    if parallax:
        shift = 0.
    centered = shift < max(cfg.shift_min_px * 1.5, max(aw, ah) * cfg.shift_alert_ratio)
    similar_axis = angle <= cfg.rotation_axis_deg
    strongly_narrower = width <= cfg.rotation_alert_ratio and b_long >= 1.4 and abs(b_angle % 180 - 90) > 60
    side_profile = (centered and .74 < height < 1.30 and profile < cfg.rotation_warn_ratio
                    and (similar_axis or strongly_narrower) and (width < 1. or area > 1.28))
    quarter_turn = centered and angle >= 60 and min(a_long, b_long) >= 1.4 and area >= cfg.broken_warn_area
    angular = min(a_long, b_long) >= 1.35
    near_footprint = centered and .72 < area < 1.4 and overlap > .52
    reliable_class_change = (min(ref.confidence, cur.confidence) >= .40
                             or (centered and overlap >= .50 and sim <= .64 and cur.confidence >= .22))
    if ref.kind != cur.kind and reliable_class_change:
        status, defect, reason = "ALERT", "replaced", "Изменился тип светофора"
    elif quarter_turn or side_profile:
        status = "ALERT" if quarter_turn or profile <= cfg.rotation_alert_ratio else "WARNING"
        defect, reason = "rotation", "Изменилась форма корпуса при сохранении его положения"
    elif area < cfg.broken_warn_area:
        status = "ALERT" if area <= cfg.broken_alert_area else "WARNING"
        defect, reason = "broken", "Видимая часть корпуса уменьшилась"
    elif (angular and angle >= cfg.tilt_warn_deg) or shift >= max(cfg.shift_min_px, cfg.shift_warn_ratio * max(aw, ah)):
        strong = ((angular and angle >= cfg.tilt_alert_deg)
                  or shift >= max(cfg.shift_min_px + 1, cfg.shift_alert_ratio * max(aw, ah)))
        status = "ALERT" if strong else "WARNING"
        defect, reason = "tilt", "Корпус наклонён или смещён относительно фона"
    elif near_footprint and changed_side - quiet_side >= cfg.door_side_delta and quiet_side < cfg.door_side_min:
        status, defect, reason = "WARNING", "door_open", "Изменилась одна сторона корпуса, возможна открытая дверца"
    elif near_footprint and sim < cfg.replace_warn_sim:
        status = "ALERT" if sim < cfg.replace_alert_sim else "WARNING"
        defect, reason = "replaced", "Корпус заметно изменился при прежних размерах"
    elif ref.kind != cur.kind:
        status, defect, reason = "WARNING", "replaced", "Возможна смена типа светофора"
    else:
        status, defect, reason = "OK", None, "Изменений не обнаружено"
    if mount == "hanging" and defect in {"tilt", "rotation"}:
        status, reason = "WARNING", "Подвесной светофор может качаться на ветру"
    return status, defect, reason, metrics


def missing(light, gray, visible, vehicles, cfg):
    x, y, w, h = light.box
    box = np.float32([[x, y], [x+w, y], [x+w, y+h], [x, y+h]])
    if float(crop(visible, light.box).mean()) < .8:
        return "NOT_FOUND", None, "Область светофора за пределами текущего кадра"
    for vehicle in vehicles:
        intersection, _ = cv2.intersectConvexConvex(box, vehicle)
        if intersection >= cfg.occlusion_fraction * w * h:
            return "NOT_FOUND", None, "Светофор перекрыт транспортом или другим движущимся объектом"
    patch = gray[max(y-h, 0):y+2*h, max(x-w, 0):x+2*w]
    if patch.mean() < cfg.dark_mean:
        return "NOT_FOUND", None, "Область светофора слишком тёмная"
    if patch.std() < cfg.low_contrast:
        return "NOT_FOUND", None, "Недостаточный контраст в области светофора"
    return "ALERT", "removed", "Светофор отсутствует в видимой области"


def foreground_occludes(ref_bgr, cur_bgr, box, visible):
    """Look for a connected change covering the light and spilling into its surroundings."""
    x, y, w, h = box
    gap = max(4, round(min(w, h) * .08))
    pad = max(gap + 2, round(min(w, h) * .45))
    left, top = max(x - pad, 0), max(y - pad, 0)
    window = np.s_[top:y+h+pad, left:x+w+pad]
    x, y = x - left, y - top
    footprint = np.s_[y:y+h, x:x+w]

    difference = cv2.absdiff(ref_bgr[window], cur_bgr[window]).max(axis=2)
    valid = visible[window] != 0
    changed = (difference >= 28) & valid
    # Ignore the few pixels next to the box that can change with alignment or removal.
    outside = np.ones(changed.shape, dtype=bool)
    outside[max(y-gap, 0):y+h+gap, max(x-gap, 0):x+w+gap] = False
    connected = cv2.morphologyEx(changed.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    count, labels = cv2.connectedComponents(connected * valid)
    inside_pixels = np.bincount(labels[footprint][changed[footprint]], minlength=count)
    outside_pixels = np.bincount(labels[changed & outside], minlength=count)
    area = w * h
    candidates = np.flatnonzero((inside_pixels >= .65 * area) & (outside_pixels >= .08 * area))
    if not candidates.size:
        return False

    # A newly introduced edge on the change boundary distinguishes a foreground object
    # from a smoothly revealed or inpainted background.
    edge_kernel = np.ones((3, 3), np.uint8)
    old_edges, new_edges = [
        cv2.morphologyEx(frame[window], cv2.MORPH_GRADIENT, edge_kernel).max(axis=2).astype(np.int16)
        for frame in (ref_bgr, cur_bgr)
    ]
    novel_edges = (new_edges - old_edges >= 24) & outside & valid
    boundary_kernel = np.ones((5, 5), np.uint8)
    shortest_side = min(w, h)
    for label in candidates:
        boundary = cv2.morphologyEx((labels == label).astype(np.uint8),
                                    cv2.MORPH_GRADIENT, boundary_kernel)
        lines = cv2.HoughLinesP(boundary * novel_edges, 1, np.pi / 180,
                                threshold=max(6, round(.26 * shortest_side)),
                                minLineLength=max(8, round(.50 * shortest_side)), maxLineGap=3)
        if lines is not None:
            return True
    return False


def vegetation_cover(ref_bgr, cur_bgr, box, min_texture=400., *, support=None):
    """Increase in leafy green coverage inside the reference housing footprint."""
    def green(patch):
        h, s, v = cv2.split(cv2.cvtColor(patch, cv2.COLOR_BGR2HSV))
        return (h >= 25) & (h <= 90) & (s >= 40) & (v >= 30)

    before, after = crop(ref_bgr, box), crop(cur_bgr, box)
    if support is None:
        support = np.ones(after.shape[:2], dtype=bool)
    else:
        support = support != 0
    if not support.any():
        return 0.
    before_green, after_green = green(before), green(after)
    # A thin mask can make a small patch of green look like full coverage.
    cover = min(after_green.mean() - before_green.mean(),
                after_green[support].mean() - before_green[support].mean())
    if cover <= 0:
        return 0.
    new_green = after_green & ~before_green & support
    gray = cv2.cvtColor(after, cv2.COLOR_BGR2GRAY)
    laplacian = cv2.Laplacian(gray, cv2.CV_32F)
    texture = min(laplacian.var(), laplacian[new_green].var())
    return float(cover) if texture >= min_texture else 0.


def adjacent_housing_shifted(light, ref, cur, matches):
    """A nearby face on the same apparent mount shifted toward the missing face."""
    x, y, w, h = light.box
    center_x = light.center[0]
    for i, j in matches.items():
        neighbor = ref[i]
        nx, ny, nw, nh = neighbor.box
        vertical_overlap = min(y+h, ny+nh) - max(y, ny)
        horizontal_gap = max(nx-x-w, x-nx-nw)
        if vertical_overlap < .40 * min(h, nh) or horizontal_gap > w:
            continue
        before = abs(neighbor.center[0] - center_x)
        after = abs(cur[j].center[0] - center_x)
        if before - after >= .15 * w:
            return True
    return False


def new_lights(current, matched, ref, vehicles, cfg, ref_gray=None, cur_gray=None):
    """Current-frame lights without a reference match, minus detector noise and moving objects."""
    found = []
    for j, light in enumerate(current):
        x, y, w, h = light.box
        if j in matched or light.confidence < cfg.added_confidence or min(w, h) < cfg.added_min_px:
            continue
        if any(min(x+w, u+p) > max(x, u) and min(y+h, v+q) > max(y, v)
               and (min(x+w, u+p)-max(x, u)) * (min(y+h, v+q)-max(y, v)) > .25 * min(w*h, p*q)
               for u, v, p, q in (r.box for r in ref)):
            continue
        quad = np.float32([[x, y], [x+w, y], [x+w, y+h], [x, y+h]])
        if any(cv2.intersectConvexConvex(quad, vehicle)[0] >= cfg.occlusion_fraction * w * h for vehicle in vehicles):
            continue
        if ref_gray is not None and same_housing_edges(light, ref_gray, cur_gray, np.zeros(light.mask.shape, bool),
                                                       cfg, cfg.added_ref_similarity):
            continue  # the same structure is already on the reference, the detector just missed it there
        found.append(light)
    return sorted(found, key=lambda light: (light.box[1], light.box[0]))


def housing_similarity(ref_bgr, cur_bgr, box, max_shift=None):
    """Structure match of the housing region between aligned frames, blind to lamp phase, colour and exposure.

    Lit pixels (lamps, figures, digits) are masked out in both frames, gradients are compared by orientation
    (doubled angle, so a day/night polarity flip does not matter) after normalising their magnitude, and a small
    shift search absorbs the registration residual. Returns (score in 0..1, (dx, dy) of the best shift).
    """
    x, y, w, h = box
    size = max(w, h)
    pad = max(3, round(.15 * size))
    shift = max(2, round(.12 * size)) if max_shift is None else max_shift
    margin = pad + shift
    top, left = max(y - margin, 0), max(x - margin, 0)
    bottom, right = min(y + h + margin, ref_bgr.shape[0]), min(x + w + margin, ref_bgr.shape[1])
    a, b = ref_bgr[top:bottom, left:right], cur_bgr[top:bottom, left:right]
    if min(a.shape[:2]) < 8 or min(b.shape[:2]) < 8:
        return 0., (0, 0)
    lit = _lamp_pixels(a) | _lamp_pixels(b)
    lit = cv2.dilate(lit.astype(np.uint8), np.ones((3, 3), np.uint8)) != 0
    fields = []
    for patch in (a, b):
        gray = cv2.GaussianBlur(cv2.cvtColor(patch, cv2.COLOR_BGR2GRAY).astype(np.float32), (3, 3), .8)
        gx, gy = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3), cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
        magnitude = np.hypot(gx, gy)
        scale = max(float(np.percentile(magnitude[~lit], 90)) if (~lit).any() else 0., 1.)
        z = (gx + 1j * gy) ** 2 / np.maximum(magnitude, 1e-3) / scale  # doubled angle, magnitude kept
        z[lit] = 0
        fields.append(np.clip(z.real, -2, 2) + 1j * np.clip(z.imag, -2, 2))
    za, zb = fields
    oy, ox = y - top, x - left
    core = (slice(max(oy - pad, 0), oy + h + pad), slice(max(ox - pad, 0), ox + w + pad))
    template = za[core]
    best, where = 0., (0, 0)
    for dy in range(-shift, shift + 1):
        for dx in range(-shift, shift + 1):
            ys, xs = core[0].start + dy, core[1].start + dx
            ye, xe = ys + template.shape[0], xs + template.shape[1]
            if ys < 0 or xs < 0 or ye > zb.shape[0] or xe > zb.shape[1]:
                continue
            other = zb[ys:ye, xs:xe]
            denominator = np.sqrt(np.sum(np.abs(template) ** 2) * np.sum(np.abs(other) ** 2))
            if denominator < 1e-3:
                continue
            score = float(np.real(np.sum(template * np.conj(other))) / denominator)
            if score > best:
                best, where = score, (dx, dy)
    return max(best, 0.), where


GEOMETRIC = {"tilt", "rotation", "replaced", "broken", "door_open"}


def calm_down(status, defect, reason, *, exposure, phase_changed, confidence, similarity, cfg,
              residual=0., blurred=False):
    """Keep weak geometry evidence from raising a warning.

    The detector mask follows the lit lamp segments, so size, axis and appearance of a light move with the signal
    phase and the exposure. A warning is therefore trusted only when the pair has no phase or exposure change, the
    detection is reliable and the housing structure (housing_similarity) really disagrees. Alert rules are not
    touched, except for a weakly detected light whose housing is still visible at the old place.
    """
    if status == "ALERT" and defect == "removed" and residual >= cfg.residual_max:
        # Edges are still at the old place: a housing the detector missed, a cabinet or a blurred light.
        return "NOT_FOUND", None, ("Изображение искажено (капли/размытие)" if blurred
                                   else "На прежнем месте виден объект, светофор не найден детектором")
    if (status == "ALERT" and defect == "removed" and confidence < cfg.reliable_confidence
            and similarity >= cfg.housing_visible):
        return "WARNING", defect, "Корпус виден на прежнем месте, уверенность детектора низкая"
    if status != "WARNING":
        return status, defect, reason
    unreliable = exposure or phase_changed or confidence < cfg.reliable_confidence
    if defect in GEOMETRIC and (unreliable or similarity >= cfg.same_structure):
        return "OK", None, "Изменение корпуса не подтверждено: фаза сигнала, освещение или слабая детекция"
    if defect == "removed":
        if similarity >= cfg.same_structure:
            return "OK", None, "Корпус совпадает по структуре"
        if unreliable:
            return "NOT_FOUND", None, "Светофор не найден: освещение или фаза сигнала изменились"
    return status, defect, reason




def local_sharpness(ref_gray, cur_gray, box):
    """Laplacian-variance ratio (current / reference) around a light; small values mean blur or rain on the lens."""
    x, y, w, h = box
    pad = max(w, h)
    window = (slice(max(y - pad, 0), y + h + pad), slice(max(x - pad, 0), x + w + pad))
    a, b = (float(cv2.Laplacian(gray[window], cv2.CV_32F).var()) for gray in (ref_gray, cur_gray))
    return b / max(a, 1e-3)


def residual_structure(ref_gray, cur_gray, box):
    """How much of the light's edge structure is still at its place: (box vs ring gradient energy) cur / ref.

    A light that was taken away leaves a smooth patch (small value); a housing, cabinet or blurred light that is
    still there keeps its edges (about 1 or more).
    """
    x, y, w, h = box
    pad = max(w, h)

    def energy(gray):
        blurred = cv2.GaussianBlur(gray.astype(np.float32), (3, 3), .8)
        magnitude = np.hypot(cv2.Sobel(blurred, cv2.CV_32F, 1, 0), cv2.Sobel(blurred, cv2.CV_32F, 0, 1))
        inner = magnitude[y:y + h, x:x + w]
        window = magnitude[max(y - pad, 0):y + h + pad, max(x - pad, 0):x + w + pad]
        ring = (window.sum() - inner.sum()) / max(window.size - inner.size, 1)
        return float(inner.mean()) / max(float(ring), 1e-3)

    return energy(cur_gray) / max(energy(ref_gray), 1e-3)
