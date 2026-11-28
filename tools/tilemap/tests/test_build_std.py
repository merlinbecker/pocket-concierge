"""build_std: Tiles pixelgleich zu den alten Bitmaps aus render.js (Spec 010, T007, SC-002)."""
import json

import build_std
import pngio


def rows(cell):
    return ["".join("#" if v else "." for v in r) for r in cell]


def test_cells_match_old_compositing(tmp_path):
    assert build_std.main(["--out", str(tmp_path)]) == 0
    t = pngio.load_table(tmp_path / "std-table-16-16.png")
    assert (t.columns, t.rows) == (8, 2)
    g = build_std.grid
    frame = g(build_std.FRAME)
    for n in range(1, 9):   # Icon = Rahmen + Motiv, wie icon() in render.js
        motif = g(build_std.MOTIFS[n])
        want = [[frame[y][x] or motif[y][x] for x in range(16)] for y in range(16)]
        assert t.cell(n - 1) == want, n
    box, fill, check = g(build_std.BOX), g(build_std.BOX_FILL), g(build_std.CHECK)
    assert t.cell(9) == box
    # erledigt: Kasten + Füllung, Haken in Hintergrundfarbe darüber
    assert t.cell(10) == [[(box[y][x] or fill[y][x]) and not check[y][x] for x in range(16)] for y in range(16)]
    assert t.cell(11) == [[box[y][x] or check[y][x] for x in range(16)] for y in range(16)]
    assert t.cell(12) == check
    assert all(t.empty(i) for i in (13, 14, 15))
    assert rows(t.cell(0))[0] == "..############.."


def test_json_describes_cells(tmp_path):
    build_std.main(["--out", str(tmp_path)])
    meta = json.loads((tmp_path / "std.json").read_text(encoding="utf-8"))
    names = {t["name"]: t["cell"] for t in meta["tiles"]}
    assert names["box-open"] == 10 and names["box-done"] == 11 and names["checkmark"] == 13
    assert [t["cell"] for t in meta["tiles"] if t["dsl"]] == list(range(1, 9))


def test_no_overwrite_without_force(tmp_path, capsys):
    build_std.main(["--out", str(tmp_path)])
    p = tmp_path / "std-table-16-16.png"
    p.write_bytes(b"meine Zeichnung")
    assert build_std.main(["--out", str(tmp_path)]) == 1
    assert p.read_bytes() == b"meine Zeichnung"
    assert "Quelle der Wahrheit" in capsys.readouterr().err
    assert build_std.main(["--out", str(tmp_path), "--force"]) == 0
