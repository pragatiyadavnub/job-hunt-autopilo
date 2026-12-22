"""Import a Markdown employer directory as unverified research leads."""
import argparse
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "discovery" / "hunter"
LINK = re.compile(r"\[([^\]]+)\]\((https?://[^\s)]+)\)")


def parse_directory(text):
    rows = []
    section = None
    category = "Company directory"
    for line in text.splitlines():
        if line.startswith("## "):
            section = line[3:].strip()
        elif line.startswith("### "):
            if section == "Company directory":
                category = line[4:].strip()
        elif section == "Company directory" and line.startswith("|"):
            cells = [c.strip() for c in line.strip("|").split("|")]
            match = LINK.fullmatch(cells[0]) if cells else None
            if not match or len(cells) < 2:
                continue
            url = urlsplit(match[2])
            if url.scheme != "https" or not url.hostname or url.username or url.password:
                continue
            rows.append(dict(name=match[1], careers=match[2],
                             category=category,
                             reference_city=cells[1] if len(cells) >= 3 else "",
                             sector=cells[-1]))
    return rows


def name_key(name):
    return re.sub(r"[^a-z0-9]+", "", name.casefold())


def research_queue(rows, feed_names=(), portal_names=()):
    feeds = {name_key(x) for x in feed_names}
    portals = {name_key(x) for x in portal_names}
    seen = set()
    result = []
    for row in rows:
        key = name_key(row["name"])
        if not key or key in seen:
            continue
        seen.add(key)
        status = ("feed configured" if key in feeds else
                  "portal configured" if key in portals else "verify career site and feed")
        result.append(dict(row, status=status))
    return sorted(result, key=lambda r: (
        r["status"] != "verify career site and feed",
        r["category"] != "Gujarat targets", r["name"].casefold()))


def build(root=OUT):
    source = root / "india_directory.json"
    if not source.exists():
        return []
    panel = json.loads((HERE / "hunter_panel.json").read_text(encoding="utf-8-sig"))
    portals = json.loads((HERE / "portal_panel.json").read_text(encoding="utf-8-sig"))
    rows = research_queue(json.loads(source.read_text(encoding="utf-8-sig")),
                          [panel["directory"][k]["name"] for k in panel["active"]], portals)
    target = root / "india_research_queue.json"
    temporary = target.with_suffix(".tmp")
    temporary.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(target)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("guide", type=Path)
    options = parser.parse_args()
    rows = parse_directory(options.guide.read_text(encoding="utf-8-sig"))
    if not rows:
        parser.error("no company directory entries found")
    OUT.mkdir(parents=True, exist_ok=True)
    target = OUT / "india_directory.json"
    with target.open("x", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False, indent=2)
    print("Imported", len(rows), "directory entries; queued", len(build()), "for review")


if __name__ == "__main__":
    main()
