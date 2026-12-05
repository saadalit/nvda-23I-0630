import numpy as np

from src.model import FEATURES, features
from tests.test_data import bar


def test_labels_mature_only_on_next_exchange_session():
    dates = ["2025-03-06", "2025-03-07", "2025-03-10", "2025-03-12"]
    frame = features([bar(day) for day in dates])
    assert frame.loc["2025-03-07", "label"] == 0
    assert frame.loc["2025-03-07", "label_date"] == "2025-03-10"
    assert np.isnan(frame.loc["2025-03-10", "label"])
    assert np.isnan(frame.loc["2025-03-12", "label"])


def test_changing_future_cannot_change_past_features():
    dates = [day.strftime("%Y-%m-%d") for day in __import__("pandas").bdate_range("2025-03-03", periods=18)]
    bars = [bar(day) for day in dates]
    before = features(bars[:-1])
    after = features(bars[:-1] + [bar(dates[-1], close=3)])
    assert before[list(FEATURES)].equals(after.loc[before.index, list(FEATURES)])
