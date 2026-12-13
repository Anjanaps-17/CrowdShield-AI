"""
CrowdShield AI - Zone-Level Density Tracking (Member 2)
Week 10: localized density per zone, per-zone risk and hotspot detection.

Why: a whole-scene density can look safe while one small spot is
dangerously packed. This splits each camera frame into a grid, counts
people per cell, and classifies each cell separately. It is the base for
the crush / medical-emergency and dispatch logic planned for Weeks 11-13.

Input comes from the detection module: a list of bounding boxes
[x1, y1, x2, y2] for the current frame (YOLOv8 output).

Simplifications (state these if asked):
  - Every cell is assumed to cover an equal share of the ground area.
    Real cameras have perspective, so far cells cover more ground.
  - Each person is placed by the bottom-centre of the box (the feet),
    which sits on the ground plane better than the box centre.
  - The Random Forest was trained with areas of 20-200 m2. Cells much
    smaller than that are outside its training range, so keep
    total_area_m2 / (rows * cols) at roughly 20 m2 or more.
"""

from collections import deque
from datetime import datetime

import joblib
import os

from risk_prediction import calculate_density
from integrated_risk_classification import (
    ZONE_TYPES,
    build_dataset_v2,
    train_model_v2,
    predict_risk_v2,
)

MODEL_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "risk_model_v2.pkl")
DENSITY_CHANGE_LIMIT = 1.5      # the model was trained within this range
RISK_ORDER = {"Low": 0, "Medium": 1, "High": 2}


def _load_model():
    if os.path.exists(MODEL_PATH):
        saved = joblib.load(MODEL_PATH)
    else:
        df = build_dataset_v2(n=800)
        model, _, _, feature_cols = train_model_v2(df)
        saved = {"model": model, "feature_cols": feature_cols}
        joblib.dump(saved, MODEL_PATH)
    return saved["model"], saved["feature_cols"]


def _to_seconds(timestamp):
    """
    Accept a datetime, an ISO string, or a number (seconds).
    Returns seconds, or None when no timestamp is given.
    """
    if timestamp is None:
        return None
    if isinstance(timestamp, datetime):
        return timestamp.timestamp()
    if isinstance(timestamp, (int, float)):
        return float(timestamp)
    return datetime.fromisoformat(str(timestamp).replace("Z", "+00:00")).timestamp()


class ZoneTracker:
    """Tracks density and risk per grid cell for one camera."""

    def __init__(self, frame_width, frame_height, total_area_m2,
                 zone_type="open_area", rows=3, cols=3, history_len=10):
        if frame_width <= 0 or frame_height <= 0 or total_area_m2 <= 0:
            raise ValueError("frame size and total_area_m2 must be positive")
        if rows < 1 or cols < 1:
            raise ValueError("rows and cols must be at least 1")
        if zone_type not in ZONE_TYPES:
            raise ValueError(f"zone_type must be one of {ZONE_TYPES}")

        self.width = frame_width
        self.height = frame_height
        self.rows = rows
        self.cols = cols
        self.zone_type = zone_type
        self.cell_area = total_area_m2 / (rows * cols)

        self.model, self.feature_cols = _load_model()

        # per-cell history of (count, density) and the running High streak
        self.history = {
            (r, c): deque(maxlen=history_len)
            for r in range(rows) for c in range(cols)
        }
        self.high_streak = {(r, c): 0 for r in range(rows) for c in range(cols)}

    # ------------------------------------------------------------------
    def _cell_of(self, box):
        """Grid cell (row, col) of a box, from its bottom-centre point."""
        x1, y1, x2, y2 = box
        px = (x1 + x2) / 2.0
        py = y2
        col = min(max(int(px / self.width * self.cols), 0), self.cols - 1)
        row = min(max(int(py / self.height * self.rows), 0), self.rows - 1)
        return row, col

    def update(self, boxes, timestamp=None):
        """
        Process one frame.

        boxes: list of [x1, y1, x2, y2]
        returns a dict with every zone's count, density, density change,
        risk and High streak, plus the hotspot and the overall risk.
        """
        now = _to_seconds(timestamp)
        counts = {key: 0 for key in self.history}
        for box in boxes:
            if len(box) != 4:
                raise ValueError("each box must be [x1, y1, x2, y2]")
            counts[self._cell_of(box)] += 1

        zones = []
        for (row, col), count in counts.items():
            density = calculate_density(count, self.cell_area)

            past = self.history[(row, col)]
            previous_density = past[-1][1] if past else density
            raw_change = density - previous_density

            # density change per minute (people/m2 per minute)
            change_per_min = 0.0
            if past and now is not None and past[-1][2] is not None:
                gap_minutes = (now - past[-1][2]) / 60.0
                if gap_minutes > 0:
                    change_per_min = raw_change / gap_minutes

            change = raw_change
            change = max(-DENSITY_CHANGE_LIMIT, min(DENSITY_CHANGE_LIMIT, change))

            risk, _ = predict_risk_v2(
                self.model, self.feature_cols,
                count, self.cell_area, round(change, 2), self.zone_type,
            )

            self.high_streak[(row, col)] = (
                self.high_streak[(row, col)] + 1 if risk == "High" else 0
            )
            past.append((count, density, now))

            zones.append({
                "zone": f"R{row + 1}C{col + 1}",
                "row": row,
                "col": col,
                "count": count,
                "density": density,
                "density_change": round(change, 2),
                "density_change_per_min": round(change_per_min, 3),
                "risk": risk,
                "consecutive_high": self.high_streak[(row, col)],
            })

        # hotspot: highest risk first, then highest density
        hotspot = max(zones, key=lambda z: (RISK_ORDER[z["risk"]], z["density"]))
        overall = max((z["risk"] for z in zones), key=lambda r: RISK_ORDER[r])

        return {
            "timestamp": timestamp,
            "total_count": len(boxes),
            "overall_risk": overall,
            "hotspot_zone": hotspot["zone"] if hotspot["count"] > 0 else None,
            "zones": zones,
        }


# ----------------------------------------------------------------------
# Demo: python zone_tracker.py  (simulated detections, not real data)
# ----------------------------------------------------------------------
if __name__ == "__main__":
    import random
    random.seed(7)

    W, H = 1280, 720
    tracker = ZoneTracker(W, H, total_area_m2=200, zone_type="open_area", rows=3, cols=3)

    def fake_boxes(background, cluster):
        boxes = []
        for _ in range(background):                       # spread around the scene
            x, y = random.randint(40, W - 40), random.randint(60, H - 10)
            boxes.append([x - 15, y - 60, x + 15, y])
        for _ in range(cluster):                          # packed into the centre cell
            x, y = random.randint(450, 830), random.randint(300, 470)
            boxes.append([x - 15, y - 60, x + 15, y])
        return boxes

    print("Simulated 3x3 grid, 200 m2 scene. A crowd builds up in the centre cell.\n")
    print(f"{'Frame':<7}{'Total':<7}{'Overall':<9}{'Hotspot':<9}{'Count':<7}{'Density':<9}{'d/min':<9}{'Streak'}")
    print("-" * 66)
    # frames are 30 seconds apart; timestamps are given in seconds
    for frame, cluster in enumerate([2, 10, 30, 60, 90, 110], start=1):
        result = tracker.update(fake_boxes(background=14, cluster=cluster), timestamp=frame * 30)
        hot = next((z for z in result["zones"] if z["zone"] == result["hotspot_zone"]), None)
        print(f"{frame:<7}{result['total_count']:<7}{result['overall_risk']:<9}"
              f"{str(result['hotspot_zone']):<9}{hot['count']:<7}{hot['density']:<9}"
              f"{hot['density_change_per_min']:<9}{hot['consecutive_high']}")
