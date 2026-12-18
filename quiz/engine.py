"""答题核心逻辑（与界面完全无关，便于无窗口自检与单元测试）。

一轮（round）的流程：
1. 用一批题目构造 :class:`QuizSession`（练习模式=全部题库；复习模式=错题本中的题）；
2. 对当前题调用 :meth:`QuizSession.submit`，立即得到正误结果；
   答错 -> 写入错题本；复习模式下答对 -> 从错题本移除；
3. 调用 :meth:`QuizSession.next` 进入下一题；
4. 全部做完后 :meth:`QuizSession.summary` 给出本轮得分与正确率。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence

from .questions import Question, validate_questions
from .wrong_book import WrongBook


class QuizStateError(RuntimeError):
    """调用顺序不合法（例如重复提交同一题）。"""


class NoQuestionsError(RuntimeError):
    """没有可以出的题目（例如复习模式但错题本为空）。"""


@dataclass(frozen=True)
class AnswerResult:
    """一次提交的判定结果。"""

    question: Question
    chosen_index: int
    is_correct: bool
    correct_index: int
    correct_text: str
    explanation: str
    added_to_wrong_book: bool
    removed_from_wrong_book: bool

    @property
    def feedback_text(self) -> str:
        """界面/自检直接可读的反馈文本。"""
        if self.is_correct:
            return "回答正确！"
        return "回答错误。正确答案是：{}".format(self.correct_text)


class QuizSession:
    """一轮练习状态机。"""

    def __init__(
        self,
        questions: Sequence[Question],
        wrong_book: Optional[WrongBook] = None,
        review_mode: bool = False,
        persist_every_answer: bool = True,
    ) -> None:
        items = list(questions)
        validate_questions(items)
        self.questions: List[Question] = items
        self.wrong_book = wrong_book if wrong_book is not None else WrongBook()
        self.review_mode = bool(review_mode)
        self.persist_every_answer = bool(persist_every_answer)
        self._index = 0
        self._results: List[AnswerResult] = []

    # ------------------------------------------------------------ 状态查询
    @property
    def total(self) -> int:
        return len(self.questions)

    @property
    def index(self) -> int:
        """当前题目的下标（从 0 开始）。"""
        return min(self._index, self.total)

    @property
    def current(self) -> Optional[Question]:
        """当前题目；一轮结束返回 None。"""
        if self._index >= self.total:
            return None
        return self.questions[self._index]

    @property
    def is_finished(self) -> bool:
        return self._index >= self.total

    @property
    def results(self) -> List[AnswerResult]:
        return list(self._results)

    @property
    def answered_count(self) -> int:
        return len(self._results)

    @property
    def correct_count(self) -> int:
        return sum(1 for item in self._results if item.is_correct)

    @property
    def wrong_count(self) -> int:
        return sum(1 for item in self._results if not item.is_correct)

    @property
    def score(self) -> int:
        """本轮得分 = 答对题数。"""
        return self.correct_count

    @property
    def accuracy(self) -> float:
        """正确率（0.0 ~ 1.0）；没有作答时返回 0.0。"""
        if not self._results:
            return 0.0
        return self.correct_count / len(self._results)

    @property
    def progress_text(self) -> str:
        """进度文本，例如「第 3 题 / 共 14 题」。"""
        if self.is_finished:
            return "已完成 {} 题 / 共 {} 题".format(self.total, self.total)
        return "第 {} 题 / 共 {} 题".format(self._index + 1, self.total)

    @property
    def mode_text(self) -> str:
        return "错题复习模式" if self.review_mode else "练习模式"

    def current_answered(self) -> bool:
        return len(self._results) > self._index

    # ---------------------------------------------------------------- 操作
    def submit(self, chosen_index: int) -> AnswerResult:
        """提交当前题的答案，立即判定并同步错题本。"""
        question = self.current
        if question is None:
            raise QuizStateError("本轮已经结束，没有可提交的题目。")
        if self.current_answered():
            raise QuizStateError("第 {} 题已经提交过了。".format(self._index + 1))
        try:
            chosen = int(chosen_index)
        except (TypeError, ValueError):
            raise ValueError("选项下标必须是整数：{!r}".format(chosen_index))
        if not 0 <= chosen < len(question.options):
            raise ValueError(
                "选项下标 {} 越界（题目 {} 有 {} 个选项）".format(
                    chosen, question.qid, len(question.options)
                )
            )

        is_correct = chosen == question.answer_index
        added = False
        removed = False
        if is_correct:
            if self.review_mode:
                removed = self.wrong_book.remove(question.qid)
        else:
            # 答错：写入错题本（复习模式下再次答错则保留，并累加错误次数）。
            self.wrong_book.add(question.qid)
            added = True

        if self.persist_every_answer and (added or removed):
            self.wrong_book.save()

        result = AnswerResult(
            question=question,
            chosen_index=chosen,
            is_correct=is_correct,
            correct_index=question.answer_index,
            correct_text=question.answer_text,
            explanation=question.explanation,
            added_to_wrong_book=added,
            removed_from_wrong_book=removed,
        )
        self._results.append(result)
        return result

    def next_question(self) -> bool:
        """进入下一题；返回是否还有下一题（False 表示本轮结束）。"""
        if self.current is None:
            return False
        if not self.current_answered():
            raise QuizStateError("当前题还没有提交，不能进入下一题。")
        self._index += 1
        return self._index < self.total

    def summary(self) -> Dict[str, Any]:
        """本轮成绩汇总。"""
        answered = self.answered_count
        return {
            "mode": self.mode_text,
            "review_mode": self.review_mode,
            "total": self.total,
            "answered": answered,
            "correct": self.correct_count,
            "wrong": self.wrong_count,
            "score": self.score,
            "accuracy": self.accuracy,
        }

    def summary_text(self) -> str:
        """给界面/终端显示用的成绩文本。"""
        data = self.summary()
        return "本轮结束：得分 {}/{}，正确 {} 题，错误 {} 题，正确率 {:.1f}%".format(
            data["score"],
            data["total"],
            data["correct"],
            data["wrong"],
            data["accuracy"] * 100.0,
        )


def build_practice_session(
    questions: Sequence[Question], wrong_book: WrongBook
) -> QuizSession:
    """练习模式：使用完整题库。"""
    return QuizSession(questions, wrong_book=wrong_book, review_mode=False)


def build_review_session(
    questions: Sequence[Question], wrong_book: WrongBook
) -> QuizSession:
    """复习模式：只出错题本里的题，按记错顺序；题库中已不存在的 id 会被跳过。"""
    by_id = {question.qid: question for question in questions}
    selected = [by_id[qid] for qid in wrong_book.ids() if qid in by_id]
    if not selected:
        raise NoQuestionsError("错题本是空的，没有可复习的题目。")
    return QuizSession(selected, wrong_book=wrong_book, review_mode=True)
