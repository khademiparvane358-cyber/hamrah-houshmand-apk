from html.parser import HTMLParser
from pathlib import Path
import subprocess
import tempfile

class Scripts(HTMLParser):
    def __init__(self):
        super().__init__()
        self.inside = False
        self.parts = []
        self.current = []
    def handle_starttag(self, tag, attrs):
        if tag.lower() == "script":
            self.inside = True
            self.current = []
    def handle_data(self, data):
        if self.inside:
            self.current.append(data)
    def handle_endtag(self, tag):
        if tag.lower() == "script" and self.inside:
            self.parts.append("".join(self.current))
            self.inside = False

html = Path("app/src/main/assets/index.html").read_text(encoding="utf-8")
parser = Scripts()
parser.feed(html)
checked = 0
with tempfile.TemporaryDirectory() as tmp:
    for i, source in enumerate(parser.parts):
        if not source.strip():
            continue
        path = Path(tmp) / f"script_{i}.js"
        path.write_text(source, encoding="utf-8")
        result = subprocess.run(["node", "--check", str(path)], capture_output=True, text=True)
        if result.returncode:
            raise SystemExit(f"Inline script {i} failed syntax validation:\\n{result.stderr}")
        checked += 1
print(f"JavaScript syntax validation passed for {checked} inline scripts.")
