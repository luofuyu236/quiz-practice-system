# 开发说明（增量开发指南）

> 面向后续改动这份代码的人（包括未来的我）。所有内容基于实际代码，不是设计意图的复述。
> 读完之后你应该能：加题、改错题规则、加界面、加一种新的本地持久化，而不会踩到已知的坑。

---

## 0. 一分钟速览

```powershell
cd quiz-practice-system
python main.py                 # 开窗
python main.py --selftest      # 不开窗跑 68 项自检，退出码即结论
python -m unittest discover -s tests -v   # 63 个用例
```

**三条红线**（破坏任何一条都会被 `--selftest` 的静态检查或评审打回）：

1. **纯 Python 标准库**，不引入任何第三方包；
2. **零网络**：无 HTTP / socket / 云端 / 遥测；
3. **界面与逻辑分离**：`quiz/engine.py` 不许 import tkinter。

环境（已验证）：Python 3.12.5，tkinter / Tk 8.6。无需 venv、无需 pip install。

---

## 1. 模块地图与依赖方向

```
main.py                 入口：解析参数，二选一走 --selftest 或 GUI
  │
  ├─> quiz/selftest.py  自检（7 段、68 项），纯逻辑，不建窗口
  │     └─> quiz/workdir.py
  │
  └─> quiz/gui.py       tkinter 界面（唯一 import tkinter 的模块）
        │
        └─> quiz/engine.py        答题状态机（与界面完全无关）
              ├─> quiz/questions.py   题库 + 校验
              └─> quiz/wrong_book.py  错题本持久化
```

**依赖是单向的**：`gui → engine → (questions, wrong_book)`。

- `engine.py` **不 import tkinter** —— 这是 `--selftest` 和单元测试能在无窗口环境跑完整业务流程的前提。**改代码时不要打破它。**
- 业务判定一律放 `engine.py`，`gui.py` 只负责「把 session 的状态画出来」和「把用户操作转发给 session」。`gui.py` 里出现 `if is_correct` 之外的判分逻辑，就是放错地方了。

| 文件 | 行数 | 职责 |
| --- | --- | --- |
| `main.py` | 60 | argparse、`sys.path` 注入、分发 |
| `quiz/questions.py` | 213 | `Question` 类型、14 道内置题、题库校验 |
| `quiz/engine.py` | 227 | `QuizSession` 状态机、`AnswerResult`、会话工厂 |
| `quiz/wrong_book.py` | 235 | 错题本读写、原子落盘、损坏隔离 |
| `quiz/gui.py` | 281 | `QuizApp(tk.Tk)`、`run_app()` |
| `quiz/selftest.py` | 335 | `run_selftest()` + 源码静态扫描 |
| `quiz/workdir.py` | 64 | 可写临时目录兼容层 |

---

## 2. 核心数据结构

### `Question`（`questions.py:18`，frozen dataclass）

```python
Question(
    qid: str,             # 唯一 id，题库校验会查重
    prompt: str,          # 题干
    options: Tuple[str, ...],   # 注意是 tuple，不是 list
    answer_index: int,    # 唯一正确选项的下标
    explanation: str = "",      # 解析，可为空
)
```

便捷方法：`answer_text`（正确选项文本）、`option_label(i)` → `"A. xxx"`、`to_dict()` / `from_dict()`。

### `AnswerResult`（`engine.py:28`，frozen dataclass）

`submit()` 的返回值，字段：`question` / `chosen_index` / `is_correct` / `correct_index` / `correct_text` / `explanation` / `added_to_wrong_book` / `removed_from_wrong_book`，另有 `feedback_text` 属性直接给界面用。

### 错题本记录

`{"qid": str, "wrong_count": int, "last_wrong_at": str}`，**列表顺序 = 首次记错顺序 = 复习出题顺序**。

---

## 3. 核心 API 速查

### 题库（`quiz.questions`）

| API | 说明 |
| --- | --- |
| `QUESTIONS: Tuple[Question, ...]` | 内置 14 道题（`questions.py:70`） |
| `load_questions() -> List[Question]` | **首选入口**，返回副本并校验 |
| `validate_questions(seq) -> None` | 不合法抛 `QuestionError` |
| `questions_from_dicts(rows) -> List[Question]` | 从字典列表构造，供 JSON 题库使用 |
| `Question.from_dict(d)` / `.to_dict()` | 单个题目的序列化 |

`validate_questions` 会检查：非空、`qid` 唯一非空、题干非空、选项 ≥2 且非空不重复、`answer_index` 在范围内。

### 会话（`quiz.engine`）

```python
QuizSession(questions, wrong_book=None, review_mode=False, persist_every_answer=True)
build_practice_session(questions, wrong_book) -> QuizSession   # 全部题库
build_review_session(questions, wrong_book)  -> QuizSession   # 只出错题；空错题本抛 NoQuestionsError
```

**只读属性**：`total` / `index` / `current`（结束为 `None`）/ `is_finished` / `results` /
`answered_count` / `correct_count` / `wrong_count` / `score` / `accuracy` / `progress_text` / `mode_text`，
方法 `current_answered() -> bool`。

**操作**：`submit(chosen_index) -> AnswerResult`、`next_question() -> bool`、
`summary() -> dict`、`summary_text() -> str`。

异常：`QuizStateError`（调用顺序错，例如重复提交 / 未提交就跳题）、`NoQuestionsError`、`ValueError`（下标非整数或越界）。

### 错题本（`quiz.wrong_book`）

| API | 说明 |
| --- | --- |
| `WrongBook(path=None)` | 不传路径则走 `default_path()` |
| `.load()` | 从磁盘读，**返回 self**（可链式）；文件不存在 = 空错题本，不报错 |
| `.save() -> Path` | 原子写（临时文件 + `os.replace`） |
| `.add(qid) -> bool` | 记入；返回是否首次 |
| `.remove(qid) -> bool` | 移出；返回是否真的移了 |
| `.contains(qid)` / `.ids()` / `.wrong_count_of(qid)` / `.entries()` / `.clear()` / `len()` | 查询 |
| `.warnings: List[str]` | 加载时的问题（如文件损坏），界面底部会显示 |
| `load_wrong_book(path)` / `default_path()` / `wrong_book_path_hint(path)` | 便捷函数 |

### 界面（`quiz.gui`）

`run_app(questions=None, wrong_book_path=None) -> None`：建窗 + `mainloop()`，入口只用这个。

`QuizApp` 的公开方法：`start_practice()` / `start_review()` / `on_submit()` / `on_next()` /
`on_close()` / `refresh_wrong_book_info()`。其余 `_` 开头的是渲染细节。

---

## 4. `QuizSession` 的状态约束

一轮的合法顺序是**严格交替**的：

```
submit(i) → next_question() → submit(i) → next_question() → ... → is_finished
```

- 同一题**不能提交两次**（`QuizStateError`）；
- **没提交就不能 `next_question()`**（`QuizStateError`）；
- `submit` 之后 `progress_text` **不会**提前跳题（自检专门查了这一点）；
- 结束条件是 `is_finished`，此时 `current is None`。

**踩坑点**：`current` 在结束后是 `None`，界面里所有对 `session.current` 的访问都要先判空（`gui.py:138` 就是这么写的）。

---

## 5. 错题本：路径优先级与文件格式

### 路径解析（`wrong_book.py:27` `default_path()`）

优先级从高到低：

1. 命令行 `python main.py --wrong-book PATH`
2. 环境变量 `QUIZ_WRONG_BOOK`
3. 默认：**`<项目根>/wrong_book.json`**（`DEFAULT_WRONG_BOOK_PATH`，基于 `__file__` 定位，**不受当前工作目录影响**）

> 第 3 条的后果：`cd` 到哪里运行都不影响错题本位置；但**测试必须显式传临时路径**，否则会污染真实错题本。

### 文件格式（`FORMAT_VERSION = 1`）

```json
{
  "version": 1,
  "updated_at": "2025-01-01T09:00:00",
  "items": [
    {"qid": "q03", "wrong_count": 2, "last_wrong_at": "2025-01-01T09:00:00"}
  ]
}
```

### 健壮性行为（改动时别破坏）

- 文件不存在 / 内容为空 → 空错题本，不报错；
- 内容不是合法 JSON、顶层不是 dict、`items` 不是 list → 把原文件**改名隔离**为
  `wrong_book.json.corrupt-<时间戳>`（`_quarantine()`，`wrong_book.py:216`），按空错题本启动，原因写进 `warnings`；
- 单条记录非法（缺 `qid`、`wrong_count` 不是数字）→ **跳过或兜底为 1**，不影响其他记录；
- 写入是原子的：同目录临时文件 → `os.replace`，中途崩溃不会留下半截 JSON。

---

## 6. 增量开发落点（照着改）

### 6.1 加题 / 换题

在 `questions.py:70` 的 `QUESTIONS` 元组里追加 `Question(...)`。要求：`qid` 唯一、选项 ≥2、选项文本互不重复、`answer_index` 指向唯一正确答案。

改完跑 `--selftest`，它会校验「≥12 题」「只有一个正确答案」等。**同时记得同步 README 里写的题数（现在是 14）。**

### 6.2 改成从 JSON 文件加载题库

现成的零件已经有了：

```python
from quiz.questions import questions_from_dicts, validate_questions
import json, pathlib

rows = json.loads(pathlib.Path("questions.json").read_text(encoding="utf-8"))
questions = questions_from_dicts(rows)   # 内部会 validate
```

然后让 `main.py` 支持一个 `--questions PATH` 参数（照抄 `--wrong-book` 的写法），
并在 `load_questions()` 之外提供新函数，**不要破坏 `load_questions()` 的既有行为**（自检依赖它返回内置题库）。

> 注意：JSON 题库文件放在项目里不会影响「零第三方」，但如果把 `questions.json` 加到 `deliverables` 之类的契约里，记得它确实存在——本项目的初版契约就点了一个不存在的 `questions.json`，评审时被抓出来过。

### 6.3 改错题复习规则（例如「连续答对 2 次才移除」）

改动点：

1. `wrong_book.py` 的记录结构加字段（如 `correct_streak`），**并把 `FORMAT_VERSION` 升到 2**；
2. `load()` 里对旧版本记录做兼容（缺字段按 0 处理）——老文件必须还能读；
3. `engine.py:153-159` 的 `submit` 分支：现在是「复习模式答对 → 立刻 `remove()`」，改成「先累加 `correct_streak`，达到阈值才 `remove()`」；
4. `gui.py` 的反馈文本可能需要提示「已连对 1 次」；
5. 同步更新 `tests/test_engine.py` 里复习相关的断言，以及 `selftest.py` 第 5 段（复习流程）的期望值。

### 6.4 加界面元素 / 新页面

全部在 `gui.py`：

- 控件在 `_build_widgets()`（`gui.py:52`）里创建并 `pack`；
- 渲染当前题在 `_render_question()`（`:185`）；
- 一轮结束在 `_show_summary()`（`:224`）；
- 底部状态在 `refresh_wrong_book_info()`（`:265`）。

新增页面（例如「统计」）的建议做法：用 `tk.Frame` 做多个页面容器，加一个 `_show_frame(name)` 切换，**不要**在一个方法里堆 `pack_forget()`。

**不要**在 `gui.py` 里做判分或错题本写入——那是 `engine.py` 的活。

### 6.5 新增一种本地持久化（例如练习历史）

照抄 `wrong_book.py` 的四件套：

1. 基于 `__file__` 的默认路径 + 环境变量覆盖；
2. `load()` 容错（不存在 / 空 / 损坏都不崩，损坏就改名隔离）；
3. `save()` 原子写（临时文件 + `os.replace`）；
4. `warnings` 暴露给界面。

### 6.6 加新题型（多选 / 填空）

工作量最大的一条路，涉及面：

- `Question` 需要新字段（如 `kind: str`）——它是 frozen dataclass，**新字段必须给默认值**，否则 `from_dict` 和现有 14 道题全崩；
- `validate_questions` 要按 `kind` 分派校验规则；
- `engine.submit()` 的判定逻辑（现在是 `chosen == answer_index` 的整数比较）要抽象成策略；
- `AnswerResult` 的字段要能表达部分正确 / 多选；
- `gui.py` 的 `Radiobutton` 要按题型换成 `Checkbutton` / `Entry`；
- `selftest.py` 的题库检查段要跟着改。

**建议**：先只加 `kind="single"` 之外的填空，别一上来就动多选的部分分逻辑。

---

## 7. 测试与自检

### 跑法

```powershell
python -m compileall -q .
python -m unittest discover -s tests -v
python main.py --selftest
```

### 三个必须知道的坑

**坑 1：`unittest` 的输出走 stderr。**
在 PowerShell 里 `$out = python -m unittest ...` **捕获不到**任何东西（看起来像没输出）。要么直接让它打到屏幕，要么用 `2>&1`，要么读 `$LASTEXITCODE`：

```powershell
python -m unittest discover -s tests -v
"EXIT=$LASTEXITCODE"
```

**坑 2：临时目录必须用 `quiz.workdir`，不要用 `tempfile.mkdtemp`。**
`mkdtemp` 用 `mode=0o700` 建目录，在受限环境（带写入策略的沙箱）下建出来的子目录**连删除都会被拒**，会留下删不掉的垃圾目录。正确写法：

```python
from quiz.workdir import temporary_workdir, create_workdir

with temporary_workdir("quiz-test-") as tmp:
    book = WrongBook(Path(tmp) / "wrong_book.json").load()
```

`workdir.py` 会先试系统临时目录、失败再退到项目内 `.tmp/`，并且**做一次真实写入探测**才返回。

**坑 3：GUI 测试要真开窗，但环境不允许时必须 skip 而不是 fail。**

```python
try:
    root = tk.Tk()
except tk.TclError:
    raise unittest.SkipTest("当前环境无法创建 Tk 窗口")
```

（`tests/test_gui.py` 的写法可以照抄。）

### `--selftest` 的结构（7 段 / 68 项）

| 段 | 内容 |
| --- | --- |
| [1/7] | 题库：≥12 题、单答案、校验器无异常 |
| [2/7] | 练习一轮（14 题故意错 3 题）、得分 = 答对题数 |
| [3/7] | 错题本写入：答错写入 / 答对不写 / JSON 合法 |
| [4/7] | 跨进程持久化（重新 `load()` 后仍在） |
| [5/7] | 复习模式：答对移除、答错保留并累加 |
| [6/7] | 边界：空错题本、越界下标、重复提交、未提交跳题 |
| [7/7] | **静态检查**：只导入标准库、无网络标记、tkinter 可导入 |

退出码：全部通过 = `0`，有失败 = `1`。失败时会逐条列出失败项名字。

---

## 8. 陷阱清单（含这次开发踩到的）

1. **`--selftest` 的网络扫描是「文本级」的**（`selftest.py:103` `_scan_network_markers`）。
   只要 `main.py` 或 `quiz/*.py` 的**源码文本**里出现 `import socket`、`from urllib`、
   `urlopen`、`socket.socket` 这类字面量，**哪怕写在注释或文档字符串里**，也会被判为命中。
   `selftest.py` 自己就是为了绕开这一点，才把词表用 `"url" + "open"` 拼出来。
   → **在这些文件里讨论网络调用时，别写出完整的标记文本。**

2. **静态扫描只覆盖 `main.py` + `quiz/*.py`**（`SCANNED_FILES`，`selftest.py:32`），
   **不含 `tests/`**。所以测试文件里可以自由书写这些字符串。

3. **`sys.stdlib_module_names` 需要 Python 3.10+。**
   `selftest.py:305` 用的是 `getattr(sys, "stdlib_module_names", ())`——
   在 Python 3.8 / 3.9 上这个属性不存在，会退化成**空集合**，导致所有导入都被判成第三方，
   「只导入 Python 标准库与本项目包」这项**误报失败**。
   程序本体在 3.8+ 能跑，但 README 写的「Python 3.8+」对 `--selftest` 并不成立。
   → 若要支持 3.8/3.9，应改成「`stdlib` 为空时跳过该项检查」或维护一份显式标准库名单。

4. **`Question` 是 frozen dataclass，`options` 是 `tuple`。** 加字段必须带默认值；想改选项要重新构造对象。

5. **`QuizSession.__init__` 会调用 `validate_questions`**，传入非法题库会**在构造时**抛 `QuestionError`。

6. **`build_review_session` 在错题本为空时抛 `NoQuestionsError`**，界面必须捕获并给友好提示（`gui.py:128`）。

7. **错题本里已从题库删除的 `qid` 会被静默跳过**（`engine.py:223-224`）。删题是安全的，但错题本里会留下永远复习不到的孤儿记录——如果需要清理，得另外写迁移逻辑。

8. **tkinter 是单线程的**：所有控件操作必须在主线程；如果以后要加计时器，用 `widget.after(...)`，别起线程去碰控件。

9. **`main.py` 会把项目根插入 `sys.path`**（`main.py:19-21`），所以 `python <绝对路径>\main.py` 也能正常 import。但 `import quiz` 在测试里仍然要求 `tests/` 里那段 `sys.path` 处理（现有测试文件里都有）。

10. **改完记得同步 README 的数字。** 这次交付就被咬过：README 写「62 个用例 / 11 个 GUI 测试」，实际是 63 / 12。（已修正。）

---

## 9. 尚未做 / 可扩展方向

| 方向 | 说明 |
| --- | --- |
| 界面视觉 | **从未做过人眼评估**：窗口能开、控件存在都有证据，但排版、字号、可读性没人审过 |
| GUI 交互自动化 | 现在只有「开窗冒烟 + 控件存在」级别的测试，没有模拟点击的端到端测试 |
| 数据统计 | 没有历史成绩、趋势、按题统计错误率 |
| 题库来源 | 只能改源码加题，没有外部题库文件加载 + `--questions PATH` |
| 打包 | 无 exe / 安装包（`pyinstaller` 会引入第三方，与「纯标准库」红线冲突，需明确取舍） |
| 多用户 | 无账号、无进度档位分离 |

---

## 10. 环境事实（本机已验证）

- Python **3.12.5**（`C:\Users\<user>\AppData\Local\Programs\Python\Python312\python.exe`）
- tkinter / **Tk 8.6**，能创建窗口（有桌面会话）
- 无第三方依赖，不需要 venv
- **本机 `bash` 不可用**（`ops_bash` 返回空输出），命令一律用 `pwsh`；
  在 pwsh 里跑 `python -c` 时，**外层用双引号、内层用单引号**，否则引号会被 PowerShell 吃掉
