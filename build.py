"""Build index.html: app.html with every clip in manifest.json inlined as a data: URI.

The page is a single self-contained file, so it works from GitHub Pages, from
`python3 -m http.server`, or anywhere else it is served over HTTPS or localhost.
Usage: python3 build.py
"""
import base64, json, pathlib

ROOT = pathlib.Path(__file__).parent
manifest = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
data = [{"group": e["group"], "text": e["text"], "focus": e["focus"],
         "clips": {v: "data:audio/mpeg;base64," + base64.b64encode((ROOT / "clips" / c["file"]).read_bytes()).decode()
                   for v, c in e["clips"].items()}}
        for e in manifest]
html = (ROOT / "app.html").read_text(encoding="utf-8").replace("__DATA__", json.dumps(data, ensure_ascii=False))
out = ROOT / "index.html"
out.write_text(html, encoding="utf-8")
print(out.name, round(out.stat().st_size / 1024), "KB")
