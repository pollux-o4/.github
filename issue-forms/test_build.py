import unittest

import build

CATALOG = build.load(build.CATALOG)
EXTRA = {"type": "dropdown", "label": "X", "options": ["a"], "required": True}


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

    def test_unknown_field(self):
        self.check({"forms": {"bug_report": {"insert_after": {"os": ["ghost"]}}}})


class RenderTest(unittest.TestCase):
    def test_optional_label_suffix_and_required_flag(self):
        files = build.render(build.resolve(CATALOG, None))
        body = {b.get("id"): b for b in files["bug_report.yml"]["body"]}
        self.assertTrue(body["steps"]["attributes"]["label"].endswith("(선택)"))
        self.assertEqual(body["os"]["validations"], {"required": True})
        self.assertEqual(files["bug_report.yml"]["body"][0]["type"], "markdown")

    def test_checkbox_required_goes_to_each_option(self):
        spec = build.resolve(CATALOG, {"fields": {"searched": {"required": True}}})
        item = build.render_field("searched", spec["fields"]["searched"], "")
        self.assertNotIn("validations", item)
        self.assertTrue(all(o["required"] for o in item["attributes"]["options"]))


if __name__ == "__main__":
    unittest.main()
