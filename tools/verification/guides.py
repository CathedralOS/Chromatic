"""Check the local inline links used by the project guides without network access."""
from pathlib import Path
import re
from urllib.parse import unquote, urlsplit


INLINE = re.compile(r"(?P<ticks>`+).*?(?P=ticks)|\]\((?P<link>[^()\s]+)\)")
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")


def local_links(text):
    # Ignore literal examples. The guides use inline Markdown links with
    # bare, whitespace-free destinations. Leave heading IDs to the renderer.
    fence = ""
    for number, line in enumerate(text.splitlines(), 1):
        if fence:
            if line.lstrip().startswith(fence) and not line.strip().strip(fence[0]):
                fence = ""
            continue
        match = FENCE.match(line)
        if match:
            fence = match[1]
            continue
        for match in INLINE.finditer(line):
            if match["ticks"]:
                continue
            address = urlsplit(match["link"])
            if not address.scheme and not address.netloc and address.path:
                yield number, unquote(address.path)


def check_guides(root):
    root = root.resolve()
    documents = [root / "README.md", *sorted((root / "docs").rglob("*.md")),
                 *sorted((root / "tools").glob("*/README.md"))]
    for document in documents:
        if not document.resolve().is_relative_to(root) or not document.is_file():
            raise ValueError(f"missing local guide: {document.relative_to(root)}")
        for line, link in local_links(document.read_text(encoding="utf-8")):
            path = (document.parent / link).resolve()
            if Path(link).is_absolute() or not path.is_relative_to(root) or not path.exists():
                owner = document.relative_to(root)
                raise ValueError(f"{owner}:{line} broken local link: {link}")
