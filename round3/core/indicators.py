"""Compatibility entry point; historical M0.3 behavior/evidence remains in Git."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from round4.core.indicators import calc,evaluate
