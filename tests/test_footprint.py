import json

from claude_footprint import data, estimate, ledger
from claude_footprint.displays import DISPLAYS


def line(id, out=100, model="claude-opus-5-5", cwd="/home/me/my_app", **extra):
    return json.dumps({
        "type": "assistant", "timestamp": "2026-12-01T10:00:00.000Z", "cwd": cwd, "sessionId": "s",
        "message": {"id": id, "model": model, "usage": {"input_tokens": 1, "output_tokens": out}}, **extra}) + "\n"


def setup(tmp_path):
    project = tmp_path / "projects/-home-me-my-app"
    project.mkdir(parents=True)
    return ledger.connect(tmp_path / "data/l.db"), tmp_path / "projects", project


def test_dedupes_across_lines_and_files_and_reads_subagents(tmp_path):
    db, root, project = setup(tmp_path)
    (project / "a.jsonl").write_text(line("m1") * 3 + line("x", model="<synthetic>") + "not json \"usage\"\n")
    (project / "b.jsonl").write_text(line("m1") + line("m2"))
    (project / "a/subagents").mkdir(parents=True)
    (project / "a/subagents/agent-1.jsonl").write_text(line("m3", isSidechain=True))
    assert ledger.ingest(db, root) == 3
    assert ledger.ingest(db, root) == 0
    assert {r[0] for r in db.execute("SELECT project FROM replies")} == {"/home/me/my_app"}
    assert db.execute("SELECT sum(sidechain) FROM replies").fetchone()[0] == 1


def test_partial_line_is_picked_up_later_and_history_survives_deletion(tmp_path):
    db, root, project = setup(tmp_path)
    f = project / "a.jsonl"
    second = line("m2")
    f.write_text(line("m1") + second[:40])
    assert ledger.ingest(db, root) == 1
    with f.open("a") as fh:
        fh.write(second[40:])
    assert ledger.ingest(db, root) == 1
    f.unlink()
    assert ledger.ingest(db, root) == 0
    assert db.execute("SELECT count(*) FROM replies").fetchone()[0] == 2


def test_pick_model():
    known = {"claude-opus-4-8", "claude-opus-5", "claude-opus-5-5", "claude-opus-4-5-20251101"}
    assert estimate.pick_model("claude-opus-5-5", known, {}) == "claude-opus-5-5"
    assert estimate.pick_model("claude-opus-5-6", known, {}) == "claude-opus-5-5"
    assert estimate.pick_model("claude-opus-5-2", known, {}) == "claude-opus-5"
    assert estimate.pick_model("claude-novel-1", known, {}) is None
    assert estimate.pick_model("claude-novel-1", known, {"claude-novel-1": "claude-opus-5"}) == "claude-opus-5"


def test_estimates_are_ranges_and_follow_settings(tmp_path):
    db, root, project = setup(tmp_path)
    (project / "a.jsonl").write_text(line("m1") + line("m2", model="claude-novel-1"))
    ledger.ingest(db, root)
    estimate.update(db, "WOR", {})
    world = db.execute("SELECT * FROM replies WHERE id = 'm1'").fetchone()
    assert 0 < world["gwp_min"] < world["gwp_max"]
    assert db.execute("SELECT gwp_min FROM replies WHERE id = 'm2'").fetchone()[0] is None
    estimate.update(db, "FRA", {})
    assert db.execute("SELECT gwp_max FROM replies WHERE id = 'm1'").fetchone()[0] < world["gwp_max"]


def test_every_display_renders_a_snapshot_that_went_through_json(tmp_path):
    db, root, project = setup(tmp_path)
    for step in ("empty", "filled"):
        if step == "filled":
            (project / "a.jsonl").write_text(line("m1", cwd="/home/me/my-app") + line("m2", model="claude-opus-5-6"))
            ledger.ingest(db, root)
            estimate.update(db, "WOR", {})
        snapshot = json.loads(json.dumps(data.snapshot(db, "WOR")))
        for display in DISPLAYS.values():
            assert display.render(snapshot, {})
    assert snapshot["periods"]["all_time"]["replies"] == 2
    assert snapshot["stand_ins"] == {"claude-opus-5-6": "claude-opus-5-5"}


def test_query_groups_and_filters(tmp_path):
    db, root, project = setup(tmp_path)
    (project / "a.jsonl").write_text(
        line("m1") + line("m2") + line("m3", model="claude-haiku-5-5")
        + line("m4", timestamp="2026-11-15T10:00:00.000Z", isSidechain=True))
    ledger.ingest(db, root)
    estimate.update(db, "WOR", {})

    def counts(by, **filters):
        return {tuple(g[d] for d in by): g["replies"] for g in data.query(db, by, **filters)["groups"]}

    assert counts(["month", "model"]) == {
        ("2026-11", "claude-opus-5-5"): 1, ("2026-12", "claude-opus-5-5"): 2, ("2026-12", "claude-haiku-5-5"): 1}
    assert counts(["agent"]) == {("main",): 3, ("subagent",): 1}
    assert counts(["month"], since="2026-12-01", model="OPUS") == {("2026-12",): 2}
    assert data.query(db, ["day"], until="2026-11-30")["total"]["replies"] == 1
    for bad in ({"by": ["nope"]}, {"by": ["day"], "since": "soon"}):
        try:
            data.query(db, **bad)
        except ValueError:
            continue
        raise AssertionError(bad)
