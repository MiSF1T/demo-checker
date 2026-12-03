"""rerun_all refreshes reports that still have a demo and never deletes the others."""
import csv
import json
import os
import pathlib
import sys
import tempfile
tool = str(pathlib.Path(__file__).resolve().parents[1] / "src"); sys.path.insert(0, tool)
d = pathlib.Path(tempfile.mkdtemp()); os.chdir(d)
R = d / "results"
def rep(name, demo):
    f = R / name; f.mkdir(parents=True); (f / "stats.json").write_text(json.dumps({"match": {"demo": demo}})); (f / "report.html").write_text("old")
rep("2026-11-29_de_nuke", "a.dem"); rep("2026-10-01_de_mirage", "gone.dem"); rep("2026-11-30_de_dust2", "b.dem")
(R / "_progress").mkdir(); (R / "_progress" / "p.html").write_text("x")
(R / "oldflat_stats.json").write_text(json.dumps({})); (R / "oldflat_report.html").write_text("x")
with open("history.csv", "w", newline="") as f:
    csv.writer(f).writerows([["checked_at", "demo", "map"], ["t", "a.dem", "de_nuke"], ["t", "gone.dem", "de_mirage"]])
demos = [d / "a.dem", d / "b.dem"]
for x in demos: x.write_bytes(b"PBDEMS2")
import rerun_all as RA
RA.all_demos = lambda cfg: demos
import check_demo; check_demo.load_settings = lambda: {"workers": 2}    # exercise the parallel path
# stand-in for check_demo.py in the working folder: b.dem fails, a.dem writes a fresh report
(d / "check_demo.py").write_text("""import json, pathlib, sys
name = pathlib.Path(sys.argv[1]).name
print("analysing", name)
if name == "b.dem":
    sys.exit(1)
f = pathlib.Path("results/2026-11-29_de_nuke"); f.mkdir(parents=True, exist_ok=True)
(f / "stats.json").write_text(json.dumps({"match": {"demo": name}})); (f / "report.html").write_text("new")
""")
import batch; batch.CHECK = d / "check_demo.py"
sys.argv = ["rerun_all.py", "--yes"]; RA.main()
names = sorted(p.name for p in R.iterdir())
print(names)
assert (R / "2026-11-29_de_nuke" / "report.html").read_text() == "new"
assert (R / "2026-11-30_de_dust2" / "report.html").read_text() == "old"          # failed re-check keeps old
assert (R / "2026-10-01_de_mirage").exists() and (R / "_progress").exists() and (R / "oldflat_stats.json").exists()
assert not any(n.endswith(".old") for n in names)
rows = list(csv.reader(open("history.csv")))
assert [r[1] for r in rows[1:]] == ["a.dem", "gone.dem"], rows      # old history file left alone
print("rerun test passed")
