#!/usr/bin/env python3
"""Bug 条目校验器回归（bug_entry_check.py）。

为什么需要：`core/report-template.md` §3 规定 Bug 条目 13 字段（8 基础 + 5 扩展），
`bug-analysis` 另有硬纪律（根因标 status Inference/Verified、Severity 用 S 系、证据标 E0–E4），
此前无任何机器校验。本组用例钉住：真实产物形态必须通过、每类缺陷必须被抓。
"""
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "skills/core/scripts"))
import bug_entry_check as bec  # noqa: E402

GOOD = """# Bug 条目 — 2026-11-09

### BUG-2077 行号提示错位

- **严重程度**: S2（体验问题：不阻断，仅提示偏移）
- **状态**: 新建
- **发现方式**: 手动执行
- **复现步骤**:
  1. 准备 CSV
  2. 导入
- **预期行为**: 提示第 3 行
- **实际行为**: 提示第 4 行
- **证据**: E0 用户报告 / E2 代码（`importer.py:38`）
- **环境**: staging-2
- **根因分析**:（根因：`importer.py:38` 的 `+1`）
  - **Root Cause**（status: Inference｜evidence: E2 `importer.py:38`）：多余 +1 导致偏移
  - **排除项**（evidence: E2）：解析逻辑本身正确
- **影响范围**:（五面）
  - **功能面**：所有校验失败行偏移 +1
- **Severity 依据**: 仅提示偏移，无数据错误 → S2
- **修复建议**（方向，不写补丁）:
  1. 统一行号口径
- **回归建议**:
  - 修复验证用例 TC-08-01
"""


class BugEntryCheckTests(unittest.TestCase):
    def test_real_world_shape_passes(self):
        self.assertEqual(bec.check(GOOD)[0], [])

    def test_missing_field_is_error(self):
        text = GOOD.replace("- **回归建议**:\n  - 修复验证用例 TC-08-01\n", "")
        self.assertTrue(any(e.startswith("E1") and "回归建议" in e for e in bec.check(text)[0]))

    def test_p_level_severity_is_error(self):
        text = GOOD.replace("S2（体验问题", "P2（体验问题")
        self.assertTrue(any(e.startswith("E2") for e in bec.check(text)[0]))

    def test_missing_root_cause_status_is_error(self):
        text = GOOD.replace("status: Inference｜", "")
        self.assertTrue(any(e.startswith("E3") for e in bec.check(text)[0]))

    def test_prose_mention_of_verified_does_not_count(self):
        """字段别处写"可升级为 Verified"不能替代 Root Cause 行上的标注。"""
        text = GOOD.replace("status: Inference｜", "").replace(
            "多余 +1 导致偏移", "多余 +1 导致偏移（补齐运行证据后可升级为 Verified）")
        self.assertTrue(any(e.startswith("E3") for e in bec.check(text)[0]))

    def test_missing_file_line_is_warning(self):
        text = GOOD.replace("`importer.py:38`", "相关实现").replace("importer.py:38`", "实现")
        self.assertIn("W2", [w.split(" ")[0] for w in bec.check(text)[1]])

    def test_patch_style_fix_is_warning(self):
        text = GOOD.replace("  1. 统一行号口径",
                            "```python\ndef fix():\n    return 1\n```")
        self.assertIn("W3", [w.split(" ")[0] for w in bec.check(text)[1]])

    def test_empty_regression_advice_is_warning(self):
        text = GOOD.replace("  - 修复验证用例 TC-08-01", "  TODO")
        self.assertIn("W4", [w.split(" ")[0] for w in bec.check(text)[1]])

    def test_cli_exit_codes(self):
        with tempfile.TemporaryDirectory() as td:
            ok = Path(td) / "ok.md"; ok.write_text(GOOD, encoding="utf-8")
            self.assertEqual(bec.main([str(ok)]), 0)
            bad = Path(td) / "bad.md"; bad.write_text("# 空\n", encoding="utf-8")
            self.assertEqual(bec.main([str(bad)]), 1)


class MultiRecordAndSeverityTests(unittest.TestCase):
    """多条目逐条校验 + 定级严格性（Devin 评审 PR #14，2026-11-30 复现）。

    触发场景：此前把全文字段汇总成一张表、字段值只取首次出现——第二条起的条目缺字段或
    定级非法都能借第一条的字段蒙混过关；严重程度标签在但值为空、或写成 `S2/P0`，也都放行。
    归档真实产物的合法定级只有 `S2` / `S2（体验问题）` 两种形态，规则据此收紧。
    """

    SECOND = "\n### BUG-2078: 优惠券面额上限未校验\n\n"

    def _second(self, body):
        return GOOD + self.SECOND + body

    def test_second_defect_cannot_borrow_first_defect_fields(self):
        errors, _ = bec.check(self._second("- **严重程度**: P0\n"))
        self.assertTrue(any(e.startswith("E1") and "复现步骤" in e and "BUG-2078" in e for e in errors), errors)
        self.assertTrue(any(e.startswith("E2") and "BUG-2078" in e for e in errors), errors)
        self.assertFalse(any("BUG-2077" in e for e in errors), errors)   # 第一条仍然合规

    def test_second_defect_in_prose_without_fields_is_error(self):
        errors, _ = bec.check(GOOD + "\n### BUG-2078: 另一个缺陷\n\n此缺陷复现稳定，待修复。\n")
        self.assertTrue(any(e.startswith("E1") and "BUG-2078" in e for e in errors), errors)

    def test_second_defect_with_blank_severity_is_error(self):
        errors, _ = bec.check(self._second("- **严重程度**:\n- **状态**: 新建\n"))
        self.assertTrue(any("严重程度为空" in e and "BUG-2078" in e for e in errors), errors)

    def test_two_complete_defects_pass(self):
        body = GOOD.split("### BUG-2077 行号提示错位", 1)[1]
        errors, _ = bec.check(GOOD + self.SECOND + body.replace("importer.py:38", "coupon.py:12"))
        self.assertEqual(errors, [])

    def test_title_only_level1_heading_is_not_a_record(self):
        """`# BUG-2077 根因分析报告` 后紧跟 `### BUG-2077: …` 条目：一级标题不是一条缺字段的条目。"""
        errors, _ = bec.check("# BUG-2077 根因分析报告\n\n" + GOOD.replace("# Bug 条目 — 2026-11-09\n\n", ""))
        self.assertEqual(errors, [])

    def test_free_form_report_without_fields_still_fails(self):
        """归档里无 skill 一侧的自由报告（只有一级标题 + 散文）仍须报缺字段。"""
        errors, _ = bec.check("# BUG-2077 根因分析报告\n\n## 1. 根因定位\n\n- **缺陷位置**：importer.py\n")
        self.assertTrue(any(e.startswith("E1") for e in errors), errors)

    def test_blank_severity_is_error(self):
        errors, _ = bec.check(GOOD.replace("S2（体验问题：不阻断，仅提示偏移）", ""))
        self.assertTrue(any("严重程度为空" in e for e in errors), errors)

    def test_mixed_severity_classification_is_error(self):
        for bad in ("S2/P0", "P1/S2", "S0/S1/S2"):
            errors, _ = bec.check(GOOD.replace("S2（体验问题：不阻断，仅提示偏移）", bad))
            self.assertTrue(any("定级不唯一" in e for e in errors), bad)

    def test_unambiguous_severity_forms_pass(self):
        for ok in ("S2（体验问题）", "S2", "S1（安全面上浮一级后的落点）", "高（S1）",
                   "S2（体验问题；对应用例优先级 P1）"):
            errors, _ = bec.check(GOOD.replace("S2（体验问题：不阻断，仅提示偏移）", ok))
            self.assertEqual([e for e in errors if e.startswith("E2")], [], ok)

    def test_p_series_in_explanatory_text_is_warning_not_error(self):
        errors, warnings = bec.check(
            GOOD.replace("S2（体验问题：不阻断，仅提示偏移）", "S2（体验问题；对应用例优先级 P1）"))
        self.assertEqual([e for e in errors if e.startswith("E2")], [])
        self.assertTrue(any(w.startswith("W5") for w in warnings), warnings)


class StatusReceiptTests(unittest.TestCase):
    """E4 状态证据收据：非"新建"的状态必须带依据（report-template §3 状态行口径）。"""

    def _errors(self, status_line, extra=""):
        block = GOOD.replace("- **状态**: 新建", status_line + extra)
        return [e for e in bec.check(block)[0] if e.startswith("E4")]

    def test_new_status_needs_nothing(self):
        self.assertEqual(self._errors("- **状态**: 新建"), [])

    def test_awaiting_verification_needs_round_count(self):
        self.assertEqual(len(self._errors("- **状态**: 已修复待验证")), 1)
        self.assertIn("复验轮次", self._errors("- **状态**: 已修复待验证")[0])
        self.assertEqual(self._errors("- **状态**: 已修复待验证", "\n- **复验轮次**: 1"), [])

    def test_verified_closed_needs_evidence_note(self):
        errors = self._errors("- **状态**: 已验证关闭")
        self.assertEqual(len(errors), 1)
        self.assertIn("验证依据", errors[0])
        self.assertEqual(self._errors("- **状态**: 已验证关闭（回归清单_20261201.md TC-07 通过）"), [])

    def test_wontfix_needs_reason(self):
        self.assertEqual(len(self._errors("- **状态**: 不予修复")), 1)
        self.assertEqual(self._errors("- **状态**: 不予修复（产品裁决：影响面极小，下版处理）"), [])
        self.assertEqual(self._errors("- **状态**: 不予修复——裁决依据见 2026-12-01 评审记录"), [])
    def test_unknown_status_word_is_error(self):
        errors = self._errors("- **状态**: 关闭")
        self.assertEqual(len(errors), 1)
        self.assertIn("不在 新建", errors[0])

    def test_round_count_must_be_a_non_negative_integer(self):
        for bad in ("-1", "1.5", "attempt 2", "两轮"):
            self.assertEqual(len(self._errors("- **状态**: 已修复待验证", f"\n- **复验轮次**: {bad}")), 1, bad)
        self.assertEqual(self._errors("- **状态**: 已修复待验证", "\n- **复验轮次**: 0"), [])


if __name__ == "__main__":
    unittest.main()
