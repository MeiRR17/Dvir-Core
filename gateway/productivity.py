"""Compatibility entry point for the versioned in-checkout shared projection."""
import sys
from pathlib import Path
_SHARED=Path(__file__).resolve().parents[1]/"shared"
sys.path.insert(0,str(_SHARED))
from dvir_productivity import dispatch
