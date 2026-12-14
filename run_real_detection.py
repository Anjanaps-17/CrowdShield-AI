"""
CrowdShield AI - Real detection -> risk pipeline (Member 2)

Runs Member 1's trained YOLOv8 model on one image, then feeds the result
into the risk modules:
    boxes -> ZoneTracker (per-zone density, risk, hotspot)
    count -> predict_crowd_risk (overall density and risk)

Usage (from the project folder):
    py run_real_detection.py
    py run_real_detection.py --image images/crowd.png --area 120 --zone-type open_area

Notes:
  - The image cannot tell us the real ground area, so --area is an
    ASSUMPTION. Replace it with the measured area of the scene.
  - Member 1's model was trained at imgsz 640 on three classes (partially
    visible persons, pedestrians, riders). By default every class counts
    as a person. Use --people-classes 0 to count only class 0 (needed when
    testing with a generic COCO model, where class 0 is 'person').
  - With one image there is no history, so no trend or alert is produced.
"""

import argparse
import sys

from ultralytics import YOLO

import risk_service
from risk_service import predict_crowd_risk
from zone_tracker import ZoneTracker


def parse_args():
    p = argparse.ArgumentParser(description="Run detection and risk prediction on one image")
    p.add_argument("--image", default="images/crowd.png")
    p.add_argument("--weights", default="models/best.pt")
    p.add_argument("--area", type=float, default=100.0,
                   help="assumed real ground area of the scene in m2")
    p.add_argument("--zone-type", default="open_area",
                   choices=["open_area", "entrance_exit", "narrow_passage"])
    p.add_argument("--conf", type=float, default=0.25, help="detection confidence threshold")
    p.add_argument("--imgsz", type=int, default=640, help="inference image size")
    p.add_argument("--rows", type=int, default=3)
    p.add_argument("--cols", type=int, default=3)
    p.add_argument("--people-classes", default="all",
                   help="'all' or comma-separated class ids to count, e.g. 0")
    return p.parse_args()


def main():
    args = parse_args()

    model = YOLO(args.weights)
    classes = None
    if args.people_classes != "all":
        classes = [int(c) for c in args.people_classes.split(",")]

    results = model.predict(
        source=args.image, conf=args.conf, imgsz=args.imgsz,
        classes=classes, save=True, verbose=False,
    )
    result = results[0]
    height, width = result.orig_shape

    boxes = [[float(v) for v in b] for b in result.boxes.xyxy.tolist()]
    count = len(boxes)

    print(f"Image            : {args.image} ({width}x{height})")
    print(f"Detections       : {count} people  (conf >= {args.conf}, imgsz {args.imgsz})")
    print(f"Annotated image  : {result.save_dir}")
    print(f"Assumed area     : {args.area} m2, zone type {args.zone_type}  (ASSUMPTION)")
    print(f"Class names      : {model.names}")

    # ---- overall risk (service) -------------------------------------
    camera_id = "IMAGE-TEST"
    risk_service.CAMERA_CONFIG[camera_id] = {
        "area_m2": args.area, "zone_type": args.zone_type,
    }
    overall = predict_crowd_risk({
        "camera_id": camera_id,
        "timestamp": "2026-01-01T00:00:00",
        "crowd_count": count,
    })
    if overall["status"] != "success":
        print("Service error:", overall["message"])
        sys.exit(1)
    print("\n--- Whole scene (risk_service) ---")
    print(f"Density          : {overall['density']} people/m2")
    print(f"Risk level       : {overall['current_risk_level']}")

    # ---- per-zone risk (zone tracker) -------------------------------
    tracker = ZoneTracker(width, height, total_area_m2=args.area,
                          zone_type=args.zone_type, rows=args.rows, cols=args.cols)
    zones = tracker.update(boxes, timestamp=0)

    print("\n--- Per-zone (zone_tracker) ---")
    print(f"{'Zone':<7}{'Count':<7}{'Density':<10}{'Risk'}")
    for z in sorted(zones["zones"], key=lambda z: -z["count"]):
        if z["count"] > 0:
            print(f"{z['zone']:<7}{z['count']:<7}{z['density']:<10}{z['risk']}")
    print(f"\nHotspot zone     : {zones['hotspot_zone']}")
    print(f"Overall (zones)  : {zones['overall_risk']}")


if __name__ == "__main__":
    main()
