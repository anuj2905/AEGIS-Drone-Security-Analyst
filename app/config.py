from pathlib import Path
import os
from dotenv import load_dotenv
ROOT=Path(__file__).resolve().parents[1]
load_dotenv(ROOT/".env")
DATA=ROOT/"data"; UPLOADS=DATA/"uploads"; FRAMES=DATA/"frames"; DB=DATA/"aegis.sqlite3"
MAX_BYTES=200*1024*1024
API_KEY=os.getenv("OPENAI_API_KEY","").strip()
MODEL=os.getenv("OPENAI_MODEL","gpt-4o").strip()
for p in (DATA,UPLOADS,FRAMES): p.mkdir(parents=True,exist_ok=True)
