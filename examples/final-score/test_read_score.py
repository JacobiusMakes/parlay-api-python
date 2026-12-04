import json
import unittest
from copy import deepcopy
from pathlib import Path

from read_score import final_score


class FinalScoreTests(unittest.TestCase):
    def setUp(self):
        self.games = json.loads(Path(__file__).with_name("example.json").read_text("utf-8"))

    def test_goalless_final(self):
        result = final_score(self.games, "example-portugal-usa")
        self.assertEqual((result["home_score"], result["away_score"]), (0, 0))

    def test_matches_names_even_when_away_comes_first(self):
        result = final_score(self.games, "example-usa-vietnam")
        self.assertEqual((result["home_team"], result["home_score"], result["away_team"], result["away_score"]),
                         ("United States", 3, "Vietnam", 0))

    def test_unfinished_or_unknown_is_not_a_final(self):
        for status in (False, None, 1, "true"):
            game = dict(self.games[0], completed=status)
            with self.subTest(status=status), self.assertRaises(ValueError):
                final_score([game], game["id"])

    def test_missing_or_duplicate_id(self):
        for records in ([], [self.games[0], self.games[0]]):
            with self.assertRaises(ValueError):
                final_score(records, self.games[0]["id"])

    def test_incomplete_ambiguous_and_extra_scores(self):
        for scores in (None, [], [{"name":"Vietnam","score":"0"}], self.games[0]["scores"] * 2,
                       [self.games[0]["scores"][0]] * 2, [None,{}],
                       [{"name":"Unlisted","score":1}, self.games[0]["scores"][1]]):
            with self.subTest(scores=scores), self.assertRaises(ValueError):
                final_score([dict(self.games[0], scores=scores)], self.games[0]["id"])

    def test_rejects_non_scores(self):
        for score in (None, True, -1, 0.5, "3.0", "", "３"):
            game = deepcopy(self.games[0])
            game["scores"][0]["score"] = score
            with self.subTest(score=score), self.assertRaises(ValueError):
                final_score([game], game["id"])

    def test_matching_an_id_does_not_select_a_rematch(self):
        second = deepcopy(self.games[0])
        second.update(id="rematch")
        second["scores"][0]["score"] = 2
        self.assertEqual(final_score([self.games[0],second],"rematch")["away_score"],2)

    def test_input_shape_and_team_identity(self):
        for games in ({}, [dict(self.games[0], home_team="Vietnam")], [dict(self.games[0], away_team="")]):
            with self.assertRaises(ValueError):
                final_score(games, self.games[0]["id"])


if __name__ == "__main__":
    unittest.main()
