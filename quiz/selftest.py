"""无窗口自检：对应 `python main.py --selftest`。

自检不开 tkinter 窗口，只跑核心流程（题库校验、练习轮判分、错题本写入与
持久化、复习模式增删、边界情况）、并对源码做两项静态检查（仅标准库、无网络
调用）。全部通过返回 0，任一失败返回 1。

所有自检都在临时目录里进行，不会污染真实的错题本文件。
"""

from __future__ import annotations

import ast
import json
import sys
from pathlib import Path
from typing import List, Optional, Sequence, TextIO

from .engine import (
    NoQuestionsError,
    QuizStateError,
    build_practice_session,
    build_review_session,
)
from .questions import load_questions, validate_questions
from .workdir import temporary_workdir
from .wrong_book import WrongBook

PACKAGE_DIR = Path(__file__).resolve().parent
PROJECT_DIR = PACKAGE_DIR.parent

#: 需要扫描的源码文件（相对项目根）。
SCANNED_FILES: Sequence[Path] = [PROJECT_DIR / "main.py"] + sorted(PACKAGE_DIR.glob("*.py"))

#: 一旦被导入就意味着可能联网的模块名。
#: 标记文本在运行时拼接而成，这样扫描源码时不会把本文件的词表本身当成命中。
_NETWORK_MODULES = (
    "requests",
    "urllib",
    "socket",
    "http",
    "httpx",
    "aiohttp",
    "ftplib",
    "smtplib",
    "telnetlib",
    "webbrowser",
)


def _network_markers() -> Sequence[str]:
    markers = ["import " + name for name in _NETWORK_MODULES]
    markers += ["from " + name for name in _NETWORK_MODULES]
    markers += ["url" + "open", "socket." + "socket"]
    return tuple(markers)


#: 本项目允许出现的本地模块前缀。
LOCAL_MODULES = ("quiz",)


class _Report:
    """把每条检查的结论汇总成可读输出。"""

    def __init__(self, stream: TextIO) -> None:
        self.stream = stream
        self.checks = 0
        self.failures: List[str] = []

    def say(self, message: str = "") -> None:
        print(message, file=self.stream)

    def section(self, title: str) -> None:
        self.say("")
        self.say(title)

    def check(self, name: str, condition: bool, detail: str = "") -> bool:
        self.checks += 1
        if condition:
            self.say("  [OK]   {}".format(name))
        else:
            self.say("  [FAIL] {}{}".format(name, "  <- " + detail if detail else ""))
            self.failures.append(name)
        return bool(condition)


def _scan_imports() -> List[str]:
    """返回源码里出现过的顶层被导入模块名。"""
    modules = set()
    for path in SCANNED_FILES:
        if not path.exists():
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    modules.add(alias.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom):
                if node.level == 0 and node.module:
                    modules.add(node.module.split(".")[0])
    return sorted(modules)


def _scan_network_markers() -> List[str]:
    """返回命中的网络调用标记（源码文本级扫描）。"""
    hits = []
    for path in SCANNED_FILES:
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8")
        for marker in _network_markers():
            if marker in text:
                hits.append("{}: {!r}".format(path.name, marker))
    return hits


def run_selftest(stream: Optional[TextIO] = None) -> int:
    """执行自检并打印可读结果，返回进程退出码。"""
    out = stream if stream is not None else sys.stdout
    report = _Report(out)

    report.say("=" * 68)
    report.say("Quiz & Practice System —— 自检（--selftest，不打开窗口）")
    report.say("Python {}".format(sys.version.split()[0]))
    report.say("=" * 68)

    report.section("[1/7] 题库")
    questions = load_questions()
    report.check("题库加载成功", len(questions) > 0, "题库为空")
    report.check(
        "内置题库不少于 12 道单选题",
        len(questions) >= 12,
        "实际 {} 道".format(len(questions)),
    )
    report.check(
        "每题选项数 >= 2 且 answer_index 合法",
        all(len(q.options) >= 2 and 0 <= q.answer_index < len(q.options) for q in questions),
    )
    report.check(
        "每题只有一个正确答案（正确选项文本与其他选项不重复）",
        all(
            q.options[q.answer_index] not in {
                text for j, text in enumerate(q.options) if j != q.answer_index
            }
            for q in questions
        ),
    )
    try:
        validate_questions(questions)
        report.check("题库校验器无异常", True)
    except Exception as exc:  # pragma: no cover - 校验器自身出错
        report.check("题库校验器无异常", False, repr(exc))
    out.flush()

    with temporary_workdir("quiz-selftest-") as tmp_dir:
        book_path = Path(tmp_dir) / "wrong_book.json"

        # ---------------------------------------------------------- 练习轮
        report.section("[2/7] 练习模式一轮（14 题中故意答错 3 题）")
        book = WrongBook(book_path).load()
        session = build_practice_session(questions, book)
        report.check("一轮题目数等于题库数量", session.total == len(questions))
        report.check("初始进度文本", session.progress_text.startswith("第 1 题 / 共"), session.progress_text)

        wrong_positions = {0, 3, 6}
        expected_wrong_ids = []
        for position in range(session.total):
            question = session.current
            if question is None:
                break
            if position in wrong_positions:
                choice = (question.answer_index + 1) % len(question.options)
                expected_wrong_ids.append(question.qid)
            else:
                choice = question.answer_index
            before_progress = session.progress_text
            result = session.submit(choice)
            if position == 0:
                report.check("提交后立即得到正误反馈", bool(result.feedback_text), result.feedback_text)
            if position in wrong_positions:
                report.check(
                    "第 {} 题判定为答错".format(position + 1),
                    not result.is_correct,
                    result.feedback_text,
                )
                report.check(
                    "答错反馈给出正确答案文本",
                    result.correct_text in result.feedback_text,
                    result.feedback_text,
                )
            else:
                report.check("第 {} 题判定为答对".format(position + 1), result.is_correct)
            report.check(
                "提交后进度未提前跳题",
                session.progress_text == before_progress,
                session.progress_text,
            )
            session.next_question()

        report.check("一轮结束状态正确", session.is_finished)
        summary = session.summary()
        report.say(
            "        结果：{} | 得分 {}/{}，正确率 {:.1f}%".format(
                session.summary_text(), summary["score"], summary["total"], summary["accuracy"] * 100
            )
        )
        expected_correct = len(questions) - len(expected_wrong_ids)
        report.check("得分 = 答对题数", session.score == expected_correct,
                     "score={} expected={}".format(session.score, expected_correct))
        report.check("答错题数 = 3", session.wrong_count == 3, str(session.wrong_count))
        report.check("一轮结束后显示得分与正确率",
                     summary["score"] == expected_correct and abs(summary["accuracy"] - expected_correct / len(questions)) < 1e-9)

        # ------------------------------------------------------ 错题本写入
        report.section("[3/7] 错题本写入（答错写入 / 答对不写入）")
        report.check("错题本文件已生成", book_path.exists(), str(book_path))
        report.check("错题本记录了 3 道错题", book.ids() == expected_wrong_ids,
                     "ids={} expected={}".format(book.ids(), expected_wrong_ids))
        report.check(
            "答对的题没有写入错题本",
            not any(book.contains(q.qid) for q in questions if q.qid not in expected_wrong_ids),
        )
        raw = json.loads(book_path.read_text(encoding="utf-8"))
        report.check("错题本文件是合法 JSON", isinstance(raw, dict) and "items" in raw)
        report.check(
            "错题本记录含 qid/wrong_count/last_wrong_at",
            all(set(item) >= {"qid", "wrong_count", "last_wrong_at"} for item in raw["items"]),
        )

        # -------------------------------------------------------- 持久化
        report.section("[4/7] 跨进程持久化（重新加载同一个文件）")
        reloaded = WrongBook(book_path).load()
        report.check("重新加载后错题本内容一致", reloaded.ids() == book.ids(),
                     "{} != {}".format(reloaded.ids(), book.ids()))
        report.check("重新加载后每题错误次数一致",
                     [e["wrong_count"] for e in reloaded.entries()] == [e["wrong_count"] for e in book.entries()])
        report.check("重新加载没有产生告警", reloaded.warnings == [], str(reloaded.warnings))

        # ------------------------------------------------------ 复习模式
        report.section("[5/7] 错题复习模式（只出错题；答对移除，答错保留）")
        review_session = build_review_session(load_questions(), reloaded)
        report.check("复习模式只出错题本中的题", review_session.total == len(expected_wrong_ids),
                     "total={}".format(review_session.total))
        report.check("复习模式标记正确", review_session.review_mode)
        review_order = [q.qid for q in review_session.questions]
        report.check("复习出题顺序与错题本一致", review_order == expected_wrong_ids, str(review_order))

        outcomes = ["correct", "wrong", "correct"]  # 第 1 题答对 -> 移除；第 2 题答错 -> 保留
        for index, outcome in enumerate(outcomes):
            question = review_session.current
            assert question is not None
            if outcome == "correct":
                result = review_session.submit(question.answer_index)
                report.check("复习第 {} 题答对 -> 移出错题本".format(index + 1),
                             result.is_correct and result.removed_from_wrong_book
                             and not reloaded.contains(question.qid))
            else:
                bad_choice = (question.answer_index + 1) % len(question.options)
                result = review_session.submit(bad_choice)
                report.check("复习第 {} 题答错 -> 保留在错题本".format(index + 1),
                             (not result.is_correct) and reloaded.contains(question.qid))
            review_session.next_question()

        remaining = reloaded.ids()
        report.check("复习结束后错题本只剩答错的那题",
                     remaining == [expected_wrong_ids[1]], str(remaining))
        report.check("复习中再次答错会累加错误次数",
                     reloaded.wrong_count_of(expected_wrong_ids[1]) == 2,
                     str(reloaded.wrong_count_of(expected_wrong_ids[1])))
        report.check("复习模式也能给出本轮成绩", review_session.summary()["correct"] == 2,
                     str(review_session.summary()))
        report.check("复习结果已即时落盘",
                     WrongBook(book_path).load().ids() == remaining)

        # -------------------------------------------------------- 边界
        report.section("[6/7] 边界情况")
        empty_book = WrongBook(Path(tmp_dir) / "empty_book.json").load()
        try:
            build_review_session(questions, empty_book)
            report.check("空错题本进入复习模式应报错", False, "没有抛出 NoQuestionsError")
        except NoQuestionsError:
            report.check("空错题本进入复习模式给出友好错误", True)

        fresh = WrongBook(Path(tmp_dir) / "fresh_book.json").load()
        edge_session = build_practice_session(questions, fresh)
        try:
            edge_session.submit(99)
            report.check("越界选项应被拒绝", False, "没有抛出 ValueError")
        except ValueError:
            report.check("越界选项被拒绝", True)
        edge_session.submit(0)
        try:
            edge_session.submit(0)
            report.check("重复提交同一题应报错", False, "没有抛出 QuizStateError")
        except QuizStateError:
            report.check("重复提交同一题被拒绝", True)
        try:
            build_practice_session(questions, WrongBook(Path(tmp_dir) / "x.json")).next_question()
            report.check("未提交就跳下一题应报错", False, "没有抛出 QuizStateError")
        except QuizStateError:
            report.check("未提交就跳下一题被拒绝", True)

    # ------------------------------------------------------ 静态检查
    report.section("[7/7] 静态检查（仅标准库 / 零网络）")
    modules = _scan_imports()
    stdlib = set(getattr(sys, "stdlib_module_names", ()))
    third_party = [
        name for name in modules
        if name not in stdlib and not name.startswith(LOCAL_MODULES)
    ]
    report.say("        扫描文件：{}".format(", ".join(p.name for p in SCANNED_FILES if p.exists())))
    report.say("        导入的顶层模块：{}".format(", ".join(modules) if modules else "（无）"))
    report.check("只导入 Python 标准库与本项目包", not third_party, "第三方模块：{}".format(third_party))
    network_hits = _scan_network_markers()
    report.check("源码中没有任何网络调用标记", not network_hits, str(network_hits))

    try:
        import tkinter  # noqa: F401

        report.check("tkinter 可导入（仅导入，不创建窗口）", True)
    except Exception as exc:  # pragma: no cover - 依赖环境
        report.check("tkinter 可导入（仅导入，不创建窗口）", False, repr(exc))

    report.say("")
    report.say("=" * 68)
    if report.failures:
        report.say("自检结果：失败 {} / {} 项检查".format(len(report.failures), report.checks))
        for name in report.failures:
            report.say("  - {}".format(name))
        report.say("=" * 68)
        out.flush()
        return 1
    report.say("自检结果：全部通过（{} 项检查）".format(report.checks))
    report.say("=" * 68)
    out.flush()
    return 0
