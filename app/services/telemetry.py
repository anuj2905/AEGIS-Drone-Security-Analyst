
"""
AEGIS - Simulated Drone Telemetry Service

Generates clearly labelled simulated telemetry for testing.
No real drone, GPS device, or flight controller is required.

Timestamps are relative to the uploaded video's timeline.
Coordinates are local simulated property coordinates in metres,
not real GPS coordinates.
"""

from typing import Any
import math


DEFAULT_INTERVAL_SECONDS = 1.0

# Simulated fixed monitoring position.
DEFAULT_POSITION = {
    "x": 0.0,
    "y": 0.0,
    "altitude_m": 20.0,
}


def generate_telemetry(
    duration_seconds: float,
    interval_seconds: float = DEFAULT_INTERVAL_SECONDS,
) -> list[dict[str, Any]]:
    """
    Generate simulated telemetry records for a video.

    Args:
        duration_seconds: Duration of the video in seconds.
        interval_seconds: Time between telemetry records.

    Returns:
        A list of simulated telemetry dictionaries.
    """

    if duration_seconds < 0:
        raise ValueError("Video duration cannot be negative.")

    if interval_seconds <= 0:
        raise ValueError("Telemetry interval must be greater than zero.")

    records = []
    timestamp = 0.0
    frame_index = 0

    while timestamp <= duration_seconds:
        # Simulated fixed-position monitoring.
        # Small variation represents sensor noise, not actual movement.
        altitude_variation = 0.05 * math.sin(timestamp / 5.0)

        record = {
            "timestamp_seconds": round(timestamp, 3),
            "frame_index": frame_index,

            "position": {
                "x_m": DEFAULT_POSITION["x"],
                "y_m": DEFAULT_POSITION["y"],
            },

            "altitude_m": round(
                DEFAULT_POSITION["altitude_m"] + altitude_variation,
                2,
            ),

            "speed_mps": 0.0,
            "drone_status": "MONITORING",
            "flight_mode": "SIMULATED_FIXED_POSITION",

            "source": "SIMULATED",
            "is_simulated": True,
        }

        records.append(record)

        frame_index += 1
        timestamp = frame_index * interval_seconds

    return records


def get_telemetry_at(
    records: list[dict[str, Any]],
    timestamp_seconds: float,
) -> dict[str, Any] | None:
    """
    Return the nearest telemetry record for a video timestamp.
    """

    if not records:
        return None

    if timestamp_seconds < 0:
        return None

    return min(
        records,
        key=lambda record: abs(
            record["timestamp_seconds"] - timestamp_seconds
        ),
    )


def get_telemetry_summary(
    records: list[dict[str, Any]],
) -> dict[str, Any]:
    """
    Generate a summary of simulated telemetry records.
    """

    if not records:
        return {
            "source": "SIMULATED",
            "is_simulated": True,
            "total_records": 0,
            "average_altitude_m": 0.0,
            "maximum_altitude_m": 0.0,
            "drone_status": "NO DATA",
        }

    altitudes = [
        record["altitude_m"]
        for record in records
    ]

    return {
        "source": "SIMULATED",
        "is_simulated": True,
        "total_records": len(records),
        "average_altitude_m": round(
            sum(altitudes) / len(altitudes), 2
        ),
        "maximum_altitude_m": round(max(altitudes), 2),
        "drone_status": records[-1]["drone_status"],
        "monitoring_mode": "FIXED POSITION",
    }
