"""错题本持久化测试。"""

import json
import os
import shutil
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from quiz.workdir import create_workdir  # noqa: E402
from quiz.wrong_book import (  # noqa: E402
    ENV_OVERRIDE,
    FORMAT_VERSION,
    WrongBook,
    default_path,
    load_wrong_book,
)


class WrongBookTest(unittest.TestCase):
    def setUp(self):
        self._workdir = create_workdir("quiz-test-")
        self.addCleanup(shutil.rmtree, self._workdir, True)
        self.path = self._workdir / "wrong_book.json"

    def test_missing_file_loads_as_empty(self):
        book = WrongBook(self.path).load()
        self.assertEqual(len(book), 0)
        self.assertEqual(book.ids(), [])
        self.assertEqual(book.warnings, [])
        self.assertFalse(self.path.exists())

    def test_add_remove_contains(self):
        book = WrongBook(self.path).load()
        self.assertTrue(book.add("q03"))
        self.assertFalse(book.add("q03"))
        self.assertEqual(book.wrong_count_of("q03"), 2)
        self.assertIn("q03", book)
        self.assertTrue(book.contains("q03"))
        self.assertTrue(book.add("q07"))
        self.assertEqual(book.ids(), ["q03", "q07"])
        self.assertTrue(book.remove("q03"))
        self.assertFalse(book.remove("q03"))
        self.assertEqual(book.ids(), ["q07"])
        self.assertNotIn("q03", book)

    def test_add_rejects_empty_qid(self):
        book = WrongBook(self.path).load()
        with self.assertRaises(ValueError):
            book.add("")

    def test_save_then_reload_is_persistent(self):
        book = WrongBook(self.path).load()
        book.add("q01")
        book.add("q05")
        book.save()
        self.assertTrue(self.path.exists())

        again = load_wrong_book(self.path)
        self.assertEqual(again.ids(), ["q01", "q05"])
        self.assertEqual(again.wrong_count_of("q01"), 1)
        self.assertTrue(again.entries()[0]["last_wrong_at"])

    def test_saved_file_is_valid_json_with_metadata(self):
        book = WrongBook(self.path).load()
        book.add("q01")
        book.save()
        data = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(data["version"], FORMAT_VERSION)
        self.assertIn("updated_at", data)
        self.assertEqual([item["qid"] for item in data["items"]], ["q01"])
        self.assertEqual(
            set(data["items"][0]),
            {"qid", "wrong_count", "last_wrong_at"},
        )
        self.assertTrue(self.path.read_text(encoding="utf-8").endswith("\n"))

    def test_save_creates_parent_directory(self):
        nested = self._workdir / "data" / "sub" / "wrong_book.json"
        book = WrongBook(nested).load()
        book.add("q02")
        book.save()
        self.assertTrue(nested.exists())
        self.assertEqual(load_wrong_book(nested).ids(), ["q02"])

    def test_empty_file_is_treated_as_empty_book(self):
        self.path.write_text("", encoding="utf-8")
        book = WrongBook(self.path).load()
        self.assertEqual(len(book), 0)
        self.assertEqual(book.warnings, [])

    def test_broken_json_is_quarantined_not_fatal(self):
        self.path.write_text("{ this is not json", encoding="utf-8")
        book = WrongBook(self.path).load()
        self.assertEqual(len(book), 0)
        self.assertTrue(book.warnings, "损坏文件应给出告警")
        backups = list(self._workdir.glob("wrong_book.json.corrupt-*"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_text(encoding="utf-8"), "{ this is not json")

    def test_wrong_shape_is_quarantined(self):
        self.path.write_text('["not", "a", "dict"]', encoding="utf-8")
        book = WrongBook(self.path).load()
        self.assertEqual(len(book), 0)
        self.assertTrue(book.warnings)

    def test_duplicate_ids_are_merged_on_load(self):
        self.path.write_text(
            json.dumps(
                {
                    "version": FORMAT_VERSION,
                    "items": [
                        {"qid": "q01", "wrong_count": 1, "last_wrong_at": "a"},
                        {"qid": "q01", "wrong_count": 2, "last_wrong_at": "b"},
                    ],
                }
            ),
            encoding="utf-8",
        )
        book = WrongBook(self.path).load()
        self.assertEqual(book.ids(), ["q01"])
        self.assertEqual(book.wrong_count_of("q01"), 3)

    def test_clear_empties_book(self):
        book = WrongBook(self.path).load()
        book.add("q01")
        book.clear()
        self.assertEqual(len(book), 0)

    def test_env_override_changes_default_path(self):
        target = str(self.path)
        previous = os.environ.get(ENV_OVERRIDE)
        os.environ[ENV_OVERRIDE] = target
        try:
            self.assertEqual(default_path(), self.path)
        finally:
            if previous is None:
                del os.environ[ENV_OVERRIDE]
            else:
                os.environ[ENV_OVERRIDE] = previous

    def test_default_path_is_inside_project(self):
        previous = os.environ.pop(ENV_OVERRIDE, None)
        try:
            path = default_path()
        finally:
            if previous is not None:
                os.environ[ENV_OVERRIDE] = previous
        self.assertEqual(path.name, "wrong_book.json")
        self.assertEqual(path.parent, Path(__file__).resolve().parents[1])


if __name__ == "__main__":
    unittest.main()
