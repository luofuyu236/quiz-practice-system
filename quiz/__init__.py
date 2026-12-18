"""Quiz & Practice System —— 本地桌面版单选题练习程序。

模块划分：
- quiz.questions : 内置题库与数据校验
- quiz.wrong_book: 错题本的本地 JSON 持久化
- quiz.engine    : 与界面无关的答题核心逻辑
- quiz.selftest  : `python main.py --selftest` 使用的无界面自检
- quiz.gui       : tkinter 图形界面

仅使用 Python 标准库，不做任何网络访问。
"""

__version__ = "1.0.0"
