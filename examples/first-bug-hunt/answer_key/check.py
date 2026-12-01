#!/usr/bin/env python3
"""答案钥匙自检：同一组测试跑在被测实现与参考实现上，打印逐缺陷对照表。

用法（在本目录运行）：python3 check.py
退出码：0 = 夹具自洽（被测实现恰好只在 B 类用例上失败、参考实现全过）；1 = 夹具失真，先修夹具再做盲测。
"""
import io
import os
import re
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXPECTED_BUGGY = {
    "test_B1_exact_30_minutes_accepted", "test_B1_exact_120_minutes_accepted",
    "test_B2_touching_bookings_allowed", "test_B3_cancelled_booking_frees_slot",
    "test_B4_admin_can_cancel_someone_elses_booking", "test_B5_overnight_booking_rejected",
    "test_B6_earlier_today_rejected", "test_B7_concurrent_conflicting_bookings_at_most_one_succeeds",
}


def run(impl):
    """在子进程里以 BOOKING_IMPL=impl 跑 test_truth，返回 {测试名: 'pass'|'FAIL'|'ERROR'}。"""
    import subprocess
    env = dict(os.environ, BOOKING_IMPL=impl, PYTHONPATH=str(HERE.parent))
    r = subprocess.run([sys.executable, "-m", "unittest", "answer_key.test_truth", "-v"],
                       cwd=str(HERE.parent), env=env, capture_output=True, text=True, timeout=120)
    out = {}
    for m in re.finditer(r"^(test_\w+) \(.*?\) \.\.\. (ok|FAIL|ERROR)", r.stderr, re.M):
        out[m.group(1)] = m.group(2) if m.group(2) != "ok" else "pass"
    return out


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
    print(f"被测实现未通过 {len(bad_buggy)} 个（预期 {len(EXPECTED_BUGGY)} 个：7 个缺陷，B1 两个边界）；参考实现未通过 {len(bad_ref)} 个（预期 0）")
    print("✅ 夹具自洽" if consistent else "❌ 夹具失真：先修夹具（booking.py / booking_reference.py / test_truth.py），再做盲测")
    return 0 if consistent else 1


if __name__ == "__main__":
    sys.exit(main())
