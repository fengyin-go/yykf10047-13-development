"""测试隔离：把数据库指到临时文件，避免污染本地 runtime 库。"""
from __future__ import annotations

import os
import tempfile

_tmp_dir = tempfile.mkdtemp(prefix="workbench-tests-")
os.environ["WORKBENCH_DB"] = os.path.join(_tmp_dir, "tests.sqlite3")
