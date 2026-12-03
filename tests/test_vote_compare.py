import pandas as pd
import pytest

from contrans import contrans


def test_vote_compare_schema_accepts_dashboard_columns():
    data = pd.DataFrame(
        columns=['icpsr_member', 'icpsr_comparison_member', 'agree']
    )

    contrans.validate_vote_compare_schema(data)


def test_vote_compare_schema_rejects_legacy_name_columns():
    data = pd.DataFrame(columns=['bioname', 'comparison_member', 'agree'])

    with pytest.raises(ValueError, match='vote_compare schema mismatch'):
        contrans.validate_vote_compare_schema(data)
