import unittest

from detection_classes import resolve_filters


NAMES = {24: "backpack", 26: "handbag", 28: "suitcase", 39: "bottle", 63: "laptop", 67: "cell phone"}


class DetectionClassesTests(unittest.TestCase):
    def test_everyday_aliases_expand_to_real_model_classes(self):
        ids, watch, unknown = resolve_filters(["phone", "watch", "bottle", "bag", "laptop"], NAMES)
        self.assertEqual(ids, [24, 26, 28, 39, 63, 67])
        self.assertTrue(watch)
        self.assertEqual(unknown, [])

    def test_watch_only_and_all_classes(self):
        self.assertEqual(resolve_filters(["watch"], NAMES), ([], True, []))
        self.assertEqual(resolve_filters([], NAMES), (None, False, []))

    def test_unknown_class_reported(self):
        self.assertEqual(resolve_filters(["phone", "spaceship"], NAMES), ([67], False, ["spaceship"]))


if __name__ == "__main__":
    unittest.main()
