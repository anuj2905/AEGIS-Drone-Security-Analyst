
import uuid
import mimetypes

from pathlib import Path
from datetime import datetime, timezone

from fastapi import (
    FastAPI,
    UploadFile,
    File,
    HTTPException,
    Query,
)
from fastapi.responses import FileResponse

from app.config import UPLOADS, FRAMES, MAX_BYTES

from app.database import (
    init,
    sessions,
    session,
    observations,
    alerts,
    add_session,
    update_session,
    tracked_detections,
    tracking_summary,
    telemetry_records,
    telemetry_at,
    telemetry_summary,
)

from app.services.video import process, SUPPORTED


app = FastAPI(
    title="AEGIS Drone Security Analyst",
    description=(
        "AI-powered video security analysis using OpenCV, "
        "YOLO, ByteTrack, Vision AI and simulated drone telemetry."
    ),
    version="2.1.0",
)


# --------------------------------------------------
# STARTUP
# --------------------------------------------------

@app.on_event("startup")
def startup():
    """Initialize the SQLite database."""
    init()


# --------------------------------------------------
# HEALTH CHECK
# --------------------------------------------------

@app.get("/health")
def health():
    return {
        "status": "ok",
        "application": "AEGIS Drone Security Analyst",
        "telemetry": "SIMULATED",
    }


# --------------------------------------------------
# LIST ALL VIDEO SESSIONS
# --------------------------------------------------

@app.get("/sessions")
def all_sessions():
    return sessions()


# --------------------------------------------------
# UPLOAD AND ANALYSE VIDEO
# --------------------------------------------------

@app.post("/video/upload")
async def upload(
    file: UploadFile = File(...),
    interval: float = Query(0.5, ge=0.5, le=30),
    max_frames: int = Query(60, ge=1, le=200),
):
    """Upload a surveillance video and run AEGIS analysis."""

    ext = Path(file.filename or "").suffix.lower()

    if ext not in SUPPORTED:
        raise HTTPException(
            status_code=400,
            detail="Unsupported video format.",
        )

    sid = uuid.uuid4().hex
    dest = UPLOADS / (sid + ext)

    size = 0

    try:

        # SAVE UPLOADED VIDEO

        with dest.open("wb") as output:

            while True:
                chunk = await file.read(1024 * 1024)

                if not chunk:
                    break

                size += len(chunk)

                if size > MAX_BYTES:
                    raise HTTPException(
                        status_code=413,
                        detail="Maximum upload size is 200 MB.",
                    )

                output.write(chunk)

        if size == 0:
            raise HTTPException(
                status_code=400,
                detail="Empty video.",
            )

        # CREATE DATABASE SESSION

        add_session((
            sid,
            file.filename or dest.name,
            str(dest),
            0.0,
            0.0,
            0,
            "processing",
            datetime.now(timezone.utc).isoformat(),
        ))

        # PROCESS VIDEO

        try:

            result = process(
                path=dest,
                sid=sid,
                frame_dir=FRAMES,
                interval=interval,
                limit=max_frames,
            )

            update_session(
                sid,
                result["duration"],
                result["fps"],
                result["total"],
                "completed",
            )

        except Exception as error:

            update_session(
                sid,
                0.0,
                0.0,
                0,
                "failed",
            )

            raise HTTPException(
                status_code=422,
                detail=(
                    f"Analysis failed: "
                    f"{type(error).__name__}: {error}"
                ),
            ) from error

        return {
            "session_id": sid,
            "filename": file.filename,
            "status": "completed",
            **result,
        }

    finally:
        await file.close()


# --------------------------------------------------
# GET COMPLETE SESSION DETAILS
# --------------------------------------------------

@app.get("/sessions/{sid}")
def detail(sid: str):
    """Return all analysis results for one video session."""

    current_session = session(sid)

    if not current_session:
        raise HTTPException(
            status_code=404,
            detail="Session not found.",
        )

    return {
        "session": current_session,
        "observations": observations(sid),
        "alerts": alerts(sid),
        "detections": tracked_detections(sid),
        "tracking_summary": tracking_summary(sid),

        # SIMULATED TELEMETRY
        "telemetry": telemetry_records(sid),
        "telemetry_summary": telemetry_summary(sid),
    }


# --------------------------------------------------
# GET TRACKING SUMMARY
# --------------------------------------------------

@app.get("/sessions/{sid}/tracking")
def tracking_details(sid: str):
    """Return unique tracked-object counts and detections."""

    if not session(sid):
        raise HTTPException(
            status_code=404,
            detail="Session not found.",
        )

    summary = tracking_summary(sid)

    return {
        "session_id": sid,
        "unique_objects": summary,
        "total_unique_objects": sum(summary.values()),
        "detections": tracked_detections(sid),
    }


# --------------------------------------------------
# GET ALL TELEMETRY RECORDS
# --------------------------------------------------

@app.get("/sessions/{sid}/telemetry")
def get_telemetry(sid: str):
    """Return simulated telemetry for a video session."""

    if not session(sid):
        raise HTTPException(
            status_code=404,
            detail="Session not found.",
        )

    records = telemetry_records(sid)

    return {
        "session_id": sid,
        "source": "SIMULATED",
        "is_simulated": True,
        "total_records": len(records),
        "records": records,
    }


# --------------------------------------------------
# GET TELEMETRY SUMMARY
# --------------------------------------------------

@app.get("/sessions/{sid}/telemetry/summary")
def get_telemetry_summary(sid: str):
    """Return the simulated telemetry summary."""

    if not session(sid):
        raise HTTPException(
            status_code=404,
            detail="Session not found.",
        )

    return {
        "session_id": sid,
        **telemetry_summary(sid),
    }


# --------------------------------------------------
# GET TELEMETRY AT A VIDEO TIMESTAMP
# --------------------------------------------------

@app.get("/sessions/{sid}/telemetry/at/{timestamp}")
def get_telemetry_by_timestamp(
    sid: str,
    timestamp: float,
):
    """Return the nearest telemetry record to a video timestamp."""

    if not session(sid):
        raise HTTPException(
            status_code=404,
            detail="Session not found.",
        )

    if timestamp < 0:
        raise HTTPException(
            status_code=400,
            detail="Timestamp cannot be negative.",
        )

    record = telemetry_at(sid, timestamp)

    if record is None:
        raise HTTPException(
            status_code=404,
            detail="No telemetry records found for this session.",
        )

    return {
        "session_id": sid,
        "requested_timestamp_seconds": timestamp,
        "source": "SIMULATED",
        "is_simulated": True,
        "record": record,
    }


# --------------------------------------------------
# STREAM ORIGINAL UPLOADED VIDEO
# --------------------------------------------------

@app.get("/sessions/{sid}/video")
def video(sid: str):

    current_session = session(sid)

    if not current_session:
        raise HTTPException(
            status_code=404,
            detail="Session not found.",
        )

    video_path = Path(current_session["video_path"])

    if not video_path.is_file():
        raise HTTPException(
            status_code=404,
            detail="Video file missing.",
        )

    return FileResponse(
        video_path,
        media_type=(
            mimetypes.guess_type(video_path.name)[0]
            or "video/mp4"
        ),
        filename=video_path.name,
    )


# --------------------------------------------------
# GET EXTRACTED VIDEO FRAME
# --------------------------------------------------

@app.get("/sessions/{sid}/frames/{idx}")
def frame(sid: str, idx: int):

    if not session(sid):
        raise HTTPException(
            status_code=404,
            detail="Session not found.",
        )

    if idx < 0:
        raise HTTPException(
            status_code=400,
            detail="Invalid frame index.",
        )

    frame_path = FRAMES / f"{sid}_{idx:08d}.jpg"

    if not frame_path.is_file():
        raise HTTPException(
            status_code=404,
            detail="Frame missing.",
        )

    return FileResponse(
        frame_path,
        media_type="image/jpeg",
    )
