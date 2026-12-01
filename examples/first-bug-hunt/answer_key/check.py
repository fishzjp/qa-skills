#!/usr/bin/env python3
"""答案钥匙自检：同一组测试跑在被测实现与参考实现上，打印逐缺陷对照表。

用法（在本目录运行）：python3 check.py
退出码：0 = 夹具自洽（被测实现恰好只在 B 类用例上失败、参考实现全过）；1 = 夹具失真，先修夹具再做盲测。
"""
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXPECTED_BUGGY = {
    "test_B1_exact_30_minutes_accepted", "test_B1_exact_120_minutes_accepted",
    "test_B2_touching_bookings_allowed", "test_B3_cancelled_booking_frees_slot",
    "test_B4_admin_can_cancel_someone_elses_booking", "test_B5_overnight_booking_rejected",
    "test_B6_earlier_today_rejected", "test_B6_start_equal_to_now_rejected",
    "test_B7_concurrent_conflicting_bookings_at_most_one_succeeds",
}


_RUNNER = r"""
import importlib, json, os, sys, unittest
mod = importlib.import_module("answer_key.test_truth")
class Collector(unittest.TextTestResult):
    def __init__(self, *a, **k):
        super().__init__(*a, **k); self.statuses = {}
    def addSuccess(self, test): super().addSuccess(test); self.statuses[test.id().split(".")[-1]] = "pass"
    def addFailure(self, test, err): super().addFailure(test, err); self.statuses[test.id().split(".")[-1]] = "FAIL"
    def addError(self, test, err): super().addError(test, err); self.statuses[test.id().split(".")[-1]] = "ERROR"
    def addSkip(self, test, why): super().addSkip(test, why); self.statuses[test.id().split(".")[-1]] = "SKIP"
suite = unittest.defaultTestLoader.loadTestsFromModule(mod)
with open(os.devnull, "w") as sink:
    result = unittest.TextTestRunner(stream=sink, verbosity=0, resultclass=Collector).run(suite)
print(json.dumps(result.statuses))
"""


def run(impl):
    """在子进程里以 BOOKING_IMPL=impl 跑 test_truth，返回 {测试名: pass|FAIL|ERROR|SKIP}。
    用自定义 result 收集结果而不是解析 -v 文本：长用例名与 docstring 会让 unittest 折行，文本解析曾把相邻用例吞掉。"""
    import subprocess
    env = dict(os.environ, BOOKING_IMPL=impl, PYTHONPATH=str(HERE.parent))
    r = subprocess.run([sys.executable, "-c", _RUNNER], cwd=str(HERE.parent), env=env,
                       capture_output=True, text=True, timeout=120)
    line = next((ln for ln in r.stdout.splitlines() if ln.startswith("{")), None)
    if line is None:
        raise SystemExit(f"test_truth 没有产出结果（{impl}）：\n{r.stderr[-800:]}")
    return json.loads(line)


def main():
    buggy, reference = run("buggy"), run("reference")
    if not buggy or set(buggy) != set(reference):
        print("❌ 测试没有跑起来或两次运行的用例集合不一致：", buggy, reference)
        return 1
    bad_buggy = {t for t, s in buggy.items() if s != "pass"}
    bad_ref = {t for t, s in reference.items() if s != "pass"}
    print(f"{'用例':66s} {'被测实现':>8s} {'参考实现':>8s}")
    for t in sorted(buggy, key=lambda n: (n.split("_")[1], n)):
        print(f"{t:66s} {buggy[t]:>8s} {reference[t]:>8s}")
    consistent = bad_buggy == EXPECTED_BUGGY and not bad_ref
    print()
    print(f"被测实现未通过 {len(bad_buggy)} 个（预期 {len(EXPECTED_BUGGY)} 个：7 个缺陷，B1 / B6 各两个形态）；参考实现未通过 {len(bad_ref)} 个（预期 0）")
    print("✅ 夹具自洽" if consistent else "❌ 夹具失真：先修夹具（booking.py / booking_reference.py / test_truth.py），再做盲测")
    return 0 if consistent else 1


if __name__ == "__main__":
    sys.exit(main())
