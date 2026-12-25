"""Visitors must not see each other's uploads, and a saved file must restore the work exactly."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

os.environ["RAG_FORCE_FALLBACK_EMBEDDER"] = "1"

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

import app
from logic import saved_work
from rag.loader import load_file_to_chunks

SECRET = "Component: Secret bracket\nFailure Mode: zebrafish resonance crack\n" + "zebrafish resonance crack confidential finding " * 4


def _visitor():
    return AppTest.from_file(str(REPO / "app.py"), default_timeout=60).run()


def _click(ui, label):
    next(button for button in ui.button if button.label == label).click()
    ui.run()
    assert not ui.exception


def _upload(ui):
    chunks = load_file_to_chunks("secret.md", "Lessons Learned", "Unknown", file_bytes=SECRET.encode())
    assert ui.session_state["rag_store"].upsert_document(chunks) == 1


def _files(ui):
    chunks = ui.session_state["rag_store"].export_chunks()
    return {chunk["metadata"]["file_name"] for chunk in chunks}


def _save(ui):
    state = ui.session_state
    return saved_work.dump(
        {field: state[field] for field in app.COMPONENT_FIELDS},
        state["draft_inputs"],
        state["demo_gap_mode"],
        {name: state[name] for name in app.SAVED_TABLES},
        state["rag_store"].export_chunks(),
    )


def _load(raw):
    return saved_work.load(raw, app.COMPONENT_FIELDS, app.SAVED_TABLES)


@pytest.fixture()
def drafted():
    ui = _visitor()
    _click(ui, "Load Selected Part")
    _click(ui, "Generate Drafts")
    return ui


# ------------------------------------------------------------------ isolation
def test_visitors_have_separate_knowledge_bases():
    first, second = _visitor(), _visitor()
    demo_files = _files(second)
    assert len(demo_files) == 7
    _upload(first)
    assert "secret.md" in _files(first)
    second.run()
    assert _files(second) == demo_files

    second.text_input(key="kb_query").set_value("zebrafish resonance crack").run()
    assert not any("zebrafish" in code.value for code in second.code)
    first.text_input(key="kb_query").set_value("zebrafish resonance crack").run()
    assert any("zebrafish" in code.value for code in first.code)


def test_clearing_one_knowledge_base_leaves_the_others():
    first, second = _visitor(), _visitor()
    _upload(second)
    _click(first, "Clear knowledge base")
    second.run()
    assert _files(first) == set()
    assert "secret.md" in _files(second)
    assert len(_files(_visitor())) == 7  # a new visitor still gets the demo corpus


def test_nothing_is_written_to_disk(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    before = {path for path in (REPO / "data").rglob("*")}
    ui = _visitor()
    _upload(ui)
    assert list(tmp_path.iterdir()) == []
    assert {path for path in (REPO / "data").rglob("*")} == before


# --------------------------------------------------------------- save and open
def test_saved_work_restores_every_table_input_and_document(drafted):
    _upload(drafted)
    drafted.session_state["dfmea_df"].loc[0, "Potential Cause / Mechanism"] = "Edited: β-phase, “quoted” µm"
    drafted.session_state["dvp_df"].loc[0, "Test Owner"] = None
    work = _load(_save(drafted))
    for name in app.SAVED_TABLES:
        pd.testing.assert_frame_equal(work.tables[name], drafted.session_state[name], check_exact=True)
    assert work.inputs == work.draft_inputs == drafted.session_state["draft_inputs"]
    assert work.demo_gap_mode is True
    assert work.chunks == drafted.session_state["rag_store"].export_chunks()


def test_blank_work_can_be_saved_and_opened():
    ui = _visitor()
    work = _load(_save(ui))
    assert work.draft_inputs is None
    assert all(table.empty for table in work.tables.values())


class _Upload:
    def __init__(self, raw):
        self.raw = raw

    def getvalue(self):
        return self.raw


@pytest.fixture()
def session(monkeypatch):
    class State(dict):
        __getattr__ = dict.__getitem__
        __setattr__ = dict.__setitem__

    state = State()
    monkeypatch.setattr(app.st, "session_state", state)
    app.init_state()
    return state


def test_opening_replaces_the_session(drafted, session):
    _upload(drafted)
    session["upload"] = _Upload(_save(drafted))
    app.open_saved_work("upload")
    assert session["saved_work_message"][0] == "success"
    assert session["component_name"] == drafted.session_state["component_name"]
    assert session["dfmea_df"].equals(drafted.session_state["dfmea_df"])
    assert app.changed_draft_inputs() == []
    found = session["rag_store"].search("zebrafish resonance crack", top_k=1)
    assert found[0]["metadata"]["file_name"] == "secret.md"


def _broken(raw, change):
    payload = json.loads(raw)
    change(payload)
    return json.dumps(payload).encode()


@pytest.mark.parametrize(
    "change",
    [
        lambda p: p.update(format="other"),
        lambda p: p.update(version=2),
        lambda p: p.update(version="1"),
        lambda p: p.pop("tables"),
        lambda p: p["tables"].pop("dvp_df"),
        lambda p: p["tables"]["dfmea_df"]["data"][0].pop(),
        lambda p: p["tables"]["dfmea_df"]["data"][0].__setitem__(
            p["tables"]["dfmea_df"]["columns"].index("Severity"), "nine"
        ),
        lambda p: p["tables"]["dfmea_df"]["data"][0].__setitem__(
            p["tables"]["dfmea_df"]["columns"].index("Severity"), float("inf")
        ),
        lambda p: p["tables"]["dfmea_df"]["data"][0].__setitem__(0, {"nested": 1}),
        lambda p: p.update(inputs=[]),
        lambda p: p.update(knowledge_base=[{"chunk_id": "x"}]),
    ],
)
def test_damaged_files_are_refused_and_change_nothing(drafted, session, change):
    raw = _broken(_save(drafted), change)
    with pytest.raises(saved_work.SavedWorkError):
        _load(raw)
    session["upload"] = _Upload(raw)
    before = {key: value for key, value in session.items() if key != "saved_work_message"}
    app.open_saved_work("upload")
    assert session["saved_work_message"][0] == "error"
    assert all(session[key] is value for key, value in before.items())


@pytest.mark.parametrize("raw", [b"", b"\xff\xfe\x00", b"not json", b"[]", b"[" * 200_000])
def test_other_files_are_refused(raw):
    with pytest.raises(saved_work.SavedWorkError):
        _load(raw)


def test_file_from_an_older_table_layout_opens_with_blank_new_columns(drafted):
    def drop_columns(payload):
        table = payload["tables"]["dfmea_df"]
        for name in ("Draft Basis", "RPN"):
            index = table["columns"].index(name)
            table["columns"].pop(index)
            for row in table["data"]:
                row.pop(index)

    table = _load(_broken(_save(drafted), drop_columns)).tables["dfmea_df"]
    assert list(table.columns) == app.DFMEA_COLUMNS
    assert table["Draft Basis"].eq("").all() and table["RPN"].isna().all()


# ------------------------------------------------------------------- table edits
class _Rerun(Exception):
    pass


def test_consecutive_edits_are_all_kept(drafted, session, monkeypatch):
    """An editor given new data forgets the edit in flight, so its starting rows must not move."""
    session["dfmea_df"] = drafted.session_state["dfmea_df"]
    starts = []

    def editor(data, key, **_):
        starts.append((key, data))
        edits = session.setdefault(key, {"edited_rows": {}, "added_rows": [], "deleted_rows": []})
        data = data.copy()
        for row, cells in edits["edited_rows"].items():
            for column, value in cells.items():
                data.loc[row, column] = value
        return data

    def rerun():
        raise _Rerun

    monkeypatch.setattr(app.st, "data_editor", editor)
    monkeypatch.setattr(app.st, "rerun", rerun)

    def draw():
        app.edit_table("dfmea_df", recalculate=app.recalculate_dfmea_derived_fields)

    draw()
    key = starts[-1][0]
    for row, text in enumerate(["one", "two", "three"]):
        session[key]["edited_rows"][row] = {"Potential Cause / Mechanism": text}
        draw()
    assert {start_key for start_key, _ in starts} == {key}
    assert list(session["dfmea_df"]["Potential Cause / Mechanism"][:3]) == ["one", "two", "three"]

    # A rating edit restarts the editor once, so the calculated columns are redrawn.
    session[key]["edited_rows"][0]["Severity"] = 1
    with pytest.raises(_Rerun):
        draw()
    draw()
    assert starts[-1][0] != key
    row = starts[-1][1].iloc[0]
    assert row["Severity"] == 1 and row["RPN"] == row["Occurrence"] * row["Detection"]
    assert row["Potential Cause / Mechanism"] == "one"


def test_unexpected_numbers_in_document_details_do_not_break_the_knowledge_base(drafted, session):
    def number_everything(payload):
        metadata = payload["knowledge_base"][0]["metadata"]
        metadata.update({key: 5 for key in metadata})

    session["upload"] = _Upload(_broken(_save(drafted), number_everything))
    app.open_saved_work("upload")
    assert session["saved_work_message"][0] == "success"
    session["rag_store"].get_collection_stats()
    assert session["rag_store"].export_chunks()[0]["metadata"]["row_number"] == 5
