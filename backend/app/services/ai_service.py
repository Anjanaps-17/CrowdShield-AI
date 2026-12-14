import os
import cv2
import time

from app.services.latest_result import save_latest_result
from detector_api import CrowdDetector
from risk_model_service import predict_crowd_risk


# Resolve paths relative to the backend folder.
BASE_DIR = os.path.dirname(
    os.path.dirname(
        os.path.dirname(os.path.abspath(__file__))
    )
)

MODEL_PATH = os.path.join(BASE_DIR, "models", "best.pt")
UPLOAD_FOLDER = os.path.join(BASE_DIR, "uploads")

# Camera configuration.
CROWD_AREA_M2 = float(os.getenv("CROWD_AREA_M2", "120.0"))
CROWD_ZONE_TYPE = os.getenv("CROWD_ZONE_TYPE", "open_area")

# Run YOLO once every 3 frames.
DETECTION_INTERVAL = 3

# Load YOLO only once.
detector = None


def get_detector():
    global detector

    if detector is None:
        detector = CrowdDetector(model_path=MODEL_PATH)

    return detector


def draw_boxes(frame, bounding_boxes):
    """Draw the latest available detection boxes."""

    for box in bounding_boxes:
        x1, y1, x2, y2 = box

        cv2.rectangle(
            frame,
            (x1, y1),
            (x2, y2),
            (0, 255, 0),
            2
        )

    return frame


def draw_overlay(frame, frame_number, person_count, risk_level):
    """Draw frame information directly onto the video."""

    risk_colors = {
        "Low": (0, 200, 0),
        "Medium": (0, 200, 255),
        "High": (0, 0, 255),
    }

    risk_color = risk_colors.get(
        risk_level,
        (255, 255, 255)
    )

    cv2.rectangle(
        frame,
        (10, 10),
        (390, 125),
        (25, 25, 25),
        -1
    )

    cv2.putText(
        frame,
        f"FRAME: {frame_number}",
        (25, 40),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.7,
        (255, 255, 255),
        2
    )

    cv2.putText(
        frame,
        f"PEOPLE DETECTED: {person_count}",
        (25, 75),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.7,
        (255, 255, 255),
        2
    )

    cv2.putText(
        frame,
        f"RISK: {risk_level.upper()}",
        (25, 110),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.7,
        risk_color,
        2
    )

    return frame


def process_video(video_path):

    start_time = time.perf_counter()

    if not os.path.exists(video_path):
        return {
            "status": "error",
            "message": "Video file not found",
        }

    os.makedirs(UPLOAD_FOLDER, exist_ok=True)

    video_name = os.path.splitext(
        os.path.basename(video_path)
    )[0]

    annotated_video_path = os.path.join(
        UPLOAD_FOLDER,
        f"{video_name}_annotated.avi"
    )

    ai_detector = get_detector()

    cap = cv2.VideoCapture(video_path)

    if not cap.isOpened():
        return {
            "status": "error",
            "message": "Unable to open video",
        }

    fps = cap.get(cv2.CAP_PROP_FPS)

    if fps <= 0:
        fps = 25.0

    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

    if width <= 0 or height <= 0:
        cap.release()

        return {
            "status": "error",
            "message": "Invalid video dimensions",
        }

    fourcc = cv2.VideoWriter_fourcc(*"XVID")

    writer = cv2.VideoWriter(
        annotated_video_path,
        fourcc,
        fps,
        (width, height)
    )

    if not writer.isOpened():
        cap.release()

        return {
            "status": "error",
            "message": "Unable to create annotated video",
        }

    frame_count = 0
    sample_counts = []
    latest_result = None

    latest_boxes = []
    latest_person_count = 0
    latest_risk = "Low"

    previous_density = None

    try:

        while True:

            success, frame = cap.read()

            if not success:
                break

            # Run YOLO on selected frames only.
            if frame_count % DETECTION_INTERVAL == 0:

                frame_result = ai_detector.process_frame(frame)

                latest_result = frame_result

                latest_person_count = int(
                    frame_result["person_count"]
                )

                latest_boxes = frame_result["bounding_boxes"]

                sample_counts.append(latest_person_count)

                # Calculate density.
                current_density = (
                    latest_person_count / CROWD_AREA_M2
                )

                if previous_density is None:
                    density_change = 0.0
                else:
                    density_change = (
                        current_density - previous_density
                    )

                previous_density = current_density

                # Predict risk for the current detection frame.
                risk_result = predict_crowd_risk({
                    "people_count": latest_person_count,
                    "area_m2": CROWD_AREA_M2,
                    "density_change": density_change,
                    "zone_type": CROWD_ZONE_TYPE,
                })

                latest_risk = risk_result["risk_level"]

            # Draw the latest detections on the current frame.
            annotated_frame = draw_boxes(
                frame.copy(),
                latest_boxes
            )

            # Add frame number, count and risk information.
            annotated_frame = draw_overlay(
                annotated_frame,
                frame_count + 1,
                latest_person_count,
                latest_risk
            )

            # Write every frame to preserve video playback duration.
            writer.write(annotated_frame)

            frame_count += 1

    finally:
        cap.release()
        writer.release()

    if not sample_counts or latest_result is None:

        if os.path.exists(annotated_video_path):
            os.remove(annotated_video_path)

        return {
            "status": "error",
            "message": "No video frames could be processed",
        }

    # Calculate statistics using actual YOLO detection frames.
    average_count = (
        sum(sample_counts) / len(sample_counts)
    )

    crowd_count = round(average_count)

    peak_count = max(sample_counts)

    # Predict overall video risk.
    overall_risk = predict_crowd_risk({
        "people_count": crowd_count,
        "area_m2": CROWD_AREA_M2,
        "density_change": 0.0,
        "zone_type": CROWD_ZONE_TYPE,
    })

    model_risk_level = overall_risk["risk_level"]

    # Preserve the existing categorical density field.
    if crowd_count < 100:
        density = "Low"
    elif crowd_count < 250:
        density = "Medium"
    else:
        density = "High"

    processing_time = round(
        time.perf_counter() - start_time,
        2
    )

    result = {
        "status": "success",
        "video": os.path.basename(video_path),
        "frames_processed": frame_count,
        "frames_sampled": len(sample_counts),
        "detection_interval": DETECTION_INTERVAL,
        "processing_time_seconds": processing_time,
        "crowd_count": crowd_count,
        "average_crowd_count": round(average_count, 2),
        "peak_crowd_count": peak_count,
        "density": density,
        "risk_level": f"{model_risk_level.upper()} RISK",
        "model_risk_level": model_risk_level,
        "density_value": overall_risk["density"],
        "density_change": overall_risk["density_change"],
        "area_m2": overall_risk["area_m2"],
        "zone_type": overall_risk["zone_type"],
        "model_type": overall_risk["model_type"],
        "bounding_boxes": latest_result["bounding_boxes"],
        "annotated_video_path": annotated_video_path,
        "message": "Video processing completed",
    }

    save_latest_result(result)

    print("\n--- CrowdShield Video Analysis ---")
    print(f"Video: {result['video']}")
    print(f"Total frames: {frame_count}")
    print(f"Frames sampled: {len(sample_counts)}")
    print(f"Detection interval: {DETECTION_INTERVAL}")
    print(f"Average crowd count: {average_count:.2f}")
    print(f"Peak crowd count: {peak_count}")
    print(f"Overall risk: {model_risk_level}")
    print(f"Processing time: {processing_time} seconds")
    print(f"Annotated video: {annotated_video_path}")
    print("----------------------------------\n")

    return result