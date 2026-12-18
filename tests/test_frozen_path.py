"""打包（冻结）环境下错题本默认路径的测试。

覆盖第一优先级的行为：``sys.frozen`` 为真时默认路径必须落在 **exe 所在目录**，
而不是 PyInstaller 的 ``sys._MEIPASS`` 临时解包目录；exe 目录不可写时回退到
``%APPDATA%\\QuizPracticeSystem\\wrong_book.json``。

这些测试通过 mock ``sys.frozen`` / ``sys.executable`` 来模拟冻结环境，不会真的
打包，也不会碰真实的 %APPDATA%。
"""

import os
import shutil
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from quiz.workdir import create_workdir  # noqa: E402
from quiz.wrong_book import (  # noqa: E402
    APP_DIR_NAME,
    DEFAULT_WRONG_BOOK_PATH,
    ENV_OVERRIDE,
    WRONG_BOOK_FILENAME,
    WrongBook,
    appdata_dir,
    default_path,
    executable_dir,
    is_dir_writable,
    is_frozen,
)


class FrozenPathTest(unittest.TestCase):
    def setUp(self):
        self._workdir = create_workdir("quiz-frozen-")
        self.addCleanup(shutil.rmtree, self._workdir, True)
        # 让每个用例都在"没有 QUIZ_WRONG_BOOK 覆盖"的干净环境下开始。
        self._saved_override = os.environ.pop(ENV_OVERRIDE, None)

        def restore():
            if self._saved_override is not None:
                os.environ[ENV_OVERRIDE] = self._saved_override

        self.addCleanup(restore)

    # ------------------------------------------------------------ 用例
    def test_is_frozen_false_in_source_mode(self):
        self.assertFalse(is_frozen())
        self.assertEqual(executable_dir(), Path(__file__).resolve().parents[1])

    def test_source_mode_path_unchanged(self):
        """非冻结时保持原有行为：项目根/wrong_book.json。"""
        self.assertEqual(default_path(), DEFAULT_WRONG_BOOK_PATH)
        self.assertEqual(default_path().name, WRONG_BOOK_FILENAME)
        self.assertEqual(Path(default_path()).parent, Path(__file__).resolve().parents[1])

    def test_frozen_default_path_is_beside_exe(self):
        exe_dir = self._workdir / "app-dir"
        exe_dir.mkdir()
        appdata = self._workdir / "appdata"
        with mock.patch.object(sys, "frozen", True, create=True), \
                mock.patch.object(sys, "executable", str(exe_dir / "QuizPracticeSystem.exe")), \
                mock.patch.dict(os.environ, {"APPDATA": str(appdata)}):
            self.assertTrue(is_frozen())
            self.assertEqual(executable_dir(), exe_dir.resolve())
            self.assertEqual(default_path(), exe_dir.resolve() / WRONG_BOOK_FILENAME)

    def test_frozen_path_never_uses_meipass(self):
        """即便 _MEIPASS 存在，默认路径也不能落在它下面。"""
        exe_dir = self._workdir / "app-dir"
        exe_dir.mkdir()
        meipass = self._workdir / "_MEI12345"
        meipass.mkdir()
        with mock.patch.object(sys, "frozen", True, create=True), \
                mock.patch.object(sys, "executable", str(exe_dir / "QuizPracticeSystem.exe")), \
                mock.patch.object(sys, "_MEIPASS", str(meipass), create=True), \
                mock.patch.dict(os.environ, {"APPDATA": str(self._workdir / "appdata")}):
            resolved = default_path()
        self.assertEqual(resolved, exe_dir.resolve() / WRONG_BOOK_FILENAME)
        self.assertNotIn(str(meipass), str(resolved))

    def test_frozen_unwritable_dir_falls_back_to_appdata(self):
        exe_dir = self._workdir / "readonly-dir"
        exe_dir.mkdir()
        appdata = self._workdir / "appdata"
        with mock.patch.object(sys, "frozen", True, create=True), \
                mock.patch.object(sys, "executable", str(exe_dir / "QuizPracticeSystem.exe")), \
                mock.patch.dict(os.environ, {"APPDATA": str(appdata)}), \
                mock.patch("quiz.wrong_book.is_dir_writable", return_value=False) as probe:
            resolved = default_path()
            self.assertTrue(probe.called, "应当真的探测过 exe 目录是否可写")
        self.assertEqual(resolved, appdata / APP_DIR_NAME / WRONG_BOOK_FILENAME)

    def test_existing_file_beside_exe_wins_even_if_readonly(self):
        """exe 旁边已有历史数据时继续用它（避免看起来像数据丢失）。"""
        exe_dir = self._workdir / "app-dir"
        exe_dir.mkdir()
        (exe_dir / WRONG_BOOK_FILENAME).write_text('{"version": 1, "items": []}', encoding="utf-8")
        with mock.patch.object(sys, "frozen", True, create=True), \
                mock.patch.object(sys, "executable", str(exe_dir / "QuizPracticeSystem.exe")), \
                mock.patch.dict(os.environ, {"APPDATA": str(self._workdir / "appdata")}), \
                mock.patch("quiz.wrong_book.is_dir_writable", return_value=False) as probe:
            resolved = default_path()
            self.assertFalse(probe.called, "已有数据时不必再做写探测")
        self.assertEqual(resolved, exe_dir.resolve() / WRONG_BOOK_FILENAME)

    def test_env_override_beats_frozen_resolution(self):
        target = self._workdir / "custom" / "my_book.json"
        exe_dir = self._workdir / "app-dir"
        exe_dir.mkdir()
        with mock.patch.object(sys, "frozen", True, create=True), \
                mock.patch.object(sys, "executable", str(exe_dir / "QuizPracticeSystem.exe")), \
                mock.patch.dict(os.environ, {ENV_OVERRIDE: str(target)}):
            self.assertEqual(default_path(), target)
        self.assertEqual(default_path(), DEFAULT_WRONG_BOOK_PATH)

    def test_appdata_dir_uses_env_then_home(self):
        appdata = self._workdir / "Roaming"
        with mock.patch.dict(os.environ, {"APPDATA": str(appdata)}):
            self.assertEqual(appdata_dir(), appdata / APP_DIR_NAME)
        # APPDATA 为空/缺失时退回用户主目录下的隐藏目录。
        with mock.patch.dict(os.environ, {"APPDATA": ""}):
            self.assertEqual(appdata_dir(), Path.home() / ("." + APP_DIR_NAME))

    def test_is_dir_writable_true_and_leaves_no_residue(self):
        target = self._workdir / "writable"
        self.assertTrue(is_dir_writable(target))
        self.assertEqual(list(target.iterdir()), [], "写探测不应留下残留文件")

    def test_is_dir_writable_false_for_missing_parent_chain(self):
        # 用一个文件名当目录：mkdir 必然失败，探测应返回 False 而不是抛异常。
        blocker = self._workdir / "file-not-dir"
        blocker.write_text("x", encoding="utf-8")
        self.assertFalse(is_dir_writable(blocker / "sub"))

    def test_appdata_fallback_actually_persists(self):
        """回退路径也可以真的读写：写到 %APPDATA% 后能重新加载。"""
        exe_dir = self._workdir / "readonly-dir"
        exe_dir.mkdir()
        appdata = self._workdir / "appdata"
        with mock.patch.object(sys, "frozen", True, create=True), \
                mock.patch.object(sys, "executable", str(exe_dir / "QuizPracticeSystem.exe")), \
                mock.patch.dict(os.environ, {"APPDATA": str(appdata)}), \
                mock.patch("quiz.wrong_book.is_dir_writable", return_value=False):
            path = default_path()
            book = WrongBook(path).load()
            book.add("q01")
            book.save()
            self.assertTrue(path.exists())
            self.assertEqual(WrongBook(path).load().ids(), ["q01"])
        self.assertEqual(
            path.parent,
            appdata / APP_DIR_NAME,
            "错题本应写在 %APPDATA% 的子目录里",
        )


if __name__ == "__main__":
    unittest.main()
