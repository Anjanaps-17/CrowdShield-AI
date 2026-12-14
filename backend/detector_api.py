import os
import cv2
from ultralytics import YOLO


class CrowdDetector:
    def __init__(self, model_path="models/best.pt", conf_thresh=0.20):
        if not os.path.exists(model_path):
            raise FileNotFoundError(
                f"Model file not found at {model_path}"
            )

        self.model = YOLO(model_path)
        self.conf_thresh = conf_thresh
        self.person_class_ids = {0, 1}

        # Debug image directory.
        self.debug_dir = os.path.join(
            os.path.dirname(os.path.abspath(__file__)),
            "debug"
        )

        os.makedirs(self.debug_dir, exist_ok=True)

        self.debug_image_path = os.path.join(
            self.debug_dir,
            "detection_debug.jpg"
        )

        print("YOLO model class labels:", self.model.names)
        print("Confidence threshold:", self.conf_thresh)
        print("Classes counted as people:", self.person_class_ids)

    def classify_risk(self, count):
        if count < 10:
            return "LOW RISK", (0, 255, 0)

        elif count < 25:
            return "MEDIUM RISK", (0, 255, 255)

        else:
            return "HIGH RISK", (0, 0, 255)

    def process_frame(self, frame):

        # Run YOLO detection.
        results = self.model.predict(
            frame,
            conf=self.conf_thresh,
            imgsz=960,
            verbose=False
        )[0]

        boxes = results.boxes

        class_counts = {}
        person_count = 0
        bounding_boxes = []

        # Process detected objects.
        for box in boxes:

            class_id = int(box.cls.item())
            class_name = self.model.names[class_id]

            class_counts[class_name] = (
                class_counts.get(class_name, 0) + 1
            )

            # Count only person-related classes.
            if class_id in self.person_class_ids:
                person_count += 1

            x1, y1, x2, y2 = map(int, box.xyxy[0])

            bounding_boxes.append(
                [x1, y1, x2, y2]
            )

        # Classify basic detector risk.
        risk_level, _ = self.classify_risk(person_count)

        # Draw YOLO bounding boxes.
        annotated_image = results.plot()

        return {
            "person_count": person_count,
            "risk_level": risk_level,
            "bounding_boxes": bounding_boxes,
            "annotated_frame": annotated_image,
            "class_counts": class_counts,
        }


if __name__ == "__main__":

    detector = CrowdDetector()

    print(
        "CrowdDetector API Wrapper ready for backend integration!"
    )