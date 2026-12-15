"""Absolute-path child entrypoint; Dagu can sanitize PYTHONPATH."""
import pathlib
import sys
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
from workflows.cli import main
if __name__=="__main__":
    raise SystemExit(main())
