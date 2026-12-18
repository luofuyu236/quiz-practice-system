"""错题本：只写本地 JSON 文件的持久化存储。

默认位置分两种情况（都可以用环境变量 ``QUIZ_WRONG_BOOK`` 或命令行参数
``--wrong-book`` 覆盖）：

- 源码模式（``python main.py``）：项目目录下的 ``wrong_book.json``，与 ``main.py`` 同级；
- 打包模式（``dist/QuizPracticeSystem.exe``）：**exe 所在目录**下的 ``wrong_book.json``。
  这里不能使用 PyInstaller 的 ``sys._MEIPASS`` 临时解包目录 —— 那个目录每次启动都是
  新的，错题本会静默变成空文件；若 exe 所在目录不可写（例如放在只读目录或 U 盘），
  再回退到 ``%APPDATA%\\QuizPracticeSystem\\wrong_book.json``。

整个过程不发起任何网络请求。
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

#: 覆盖错题本路径的环境变量名。
ENV_OVERRIDE = "QUIZ_WRONG_BOOK"

#: 错题本文件名。
WRONG_BOOK_FILENAME = "wrong_book.json"

#: 打包后回退目录在 %APPDATA% 下的子目录名。
APP_DIR_NAME = "QuizPracticeSystem"

#: 源码模式下的项目根目录（即 main.py 所在目录）。
PROJECT_ROOT = Path(__file__).resolve().parent.parent

#: 错题本文件在源码模式下的默认位置：<项目根>/wrong_book.json
DEFAULT_WRONG_BOOK_PATH = PROJECT_ROOT / WRONG_BOOK_FILENAME

#: 文件格式版本号，便于以后兼容。
FORMAT_VERSION = 1


def is_frozen() -> bool:
    """是否运行在打包环境（PyInstaller 等）里。"""
    return bool(getattr(sys, "frozen", False))


def executable_dir() -> Path:
    """打包后返回 exe 所在目录；源码模式返回项目根目录。"""
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return PROJECT_ROOT


def appdata_dir() -> Path:
    """回退目录：``%APPDATA%\\QuizPracticeSystem``。"""
    appdata = os.environ.get("APPDATA", "").strip()
    if appdata:
        return Path(appdata) / APP_DIR_NAME
    return Path.home() / ("." + APP_DIR_NAME)


def is_dir_writable(directory: os.PathLike | str) -> bool:
    """用真实的写探测判断目录是否可写。

    Windows 上 ``os.access`` 只看文件只读属性、不反映目录 ACL，所以这里直接尝试
    创建一个探针文件；无论成功与否都会把它删掉，不留残留。
    """
    directory = Path(directory)
    probe = directory / ".quiz-write-probe-{}".format(os.getpid())
    try:
        directory.mkdir(parents=True, exist_ok=True)
        probe.write_text("ok", encoding="utf-8")
    except OSError:
        return False
    finally:
        try:
            probe.unlink()
        except OSError:
            pass
    return True


def default_path() -> Path:
    """返回默认错题本路径。

    优先级：

    1. 环境变量 ``QUIZ_WRONG_BOOK``；
    2. 源码模式：项目根目录的 ``wrong_book.json``（与打包前行为完全一致）；
    3. 打包模式：**exe 所在目录**的 ``wrong_book.json``；
    4. exe 所在目录不可写时：``%APPDATA%\\QuizPracticeSystem\\wrong_book.json``。
    """
    override = os.environ.get(ENV_OVERRIDE, "").strip()
    if override:
        return Path(override).expanduser()
    if not is_frozen():
        return DEFAULT_WRONG_BOOK_PATH
    beside_exe = executable_dir() / WRONG_BOOK_FILENAME
    # 已经有历史数据就继续用它，避免升级/换位置后看起来像"数据丢了"。
    if beside_exe.exists():
        return beside_exe
    if is_dir_writable(beside_exe.parent):
        return beside_exe
    return appdata_dir() / WRONG_BOOK_FILENAME


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


class WrongBook:
    """错题本。

    每条记录包含：``qid``、``wrong_count``（累计答错次数）、``last_wrong_at``
    （最近一次答错时间）。记录顺序即首次被记错的顺序，复习时按这个顺序出题。
    """

    def __init__(self, path: Optional[os.PathLike | str] = None) -> None:
        self.path = Path(path) if path is not None else default_path()
        #: 加载时发现的问题（例如文件损坏），供界面提示使用。
        self.warnings: List[str] = []
        self._items: Dict[str, Dict[str, Any]] = {}
        self._order: List[str] = []
        self._loaded = False

    # ------------------------------------------------------------------ 读
    def load(self) -> "WrongBook":
        """从磁盘读取错题本；文件不存在时按空错题本处理。

        文件内容损坏时不会让程序崩溃：损坏文件会被改名保留，错题本按空处理，
        并把原因记入 :attr:`warnings`。
        """
        self._items = {}
        self._order = []
        self.warnings = []
        self._loaded = True
        if not self.path.exists():
            return self
        raw = ""
        try:
            raw = self.path.read_text(encoding="utf-8")
        except OSError as exc:
            self.warnings.append("读取错题本失败：{}".format(exc))
            return self
        if not raw.strip():
            return self
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            backup = self._quarantine()
            self.warnings.append(
                "错题本文件不是合法 JSON（{}），已备份为 {}，本次按空错题本开始。".format(exc, backup)
            )
            return self
        if not isinstance(data, dict):
            backup = self._quarantine()
            self.warnings.append(
                "错题本文件结构异常，已备份为 {}，本次按空错题本开始。".format(backup)
            )
            return self
        rows = data.get("items", [])
        if not isinstance(rows, list):
            backup = self._quarantine()
            self.warnings.append(
                "错题本 items 字段不是列表，已备份为 {}，本次按空错题本开始。".format(backup)
            )
            return self
        for row in rows:
            if not isinstance(row, dict):
                continue
            qid = str(row.get("qid", "")).strip()
            if not qid:
                continue
            try:
                wrong_count = int(row.get("wrong_count", 1))
            except (TypeError, ValueError):
                wrong_count = 1
            if qid in self._items:
                self._items[qid]["wrong_count"] += max(wrong_count, 0)
            else:
                self._items[qid] = {
                    "wrong_count": max(wrong_count, 1),
                    "last_wrong_at": str(row.get("last_wrong_at", "")),
                }
                self._order.append(qid)
        return self

    # ------------------------------------------------------------------ 写
    def save(self) -> Path:
        """原子地把错题本写回磁盘，返回文件路径。"""
        payload = {
            "version": FORMAT_VERSION,
            "updated_at": _now(),
            "items": [
                {
                    "qid": qid,
                    "wrong_count": self._items[qid]["wrong_count"],
                    "last_wrong_at": self._items[qid]["last_wrong_at"],
                }
                for qid in self._order
                if qid in self._items
            ],
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
        handle = tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=str(self.path.parent),
            prefix=self.path.name + ".",
            suffix=".tmp",
            delete=False,
        )
        tmp_path = Path(handle.name)
        try:
            with handle:
                handle.write(text)
            os.replace(tmp_path, self.path)
        except BaseException:
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError:
                pass
            raise
        return self.path

    # ------------------------------------------------------------- 增删查
    def add(self, qid: str) -> bool:
        """记入一道错题；返回是否是首次记入。"""
        qid = str(qid)
        if not qid:
            raise ValueError("qid 不能为空")
        is_new = qid not in self._items
        if is_new:
            self._items[qid] = {"wrong_count": 1, "last_wrong_at": _now()}
            self._order.append(qid)
        else:
            self._items[qid]["wrong_count"] += 1
            self._items[qid]["last_wrong_at"] = _now()
        return is_new

    def remove(self, qid: str) -> bool:
        """把一道题移出错题本；返回是否真的移除了。"""
        qid = str(qid)
        if qid not in self._items:
            return False
        del self._items[qid]
        self._order = [item for item in self._order if item != qid]
        return True

    def contains(self, qid: str) -> bool:
        return str(qid) in self._items

    def ids(self) -> List[str]:
        """按首次记错顺序返回错题 id 列表。"""
        return list(self._order)

    def wrong_count_of(self, qid: str) -> int:
        row = self._items.get(str(qid))
        return int(row["wrong_count"]) if row else 0

    def entries(self) -> List[Dict[str, Any]]:
        """返回错题明细的副本。"""
        return [
            {
                "qid": qid,
                "wrong_count": self._items[qid]["wrong_count"],
                "last_wrong_at": self._items[qid]["last_wrong_at"],
            }
            for qid in self._order
            if qid in self._items
        ]

    def clear(self) -> None:
        self._items = {}
        self._order = []

    def __len__(self) -> int:
        return len(self._items)

    def __contains__(self, qid: object) -> bool:
        return str(qid) in self._items

    def __repr__(self) -> str:  # pragma: no cover - 仅调试用
        return "WrongBook(path={!r}, items={})".format(str(self.path), len(self._items))

    # ------------------------------------------------------------- 内部
    def _quarantine(self) -> Path:
        """把损坏的错题本文件改名保留，返回新路径。"""
        stamp = datetime.now().strftime("%Y%m%d%H%M%S")
        backup = self.path.with_name("{}.corrupt-{}".format(self.path.name, stamp))
        try:
            os.replace(self.path, backup)
        except OSError:
            return self.path
        return backup


def load_wrong_book(path: Optional[os.PathLike | str] = None) -> WrongBook:
    """便捷函数：构造并加载错题本。"""
    return WrongBook(path).load()


def wrong_book_path_hint(path: Optional[os.PathLike | str] = None) -> str:
    """给界面/README 用的路径说明文本。"""
    target = Path(path) if path is not None else default_path()
    return str(target)
