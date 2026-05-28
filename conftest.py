"""
conftest.py — shared pytest fixtures
"""
import sys
from pathlib import Path

# Ensure the etl/ module is importable from test files
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "etl"))

# Rename module to avoid hyphen import issues
import importlib.util, types

def _load_etl(num, name):
    """Load etl/0N_name.py as a module called etl_0N_name."""
    stem = f"0{num}_{name}"
    path = ROOT / "etl" / f"{stem}.py"
    if not path.exists():
        return None
    spec   = importlib.util.spec_from_file_location(f"etl_{stem}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    sys.modules[f"etl_{stem}"] = module
    return module

# Pre-load ETL modules so tests can import them
_load_etl(2, "clean_and_transform")
