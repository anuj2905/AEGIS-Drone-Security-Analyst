# AEGIS Drone Security Analyst

A prototype that uploads and displays a video, samples frames with OpenCV, analyses each sampled frame with OpenAI Vision, and stores results in isolated SQLite sessions. The database starts empty: no demo vehicles, people, alerts, telemetry, or event timestamps are seeded.

## Windows setup
1. `py -3.11 -m venv .venv`
2. `.\\.venv\\Scripts\\Activate.ps1`
3. `pip install -r requirements.txt`
4. `Copy-Item .env.example .env` then edit `.env` and set `OPENAI_API_KEY`.
5. Terminal 1: `uvicorn app.main:app --reload`
6. Terminal 2: activate `.venv`, then `streamlit run dashboard/Home.py`
7. Open http://localhost:8501. API docs: http://127.0.0.1:8000/docs.

Run tests with `pytest -q`. Tests do not call OpenAI.

## Limitations
OpenCV extracts frames; it is not itself an object detector. Vision analysis needs a valid API key, model access and quota. No drone GPS/altitude telemetry is fabricated or inferred. Timestamps are offsets from the video start. Counts are positive sampled frames, not unique object counts. AI output needs human review; this is a prototype, not a certified security system.
