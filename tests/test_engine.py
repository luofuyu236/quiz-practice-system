"""答题核心逻辑测试（含错题复习与跨次持久化）。"""

import shutil
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from quiz.engine import (  # noqa: E402
    NoQuestionsError,
    QuizStateError,
    build_practice_session,
    build_review_session,
)
from quiz.questions import load_questions  # noqa: E402
from quiz.workdir import create_workdir  # noqa: E402
from quiz.wrong_book import WrongBook  # noqa: E402


def wrong_choice(question):
    """返回一个必然答错的选项下标。"""
    return (question.answer_index + 1) % len(question.options)


class _WorkdirMixin:
    """提供每个测试独立、确认可写的临时目录。"""

    def make_workdir(self, prefix="quiz-test-"):
        workdir = create_workdir(prefix)
        self.addCleanup(shutil.rmtree, workdir, True)
        return workdir


class PracticeModeTest(_WorkdirMixin, unittest.TestCase):
    def setUp(self):
        self._workdir = self.make_workdir()
        self.path = self._workdir / "wrong_book.json"
        self.questions = load_questions()
        self.book = WrongBook(self.path).load()
        self.session = build_practice_session(self.questions, self.book)

    def test_initial_state(self):
        self.assertEqual(self.session.total, len(self.questions))
        self.assertEqual(self.session.index, 0)
        self.assertEqual(self.session.mode_text, "练习模式")
        self.assertFalse(self.session.review_mode)
        self.assertFalse(self.session.is_finished)
        self.assertEqual(self.session.current, self.questions[0])
        self.assertEqual(
            self.session.progress_text,
            "第 1 题 / 共 {} 题".format(len(self.questions)),
        )

    def test_correct_answer_does_not_write_wrong_book(self):
        question = self.session.current
        result = self.session.submit(question.answer_index)
        self.assertTrue(result.is_correct)
        self.assertFalse(result.added_to_wrong_book)
        self.assertFalse(result.removed_from_wrong_book)
        self.assertEqual(result.correct_text, question.answer_text)
        self.assertIn("正确", result.feedback_text)
        self.assertEqual(len(self.book), 0)
        self.assertFalse(self.path.exists(), "答对不应写错题本文件")

    def test_wrong_answer_writes_json_wrong_book(self):
        question = self.session.current
        result = self.session.submit(wrong_choice(question))
        self.assertFalse(result.is_correct)
        self.assertTrue(result.added_to_wrong_book)
        self.assertIn("正确答案", result.feedback_text)
        self.assertIn(result.correct_text, result.feedback_text)
        self.assertTrue(self.path.exists())
        self.assertEqual(self.book.ids(), [question.qid])
        self.assertEqual(WrongBook(self.path).load().ids(), [question.qid])

    def test_duplicate_submit_is_rejected(self):
        self.session.submit(0)
        with self.assertRaises(QuizStateError):
            self.session.submit(1)

    def test_next_before_submit_is_rejected(self):
        with self.assertRaises(QuizStateError):
            self.session.next_question()

    def test_submit_after_finish_is_rejected(self):
        for _ in range(self.session.total):
            question = self.session.current
            self.session.submit(question.answer_index)
            self.session.next_question()
        self.assertTrue(self.session.is_finished)
        self.assertIsNone(self.session.current)
        with self.assertRaises(QuizStateError):
            self.session.submit(0)
        self.assertFalse(self.session.next_question())

    def test_choice_index_validation(self):
        with self.assertRaises(ValueError):
            self.session.submit(99)
        with self.assertRaises(ValueError):
            self.session.submit(-1)
        with self.assertRaises(ValueError):
            self.session.submit("不是数字")
        self.assertEqual(self.session.answered_count, 0)

    def test_full_round_summary_counts_and_accuracy(self):
        wrong_positions = {0, 2, 4}
        for position in range(self.session.total):
            question = self.session.current
            choice = wrong_choice(question) if position in wrong_positions else question.answer_index
            self.session.submit(choice)
            self.session.next_question()

        summary = self.session.summary()
        expected_correct = self.session.total - len(wrong_positions)
        self.assertEqual(summary["total"], self.session.total)
        self.assertEqual(summary["answered"], self.session.total)
        self.assertEqual(summary["correct"], expected_correct)
        self.assertEqual(summary["wrong"], len(wrong_positions))
        self.assertEqual(summary["score"], expected_correct)
        self.assertAlmostEqual(summary["accuracy"], expected_correct / self.session.total)
        self.assertIn("得分", self.session.summary_text())
        self.assertIn("正确率", self.session.summary_text())
        self.assertEqual(len(self.book), len(wrong_positions))

    def test_accuracy_is_zero_before_any_answer(self):
        self.assertEqual(self.session.accuracy, 0.0)
        self.assertEqual(self.session.score, 0)


class ReviewModeTest(_WorkdirMixin, unittest.TestCase):
    def setUp(self):
        self._workdir = self.make_workdir()
        self.path = self._workdir / "wrong_book.json"
        self.questions = load_questions()
        self.book = WrongBook(self.path).load()
        self.session = build_practice_session(self.questions, self.book)

    def make_wrong(self, count):
        """练习时故意答错前 count 题，返回这些题的 id。"""
        ids = []
        for _ in range(count):
            question = self.session.current
            ids.append(question.qid)
            self.session.submit(wrong_choice(question))
            self.session.next_question()
        return ids

    def test_review_only_contains_wrong_questions(self):
        wrong_ids = self.make_wrong(3)
        review = build_review_session(self.questions, self.book)
        self.assertTrue(review.review_mode)
        self.assertEqual(review.mode_text, "错题复习模式")
        self.assertEqual([q.qid for q in review.questions], wrong_ids)
        self.assertEqual(review.total, 3)

    def test_review_correct_removes_from_wrong_book(self):
        wrong_ids = self.make_wrong(2)
        review = build_review_session(self.questions, self.book)
        first = review.current
        result = review.submit(first.answer_index)
        self.assertTrue(result.is_correct)
        self.assertTrue(result.removed_from_wrong_book)
        self.assertNotIn(first.qid, self.book)
        self.assertEqual(self.book.ids(), wrong_ids[1:])

    def test_review_wrong_keeps_question_and_counts(self):
        self.make_wrong(1)
        review = build_review_session(self.questions, self.book)
        question = review.current
        result = review.submit(wrong_choice(question))
        self.assertFalse(result.is_correct)
        self.assertIn(question.qid, self.book)
        self.assertEqual(self.book.wrong_count_of(question.qid), 2)

    def test_review_result_is_persisted_immediately(self):
        self.make_wrong(2)
        review = build_review_session(self.questions, self.book)
        review.submit(review.current.answer_index)
        reloaded = WrongBook(self.path).load()
        self.assertEqual(reloaded.ids(), self.book.ids())
        self.assertEqual(len(reloaded), 1)

    def test_review_with_empty_book_raises(self):
        with self.assertRaises(NoQuestionsError):
            build_review_session(self.questions, self.book)

    def test_review_skips_ids_missing_from_bank(self):
        self.make_wrong(1)
        self.book.add("ghost-question")
        self.book.save()
        review = build_review_session(self.questions, self.book)
        self.assertEqual([q.qid for q in review.questions], self.book.ids()[:1])

    def test_review_summary_uses_wrong_book_size_as_total(self):
        self.make_wrong(3)
        review = build_review_session(self.questions, self.book)
        for _ in range(3):
            question = review.current
            review.submit(question.answer_index)
            review.next_question()
        summary = review.summary()
        self.assertEqual(summary["total"], 3)
        self.assertEqual(summary["correct"], 3)
        self.assertEqual(summary["accuracy"], 1.0)
        self.assertEqual(len(self.book), 0, "全部答对后错题本应清空")


class PersistenceAcrossRunsTest(_WorkdirMixin, unittest.TestCase):
    def setUp(self):
        self._workdir = self.make_workdir()
        self.path = self._workdir / "wrong_book.json"
        self.questions = load_questions()

    def test_wrong_book_survives_restart(self):
        # 第一次“启动”：练习并答错 2 题。
        first_book = WrongBook(self.path).load()
        session = build_practice_session(self.questions, first_book)
        wrong_ids = []
        for _ in range(2):
            question = session.current
            wrong_ids.append(question.qid)
            session.submit(wrong_choice(question))
            session.next_question()

        # 第二次“启动”：完全重新构造错题本与复习会话。
        second_book = WrongBook(self.path).load()
        self.assertEqual(second_book.ids(), wrong_ids)
        review = build_review_session(self.questions, second_book)
        self.assertEqual(review.total, 2)

        # 复习答对一题后移除，再“重启”确认移除也持久化了。
        review.submit(review.current.answer_index)
        review.next_question()
        third_book = WrongBook(self.path).load()
        self.assertEqual(third_book.ids(), wrong_ids[1:])
        self.assertEqual(len(third_book), 1)


if __name__ == "__main__":
    unittest.main()
