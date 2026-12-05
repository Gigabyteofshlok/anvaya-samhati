"""Unit test conftest — no database required. Pure service layer tests only."""
import sys
from pathlib import Path

# Ensure backend root is on the path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
