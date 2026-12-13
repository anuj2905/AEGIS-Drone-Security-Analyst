
import base64
import json

from pathlib import Path

from app.config import API_KEY, MODEL


# Minimum confidence for a candidate alert.
MIN_CONFIDENCE = 0.60

# Maximum number of images sent in one sequence analysis.
MAX_FRAMES = 20


def _confidence(value):
    """Normalize AI confidence to a number between 0 and 1."""

    if isinstance(value, str):
        labels = {
            "high": 0.90,
            "medium": 0.65,
            "low": 0.35,
        }

        value = labels.get(value.strip().lower(), value)

    try:
        return max(0.0, min(1.0, float(value)))

    except (TypeError, ValueError):
        return 0.0


def _select_frames(frames):
    """
    Select chronological frames.

    Uses all frames when there are at most MAX_FRAMES.
    Otherwise, selects evenly distributed frames.
    """

    ordered = sorted(
        frames,
        key=lambda item: item["seconds"]
    )

    if len(ordered) <= MAX_FRAMES:
        return ordered

    positions = [
        round(
            i * (len(ordered) - 1) / (MAX_FRAMES - 1)
        )
        for i in range(MAX_FRAMES)
    ]

    return [ordered[index] for index in positions]


def analyse_sequence(frames):
    """
    Analyse chronological video frames for observable
    suspicious activity.

    Each frame should contain:
        path
        frame_index
        seconds
        observation_id

    Only frames successfully attached to the AI request
    can be used as alert evidence.
    """

    if not API_KEY:
        raise RuntimeError(
            "OPENAI_API_KEY is missing. Add it to .env."
        )

    if len(frames) < 2:
        return []

    from openai import OpenAI

    # -----------------------------------------------
    # SELECT AND VALIDATE FRAMES
    # -----------------------------------------------

    selected = _select_frames(frames)

    content = []

    valid_frames = {}

    prompt = """
You are a security video analysis assistant.

Analyse the supplied chronological surveillance video frames.

Your task is to identify observable sequences that may require
human security review.

IMPORTANT: Do not assume that ordinary movement is suspicious.

LOOK FOR THESE SEQUENCES:

1. POSSIBLE THEFT:
   - An item is visibly present in an identifiable location.
   - A person visibly approaches or interacts with that item.
   - The item appears to be picked up, removed, or displaced.
   - Later frames provide evidence of the removal or carrying away.

2. SUSPICIOUS ACTIVITY:
   - Clearly observable unusual interaction with objects or property.
   - Repeated attempts to access a visibly identifiable restricted
     physical boundary, but only when the boundary and actions
     are actually visible.
   - Other clearly observable activity that merits human review.

DO NOT:
- Identify a person as a thief or criminal.
- Infer criminal intent from appearance, walking, standing,
  carrying an ordinary item, or simply being present.
- Assume an item was stolen merely because someone carries it.
- Invent ownership, restricted zones, GPS, identity, or timestamps.
- Treat an object disappearing because of camera movement,
  occlusion, or a change in viewpoint as confirmed removal.
- Report events that are not supported by the supplied frames.

If the sequence does not provide sufficient visual evidence,
return an empty events array.

Return valid JSON using this structure:

{
  "events": [
    {
      "category": "possible_theft",
      "severity": "medium",
      "description": "Describe the observable sequence.",
      "confidence": 0.75,
      "evidence_frame_indices": [100, 200]
    }
  ]
}

RULES:
- Allowed categories: possible_theft, suspicious_activity.
- Allowed severities: low, medium, high.
- Confidence must be numeric from 0.0 to 1.0.
- Cite at least two different supplied frame indices.
- Use only frame indices actually supplied.
- Describe what is visible, not what you assume happened.
- Return an empty events array if evidence is insufficient.
- Every candidate alert requires human verification.
"""

    content.append({
        "type": "text",
        "text": prompt
    })

    for item in selected:

        image_path = Path(item["path"])

        if not image_path.is_file():
            continue

        image_bytes = image_path.read_bytes()

        if not image_bytes:
            continue

        encoded = base64.b64encode(
            image_bytes
        ).decode("utf-8")

        content.append({
            "type": "text",
            "text": (
                f"Frame index: {item['frame_index']}; "
                f"video-relative timestamp: "
                f"{item['seconds']:.2f} seconds."
            )
        })

        content.append({
            "type": "image_url",
            "image_url": {
                "url": (
                    "data:image/jpeg;base64," + encoded
                ),
                "detail": "high"
            }
        })

        # Only frames actually sent to the model
        # are valid evidence references.
        valid_frames[item["frame_index"]] = item

    if len(valid_frames) < 2:
        return []

    # -----------------------------------------------
    # CALL OPENAI VISION MODEL
    # -----------------------------------------------

    client = OpenAI(api_key=API_KEY)

    response = client.chat.completions.create(
        model=MODEL,
        temperature=0,
        response_format={
            "type": "json_object"
        },
        messages=[
            {
                "role": "user",
                "content": content
            }
        ]
    )

    raw = response.choices[0].message.content

    if not raw:
        return []

    try:
        result = json.loads(raw)

    except json.JSONDecodeError:
        return []

    raw_events = result.get("events", [])

    if not isinstance(raw_events, list):
        return []

    # -----------------------------------------------
    # VALIDATE CANDIDATE EVENTS
    # -----------------------------------------------

    events = []

    allowed_categories = {
        "possible_theft",
        "suspicious_activity"
    }

    allowed_severities = {
        "low",
        "medium",
        "high"
    }

    for event in raw_events:

        if not isinstance(event, dict):
            continue

        category = str(
            event.get("category", "")
        ).strip().lower()

        severity = str(
            event.get("severity", "low")
        ).strip().lower()

        if category not in allowed_categories:
            continue

        if severity not in allowed_severities:
            severity = "low"

        confidence = _confidence(
            event.get("confidence", 0)
        )

        if confidence < MIN_CONFIDENCE:
            continue

        raw_indices = event.get(
            "evidence_frame_indices",
            []
        )

        if not isinstance(raw_indices, list):
            continue

        indices = []

        for value in raw_indices:

            try:
                index = int(value)

            except (TypeError, ValueError):
                continue

            if (
                index in valid_frames
                and index not in indices
            ):
                indices.append(index)

        # At least two distinct frames are required.
        if len(indices) < 2:
            continue

        description = str(
            event.get("description", "")
        ).strip()[:1000]

        if not description:
            continue

        evidence_frames = [
            valid_frames[index]
            for index in sorted(indices)
        ]

        events.append({
            "category": category,
            "severity": severity,
            "description": description,
            "confidence": confidence,
            "evidence_frames": evidence_frames
        })

    return events


def generate_and_save_alerts(session_id, frames):
    """
    Analyse a video sequence and save candidate
    security alerts in SQLite.

    All generated alerts require human verification.
    """

    from app.database import add_alert

    events = analyse_sequence(frames)

    saved_alerts = []

    for event in events:

        evidence_frames = event["evidence_frames"]

        first_frame = evidence_frames[0]

        evidence = {
            "category": event["category"],

            "frame_indices": [
                item["frame_index"]
                for item in evidence_frames
            ],

            "timestamps_seconds": [
                round(item["seconds"], 2)
                for item in evidence_frames
            ],

            "confidence": event["confidence"],

            "human_review_required": True
        }

        message = (
            f"Possible suspicious activity: "
            f"{event['description']} "
            f"This is an AI-generated candidate alert "
            f"and requires human verification."
        )

        alert_id = add_alert((
            session_id,
            first_frame["observation_id"],
            event["severity"],
            message,
            json.dumps(evidence)
        ))

        saved_alerts.append({
            "id": alert_id,
            "severity": event["severity"],
            "message": message,
            "evidence": evidence
        })

    return saved_alerts
