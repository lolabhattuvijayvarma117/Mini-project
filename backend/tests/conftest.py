import sys
from pathlib import Path

# Make backend/app modules directly importable for existing tests and FastAPI app.
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "app"))
