import pandas as pd
import pytest

from activity_overview import classify_bill_topic, format_ordinal, percentile_rank


@pytest.mark.parametrize(
    ('title', 'summary', 'expected'),
    [
        ('Uranium for Energy Independence Act', '', 'Energy & environment'),
        ('Rural Farm and Forestry Act', '', 'Agriculture & food'),
        ('Veterans Medical Care Act', '', 'Defense & foreign affairs'),
        ('Commemorating a local anniversary', '', 'Other')
    ]
)
def test_classify_bill_topic(title, summary, expected):
    assert classify_bill_topic(title, summary) == expected


def test_percentile_rank_uses_midrank_for_ties():
    values = pd.Series([1, 2, 2, 4])

    assert percentile_rank(values, 2) == pytest.approx(50.0)


def test_percentile_rank_handles_empty_series():
    assert percentile_rank(pd.Series(dtype=float), 3) == 0.0


@pytest.mark.parametrize(
    ('value', 'expected'),
    [(1, '1st'), (2, '2nd'), (3, '3rd'), (11, '11th'), (61, '61st')]
)
def test_format_ordinal(value, expected):
    assert format_ordinal(value) == expected
