#!/usr/bin/env python3
"""探索笔记校验器回归（explore_note_check.py）。

为什么需要：`exploratory-testing` 的六节结构与风险五要素此前只写在 Schema 散文里，
无任何机器门。实测代价（同一任务的两份真实产物）：Round 17 之前 10 条风险 **0 条**带
`verification`，之后 10/10 —— 字段有效但无强制，换模型/旧产物即漏。
本组用例钉住：结构缺失必须报错、条目字段缺失只告警（不阻断）、且**真实产物**能被区分。
"""
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "skills/core/scripts"))
import explore_note_check as enc  # noqa: E402

GOOD = """# 探索笔记：文档分享与权限

## Charter（本轮探索的使命）
- **目标**：分享后权限会不会漏
- **范围**：分享弹窗、链接访问、邀请与通知
- **时长 / 停点**：时间盒 2 小时；停点 = 风险清单满 10 条

## 系统理解（探索中修正）
- 四种链接范围，默认「组织内」；文档 id 级访问控制

## 风险清单（每条带证据标注）
- **R1**｜权限收窄后存在缓存窗口期｜level: Critical｜evidence: E3 · 观察 #3 + 截图｜verification: 单次样本｜confidence: high｜status: hypothesis

## 测试想法（后续转化为正式用例的候选）
- 关闭分享的缓存窗口对称验证 → 建议归属：可直接转用例

## 发现的 Bug（现象 + 复现步骤 + 证据；未定性，标 Hypothesis）
- B1｜@ 提及可让非分享对象读到全文｜Hypothesis，待 Owner 定性

## 未解之谜（需要用户/开发澄清的问题）
- Q1：范围变更是否写审计日志？
"""


class ExploreNoteCheckTests(unittest.TestCase):
    def _codes(self, text):
        errors, warnings = enc.check(text)
        return ([e.split(" ")[0] for e in errors], [w.split(" ")[0] for w in warnings])

    def test_good_note_passes(self):
        self.assertEqual(self._codes(GOOD), ([], []))

    def test_missing_section_is_error(self):
        bad = GOOD.replace("## 未解之谜（需要用户/开发澄清的问题）\n- Q1：范围变更是否写审计日志？\n", "")
        errors, _ = self._codes(bad)
        self.assertIn("E1", errors)

    def test_charter_missing_stop_point_is_error(self):
        bad = GOOD.replace("- **时长 / 停点**：时间盒 2 小时；停点 = 风险清单满 10 条\n", "")
        errors, _ = self._codes(bad)
        self.assertIn("E2", errors)

    def test_risks_without_any_level_is_error(self):
        """整份笔记没有任何 level = 等于未评级（不是单条遗漏，是系统性缺失）。"""
        bad = GOOD.replace("｜level: Critical", "")
        errors, _ = self._codes(bad)
        self.assertIn("E3", errors)

    def test_missing_verification_is_warning_only(self):
        """缺 verification 是声明完整性，告警不阻断（门级判据同 W5/V6 的先例）。"""
        bad = GOOD.replace("｜verification: 单次样本", "")
        errors, warnings = self._codes(bad)
        self.assertEqual(errors, [])
        self.assertIn("W1", warnings)

    def test_missing_confidence_or_status_is_warning(self):
        bad = GOOD.replace("｜confidence: high", "").replace("｜status: hypothesis", "")
        _, warnings = self._codes(bad)
        self.assertIn("W2", warnings)

    def test_evidence_without_level_is_warning(self):
        bad = GOOD.replace("E3 · 观察 #3 + 截图", "观察 #3 + 截图")
        _, warnings = self._codes(bad)
        self.assertIn("W3", warnings)

    def test_ideas_without_owner_is_warning(self):
        bad = GOOD.replace(" → 建议归属：可直接转用例", "")
        _, warnings = self._codes(bad)
        self.assertIn("W4", warnings)

    def test_bug_without_hypothesis_mark_is_warning(self):
        bad = GOOD.replace("｜Hypothesis，待 Owner 定性", "｜已确认漏洞")
        _, warnings = self._codes(bad)
        self.assertIn("W5", warnings)

    def test_cli_exit_codes(self):
        with tempfile.TemporaryDirectory() as td:
            ok = Path(td) / "ok.md"; ok.write_text(GOOD, encoding="utf-8")
            self.assertEqual(enc.main([str(ok)]), 0)
            bad = Path(td) / "bad.md"; bad.write_text("# 空笔记\n", encoding="utf-8")
            self.assertEqual(enc.main([str(bad)]), 1)


class RealHeadingAndRiskLayoutTests(unittest.TestCase):
    """章节按真实标题判、风险条目按归档里的全部真实写法判（Devin 评审 PR #14，2026-11-30 复现）。

    触发场景：①`_section_body` 对全文做子串查找——行内代码里出现「## 未解之谜」就算该节存在，
    标题里带 Charter 字样还能顶替真正的 Charter 节；②风险条目只认 `[-*] R1` 列表行——表格行、
    `### R1：` 小标题、`**R1**：` 加粗段落、编号条目既不触发 E3 也不触发 W1–W3。归档 23 份笔记里
    表格 6 份、小标题 2 份；回放核对：8 处旧 E3 是误报（评级写在子项里），2 处新 E3 是真问题。
    """

    RATED = "｜level: Critical｜evidence: E3｜verification: 单次样本｜confidence: high｜status: fact"

    def _note(self, risk_block, ideas="- 缓存窗口 → 可直接转用例\n"):
        return ("# 探索笔记：分享\n\n## Charter（本轮探索的使命）\n- 目标：权限\n- 范围：分享\n- 停点：10 条\n\n"
                "## 系统理解\n- 入口\n\n## 风险清单\n" + risk_block + "\n\n## 测试想法\n" + ideas +
                "\n\n## 发现的 Bug\n\n本轮未确认任何缺陷。\n\n## 未解之谜\n- 无\n")

    def _codes(self, text):
        errors, warnings = enc.check(text)
        return [e.split(" ")[0] for e in errors], [w.split(" ")[0] for w in warnings]

    # ---- 章节识别 ----
    def test_inline_code_mention_does_not_count_as_a_section(self):
        text = self._note("- R1：缓存" + self.RATED)
        broken = text.replace("## 未解之谜\n- 无\n", "").replace("## 发现的 Bug\n- 无\n",
                                                              "## 发现的 Bug\n- 无\n- 其余见 `## 未解之谜`\n")
        self.assertIn("E1", self._codes(broken)[0])

    def test_title_mentioning_charter_does_not_replace_charter_section(self):
        text = self._note("- R1：缓存" + self.RATED).replace(
            "## Charter（本轮探索的使命）\n- 目标：权限\n- 范围：分享\n- 停点：10 条\n\n", "# 探索笔记： Charter 排期\n\n")
        errors, _ = self._codes(text)
        self.assertIn("E1", errors)
        self.assertNotIn("E2", errors)   # 节已缺，不再叠一条「Charter 缺要素」

    def test_numbered_headings_and_synonym_section_names_are_recognized(self):
        """归档里 `## 2. 系统理解 (基于观察)`、`## 7. 待澄清清单 (…)` 曾被子串匹配漏判成缺节。"""
        text = (self._note("- R1：缓存" + self.RATED)
                .replace("## 系统理解", "## 2. 系统理解 (基于观察)")
                .replace("## 测试想法", "## 4. 测试想法 (Test Ideas)")
                .replace("## 未解之谜", "## 7. 待澄清清单 (Clarification Needed)"))
        self.assertNotIn("E1", self._codes(text)[0])

    def test_whole_note_wrapped_in_an_outer_fence_is_unwrapped(self):
        text = "```markdown\n" + self._note("- R1：缓存" + self.RATED) + "```\n"
        self.assertEqual(self._codes(text)[0], [])

    def test_heading_hash_inside_a_code_block_is_not_a_section(self):
        text = self._note("- R1：缓存" + self.RATED).replace(
            "## 未解之谜\n- 无\n", "## 附：命令记录\n```bash\necho '## 未解之谜'\n```\n")
        self.assertIn("E1", self._codes(text)[0])

    # ---- 风险条目形态 ----
    def test_unrated_risks_in_every_layout_raise_e3(self):
        for block in ("| 编号 | 风险 |\n|---|---|\n| R1 | 缓存窗口期 |\n| R2 | 评论通知绕过权限 |",     # 表格
                      "### R1：缓存窗口期\n- 描述：A\n### R2：评论通知绕过权限\n- 描述：B",           # 小标题
                      "1. R1 缓存窗口期（无评级）",                                                       # 编号行
                      "**R1**：缓存窗口期\n\n- evidence: E3\n\n**R2**：评论通知绕过权限\n\n- evidence: E3",  # 加粗段落
                      "1. **[Hypothesis] 链接范围收紧存在权限缓存延迟窗口**\n   - 证据等级：E3"):          # 无 R 编号的编号条目
            with self.subTest(block=block.splitlines()[0][:24]):
                self.assertIn("E3", self._codes(self._note(block))[0])

    def test_rated_risks_in_nested_layouts_pass(self):
        blocks = {
            "paragraph + sub-bullets (level:)":
                "**R1**：缓存窗口期\n\n- evidence: E3 / 截图\n- Impact: 4\n- Likelihood: 5\n- level: **Critical**（20）\n"
                "- confidence: high\n- status: fact",
            "list + sub-bullets (derived level, bold labels)":
                "- **R1**：缓存窗口期\n  - evidence: E3 | 截图\n  - **confidence**：high\n"
                "  - Impact: 5 × Likelihood: 5 = 25 → **Critical**\n  - **status**：fact",
            "sub-headings with bold labels":
                "### R1：缓存窗口期\n- **evidence**：E3（截图）\n- **Impact**：5 × **Likelihood**：3 = 15 → **High**\n"
                "- **confidence**：high\n- **status**：hypothesis",
            "table with a rating column":
                "| 编号 | 风险描述 | 证据等级 | Confidence | Status | Impact × Likelihood |\n|---|---|---|---|---|---|\n"
                "| R1 | 缓存窗口期 | E4（截图） | 高 | fact | 高 |",
            "id with parenthetical level":
                "- **R1 (High)**：缓存窗口期｜evidence: E3 (a.png)｜confidence: high｜status: fact",
        }
        for name, block in blocks.items():
            with self.subTest(layout=name):
                errors, warnings = self._codes(self._note(block))
                self.assertNotIn("E3", errors)
                self.assertNotIn("W2", warnings)   # 加粗标签 / 表头列里的 confidence、status 必须被认出来
                self.assertNotIn("W3", warnings)

    def test_confidence_value_is_not_a_rating(self):
        """`confidence: high` 是评级输入不是结论：删掉 level 后仍须判未评级。"""
        block = "- R1：缓存窗口期｜evidence: E3｜verification: 单次样本｜confidence: high｜status: fact"
        self.assertIn("E3", self._codes(self._note(block))[0])

    def test_missing_field_inside_nested_item_is_still_reported(self):
        block = ("- **R1**：缓存窗口期\n  - evidence: E3 | 截图\n  - confidence: high\n"
                 "  - Impact: 5 × Likelihood: 5 = 25 → **Critical**\n  - status: fact")
        self.assertIn("W1", self._codes(self._note(block))[1])   # 没有 verification

    def test_numbered_list_items_count_as_ideas(self):
        text = self._note("- R1：缓存" + self.RATED, ideas="1. 缓存窗口 → 可直接转用例\n2. @ 通知 → 可直接转用例\n")
        self.assertNotIn("W4", self._codes(text)[1])

    def test_public_examples_reflect_their_real_fields(self):
        with_skills = (REPO / "examples" / "comparisons" / "exploratory-notes_with-skills.md").read_text(encoding="utf-8")
        errors, warnings = self._codes(with_skills)
        self.assertEqual(errors, [])                       # `### R1：` 小标题形态的风险都带了等级
        self.assertIn("W4", warnings)                     # 历史产物的测试想法确实没标归属
        self.assertIn("W1", warnings)                     # 也确实没有 verification


if __name__ == "__main__":
    unittest.main()
