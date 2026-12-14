from flask import Blueprint, jsonify

from app.services.latest_result import get_latest_result

risk_bp = Blueprint("risk", __name__)


@risk_bp.route("/risk-level", methods=["GET"])
def get_risk():
    result = get_latest_result()

    if result is None:
        return jsonify({
            "status": "no_data",
            "message": "Upload and process a video to get risk data"
        }), 200

    return jsonify({
        "status": "success",
        "video": result["video"],
        "risk_level": result["risk_level"],
        "model_risk_level": result["model_risk_level"],
        "model_type": result["model_type"],
        "density_value": result["density_value"],
        "density_change": result["density_change"],
        "area_m2": result["area_m2"],
        "zone_type": result["zone_type"],
    }), 200