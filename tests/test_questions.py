"""题库相关测试。"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from quiz.questions import (  # noqa: E402
    Question,
    QuestionError,
    load_questions,
    questions_from_dicts,
    validate_questions,
)


class BuiltinQuestionsTest(unittest.TestCase):
    def setUp(self):
        self.questions = load_questions()

    def test_at_least_twelve_questions(self):
        self.assertGreaterEqual(len(self.questions), 12)
        self.assertEqual(len({q.qid for q in self.questions}), len(self.questions))

    def test_every_question_is_single_choice_with_one_answer(self):
        for question in self.questions:
            with self.subTest(qid=question.qid):
                self.assertGreaterEqual(len(question.options), 2)
                self.assertTrue(question.prompt.strip())
                self.assertTrue(0 <= question.answer_index < len(question.options))
                self.assertEqual(question.answer_text, question.options[question.answer_index])
                others = [
                    text for index, text in enumerate(question.options) if index != question.answer_index
                ]
                self.assertNotIn(question.answer_text, others, "正确选项文本与其他选项重复")
                self.assertEqual(len(set(question.options)), len(question.options))

    def test_all_options_are_non_empty(self):
        for question in self.questions:
            for option in question.options:
                with self.subTest(qid=question.qid, option=option):
                    self.assertTrue(str(option).strip())

    def test_load_questions_returns_independent_copy(self):
        first = load_questions()
        first.clear()
        self.assertGreaterEqual(len(load_questions()), 12)

    def test_option_label_format(self):
        question = self.questions[0]
        self.assertEqual(question.option_label(0), "A. " + question.options[0])
        self.assertEqual(question.option_label(2), "C. " + question.options[2])


class ValidationTest(unittest.TestCase):
    @staticmethod
    def make(**overrides):
        data = {
            "qid": "x1",
            "prompt": "题干",
            "options": ["a", "b", "c"],
            "answer_index": 1,
            "explanation": "",
        }
        data.update(overrides)
        return Question.from_dict(data)

    def test_accepts_valid(self):
        validate_questions([self.make()])

    def test_rejects_empty_bank(self):
        with self.assertRaises(QuestionError):
            validate_questions([])

    def test_rejects_duplicate_ids(self):
        with self.assertRaises(QuestionError):
            validate_questions([self.make(), self.make(prompt="另一题")])

    def test_rejects_out_of_range_answer_index(self):
        with self.assertRaises(QuestionError):
            validate_questions([self.make(answer_index=9)])

    def test_rejects_single_option(self):
        with self.assertRaises(QuestionError):
            validate_questions([self.make(options=["a"], answer_index=0)])

    def test_rejects_blank_option(self):
        with self.assertRaises(QuestionError):
            validate_questions([self.make(options=["a", "  "], answer_index=0)])

    def test_rejects_duplicate_option_text(self):
        with self.assertRaises(QuestionError):
            validate_questions([self.make(options=["a", "a"], answer_index=0)])

    def test_rejects_blank_prompt(self):
        with self.assertRaises(QuestionError):
            validate_questions([self.make(prompt="   ")])

    def test_from_dict_rejects_non_dict(self):
        with self.assertRaises(QuestionError):
            Question.from_dict(["not", "a", "dict"])

    def test_questions_from_dicts_round_trip(self):
        question = self.make()
        rebuilt = questions_from_dicts([question.to_dict()])
        self.assertEqual(rebuilt, [question])


if __name__ == "__main__":
    unittest.main()
