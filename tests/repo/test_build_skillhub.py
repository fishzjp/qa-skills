"""scripts/build/build_skillhub.py：腾讯 SkillHub 发布副本生成器。

SkillHub 的发布规范要求顶层 slug / displayName / version / summary / license，与 Agent Skills 规范
（顶层键封闭集合）互斥——主树保持规范形态，副本由本脚本生成。这里钉住：五个字段齐全且来源正确、
正文与其余文件一字不改、主树与副本两种形态不会被混淆。
"""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]


def _load(name, group="build"):
    spec = importlib.util.spec_from_file_location(name, REPO / "scripts" / group / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


bh = _load("build_skillhub")
vs = _load("validate_skills", "gates")


def _frontmatter(text):
    return text.split("---\n")[1]


def _body(text):
    return text.split("---\n", 2)[2]


class BuildSkillHubTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls._td = tempfile.TemporaryDirectory()
        cls.out = Path(cls._td.name) / "copy"
        cls.written, cls.errors = bh.build(cls.out)
        cls.summaries, _ = bh.load_summaries()

    @classmethod
    def tearDownClass(cls):
        cls._td.cleanup()

    def test_every_unit_is_generated_and_self_check_passes(self):
        units = sorted(p.name for p in (REPO / "skills").iterdir() if (p / "SKILL.md").is_file())
        self.assertEqual(sorted(self.written), units)
        self.assertEqual(self.errors, [])

    def test_platform_fields_come_from_the_spec_form(self):
        for unit, fields in self.written.items():
            copy = _frontmatter((self.out / unit / "SKILL.md").read_text(encoding="utf-8"))
            source = _frontmatter((REPO / "skills" / unit / "SKILL.md").read_text(encoding="utf-8"))
            self.assertEqual(fields["slug"], unit)
            self.assertEqual(fields["displayName"], vs._fm_metadata(source)[0]["display-name"], unit)
            self.assertEqual(fields["version"], vs._fm_metadata(source)[0]["version"], unit)
            self.assertEqual(fields["license"], "MIT")
            self.assertEqual(fields["summary"], self.summaries[unit], unit)
            self.assertEqual(f"slug: {unit}", copy.split("\n")[0])  # 副本 frontmatter 首行即 slug

    def test_body_and_other_files_are_untouched_and_caches_excluded(self):
        for unit in self.written:
            src, dst = REPO / "skills" / unit, self.out / unit
            self.assertEqual(_body((dst / "SKILL.md").read_text(encoding="utf-8")),
                             _body((src / "SKILL.md").read_text(encoding="utf-8")), unit)
            src_files = sorted(str(p.relative_to(src)) for p in src.rglob("*") if p.is_file()
                               and "__pycache__" not in p.parts and p.suffix != ".pyc")
            dst_files = sorted(str(p.relative_to(dst)) for p in dst.rglob("*") if p.is_file())
            self.assertEqual(dst_files, src_files, unit)
            for rel in src_files:
                if rel != "SKILL.md":
                    self.assertEqual((dst / rel).read_bytes(), (src / rel).read_bytes(), (unit, rel))

    def test_copy_is_valid_yaml_with_string_platform_fields(self):
        try:
            import yaml
        except ImportError:
            self.skipTest("PyYAML 缺失")
        for unit in self.written:
            data = yaml.safe_load(_frontmatter((self.out / unit / "SKILL.md").read_text(encoding="utf-8")))
            for key in bh.PLATFORM_FIELDS:
                self.assertIsInstance(data.get(key), str, (unit, key))
                self.assertTrue(data[key].strip(), (unit, key))
            self.assertNotIn("slug", yaml.safe_load(_frontmatter((REPO / "skills" / unit / "SKILL.md").read_text(encoding="utf-8"))))

    def test_copy_is_deliberately_not_spec_form_and_source_is(self):
        """两种形态互斥：副本会被仓库自己的规范门拒收，主树通过——防止有人把副本当主树提交（或反之）。"""
        for unit in self.written:
            copy_errors, source_errors = [], []
            vs.check_frontmatter((self.out / unit / "SKILL.md").read_text(encoding="utf-8"), unit, copy_errors)
            vs.check_frontmatter((REPO / "skills" / unit / "SKILL.md").read_text(encoding="utf-8"), unit, source_errors)
            self.assertTrue(any("顶层键" in e and "slug" in e for e in copy_errors), (unit, copy_errors))
            self.assertEqual(source_errors, [], (unit, source_errors))

    def test_slug_prefix_and_only(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "prefixed"
            written, errors = bh.build(out, slug_prefix="fishzjp-qa-skills-", only=["qa", "api-testing"])
            self.assertEqual(sorted(written), ["api-testing", "qa"])
            self.assertEqual(errors, [])
            self.assertEqual(written["qa"]["slug"], "fishzjp-qa-skills-qa")
            self.assertEqual(sorted(p.name for p in out.iterdir()), ["api-testing", "qa"])
            with self.assertRaises(ValueError):
                bh.build(out, only=["nope"])

    def test_summary_override_file_wins_and_bad_file_is_reported(self):
        with tempfile.TemporaryDirectory() as td:
            override = Path(td) / "s.json"
            override.write_text(json.dumps({"qa": "自定义简介"}, ensure_ascii=False), encoding="utf-8")
            merged, err = bh.load_summaries(override)
            self.assertIsNone(err)
            self.assertEqual(merged["qa"], "自定义简介")
            self.assertIn("api-testing", merged, "default file still provides the rest")
            override.write_text("{not json", encoding="utf-8")
            _, err = bh.load_summaries(override)
            self.assertIsNotNone(err)
            written, _ = bh.build(Path(td) / "o", summaries=merged, only=["qa"])
            self.assertEqual(written["qa"]["summary"], "自定义简介")

    def test_source_without_spec_metadata_is_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "skills" / "legacy"
            src.mkdir(parents=True)
            (src / "SKILL.md").write_text("---\nname: legacy\nslug: legacy\nversion: 0.10.0\ndescription: \"x\"\n---\n",
                                          encoding="utf-8")
            for text in ((src / "SKILL.md").read_text(encoding="utf-8"),):
                with self.assertRaisesRegex(ValueError, r"^legacy: frontmatter 缺 (license|metadata)"):
                    bh.platform_frontmatter("legacy", text, "", {})
            (src / "SKILL.md").write_text("---\nname: legacy\nlicense: MIT\ndescription: \"x\"\n---\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "缺 metadata"):
                bh.platform_frontmatter("legacy", (src / "SKILL.md").read_text(encoding="utf-8"), "", {})

    def test_build_without_summaries_loads_default_chinese_summaries(self):
        """直接调用 build()（不经 main）也要带默认中文简介——否则发布副本的 summary 会退回英文 description。"""
        with tempfile.TemporaryDirectory() as td:
            written, _ = bh.build(Path(td) / "o", only=["qa"])
            self.assertEqual(written["qa"]["summary"], self.summaries["qa"])


if __name__ == "__main__":
    unittest.main()
