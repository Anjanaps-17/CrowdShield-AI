from pathlib import Path

import joblib

from integrated_risk_classification import predict_risk_v2

MODEL_PATH = Path(__file__).resolve().parent / "models" / "risk_model_v2.pkl"

# Load the model once when this module is imported.
_saved_model = joblib.load(MODEL_PATH)
_model = _saved_model["model"]
_feature_cols = _saved_model["feature_cols"]

VALID_ZONE_TYPES = {
    "open_area",
    "entrance_exit",
    "narrow_passage",
}


def predict_crowd_risk(input_data: dict) -> dict:
    """Predict crowd risk for one completed video analysis."""

    people_count = int(input_data["people_count"])
    area_m2 = float(input_data.get("area_m2", 120.0))
    density_change = float(input_data.get("density_change", 0.0))
    zone_type = input_data.get("zone_type", "open_area")

    if people_count < 0:
        raise ValueError("people_count cannot be negative.")

    if area_m2 <= 0:
        raise ValueError("area_m2 must be greater than zero.")

    if zone_type not in VALID_ZONE_TYPES:
        raise ValueError(
            f"Invalid zone_type: {zone_type}. "
            f"Choose one of {sorted(VALID_ZONE_TYPES)}."
        )

    risk_level, density = predict_risk_v2(
        model=_model,
        feature_cols=_feature_cols,
        people_count=people_count,
        area_m2=area_m2,
        density_change=density_change,
        zone_type=zone_type,
    )

    return {
        "risk_level": str(risk_level),
        "people_count": people_count,
        "area_m2": area_m2,
        "density": round(float(density), 4),
        "density_change": density_change,
        "zone_type": zone_type,
        "model_type": "experimental_random_forest",
    }
