"""examples/first-bug-hunt 盲测夹具的守卫。

夹具对外承诺：被测实现恰好只在线索表（ANSWER_KEY.md）列出的 8 个用例上失败、参考实现全过、
盲测材料（booking.py / requirement.md）不泄露答案。任何一条失真，用户的"对答案"就不可信。
"""
import re
import subprocess
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
FIXTURE = REPO / "examples" / "first-bug-hunt"
SPOILER_WORDS = ("植入", "埋了", "答案", "ANSWER", "缺陷", "缺口", "B1", "B2", "B3", "B4", "B5", "B6", "B7")


class BlindFixtureTests(unittest.TestCase):

    def test_answer_key_self_check_passes(self):
        result = subprocess.run([sys.executable, str(FIXTURE / "answer_key" / "check.py")],
                                capture_output=True, text=True, timeout=180)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("被测实现未通过 8 个", result.stdout)
        self.assertIn("参考实现未通过 0 个", result.stdout)

    def test_blind_materials_do_not_leak_the_answer(self):
        for name in ("booking.py", "requirement.md"):
            text = (FIXTURE / name).read_text(encoding="utf-8")
            for word in SPOILER_WORDS:
                self.assertNotIn(word, text, f"{name} 含剧透词 {word!r}——盲测前 Agent 会读到它")

    def test_answer_key_claims_match_the_truth_tests(self):
        """ANSWER_KEY.md 里的 B 编号集合 == test_truth.py 里以 test_B 开头的用例编号集合。"""
        key = (FIXTURE / "answer_key" / "ANSWER_KEY.md").read_text(encoding="utf-8")
        claimed = set(re.findall(r"^\| (B\d) \|", key, re.M))
        tests = set(re.findall(r"^    def test_(B\d)_", (FIXTURE / "answer_key" / "test_truth.py").read_text(encoding="utf-8"), re.M))
        self.assertEqual(claimed, tests)
        self.assertEqual(len(claimed), 7)

    # 夹具文件用到的标准库模块（显式列举而不用 sys.stdlib_module_names——那是 3.10+ 才有的，
    # CI 的 3.9 矩阵会直接 AttributeError）
    STDLIB_OK = {"__future__", "ast", "datetime", "importlib", "io", "os", "pathlib", "re", "subprocess", "sys",
                 "threading", "unittest", "timezone", "timedelta"}

    def test_fixture_is_stdlib_only_and_py39_compatible(self):
        ast = __import__("ast")
        for name in ("booking.py", "answer_key/booking_reference.py", "answer_key/test_truth.py", "answer_key/check.py"):
            src = (FIXTURE / name).read_text(encoding="utf-8")
            tree = ast.parse(src, feature_version=(3, 9))
            imported = {a.names[0].name.split(".")[0] for a in ast.walk(tree) if isinstance(a, ast.Import)}
            imported |= {a.module.split(".")[0] for a in ast.walk(tree) if isinstance(a, ast.ImportFrom) and a.module}
            third_party = imported - self.STDLIB_OK
            self.assertFalse(third_party, f"{name} 依赖非标准库模块 {third_party}——夹具承诺纯标准库")


if __name__ == "__main__":
    unittest.main()
