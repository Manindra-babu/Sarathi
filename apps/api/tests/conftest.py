import os
import sys
from pathlib import Path

# Ensure apps/api is on sys.path and use an isolated test SQLite DB
API_DIR = Path(__file__).resolve().parent.parent
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

os.environ.setdefault("ENV", "dev")
os.environ.setdefault("DATABASE_URL", "sqlite:///./test_sarathi.db")
