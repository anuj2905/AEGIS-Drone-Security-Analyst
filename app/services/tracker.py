
from collections import defaultdict
from pathlib import Path

from ultralytics import YOLO


# COCO class IDs supported by YOLOv8.
TARGET_CLASSES = {
    0: "person",
    2: "car",
    3: "motorcycle",
    5: "bus",
    7: "truck",
}


class ObjectTracker:
    def __init__(
        self,
        model_path="yolov8n.pt",
        device="cpu",
        confidence=0.25,
        iou=0.50,
    ):
        self.model_path = model_path
        self.device = device
        self.confidence = confidence
        self.iou = iou

        # Load YOLO model once for this video.
        self.model = YOLO(model_path)

        # Tracking statistics.
        self.seen_track_ids = set()
        self.unique_objects = defaultdict(set)
        self.total_detections = 0

    def process_frame(self, frame, frame_index, seconds):
        """
        Detect and track supported objects in one video frame.

        Returns a list of detection dictionaries.
        """

        if frame is None:
            return []

        results = self.model.track(
            source=frame,
            persist=True,
            tracker="bytetrack.yaml",
            classes=list(TARGET_CLASSES.keys()),
            conf=self.confidence,
            iou=self.iou,
            device=self.device,
            verbose=False,
        )

        detections = []

        if not results:
            return detections

        result = results[0]
        boxes = result.boxes

        if boxes is None or len(boxes) == 0:
            return detections

        # Extract detection information.
        coordinates = boxes.xyxy.cpu().tolist()
        class_ids = boxes.cls.cpu().tolist()
        confidences = boxes.conf.cpu().tolist()

        # Tracking IDs may be unavailable for some detections.
        if boxes.id is not None:
            track_ids = boxes.id.int().cpu().tolist()
        else:
            track_ids = [None] * len(coordinates)

        for bbox, class_id, confidence, track_id in zip(
            coordinates,
            class_ids,
            confidences,
            track_ids,
        ):
            class_id = int(class_id)

            class_name = TARGET_CLASSES.get(class_id)

            if class_name is None:
                continue

            x1, y1, x2, y2 = [
                float(value) for value in bbox
            ]

            detection = {
                "frame_index": int(frame_index),
                "seconds": round(float(seconds), 3),
                "track_id": (
                    int(track_id)
                    if track_id is not None
                    else None
                ),
                "class_id": class_id,
                "class_name": class_name,
                "confidence": round(float(confidence), 4),
                "bbox": {
                    "x1": round(x1, 2),
                    "y1": round(y1, 2),
                    "x2": round(x2, 2),
                    "y2": round(y2, 2),
                },
            }

            detections.append(detection)

            self.total_detections += 1

            # Count unique tracked objects.
            if track_id is not None:
                track_id = int(track_id)

                self.seen_track_ids.add(track_id)
                self.unique_objects[class_name].add(track_id)

        return detections

    def summary(self):
        """
        Return tracking statistics for the processed video.
        """

        counts = {
            class_name: len(self.unique_objects[class_name])
            for class_name in TARGET_CLASSES.values()
        }

        return {
            "unique_objects": counts,
            "total_unique_objects": len(self.seen_track_ids),
            "total_detections": self.total_detections,
            "tracking_method": "YOLO + ByteTrack",
            "model": Path(self.model_path).name,
            "device": self.device,
        }
