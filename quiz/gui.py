"""tkinter 图形界面。

界面结构（自上而下）：
- 顶部：模式标签（练习模式 / 错题复习模式）、进度标签（第几题 / 共几题）
- 中部：题干 + 单选题选项（Radiobutton 单选）
- 反馈区：提交后立即显示「正确 / 错误」，答错时给出正确答案
- 按钮区：提交答案、下一题（最后一题后变为查看成绩）
- 底部：开始练习 / 错题复习、错题本数量与错题本文件位置

一轮结束后，反馈区显示本轮得分与正确率统计。
"""

from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import font as tkfont
from tkinter import messagebox
from typing import List, Optional, Sequence

from .engine import NoQuestionsError, QuizSession, build_practice_session, build_review_session
from .questions import Question, load_questions
from .wrong_book import WrongBook

WINDOW_TITLE = "Quiz & Practice System"
WRAP_LENGTH = 640


class QuizApp(tk.Tk):
    """主窗口。"""

    def __init__(
        self,
        questions: Optional[Sequence[Question]] = None,
        wrong_book_path: Optional[Path | str] = None,
    ) -> None:
        super().__init__()
        self.title(WINDOW_TITLE)
        self.geometry("760x560")
        self.minsize(640, 480)

        self.questions: List[Question] = list(questions) if questions is not None else load_questions()
        self.wrong_book = WrongBook(wrong_book_path).load()
        self.session: Optional[QuizSession] = None

        self._build_widgets()
        self.refresh_wrong_book_info()
        self.start_practice()
        self.protocol("WM_DELETE_WINDOW", self.on_close)

    # ------------------------------------------------------------ 界面搭建
    def _build_widgets(self) -> None:
        base = tkfont.nametofont("TkDefaultFont")
        self.title_font = base.copy()
        self.title_font.configure(size=base.cget("size") + 3, weight="bold")
        self.big_font = base.copy()
        self.big_font.configure(size=base.cget("size") + 2, weight="bold")
        self.small_font = base.copy()
        self.small_font.configure(size=max(base.cget("size") - 1, 8))

        header = tk.Frame(self, padx=16, pady=10)
        header.pack(fill="x")
        self.mode_label = tk.Label(header, text="", font=self.big_font, anchor="w")
        self.mode_label.pack(side="left")
        self.progress_label = tk.Label(header, text="", anchor="e")
        self.progress_label.pack(side="right")

        body = tk.Frame(self, padx=16)
        body.pack(fill="both", expand=True)

        self.prompt_label = tk.Label(
            body,
            text="",
            font=self.title_font,
            wraplength=WRAP_LENGTH,
            justify="left",
            anchor="w",
        )
        self.prompt_label.pack(fill="x", pady=(4, 12))

        self.options_frame = tk.Frame(body)
        self.options_frame.pack(fill="x")
        self.option_buttons: List[tk.Radiobutton] = []
        self.choice_var = tk.StringVar(value="")

        self.feedback_label = tk.Label(
            body,
            text="",
            wraplength=WRAP_LENGTH,
            justify="left",
            anchor="w",
        )
        self.feedback_label.pack(fill="x", pady=(14, 0))

        buttons = tk.Frame(self, padx=16, pady=12)
        buttons.pack(fill="x")
        self.submit_button = tk.Button(buttons, text="提交答案", width=14, command=self.on_submit)
        self.submit_button.pack(side="left")
        self.next_button = tk.Button(buttons, text="下一题", width=14, command=self.on_next)
        self.next_button.pack(side="left", padx=(10, 0))

        footer = tk.Frame(self, padx=16)
        footer.pack(fill="x", side="bottom", pady=(0, 12))
        self.practice_button = tk.Button(footer, text="开始新一轮练习", command=self.start_practice)
        self.practice_button.pack(side="left")
        self.review_button = tk.Button(footer, text="错题复习", command=self.start_review)
        self.review_button.pack(side="left", padx=(10, 0))
        self.wrong_book_label = tk.Label(footer, text="", font=self.small_font, anchor="w")
        self.wrong_book_label.pack(side="left", padx=(14, 0))

        self.path_label = tk.Label(self, text="", font=self.small_font, anchor="w", padx=16)
        self.path_label.pack(fill="x", side="bottom", pady=(0, 8))

    # ------------------------------------------------------------ 流程控制
    def start_practice(self) -> None:
        """开始一轮完整练习。"""
        if not self.questions:
            self._show_message("题库为空，无法开始练习。")
            return
        self.session = build_practice_session(self.questions, self.wrong_book)
        self._render_question()

    def start_review(self) -> None:
        """开始错题复习；错题本为空时给出提示。"""
        self.wrong_book.load()
        try:
            self.session = build_review_session(self.questions, self.wrong_book)
        except NoQuestionsError:
            self.session = None
            self.refresh_wrong_book_info()
            messagebox.showinfo("错题复习", "错题本目前是空的，先去练习吧～", parent=self)
            return
        self._render_question()

    def on_submit(self) -> None:
        """提交当前题，立即给出正误反馈。"""
        session = self.session
        if session is None or session.current is None:
            return
        raw = self.choice_var.get()
        if raw == "":
            messagebox.showwarning("还没选答案", "请先选择一个选项再提交。", parent=self)
            return
        result = session.submit(int(raw))

        for button in self.option_buttons:
            button.configure(state="disabled")
        self.submit_button.configure(state="disabled")

        if result.is_correct:
            self.feedback_label.configure(text="正确！{}".format(self._explain_suffix(result.explanation)), fg="#0a7d20")
        else:
            self.feedback_label.configure(
                text="错误。正确答案是：{}{}".format(
                    result.question.option_label(result.correct_index),
                    self._explain_suffix(result.explanation),
                ),
                fg="#b00020",
            )

        last = session.index + 1 >= session.total
        self.next_button.configure(text="查看成绩" if last else "下一题", state="normal")
        self.refresh_wrong_book_info()

    def on_next(self) -> None:
        """进入下一题；已是最后一题则展示本轮成绩。"""
        session = self.session
        if session is None:
            return
        has_more = session.next_question()
        if has_more:
            self._render_question()
        else:
            self._show_summary()

    def on_close(self) -> None:
        """关窗时兜底保存一次错题本（判分时其实已经即时落盘）。"""
        try:
            if len(self.wrong_book) > 0:
                self.wrong_book.save()
        finally:
            self.destroy()

    # ------------------------------------------------------------ 渲染细节
    def _render_question(self) -> None:
        session = self.session
        if session is None:
            return
        if session.is_finished:
            self._show_summary()
            return
        question = session.current
        assert question is not None

        self.mode_label.configure(text=session.mode_text)
        self.progress_label.configure(text=session.progress_text)
        self.prompt_label.configure(text=question.prompt)
        self.feedback_label.configure(text="", fg="#333333")

        for child in self.options_frame.winfo_children():
            child.destroy()
        self.option_buttons = []
        self.choice_var.set("")
        for index in range(len(question.options)):
            button = tk.Radiobutton(
                self.options_frame,
                text=question.option_label(index),
                value=str(index),
                variable=self.choice_var,
                anchor="w",
                justify="left",
                wraplength=WRAP_LENGTH,
                padx=6,
                pady=3,
                state="normal",
            )
            button.pack(fill="x")
            self.option_buttons.append(button)

        self.submit_button.configure(state="normal")
        self.next_button.configure(text="下一题", state="disabled")
        self.refresh_wrong_book_info()

    def _show_summary(self) -> None:
        session = self.session
        if session is None:
            return
        self.mode_label.configure(text=session.mode_text)
        self.progress_label.configure(text=session.progress_text)
        for child in self.options_frame.winfo_children():
            child.destroy()
        self.option_buttons = []
        self.choice_var.set("")

        summary = session.summary()
        self.prompt_label.configure(text="本轮成绩")
        self.feedback_label.configure(
            text=(
                "本轮结束：得分 {score} / {total}\n"
                "正确 {correct} 题，错误 {wrong} 题\n"
                "正确率 {rate:.1f}%"
            ).format(
                score=summary["score"],
                total=summary["total"],
                correct=summary["correct"],
                wrong=summary["wrong"],
                rate=summary["accuracy"] * 100.0,
            ),
            fg="#123a7a",
        )
        self.submit_button.configure(state="disabled")
        self.next_button.configure(text="下一题", state="disabled")
        self.refresh_wrong_book_info()

    def _show_message(self, text: str) -> None:
        self.prompt_label.configure(text=text)
        self.feedback_label.configure(text="", fg="#333333")
        self.submit_button.configure(state="disabled")
        self.next_button.configure(state="disabled")

    @staticmethod
    def _explain_suffix(explanation: str) -> str:
        return "\n解析：{}".format(explanation) if explanation else ""

    def refresh_wrong_book_info(self) -> None:
        """刷新底部错题本数量与文件路径。"""
        count = len(self.wrong_book)
        self.wrong_book_label.configure(text="错题本：{} 题".format(count))
        path_text = "错题本文件：{}".format(self.wrong_book.path)
        if self.wrong_book.warnings:
            path_text += "  |  提示：{}".format("；".join(self.wrong_book.warnings))
        self.path_label.configure(text=path_text)


def run_app(
    questions: Optional[Sequence[Question]] = None,
    wrong_book_path: Optional[Path | str] = None,
) -> None:
    """创建主窗口并进入事件循环。"""
    app = QuizApp(questions=questions, wrong_book_path=wrong_book_path)
    app.mainloop()
