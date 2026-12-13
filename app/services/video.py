
import cv2
import json

from pathlib import Path

from app.services.vision import analyse
from app.services.alerts import generate_and_save_alerts
from app.services.tracker import ObjectTracker

from app.services.telemetry import (
    generate_telemetry,
    get_telemetry_summary,
)

from app.database import (
    add_observation,
    add_frame_detections,
    add_telemetry_records,
    clear_session_telemetry,
)


SUPPORTED = {
    ".mp4",
    ".mov",
    ".avi",
    ".mkv",
    ".webm"
}


def process(path, sid, frame_dir, interval=0.5, limit=60):
    """
    Process an uploaded surveillance video.

    Pipeline:
    1. Open video using OpenCV.
    2. Extract frames at the configured interval.
    3. Detect and track objects using YOLO + ByteTrack.
    4. Analyse extracted frames using Vision AI.
    5. Save observations and tracking detections in SQLite.
    6. Generate and store simulated drone telemetry.
    7. Analyse the chronological frame sequence.
    8. Generate evidence-based candidate security alerts.

    All timestamps are relative to the uploaded video.

    IMPORTANT:
    Drone telemetry is simulated, not real drone data.
    """

    path = Path(path)
    frame_dir = Path(frame_dir)

    frame_dir.mkdir(parents=True, exist_ok=True)

    # -----------------------------------------------
    # VALIDATION
    # -----------------------------------------------

    if not path.exists():
        raise FileNotFoundError(
            f"Video file not found: {path}"
        )

    if path.suffix.lower() not in SUPPORTED:
        raise ValueError(
            f"Unsupported video format: {path.suffix}"
        )

    if interval < 0.5:
        raise ValueError(
            "Frame interval must be at least 0.5 seconds."
        )

    if limit < 1:
        raise ValueError(
            "Frame limit must be at least 1."
        )

    # -----------------------------------------------
    # OPEN VIDEO
    # -----------------------------------------------

    cap = cv2.VideoCapture(str(path))

    if not cap.isOpened():
        raise ValueError(
            "OpenCV cannot open this video. Try MP4/H.264."
        )

    fps = float(cap.get(cv2.CAP_PROP_FPS) or 0)
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)

    duration = total / fps if fps > 0 else 0.0

    step = max(
        1,
        int((fps if fps > 0 else 1) * interval)
    )

    # -----------------------------------------------
    # INITIALIZE TRACKER
    # -----------------------------------------------

    object_tracker = ObjectTracker(
        model_path="yolov8n.pt",
        device="cpu",
        confidence=0.25,
        iou=0.50
    )

    frame_index = 0
    sampled = 0

    frame_records = []
    detection_rows = []

    try:

        # -------------------------------------------
        # PROCESS VIDEO FRAMES
        # -------------------------------------------

        while sampled < limit:

            ok, frame = cap.read()

            if not ok:
                break

            if frame_index % step == 0:

                seconds = (
                    frame_index / fps
                    if fps > 0
                    else float(frame_index)
                )

                # -----------------------------------
                # SAVE EXTRACTED FRAME
                # -----------------------------------

                output_path = (
                    frame_dir /
                    f"{sid}_{frame_index:08d}.jpg"
                )

                saved = cv2.imwrite(
                    str(output_path),
                    frame
                )

                if not saved:
                    raise RuntimeError(
                        f"Could not save frame {frame_index}."
                    )

                # -----------------------------------
                # YOLO + BYTETRACK
                # -----------------------------------

                detections = object_tracker.process_frame(
                    frame=frame,
                    frame_index=frame_index,
                    seconds=seconds
                )

                for detection in detections:

                    bbox = detection["bbox"]

                    detection_rows.append((
                        sid,
                        detection["frame_index"],
                        detection["seconds"],
                        detection["track_id"],
                        detection["class_id"],
                        detection["class_name"],
                        detection["confidence"],
                        bbox["x1"],
                        bbox["y1"],
                        bbox["x2"],
                        bbox["y2"]
                    ))

                # -----------------------------------
                # VISION AI FRAME ANALYSIS
                # -----------------------------------

                observation = analyse(output_path)

                observation_id = add_observation((
                    sid,
                    frame_index,
                    seconds,
                    observation["description"],
                    json.dumps(observation["objects"]),
                    observation["confidence"]
                ))

                # -----------------------------------
                # SAVE FRAME RECORD FOR ALERTS
                # -----------------------------------

                frame_records.append({
                    "path": str(output_path),
                    "frame_index": frame_index,
                    "seconds": seconds,
                    "observation_id": observation_id
                })

                sampled += 1

            frame_index += 1

    finally:
        cap.release()

    # -----------------------------------------------
    # VALIDATE FRAME EXTRACTION
    # -----------------------------------------------

    if sampled == 0:
        raise ValueError(
            "No frames extracted from the video."
        )

    # -----------------------------------------------
    # SAVE TRACKING DETECTIONS
    # -----------------------------------------------

    add_frame_detections(detection_rows)

    tracking_results = object_tracker.summary()

    # -----------------------------------------------
    # GENERATE SIMULATED DRONE TELEMETRY
    # -----------------------------------------------

    telemetry_data = generate_telemetry(
        duration_seconds=duration,
        interval_seconds=1.0
    )

    # Align telemetry frame indices with original video FPS.
    for record in telemetry_data:
        if fps > 0:
            record["frame_index"] = int(
                round(record["timestamp_seconds"] * fps)
            )
        else:
            record["frame_index"] = 0

    # Remove any old telemetry for this session
    # before inserting the newly generated records.
    clear_session_telemetry(sid)

    add_telemetry_records(
        sid,
        telemetry_data
    )

    telemetry_results = get_telemetry_summary(
        telemetry_data
    )

    # -----------------------------------------------
    # GENERATE SECURITY ALERTS
    # -----------------------------------------------

    generated_alerts = generate_and_save_alerts(
        sid,
        frame_records
    )

    # -----------------------------------------------
    # RETURN ANALYSIS RESULTS
    # -----------------------------------------------

    return {
        "fps": fps,
        "total": total,
        "duration": duration,
        "sampled": sampled,

        "tracking": tracking_results,

        "total_detections": len(detection_rows),

        "telemetry": telemetry_results,
        "telemetry_records": len(telemetry_data),

        "alerts_generated": len(generated_alerts),
        "alerts": generated_alerts
    }
