import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Vercel's serverless filesystem is read-only outside /tmp.
os.environ.setdefault("DATABASE_PATH", "/tmp/cora.db")

from app import create_app

app = create_app()
