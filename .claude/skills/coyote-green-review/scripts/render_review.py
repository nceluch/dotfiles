#!/usr/bin/env python3
"""Split a PR diff into hunks and render the grouped review page.

  render_review.py hunks <pr.diff>                  list hunk ids to group
  render_review.py render <pr.diff> <review.json> <out.html>
"""
import json
import re
import sys
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parent.parent / "assets" / "review_template.html"
SPEC_PATH = re.compile(r"(^|/)(spec|test|tests|__tests__|e2e|playwright)/|_spec\.rb$|\.test\.[jt]sx?$|\.spec\.[jt]sx?$")


def parse(diff_text):
    files = []
    cur = None
    for line in diff_text.splitlines():
        if line.startswith("diff --git "):
            cur = {"path": line.split(" b/", 1)[-1], "status": "modified", "hunks": []}
            files.append(cur)
        elif cur is None:
            continue
        elif line.startswith("new file mode"):
            cur["status"] = "added"
        elif line.startswith("deleted file mode"):
            cur["status"] = "deleted"
        elif line.startswith("rename from "):
            cur["status"] = "renamed from " + line[len("rename from "):]
        elif line.startswith("Binary files"):
            cur["status"] = "binary"
        elif line.startswith("@@"):
            m = re.match(r"@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@ ?(.*)", line)
            cur["hunks"].append({"old": int(m[1]), "new": int(m[2]), "ctx": m[3], "raw": []})
        elif cur["hunks"] and line[:1] in (" ", "+", "-", "\\"):
            cur["hunks"][-1]["raw"].append(line)

    hunks = {}
    for f in files:
        spec = bool(SPEC_PATH.search(f["path"]))
        for i, h in enumerate(f["hunks"] or [{"old": 0, "new": 0, "ctx": "", "raw": []}], 1):
            old, new, rows = h["old"], h["new"], []
            for line in h["raw"]:
                kind = line[:1]
                if kind == "+":
                    rows.append(["a", None, new, line[1:]]); new += 1
                elif kind == "-":
                    rows.append(["d", old, None, line[1:]]); old += 1
                elif kind == "\\":
                    rows.append(["x", None, None, line])
                else:
                    rows.append(["c", old, new, line[1:]]); old += 1; new += 1
            hunks[f"{f['path']}#{i}"] = {"file": f["path"], "status": f["status"], "spec": spec,
                                          "ctx": h["ctx"], "rows": rows}
    return hunks


def anchor(finding, hunk_ids, hunks):
    m = re.match(r"(.+?):(\d+)", finding.get("where", ""))
    if not m:
        return None
    path, line = m[1], int(m[2])
    for hid in hunk_ids:
        h = hunks[hid]
        if h["file"] != path:
            continue
        for idx, (_, old, new, _) in enumerate(h["rows"]):
            if new == line:
                return [hid, idx]
        for idx, (kind, old, _, _) in enumerate(h["rows"]):
            if kind == "d" and old == line:
                return [hid, idx]
    return None


def list_hunks(diff_path):
    for hid, h in parse(Path(diff_path).read_text()).items():
        adds = sum(r[0] == "a" for r in h["rows"])
        dels = sum(r[0] == "d" for r in h["rows"])
        tag = " [spec]" if h["spec"] else ""
        print(f"{hid}\t+{adds} -{dels}{tag}\t{h['ctx'][:70]}")


def render(diff_path, review_path, out_path):
    hunks = parse(Path(diff_path).read_text())
    review = json.loads(Path(review_path).read_text())
    groups = review.setdefault("groups", [])
    used = {hid for g in groups for hid in g.get("hunks", [])}
    unknown = sorted(used - hunks.keys())
    if unknown:
        sys.exit("Unknown hunk ids in review.json: " + ", ".join(unknown))
    leftover = [hid for hid in hunks if hid not in used]
    if leftover:
        groups.append({"title": "Ungrouped changes", "summary": "Hunks the review did not place in a group.",
                       "hunks": leftover, "findings": []})
        print(f"warning: {len(leftover)} hunks were ungrouped", file=sys.stderr)
    for g in groups:
        for f in g.get("findings", []):
            f["at"] = anchor(f, g["hunks"], hunks)
            if f["at"] is None:
                print(f"warning: '{f.get('where')}' in '{g['title']}' matches no diff line; shown under the summary",
                      file=sys.stderr)
    data = json.dumps({"pr": review.get("pr", {}), "groups": groups, "hunks": hunks}).replace("<", "\\u003c")
    html = TEMPLATE.read_text().replace("/*__DATA__*/null", data)
    number = review.get("pr", {}).get("number")
    if number:
        html = html.replace("<title>PR review</title>", f"<title>PR #{int(number)} review</title>")
    Path(out_path).write_text(html)
    print(f"wrote {out_path} ({len(groups)} groups, {len(hunks)} hunks)")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "hunks":
        list_hunks(sys.argv[2])
    elif len(sys.argv) == 5 and sys.argv[1] == "render":
        render(*sys.argv[2:])
    else:
        sys.exit(__doc__)
