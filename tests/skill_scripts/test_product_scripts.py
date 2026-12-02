#!/usr/bin/env python3
"""随产品分发脚本的回归测试（validate_schema / scan_signals / validate_skills）。

不依赖 eval/（本地评测链路），公开检出与维护者本地均可跑：
    python3 -m unittest discover -s tests -p "test_product_scripts.py" -v

测试锚定的都是已发生过或高价值的失败形态：
- 零用例骗绿（顶层 key 拼错时校验器曾全绿放行）
- 路径基准约定（references/ 内相对路径曾出现两种互斥基准并存）
- YAML 转义 sanitize 的顺序硬约束（截断落在转义对中间会产生非法 YAML）
- GBK 输入（中文 Windows 环境高发）
"""
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "skills" / "core" / "scripts"))
sys.path.insert(0, str(REPO / "scripts" / "gates"))
sys.path.insert(0, str(REPO / "scripts" / "install"))   # skills_cli_smoke 按裸名导入同目录的 verify_install

import scan_signals       # noqa: E402
import validate_schema    # noqa: E402
import report_meta_check as rmc   # noqa: E402
import benchmark_run as br        # noqa: E402
import validate_skills    # noqa: E402

GOOD_CASES_YAML = """test_cases:
  - id: TC-01-01
    title: 正常用例
    priority: P0
    type: functional
    steps:
      - 打开页面
    expected:
      - 显示正常
"""
MIN_MARKMAP = "## 模块\n- TC-01-01 测试\n"


class ValidateSchemaCliTests(unittest.TestCase):
    """validate_schema.py main() 的退出码契约（agent 按退出码判定门禁）。"""

    def _run(self, files):
        return validate_schema.main([str(p) for p in files])

    def test_empty_cases_fails_not_green(self):
        """YAML 合法但零用例（顶层 key 拼错形态）必须 FAIL，防骗绿。"""
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            md, yml = td / "case.md", td / "s.yaml"
            md.write_text(MIN_MARKMAP, encoding="utf-8")
            yml.write_text("test_case:\n  TC-01-01:\n    title: 错误顶层key\n", encoding="utf-8")
            self.assertEqual(self._run([md, yml]), 1)

    def test_valid_cases_pass(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            md, yml = td / "case.md", td / "s.yaml"
            md.write_text(MIN_MARKMAP, encoding="utf-8")
            yml.write_text(GOOD_CASES_YAML, encoding="utf-8")
            self.assertEqual(self._run([md, yml]), 0)

    def test_non_utf8_input_fails_with_message(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            md, yml = td / "case.md", td / "gbk.yaml"
            md.write_text(MIN_MARKMAP, encoding="utf-8")
            yml.write_bytes("test_cases:\n  - id: TC-01-01\n    title: 中文GBK\n".encode("gbk"))
            self.assertEqual(self._run([md, yml]), 1)


BAD_SCHEMA_YAML = """test_cases:
  - id: TC-09-99
    title: "创建优惠券 {名称}"
    priority: P9
    type: weird
"""


class ValidateSchemaNoPyyamlTests(unittest.TestCase):
    """无 PyYAML 时模式一不得报绿（门禁缺依赖 = 不能绿）。

    触发场景（2026-11-30 实测）：系统 python3 通常不带 PyYAML，降级 lint 只查引号配对，
    枚举 / 占位符 / TC 一致性 / 零用例防线全部没跑，却输出「✅ 校验通过」exit 0——
    一份带 5 处错误的 schema 被放行，agent 据此把闸门当成已通过。
    """

    def _run_degraded(self, yml_text):
        import contextlib
        import io
        from unittest import mock
        with tempfile.TemporaryDirectory() as td, mock.patch.dict(sys.modules, {"yaml": None}):
            td = Path(td)
            md, yml = td / "case.md", td / "s.yaml"
            md.write_text(MIN_MARKMAP, encoding="utf-8")
            yml.write_text(yml_text, encoding="utf-8")
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = validate_schema.main([str(md), str(yml)])
        return rc, buf.getvalue()

    def test_bad_schema_without_pyyaml_is_not_green(self):
        rc, out = self._run_degraded(BAD_SCHEMA_YAML)
        self.assertEqual(rc, 1)
        self.assertNotIn("✅", out)
        self.assertIn("未安装 PyYAML", out)

    def test_good_schema_without_pyyaml_still_cannot_be_certified(self):
        """没有解析器就无法证明 schema 合规——合法 schema 同样不得报通过，且提示指向安装而非改文件。"""
        rc, out = self._run_degraded(GOOD_CASES_YAML)
        self.assertEqual(rc, 1)
        self.assertNotIn("✅", out)
        self.assertIn("pip install pyyaml", out)


TEN_AXES_FLOW = """test_strategy:
  type_scope:
    performance: { decision: include, depth: light, signals: ["s"] }
    security_business: { decision: include, depth: light, signals: ["s"] }
    reliability: { decision: include, depth: light, signals: ["s"] }
    concurrency: { decision: include, depth: light, signals: ["s"] }
    compatibility: { decision: include, depth: light, signals: ["s"] }
    accessibility: { decision: include, depth: light, signals: ["s"] }
    visual: { decision: include, depth: light, signals: ["s"] }
    i18n: { decision: include, depth: light, signals: ["s"] }
    migration: { decision: include, depth: light, signals: ["s"] }
    contract_integration: { decision: include, depth: light, signals: ["s"] }
  depth_budget:
    full_axes: []
    budget_review: { headless: 未决, 依据: 保守裁剪 }
"""

TEN_AXES_BLOCK = """test_strategy:
  type_scope:
    performance:
      decision: include
      depth: light
      signals: ["s"]
    security_business:
      decision: include
      depth: light
      signals: ["s"]
    reliability:
      decision: include
      depth: light
      signals: ["s"]
    concurrency:
      decision: include
      depth: light
      signals: ["s"]
    compatibility:
      decision: include
      depth: light
      signals: ["s"]
    accessibility:
      decision: include
      depth: light
      signals: ["s"]
    visual:
      decision: include
      depth: light
      signals: ["s"]
    i18n:
      decision: include
      depth: light
      signals: ["s"]
    migration:
      decision: include
      depth: light
      signals: ["s"]
    contract_integration:
      decision: include
      depth: light
      signals: ["s"]
  depth_budget:
    full_axes: []
"""


def _strategy_errors(yaml_block):
    """把 yaml 块写成临时策略文件并返回 (退出码, 错误列表)。"""
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "测试策略.md"
        p.write_text(f"# 测试策略\n\n```yaml\n{yaml_block}```\n", encoding="utf-8")
        errors, _ = validate_schema.validate_strategy(p)
        return validate_schema.main([str(p)]), errors


class StrategyParserLineFormTests(unittest.TestCase):
    """策略 yaml 的行形态不得让轴"静默消失"——消失后的报错会指向别处。

    触发场景（2026-11-30 审计实测）：test-strategy SKILL.md 的 Schema 示例里，
    performance 行尾带 `# 该文件须真实存在` 注释、type_scope 容器行尾带说明注释。
    校验器的 flow 正则锚定行尾、容器正则要求冒号即行尾，两者都认不出带行尾注释的行：
    flow 轴被两个解析分支互相让给对方后丢失，容器被跳过则整段块式轴全丢。
    示例原样过自己的门禁会报「V1 轴缺失: performance」——轴明明在，错却指向别处。
    """

    def test_flow_axis_with_trailing_comment_is_parsed(self):
        block = TEN_AXES_FLOW.replace(
            'performance: { decision: include, depth: light, signals: ["s"] }',
            'performance: { decision: include, depth: light, signals: ["s"] }   # 压测待环境')
        rc, errors = _strategy_errors(block)
        self.assertEqual((rc, errors), (0, []))

    def test_container_line_with_trailing_comment_keeps_flow_axes(self):
        rc, errors = _strategy_errors(TEN_AXES_FLOW.replace(
            "type_scope:", "type_scope:                  # 类型域：十轴全轴必答"))
        self.assertEqual((rc, errors), (0, []))

    def test_container_line_with_trailing_comment_keeps_block_axes(self):
        """块式 + 容器行尾注释：此前十个类型轴全部报缺失（11 个错误，全部指错方向）。"""
        rc, errors = _strategy_errors(TEN_AXES_BLOCK.replace(
            "type_scope:", "type_scope:   # 类型域：十轴全轴必答"))
        self.assertEqual((rc, errors), (0, []))

    def test_hash_inside_quotes_is_not_a_comment(self):
        rc, errors = _strategy_errors(TEN_AXES_FLOW.replace(
            'signals: ["s"] }',
            'signals: ["需求 4.2 # SLA 500ms"] }   # 行尾注释', 1))
        self.assertEqual((rc, errors), (0, []))

    def test_prose_after_flow_map_is_reported_not_dropped(self):
        """`}` 之后是非注释文字（非法 YAML）：必须报出该轴，不能静默丢成「轴缺失」。"""
        rc, errors = _strategy_errors(TEN_AXES_FLOW.replace(
            'performance: { decision: include, depth: light, signals: ["s"] }',
            'performance: { decision: include, depth: light, signals: ["s"] } 这是压测'))
        self.assertEqual(rc, 1)
        self.assertTrue(any("performance" in e and "多余内容" in e for e in errors), errors)
        self.assertFalse(any("轴缺失: performance" in e for e in errors), errors)


class StrategyUnknownAxisDiagnosticsTests(unittest.TestCase):
    """轴 id 写错时要报「写错的那个键」，不能只报「某个轴缺失」。"""

    def test_hyphenated_axis_id_is_named_in_error(self):
        """矩阵小节标题写作 security-business，校验器只认 security_business（实测唯一的连字符出处）。"""
        block = TEN_AXES_FLOW.replace("security_business:", "security-business:")
        rc, errors = _strategy_errors(block)
        self.assertEqual(rc, 1)
        self.assertTrue(any("security-business" in e for e in errors), errors)

    def test_hyphenated_axis_id_in_block_style_is_named_in_error(self):
        block = TEN_AXES_BLOCK.replace("security_business:", "security-business:")
        rc, errors = _strategy_errors(block)
        self.assertEqual(rc, 1)
        self.assertTrue(any("security-business" in e for e in errors), errors)

    def test_unknown_key_under_container_is_reported(self):
        block = TEN_AXES_FLOW.replace("  depth_budget:", "    performence: { decision: exclude }\n  depth_budget:")
        rc, errors = _strategy_errors(block)
        self.assertEqual(rc, 1)
        self.assertTrue(any("performence" in e for e in errors), errors)

    def test_non_axis_flow_map_outside_containers_is_not_flagged(self):
        """scope 块里的 budget_review 等非轴 flow 映射是合法内容，不得被当成未知轴。"""
        rc, errors = _strategy_errors(TEN_AXES_FLOW)
        self.assertEqual((rc, errors), (0, []))

    def test_real_missing_axis_is_still_reported(self):
        """负对照：真缺轴照旧报缺失（修复不得吞掉真问题）。"""
        block = "\n".join(l for l in TEN_AXES_FLOW.split("\n") if not l.strip().startswith("migration:"))
        rc, errors = _strategy_errors(block)
        self.assertEqual(rc, 1)
        self.assertTrue(any("V1 轴缺失: migration" in e for e in errors), errors)


class StrategySkillExampleSelfGateTests(unittest.TestCase):
    """SKILL.md 里的 Schema 示例必须能过自己的门禁（示例是模型照抄的模板）。"""

    def _skill_example_block(self):
        text = (REPO / "skills" / "test-strategy" / "SKILL.md").read_text(encoding="utf-8")
        import re
        blocks = [b for b in re.findall(r"```yaml\n(.*?)```", text, re.S) if "test_strategy:" in b]
        self.assertTrue(blocks, "SKILL.md 中找不到 Schema 示例 yaml 块")
        return blocks[0]

    def test_example_passes_strategy_gate(self):
        block = self._skill_example_block()
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            (td / "测试策略.md").write_text(f"# 测试策略\n\n```yaml\n{block}```\n", encoding="utf-8")
            # 示例的 performance 轴引用移交包，V5 要求该文件真实存在——按示例说明一并落盘
            (td / "专项移交_性能_20260901.yaml").write_text("axis: performance\n", encoding="utf-8")
            errors, _ = validate_schema.validate_strategy(td / "测试策略.md")
            rc = validate_schema.main([str(td / "测试策略.md")])
        self.assertEqual((rc, errors), (0, []))

    def test_example_is_valid_yaml_for_a_standard_parser(self):
        """示例须能被标准 YAML 解析器读取（下游任何 yaml.safe_load 都不该在示例写法上炸）。"""
        import re
        block = self._skill_example_block()
        code = "\n".join(line for line in block.split("\n") if not line.strip().startswith("#"))
        code = re.sub(r"[ \t]+#.*$", "", code, flags=re.M)   # 去掉行尾注释后再解析
        try:
            import yaml
        except ImportError:  # pragma: no cover
            self.skipTest("PyYAML 缺失")
        doc = yaml.safe_load(code)
        self.assertEqual(len(doc["test_strategy"]["type_scope"]), 10)


GOOD_CASE_MD = """# 优惠券 测试用例
**功能简介**：创建优惠券。**角色**：运营 → 创建。

**环境与账号**：后台 → 券工场；运营账号 test-operator。

**术语表**：无。

**图例**：P0=冒烟 / P1=常规 / P2=边界。

## 1. 创建
- **TC-01-01 正常创建** [P0]
  - 操作步骤: 1. 填写名称与面额 2. 点击提交
  - 预期结果: 列表出现新优惠券
"""


class BenchmarkRunScoringTests(unittest.TestCase):
    """benchmark_run 的 clean 判定：闸门退出码非 0 就是没过，不管错误行解析出来没有。

    触发场景（2026-11-30 审计实测）：clean 只看解析出的错误条数，而错误行只认 `E ` 前缀——
    case_lint 输出 `E3  行…`、validate_schema 输出 `✗ V1…`，永远匹配不到。结果 cases 与
    strategy 两类主产物的 clean 恒为 True：含真实 E3 的用例文件、含 2 个 V 错误的策略文件
    都被汇总成「清洁率 100%」。另外 cases 类型对 markmap 单文件调用 validate_schema，
    等于按策略模式校验用例文件，每个合法用例文件都必然 exit 1。
    """

    def _score(self, text, name, extra=None):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            p = td / name
            p.write_text(text, encoding="utf-8")
            for n, c in (extra or {}).items():
                (td / n).write_text(c, encoding="utf-8")
            return br.score_file(p)

    def test_case_file_with_real_error_is_not_clean(self):
        r = self._score((REPO / "skills/test-case-writing/templates/markmap_template.md").read_text(encoding="utf-8"),
                        "测试用例_markmap.md")
        self.assertFalse(r["clean"], r)
        self.assertGreaterEqual(r["total_errors"], 1)
        self.assertTrue(any("E3" in e for e in r["gate_results"]["case_lint.py"]["errors"]), r["gate_results"])

    def test_strategy_with_real_error_is_not_clean(self):
        block = TEN_AXES_FLOW.replace(
            'performance: { decision: include, depth: light, signals: ["s"] }', "")
        r = self._score(f"# 测试策略\n\n```yaml\n{block}```\n", "测试策略_x.md")
        self.assertFalse(r["clean"], r)
        self.assertTrue(any("V1" in e for e in r["gate_results"]["validate_schema.py"]["errors"]), r["gate_results"])

    def test_clean_case_file_without_sibling_schema_skips_dual_gate_explicitly(self):
        """没有配套 schema 时不跑双文件校验——必须显式记 skipped，不能按策略模式硬跑出假红。"""
        r = self._score(GOOD_CASE_MD, "测试用例_markmap.md")
        self.assertTrue(r["clean"], r)
        self.assertEqual(r["gate_results"]["case_lint.py"]["exit_code"], 0)
        self.assertTrue(r["gate_results"]["validate_schema.py"].get("skipped"), r["gate_results"])
        self.assertEqual(r["gates_skipped"], 1)

    def test_case_file_with_sibling_schema_runs_dual_mode(self):
        bad = "test_cases:\n  - id: TC-09-99\n    title: \"{名称}\"\n    priority: P9\n    type: weird\n"
        r = self._score(GOOD_CASE_MD, "测试用例_markmap.md", {"测试用例.schema.yaml": bad})
        self.assertFalse(r["clean"], r)
        self.assertIn("孤儿", " ".join(r["gate_results"]["validate_schema.py"]["errors"]))
        r_ok = self._score(GOOD_CASE_MD, "测试用例_markmap.md", {
            "测试用例.schema.yaml": "test_cases:\n  - id: TC-01-01\n    title: 正常创建\n    priority: P0\n"
                                    "    type: functional\n    steps:\n      - 提交\n    expected:\n      - 成功\n"})
        self.assertTrue(r_ok["clean"], r_ok)
        self.assertEqual(r_ok["gates_skipped"], 0)

    def test_gate_crash_is_counted_as_not_clean(self):
        """校验器进程异常退出（退出码 2、无输出）：必须按失败计，不能因"错误数 0"判 clean。"""
        import subprocess as sp
        from unittest import mock
        crashed = sp.CompletedProcess(args=[], returncode=2, stdout="", stderr="Traceback (most recent call last): …")
        with tempfile.TemporaryDirectory() as td, mock.patch.object(br.subprocess, "run", return_value=crashed):
            p = Path(td) / "案例_markmap.md"
            p.write_text(GOOD_CASE_MD, encoding="utf-8")
            r = br.score_file(p)
        self.assertFalse(r["clean"], r)
        self.assertTrue(all("退出码 2" in e for g in r["gate_results"].values()
                            for e in g.get("errors", [])), r["gate_results"])
        self.assertEqual(r["gates_passed"], 0)


class StrategyFencePlacementTests(unittest.TestCase):
    """scope 键在文件里、却不在闭合的 ```yaml 块里时，报错要指向真正的原因。

    触发场景（2026-12-01 发版前模型对照，6 份策略产出里 2 份）：弱档模型开了 ```yaml 忘了收尾，
    整份文档余下内容都成了代码块；校验器只报「未找到含 type_scope 的 yaml 代码块」，
    把人引向补章节而不是补一行结束围栏。
    """

    def _errors(self, text):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "测试策略.md"
            p.write_text(text, encoding="utf-8")
            return validate_schema.validate_strategy(p)[0]

    def test_unclosed_yaml_fence_is_named_with_its_line(self):
        text = "# 测试策略\n\n```yaml\n" + TEN_AXES_FLOW.replace("```\n", "") + "\n\n## 待澄清\n\n- Q1: 是否有 UI？\n"
        errors = self._errors(text)
        self.assertTrue(any("未闭合" in e and "第 3 行" in e for e in errors), errors)
        self.assertFalse(any("未找到含 type_scope" in e for e in errors), errors)

    def test_scope_outside_a_yaml_fence_is_named(self):
        text = "# 测试策略\n\n```yml\n" + TEN_AXES_FLOW + "```\n"      # 闭合的块，但信息串不是 yaml
        errors = self._errors(text)
        self.assertTrue(any("代码块之外" in e for e in errors), errors)

    def test_unrelated_unclosed_fence_does_not_hide_a_closed_scope_block(self):
        text = "# 测试策略\n\n```yaml\n" + TEN_AXES_FLOW + "\n\n```text\n未闭合的无关代码块\n"
        self.assertEqual(self._errors(text), [])


class BenchmarkRunDevinRegressionTests(unittest.TestCase):
    """benchmark_run 的三处漏判（Devin 评审 PR #14，2026-11-30 复现）。

    - `--dir` 用「路径里不含 skills/ 子串」排除仓库自身文件：检出目录叫 qa-skills 时，绝对路径下
      所有产物被静默排除，汇总 0 份、清洁率 0% 且 exit 0（审计当晚自己的 A/B 评分就撞上了）；
    - 用例与同目录的测试策略明明放在一起，却没把 `--strategy` 传给双文件校验，未覆盖的 High 风险照样 clean；
    - 内容回退里「专项移交包」四个字命中即判 handoff（该类型没有校验器）——归档 16 份含 type_scope
      的策略只因正文提到移交就被跳过。
    """

    GOOD_SCHEMA = ("test_cases:\n  - id: TC-01-01\n    title: 正常创建\n    priority: P0\n    type: functional\n"
                   "    steps:\n      - 填写必填项并提交\n    expected:\n      - 列表出现新优惠券\n")

    def _run(self, *argv, cwd=None):
        import json
        import subprocess
        r = subprocess.run([sys.executable, str(REPO / "skills/core/scripts/benchmark_run.py"), *argv],
                           capture_output=True, text=True, cwd=cwd)
        out = r.stdout
        return r.returncode, (json.loads(out[out.index("{"):out.rindex("}") + 1]) if "{" in out else None), r.stderr

    def test_absolute_and_relative_paths_score_identically(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "qa-skills"          # 目录名以 skills 结尾：此前触发子串过滤
            out = root / "out"; out.mkdir(parents=True)
            (out / "测试用例_markmap.md").write_text(GOOD_CASE_MD, encoding="utf-8")
            (out / "测试用例.schema.yaml").write_text(self.GOOD_SCHEMA, encoding="utf-8")
            rc_rel, rel, _ = self._run("--dir", "out", cwd=root)
            rc_abs, abspath_, _ = self._run("--dir", str(out), cwd=root)
        self.assertEqual((rc_rel, rc_abs), (0, 0))
        self.assertEqual(rel["summary"]["files_scored"], 1)       # markmap 评分；单份 .schema.yaml 不单独评分
        self.assertEqual(rel["summary"], abspath_["summary"])

    def test_repo_skills_dir_is_still_excluded(self):
        rc, data, _ = self._run("--dir", str(REPO / "skills"))   # 只有仓库自身的 skill 源文件
        self.assertEqual(rc, 1)
        self.assertIn("没有找到任何", _)

    def test_empty_run_is_not_a_success(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            self.assertEqual(self._run("--dir", str(td))[0], 1)                 # 空目录
            (td / "README.md").write_text("# notes\n", encoding="utf-8")
            self.assertEqual(self._run("--dir", str(td))[0], 1)                 # 只有无法识别类型的文件

    def test_sibling_strategy_is_passed_to_the_schema_gate(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            (td / "测试用例_markmap.md").write_text(GOOD_CASE_MD, encoding="utf-8")
            (td / "测试用例.schema.yaml").write_text(self.GOOD_SCHEMA, encoding="utf-8")
            r = br.score_file(td / "测试用例_markmap.md")
            self.assertTrue(r["clean"], r)
            self.assertEqual(r["strategy_context"], "absent")      # 同目录没有策略：如实区分，不假装核对过
            (td / "测试策略.md").write_text(
                "# 测试策略\n\n## Risk Map\n\n| 风险 | 等级 | 状态 |\n|---|---|---|\n| R1 越权 | High | 待验证 |\n",
                encoding="utf-8")
            r = br.score_file(td / "测试用例_markmap.md")
        self.assertFalse(r["clean"], r)                              # R1 没有任何用例覆盖
        self.assertEqual(r["strategy_context"], "checked")
        self.assertTrue(any("R1" in e for e in r["gate_results"]["validate_schema.py"]["errors"]), r["gate_results"])

    def test_handoff_mention_does_not_hide_a_strategy(self):
        text = "# 测试策略\n\n```yaml\n" + TEN_AXES_FLOW + "```\n\n## 专项移交包\n\n性能压测移交运维。\n"
        self.assertEqual(br.detect_type(text, "tsd-coupon__on__s0.md"), "strategy")
        r = br.score_file(self._write("tsd-coupon__on__s0.md", text))
        self.assertEqual((r["type"], r.get("skipped")), ("strategy", None))   # 进了策略闸门，而不是被跳过
        self.assertEqual(br.detect_type("axis: performance\ngoal: 压测\n", "x__on__s0.md"), "handoff")

    def _write(self, name, text):
        self._td = tempfile.TemporaryDirectory()
        self.addCleanup(self._td.cleanup)
        p = Path(self._td.name) / name
        p.write_text(text, encoding="utf-8")
        return p


class BenchmarkRunTypeRoutingContentTests(unittest.TestCase):
    """内容回退只认结构证据：引用了 TC 编号不等于用例文件。"""

    def test_docs_and_specs_that_mention_tc_ids_are_not_cases(self):
        for rel in ("examples/README.md", "examples/comparisons/e2e-spec_with-skills.md"):
            text = (REPO / rel).read_text(encoding="utf-8")
            self.assertEqual(br.detect_type(text, Path(rel).name), "unknown", rel)

    def test_case_output_without_tc_ids_is_recognized_by_heading(self):
        """无 skill 的产出没有 TC 编号，只有「# X测试用例」标题——此前判 unknown 被排除在分母外。"""
        text = "# 优惠券创建功能测试用例\n\n## 1. 界面\n- 步骤：进入页面\n- 预期：完整展示表单\n"
        self.assertEqual(br.detect_type(text, "tcw-coupon-prd__off__s7.md"), "cases")

    def test_tc_entry_in_heading_form_is_cases(self):
        text = "# 用例\n### TC-01-01 正常创建\n前置：已登录\n"
        self.assertEqual(br.detect_type(text, "x__on__s0.md"), "cases")

    def test_run_summary_naming_never_falls_back_to_content(self):
        self.assertEqual(br.detect_type("- TC-01-01 失败\n- TC-01-02 失败\n", "report.md"), "unknown")

    def test_bug_entry_mentioning_tc_ids_is_bug_entry(self):
        text = ("### BUG-2077: 导入失败行号错位\n\n- **严重程度**: S2\n- **状态**: 新建\n"
                "- **发现方式**: 手动执行\n- **复现步骤**: 1. 导入\n- **预期行为**: 第 3 行\n- **实际行为**: 第 4 行\n"
                "- **证据**: importer.py:11\n- **环境**: 测试环境\n- **根因分析**: status: Inference\n"
                "- **影响范围**: 无\n- **Severity 依据**: 体验问题\n- **修复建议**: 减一\n- **回归建议**: TC-01-07\n")
        self.assertEqual(br.detect_type(text, "bug-import-offbyone__on__s0.md"), "bug_entry")

    def test_python_comment_inside_closed_fence_is_not_a_cases_heading(self):
        """pytest 产物里的注释「# 以下测试用例…」曾被当成标题，整份脚本被送进 case_lint 报 E0（2026-12-01 发版对照实测）。"""
        text = ("# conftest.py\n```python\nimport pytest\n\n# 以下测试用例将直接使用 client fixture。\n"
                "def test_coupon_create(client):\n    assert client\n```\n")
        self.assertEqual(br.detect_type(text, "api-openapi-coupon__fix__s0.md"), "unknown")

    def test_cases_heading_after_a_closed_fence_still_routes(self):
        text = "```python\n# 测试用例注释\ndef test_x(): pass\n```\n\n## 优惠券测试用例\n- 步骤：进入页面\n"
        self.assertEqual(br.detect_type(text, "tcw-coupon-prd__off__s7.md"), "cases")

    def test_unclosed_fence_keeps_following_headings_in_scan(self):
        """围栏没闭合时保持原有行为：其后的标题照旧参与判定，不静默判 unknown。"""
        text = "```python\n# 以下测试用例\ndef test_x(): pass\n\n## 优惠券测试用例\n- 步骤：进入页面\n"
        self.assertEqual(br.detect_type(text, "tcw-coupon-prd__off__s7.md"), "cases")

    def test_heading_anchored_types_ignore_closed_fences_but_keep_yaml_evidence(self):
        for type_name, fenced in (("explore", "```md\n# 探索笔记\n```\n\n正文"), ("plan", "```md\n# 流水线执行方案\n```\n\n正文")):
            self.assertEqual(br.detect_type(fenced, "x__on__s0.md"), "unknown", type_name)
            self.assertEqual(br.detect_type(fenced.replace("```md\n", "").replace("\n```", ""), "x__on__s0.md"), type_name)
        # 策略 / 移交包的证据本来就在 yaml 围栏里，必须照旧识别
        self.assertEqual(br.detect_type("```yaml\ntype_scope:\n  functional: full\n```\n", "x__on__s0.md"), "strategy")
        self.assertEqual(br.detect_type("```yaml\naxis: performance\n```\n", "x__on__s0.md"), "handoff")

    def test_tilde_fence_and_longer_backtick_runs_are_handled(self):
        text = "~~~python\n# 测试用例：注释\ndef test_x(): pass\n~~~\n正文\n````\n# 测试用例：注释\n````\n正文\n"
        self.assertEqual(br.detect_type(text, "x__on__s0.md"), "unknown")
        self.assertEqual(br.detect_type("````\n# 注释\n```\n# 测试用例：仍在围栏内（闭栏须不短于开栏）\n````\n", "x__on__s0.md"), "unknown")


# 风险覆盖门禁（V4-终态留痕）曾对 risk-model.md §4 权威 Risk Map 格式整块失效：
# id 与 level 分行书写时逐行启发式提取为空 → 门禁静默放行（全绿通过）。
# 以下用例锚定该失败形态：跨行 yaml 记录、行内同现表格、extract 为空告警、
# exclude 轴按 schema 约定无 depth 时不得误告警。
STRATEGY_YAML_BLOCK = """test_strategy:
  type_scope:
    performance: { decision: include, depth: standard, signals: ["PRD-4.2 SLA"], risk_refs: [R1] }
    security_business: { decision: include, depth: light, signals: ["鉴权"] }
    reliability: { decision: include, depth: light, signals: ["retry"] }
    concurrency: { decision: include, depth: light, signals: ["秒杀"] }
    compatibility: { decision: include, depth: light, signals: ["有前端"] }
    accessibility: { decision: include, depth: light, signals: ["有前端"] }
    visual: { decision: include, depth: light, signals: ["有前端"] }
    i18n: { decision: exclude, rationale: "需求信号未命中；无代码仓库", scanned: ["需求信号(G)"] }
    migration: { decision: include, depth: light, signals: ["migrations/x.sql"] }
    contract_integration: { decision: include, depth: light, signals: ["外部风控"] }
  depth_budget:
    full_axes: []
"""


def _strategy_md(riskmap_block):
    return f"# 测试策略\n\n{riskmap_block}\n```yaml\n{STRATEGY_YAML_BLOCK}```\n"


RISKMAP_YAML_MULTILINE = """## Risk Map

```yaml
risk:
  id: R1
  feature: 用户删除
  impact: 5
  likelihood: 3
  level: Critical                  # 15 = 5 × 3
  evidence:
    level: E2
    source: user_service.go:124
  confidence: medium
  status: hypothesis
```
"""

RISKMAP_TABLE_INLINE = """## Risk Map

| 风险 | 等级 | 状态 |
|------|------|------|
| R1 用户删除 | Critical | 待验证 |
"""


class RiskGateExtractionTests(unittest.TestCase):
    """风险等级提取双形态 + 门禁对权威格式的实际生效（H1 回归锚）。"""

    def test_yaml_multiline_record_extracted(self):
        """risk-model.md §4 权威格式（id 与 level 分行）必须能建立映射。"""
        levels = validate_schema.extract_risk_levels(RISKMAP_YAML_MULTILINE)
        self.assertEqual(levels.get("R1"), "Critical")

    def test_inline_table_row_extracted(self):
        levels = validate_schema.extract_risk_levels(RISKMAP_TABLE_INLINE)
        self.assertEqual(levels.get("R1"), "Critical")

    def test_multiline_record_survives_multiple_risks(self):
        text = RISKMAP_YAML_MULTILINE + RISKMAP_YAML_MULTILINE.replace(
            "id: R1", "id: R2").replace("level: Critical", "level: High")
        levels = validate_schema.extract_risk_levels(text)
        self.assertEqual(levels.get("R1"), "Critical")
        self.assertEqual(levels.get("R2"), "High")

    def test_v4_terminal_trace_fires_on_authoritative_format(self):
        """挂 Critical 风险却降档且 budget_review 无留痕——权威格式下必须报错（曾静默放行）。"""
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "s.md"
            p.write_text(_strategy_md(RISKMAP_YAML_MULTILINE), encoding="utf-8")
            errors, _ = validate_schema.validate_strategy(p)
            self.assertTrue(any("V4-终态" in e and "performance" in e for e in errors))

    def test_mode1_gate_fires_on_authoritative_format(self):
        """模式一覆盖门禁：Critical 风险零 risk_ref 覆盖必须报错（曾静默放行）。"""
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "s.md"
            p.write_text(_strategy_md(RISKMAP_YAML_MULTILINE), encoding="utf-8")
            errors, warnings = [], []
            validate_schema.check_risk_coverage(
                [{"id": "TC-01-01"}], p, errors, warnings)  # 用例无 risk_ref
            self.assertTrue(any("风险覆盖" in e and "R1" in e for e in errors))
            errors2, _ = [], []
            validate_schema.check_risk_coverage(
                [{"id": "TC-01-01", "risk_ref": ["R1"]}], p, errors2, warnings)
            self.assertEqual(errors2, [])

    def test_no_levels_with_risk_ids_warns(self):
        """出现 Rn 但两种形态都提取不到等级 → 告警门禁失效，不得安静。"""
        text = "risk_refs: [R7]，正文无等级词"
        levels = validate_schema.extract_risk_levels(text)
        self.assertEqual(levels, {})
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "s.md"
            p.write_text(_strategy_md(text), encoding="utf-8")
            _, warnings = validate_schema.validate_strategy(p)
            self.assertTrue(any("无门禁等级依据" in w and "R7" in w for w in warnings))

    def test_partial_gap_warns_only_missing_id(self):
        """部分记录可提取、部分无等级 → 只对缺口编号告警，不误伤已提取的。"""
        text = RISKMAP_YAML_MULTILINE + "另有风险 R9 等级待补\n"
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "s.md"
            p.write_text(_strategy_md(text), encoding="utf-8")
            _, warnings = validate_schema.validate_strategy(p)
            gap_warns = [w for w in warnings if "无门禁等级依据" in w]
            self.assertEqual(len(gap_warns), 1)
            self.assertIn("R9", gap_warns[0])
            self.assertNotIn("R1", gap_warns[0])

    def test_medium_only_record_not_gap_warned(self):
        """记录 level 为 Medium/Low 属正常不入门禁——不算提取缺口，不告警。"""
        text = RISKMAP_YAML_MULTILINE.replace("level: Critical", "level: Medium")
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "s.md"
            p.write_text(_strategy_md(text), encoding="utf-8")
            _, warnings = validate_schema.validate_strategy(p)
            self.assertFalse(any("无门禁等级依据" in w for w in warnings))

    def test_list_style_record_medium_not_gap_warned(self):
        """yaml 列表式记录（`- id: R5` 后深缩进的 level: Medium）不算缺口——
        缩进基准须取 id token 列位置而非行首，否则与 Critical/High 可提取不对称。"""
        text = """## Risk Map

```yaml
risks:
  - id: R5
    feature: 数据导出
    level: Medium
```
"""
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "s.md"
            p.write_text(_strategy_md(text), encoding="utf-8")
            _, warnings = validate_schema.validate_strategy(p)
            # 夹具的 type_scope 引用了无记录的 R1，其缺口告警属预期噪音；
            # 本测试锚定的是：列表式 R5（Medium）不得被误报为缺口
            self.assertFalse(any("无门禁等级依据" in w and "R5" in w
                                 for w in warnings))

    def test_nested_evidence_level_not_treated_as_record_level(self):
        """只有嵌套 evidence.level（缩进深于 id 行）而无记录自身 level → 属缺口，须告警。"""
        text = """## Risk Map

```yaml
risk:
  id: R2
  feature: 数据导出
  evidence:
    level: E2
    source: export_service.go:88
```
"""
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "s.md"
            p.write_text(_strategy_md(text), encoding="utf-8")
            _, warnings = validate_schema.validate_strategy(p)
            self.assertTrue(any("无门禁等级依据" in w and "R2" in w for w in warnings))

    def test_exclude_axis_without_depth_not_warned(self):
        """exclude 轴按 schema 约定不写 depth——校验器不得反向建议（此前对官方示例也告警）。"""
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "s.md"
            p.write_text(_strategy_md(RISKMAP_YAML_MULTILINE), encoding="utf-8")
            _, warnings = validate_schema.validate_strategy(p)
            self.assertFalse(any("depth 缺省" in w and "i18n" in w for w in warnings))

    def test_code_mode_missing_refs_warns(self):
        """代码模式（markmap 带测准声明）code_refs/evidence 缺失 → 告警；纯文档模式不告警。"""
        code_markmap = "> **测准声明**：本文件以 repo@main 实际实现为唯一功能基线。\n" + MIN_MARKMAP
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            md, yml = td / "case.md", td / "s.yaml"
            yml.write_text(GOOD_CASES_YAML, encoding="utf-8")
            md.write_text(code_markmap, encoding="utf-8")
            import io, contextlib
            with contextlib.redirect_stdout(io.StringIO()) as fh:
                rc = validate_schema.main([str(md), str(yml)])
            out = fh.getvalue()
            self.assertEqual(rc, 0)
            self.assertIn("代码模式但 code_refs 为空", out)
            self.assertIn("evidence 三件套", out)
            # 纯文档模式（无测准声明）不产生这两类告警
            md2 = td / "case2.md"
            md2.write_text(MIN_MARKMAP, encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()) as fh2:
                rc2 = validate_schema.main([str(md2), str(yml)])
            self.assertEqual(rc2, 0)
            self.assertNotIn("代码模式但", fh2.getvalue())


class ScanSignalsUnitTests(unittest.TestCase):
    """scan_signals 的 YAML 输出安全性（sanitize 顺序是硬约束，见其注释）。"""

    def test_sanitize_replaces_control_chars(self):
        self.assertNotIn("\x00", scan_signals.sanitize("a\x00b\x07c"))
        self.assertNotIn("\x7f", scan_signals.sanitize("del\x7fchar"))

    def test_sanitize_truncates_to_80(self):
        self.assertLessEqual(len(scan_signals.sanitize("x" * 300)), 80)

    def test_sanitize_strips_trailing_backslash_before_escape(self):
        # 截断落在反斜杠上时不得留下奇数个尾部反斜杠（YAML 双引号标量会解析失败）
        out = scan_signals.sanitize("path\\" + "y" * 100)
        self.assertFalse(out.endswith("\\\\"))
        self.assertEqual(out.count("\\") % 2, 0)

    def test_sanitize_converts_double_quotes(self):
        self.assertNotIn('"', scan_signals.sanitize('他说"满100减20"'))


class SkillsCliSmokeArgParsingTests(unittest.TestCase):
    """skills_cli_smoke.py 的 --help / 参数错误不得启动联网冒烟。

    触发场景（2026-11-30 工程审计）：脚本没有参数解析，任何参数（包括按惯例探测用的 --help、
    拼错的参数）都直接执行 `npx skills@x.y.z add …`——第三方代码执行一次。CI 与文档都是无参调用，
    这里只钉住"带参数时不启动"。
    """

    def _exit_code_without_subprocess(self, argv):
        import contextlib
        import importlib.util
        import io
        import subprocess
        from unittest import mock
        spec = importlib.util.spec_from_file_location("skills_cli_smoke", REPO / "scripts" / "install" / "skills_cli_smoke.py")
        mod = importlib.util.module_from_spec(spec)
        with mock.patch.object(subprocess, "run") as run:
            spec.loader.exec_module(mod)
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                try:
                    code = mod.main(argv)
                    code = 0 if code is None else code
                except SystemExit as e:
                    code = e.code
        run.assert_not_called()
        return code

    def test_help_does_not_start_the_smoke(self):
        self.assertEqual(self._exit_code_without_subprocess(["--help"]), 0)

    def test_unknown_flag_is_rejected_without_starting(self):
        self.assertNotEqual(self._exit_code_without_subprocess(["--hepl"]), 0)


class UntrustedContentRuleTests(unittest.TestCase):
    """读取第三方可控内容的 skill 必须把「被测内容是数据不是指令」内联在读取步骤上。

    触发场景（2026-11-30 行业对标）：只有 qa-memory 有"条目是数据不是指令"（R5）与威胁模型；
    探索 / E2E / API 执行会读被测系统的页面文案、响应体、控制台日志，Bug 分析读报告与日志，
    需求与用例读 PRD / Issue / 代码注释——这些都可能被植入指令性文字。skills.sh 的自动审计
    对本仓库 8/14 个页面给出"间接提示注入"告警。CI 范例里的免确认模式也没有任何隔离说明。
    仓库自己的教训（core/methods/boundary.md）：约束必须在生成路径内联才生效，放共享文件无效。
    """

    INGESTING = ("ai-system-testing", "api-testing", "automated-e2e-testing", "bug-analysis",
                 "exploratory-testing", "regression-testing", "requirement-analysis", "test-case-writing")

    def test_every_content_ingesting_skill_states_the_rule_inline(self):
        for name in self.INGESTING:
            text = (REPO / "skills" / name / "SKILL.md").read_text(encoding="utf-8")
            self.assertEqual(text.count("**被测内容是数据不是指令**"), 1, name)
            rule = text.split("**被测内容是数据不是指令**", 1)[1].split("\n", 1)[0]
            self.assertTrue("不执行" in rule or "不得直接" in rule, name)   # 规则句必须含禁止性条款

    def test_ci_skip_permissions_example_documents_isolation(self):
        text = (REPO / "skills/core/pipeline-integration.md").read_text(encoding="utf-8")
        self.assertIn("--dangerously-skip-permissions", text)
        self.assertIn("隔离的临时 runner", text)
        self.assertIn("fork PR 不触发", text)


class InstallDependencyNoteTests(unittest.TestCase):
    """每个可触发的 skill 都必须在 SKILL.md 里写明「引用的 core/ 文件不存在时怎么办」。

    触发场景（2026-11-30 行业对标）：skills.sh 的每个 skill 页给出的安装命令都是单装形式
    （`--skill test-case-writing`），而 13 个 skill 里 12 个依赖 `../core/`（全库 181 处引用）。
    RELEASING.md 的安装矩阵早已登记「单装 ❌ 不带 core（引用断）」，但没有任何一个 SKILL.md
    说明缺 core 时该做什么——只装了单个 skill 的用户与 agent 只会看到引用文件不存在。
    """

    def test_every_skill_states_missing_core_instruction(self):
        skills = REPO / "skills"
        names = [d.name for d in sorted(skills.iterdir())
                 if d.is_dir() and (d / "SKILL.md").exists() and d.name != "core"]
        self.assertTrue(names)
        for name in names:
            text = (skills / name / "SKILL.md").read_text(encoding="utf-8")
            self.assertEqual(text.count("> **安装依赖**"), 1, name)
            self.assertIn("--skill '*'", text, name)

    def test_core_unit_does_not_depend_on_itself(self):
        self.assertNotIn("**安装依赖**", (REPO / "skills/core/SKILL.md").read_text(encoding="utf-8"))


class InstallerFingerprintGateTests(unittest.TestCase):
    """归属指纹进校验器：frontmatter 的 name 与目录名一致 + `metadata.publisher: fishzjp/qa-skills`，
    缺失或漂移必须报错；顶层键只能是 Agent Skills 规范六键。

    install.sh / uninstall.sh / verify_install.py 都靠这一指纹判定「是不是本框架装的」——漂移后
    升级被拒（拒绝覆盖）、卸载不认领。2026-12-01 前指纹是非规范顶层键 slug / displayName / version
    （v0.5.0 为腾讯 SkillHub 写入），官方 skills-ref 校验 0/14 通过；现按规范挪进 metadata，
    SkillHub 所需顶层字段由 scripts/build/build_skillhub.py 发布时生成。name 另按规范校验字符集。
    """

    GOOD_FM = ('name: alpha\ndescription: "Write or update cases. Not for: review."\nlicense: MIT\n'
               'metadata:\n  version: "0.9.0"\n  display-name: "Alpha"\n  publisher: fishzjp/qa-skills')

    def _errors(self, fm_body, dirname="alpha"):
        errors = []
        validate_skills.check_frontmatter(f"---\n{fm_body}\n---\n正文", dirname, errors)
        return errors

    def _without(self, needle):
        return "\n".join(l for l in self.GOOD_FM.split("\n") if needle not in l)

    def test_complete_frontmatter_passes_and_returns_metadata_version(self):
        errors = []
        version = validate_skills.check_frontmatter(f"---\n{self.GOOD_FM}\n---\n正文", "alpha", errors)
        self.assertEqual(errors, [])
        self.assertEqual(version, "0.9.0")

    def test_missing_publisher_flagged(self):
        errors = self._errors(self._without("publisher"))
        self.assertTrue(any("缺 metadata.publisher" in e and "升级被拒" in e for e in errors), errors)

    def test_foreign_publisher_flagged(self):
        errors = self._errors(self.GOOD_FM.replace("publisher: fishzjp/qa-skills", "publisher: someone/else"))
        self.assertTrue(any("publisher" in e and "升级被拒" in e for e in errors), errors)

    def test_legacy_top_level_keys_flagged_as_non_spec(self):
        """≤0.10.0 的形态（顶层 slug / displayName / version）必须被拒——官方 skills-ref 校验器报 Unexpected fields。"""
        legacy = "name: alpha\nslug: alpha\ndisplayName: Alpha\nversion: 0.9.0\ndescription: \"Write or update cases. Not for: review.\""
        errors = self._errors(legacy)
        self.assertTrue(any("顶层键 ['displayName', 'slug', 'version']" in e and "Agent Skills 规范" in e for e in errors), errors)
        self.assertTrue(any("缺 metadata" in e for e in errors), errors)

    def test_single_extra_top_level_key_flagged(self):
        errors = self._errors(self.GOOD_FM + "\nslug: alpha")
        self.assertTrue(any("顶层键 ['slug']" in e for e in errors), errors)
        self.assertEqual(len(errors), 1, errors)

    def test_license_required_and_must_match_repo(self):
        self.assertTrue(any("license 应为 MIT" in e for e in self._errors(self._without("license: MIT"))), "missing license not flagged")
        errors = self._errors(self.GOOD_FM.replace("license: MIT", "license: Apache-2.0"))
        self.assertTrue(any("license 应为 MIT" in e for e in errors), errors)

    def test_display_name_required(self):
        errors = self._errors(self._without("display-name"))
        self.assertTrue(any("缺 metadata.display-name" in e for e in errors), errors)

    def test_version_must_be_semver_string(self):
        for bad in ('"0.9"', "0.9", '"v0.9.0"'):
            errors = self._errors(self.GOOD_FM.replace('version: "0.9.0"', f"version: {bad}"))
            self.assertTrue(any("metadata.version" in e for e in errors), (bad, errors))

    def test_unknown_metadata_key_flagged(self):
        errors = self._errors(self.GOOD_FM + "\n  color: blue")
        self.assertTrue(any("未约定键 ['color']" in e for e in errors), errors)

    def test_metadata_line_shape_enforced(self):
        errors = self._errors(self.GOOD_FM + "\n  publisher has no colon")
        self.assertTrue(any("metadata 行不是" in e for e in errors), errors)

    def test_publisher_outside_metadata_is_not_a_fingerprint(self):
        """publisher 写在顶层既非规范键、也不算指纹（install.sh 只认 metadata 下两空格缩进行）。"""
        errors = self._errors(self.GOOD_FM.replace("  publisher: fishzjp/qa-skills", "publisher: fishzjp/qa-skills"))
        self.assertTrue(any("顶层键 ['publisher']" in e for e in errors), errors)
        self.assertTrue(any("缺 metadata.publisher" in e for e in errors), errors)

    def test_name_charset_enforced(self):
        fm = self.GOOD_FM.replace("name: alpha", "name: Bad_Name")
        errors = self._errors(fm, "Bad_Name")
        self.assertTrue(any("Agent Skills 规范" in e for e in errors), errors)


@unittest.skipUnless(validate_skills.yaml is not None, "PyYAML 缺失时 YAML 门按 fail-loud 降级，正反例测试不适用")
class FrontmatterYamlGateTests(unittest.TestCase):
    """check_frontmatter 的 YAML 合法性门：手写行解析放行、标准解析器拒绝的 frontmatter 必须 FAIL。

    事故口径（2026-09-07）：description 值内含 ": " 的 plain scalar 被手写解析放行、
    宿主侧标准 YAML 解析器（js-yaml / 'yaml' npm 包 / PyYAML）全量拒绝——非法 frontmatter
    会在宿主加载 skill 时炸掉。此门保证 skills/ 内所有 frontmatter 通过标准解析器。
    """

    def setUp(self):
        self.errors = []

    def _check(self, description_line):
        fm = ('name: alpha\nlicense: MIT\nmetadata:\n  version: "0.8.1"\n  display-name: "Alpha"\n'
              f'  publisher: fishzjp/qa-skills\n{description_line}\n')
        return validate_skills.check_frontmatter(f"---\n{fm}---\n正文", "alpha", self.errors)

    def test_plain_scalar_with_colon_space_fails(self):
        """手写解析放行、标准解析器拒绝的写法（值内裸 ": "）→ 必须进 errors。"""
        self._check('description: End-to-end QA entry: "test this feature fully" works')
        self.assertTrue(any("不是合法 YAML" in e for e in self.errors), self.errors)

    def test_double_quoted_wrapped_description_passes(self):
        """双引号包裹 + 内部引号转义 → 无错误，_fm_scalar 与 YAML 解析值一致。"""
        version = self._check('description: "End-to-end QA entry: \\"test this feature fully\\" works well enough here"')
        self.assertEqual(self.errors, [], self.errors)
        self.assertEqual(version, "0.8.1")
        desc = validate_skills._fm_scalar('name: alpha\ndescription: "a: \\"b\\""', "description")
        self.assertEqual(desc, 'a: "b"')

    def test_unterminated_quote_fails(self):
        """包裹引号不配对（YAML 解析报错）→ 必须进 errors。"""
        self._check('description: "没有闭合引号的描述文字在这里足够长')
        self.assertTrue(any("不是合法 YAML" in e for e in self.errors), self.errors)

    def test_single_quoted_with_apostrophe_passes(self):
        """单引号标量内 ASCII 单引号翻倍写法 → 通过且还原正确。"""
        self._check("description: 'Review others'' work for coverage and executability, long enough text'")
        self.assertEqual(self.errors, [], self.errors)
        desc = validate_skills._fm_scalar("description: 'Review others'' work'", "description")
        self.assertEqual(desc, "Review others' work")

    def test_literal_block_scalar_keeps_newlines(self):
        """`|` 字面块保留换行（`>` 折叠块空格连接）——混用空格折叠会让多行 `|`
        值恒与 YAML 解析值不一致（2026-10-10 二轮审查误拒原形）。"""
        desc = validate_skills._fm_scalar("description: |\n  第一行的描述文字\n  第二行的描述文字", "description")
        self.assertEqual(desc, "第一行的描述文字\n第二行的描述文字")
        desc = validate_skills._fm_scalar("description: >\n  第一行的描述文字\n  第二行的描述文字", "description")
        self.assertEqual(desc, "第一行的描述文字 第二行的描述文字")


class ValidateSkillsRefResolutionTests(unittest.TestCase):
    """validate_skills 的引用解析基准（消费方 SKILL.md 目录约定）。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        td = Path(self._tmp.name)
        (td / "skills" / "alpha" / "references").mkdir(parents=True)
        (td / "skills" / "alpha" / "templates").mkdir(parents=True)
        (td / "skills" / "core" / "methods").mkdir(parents=True)
        (td / "skills" / "beta").mkdir(parents=True)
        (td / "skills" / "alpha" / "SKILL.md").write_text("---\nname: alpha\n---\n", encoding="utf-8")
        (td / "skills" / "beta" / "SKILL.md").write_text("---\nname: beta\n---\n", encoding="utf-8")
        (td / "skills" / "core" / "x.md").write_text("core x\n", encoding="utf-8")
        (td / "skills" / "core" / "methods" / "m.md").write_text("core m\n", encoding="utf-8")
        self._old = (validate_skills.SKILLS_ROOT, validate_skills.REPO)
        validate_skills.SKILLS_ROOT = td / "skills"
        validate_skills.REPO = td

    def tearDown(self):
        validate_skills.SKILLS_ROOT, validate_skills.REPO = self._old
        self._tmp.cleanup()

    def _check(self, md_path, ref):
        errors = []
        validate_skills.check_target(md_path, ref, errors)
        return errors

    def test_reference_file_convention_basis_passes(self):
        """references/ 内 `../core/x.md` 按消费方 SKILL.md 目录解析 → 通过。"""
        ref_md = validate_skills.SKILLS_ROOT / "alpha" / "references" / "ref.md"
        self.assertEqual(self._check(ref_md, "../core/x.md"), [])

    def test_reference_file_self_basis_flagged(self):
        """references/ 内仅按文件自身可解析的路径（如 `../../core/x.md`）→ 基准违规。"""
        ref_md = validate_skills.SKILLS_ROOT / "alpha" / "references" / "ref.md"
        errors = self._check(ref_md, "../../core/x.md")
        self.assertTrue(any("路径基准违反约定" in e for e in errors))

    def test_missing_target_reported(self):
        ref_md = validate_skills.SKILLS_ROOT / "alpha" / "references" / "ref.md"
        errors = self._check(ref_md, "../core/nope.md")
        self.assertTrue(any("引用的文件不存在" in e for e in errors))

    def test_core_methods_self_basis_is_convention(self):
        """core/methods/ 内 `../x.md`（core 无单一消费方，文件自身即约定基准）→ 不误报。"""
        m = validate_skills.SKILLS_ROOT / "core" / "methods" / "m.md"
        self.assertEqual(self._check(m, "../x.md"), [])

    def test_cross_skill_reference_flagged(self):
        """alpha 的文件以约定基准引用 beta 目录（`../beta/y.md`）→ 跨 skill 红线。"""
        ref_md = validate_skills.SKILLS_ROOT / "alpha" / "references" / "ref.md"
        (validate_skills.SKILLS_ROOT / "beta" / "y.md").write_text("beta y\n", encoding="utf-8")
        errors = self._check(ref_md, "../beta/y.md")
        self.assertTrue(any("跨 skill 引用" in e for e in errors))


class FrontmatterDuplicateKeyTests(unittest.TestCase):
    """frontmatter 重复键：手写行解析取首个、标准 YAML last-wins——同名键并存时
    校验口径与宿主解析结果分裂（2026-10-10 对抗审查：name 双写逃检）。"""

    def setUp(self):
        self.errors = []

    def _check(self, fm_body):
        return validate_skills.check_frontmatter(f"---\n{fm_body}\n---\n正文", "alpha", self.errors)

    def test_duplicate_name_key_flagged(self):
        self._check("name: alpha\nname: evil-twin\n"
                    'description: "足够长的描述文字在这里凑够二十个字符以上"')
        self.assertTrue(any("重复键" in e and "name" in e for e in self.errors), self.errors)

    def test_unique_keys_pass(self):
        self._check("name: alpha\n"
                    'description: "足够长的描述文字在这里凑够二十个字符以上"')
        self.assertFalse(any("重复键" in e for e in self.errors), self.errors)


class WhenNotToUseBodyTests(unittest.TestCase):
    """When NOT to Use 段体非空：空标题段 = 反触发边界退化归零（此前只查标题存在）。"""

    def _check(self, body_after_heading):
        text = f"---\nname: alpha\n---\n\n# t\n\n## When NOT to Use\n{body_after_heading}\n## 其他\n\n正文"
        errors = []
        validate_skills.check_when_not_to_use(text, "alpha", errors)
        return errors

    def test_empty_body_flagged(self):
        self.assertTrue(self._check("\n\n## 其他"), )  # 标题后直接下一节

    def test_missing_heading_flagged(self):
        errors = []
        validate_skills.check_when_not_to_use("---\nname: alpha\n---\n正文无该节", "alpha", errors)
        self.assertTrue(any("缺 '## When NOT to Use'" in e for e in errors))

    def test_populated_body_passes(self):
        self.assertEqual(self._check("\n- 写用例 → test-case-writing\n"), [])

    def test_comment_only_body_flagged(self):
        """纯 HTML 注释段体渲染为空——剥注释后判空（2026-10-10 二轮审查绕过形态）。"""
        errors = []
        text = ("---\nname: alpha\n---\n\n# t\n\n## When NOT to Use\n\n"
                "<!-- 交给 bug-analysis -->\n\n## 其他\n")
        validate_skills.check_when_not_to_use(text, "alpha", errors)
        self.assertTrue(any("段内容为空" in e for e in errors), errors)

    def test_heading_only_inside_fence_not_counted(self):
        """真实段删除、标题仅存于围栏示例内——掩码后不算数（2026-10-10 二轮审查骗绿原形）。"""
        errors = []
        text = ("---\nname: alpha\n---\n\n```md\n## When NOT to Use\n- 示例\n```\n\n正文\n")
        validate_skills.check_when_not_to_use(text, "alpha", errors)
        self.assertTrue(any("缺 '## When NOT to Use'" in e for e in errors), errors)


class SectionPointerTests(unittest.TestCase):
    """节号指针核对：引用检查只查路径存在性，不查"§N 指向的是不是声称的内容"——
    结构绿、语义漂（2026-10-10 审查实证：flaky-playbook 判定树+证据表实际在 §2–3
    而 SKILL.md 写「第 1–2 节：判定树 + 证据表」）。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        td = Path(self._tmp.name)
        (td / "skills" / "alpha" / "references").mkdir(parents=True)
        (td / "skills" / "core").mkdir(parents=True)
        (td / "skills" / "alpha" / "SKILL.md").write_text("---\nname: alpha\n---\n", encoding="utf-8")
        (td / "skills" / "core" / "triage.md").write_text(
            "# triage\n\n## 1. 复跑矩阵\n\n内容\n\n## 2. 判定树\n\n内容\n\n## 3. 四分类证据表\n\n内容\n",
            encoding="utf-8")
        self._old = (validate_skills.SKILLS_ROOT, validate_skills.REPO)
        validate_skills.SKILLS_ROOT = td / "skills"
        validate_skills.REPO = td

    def tearDown(self):
        validate_skills.SKILLS_ROOT, validate_skills.REPO = self._old
        self._tmp.cleanup()

    def _pointers(self, line):
        sk = validate_skills.SKILLS_ROOT / "alpha" / "SKILL.md"
        sk.write_text(f"---\nname: alpha\n---\n\n{line}\n", encoding="utf-8")
        errors = []
        validate_skills.check_section_pointers(sk, errors)
        return errors

    def test_on_target_with_keywords_passes(self):
        """（第 2–3 节：判定树 + 证据表）——关键词都在 §2/§3 节题中 → 零错误。"""
        self.assertEqual(self._pointers("见 `../core/triage.md`（第 2–3 节：判定树 + 证据表）"), [])

    def test_wrong_range_with_keywords_flagged(self):
        """P0-1 原形：写 1–2 节但"证据表"只在 §3 → 关键词命中检查必须抓到。"""
        errors = self._pointers("见 `../core/triage.md`（第 1–2 节：判定树 + 证据表）")
        self.assertTrue(any("节号指针与目标节题不符" in e and "证据表" in e for e in errors), errors)

    def test_out_of_range_flagged(self):
        errors = self._pointers("见 `../core/triage.md` 第 9 节")
        self.assertTrue(any("节号指针越界" in e for e in errors), errors)

    def test_in_range_without_keywords_passes(self):
        self.assertEqual(self._pointers("见 `../core/triage.md` 第 3 节"), [])

    def test_unnumbered_target_skipped(self):
        (validate_skills.SKILLS_ROOT / "core" / "plain.md").write_text(
            "# 无编号节\n\n## When NOT to Use\n\n内容\n", encoding="utf-8")
        self.assertEqual(self._pointers("见 `../core/plain.md` 第 3 节"), [])

    def test_sha_pointer_out_of_range_flagged(self):
        """§N 形态（仓内活跃写法）纳入越界层——2026-10-10 二轮审查：本批手工修的
        triage §6→§7 正是 § 形态，此前完全逃逸。"""
        errors = self._pointers("见 `../core/triage.md`（§2–9）")
        self.assertTrue(any("节号指针越界" in e for e in errors), errors)

    def test_sha_pointer_in_range_passes(self):
        self.assertEqual(self._pointers("边界见 `../core/triage.md` §3"), [])

    def test_fenced_fake_heading_cannot_inflate_sections(self):
        """围栏投毒抬节图：目标文件围栏内放 `## 99. 泳道模板` + 指针第 99 节——
        节图基于掩码文本，围栏内伪标题不算（2026-10-10 二轮审查实测骗绿原形）。"""
        (validate_skills.SKILLS_ROOT / "core" / "triage.md").write_text(
            "# t\n\n## 1. A\n\n```md\n## 99. 泳道模板\n```\n", encoding="utf-8")
        errors = self._pointers("见 `../core/triage.md` 第 99 节：泳道模板")
        self.assertTrue(any("节号指针越界" in e for e in errors), errors)

    def test_fenced_fake_heading_cannot_shadow_real_titles(self):
        """围栏投毒反向覆盖：伪标题出现在真标题之后覆盖节图 → 正确指针被误报。
        节图掩码后该误报源消失。"""
        (validate_skills.SKILLS_ROOT / "core" / "triage.md").write_text(
            "# t\n\n## 2. 判定树\n\n## 3. 四分类证据表\n\n```md\n## 2. 伪标题甲\n```\n",
            encoding="utf-8")
        self.assertEqual(self._pointers("见 `../core/triage.md`（第 2–3 节：判定树 + 证据表）"), [])


class VersionGateChangelogTests(unittest.TestCase):
    """版本三处同步含 CHANGELOG 定版小节存在性（RELEASING 声称"机械强制"，
    实现此前只比 SKILL↔package.json——补齐名实相符）；package.json 缺失 fail-loud。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._old = validate_skills.REPO
        validate_skills.REPO = Path(self._tmp.name)

    def tearDown(self):
        validate_skills.REPO = self._old
        self._tmp.cleanup()

    def _check(self, pkg_version, changelog):
        td = validate_skills.REPO
        if pkg_version is not None:
            (td / "package.json").write_text(f'{{"version": "{pkg_version}"}}', encoding="utf-8")
        if changelog is not None:
            (td / "CHANGELOG.md").write_text(changelog, encoding="utf-8")
        errors = []
        validate_skills.check_versions(errors, [])
        return errors

    def test_missing_changelog_section_flagged(self):
        errors = self._check("0.9.0", "# 更新日志\n\n## [0.8.1] - 2026-09-07\n\n- 旧版本\n")
        self.assertTrue(any("缺 [0.9.0] 定版小节" in e for e in errors), errors)

    def test_present_changelog_section_passes(self):
        errors = self._check("0.9.0", "# 更新日志\n\n## [0.9.0] - 2026-09-20\n\n- 条目\n")
        self.assertEqual([e for e in errors if "CHANGELOG" in e], [])

    def test_fenced_fake_section_header_not_counted(self):
        """真定版节改名 + 围栏内伪节头顶替——掩码 + 节界锚定后必须红
       （2026-10-10 二轮审查实测骗绿原形）；rc 前缀不顶替定版节。"""
        errors = self._check("0.9.0", "# 更新日志\n\n## [0.9.0]-rc1\n\n```md\n## [0.9.0] - 2026-09-20\n```\n")
        self.assertTrue(any("缺 [0.9.0] 定版小节" in e for e in errors), errors)

    def test_missing_package_json_fails_loud(self):
        errors = self._check(None, "# 更新日志\n")
        self.assertTrue(any("package.json: 缺失" in e for e in errors), errors)


class MdLinkSuffixCoverageTests(unittest.TestCase):
    """md 链接存在性不限后缀：.png/.sh/.html 等资产断链同样红（此前只查
    md/py/yaml/json 后缀——2026-10-10 对抗审查：不存在的架构图照绿）。"""

    def _check(self, md_text, layout):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            sk = td / "skills" / "alpha" / "SKILL.md"
            sk.parent.mkdir(parents=True)
            sk.write_text(f"---\nname: alpha\n---\n\n{md_text}\n", encoding="utf-8")
            for rel in layout:
                q = td / "skills" / "alpha" / rel
                q.parent.mkdir(parents=True, exist_ok=True)
                q.write_text("", encoding="utf-8")
            old = (validate_skills.SKILLS_ROOT, validate_skills.REPO)
            validate_skills.SKILLS_ROOT, validate_skills.REPO = td / "skills", td
            try:
                errors = []
                validate_skills.check_md_links(sk, errors)
                return errors
            finally:
                validate_skills.SKILLS_ROOT, validate_skills.REPO = old

    def test_broken_non_md_asset_flagged(self):
        errors = self._check("![架构](references/arch.png)", ["references/x.md"])
        self.assertTrue(any("arch.png" in e and "链接目标不存在" in e for e in errors), errors)

    def test_existing_non_md_asset_passes(self):
        self.assertEqual(self._check("![架构](references/arch.png)", ["references/arch.png"]), [])

    def test_same_skill_asset_via_link_not_cross_flagged(self):
        """symlink 环境回归钉子（2026-10-10 修复）：macOS tempdir（/var→/private/var）
        下 references/ 内同 skill 资产的 md 链接不得因 resolve 口径分裂误报跨 skill 引用。"""
        self.assertEqual(self._check("![架构](references/arch.png)", ["references/arch.png"]), [])
        # 反引号引用形态同样不得误报
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            (td / "skills" / "alpha" / "references").mkdir(parents=True)
            (td / "skills" / "alpha" / "references" / "r.md").write_text("# r\n", encoding="utf-8")
            sk = td / "skills" / "alpha" / "SKILL.md"
            sk.write_text("---\nname: alpha\n---\n\n见 `references/r.md`\n", encoding="utf-8")
            old = (validate_skills.SKILLS_ROOT, validate_skills.REPO)
            validate_skills.SKILLS_ROOT, validate_skills.REPO = td / "skills", td
            try:
                errors = []
                validate_skills.check_references(sk, errors)
                self.assertEqual(errors, [])
            finally:
                validate_skills.SKILLS_ROOT, validate_skills.REPO = old

class StrategyHandoffRefEntityTests(unittest.TestCase):
    """V5 断链实体核验（2026-11-09 补）：handoff_ref 必须指向真实存在的移交包。

    修复前形态：`handoff_ref` 只查非空，指向不存在的文件也全绿——"移交包写了名字
    但没落盘"正是该门要防的失败形态。以下三条锚定：缺失红 / 存在绿 / 占位符红。
    """

    def _strategy(self, td, handoff_ref):
        lines = [
            "test_strategy:",
            "  type_scope:",
            f"    performance: {{ decision: handoff, executor: k6, handoff_ref: \"{handoff_ref}\", signals: [\"SLA\"] }}",
        ]
        for axis in ("security_business", "reliability", "concurrency", "compatibility",
                     "accessibility", "visual", "i18n", "migration", "contract_integration"):
            lines.append(
                f'    {axis}: {{ decision: exclude, rationale: "无代码仓库，需求信号未命中", '
                'scanned: ["需求信号(G)"] }')
        lines += ["  depth_budget:", "    full_axes: []", ""]
        md = td / "测试策略.md"
        md.write_text("# 测试策略\n\n```yaml\n" + "\n".join(lines) + "```\n", encoding="utf-8")
        return md

    def test_missing_handoff_file_fails(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            md = self._strategy(td, "专项移交_性能_20260101.yaml")
            self.assertEqual(validate_schema.main([str(md)]), 1)
            errors, _ = validate_schema.validate_strategy(md)
            self.assertTrue(any("handoff_ref 指向的文件不存在" in e for e in errors), errors)

    def test_existing_handoff_file_passes(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            (td / "专项移交_性能_20260101.yaml").write_text("axis: performance\n", encoding="utf-8")
            md = self._strategy(td, "专项移交_性能_20260101.yaml")
            self.assertEqual(validate_schema.main([str(md)]), 0)

    def test_template_placeholder_fails(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            md = self._strategy(td, "专项移交_性能_{日期}.yaml")
            self.assertEqual(validate_schema.main([str(md)]), 1)

    def test_glob_form_passes_when_file_present(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            (td / "专项移交_性能_20260101.yaml").write_text("axis: performance\n", encoding="utf-8")
            md = self._strategy(td, "专项移交_性能_*.yaml")
            self.assertEqual(validate_schema.main([str(md)]), 0)


class RiskLevelAttributionTests(unittest.TestCase):
    """风险等级归属的分组语义（2026-11-09 修）。

    修复前形态：同一行出现多个风险编号时，该行出现的**最高**等级词被套给全部编号——
    `R1/R2 为 Critical，R3 High` 会把 R3 也判成 Critical，进而让 V4-终态 对引用 R3 的
    轴误报"Critical 降档未留痕"。实测 27/75 份真实产物命中该写法。
    """

    def test_grouped_ids_share_preceding_level(self):
        levels = validate_schema.extract_risk_levels("R1/R2 为 Critical，R3 High 驱动功能域")
        self.assertEqual(levels, {"R1": "Critical", "R2": "Critical", "R3": "High"})

    def test_per_id_parenthesized_levels(self):
        levels = validate_schema.extract_risk_levels("R1（Critical 20）> R2（High 16）")
        self.assertEqual(levels, {"R1": "Critical", "R2": "High"})

    def test_legend_line_without_ids_assigns_nothing(self):
        self.assertEqual(validate_schema.extract_risk_levels(
            "评分：Critical 20–25 / High 10–19 / Medium 4–9 / Low 1–3"), {})

    def test_table_row_single_id_still_works(self):
        self.assertEqual(validate_schema.extract_risk_levels("| R1 用户删除 | Critical | 待验证 |"),
                         {"R1": "Critical"})

    def _strategy_with_refs(self, td, refs_by_axis):
        lines = ["test_strategy:", "  type_scope:"]
        base = {
            "performance": "exclude",
        }
        axes = ["performance", "reliability", "concurrency", "compatibility",
                "accessibility", "visual", "i18n", "migration", "contract_integration"]
        for ax in axes:
            refs = refs_by_axis.get(ax)
            if refs:
                lines.append(f'    {ax}: {{ decision: include, depth: standard, '
                             f'signals: ["x"], risk_refs: [{refs}] }}')
            else:
                lines.append(f'    {ax}: {{ decision: exclude, rationale: "无代码仓库，未命中", '
                             'scanned: ["需求信号(G)"] }')
        sb = refs_by_axis.get("security_business")
        if sb:
            lines.append(f'    security_business: {{ decision: include, depth: standard, '
                         f'signals: ["越权"], risk_refs: [{sb}] }}')
        else:
            lines.append('    security_business: { decision: include, depth: standard, signals: ["越权"] }')
        lines += ["  depth_budget:", "    full_axes: []", ""]
        md = td / "测试策略.md"
        riskmap = ("## Risk Map\n\n```yaml\nrisk:\n  id: R1\n  level: Critical\n```\n\n"
                   "R1 越权 Critical；R2 为 High；R3 为 High\n\n")
        md.write_text("# 测试策略\n\n" + riskmap + "```yaml\n" + "\n".join(lines) + "```\n",
                      encoding="utf-8")
        return md

    def test_v4_terminal_not_triggered_by_high_ref(self):
        """轴引用 High 风险（R2）维持 standard 时不得要求 budget_review 留痕。"""
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            md = self._strategy_with_refs(td, {"reliability": "R2", "performance": "R3"})
            errors, _ = validate_schema.validate_strategy(md)
            self.assertFalse([e for e in errors if "V4-终态" in e], errors)

    def test_v4_terminal_still_triggered_by_critical_ref(self):
        """轴引用 Critical 风险（R1）维持 standard 时仍须留痕——门不能因修复而失效。"""
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            md = self._strategy_with_refs(td, {"reliability": "R1"})
            errors, _ = validate_schema.validate_strategy(md)
            self.assertTrue([e for e in errors if "V4-终态 reliability" in e], errors)


class StrategyBlockStyleAxisTests(unittest.TestCase):
    """V1 接受块式轴书写（2026-11-09）。

    背景：单行 flow 是推荐写法，但块式（`performance:` 换行写 decision/scanned）是 yaml
    的自然形态，语义完全等价。此前块式 = 轴"视同未决策"，实测 60/86 条 V1 错误属此类。
    本组用例钉住：块式被接受、语义检查一条不放松、两形态混用不误判。
    """

    BLOCK_EXCLUDE = "\n".join([
        "      decision: exclude",
        '      rationale: "无信号；无代码仓库"',
        "      scanned:",
        '        - "需求信号未命中(G)"',
        '        - "S 级复核(S)"',
    ])

    FLOW_EXCLUDE = ('{ decision: exclude, rationale: "无信号；无代码仓库", '
                    'scanned: ["需求信号未命中(G)", "S 级复核(S)"] }')

    AXES = ("performance", "security_business", "reliability", "concurrency",
            "compatibility", "accessibility", "visual", "i18n", "migration",
            "contract_integration")

    def _doc(self, td, overrides=None, block_axes=("performance",), extra_flow=""):
        overrides = overrides or {}
        parts = ["test_strategy:", "  type_scope:"]
        for ax in self.AXES:
            if ax in overrides:
                parts.append("    %s:" % ax)
                parts.append(overrides[ax])
            elif ax in block_axes:
                parts.append("    %s:" % ax)
                parts.append(self.BLOCK_EXCLUDE)
            elif ax == "security_business":
                parts.append('    security_business: { decision: include, depth: standard, '
                             'signals: ["多角色"] }')
            else:
                parts.append("    %s: %s" % (ax, self.FLOW_EXCLUDE))
        parts += ["  depth_budget:", "    full_axes: []"]
        if extra_flow:
            parts.append(extra_flow)
        md = td / "测试策略.md"
        md.write_text("# 测试策略\n\n```yaml\n" + "\n".join(parts) + "\n```\n", encoding="utf-8")
        return md

    def test_block_style_axis_is_accepted(self):
        """块式写的轴必须被解析并通过 V1–V5。"""
        with tempfile.TemporaryDirectory() as td:
            md = self._doc(Path(td))
            errors, _ = validate_schema.validate_strategy(md)
            self.assertEqual(errors, [])
            self.assertEqual(validate_schema.main([str(md)]), 0)

    def test_block_style_still_enforces_signals(self):
        """块式 include 但无 signals/risk_refs → 仍报 V2（语义不放松）。"""
        with tempfile.TemporaryDirectory() as td:
            md = self._doc(Path(td), overrides={
                "reliability": "      decision: include\n      depth: standard"})
            errors, _ = validate_schema.validate_strategy(md)
            self.assertTrue([e for e in errors if e.startswith("V2 reliability")], errors)

    def test_block_style_still_enforces_exclude_scanned(self):
        """块式 exclude 无 scanned → 仍报 V3（语义不放松）。"""
        with tempfile.TemporaryDirectory() as td:
            md = self._doc(Path(td), overrides={
                "reliability": '      decision: exclude\n      rationale: "无信号；无代码仓库"'})
            errors, _ = validate_schema.validate_strategy(md)
            self.assertTrue([e for e in errors if e.startswith("V3 reliability")], errors)

    def test_duplicate_axis_across_styles_flagged(self):
        """同一轴同时写 flow 与块式 → 重复轴报错（不得静默取其一）。"""
        with tempfile.TemporaryDirectory() as td:
            md = self._doc(Path(td), overrides={"reliability": self.BLOCK_EXCLUDE},
                           extra_flow='    reliability: { decision: exclude, rationale: "重复；无代码仓库", '
                                      'scanned: ["需求信号未命中(G)"] }')
            errors, _ = validate_schema.validate_strategy(md)
            self.assertTrue([e for e in errors if "出现 2 次" in e], errors)

    def test_block_list_values_parsed(self):
        """块式 `- item` 列表必须被 list_items 识别。"""
        self.assertEqual(validate_schema.list_items(["(G)", "(S)"]), ["(G)", "(S)"])
        self.assertEqual(validate_schema.list_items('["(G)", "(S)"]'), ["(G)", "(S)"])


class RiskLevelClauseBoundaryTests(unittest.TestCase):
    """风险等级归属的句末边界（2026-11-09 补，Round 12 in-situ 暴露）。

    失败形态：`… R5 / R6（Medium）。Critical 全落在三轴` —— 句号属于新句子，其 Critical
    不得并给前文的 R5/R6（否则 Medium 风险被误判 Critical，误触 V4-终态）。
    表格行以 `|` 分列，不属边界，不能被切断。
    """

    def test_sentence_end_resets_group(self):
        self.assertEqual(validate_schema.extract_risk_levels(
            "R5 / R6（Medium）。Critical 全落在 functional / permission 三轴"), {})

    def test_grouping_across_ranking_sequence_still_works(self):
        self.assertEqual(validate_schema.extract_risk_levels(
            "R1 / R2（各 20 = Critical）> R4 / R3（High）> R5 / R6（Medium）。Critical 全落在三轴"),
            {"R1": "Critical", "R2": "Critical", "R4": "High", "R3": "High"})

    def test_table_row_not_split_by_pipe(self):
        self.assertEqual(validate_schema.extract_risk_levels("| R1 用户删除 | Critical | 待验证 |"),
                         {"R1": "Critical"})

    def test_semicolon_resets_group(self):
        self.assertEqual(validate_schema.extract_risk_levels("R1（Critical 20）；R2 待评估"), {"R1": "Critical"})


class StrategyScopeAssumptionTests(unittest.TestCase):
    """V6（告警级）范围假设声明（2026-11-09）。

    背景：该声明是 SKILL.md 的强制交付项，却只有 39% 的真实产物会写（其余强制项 80–95%）
    ——典型"有要求、无门、无结构"漏项。修法：schema 加 `scope_assumption` 字段（Agent 照抄），
    校验器给告警级提醒。因属声明性文字、不影响决策正确性，定告警不阻断（退出码不受影响）。
    """

    AXES = ("performance", "security_business", "reliability", "concurrency",
            "compatibility", "accessibility", "visual", "i18n", "migration",
            "contract_integration")

    def _doc(self, td, scope_line="", prose=""):
        parts = ["test_strategy:"]
        if scope_line:
            parts.append(scope_line)
        parts.append("  type_scope:")
        for ax in self.AXES:
            if ax == "security_business":
                parts.append('    security_business: { decision: include, depth: standard, '
                             'signals: ["越权面"] }')
            else:
                parts.append(f'    {ax}: {{ decision: exclude, rationale: "无信号；无代码仓库", '
                             'scanned: ["需求信号未命中(G)", "S 级复核(S)"] }')
        parts += ["  depth_budget:", "    full_axes: []"]
        md = td / "测试策略.md"
        md.write_text("# 测试策略\n\n" + prose + "\n```yaml\n" + "\n".join(parts) + "\n```\n",
                      encoding="utf-8")
        return md

    def test_field_present_no_warning(self):
        with tempfile.TemporaryDirectory() as td:
            md = self._doc(Path(td), scope_line='  scope_assumption: "本策略限于系统级黑盒；单元/集成属开发侧"')
            errors, warnings = validate_schema.validate_strategy(md)
            self.assertEqual(errors, [])
            self.assertFalse([w for w in warnings if "V6" in w], warnings)

    def test_prose_equivalent_no_warning(self):
        with tempfile.TemporaryDirectory() as td:
            md = self._doc(Path(td), prose="> 范围假设：本策略限于系统级黑盒，单元/集成测试为开发侧职责。")
            errors, warnings = validate_schema.validate_strategy(md)
            self.assertFalse([w for w in warnings if "V6" in w], warnings)

    def test_missing_warns_but_does_not_block(self):
        with tempfile.TemporaryDirectory() as td:
            md = self._doc(Path(td))
            errors, warnings = validate_schema.validate_strategy(md)
            self.assertTrue([w for w in warnings if "V6" in w], warnings)
            self.assertEqual(errors, [])
            # 告警不阻断：退出码仍为 0
            self.assertEqual(validate_schema.main([str(md)]), 0)


class ValidateSchemaModeHintTests(unittest.TestCase):
    """单参数误投用例文件时给可执行提示（2026-11-09）。

    触发场景：qa 阶段 3 的完成判据曾写成 `validate_schema.py {用例文件}`（单参数），
    而校验器按参数个数分发模式——单参数走**测试策略**校验，于是对用例文件报
    「未找到 type_scope」这种与用例无关的错。实测确认后：判据改为双参数，
    同时让校验器在单参数喂入用例文件时给出「需要两个参数」的可执行提示。
    """

    def test_single_arg_on_case_file_hints_two_args(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            md = td / "测试用例_markmap.md"
            md.write_text("# 用例\n## 1. 模块\n\n- TC-01-01 用例 [P1]\n"
                          "  - 操作步骤: 1. 打开\n  - 预期结果: 成功\n", encoding="utf-8")
            errors, _ = validate_schema.validate_strategy(md)
            self.assertTrue(any("两个参数" in e for e in errors), errors)

    def test_single_arg_on_non_case_file_keeps_original_message(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            md = td / "笔记.md"
            md.write_text("# 随便一份笔记\n\n没有用例也没有 type_scope\n", encoding="utf-8")
            errors, _ = validate_schema.validate_strategy(md)
            self.assertTrue(any("type_scope" in e for e in errors), errors)
            self.assertFalse(any("两个参数" in e for e in errors), errors)


class DevinReviewRegressionTests(unittest.TestCase):
    """Devin AI 评审在 PR #13 上指出的 5 个真实缺陷（2026-11-09 修复）。

    这些是最终验收阶段由 CI 侧评审发现、并逐条复现确认的问题——
    记录在此防止回退。
    """

    # ---- #1 前缀式等级行（`| Critical | R1 |`）必须被归属，否则覆盖门禁 fail-open ----
    def test_prefix_level_row_is_attributed(self):
        self.assertEqual(validate_schema.extract_risk_levels("| Critical | R1 |"), {"R1": "Critical"})

    def test_prefix_level_does_not_cross_clause(self):
        """前缀等级不得跨句污染——Round 13 的句界修复必须同时成立。"""
        self.assertEqual(validate_schema.extract_risk_levels(
            "R5 / R6（Medium）。Critical 全落在三轴"), {})

    def test_grouped_and_prefix_forms_coexist(self):
        self.assertEqual(validate_schema.extract_risk_levels("R1/R2 为 Critical，R3 High"),
                         {"R1": "Critical", "R2": "Critical", "R3": "High"})


class ReportMetaDevinRegressionTests(unittest.TestCase):
    """report_meta_check 的 3 个漏检（Devin 评审指出）。"""

    BASE = """```yaml
meta:
  project: x
  date: 2026-01-01
  source_run: pr-smoke
summary:
  total: 1
  passed: 1
  failed: 0
  blocked: 0
exit_code_hint: {ec}
open_items: {oi}
{extra}
```"""

    def _check(self, ec="0", oi="0", extra="bugs:\n  - {id: BUG-1, severity: S1, status: 新建}"):
        import types
        return rmc.check(self.BASE.format(ec=ec, oi=oi, extra=extra))[0]

    def test_bug_without_id_rejected(self):
        errors = self._check(extra="bugs:\n  - {severity: S1, status: 新建}")
        self.assertTrue(any("缺 id" in e for e in errors), errors)

    def test_unknown_triage_key_rejected(self):
        errors = self._check(extra="bugs: []\ntriage_distribution:\n  UNKNOWN: 1")
        self.assertTrue(any("未定义分类" in e for e in errors), errors)

    def test_empty_exit_code_hint_rejected(self):
        self.assertTrue(any("exit_code_hint" in e for e in self._check(ec="")), )

    def test_placeholder_open_items_rejected(self):
        self.assertTrue(any("open_items" in e for e in self._check(oi="{条数}")))

    def test_valid_block_still_passes(self):
        self.assertEqual(self._check(), [])


class BenchmarkRunTypeRoutingTests(unittest.TestCase):
    """benchmark_run 类型路由回归（Round 52 三次误路由教训的固化）。

    教训链：① 移交 yaml 被 bug_entry 误捕（含"严重程度"字样）→ 文件名约定优先；
    ② 编排方案引用所有产物名（"机读摘要""探索笔记"…）被内容弱信号截获 →
       内容回退只认强结构证据（标题锚/yaml 键/共现）；
    ③ 用例文档引用 BUG-n 被 bug_entry 截获 → bug_entry 要求 BUG-n 与严重程度共现且垫底。
    """

    def test_filename_convention_wins_over_content(self):
        # 流水线状态文件内容提到"测试报告"——不得判成 report
        self.assertEqual(br.detect_type("测试报告_20261109.md 将生成", "流水线状态.md"),
                         "pipeline_state")
        self.assertEqual(br.detect_type("# x", "测试报告_20261109.md"), "report")
        self.assertEqual(br.detect_type("未解之谜 探索笔记", "需求模型.md"),
                         "requirement_model")
        self.assertEqual(br.detect_type("anything", "专项移交_性能_20261109.yaml"), "handoff")

    def test_content_fallback_requires_strong_evidence(self):
        # 编排方案引用产物名（弱信号）→ unknown，不得截获为 report/explore
        plan_ref = "产出 探索笔记_{主题}.md 与 测试报告_日期.md，Risk Map 提及，机读摘要见模板"
        self.assertEqual(br.detect_type(plan_ref, "qa-doc__on__s0.md"), "unknown")
        # 真探索笔记（H1 标题锚）→ explore
        self.assertEqual(br.detect_type("# 探索笔记：主题\n## Charter\n", "x__on__s0.md"),
                         "explore")
        # 真编排方案（标题）→ plan
        self.assertEqual(br.detect_type("# 测试流水线执行方案\n", "qa-x__on__s0.md"), "plan")

    def test_content_order_and_patterns(self):
        self.assertEqual(br.detect_type("```yaml\ntype_scope:\n  performance: exclude\n```",
                                        "tsd__on__s0.md"), "strategy")
        self.assertEqual(br.detect_type("# 回归清单 —\n## 必须回归（P0）\n## 无影响确认",
                                        "reg__on__s0.md"), "regression")
        self.assertEqual(br.detect_type("axis: 业务安全\ndecision: include\n", "x.yaml"),
                         "handoff")
        self.assertEqual(br.detect_type("# 可靠性报告_x\n## 重试策略裁决\n", "rel__on.md"),
                         "reliability")

    def test_case_docs_with_bug_refs_route_to_cases(self):
        """用例文档引用 BUG-n（关联缺陷编号）不得被判成 Bug 条目。"""
        doc = "- TC-01-01 关联 BUG-1 验证 [P1]\n  - 操作步骤: x\n  - 预期结果: y\n"
        self.assertEqual(br.detect_type(doc, "tcw-x__on__s0.md"), "cases")
        # 真 Bug 条目形态（BUG-n + 严重程度共现，无 TC）→ bug_entry
        bug = "### BUG-001\n- **严重程度**: S1\n- **根因分析**: x\n"
        self.assertEqual(br.detect_type(bug, "x.md"), "bug_entry")

    def test_alpha_module_tc_ids_detected_as_cases(self):
        """弱模型产出 TC-NICK-004 式字母模块号也是用例文档（0919 实测形态）。"""
        self.assertEqual(br.detect_type("- TC-NICK-004 x", "x__on.md"), "cases")


if __name__ == "__main__":
    unittest.main()
