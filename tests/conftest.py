import os
import tempfile

# Before any app import: tests never touch var/ and use few workers.
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="rz-test-")
os.environ.setdefault("SPLIT_WORKERS", "2")
