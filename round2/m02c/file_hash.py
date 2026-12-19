"""Compatibility import: M0.3 owns the single streaming hash implementation."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from round3.core.hashing import sha256_file
