
import base64
import json
from pathlib import Path

from app.config import API_KEY, MODEL


def normalize_confidence(value):
    """Convert AI confidence into a numeric value between 0 and 1."""

    if isinstance(value, str):
        labels = {
            "high": 0.90,
            "medium": 0.65,
            "low": 0.35,
        }

        value = value.strip().lower()

        if value in labels:
            return labels[value]

    try:
        confidence = float(value)
        return max(0.0, min(1.0, confidence))
    except (TypeError, ValueError):
        return 0.0


def analyse(path):
    if not API_KEY:
        raise RuntimeError(
            "OPENAI_API_KEY is missing in .env. "
            "Add it and restart the API."
        )

    from openai import OpenAI

    image_path = Path(path)

    b64 = base64.b64encode(
        image_path.read_bytes()
    ).decode("utf-8")

    prompt = (
        "Return valid JSON with description, objects, confidence. "
        "Confidence must be a numeric value between 0 and 1. "
        "Describe only facts visible in the image. "
        "Objects must be an array chosen from: "
        "person, car, truck, bus, motorcycle, bicycle, "
        "animal, bird, tree, building, road, water, other. "
        "Do not guess identity, vehicle make/model, intent, GPS, "
        "altitude, time of day, or unshown locations. "
        "Omit objects that are not clearly visible. "
        "If no listed objects are clearly visible, return an empty array."
    )

    client = OpenAI(api_key=API_KEY)

    response = client.chat.completions.create(
        model=MODEL,
        temperature=0,
        response_format={"type": "json_object"},
        messages=[
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": prompt
                    },
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": "data:image/jpeg;base64," + b64,
                            "detail": "high"
                        }
                    }
                ]
            }
        ]
    )

    result = json.loads(
        response.choices[0].message.content or "{}"
    )

    allowed = {
        "person", "car", "truck", "bus",
        "motorcycle", "bicycle", "animal", "bird",
        "tree", "building", "road", "water", "other"
    }

    raw_objects = result.get("objects", [])

    if not isinstance(raw_objects, list):
        raw_objects = []

    objects = [
        str(obj).strip().lower()
        for obj in raw_objects
        if str(obj).strip().lower() in allowed
    ]

    confidence = normalize_confidence(
        result.get("confidence", 0)
    )

    return {
        "description": str(
            result.get("description", "No description returned.")
        )[:1000],
        "objects": objects,
        "confidence": confidence
    }
