import os
import tempfile

os.environ["KIROKU_DATA_DIR"] = tempfile.mkdtemp(prefix="kiroku-tests-")
