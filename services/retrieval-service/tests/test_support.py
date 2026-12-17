from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
RETRIEVAL_SRC = REPO_ROOT / "services" / "retrieval-service" / "src"
EMBEDDING_SRC = REPO_ROOT / "libs" / "common" / "providers" / "embedding" / "src"

for path in (str(RETRIEVAL_SRC), str(EMBEDDING_SRC)):
    if path not in sys.path:
        sys.path.insert(0, path)
