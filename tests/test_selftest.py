"""`--selftest` 自检入口的测试：必须不打开窗口、返回 0、输出可读结果。"""

import io
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from quiz.selftest import run_selftest  # noqa: E402


class SelfTestTest(unittest.TestCase):
    def setUp(self):
        self.real_wrong_book = Path(__file__).resolve().parents[1] / "wrong_book.json"
        self.before = self.real_wrong_book.read_bytes() if self.real_wrong_book.exists() else None
        self.buffer = io.StringIO()
        self.exit_code = run_selftest(self.buffer)
        self.output = self.buffer.getvalue()

    def test_exit_code_is_zero(self):
        self.assertEqual(self.exit_code, 0, self.output)

    def test_prints_readable_sections(self):
        for marker in ("Quiz & Practice System", "[1/7]", "[2/7]", "[3/7]", "[4/7]", "[5/7]", "[6/7]", "[7/7]"):
            with self.subTest(marker=marker):
                self.assertIn(marker, self.output)

    def test_reports_success_and_no_failures(self):
        self.assertIn("自检结果：全部通过", self.output)
        self.assertNotIn("[FAIL]", self.output)

    def test_reports_score_accuracy_and_wrong_book(self):
        self.assertIn("得分", self.output)
        self.assertIn("正确率", self.output)
        self.assertIn("错题本", self.output)

    def test_reports_no_network_and_stdlib_only(self):
        self.assertIn("只导入 Python 标准库与本项目包", self.output)
        self.assertIn("源码中没有任何网络调用标记", self.output)

    def test_does_not_touch_real_wrong_book_file(self):
        after = self.real_wrong_book.read_bytes() if self.real_wrong_book.exists() else None
        self.assertEqual(self.before, after, "自检不应改动真实错题本文件")


if __name__ == "__main__":
    unittest.main()
