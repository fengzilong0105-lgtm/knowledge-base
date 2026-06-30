import sys
from pathlib import Path

# Allow importing shared package from monorepo layout
_shared_root = Path(__file__).resolve().parents[4] / "packages" / "shared"
if str(_shared_root) not in sys.path:
    sys.path.insert(0, str(_shared_root))

from kb_shared.config import Settings, get_settings  # noqa: E402

__all__ = ["Settings", "get_settings"]
