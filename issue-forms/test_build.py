import unittest

import build

CATALOG = build.load(build.CATALOG)
EXTRA = {"type": "input", "label": "X", "required": True}


class ResolveTest(unittest.TestCase):
    def test_shared_catalog_is_valid(self):
        build.validate(build.resolve(CATALOG, None))

    def test_overlay_inserts_and_removes(self):
        spec = build.resolve(CATALOG, {
            "fields": {"x": EXTRA},
            "forms": {"bug_report": {"insert_after": {"what-happened": ["x"]}, "remove": ["version"]}},
        })
        self.assertEqual(spec["forms"]["bug_report"]["fields"], ["what-happened", "x", "os", "steps", "screenshots"])
        self.assertEqual(spec["forms"]["feature_request"], CATALOG["forms"]["feature_request"])

    def test_overlay_does_not_mutate_catalog(self):
        build.resolve(CATALOG, {"fields": {"os": {"label": "Y"}}})
        self.assertNotEqual(CATALOG["fields"]["os"]["label"], "Y")

    def test_unknown_anchor_fails(self):
        with self.assertRaises(build.FormError):
            build.resolve(CATALOG, {"forms": {"bug_report": {"insert_after": {"nope": ["os"]}}}})


class ValidateTest(unittest.TestCase):
    def check(self, overlay):
        with self.assertRaises(build.FormError):
            build.validate(build.resolve(CATALOG, overlay))

    def test_question_limit(self):
        self.check({"fields": {"x": EXTRA}, "forms": {"bug_report": {"insert_after": {"version": ["x"]}}}})

    def test_required_before_optional(self):
        self.check({"fields": {"x": EXTRA}, "forms": {"feature_request": {"insert_after": {"screenshots": ["x"]}}}})

    def test_required_dropdown_rejected(self):
        self.check({"fields": {"os": {"required": True}}})

    def test_unknown_field(self):
        self.check({"forms": {"bug_report": {"insert_after": {"os": ["ghost"]}}}})


class RenderTest(unittest.TestCase):
    def setUp(self):
        self.out = build.render(build.resolve(CATALOG, None))

    def body(self, name):
        return {b.get("id"): b for b in self.out["issues"][name]["body"]}

    def test_one_issue_form_per_locale_in_locale_order(self):
        names = sorted(self.out["issues"])
        self.assertEqual(names, ["1-ko-bug_report.yml", "1-ko-feature_request.yml",
                                 "2-en-bug_report.yml", "2-en-feature_request.yml", "config.yml"])

    def test_each_issue_form_is_single_language(self):
        ko, en = self.body("1-ko-bug_report.yml"), self.body("2-en-bug_report.yml")
        self.assertEqual(ko["steps"]["attributes"]["label"], "어떻게 하다가 생겼나요? (선택)")
        self.assertEqual(en["steps"]["attributes"]["label"], "How did it happen? (optional)")
        self.assertIn("Not sure", en["os"]["attributes"]["options"])
        self.assertNotIn("validations", ko["os"])

    def test_discussion_form_is_bilingual(self):
        q = {b.get("id"): b for b in self.out["discussions"]["q-a.yml"]["body"]}
        self.assertEqual(q["tried"]["attributes"]["label"], "지금까지 해 본 것 / What you've tried so far (선택 / optional)")
        self.assertNotIn("name", self.out["discussions"]["q-a.yml"])

    def test_checkbox_required_goes_to_each_option(self):
        spec = build.localized(build.resolve(CATALOG, {"fields": {"searched": {"required": True}}}), "ko")
        item = build.render_field("searched", spec["fields"]["searched"], "선택")
        self.assertNotIn("validations", item)
        self.assertTrue(all(o["required"] for o in item["attributes"]["options"]))


class OutputTest(unittest.TestCase):
    def test_shared_output_is_relative_to_shared_repo(self):
        self.assertEqual(build.outputs(CATALOG, None), {"issues": build.HERE.parent / ".github/ISSUE_TEMPLATE"})

    def test_overlay_output_is_relative_to_cwd_and_not_inherited(self):
        dirs = build.outputs(CATALOG, {"output": {"issues": "a", "discussions": "b"}})
        self.assertEqual(dirs, {"issues": build.Path.cwd() / "a", "discussions": build.Path.cwd() / "b"})

    def test_overlay_without_output_fails(self):
        with self.assertRaises(build.FormError):
            build.outputs(CATALOG, {"fields": {}})


class LocaleTest(unittest.TestCase):
    def test_missing_translation_fails(self):
        spec = build.resolve(CATALOG, {"fields": {"x": {"type": "input", "label": {"ko": "엑스"}}}})
        with self.assertRaises(build.FormError):
            build.validate(spec)

    def test_overlay_can_patch_discussions(self):
        spec = build.resolve(CATALOG, {"discussions": {"q-a": {"remove": ["version"]}}})
        self.assertEqual(spec["discussions"]["q-a"]["fields"], ["question", "tried"])


if __name__ == "__main__":
    unittest.main()
