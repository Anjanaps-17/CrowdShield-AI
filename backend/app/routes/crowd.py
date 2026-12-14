from flask import Blueprint, jsonify

from app.services.latest_result import get_latest_result

crowd_bp = Blueprint("crowd", __name__)


@crowd_bp.route("/crowd-density", methods=["GET"])
def get_crowd_density():
    result = get_latest_result()

    if result is None:
        return jsonify({
            "status": "no_data",
            "message": "Upload and process a video to get crowd data"
        }), 200

    return jsonify({
        "status": "success",
        "video": result["video"],
        "crowd_count": result["crowd_count"],
        "density": result["density"],
        "density_value": result.get("density_value"),
        "peak_crowd_count": result.get("peak_crowd_count"),
        "area_m2": result.get("area_m2"),
        "zone_type": result.get("zone_type"),
    }), 200