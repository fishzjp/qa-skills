#!/usr/bin/env python3
"""报告机读摘要校验器回归（report_meta_check.py）。

为什么需要：`core/report-template.md` 第 7 节要求报告末节追加固定 yaml「机读摘要」，
并声明"流水线聚合与质量门禁只解析此节"；生产方有四个（qa 收尾 / api-testing /
automated-e2e-testing / test-reliability）。此前无任何脚本校验该块——写坏时人读内容照常、
仓库侧无红灯，聚合侧才炸。本组用例钉住五类失败形态，全部正反例实测。
"""
import re
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "skills/core/scripts"))
import report_meta_check as rmc  # noqa: E402

GOOD = """# 测试报告 — 2026-11-09

```yaml
meta:
  project: 优惠券
  date: 2026-11-09
  source_run: pr-smoke
summary:
  total: 10
  passed: 9
  failed: 1
  blocked: 0
triage_distribution:
  A: 1
  B1: 0
  B2: 0
  C: 0
  D: 0
  U: 0
exit_code_hint: 1
open_items: 2
bugs:
  - {id: BUG-001, severity: S1, status: 新建}
```
"""


class ReportMetaCheckTests(unittest.TestCase):
    def _run(self, text):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "测试报告.md"
            p.write_text(text, encoding="utf-8")
            return rmc.main([str(p)]), rmc.check(text)

    def test_good_block_passes(self):
        code, (errors, warnings) = self._run(GOOD)
        self.assertEqual(errors, [])
        self.assertEqual(code, 0)

    def test_missing_block_fails(self):
        code, (errors, _) = self._run("# 报告\n\n正文没有机读摘要\n")
        self.assertEqual(code, 1)
        self.assertTrue(any(e.startswith("E1") for e in errors), errors)

    def test_duplicate_blocks_fail(self):
        block = GOOD[GOOD.index("```yaml"):]
        code, (errors, _) = self._run(GOOD + "\n" + block)
        self.assertEqual(code, 1)
        self.assertTrue(any("出现 2 个" in e for e in errors), errors)

    def test_missing_required_field_fails(self):
        code, (errors, _) = self._run(GOOD.replace("  total: 10\n", ""))
        self.assertEqual(code, 1)
        self.assertTrue(any("summary.total" in e for e in errors), errors)

    def test_enum_violations_fail(self):
        text = GOOD.replace("source_run: pr-smoke", "source_run: smoke") \
                   .replace("exit_code_hint: 1", "exit_code_hint: ok")
        code, (errors, _) = self._run(text)
        self.assertEqual(code, 1)
        self.assertTrue(any("source_run" in e for e in errors), errors)
        self.assertTrue(any("exit_code_hint" in e for e in errors), errors)

    def test_triage_unknown_key_fails(self):
        code, (errors, _) = self._run(GOOD.replace("  B1: 0", "  E: 0"))
        self.assertEqual(code, 1)
        self.assertTrue(any("triage_distribution" in e for e in errors), errors)

    def test_count_inconsistent_fails(self):
        code, (errors, _) = self._run(GOOD.replace("  passed: 9", "  passed: 99"))
        self.assertEqual(code, 1)
        self.assertTrue(any("大于 total" in e for e in errors), errors)

    def test_partial_execution_warns_not_fails(self):
        """已执行 < total 属正常（有未执行用例），只告警不阻断。"""
        code, (errors, warnings) = self._run(GOOD.replace("  passed: 9", "  passed: 5")
                                                  .replace("  failed: 1", "  failed: 0"))
        self.assertEqual(errors, [])
        self.assertEqual(code, 0)
        self.assertTrue(any(w.startswith("W1") for w in warnings), warnings)

    def test_bug_entry_fields_checked(self):
        text = GOOD.replace("severity: S1", "severity: P0").replace("status: 新建", "status: 待定")
        code, (errors, _) = self._run(text)
        self.assertEqual(code, 1)
        self.assertTrue(any("severity='P0'" in e for e in errors), errors)
        self.assertTrue(any("status='待定'" in e for e in errors), errors)

    def test_only_bugs_section_is_scanned_for_bug_entries(self):
        """E5 只校验 bugs: 段。机读块里别的列表（如隔离清单）条目带 status 字段时，
        此前被当成缺 severity 的 bug 条目误报（2026-11-30 工程审计实测）。"""
        text = GOOD.replace("bugs:\n", "quarantine:\n  - id: TC-02-03, status: blocked\nbugs:\n")
        code, (errors, _) = self._run(text)
        self.assertEqual(errors, [])
        self.assertEqual(code, 0)

    def test_directory_argument_is_a_clean_error(self):
        with tempfile.TemporaryDirectory() as td:
            code = rmc.main([td])
        self.assertEqual(code, 1)


    def test_trailing_comments_do_not_break_parsing(self):
        """模板与真实产物普遍带行尾注释，Agent 会照抄——注释不得导致误报。

        （本轮实测发现：`summary:  # ← §2 执行统计` 让父键行不匹配、`0  # ← 对照…`
        被整串当成枚举值，结果对**合规**产物误报。真实发现，非构造。）
        """
        text = GOOD.replace("summary:", "summary:            # ← §2 执行统计") \
                   .replace("exit_code_hint: 1", "exit_code_hint: 1   # ← 对照约定三") \
                   .replace("  project: 优惠券", "  project: 优惠券   # 项目名")
        code, (errors, _) = self._run(text)
        self.assertEqual(errors, [])
        self.assertEqual(code, 0)

    def test_placeholder_values_report_as_unreplaced(self):
        """照抄模板占位符时，报错须指明"未替换"而不是含糊的"不是整数"。"""
        text = GOOD.replace("  total: 10", "  total: {总数}")
        code, (errors, _) = self._run(text)
        self.assertEqual(code, 1)
        self.assertTrue(any("仍是模板占位符" in e or "占位符" in e for e in errors), errors)

class SourceRunAdhocTests(unittest.TestCase):
    """source_run 枚举补 adhoc（2026-11-09 全流水线端到端实测暴露）。

    用户即席触发的全量首轮（"帮我把这个功能完整测一遍"）不是 CI 流水线场景，
    原三值枚举导致被迫错标 nightly-full。补 adhoc 后 Round 33 类场景可如实登记。
    """

    def test_adhoc_value_accepted(self):
        errors, _ = self._check(ec="0", oi="0", extra="",
                                source_run="adhoc")
        self.assertFalse(any("source_run" in e for e in errors), errors)

    def test_unknown_still_rejected(self):
        errors, _ = self._check(ec="0", oi="0", extra="",
                                source_run="manual-trigger")
        self.assertTrue(any("source_run" in e for e in errors), errors)

    def _check(self, ec, oi, extra, source_run="pr-smoke"):
        text = GOOD.replace("source_run: pr-smoke", f"source_run: {source_run}") \
                   .replace("exit_code_hint: 1", f"exit_code_hint: {ec}") \
                   .replace("open_items: 2", f"open_items: {oi}")
        if extra:
            block_end = text.rindex("```")
            text = text[:block_end] + extra + "\n" + text[block_end:]
        return rmc.check(text)


class StatusReceiptAndExitCodeConsistencyTests(unittest.TestCase):
    """E6 状态证据收据 / E7 退出码与分流表自洽。

    约定三写明"退出码必须与分流表自洽……出现即按 3 处理"，使用约定 6 写明状态随回归结果同步——
    此前两者都只有散文约定：A≥1 却报退出码 0、或 Bug 标"已验证关闭"却没有任何验证依据，脚本全部放行。
    """

    def _errors(self, block=GOOD):
        return rmc.check(block)[0]

    def _with_bug(self, bug_line):
        return GOOD.replace("  - {id: BUG-001, severity: S1, status: 新建}", "  - {id: BUG-001, severity: S1, status: 新建}\n" + bug_line)

    def test_new_status_needs_no_evidence(self):
        self.assertEqual(self._errors(), [])

    def test_closed_bug_without_verification_reference_is_error(self):
        errors = self._errors(self._with_bug("  - {id: BUG-002, severity: S2, status: 已验证关闭}"))
        self.assertTrue(any("E6 bug BUG-002" in e and "缺 verified_by" in e for e in errors), errors)

    def test_closed_bug_with_verification_reference_passes(self):
        self.assertEqual(self._errors(self._with_bug("  - {id: BUG-002, severity: S2, status: 已验证关闭, verified_by: 回归清单_20261201.md TC-07}")), [])

    def test_fixed_awaiting_verification_needs_fix_ref(self):
        errors = self._errors(self._with_bug("  - {id: BUG-003, severity: S1, status: 已修复待验证}"))
        self.assertTrue(any("E6 bug BUG-003" in e and "缺 fix_ref" in e for e in errors), errors)
        self.assertEqual(self._errors(self._with_bug("  - {id: BUG-003, severity: S1, status: 已修复待验证, fix_ref: PR #412}")), [])

    def test_wontfix_needs_reason(self):
        errors = self._errors(self._with_bug("  - {id: BUG-004, severity: S2, status: 不予修复}"))
        self.assertTrue(any("缺 reason" in e for e in errors), errors)
        self.assertEqual(self._errors(self._with_bug("  - {id: BUG-004, severity: S2, status: 不予修复, reason: 产品裁决影响面极小}")), [])

    def test_empty_evidence_value_is_still_missing(self):
        errors = self._errors(self._with_bug('  - {id: BUG-002, severity: S2, status: 已验证关闭, verified_by: ""}'))
        self.assertTrue(any("缺 verified_by" in e for e in errors), errors)

    def test_exit_code_zero_with_real_defects_is_error(self):
        errors = self._errors(GOOD.replace("exit_code_hint: 1", "exit_code_hint: 0"))
        self.assertTrue(any(e.startswith("E7") and "A≥1" in e for e in errors), errors)

    def test_exit_code_one_without_a_class_is_error(self):
        errors = self._errors(GOOD.replace("  A: 1", "  A: 0"))
        self.assertTrue(any(e.startswith("E7") and "A=0" in e for e in errors), errors)

    def test_consistent_pairs_pass(self):
        self.assertEqual(self._errors(GOOD), [])                                   # A=1, exit 1
        self.assertEqual(self._errors(GOOD.replace("  A: 1", "  A: 0").replace("exit_code_hint: 1", "exit_code_hint: 0")), [])

    def test_no_triage_block_means_no_exit_code_cross_check(self):
        no_triage = re.sub(r"triage_distribution:\n(?:  \w+: \d+\n)+", "", GOOD)
        self.assertEqual(self._errors(no_triage), [])
    def test_placeholder_evidence_is_rejected(self):
        # 流式映射里裸 `}` 会截断值，带花括号的占位符只可能以引号形态出现
        for junk in ("TODO", "TBD", "待补", "N/A", "-", '"{回归记录}"', "<回归记录>"):
            errors = self._errors(self._with_bug(f"  - {{id: BUG-002, severity: S2, status: 已验证关闭, verified_by: {junk}}}"))
            self.assertTrue(any("占位符" in e for e in errors), (junk, errors))

    def test_similar_key_name_is_not_evidence(self):
        errors = self._errors(self._with_bug("  - {id: BUG-002, severity: S2, status: 已验证关闭, x_verified_by: 回归清单 TC-07}"))
        self.assertTrue(any("缺 verified_by" in e for e in errors), errors)

    def test_malformed_a_count_is_error(self):
        for bad in ("  A: ?", "  A: -1", ""):
            block = GOOD.replace("  A: 1", bad) if bad else re.sub(r"(?m)^  A: 1\n", "", GOOD)
            errors = self._errors(block)
            self.assertTrue(any(e.startswith("E7") and "A 类计数" in e for e in errors), (bad, errors))

    def test_a_class_with_exit_code_three_is_error(self):
        errors = self._errors(GOOD.replace("exit_code_hint: 1", "exit_code_hint: 3"))
        self.assertTrue(any("exit_code_hint=3" in e for e in errors), errors)

    def test_exit_code_two_requires_c_majority_when_a_exists(self):
        block = GOOD.replace("exit_code_hint: 1", "exit_code_hint: 2")          # A=1, C=0 → 不是环境主导
        self.assertTrue(any("C 类未过半" in e for e in self._errors(block)), self._errors(block))
        env = GOOD.replace("exit_code_hint: 1", "exit_code_hint: 2").replace("  A: 1", "  A: 1").replace("  C: 0", "  C: 9")
        self.assertFalse(any("C 类未过半" in e for e in self._errors(env)), self._errors(env))


if __name__ == "__main__":
    unittest.main()
