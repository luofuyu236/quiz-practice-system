#!/usr/bin/env python3
"""Quiz & Practice System —— 程序入口。

用法：
    python main.py                 打开 tkinter 主窗口（练习 / 错题复习）
    python main.py --selftest      不打开窗口，跑通核心流程并打印可读结果
    python main.py --wrong-book F  指定错题本文件（默认 ./wrong_book.json）

仅使用 Python 标准库；本地运行，无服务器、无网络调用。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Optional, Sequence

PROJECT_DIR = Path(__file__).resolve().parent
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="main.py",
        description="Quiz & Practice System：本地桌面单选题练习程序（tkinter + 标准库）。",
    )
    parser.add_argument(
        "--selftest",
        action="store_true",
        help="不打开窗口，运行核心流程自检并打印结果（全部通过时退出码为 0）。",
    )
    parser.add_argument(
        "--wrong-book",
        metavar="PATH",
        default=None,
        help="错题本 JSON 文件路径；默认是程序目录下的 wrong_book.json。",
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    if args.selftest:
        from quiz.selftest import run_selftest

        return run_selftest()

    from quiz.gui import run_app
    from quiz.questions import load_questions

    run_app(load_questions(), args.wrong_book)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
