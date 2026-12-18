# Quiz & Practice System

课程 XP Mini Lab demo：一个本地桌面版单选题练习程序，带**错题复习**功能。

- 纯 Python 3 **标准库**（GUI 用 `tkinter`），**不需要 pip 安装任何东西**
- **本地运行**：无服务器、无浏览器、无 HTML/JS、**没有任何网络调用**
- 错题本只写本地 JSON 文件，跨次启动仍然保留

---

## 1. 运行方式

环境要求：Python 3.8+（开发与验证使用 Python 3.12.5），且 Python 自带 tkinter。

```bash
cd quiz-practice-system

# 打开图形界面
python main.py

# 不打开窗口，跑通核心流程并打印可读结果（全部通过时退出码为 0）
python main.py --selftest

# 可选：指定错题本文件位置（默认见下一节）
python main.py --wrong-book D:\tmp\my_wrong_book.json
```

运行自检与单元测试：

```bash
cd quiz-practice-system
python -m compileall -q .
python -m unittest discover -s tests -v
python main.py --selftest
```

> 测试说明：76 个用例里有 14 个是界面冒烟测试，它们会真的创建 tkinter 窗口
> （随即 `withdraw()` 隐藏并销毁），如果当前环境无法创建窗口则会自动 skip 而不是失败。
> 单元测试与自检用的临时目录由 `quiz/workdir.py` 创建，退出时会自动清理；
> 失败用例的临时目录会保留在系统临时区或项目内 `.tmp/` 下，可以手动删除。

---

## 2. 功能说明

| 功能 | 说明 |
| --- | --- |
| 逐题练习 | 启动即显示第一道单选题：题干 + A/B/C/D 单选选项 |
| 进度显示 | 顶部实时显示「第 N 题 / 共 M 题」与当前模式 |
| 即时判分 | 点「提交答案」立即显示「正确」或「错误」；答错时同时给出**正确答案**与解析 |
| 连续答题 | 点「下一题」继续；题目提交后选项会锁定，避免重复作答 |
| 一轮成绩 | 一轮结束后显示「得分 X / M」「正确 / 错误题数」「正确率 %」 |
| 自动记错题 | 答错的题自动写入本地错题本（JSON），答对的题**不写入** |
| 错题复习 | 点「错题复习」只出错题本里的题；**答对后该题从错题本移除**，答错则保留并累加错误次数 |
| 跨次持久化 | 关闭程序再打开，错题本内容仍在（每次判分即时落盘，关窗时也会保存） |
| 内置题库 | 随程序分发 **14 道** Python 基础单选题，不依赖任何外部资源 |
| 自检模式 | `python main.py --selftest` 不开窗口跑通核心流程，并做「仅标准库 / 零网络调用」静态检查 |

题目数据要求：每道题都是「多选一、且只有一个正确答案」；程序启动时会校验题库
（选项数 ≥ 2、`answer_index` 合法、选项文本不重复、题目 id 唯一），数据不合法会直接报错。

---

## 3. 错题本文件位置

默认路径分两种情况：

| 运行方式 | 默认错题本位置 |
| --- | --- |
| 源码模式 `python main.py` | **项目目录**：`quiz-practice-system/wrong_book.json` |
| 打包版 `QuizPracticeSystem.exe` | **exe 所在目录**：`<exe 所在文件夹>\wrong_book.json` |

完整示例（Windows）：

```text
源码模式：C:\Users\<用户名>\...\quiz-practice-system\wrong_book.json
打包版：  D:\Quiz\QuizPracticeSystem.exe   ->   D:\Quiz\wrong_book.json
```

打包版**特意不使用** PyInstaller 的 `sys._MEIPASS` 临时解包目录：那个目录每次启动都是新
的，写进去的错题本下次启动就没了，错题复习会静默失效。如果 **exe 所在目录不可写**（例如
放在 `C:\Program Files\`、只读 U 盘或受策略保护的目录），程序自动回退到：

```text
%APPDATA%\QuizPracticeSystem\wrong_book.json
```

界面底部始终显示**当前实际使用的**错题本文件路径，照着看就知道数据写在哪里。

- 文件是 UTF-8 编码的 JSON，结构如下：

  ```json
  {
    "version": 1,
    "updated_at": "2025-01-01T09:00:00",
    "items": [
      { "qid": "q03", "wrong_count": 2, "last_wrong_at": "2025-01-01T09:00:00" }
    ]
  }
  ```

  `qid` 是题目在题库里的 id，`wrong_count` 是累计答错次数，`last_wrong_at` 是最近一次答错时间。
  记录的先后顺序就是复习时的出题顺序。

- 文件不存在是正常的：表示还没有错过题，程序不会报错。
- 覆盖默认位置的两种方式：
  1. 命令行参数：`python main.py --wrong-book <PATH>`
  2. 环境变量：`QUIZ_WRONG_BOOK=<PATH>`
- 若文件内容损坏（不是合法 JSON），程序不会崩溃：损坏文件会被改名备份为
  `wrong_book.json.corrupt-<时间戳>`，本次按空错题本启动，并在界面底部给出提示。
- 删除这个文件即等于清空错题本。

---

## 4. 目录结构

```text
quiz-practice-system/
├── main.py                 # 入口：GUI 或 --selftest
├── build.cmd               # 打包脚本（推荐入口，批处理不受执行策略限制）
├── build.ps1               # 同上，PowerShell 版（执行策略受限的机器上可能被拒绝运行）
├── README.md               # 本文件
├── wrong_book.json         # 错题本（源码模式；首次答错后自动生成）
├── QuizPracticeSystem.spec # PyInstaller 生成的构建描述（由 build.ps1 产出）
├── build/                  # PyInstaller 中间产物（可随时删除）
├── dist/                   # 打包产物：QuizPracticeSystem.exe（分发给同学的就是它）
├── docs/user-story.md      # 需求基线（用户故事）
├── quiz/
│   ├── __init__.py
│   ├── questions.py        # 内置题库 + 题库校验
│   ├── wrong_book.py       # 错题本读写 + 默认路径解析（源码模式 / exe 模式 / %APPDATA% 回退）
│   ├── engine.py           # 答题核心逻辑（与界面无关，可无窗口测试）
│   ├── selftest.py         # --selftest 的实现
│   ├── workdir.py          # 创建可写临时目录（自检与测试使用）
│   └── gui.py              # tkinter 界面
└── tests/                  # unittest 测试
    ├── test_questions.py
    ├── test_wrong_book.py
    ├── test_engine.py
    ├── test_frozen_path.py # 打包（冻结）环境下错题本默认路径解析
    ├── test_selftest.py
    └── test_gui.py
```

---

## 5. 设计要点

- **界面与逻辑分离**：`quiz/engine.py` 不导入 tkinter，因此 `--selftest` 与单元测试
  都能在没有窗口的情况下跑完整业务流程。
- **错题本原子写入**：先写同目录临时文件再 `os.replace`，避免中途崩溃留下半截 JSON。
- **答对不写入**：练习模式答对不改变错题本；只有复习模式答对才把题移除。
- **即时落盘**：每次答错 / 复习答对都立刻保存；关闭窗口时若错题本非空再兜底保存一次。
- **临时目录兼容**：自检与测试不直接用 `tempfile.mkdtemp`（它创建的 `mode=0o700`
  目录在部分受限环境下不可写），而是通过 `quiz/workdir.py` 创建并**实测可写**后才使用，
  系统临时区不可写时自动回退到项目内 `.tmp/`。
- **零依赖**：源码里的顶层导入只有 `__future__ / argparse / ast / contextlib / dataclasses /
  datetime / io / json / os / pathlib / shutil / sys / tempfile / tkinter / typing / unittest /
  unittest.mock / uuid` 这些标准库，
  `--selftest` 会扫描源码来验证这一点，并检查是否存在网络调用标记。
  PyInstaller 只在**构建期**使用（见第 6 节），不会成为程序的运行时依赖。
- **范围外**：账号登录、联网同步、多选题/填空题、排行榜、安装包/自动更新等均不在本项目范围内
  （打包成单个 exe 见第 6 节）。

---

## 6. 打包与分发（给没有安装 Python 的同学）

### 6.1 构建（在开发机上执行）

```powershell
cd quiz-practice-system
.\build.cmd
```

> **为什么默认是 `build.cmd`**：部分 Windows 机器的 PowerShell 执行策略会拒绝运行任何
> 本地 `.ps1` 文件（报「未对文件进行数字签名」），本机实测就是这种情况。批处理不受该
> 策略约束，因此在哪儿都能跑。策略允许时 `.\build.ps1` 步骤完全一致，可以互换。

构建脚本内部按顺序做三件事，任何一步失败都会立刻中止（不会留下半成品）：

1. 源码模式回归：`python -m unittest discover -s tests -v`；
2. 源码模式自检：`python main.py --selftest`；
3. 调用 PyInstaller 构建 exe —— 等价于下面这条完整命令：

```powershell
python -m PyInstaller --noconfirm --clean --onefile --windowed `
    --name QuizPracticeSystem --distpath dist --workpath build --specpath . main.py
```

构建前置：构建机上有 Python 3 和 PyInstaller。**建议锁定版本以保证产物可复现**：
`python -m pip install pyinstaller==6.22.3`（本项目实测版本）。**目标机器不需要这些**。

产物：

```text
quiz-practice-system\dist\QuizPracticeSystem.exe
```

（本机构建结果约 11 MB。`build/` 是中间产物，`QuizPracticeSystem.spec` 是 PyInstaller
写出的构建描述，都可以删除后由脚本重新生成。）

### 6.2 分发：复制单个 exe 即可

**把 `dist\QuizPracticeSystem.exe` 这一个文件复制给同学就行**：

- 对方**不需要安装 Python**，也不需要装 PyInstaller 或任何依赖；
- 不需要任何其他文件（题库是内置的），不需要服务器、不需要联网；
- 双击打开即出现练习窗口，没有控制台黑窗（`--windowed`）；
- 单文件模式（`--onefile`）：运行时会先自解压到系统临时目录，首次启动比源码模式慢一两秒属正常。

建议把 exe 放在**自己可写**的目录（例如 `D:\Quiz\`）再使用：错题本默认写在 exe 旁边
（见第 3 节）；如果放在不可写的位置，程序会自动改用 `%APPDATA%\QuizPracticeSystem\`，
界面底部会显示真正生效的路径。

> `--selftest` 是源码模式的调试入口，打包版没有控制台输出，请在开发机上用
> `python main.py --selftest` 运行。
