#!/usr/bin/env python3
"""validate_repo.py 仓库面守门的回归测试（安装器行为冒烟由 tests/install/install_smoke.sh 承接）.

锚定的都是守门脚本自身的漏报/误报形态——守门脚本漏报 = 门禁骗绿，比产品 bug 更危险：
- 链接 / 资产提取对坏输入必须报错、好输入必须放行（含 <img src>、<source srcset>、目录目标）
- 语法门对坏 py / 坏 json 必须报错
- 自锚定契约：对本仓库实跑 main() 必须全绿——守门脚本与仓库内容任何一边破坏立即红
"""
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts" / "gates"))

import _gate_common    # noqa: E402
import validate_repo  # noqa: E402
import validate_skills  # noqa: E402


class LocalTargetExtractionTests(unittest.TestCase):
    """extract_local_refs 的形态覆盖：什么算本地目标、什么该跳过、行号必须对。"""

    def test_md_img_srcset_all_extracted(self):
        text = ('[doc](./README.md) ![h](./assets/hero.png) '
                '<img src="./assets/hero.png"> <source srcset="./assets/hero-dark.png">')
        paths = [p for _, _, p in validate_repo.extract_local_refs(text)]
        self.assertIn("./README.md", paths)
        # md 图片与 <img src> 各命中一次
        self.assertEqual(paths.count("./assets/hero.png"), 2)
        self.assertIn("./assets/hero-dark.png", paths)

    def test_reference_style_definition_extracted(self):
        # 引用式链接定义 [x]: path——两个校验器此前都漏查的形态（2026-09-07 审查）
        text = '见 [手册](MANUAL)\n\n[MANUAL]: ./docs/manual.md\n'
        paths = [p for _, _, p in validate_repo.extract_local_refs(text)]
        self.assertIn("./docs/manual.md", paths)

    def test_fenced_block_and_footnote_skipped(self):
        # 围栏内示例与脚注定义是两类实证误报源（2026-09-07 二轮审查），必须跳过
        text = ('```md\n[manual]: ./docs/fenced.md\n[link](./fenced-link.md)\n```\n'
                '[^1]: note\n[ok]: ./docs/real.md\n')
        paths = [p for _, _, p in validate_repo.extract_local_refs(text)]
        self.assertEqual(paths, ["./docs/real.md"])

    def test_reference_def_with_title_and_image_prefix(self):
        text = '![logo]: ./img.png "Logo"\n[with-title]: ./docs/a.md "标题"\n'
        paths = [p for _, _, p in validate_repo.extract_local_refs(text)]
        self.assertEqual(paths, ["./img.png", "./docs/a.md"])

    def test_line_numbers_accurate(self):
        text = 'line1\n\n[x](./a.md)\n[y](./missing.md)\n'
        rows = validate_repo.extract_local_refs(text)
        by_ref = {raw: line for line, raw, _ in rows}
        self.assertEqual(by_ref["./a.md"], 3)
        self.assertEqual(by_ref["./missing.md"], 4)

    def test_external_anchor_data_skipped(self):
        text = ('[gh](https://github.com/x) [top](#section) '
                '<img src="data:image/png;base64,AAA"> <a href="mailto:a@b.c">')
        self.assertEqual(validate_repo.extract_local_refs(text), [])

    def test_fragment_and_query_stripped_url_decoded(self):
        text = '[c](./CHANGELOG.md#v010) [s](docs%20file.md?q=1)'
        paths = [p for _, _, p in validate_repo.extract_local_refs(text)]
        self.assertEqual(paths, ["./CHANGELOG.md", "docs file.md"])

    def test_srcset_multiple_candidates_take_urls_only(self):
        text = '<source srcset="./a.png 2x, ./b.png 1x">'
        paths = [p for _, _, p in validate_repo.extract_local_refs(text)]
        self.assertEqual(paths, ["./a.png", "./b.png"])


class RootMdLinkCheckTests(unittest.TestCase):
    """md 链接检查的存在性判定（含目录目标——README 链接 ./examples/ 这类；
    基准 = 文件所在目录，覆盖 .github/、examples/ 等非根目录 md）。"""

    def _check(self, md_text, layout, md_rel="README.md"):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            p = td / md_rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(md_text, encoding="utf-8")
            for rel, content in layout.items():
                q = td / rel
                if rel.endswith("/"):
                    q.mkdir(parents=True, exist_ok=True)
                else:
                    q.parent.mkdir(parents=True, exist_ok=True)
                    q.write_text(content, encoding="utf-8")
            errors = []
            validate_repo.check_md_links(td, [md_rel], errors)
            return errors

    def test_missing_target_flagged(self):
        errors = self._check("[x](./nope.md) [y](./also-missing/)", {})
        self.assertEqual(len(errors), 2)
        self.assertIn("README.md", errors[0])

    def test_existing_file_and_dir_pass(self):
        errors = self._check("[x](./a.md) [d](./examples/)",
                             {"a.md": "hi", "examples/": ""})
        self.assertEqual(errors, [])

    def test_non_root_md_resolves_relative_to_own_dir(self):
        """非根目录 md（.github/ 模板形态）的相对链接按文件所在目录判定——
        2026-10-10 扩面审查抓到的真问题形态：.github/PULL_REQUEST_TEMPLATE.md
        写 ./CONTRIBUTING.md 解析到 .github/CONTRIBUTING.md 断链。"""
        errors = self._check("[见](./CONTRIBUTING.md)", {},
                             md_rel=".github/PULL_REQUEST_TEMPLATE.md")
        self.assertEqual(len(errors), 1)
        self.assertIn(".github/PULL_REQUEST_TEMPLATE.md", errors[0])
        errors = self._check("[见](../CONTRIBUTING.md)", {"CONTRIBUTING.md": "x"},
                             md_rel=".github/PULL_REQUEST_TEMPLATE.md")
        self.assertEqual(errors, [])

    def test_root_absolute_link_resolves_to_repo_root(self):
        """前导 / 的目标按仓库根基准（GitHub 渲染语义）——子目录 md 的 /x 不按文件
        所在目录误判（2026-10-10 二轮审查误报原形）。"""
        errors = self._check("[贡献](/CONTRIBUTING.md)", {"CONTRIBUTING.md": "x"},
                             md_rel=".github/PULL_REQUEST_TEMPLATE.md")
        self.assertEqual(errors, [])
        errors = self._check("[四零四](/nope-at-root.md)", {},
                             md_rel="examples/README.md")
        self.assertEqual(len(errors), 1)
        self.assertIn("/nope-at-root.md", errors[0])

    def test_unclosed_fence_in_md_flagged(self):
        """validate_repo 的 md 扫描面接入围栏闭合自检——未闭合围栏让其后链接静默
        逃检（2026-10-10 二轮审查：扩面自带的缺口）。"""
        errors = self._check("```text\n[x](./real.md)\n[断](./ghost.md)", {})
        self.assertTrue(any("未闭合" in e for e in errors), errors)


class FenceErrorTests(unittest.TestCase):
    """未闭合围栏自检：mask_fenced / visible_lines 对未闭合围栏是"其后全部按代码块
    掩掉"的保守行为——引用检查静默跳过该区间（fail-silent）。此门把未闭合本身
    变成独立错误（2026-10-10 对抗审查实测构造：一个未闭合围栏废掉单文件引用门）。"""

    def test_unclosed_fence_reported_with_line(self):
        fe = _gate_common.fence_error("正文\n```python\n[x](./fenced.md)\n再一段")
        self.assertEqual(fe, (2, "```"))

    def test_closed_fence_passes(self):
        self.assertIsNone(_gate_common.fence_error("```python\ncode\n```\n正文"))

    def test_mismatched_fence_marker_reported(self):
        # ``` 开、~~~ 闭不匹配——同样视为未闭合
        fe = _gate_common.fence_error("~~~\ncode\n```\n正文")
        self.assertIsNotNone(fe)

    def test_backtick_info_with_backticks_is_not_open(self):
        # CommonMark：backtick 开栏的 info string 含反引号不算开栏——"``` ```" 是普通段落，
        # 否则其后真实围栏的闭合会把中间可渲染内容整体掩掉（2026-10-10 二轮审查逃逸原形）
        self.assertIsNone(_gate_common.fence_error("``` ```\n[x](./real.md)\n```py\nc\n```"))
        # 中间行的引用必须可见（未被掩掉）
        self.assertIn((2, "[x](./real.md)"), _gate_common.visible_lines(
            "``` ```\n[x](./real.md)\n```py\nc\n```"))

    def test_close_with_info_string_is_not_close(self):
        # ```end 不是闭合栏（行内除标记外须无内容）
        self.assertIsNotNone(_gate_common.fence_error("```py\nc\n```end"))

    def test_longer_opener_needs_equal_or_longer_close(self):
        # 4b 开栏：3b 不闭合、4b 闭合；嵌套示例的正确写法
        text = "````markdown\n```yaml\nk: v\n```\n正文示例\n````"
        self.assertIsNone(_gate_common.fence_error(text))
        self.assertIsNotNone(_gate_common.fence_error(
            "````markdown\n```yaml\nk: v\n```\n正文示例\ntail"))


class BilingualPairTests(unittest.TestCase):
    """落地页静态双语对门：zh-only/en-only 计数相等 + 序列相邻交替。
    此前成对性只活在发版提交信息里（缺一半照绿，2026-10-10 对抗审查实测构造）。"""

    def _check(self, html):
        with tempfile.TemporaryDirectory() as td:
            (Path(td) / "website").mkdir()
            (Path(td) / "website/index.html").write_text(html, encoding="utf-8")
            errors = []
            validate_repo.check_bilingual_pairs(Path(td), errors)
            return errors

    def test_paired_sequence_passes(self):
        errors = self._check(
            '<span class="zh-only">中文</span><span class="en-only">EN</span>'
            '<p class="zh-only">中文2</p><p class="en-only">EN2</p>')
        self.assertEqual(errors, [])

    def test_missing_half_flagged(self):
        errors = self._check(
            '<span class="zh-only">中文</span><span class="en-only">EN</span>'
            '<span class="zh-only">孤儿中文</span>')
        self.assertTrue(any("静态双语对不完整" in e for e in errors), errors)

    def test_consecutive_same_kind_flagged(self):
        errors = self._check(
            '<span class="zh-only">中文</span><span class="zh-only">又一个中文</span>'
            '<span class="en-only">EN</span><span class="en-only">EN2</span>')
        self.assertTrue(any("相邻性破坏" in e for e in errors), errors)

    def test_no_pairs_at_all_flagged(self):
        errors = self._check('<div class="hero">无双语标记的单语页</div>')
        self.assertTrue(any("未检出" in e for e in errors), errors)

    def test_ambiguous_both_classes_flagged(self):
        errors = self._check('<span class="zh-only en-only">自相矛盾</span>')
        self.assertTrue(any("同时挂" in e for e in errors), errors)

    def test_css_and_script_not_counted(self):
        # CSS 选择器与 JS 字符串里的类名不是元素——不得计入序列（零对会误报"未检出"）
        errors = self._check(
            '<style>html.lang-en .zh-only{display:none}</style>'
            '<script>var t="zh-only";</script>'
            '<span class="zh-only">中文</span><span class="en-only">EN</span>')
        self.assertEqual(errors, [])


class JsonldVersionTests(unittest.TestCase):
    """JSON-LD softwareVersion 与 package.json 一致（GEO 层版本事实曾停更两个版本，
    从 RELEASING 人工检查单机制化为常驻门）。只在 application/ld+json 块内取值——
    全文件首个命中可被前方 JS 字面量遮蔽（2026-10-10 二轮对抗审查实测构造）。"""

    def _check(self, html_version, pkg_version="1.2.3", inject_js=None):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            ld = ('{"@type":"SoftwareApplication"' +
                  (f',"softwareVersion":"{html_version}"' if html_version else "") + '}')
            html = ((f'<script>const cfg={{"softwareVersion":"{inject_js}"}};</script>'
                     if inject_js else "") +
                    f'<script type="application/ld+json">{ld}</script>')
            (td / "website").mkdir()
            (td / "website/index.html").write_text(html, encoding="utf-8")
            (td / "package.json").write_text(f'{{"version": "{pkg_version}"}}', encoding="utf-8")
            errors = []
            validate_repo.check_jsonld_version(td, errors)
            return errors

    def test_mismatch_flagged(self):
        errors = self._check("0.8.0", pkg_version="0.9.0")
        self.assertTrue(any("softwareVersion" in e for e in errors), errors)

    def test_match_passes(self):
        self.assertEqual(self._check("0.9.0", pkg_version="0.9.0"), [])

    def test_missing_field_flagged(self):
        errors = self._check(None)
        self.assertTrue(any("缺 JSON-LD softwareVersion" in e for e in errors), errors)

    def test_js_literal_cannot_mask_real_field(self):
        """前方 JS 字面量版本与真字段不符——必须按 ld+json 块内的真字段判（不误报）。"""
        self.assertEqual(self._check("0.9.0", pkg_version="0.9.0", inject_js="0.8.0"), [])

    def test_js_literal_cannot_satisfy_gate(self):
        """真字段陈旧 + 前方注入 JS 字面量伪装新版本——必须仍红（骗绿反例）。"""
        errors = self._check("0.8.0", pkg_version="0.9.0", inject_js="0.9.0")
        self.assertTrue(any("不一致" in e for e in errors), errors)


class HtmlAssetCheckTests(unittest.TestCase):
    def _check(self, html, layout):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            (td / "website").mkdir()
            (td / "website/index.html").write_text(html, encoding="utf-8")
            for rel, content in layout.items():
                p = td / rel
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(content, encoding="utf-8")
            errors = []
            n = validate_repo.check_html_assets(td, errors)
            return n, errors

    def test_missing_asset_flagged(self):
        n, errors = self._check('<img src="assets/gone/gone.jpg">', {})
        self.assertEqual(n, 1)
        self.assertEqual(len(errors), 1)
        self.assertIn("gone.jpg", errors[0])

    def test_existing_assets_pass_external_skipped(self):
        n, errors = self._check(
            '<img src="assets/a.jpg"><link href="https://cdn.example/x.css">'
            '<source srcset="assets/b.png 2x">',
            {"website/assets/a.jpg": "", "website/assets/b.png": ""})
        self.assertEqual(n, 2)
        self.assertEqual(errors, [])

    def test_assets_resolve_relative_to_page_directory_not_repo_root(self):
        """页面不在仓库根（website/index.html）：相对资源按页面所在目录解析。

        正例：资源与页面同目录树（website/assets/）→ 放行；反例：同名资源只在仓库根 assets/
        （页面挪位前的旧位置）→ 必须报。按仓库根解析会把反例误放行——上线即破图而门禁照绿。"""
        html = '<img src="assets/a.jpg">'
        self.assertEqual(self._check(html, {"website/assets/a.jpg": ""}), (1, []))
        n, errors = self._check(html, {"assets/a.jpg": ""})
        self.assertEqual(n, 1)
        self.assertTrue(any("a.jpg" in e for e in errors), errors)

    def test_site_root_absolute_resolves_and_parent_escape_is_flagged(self):
        """/ 开头的站点根绝对路径按站点根解析（部署语义）；../ 逃逸引用即使目标在仓库里真实存在
        也必须报——部署后站点根之上没有任何东西，按仓库根解析会让它碰巧命中仓库文件而放行。"""
        self.assertEqual(self._check('<img src="/assets/a.jpg">', {"website/assets/a.jpg": ""}), (1, []))
        html = '<a href="../llms.txt"><img src="assets/../../README.md">'
        n, errors = self._check(html, {"llms.txt": "", "README.md": ""})
        self.assertEqual(n, 2)
        self.assertEqual(len(errors), 2, errors)

    def test_generated_language_route_requires_builder(self):
        html = '<a href="en/">English</a>'
        self.assertEqual(len(self._check(html, {})[1]), 1)
        self.assertEqual(self._check(html, {"scripts/build/build_site.py": ""})[1], [])

    def test_builder_does_not_exempt_other_missing_routes_or_assets(self):
        _, errors = self._check(
            '<a href="fr/">French</a><img src="assets/missing.png">',
            {"scripts/build/build_site.py": ""})
        self.assertEqual(len(errors), 2)


class YamlGateDependencyTests(unittest.TestCase):
    """YAML 门依赖钉子：无 PyYAML 必须 FAIL 而非降级跳过。

    2026-09-03 事故同族的防线：此前的降级跳过 + 无测试覆盖 = 删掉 CI 的 pip 步骤
    YAML 门零文件校验照绿。本测试模拟 yaml 缺失，钉住 fail-loud 行为。
    """

    def setUp(self):
        self._real_yaml = validate_repo.yaml

    def tearDown(self):
        validate_repo.yaml = self._real_yaml

    def test_missing_pyyaml_fails_loud(self):
        if self._real_yaml is None:
            self.fail("开发环境应安装 PyYAML（pip install pyyaml），否则本测试无法锚定 fail-loud")
        validate_repo.yaml = None
        with unittest.mock.patch("sys.stdout"):  # 吞掉守门脚本正常输出
            rc = validate_repo.main()
        self.assertEqual(rc, 1)
        validate_repo.yaml = self._real_yaml  # 恢复依赖，证明 FAIL 只来自依赖缺失而非仓库内容
        with unittest.mock.patch("sys.stdout"):
            self.assertEqual(validate_repo.main(), 0)


class SyntaxGateTests(unittest.TestCase):
    """py / json 语法门的正负例（YAML 门依赖钉子见 YamlGateDependencyTests）。"""

    def test_bad_python_flagged(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            (td / "broken.py").write_text("def f(:\n  pass\n", encoding="utf-8")
            errors = []
            n = validate_repo.check_python(td, ["broken.py"], errors)
            self.assertEqual(n, 1)
            self.assertEqual(len(errors), 1)
            self.assertIn("语法错误", errors[0])

    def test_good_python_passes(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            (td / "ok.py").write_text("x = 1\n", encoding="utf-8")
            errors = []
            validate_repo.check_python(td, ["ok.py"], errors)
            self.assertEqual(errors, [])

    def test_non_utf8_python_flagged(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            (td / "gbk.py").write_bytes("# 中文\nx = 1\n".encode("gbk"))
            errors = []
            validate_repo.check_python(td, ["gbk.py"], errors)
            self.assertTrue(any("非 UTF-8" in e for e in errors))


# 2 个 skill 的最小仓库：skill 清单的每一处陈述（README 双语徽章与技能表 / llms.txt / package.json /
# core 索引 / 落地页目录·跑马灯·计数 / issue 模板下拉 / dsh 头注释）都与 skills/ 一致
MINI_REPO = {
    "skills/alpha/SKILL.md": "---\nname: alpha\n---\n# alpha\n",
    "skills/beta/SKILL.md": "---\nname: beta\n---\n# beta\n",
    "skills/core/SKILL.md": "# core\n\nskills/ 下其余\n\n2 个 skill（alpha / beta）以相对路径引用。\n",
    "README.md": ("![skills](https://img.shields.io/badge/skills-2-blue)\n\n2 个测试 skill + `core/`\n\n"
                  "| a | [alpha](./skills/alpha/SKILL.md) |\n| b | [beta](./skills/beta/SKILL.md) |\n"
                  "| c | [core](./skills/core/SKILL.md) |\n"),
    "README.en.md": ("![skills](https://img.shields.io/badge/skills-2-blue)\n\n"
                     "| [alpha](./skills/alpha/SKILL.md) |\n| [beta](./skills/beta/SKILL.md) |\n"),
    "llms.txt": ("A framework: 2 testing skills plus `core/`.\n\n## Skills\n\n"
                 "- alpha: does a.\n- beta: does b.\n\n## Key links\n\n- [README](https://x)\n"),
    "package.json": '{"name": "x", "version": "0.0.1", "description": "plugin: 2 testing skills", "private": true}',
    "website/index.html": ('<h1><span class="zh-only">2 个测试技能</span><span class="en-only">2 testing skills</span></h1>'
                   '<a href="https://github.com/o/r/tree/main/skills/alpha">alpha</a>'
                   '<a href="https://github.com/o/r/tree/main/skills/beta">beta</a>'
                   '<div class="ticker" aria-hidden="true"><div class="ticker-track"><div class="ticker-group">'
                   '<span>alpha</span><span>beta</span></div></div></div><main id="main"></main>'),
    ".github/ISSUE_TEMPLATE/bug_report.yml": ("body:\n- type: dropdown\n  id: area\n  attributes:\n    options:\n"
                                              "    - alpha（编排）\n    - beta / 其他 skill\n"),
    ".dsh/plugins/qa-skills.js": "/**\n * 2 个测试技能 + core/\n */\n",
    "skills.sh.json": ('{"$schema": "https://skills.sh/schemas/skills.sh.schema.json", "notGrouped": "bottom", '
                       '"groupings": [{"title": "All", "skills": ["alpha", "beta"]}]}'),
}


class SkillInventoryTests(unittest.TestCase):
    """skill 清单一致性：此前这一整面只靠 RELEASING.md §2 的人工同步表，没有机器检查。

    触发场景（2026-11-30 变异审计）：新增第 13 个 skill 后，README 徽章仍写 12、issue 模板下拉缺
    ai-system-testing，两个校验器、公开 unittest、安装冒烟全部照绿；对清单陈述做单点变异
    （删表行 / 改计数 / 删跑马灯项 / 删下拉项…）十余例全部逃逸。
    """

    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.root = Path(self._td.name)
        for rel, content in MINI_REPO.items():
            p = self.root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content, encoding="utf-8")

    def tearDown(self):
        self._td.cleanup()

    def _errors(self, mutate=None, names=("alpha", "beta")):
        for rel, content in MINI_REPO.items():   # 每次从未变异的基线出发，子用例之间不叠加
            (self.root / rel).write_text(content, encoding="utf-8")
        if mutate:
            rel, fn = mutate
            p = self.root / rel
            p.write_text(fn(p.read_text(encoding="utf-8")), encoding="utf-8")
        errors = []
        validate_repo.check_skill_inventory(self.root, list(names), errors)
        return errors

    def test_consistent_statements_pass(self):
        self.assertEqual(self._errors(), [])

    def test_readme_badge_stale_count_flagged_in_both_languages(self):
        for rel in ("README.md", "README.en.md"):
            errs = self._errors((rel, lambda t: t.replace("skills-2-blue", "skills-12-blue")))
            self.assertTrue(any(rel in e and "12" in e and "实际 skill 数为 2" in e for e in errs), (rel, errs))

    def test_readme_table_missing_and_unknown_skill_flagged(self):
        errs = self._errors(("README.en.md", lambda t: t.replace("| [beta](./skills/beta/SKILL.md) |\n", "")))
        self.assertTrue(any("README.en.md" in e and "缺少 skill ['beta']" in e for e in errs), errs)
        errs = self._errors(("README.md", lambda t: t + "| x | [ghost](./skills/ghost/SKILL.md) |\n"))
        self.assertTrue(any("不存在的 skill ['ghost']" in e for e in errs), errs)

    def test_core_row_in_readme_is_not_a_skill(self):
        """README 里指向 core/SKILL.md 的链接是依赖单元说明，不是第 3 个 skill。"""
        self.assertEqual(self._errors(), [])

    def test_llms_missing_skill_and_stale_count_flagged(self):
        errs = self._errors(("llms.txt", lambda t: t.replace("- beta: does b.\n", "")))
        self.assertTrue(any("llms.txt" in e and "缺少 skill ['beta']" in e for e in errs), errs)
        errs = self._errors(("llms.txt", lambda t: t.replace("2 testing skills", "14 testing skills")))
        self.assertTrue(any("llms.txt" in e and "写的是 14" in e for e in errs), errs)
        errs = self._errors(("llms.txt", lambda t: t + "- ghost: x\n"))
        self.assertEqual(errs, [], "Key links 小节的普通列表项不得被当成 skill 条目")

    def test_package_description_count_and_private_flagged(self):
        errs = self._errors(("package.json", lambda t: t.replace("2 testing skills", "12 testing skills")))
        self.assertTrue(any("package.json" in e and "写的是 12" in e for e in errs), errs)
        errs = self._errors(("package.json", lambda t: t.replace('"private": true', '"private": false')))
        self.assertTrue(any("private" in e for e in errs), errs)

    def test_core_index_count_and_enumeration_flagged(self):
        errs = self._errors(("skills/core/SKILL.md", lambda t: t.replace("2 个 skill（", "12 个 skill（")))
        self.assertTrue(any("skills/core/SKILL.md" in e and "写的是 12" in e for e in errs), errs)
        errs = self._errors(("skills/core/SKILL.md", lambda t: t.replace("alpha / beta", "alpha")))
        self.assertTrue(any("索引未列出 skill ['beta']" in e for e in errs), errs)

    def test_landing_page_directory_ticker_and_counts_flagged(self):
        page = "website/index.html"
        errs = self._errors((page, lambda t: t.replace(
            '<a href="https://github.com/o/r/tree/main/skills/beta">beta</a>', "")))
        self.assertTrue(any("技能目录缺少 skill ['beta']" in e for e in errs), errs)
        errs = self._errors((page, lambda t: t.replace("<span>beta</span>", "")))
        self.assertTrue(any("跑马灯缺少 skill ['beta']" in e for e in errs), errs)
        errs = self._errors((page, lambda t: t.replace("2 testing skills", "12 testing skills")))
        self.assertTrue(any("website/index.html" in e and "写的是 12" in e for e in errs), errs)

    def test_issue_dropdown_missing_skill_flagged(self):
        rel = ".github/ISSUE_TEMPLATE/bug_report.yml"
        errs = self._errors((rel, lambda t: t.replace("    - beta / 其他 skill\n", "")))
        self.assertTrue(any("问题区域下拉缺少 ['beta']" in e for e in errs), errs)

    def test_dsh_header_count_flagged(self):
        errs = self._errors((".dsh/plugins/qa-skills.js", lambda t: t.replace("2 个测试技能", "12 个测试技能")))
        self.assertTrue(any("qa-skills.js" in e and "写的是 12" in e for e in errs), errs)

    def test_skills_sh_groupings_cover_each_skill_once(self):
        """skills.sh 仓库页分组：漏掉新 skill、重复、把 core 列进去都要报。"""
        rel = "skills.sh.json"
        errs = self._errors((rel, lambda t: t.replace('"alpha", "beta"', '"beta"')))
        self.assertTrue(any("skills.sh.json" in e and "缺少 skill ['alpha']" in e for e in errs), errs)
        errs = self._errors((rel, lambda t: t.replace('"beta"', '"beta", "beta"')))
        self.assertTrue(any("skills.sh.json" in e and "出现在多个分组" in e for e in errs), errs)
        errs = self._errors((rel, lambda t: t.replace('"beta"', '"beta", "core"')))
        self.assertTrue(any("core 是依赖单元" in e for e in errs), errs)

    def test_missing_statement_file_and_empty_inventory_flagged(self):
        for rel, content in MINI_REPO.items():
            (self.root / rel).write_text(content, encoding="utf-8")
        (self.root / "llms.txt").unlink()
        errors = []
        validate_repo.check_skill_inventory(self.root, ["alpha", "beta"], errors)
        self.assertTrue(any("llms.txt: 文件缺失" in e for e in errors), errors)
        self.assertTrue(any("没有任何 skill 单元" in e for e in self._errors(names=())))


class GateWiringTests(unittest.TestCase):
    """守门脚本的接线钉子：main() 必须调用每一项检查；check.sh 与 ci.yml 必须真的跑它们。

    触发场景（2026-11-30 门禁自变异审计）：对两个校验器的检查函数逐个禁用后跑公开 unittest，
    26 例里 17 例仍绿——validate_skills 的 main() 接线没有任何测试覆盖；删掉 check.sh 里的校验器
    调用、或把 ci.yml 的检查步骤换成 echo，同样全部照绿（门禁自己坏了没有人知道）。
    """

    def test_validate_repo_main_calls_every_wired_check(self):
        names = ["check_python", "check_yaml", "check_json", "check_md_links", "check_html_assets",
                 "check_bilingual_pairs", "check_jsonld_version", "check_skill_inventory"]
        mocks = {n: unittest.mock.Mock(return_value=0) for n in names}
        with unittest.mock.patch.multiple(validate_repo, **mocks), unittest.mock.patch("sys.stdout"):
            validate_repo.main()
        for n, m in mocks.items():   # 断言持有的 mock：with 退出后模块属性已还原
            m.assert_called(), f"validate_repo.main() 没有调用 {n}"

    def test_validate_skills_main_calls_every_wired_check(self):
        names = ["check_frontmatter", "check_when_not_to_use", "check_references", "check_md_links",
                 "check_section_pointers", "check_versions", "check_tracked_files"]
        mocks = {n: unittest.mock.Mock(return_value=None) for n in names}
        with unittest.mock.patch.multiple(validate_skills, **mocks), unittest.mock.patch("sys.stdout"):
            validate_skills.main()
        for n, m in mocks.items():
            m.assert_called(), f"validate_skills.main() 没有调用 {n}"

    def test_check_sh_runs_both_validators_and_smoke(self):
        text = (REPO / "scripts/check.sh").read_text(encoding="utf-8")
        for needle in ('"$QA_PYTHON" scripts/gates/validate_skills.py', '"$QA_PYTHON" scripts/gates/validate_repo.py',
                       "tests/install/install_smoke.sh", "bash -n install.sh", "node --check .dsh/plugins/qa-skills.js"):
            self.assertIn(needle, text, needle)

    def test_ci_checks_job_runs_check_sh_without_continue_on_error(self):
        import yaml
        workflow = yaml.safe_load((REPO / ".github/workflows/ci.yml").read_text(encoding="utf-8"))
        steps = workflow["jobs"]["checks"]["steps"]
        self.assertTrue(any("bash scripts/check.sh" in (s.get("run") or "") for s in steps))
        self.assertFalse(any(s.get("continue-on-error") for s in steps))


class PayloadShapeTests(unittest.TestCase):
    """skills/ 是随安装器整体复制的发布载荷：合并残留 / 临时文件 / 二进制 / 套娃 SKILL.md 不得入库。

    触发场景（2026-11-30 变异审计）：这四类文件被 git add 后两个校验器、公开 unittest、安装冒烟
    全部照绿，并且实测随安装器进入目标目录；白名单在 skills/ 内只判前缀。
    """

    def test_junk_files_under_skills_flagged(self):
        for f in ("skills/qa/scratch.tmp", "skills/core/evidence.md.orig", "skills/bug-analysis/SKILL.md.rej",
                  "skills/core/scripts/blob.pyc", "skills/api-testing/debug.log", "skills/qa/.DS_Store"):
            self.assertIsNotNone(validate_skills.payload_shape_error(f), f)

    def test_nested_skill_md_flagged(self):
        self.assertIsNotNone(validate_skills.payload_shape_error("skills/qa/vendor/mini-helper/SKILL.md"))

    def test_legit_payload_and_non_payload_paths_pass(self):
        for f in ("skills/qa/SKILL.md", "skills/core/SKILL.md", "skills/core/scripts/case_lint.py",
                  "skills/test-case-writing/templates/markmap_template.md", "README.md",
                  "scripts/check.sh", "tests/x.py"):
            self.assertIsNone(validate_skills.payload_shape_error(f), f)

    def test_binary_flagged(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "skills/core/scripts/blob.bin"
            p.parent.mkdir(parents=True)
            p.write_bytes(b"\x89PNG\x00\x00\x00")
            self.assertIn("二进制", validate_skills.payload_shape_error("skills/core/scripts/blob.bin", root=td))


class RepoSelfCheckTests(unittest.TestCase):
    """自锚定契约：守门脚本对本仓库实跑必须全绿。"""

    @unittest.skipUnless(validate_repo.find_git(), "无 git 环境")
    def test_repo_self_check_green(self):
        self.assertEqual(validate_repo.main(), 0)


if __name__ == "__main__":
    unittest.main()
