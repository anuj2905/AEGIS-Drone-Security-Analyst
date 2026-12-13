
import os
import json
import requests
import streamlit as st
import pandas as pd

from dotenv import load_dotenv

# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

load_dotenv()

API = os.getenv(
    "API_BASE_URL",
    "https://aegis-drone-security-analyst-e8mk.onrender.com"
).rstrip("/")

VEHICLES = {"car", "truck", "bus", "motorcycle", "bicycle"}

st.set_page_config(
    page_title="AEGIS | Security Analyst",
    page_icon="🛡️",
    layout="wide"
)


# --------------------------------------------------
# API HELPERS
# --------------------------------------------------

def api_get(endpoint, timeout=30):
    response = requests.get(
        f"{API}{endpoint}",
        timeout=timeout
    )
    response.raise_for_status()
    return response.json()


def parse_json(value, fallback):
    try:
        return json.loads(value) if value else fallback
    except (json.JSONDecodeError, TypeError):
        return fallback


def format_time(seconds):
    seconds = max(0, int(seconds or 0))
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)

    if hours:
        return f"{hours:02d}:{minutes:02d}:{seconds:02d}"

    return f"{minutes:02d}:{seconds:02d}"


# --------------------------------------------------
# HEADER
# --------------------------------------------------

header_left, header_right = st.columns([4, 1])

with header_left:
    st.title("🛡️ AEGIS")
    st.caption("DRONE SECURITY ANALYST")

with header_right:
    st.markdown("### ● System")
    st.caption("Connected when API is available")


# --------------------------------------------------
# SIDEBAR: UPLOAD AND SESSION
# --------------------------------------------------

with st.sidebar:

    st.header("Video Analysis")

    uploaded_file = st.file_uploader(
        "Upload surveillance video",
        type=["mp4", "mov", "avi", "mkv", "webm"]
    )

    interval = st.slider(
        "Frame interval (seconds)",
        0.5, 10.0, 0.5, 0.5
    )

    limit = st.slider(
        "Maximum analysed frames",
        1, 200, 60
    )

    upload_button = st.button(
        "Upload and analyse",
        type="primary",
        use_container_width=True,
        disabled=uploaded_file is None
    )

    st.divider()

    st.caption("ANALYSIS SESSIONS")


# --------------------------------------------------
# UPLOAD VIDEO
# --------------------------------------------------

if upload_button and uploaded_file:

    with st.spinner(
        "Analysing video. This may take some time..."
    ):

        try:

            response = requests.post(
                f"{API}/video/upload",
                files={
                    "file": (
                        uploaded_file.name,
                        uploaded_file.getvalue(),
                        uploaded_file.type or "video/mp4"
                    )
                },
                params={
                    "interval": interval,
                    "max_frames": limit
                },
                timeout=900
            )

            if response.ok:

                result = response.json()

                if "session_id" not in result:
                    st.error("The API did not return a session ID.")
                    st.stop()

                st.session_state["sid"] = result["session_id"]
                st.success("Video analysis completed.")
                st.rerun()

            else:
                st.error(f"Upload failed: {response.text}")

        except requests.RequestException as error:
            st.error(f"Backend connection failed: {error}")


# --------------------------------------------------
# LOAD SESSIONS
# --------------------------------------------------

try:
    sessions = api_get("/sessions", timeout=20)

except requests.RequestException as error:
    st.error("Cannot connect to AEGIS backend.")
    st.code("uvicorn app.main:app --reload --port 8000")
    st.caption(str(error))
    st.stop()


if not sessions:
    st.info("Upload a surveillance video to start your first analysis.")
    st.stop()


session_options = {
    f"{item['filename']} | {item['id'][:8]}": item["id"]
    for item in sessions
}

labels = list(session_options.keys())

active_id = st.session_state.get("sid")

selected_index = next(
    (
        i for i, label in enumerate(labels)
        if session_options[label] == active_id
    ),
    0
)

selected = st.sidebar.selectbox(
    "Select video",
    labels,
    index=selected_index
)

sid = session_options[selected]


# --------------------------------------------------
# LOAD SELECTED SESSION
# --------------------------------------------------

try:
    data = api_get(
        f"/sessions/{sid}",
        timeout=60
    )

except requests.RequestException as error:
    st.error(f"Could not load analysis: {error}")
    st.stop()


session = data.get("session", {})
observations = data.get("observations", [])
detections = data.get("detections", [])
alerts = data.get("alerts", [])
tracking = data.get("tracking_summary", {})

if not isinstance(tracking, dict):
    tracking = {}

# Load telemetry for the selected session. Older sessions may have no records.
try:
    telemetry_response = api_get(
        f"/sessions/{sid}/telemetry",
        timeout=30
    )

    # The API returns an object containing a "records" array,
    # not a raw list. Extract that array for the dashboard.
    if isinstance(telemetry_response, dict):
        telemetry_records = telemetry_response.get("records", [])
    elif isinstance(telemetry_response, list):
        # Backward compatibility if the API ever returns a raw list.
        telemetry_records = telemetry_response
    else:
        telemetry_records = []

    if not isinstance(telemetry_records, list):
        telemetry_records = []
except requests.RequestException:
    telemetry_records = []

try:
    telemetry_summary = api_get(
        f"/sessions/{sid}/telemetry/summary",
        timeout=30
    )
    if not isinstance(telemetry_summary, dict):
        telemetry_summary = {}
except requests.RequestException:
    telemetry_summary = {}


# --------------------------------------------------
# CALCULATE METRICS
# --------------------------------------------------

people = int(tracking.get("person", 0) or 0)

vehicles = sum(
    int(tracking.get(name, 0) or 0)
    for name in VEHICLES
)

total_objects = sum(
    int(value or 0)
    for value in tracking.values()
    if isinstance(value, (int, float))
)

status = str(session.get("status", "unknown")).capitalize()

duration = session.get("duration", 0) or 0


# --------------------------------------------------
# TOP SUMMARY
# --------------------------------------------------

st.subheader("Analysis Overview")

m1, m2, m3, m4 = st.columns(4)

m1.metric("People tracked", people)
m2.metric("Vehicles tracked", vehicles)
m3.metric("Security alerts", len(alerts))
m4.metric("Frames analysed", len(observations))

st.caption(
    f"Video: {session.get('filename', 'Unknown')}  |  "
    f"Duration: {float(duration):.1f} seconds  |  "
    f"Status: {status}"
)


# --------------------------------------------------
# NAVIGATION
# --------------------------------------------------

overview_tab, detection_tab, alert_tab, frame_tab, telemetry_tab = st.tabs([
    "Overview",
    "Object Detection",
    "Security Alerts",
    "Frame Search",
    "Drone Telemetry"
])


# --------------------------------------------------
# OVERVIEW
# --------------------------------------------------

with overview_tab:

    st.subheader("Surveillance Video")

    st.video(f"{API}/sessions/{sid}/video")

    st.subheader("AI Video Observations")

    if observations:

        for observation in observations[:5]:

            seconds = observation.get("seconds", 0)
            frame_index = observation.get("frame_index", 0)

            with st.expander(
                f"{format_time(seconds)} | Frame {frame_index}"
            ):

                left, right = st.columns([1, 2])

                try:
                    image_response = requests.get(
                        f"{API}/sessions/{sid}/frames/{frame_index}",
                        timeout=20
                    )

                    if image_response.ok:
                        left.image(
                            image_response.content,
                            use_container_width=True
                        )
                    else:
                        left.info("Frame image unavailable.")

                except requests.RequestException:
                    left.warning("Could not load frame.")

                right.write(
                    observation.get(
                        "description",
                        "No description available."
                    )
                )

                objects = parse_json(
                    observation.get("objects"),
                    []
                )

                right.caption(
                    "Objects: " +
                    (", ".join(objects) if objects else "None reported")
                )

    else:
        st.info("No frame observations available.")


# --------------------------------------------------
# DRONE TELEMETRY
# --------------------------------------------------

with telemetry_tab:

    st.subheader("Drone Telemetry")
    st.caption(
        "This prototype uses generated simulated telemetry. "
        "It is not connected to a physical drone or GPS device."
    )

    if telemetry_records:

        telemetry_df = pd.DataFrame(telemetry_records)

        # Convert numeric fields safely for metrics and charts.
        for column in [
            "timestamp_seconds", "frame_index", "x_m", "y_m",
            "altitude_m", "speed_mps"
        ]:
            if column in telemetry_df.columns:
                telemetry_df[column] = pd.to_numeric(
                    telemetry_df[column],
                    errors="coerce"
                )

        altitude_values = (
            telemetry_df["altitude_m"].dropna()
            if "altitude_m" in telemetry_df.columns
            else pd.Series(dtype=float)
        )
        speed_values = (
            telemetry_df["speed_mps"].dropna()
            if "speed_mps" in telemetry_df.columns
            else pd.Series(dtype=float)
        )

        average_altitude = telemetry_summary.get(
            "average_altitude_m",
            round(float(altitude_values.mean()), 2)
            if not altitude_values.empty else 0.0
        )
        maximum_altitude = telemetry_summary.get(
            "maximum_altitude_m",
            round(float(altitude_values.max()), 2)
            if not altitude_values.empty else 0.0
        )
        average_speed = (
            round(float(speed_values.mean()), 2)
            if not speed_values.empty else 0.0
        )
        drone_status = telemetry_summary.get(
            "drone_status",
            telemetry_records[-1].get("drone_status", "UNKNOWN")
        )

        t1, t2, t3, t4 = st.columns(4)
        t1.metric("Telemetry records", len(telemetry_records))
        t2.metric("Average altitude", f"{float(average_altitude):.2f} m")
        t3.metric("Maximum altitude", f"{float(maximum_altitude):.2f} m")
        t4.metric("Average speed", f"{average_speed:.2f} m/s")

        st.info(
            f"Drone status: **{drone_status}**  |  "
            f"Source: **SIMULATED**  |  "
            f"Mode: **{telemetry_summary.get('monitoring_mode', 'FIXED POSITION')}**"
        )

        if "timestamp_seconds" in telemetry_df.columns:
            telemetry_df["Video time"] = telemetry_df[
                "timestamp_seconds"
            ].apply(format_time)

            chart_df = telemetry_df.dropna(
                subset=["timestamp_seconds"]
            ).sort_values("timestamp_seconds")

            if "altitude_m" in chart_df.columns:
                st.markdown("#### Altitude over time")
                altitude_chart = chart_df[
                    ["timestamp_seconds", "altitude_m"]
                ].set_index("timestamp_seconds")
                st.line_chart(altitude_chart)

            if "speed_mps" in chart_df.columns:
                st.markdown("#### Speed over time")
                speed_chart = chart_df[
                    ["timestamp_seconds", "speed_mps"]
                ].set_index("timestamp_seconds")
                st.line_chart(speed_chart)

        st.markdown("#### Telemetry history")

        display_columns = [
            column for column in [
                "Video time",
                "timestamp_seconds",
                "frame_index",
                "x_m",
                "y_m",
                "altitude_m",
                "speed_mps",
                "drone_status",
                "flight_mode",
                "source",
                "is_simulated"
            ]
            if column in telemetry_df.columns
        ]

        display_df = telemetry_df[display_columns].copy()

        rename_columns = {
            "timestamp_seconds": "Timestamp (seconds)",
            "frame_index": "Frame",
            "x_m": "X position (m)",
            "y_m": "Y position (m)",
            "altitude_m": "Altitude (m)",
            "speed_mps": "Speed (m/s)",
            "drone_status": "Drone status",
            "flight_mode": "Flight mode",
            "source": "Source",
            "is_simulated": "Simulated"
        }
        display_df = display_df.rename(columns=rename_columns)

        st.dataframe(
            display_df,
            use_container_width=True,
            hide_index=True
        )

        st.caption(
            "Position values are local simulated coordinates in metres, "
            "not real GPS coordinates. Timestamps are relative to the video."
        )

    else:
        st.warning(
            "No telemetry records are available for this session yet. "
            "Upload a new video after updating the backend, then select "
            "that new session here."
        )
        st.caption(
            "Telemetry is generated during video processing and is labelled "
            "SIMULATED. Existing sessions are not automatically backfilled."
        )


# --------------------------------------------------
# OBJECT DETECTION
# --------------------------------------------------

with detection_tab:

    st.subheader("Tracked Objects")

    st.caption(
        "Objects are grouped by ByteTrack IDs. "
        "IDs may change when tracking is interrupted."
    )

    if detections:

        rows = []

        for item in detections:

            rows.append({
                "Object": str(
                    item.get("class_name", "Unknown")
                ).title(),

                "Track ID": (
                    item.get("track_id")
                    if item.get("track_id") is not None
                    else "Unavailable"
                ),

                "Timestamp": format_time(
                    item.get("seconds", 0)
                ),

                "Confidence": (
                    f"{float(item.get('confidence', 0)):.1%}"
                ),

                "Frame": item.get("frame_index", 0)
            })

        df = pd.DataFrame(rows)

        search = st.text_input(
            "Search object category or tracking ID"
        )

        if search:
            df = df[
                df.astype(str).apply(
                    lambda column: column.str.contains(
                        search,
                        case=False,
                        na=False
                    )
                ).any(axis=1)
            ]

        st.dataframe(
            df,
            use_container_width=True,
            hide_index=True
        )

    else:
        st.info("No tracked objects available.")

    with st.expander("Object category summary"):

        categories = [
            {"Object": name.title(), "Unique tracked IDs": count}
            for name, count in tracking.items()
        ]

        if categories:
            st.dataframe(
                pd.DataFrame(categories),
                use_container_width=True,
                hide_index=True
            )
        else:
            st.info("No tracking summary available.")


# --------------------------------------------------
# SECURITY ALERTS
# --------------------------------------------------

with alert_tab:

    st.subheader("Security Events")

    if alerts:

        for alert in alerts:

            severity = str(
                alert.get("severity", "low")
            ).upper()

            evidence = parse_json(
                alert.get("evidence"),
                {}
            )

            with st.container(border=True):

                left, right = st.columns([3, 1])

                left.markdown(
                    f"**{alert.get('message', 'Suspicious activity detected.')}**"
                )

                if severity == "HIGH":
                    right.error("HIGH")
                elif severity == "MEDIUM":
                    right.warning("MEDIUM")
                else:
                    right.info(severity)

                timestamps = evidence.get(
                    "timestamps_seconds",
                    []
                )

                frames = evidence.get(
                    "frame_indices",
                    []
                )

                st.caption(
                    "Evidence times: " +
                    (
                        ", ".join(
                            format_time(t) for t in timestamps
                        )
                        if timestamps else "Unavailable"
                    )
                )

                st.caption(
                    "Evidence frames: " +
                    (
                        ", ".join(map(str, frames))
                        if frames else "Unavailable"
                    )
                )

                confidence = evidence.get("confidence")

                if confidence is not None:
                    st.write(
                        f"AI confidence: {float(confidence):.0%}"
                    )

                if evidence.get("human_review_required", True):
                    st.caption("Human verification required.")

    else:
        st.success(
            "No candidate security alerts were generated "
            "for this video. This does not prove that no "
            "suspicious activity occurred."
        )


# --------------------------------------------------
# FRAME SEARCH
# --------------------------------------------------

with frame_tab:

    st.subheader("Search Video Frames")

    st.caption(
        "Find sampled frames using their AI-identified object categories."
    )

    available_objects = sorted({
        obj
        for observation in observations
        for obj in parse_json(
            observation.get("objects"),
            []
        )
    })

    selected_objects = st.multiselect(
        "Filter by detected object",
        available_objects
    )

    search_results = []

    for observation in observations:

        objects = parse_json(
            observation.get("objects"),
            []
        )

        if selected_objects and not (
            set(selected_objects) & set(objects)
        ):
            continue

        search_results.append(observation)

    st.write(
        f"Matching frames: {len(search_results)}"
    )

    if search_results:

        for observation in search_results:

            seconds = observation.get("seconds", 0)
            frame_index = observation.get("frame_index", 0)

            with st.expander(
                f"{format_time(seconds)} | Frame {frame_index}"
            ):

                left, right = st.columns([1, 2])

                try:
                    image_response = requests.get(
                        f"{API}/sessions/{sid}/frames/{frame_index}",
                        timeout=20
                    )

                    if image_response.ok:
                        left.image(
                            image_response.content,
                            use_container_width=True
                        )

                except requests.RequestException:
                    left.info("Frame unavailable.")

                right.write(
                    observation.get("description", "")
                )

                right.caption(
                    "Objects: " +
                    ", ".join(
                        parse_json(
                            observation.get("objects"),
                            []
                        )
                    )
                )

    else:
        st.info("No matching frames found.")


# --------------------------------------------------
# FOOTER
# --------------------------------------------------

st.divider()

st.caption(
    "AEGIS | OpenCV · YOLOv8n · ByteTrack · Vision AI"
)

st.caption(
    "AI observations and alerts require human verification. "
    "Timestamps are relative to the uploaded video. "
    "Tracking IDs do not guarantee unique real-world identities. "
    "Drone telemetry is simulated; no physical drone or GPS device is connected."
)
