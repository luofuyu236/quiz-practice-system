"""tkinter 界面冒烟测试。

这些测试会真的创建 Tk 窗口（用 withdraw 隐藏），因此在本机有桌面会话时验证
界面控件与交互；如果环境里无法创建窗口（无显示），测试会自动 skip 而不是失败。
"""

import os
import shutil
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import tkinter as tk  # noqa: E402

from quiz.gui import QuizApp  # noqa: E402
from quiz.questions import load_questions  # noqa: E402
from quiz.workdir import create_workdir  # noqa: E402
from quiz.wrong_book import WrongBook  # noqa: E402


class GuiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.questions = load_questions()

    def setUp(self):
        self._workdir = create_workdir("quiz-test-")
        self.addCleanup(shutil.rmtree, self._workdir, True)
        self.book_path = self._workdir / "wrong_book.json"
        try:
            self.app = QuizApp(questions=list(self.questions), wrong_book_path=self.book_path)
        except tk.TclError as exc:  # pragma: no cover - 依赖运行环境
            self.skipTest("当前环境无法创建 tkinter 窗口：{}".format(exc))
        self.addCleanup(self._destroy)
        self.app.withdraw()
        self.app.update()

    def _destroy(self):
        try:
            self.app.destroy()
        except tk.TclError:
            pass

    @staticmethod
    def _destroy_app(app):
        try:
            app.destroy()
        except tk.TclError:
            pass

    # ------------------------------------------------------------ 窗口结构
    def test_window_has_required_widgets(self):
        self.assertEqual(self.app.title(), "Quiz & Practice System")
        self.assertEqual(
            self.app.progress_label.cget("text"),
            "第 1 题 / 共 {} 题".format(len(self.questions)),
        )
        self.assertEqual(self.app.prompt_label.cget("text"), self.questions[0].prompt)
        self.assertEqual(self.app.mode_label.cget("text"), "练习模式")
        self.assertEqual(len(self.app.option_buttons), len(self.questions[0].options))
        self.assertTrue(self.app.option_buttons[0].cget("text").startswith("A. "))
        self.assertEqual(str(self.app.submit_button.cget("state")), "normal")
        self.assertEqual(str(self.app.next_button.cget("state")), "disabled")
        self.assertEqual(str(self.app.submit_button.cget("text")), "提交答案")

    def test_next_question_updates_progress(self):
        self.app.choice_var.set(str(self.questions[0].answer_index))
        self.app.on_submit()
        self.assertEqual(str(self.app.next_button.cget("state")), "normal")
        self.app.on_next()
        self.app.update()
        self.assertEqual(self.app.progress_label.cget("text"),
                         "第 2 题 / 共 {} 题".format(len(self.questions)))
        self.assertEqual(self.app.prompt_label.cget("text"), self.questions[1].prompt)

    # ---------------------------------------------------------------- 判分
    def test_correct_answer_feedback_and_no_wrong_book_entry(self):
        question = self.questions[0]
        self.app.choice_var.set(str(question.answer_index))
        self.app.on_submit()
        self.app.update()
        self.assertIn("正确", self.app.feedback_label.cget("text"))
        self.assertFalse(self.book_path.exists(), "答对不应写错题本")
        self.assertEqual(len(self.app.wrong_book), 0)

    def test_wrong_answer_feedback_shows_correct_answer(self):
        question = self.questions[0]
        bad = (question.answer_index + 1) % len(question.options)
        self.app.choice_var.set(str(bad))
        self.app.on_submit()
        self.app.update()
        text = self.app.feedback_label.cget("text")
        self.assertIn("错误", text)
        self.assertIn("正确答案", text)
        self.assertIn(question.answer_text, text)
        self.assertEqual(self.app.wrong_book.ids(), [question.qid])
        self.assertTrue(self.book_path.exists())
        self.assertEqual(WrongBook(self.book_path).load().ids(), [question.qid])
        self.assertIn("1 题", self.app.wrong_book_label.cget("text"))

    def test_options_are_locked_after_submit(self):
        self.app.choice_var.set("0")
        self.app.on_submit()
        for button in self.app.option_buttons:
            self.assertEqual(str(button.cget("state")), "disabled")
        self.assertEqual(str(self.app.submit_button.cget("state")), "disabled")

    def test_submit_without_selection_warns(self):
        with mock.patch("quiz.gui.messagebox.showwarning") as warn:
            self.app.on_submit()
            self.assertTrue(warn.called)
        self.assertEqual(self.app.session.answered_count, 0)

    # ---------------------------------------------------------------- 成绩
    def test_full_round_shows_score_and_accuracy(self):
        for _ in range(len(self.questions)):
            question = self.app.session.current
            self.app.choice_var.set(str(question.answer_index))
            self.app.on_submit()
            self.app.on_next()
        self.app.update()
        self.assertEqual(self.app.prompt_label.cget("text"), "本轮成绩")
        text = self.app.feedback_label.cget("text")
        self.assertIn("得分 {} / {}".format(len(self.questions), len(self.questions)), text)
        self.assertIn("正确率 100.0%", text)

    def test_summary_with_mixed_answers(self):
        wrong_position = 1
        for position in range(len(self.questions)):
            question = self.app.session.current
            if position == wrong_position:
                self.app.choice_var.set(str((question.answer_index + 1) % len(question.options)))
            else:
                self.app.choice_var.set(str(question.answer_index))
            self.app.on_submit()
            self.app.on_next()
        self.app.update()
        text = self.app.feedback_label.cget("text")
        self.assertIn("得分 13 / 14", text)
        self.assertIn("错误 1 题", text)
        self.assertIn("正确率 92.9%", text)

    # ------------------------------------------------------------ 错题复习
    def test_review_mode_with_empty_book_shows_message(self):
        with mock.patch("quiz.gui.messagebox.showinfo") as info:
            self.app.start_review()
            self.assertTrue(info.called)
        self.assertIsNone(self.app.session)

    def test_review_mode_only_wrong_questions_and_removes_correct(self):
        question = self.questions[0]
        bad = (question.answer_index + 1) % len(question.options)
        self.app.choice_var.set(str(bad))
        self.app.on_submit()
        self.app.on_next()

        self.app.start_review()
        self.app.update()
        self.assertEqual(self.app.mode_label.cget("text"), "错题复习模式")
        self.assertEqual(self.app.progress_label.cget("text"), "第 1 题 / 共 1 题")
        self.assertEqual(self.app.prompt_label.cget("text"), question.prompt)

        self.app.choice_var.set(str(question.answer_index))
        self.app.on_submit()
        self.app.update()
        self.assertIn("正确", self.app.feedback_label.cget("text"))
        self.assertEqual(len(self.app.wrong_book), 0)
        self.assertEqual(WrongBook(self.book_path).load().ids(), [])
        self.assertIn("0 题", self.app.wrong_book_label.cget("text"))

    def test_wrong_book_survives_window_restart(self):
        question = self.questions[0]
        bad = (question.answer_index + 1) % len(question.options)
        self.app.choice_var.set(str(bad))
        self.app.on_submit()
        self.app.on_close()  # 模拟用户关掉窗口

        # 重新打开一个窗口（相当于重新启动程序），错题本内容应还在。
        self.app = QuizApp(questions=list(self.questions), wrong_book_path=self.book_path)
        self.app.withdraw()
        self.app.update()
        self.assertEqual(self.app.wrong_book.ids(), [question.qid])
        self.assertIn("1 题", self.app.wrong_book_label.cget("text"))

        self.app.start_review()
        self.app.update()
        self.assertEqual(self.app.mode_label.cget("text"), "错题复习模式")
        self.assertEqual(self.app.progress_label.cget("text"), "第 1 题 / 共 1 题")

    def test_practice_button_restarts_round(self):
        self.app.choice_var.set("0")
        self.app.on_submit()
        self.app.on_next()
        self.app.practice_button.invoke()
        self.app.update()
        self.assertEqual(self.app.progress_label.cget("text"),
                         "第 1 题 / 共 {} 题".format(len(self.questions)))
        self.assertEqual(self.app.mode_label.cget("text"), "练习模式")

    def test_frozen_default_path_beside_exe_is_shown_in_window(self):
        """打包后窗口要显示 exe 所在目录的错题本路径。"""
        exe_dir = self._workdir / "app-dir"
        exe_dir.mkdir()
        frozen_app = self._make_frozen_app(exe_dir, self._workdir / "Roaming", writable=True)
        expected = exe_dir.resolve() / "wrong_book.json"
        self.assertEqual(frozen_app.wrong_book.path, expected)
        self.assertIn("错题本文件：", frozen_app.path_label.cget("text"))
        self.assertIn(str(expected), frozen_app.path_label.cget("text"))

    def test_frozen_fallback_path_is_shown_in_window(self):
        """打包后 exe 目录不可写：窗口要显示真正在用的 %APPDATA% 路径。"""
        exe_dir = self._workdir / "readonly"
        exe_dir.mkdir()
        appdata = self._workdir / "Roaming"
        frozen_app = self._make_frozen_app(exe_dir, appdata, writable=False)
        expected = appdata / "QuizPracticeSystem" / "wrong_book.json"
        self.assertEqual(frozen_app.wrong_book.path, expected)
        self.assertIn(str(expected), frozen_app.path_label.cget("text"))
        # 界面显示的是"实际使用的路径"，不是 exe 旁边的路径。
        self.assertNotIn(str(exe_dir.resolve()), frozen_app.path_label.cget("text"))

    def _make_frozen_app(self, exe_dir, appdata, writable):
        """在模拟的冻结环境里新建一个窗口。"""
        try:
            with mock.patch.object(sys, "frozen", True, create=True), \
                    mock.patch.object(sys, "executable", str(exe_dir / "QuizPracticeSystem.exe")), \
                    mock.patch.dict(os.environ, {"APPDATA": str(appdata)}), \
                    mock.patch("quiz.wrong_book.is_dir_writable", return_value=writable):
                app = QuizApp(questions=list(self.questions), wrong_book_path=None)
        except tk.TclError as exc:  # pragma: no cover - 依赖运行环境
            self.skipTest("当前环境无法创建 tkinter 窗口：{}".format(exc))
        self.addCleanup(self._destroy_app, app)
        app.withdraw()
        app.update()
        return app


if __name__ == "__main__":
    unittest.main()
