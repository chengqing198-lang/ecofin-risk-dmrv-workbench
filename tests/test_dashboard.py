"""Check dashboard imports, execution and reactive preset changes."""

from pathlib import Path

import pytest


def test_streamlit_dashboard():
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    entry = Path(__file__).resolve().parents[1] / "app" / "streamlit_app.py"
    dashboard = AppTest.from_file(str(entry), default_timeout=60).run()
    assert not dashboard.exception
    assert len(dashboard.tabs) == 4
    before = dashboard.metric[0].value
    dashboard.selectbox[0].select_index(1).run()
    assert not dashboard.exception
    assert dashboard.metric[0].value != before
    for index in (1, 2, 0):
        dashboard.selectbox(key="replay_case").select_index(index).run()
        assert not dashboard.exception
        assert dashboard.warning
