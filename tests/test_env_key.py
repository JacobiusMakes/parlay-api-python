import os
import unittest
from unittest.mock import patch

from parlay_api import ParlayAPI


def key_from(env, *args):
    with patch.dict(os.environ, env, clear=True):
        return ParlayAPI(*args).api_key


class EnvKeyOrder(unittest.TestCase):
    def test_current_name_is_read_and_legacy_still_works(self):
        self.assertEqual(key_from({"PARLAY_API_KEY": "current-fixture"}), "current-fixture")
        self.assertEqual(key_from({"PARLAYAPI_KEY": "legacy-fixture"}), "legacy-fixture")
        self.assertEqual(key_from({}), "")

    def test_argument_then_current_then_legacy(self):
        both = {"PARLAY_API_KEY": "current-fixture", "PARLAYAPI_KEY": "legacy-fixture"}
        self.assertEqual(key_from(both, "argument-fixture"), "argument-fixture")
        self.assertEqual(key_from(both), "current-fixture")
        blank = {"PARLAY_API_KEY": "  ", "PARLAYAPI_KEY": "legacy-fixture"}
        self.assertEqual(key_from(blank), "legacy-fixture")


if __name__ == "__main__":
    unittest.main()
