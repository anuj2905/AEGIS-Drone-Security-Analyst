
import sqlite3
from contextlib import contextmanager

from app.config import DB


SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY,
    filename TEXT NOT NULL,
    video_path TEXT NOT NULL,
    duration REAL DEFAULT 0,
    fps REAL DEFAULT 0,
    total_frames INTEGER DEFAULT 0,
    status TEXT DEFAULT 'processing',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS observations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    frame_index INTEGER NOT NULL,
    seconds REAL NOT NULL,
    description TEXT,
    objects TEXT,
    confidence REAL DEFAULT 0,
    FOREIGN KEY (session_id)
        REFERENCES sessions(id)
        ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    observation_id INTEGER,
    severity TEXT NOT NULL,
    message TEXT NOT NULL,
    evidence TEXT,
    FOREIGN KEY (session_id)
        REFERENCES sessions(id)
        ON DELETE CASCADE,
    FOREIGN KEY (observation_id)
        REFERENCES observations(id)
        ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS frame_detections (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    frame_index INTEGER NOT NULL,
    seconds REAL NOT NULL,
    track_id INTEGER,
    class_id INTEGER NOT NULL,
    class_name TEXT NOT NULL,
    confidence REAL NOT NULL,
    x1 REAL,
    y1 REAL,
    x2 REAL,
    y2 REAL,
    FOREIGN KEY (session_id)
        REFERENCES sessions(id)
        ON DELETE CASCADE
);

-- NEW: SIMULATED DRONE TELEMETRY

CREATE TABLE IF NOT EXISTS drone_telemetry (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    timestamp_seconds REAL NOT NULL,
    frame_index INTEGER NOT NULL,
    x_m REAL NOT NULL,
    y_m REAL NOT NULL,
    altitude_m REAL NOT NULL,
    speed_mps REAL NOT NULL,
    drone_status TEXT NOT NULL,
    flight_mode TEXT NOT NULL,
    source TEXT DEFAULT 'SIMULATED',
    is_simulated INTEGER DEFAULT 1,
    FOREIGN KEY (session_id)
        REFERENCES sessions(id)
        ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_observations_session
ON observations(session_id);

CREATE INDEX IF NOT EXISTS idx_alerts_session
ON alerts(session_id);

CREATE INDEX IF NOT EXISTS idx_detections_session
ON frame_detections(session_id);

CREATE INDEX IF NOT EXISTS idx_detections_track
ON frame_detections(session_id, track_id);

-- NEW: TELEMETRY INDEXES

CREATE INDEX IF NOT EXISTS idx_telemetry_session
ON drone_telemetry(session_id);

CREATE INDEX IF NOT EXISTS idx_telemetry_timestamp
ON drone_telemetry(session_id, timestamp_seconds);
"""


@contextmanager
def db(path=DB):
    """Open a database connection with foreign keys enabled."""
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")

    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def init(path=DB):
    """Create database tables and indexes."""
    with db(path) as connection:
        connection.executescript(SCHEMA)


# --------------------------------------------------
# VIDEO SESSIONS
# --------------------------------------------------

def add_session(row, path=DB):
    """Insert a new video analysis session."""
    with db(path) as connection:
        connection.execute(
            """
            INSERT INTO sessions (
                id, filename, video_path, duration,
                fps, total_frames, status, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            row
        )


def update_session(
    sid,
    duration,
    fps,
    total,
    status="completed",
    path=DB
):
    """Update video analysis session details."""
    with db(path) as connection:
        connection.execute(
            """
            UPDATE sessions
            SET duration = ?,
                fps = ?,
                total_frames = ?,
                status = ?
            WHERE id = ?
            """,
            (duration, fps, total, status, sid)
        )


def sessions(path=DB):
    """Return all analysis sessions, newest first."""
    with db(path) as connection:
        rows = connection.execute(
            """
            SELECT *
            FROM sessions
            ORDER BY created_at DESC
            """
        ).fetchall()

        return [dict(row) for row in rows]


def session(sid, path=DB):
    """Return one session by ID."""
    with db(path) as connection:
        row = connection.execute(
            """
            SELECT *
            FROM sessions
            WHERE id = ?
            """,
            (sid,)
        ).fetchone()

        return dict(row) if row else None


# --------------------------------------------------
# AI FRAME OBSERVATIONS
# --------------------------------------------------

def add_observation(row, path=DB):
    """Insert one AI frame observation."""
    with db(path) as connection:
        cursor = connection.execute(
            """
            INSERT INTO observations (
                session_id, frame_index, seconds,
                description, objects, confidence
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            row
        )

        return cursor.lastrowid


def observations(sid, path=DB):
    """Return observations belonging to one session."""
    with db(path) as connection:
        rows = connection.execute(
            """
            SELECT *
            FROM observations
            WHERE session_id = ?
            ORDER BY seconds ASC
            """,
            (sid,)
        ).fetchall()

        return [dict(row) for row in rows]


# --------------------------------------------------
# SECURITY ALERTS
# --------------------------------------------------

def add_alert(row, path=DB):
    """Insert one security alert."""
    with db(path) as connection:
        cursor = connection.execute(
            """
            INSERT INTO alerts (
                session_id, observation_id,
                severity, message, evidence
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            row
        )

        return cursor.lastrowid


def alerts(sid, path=DB):
    """Return alerts belonging to one session."""
    with db(path) as connection:
        rows = connection.execute(
            """
            SELECT *
            FROM alerts
            WHERE session_id = ?
            ORDER BY id DESC
            """,
            (sid,)
        ).fetchall()

        return [dict(row) for row in rows]


# --------------------------------------------------
# YOLO + BYTETRACK DETECTIONS
# --------------------------------------------------

def add_frame_detections(rows, path=DB):
    """Save multiple object detections."""
    if not rows:
        return

    with db(path) as connection:
        connection.executemany(
            """
            INSERT INTO frame_detections (
                session_id, frame_index, seconds,
                track_id, class_id, class_name,
                confidence, x1, y1, x2, y2
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows
        )


def tracked_detections(sid, path=DB):
    """Return all tracked detections for one video session."""
    with db(path) as connection:
        rows = connection.execute(
            """
            SELECT *
            FROM frame_detections
            WHERE session_id = ?
            ORDER BY frame_index ASC, id ASC
            """,
            (sid,)
        ).fetchall()

        return [dict(row) for row in rows]


def tracking_summary(sid, path=DB):
    """Return unique tracked-object counts grouped by class."""
    with db(path) as connection:
        rows = connection.execute(
            """
            SELECT
                class_name,
                COUNT(DISTINCT track_id) AS total
            FROM frame_detections
            WHERE session_id = ?
              AND track_id IS NOT NULL
            GROUP BY class_name
            ORDER BY class_name
            """,
            (sid,)
        ).fetchall()

        return {
            row["class_name"]: row["total"]
            for row in rows
        }


def clear_session_detections(sid, path=DB):
    """Delete tracking detections for a session."""
    with db(path) as connection:
        connection.execute(
            """
            DELETE FROM frame_detections
            WHERE session_id = ?
            """,
            (sid,)
        )


# --------------------------------------------------
# SIMULATED DRONE TELEMETRY
# --------------------------------------------------

def add_telemetry_records(sid, records, path=DB):
    """
    Save simulated telemetry records for a video session.

    Each record comes from generate_telemetry().
    """

    if not records:
        return

    rows = []

    for record in records:
        if not record.get("is_simulated", False):
            raise ValueError(
                "This telemetry database endpoint accepts "
                "simulated records only."
            )

        position = record["position"]

        rows.append((
            sid,
            record["timestamp_seconds"],
            record["frame_index"],
            position["x_m"],
            position["y_m"],
            record["altitude_m"],
            record["speed_mps"],
            record["drone_status"],
            record["flight_mode"],
            "SIMULATED",
            1
        ))

    with db(path) as connection:
        connection.executemany(
            """
            INSERT INTO drone_telemetry (
                session_id,
                timestamp_seconds,
                frame_index,
                x_m,
                y_m,
                altitude_m,
                speed_mps,
                drone_status,
                flight_mode,
                source,
                is_simulated
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows
        )


def telemetry_records(sid, path=DB):
    """Retrieve telemetry records for a video session."""
    with db(path) as connection:
        rows = connection.execute(
            """
            SELECT *
            FROM drone_telemetry
            WHERE session_id = ?
            ORDER BY timestamp_seconds ASC
            """,
            (sid,)
        ).fetchall()

        return [dict(row) for row in rows]


def telemetry_at(sid, timestamp_seconds, path=DB):
    """Retrieve the nearest telemetry record to a video timestamp."""
    with db(path) as connection:
        row = connection.execute(
            """
            SELECT *
            FROM drone_telemetry
            WHERE session_id = ?
            ORDER BY ABS(timestamp_seconds - ?) ASC
            LIMIT 1
            """,
            (sid, timestamp_seconds)
        ).fetchone()

        return dict(row) if row else None


def telemetry_summary(sid, path=DB):
    """Return a summary of stored simulated telemetry."""
    with db(path) as connection:
        row = connection.execute(
            """
            SELECT
                COUNT(*) AS total_records,
                AVG(altitude_m) AS average_altitude_m,
                MAX(altitude_m) AS maximum_altitude_m,
                MIN(timestamp_seconds) AS start_seconds,
                MAX(timestamp_seconds) AS end_seconds
            FROM drone_telemetry
            WHERE session_id = ?
            """,
            (sid,)
        ).fetchone()

        if not row or row["total_records"] == 0:
            return {
                "source": "SIMULATED",
                "is_simulated": True,
                "total_records": 0
            }

        return {
            "source": "SIMULATED",
            "is_simulated": True,
            "total_records": row["total_records"],
            "average_altitude_m": round(
                row["average_altitude_m"], 2
            ),
            "maximum_altitude_m": round(
                row["maximum_altitude_m"], 2
            ),
            "start_seconds": row["start_seconds"],
            "end_seconds": row["end_seconds"]
        }


def clear_session_telemetry(sid, path=DB):
    """Delete telemetry records belonging to one session."""
    with db(path) as connection:
        connection.execute(
            """
            DELETE FROM drone_telemetry
            WHERE session_id = ?
            """,
            (sid,)
        )
