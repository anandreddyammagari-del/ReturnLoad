"""The test suite must never write to the laptop's saved demo database."""

import os
import tempfile
from pathlib import Path

url = os.getenv("DATABASE_URL", "")
if url.startswith("postgres"):
    if not url.endswith("/rl_validation"):
        raise RuntimeError("Run process tests on a separate rl_validation database.")
else:
    workspace = tempfile.TemporaryDirectory(prefix="returnload-tests-")
    os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(workspace.name) / "demo.db")
    os.environ["AUTO_CREATE_SCHEMA"] = "true"
os.environ["ENABLE_DEMO_DATA"] = "true"
os.environ["ROUTING_PROVIDER"] = "simulated"
os.environ.pop("REDIS_URL", None)
