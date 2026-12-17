"""
CrowdShield AI - Risk Prediction Service (Member 2)
Week 9: congestion pattern analysis + short-term forecast.

Entry point for the Flask backend (Member 3):

    from risk_service import predict_crowd_risk
    result = predict_crowd_risk(input_data)

What it does:
  1. Reads a camera's current count and its recent history.
  2. Looks up that camera's area and zone type (CAMERA_CONFIG).
  3. Computes density and the recent density change.
  4. Fits a straight line (trend) to the count history and extrapolates
     it HORIZON_MINUTES ahead -> predicted_crowd_count.
  5. Classifies current and predicted risk with the trained Random Forest
     (risk_model_v2.pkl).

Notes:
  - The forecast is a simple linear trend, not a deep model.
  - The Random Forest is trained on synthetic data (see
    integrated_risk_classification.py). Replace with real data later.
  - Never raises: bad input returns {"status": "error", "message": ...}.
"""

import os
from datetime import datetime

import joblib
import numpy as np

from risk_prediction import calculate_density
from integrated_risk_classification import (
    ZONE_TYPES,
    build_dataset_v2,
    train_model_v2,
    predict_risk_v2,
)

# ----------------------------------------------------------------------
# Settings
# ----------------------------------------------------------------------
HORIZON_MINUTES = 5          # forecast distance
MAX_HISTORY_POINTS = 10      # only the most recent points are used for the trend
MODEL_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "risk_model_v2.pkl")

# The model was trained with density_change roughly in [-1.5, 1.5].
# Larger values are clipped so the model never sees inputs outside its range.
DENSITY_CHANGE_LIMIT = 1.5

# PLACEHOLDER VALUES - replace with the real area (m2) and zone type of
# each camera. The area cannot be read from the video.
CAMERA_CONFIG = {
    "CAM-01": {"area_m2": 100, "zone_type": "open_area"},
    "CAM-02": {"area_m2": 50, "zone_type": "entrance_exit"},
    "CAM-03": {"area_m2": 30, "zone_type": "narrow_passage"},
    "CAM-04": {"area_m2": 20, "zone_type": "narrow_passage"},
}
# Used when a camera_id is not in CAMERA_CONFIG. The result is flagged
# with config_source = "default" so the caller knows it is an assumption.
DEFAULT_CONFIG = {"area_m2": 50, "zone_type": "open_area"}

# Temporal smoothing: an alert fires only after this many consecutive
# readings classified High, so one noisy reading cannot trigger it.
ALERT_STREAK = 3


# ----------------------------------------------------------------------
# Model loading (once)
# ----------------------------------------------------------------------
_model = None
_feature_cols = None


def _load_model():
    """Load the saved model once. If the file is missing, train and save it."""
    global _model, _feature_cols
    if _model is not None:
        return _model, _feature_cols

    if os.path.exists(MODEL_PATH):
        saved = joblib.load(MODEL_PATH)
    else:
        df = build_dataset_v2(n=800)
        model, _, _, feature_cols = train_model_v2(df)
        saved = {"model": model, "feature_cols": feature_cols}
        joblib.dump(saved, MODEL_PATH)

    _model, _feature_cols = saved["model"], saved["feature_cols"]
    return _model, _feature_cols


# ----------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------
def _parse_time(value):
    """Parse an ISO timestamp such as '2026-10-25T14:45:00'."""
    return datetime.fromisoformat(str(value).replace("Z", "+00:00"))


def _build_series(input_data):
    """
    Return a time-ordered list of (datetime, count) that ends with the
    current reading. The current reading is added only if the history
    does not already end with it.
    """
    current_time = _parse_time(input_data["timestamp"])
    current_count = float(input_data["crowd_count"])

    points = {}
    for item in input_data.get("history") or []:
        points[_parse_time(item["timestamp"])] = float(item["crowd_count"])
    points[current_time] = current_count   # current reading wins on a tie

    series = sorted(points.items())
    return series[-MAX_HISTORY_POINTS:]


def _forecast_count(series, current_count, horizon_minutes):
    """
    Extrapolate the count with a least-squares line over the history.
    Starts from the current observed count, so a noisy fit can't jump the
    starting point. Needs at least 2 points at different times.
    """
    if len(series) < 2:
        return current_count, 0.0

    t0 = series[0][0]
    minutes = np.array([(t - t0).total_seconds() / 60.0 for t, _ in series])
    counts = np.array([c for _, c in series])
    if np.ptp(minutes) == 0:
        return current_count, 0.0

    slope = float(np.polyfit(minutes, counts, 1)[0])    # people per minute
    predicted = max(0.0, current_count + slope * horizon_minutes)
    return predicted, slope


def _clip_change(value):
    return float(max(-DENSITY_CHANGE_LIMIT, min(DENSITY_CHANGE_LIMIT, value)))


def _error(camera_id, message):
    return {"camera_id": camera_id, "status": "error", "message": message}


# Per-camera memory of the High streak. It lives in this process only:
# it resets when the server restarts, and each worker process has its own.
_camera_state = {}


def reset_camera_state(camera_id=None):
    """Clear the streak memory for one camera, or for all cameras."""
    if camera_id is None:
        _camera_state.clear()
    else:
        _camera_state.pop(camera_id, None)


def _update_streak(camera_id, when, risk):
    """
    Count consecutive High readings for a camera. A reading with the same
    or an older timestamp than the last one is a repeat, so it does not
    change the streak.
    """
    state = _camera_state.setdefault(camera_id, {"streak": 0, "last_time": None})
    last = state["last_time"]
    if last is not None and when <= last:
        return state["streak"]
    state["streak"] = state["streak"] + 1 if risk == "High" else 0
    state["last_time"] = when
    return state["streak"]


# ----------------------------------------------------------------------
# Main entry point
# ----------------------------------------------------------------------
def predict_crowd_risk(input_data):
    """
    input_data (dict):
        camera_id   : str
        timestamp   : ISO string of the current reading
        crowd_count : number of people now
        history     : optional list of {"timestamp", "crowd_count"}
        (other fields, such as density and risk_level, are ignored;
         they are recomputed here)

    returns (dict):
        camera_id, status, prediction_horizon_minutes,
        predicted_crowd_count, predicted_risk_level,
        current_risk_level, density, predicted_density,
        trend_per_minute, zone_type, area_m2, config_source
    """
    camera_id = input_data.get("camera_id") if isinstance(input_data, dict) else None

    try:
        if not isinstance(input_data, dict):
            return _error(camera_id, "input_data must be a dict")
        for field in ("camera_id", "timestamp", "crowd_count"):
            if field not in input_data:
                return _error(camera_id, f"missing field: {field}")

        current_count = float(input_data["crowd_count"])
        if current_count < 0:
            return _error(camera_id, "crowd_count must be 0 or more")

        config = CAMERA_CONFIG.get(camera_id)
        config_source = "camera_config" if config else "default"
        config = config or DEFAULT_CONFIG
        area_m2, zone_type = config["area_m2"], config["zone_type"]
        if zone_type not in ZONE_TYPES:
            return _error(camera_id, f"unknown zone_type: {zone_type}")

        series = _build_series(input_data)

        # current density and its change since the previous reading
        current_density = calculate_density(current_count, area_m2)
        if len(series) >= 2:
            prev_density = calculate_density(series[-2][1], area_m2)
        else:
            prev_density = current_density
        density_change = _clip_change(current_density - prev_density)

        # density change per minute (people/m2 per minute)
        if len(series) >= 2:
            gap_minutes = (series[-1][0] - series[-2][0]).total_seconds() / 60.0
            change_per_min = (current_density - prev_density) / gap_minutes if gap_minutes > 0 else 0.0
        else:
            change_per_min = 0.0

        # forecast
        predicted_count, slope = _forecast_count(series, current_count, HORIZON_MINUTES)
        predicted_density = calculate_density(predicted_count, area_m2)
        predicted_change = _clip_change(predicted_density - current_density)

        # classify now and at the forecast point
        model, feature_cols = _load_model()
        current_risk, _ = predict_risk_v2(
            model, feature_cols, int(round(current_count)), area_m2, density_change, zone_type
        )
        predicted_risk, _ = predict_risk_v2(
            model, feature_cols, int(round(predicted_count)), area_m2, predicted_change, zone_type
        )

        high_streak = _update_streak(camera_id, series[-1][0], current_risk)
        alert = high_streak >= ALERT_STREAK

        return {
            "camera_id": camera_id,
            "status": "success",
            "prediction_horizon_minutes": HORIZON_MINUTES,
            "predicted_crowd_count": int(round(predicted_count)),
            "predicted_risk_level": predicted_risk,
            "current_risk_level": current_risk,
            "density": current_density,
            "predicted_density": predicted_density,
            "trend_per_minute": round(slope, 2),
            "density_change_per_min": round(change_per_min, 3),
            "high_streak": high_streak,
            "alert": alert,
            "alert_message": (
                f"Sustained high crowd risk on {camera_id} "
                f"({high_streak} consecutive High readings)" if alert else None
            ),
            "zone_type": zone_type,
            "area_m2": area_m2,
            "config_source": config_source,
        }

    except (ValueError, TypeError, KeyError) as exc:
        return _error(camera_id, f"invalid input: {exc}")


# ----------------------------------------------------------------------
# Demo: python risk_service.py
# ----------------------------------------------------------------------
if __name__ == "__main__":
    import json

    example = {
        "camera_id": "CAM-04",
        "timestamp": "2026-10-25T14:45:00",
        "crowd_count": 16,
        "density": "Low",
        "risk_level": "Low",
        "history": [
            {"timestamp": "2026-10-25T14:40:00", "crowd_count": 12},
            {"timestamp": "2026-10-25T14:42:00", "crowd_count": 14},
            {"timestamp": "2026-10-25T14:45:00", "crowd_count": 16},
        ],
    }
    print(json.dumps(predict_crowd_risk(example), indent=2))
