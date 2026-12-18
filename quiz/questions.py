"""内置单选题题库。

题库随程序分发，不依赖任何外部资源/网络。每道题都是「多选一、且只有一个
正确答案」的单选题：``options`` 至少有 2 个候选项，``answer_index`` 指向唯一
的正确选项。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Sequence, Tuple


class QuestionError(ValueError):
    """题库数据不合法时抛出。"""


@dataclass(frozen=True)
class Question:
    """一道单选题。"""

    qid: str
    prompt: str
    options: Tuple[str, ...]
    answer_index: int
    explanation: str = ""

    @property
    def answer_text(self) -> str:
        """正确选项的文本。"""
        return self.options[self.answer_index]

    def option_label(self, index: int) -> str:
        """把选项序号渲染成 `A. 文本` 的形式。"""
        return "{}. {}".format(chr(ord("A") + index), self.options[index])

    def to_dict(self) -> Dict[str, Any]:
        return {
            "qid": self.qid,
            "prompt": self.prompt,
            "options": list(self.options),
            "answer_index": self.answer_index,
            "explanation": self.explanation,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Question":
        if not isinstance(data, dict):
            raise QuestionError("题目必须是 JSON 对象: {!r}".format(data))
        qid = str(data.get("qid", "")).strip()
        prompt = str(data.get("prompt", "")).strip()
        raw_options = data.get("options", [])
        if not isinstance(raw_options, (list, tuple)):
            raise QuestionError("题目 {} 的 options 必须是列表".format(qid or "?"))
        options = tuple(str(item) for item in raw_options)
        try:
            answer_index = int(data.get("answer_index", -1))
        except (TypeError, ValueError):
            raise QuestionError("题目 {} 的 answer_index 不是整数".format(qid or "?"))
        return cls(
            qid=qid,
            prompt=prompt,
            options=options,
            answer_index=answer_index,
            explanation=str(data.get("explanation", "")),
        )


#: 内置题库（14 道单选题，≥ 12 道）。
QUESTIONS: Tuple[Question, ...] = (
    Question(
        qid="q01",
        prompt="Python 中用来向屏幕输出内容的函数是哪一个？",
        options=("print", "echo", "console.log", "write"),
        answer_index=0,
        explanation="print() 是 Python 的内置输出函数。",
    ),
    Question(
        qid="q02",
        prompt="下列哪个是合法的 Python 变量名？",
        options=("2name", "my-name", "_score", "class"),
        answer_index=2,
        explanation="变量名不能以数字开头、不能含减号，也不能使用关键字 class。",
    ),
    Question(
        qid="q03",
        prompt='表达式 len("hello") 的结果是什么？',
        options=("4", "5", "6", "抛出异常"),
        answer_index=1,
        explanation='"hello" 有 5 个字符，因此 len 返回 5。',
    ),
    Question(
        qid="q04",
        prompt="Python 中表示整除（向下取整）的运算符是哪一个？",
        options=("/", "//", "%", "**"),
        answer_index=1,
        explanation="// 是整除运算符，% 取余，** 是幂运算。",
    ),
    Question(
        qid="q05",
        prompt="已知 lst = [1, 2, 3]，则 lst[-1] 的值是多少？",
        options=("1", "2", "3", "抛出 IndexError"),
        answer_index=2,
        explanation="下标 -1 表示最后一个元素，即 3。",
    ),
    Question(
        qid="q06",
        prompt="Python 中定义函数使用哪个关键字？",
        options=("func", "def", "function", "define"),
        answer_index=1,
        explanation="Python 用 def 定义函数，例如 def f(): ...。",
    ),
    Question(
        qid="q07",
        prompt="Python 中字符串对应的内置类型名是什么？",
        options=("str", "string", "char", "text"),
        answer_index=0,
        explanation="字符串的类型是 str，例如 type('a') is str。",
    ),
    Question(
        qid="q08",
        prompt="表达式 2 ** 3 的值是多少？",
        options=("6", "8", "9", "5"),
        answer_index=1,
        explanation="** 是幂运算，2 的 3 次方等于 8。",
    ),
    Question(
        qid="q09",
        prompt="下列哪一项是字典（dict）的字面量写法？",
        options=("[1, 2]", "(1, 2)", '{"a": 1}', "{1, 2}"),
        answer_index=2,
        explanation='字典是键值对，写成 {"键": 值}；[1, 2] 是列表，{1, 2} 是集合。',
    ),
    Question(
        qid="q10",
        prompt="从键盘读取用户输入使用哪个内置函数？",
        options=("input()", "read()", "scan()", "get()"),
        answer_index=0,
        explanation="input() 读取一行输入并返回字符串。",
    ),
    Question(
        qid="q11",
        prompt="语句 for i in range(3): 的循环体会执行几次？",
        options=("2 次", "3 次", "4 次", "无限次"),
        answer_index=1,
        explanation="range(3) 产生 0、1、2，共 3 个值。",
    ),
    Question(
        qid="q12",
        prompt="判断两个值是否相等，应使用哪个运算符？",
        options=("=", "==", "!=", "is not"),
        answer_index=1,
        explanation="= 是赋值，== 才是相等比较。",
    ),
    Question(
        qid="q13",
        prompt="Python 中处理异常使用哪一组关键字？",
        options=("try / except", "if / else", "do / catch", "switch / case"),
        answer_index=0,
        explanation="用 try 包裹可能出错的代码，用 except 捕获异常。",
    ),
    Question(
        qid="q14",
        prompt="下列哪个模块属于 Python 标准库（无需安装即可使用）？",
        options=("tkinter", "numpy", "pandas", "flask"),
        answer_index=0,
        explanation="tkinter 随 Python 一起分发；其余需要第三方安装。",
    ),
)


def validate_questions(questions: Sequence[Question]) -> None:
    """校验题库：非空、id 唯一、每道题单选且只有一个正确答案。"""
    if not questions:
        raise QuestionError("题库为空")
    seen = set()
    for question in questions:
        if not isinstance(question, Question):
            raise QuestionError("题库中存在非 Question 元素: {!r}".format(question))
        if not question.qid:
            raise QuestionError("存在缺少 qid 的题目")
        if question.qid in seen:
            raise QuestionError("题目 id 重复: {}".format(question.qid))
        seen.add(question.qid)
        if not question.prompt.strip():
            raise QuestionError("题目 {} 的题干为空".format(question.qid))
        if len(question.options) < 2:
            raise QuestionError("题目 {} 至少需要 2 个选项".format(question.qid))
        for option in question.options:
            if not str(option).strip():
                raise QuestionError("题目 {} 存在空选项".format(question.qid))
        if len(set(question.options)) != len(question.options):
            raise QuestionError("题目 {} 存在重复选项".format(question.qid))
        if not 0 <= question.answer_index < len(question.options):
            raise QuestionError(
                "题目 {} 的 answer_index={} 越界（选项数 {}）".format(
                    question.qid, question.answer_index, len(question.options)
                )
            )


def load_questions() -> List[Question]:
    """返回内置题库的副本，并先做一次完整性校验。"""
    items = list(QUESTIONS)
    validate_questions(items)
    return items


def questions_from_dicts(rows: Iterable[Dict[str, Any]]) -> List[Question]:
    """从字典列表构造题目并校验（供自检/测试使用）。"""
    items = [Question.from_dict(row) for row in rows]
    validate_questions(items)
    return items
