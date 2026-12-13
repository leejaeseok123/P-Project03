import unittest

import numpy as np
import pandas as pd

from llm.url.cross_validate import (
    assert_disjoint, connected_groups, fit_and_score, fit_weights, inner_split,
)
from llm.url.train_normalization import choose_threshold, grouped_metrics


def fixture():
    rows = []
    for source in ("Kaggle", "PhiUSIIL", "PhreshPhish"):
        for number in range(60):
            for repeat in range(1 + number % 3):
                rows.append({"source": source, "label": number % 2,
                             "domain": f"{source}-{number}.example", "page_hash": None,
                             "key": f"{source}-{number}-{repeat}".encode()})
    frame = pd.DataFrame(rows)
    features = pd.DataFrame({"score": np.where(frame["label"].eq(1), .8, .1)})
    return frame, features, connected_groups(frame)


class CrossValidationTests(unittest.TestCase):
    def test_transitive_page_and_url_links_keep_domains_together(self):
        frame = pd.DataFrame([
            {"domain": "a", "page_hash": "p1", "key": b"1"},
            {"domain": "b", "page_hash": "p1", "key": b"2"},
            {"domain": "b", "page_hash": "p2", "key": b"3"},
            {"domain": "c", "page_hash": "p2", "key": b"4"},
            {"domain": "d", "page_hash": None, "key": b"4"},
            {"domain": "e", "page_hash": None, "key": b"5"},
        ])
        groups = connected_groups(frame)
        self.assertEqual(len(set(groups[:5])), 1)
        self.assertNotEqual(groups[0], groups[5])
        with self.assertRaises(ValueError):
            assert_disjoint(frame, np.array([0]), np.array([1]))

    def test_inner_split_cannot_use_outer_or_reserved_rows(self):
        frame, _, groups = fixture()
        pool = np.arange(len(frame) - 30)
        fit, calibration = inner_split(frame, groups, pool, 42)
        self.assertTrue(set(fit) <= set(pool))
        self.assertTrue(set(calibration) <= set(pool))
        self.assertFalse(set(groups[fit]) & set(groups[calibration]))
        self.assertEqual(set(fit) | set(calibration), set(pool))

    def test_weights_use_only_fit_source_label_counts(self):
        frame, _, _ = fixture()
        frame = frame.iloc[::2]
        weighted = frame.assign(weight=fit_weights(frame))
        totals = weighted.groupby(["source", "label"])["weight"].sum()
        np.testing.assert_allclose(totals, totals.iloc[0])
        self.assertAlmostEqual(weighted["weight"].mean(), 1)

    def test_outer_labels_do_not_change_fitting_or_threshold(self):
        frame, features, groups = fixture()
        # Reserve complete domains, not slices of a repeated domain.
        evaluation = np.flatnonzero(frame["domain"].str.contains("-5[0-9]\\.", regex=True))
        pool = np.setdiff1d(np.arange(len(frame)), evaluation)
        instances = []
        class Model:
            def __init__(self, **kwargs):
                self.fit_rows = None
                self.predicted = []
                instances.append(self)
            def fit(self, values, labels, sample_weight):
                self.fit_rows = values.index.to_numpy()
                return self
            def predict_proba(self, values):
                self.predicted.append(values.index.to_numpy())
                score = values["score"].to_numpy()
                return np.column_stack([1-score, score])
        _, before, _, fit, calibration = fit_and_score(frame, features, groups, pool, evaluation, {}, 42, factory=Model)
        changed = frame.copy()
        changed.loc[evaluation, "label"] = 1-changed.loc[evaluation, "label"]
        _, after, _, new_fit, new_calibration = fit_and_score(changed, features, groups, pool, evaluation, {}, 42, factory=Model)
        np.testing.assert_array_equal(fit, new_fit)
        np.testing.assert_array_equal(calibration, new_calibration)
        np.testing.assert_array_equal(instances[0].fit_rows, fit)
        np.testing.assert_array_equal(instances[0].predicted[0], calibration)
        self.assertEqual(before["threshold"], after["threshold"])
        self.assertNotEqual(before["metrics"]["recall"], after["metrics"]["recall"])

    def test_threshold_budget_handles_ties_in_every_source(self):
        labels = [0]*20 + [1]*3
        frame = pd.DataFrame({"label": labels*2, "source": ["a"]*23 + ["b"]*23})
        scores = np.array([.1]*19 + [.9] + [.8]*3 + [.2]*19 + [.85] + [.7]*3)
        threshold = choose_threshold(frame["label"], scores, frame["source"])
        result = grouped_metrics(frame, scores, threshold)
        self.assertTrue(all(row["fpr"] <= .05 for row in result["by_source"].values()))
        self.assertEqual(result["recall"], 1.)


if __name__ == "__main__":
    unittest.main()
