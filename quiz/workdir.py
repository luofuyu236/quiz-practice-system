"""可写临时工作目录的兼容层。

为什么不用 ``tempfile.mkdtemp`` / ``tempfile.TemporaryDirectory``：
它们在创建目录时使用 ``mode=0o700``，而在某些受限环境（例如带写入策略的
沙箱）下这样创建出来的子目录会被系统策略判为不可写，后续写文件直接抛
``PermissionError``。这里改成显式 ``Path.mkdir()``（默认权限）并做一次真实
的写入探测，探测通过才返回；系统临时区不可写时回退到项目目录下的 ``.tmp/``。

对外只暴露 :func:`temporary_workdir` 上下文管理器与 :func:`create_workdir`。
"""

from __future__ import annotations

import contextlib
import shutil
import tempfile
import uuid
from pathlib import Path
from typing import Iterator, List, Tuple

#: 项目根目录（quiz 包的上一层，即 main.py 所在目录）。
PROJECT_DIR = Path(__file__).resolve().parent.parent


def _candidates() -> List[Tuple[str, Path]]:
    return [
        ("系统临时目录", Path(tempfile.gettempdir())),
        ("项目内 .tmp 目录", PROJECT_DIR / ".tmp"),
    ]


def _create_under(parent: Path, prefix: str) -> Path:
    parent.mkdir(parents=True, exist_ok=True)
    path = parent / "{}{}".format(prefix, uuid.uuid4().hex[:10])
    path.mkdir()
    probe = path / ".write-probe"
    try:
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
    except OSError:
        shutil.rmtree(path, ignore_errors=True)
        raise
    return path


def create_workdir(prefix: str = "quiz-tmp-") -> Path:
    """创建一个确认可写的工作目录并返回它的路径。"""
    errors: List[str] = []
    for label, parent in _candidates():
        try:
            return _create_under(parent, prefix)
        except OSError as exc:
            errors.append("{}（{}）：{}".format(label, parent, exc))
    raise OSError("找不到可写的临时目录 —— " + " | ".join(errors))


@contextlib.contextmanager
def temporary_workdir(prefix: str = "quiz-tmp-") -> Iterator[Path]:
    """上下文管理器：退出时尽最大努力删除该目录。"""
    path = create_workdir(prefix)
    try:
        yield path
    finally:
        shutil.rmtree(path, ignore_errors=True)
