"""Add a company from an "Add company" issue: find its board, append it to companies.yaml, explain the result.

Run by .github/workflows/add-company.yml, only for issues the repo owner opened. Reads the issue body
from ISSUE_BODY. Writes the reply to out/add_comment.md, and out/add_ok when the company was added.
"""

import json
import os
import re
import sys
from pathlib import Path

import yaml

from job_watch.sources import resolve

URL_FIELD = "Careers page or job board URL"
NAME_FIELD = "Company name (optional)"


def parse_form(body):
    """GitHub issue forms render as '### Label' followed by the answer; an empty answer is '_No response_'."""
    fields = {}
    for block in re.split(r"^### ", body or "", flags=re.M)[1:]:
        label, _, value = block.partition("\n")
        value = value.strip()
        fields[label.strip()] = "" if value == "_No response_" else value
    return fields


def add_company(root, url, name="", resolver=resolve):
    """Return (added, message). Appends one line to companies.yaml when the board is new."""
    url, name = url.strip(), " ".join(name.split())[:80]
    if not re.fullmatch(r"https?://[^\s]{3,300}", url):
        return False, f"`{url[:100]}` is not a web address. Paste the careers page URL, starting with https://."
    path = Path(root) / "companies.yaml"
    companies = yaml.safe_load(path.read_text())["companies"]
    try:
        board = resolver({"url": url, "name": name})
    except Exception as e:
        return False, (f"Could not find a supported job board at {url} ({e}). Supported: Greenhouse, Lever, "
                       "Ashby, SmartRecruiters, Recruitee, Zoho Recruit, Keka and Workday, and public Telegram channels (t.me links). In-house careers sites can't be read.")
    ats, token = board["ats"], board["token"]
    for c in companies:
        if (c.get("ats"), c.get("token")) == (ats, token) or c.get("url") == url:
            return False, f"Already watching {c.get('name') or token} (`{ats}: {token}`)."
    name = name or board.get("name") or token
    text = path.read_text()
    indent = (re.findall(r"^( *)- ", text, flags=re.M) or ["  "])[-1]  # match the list's existing indent
    line = f"{indent}- {{name: {json.dumps(name)}, ats: {ats}, token: {json.dumps(token)}}}\n"
    path.write_text(text + ("" if text.endswith("\n") else "\n") + line)
    return True, (f"Added **{name}**: its {ats} board `{token}`. A run has started. Its current jobs appear on "
                  "the portal in a few minutes, without an alert; you'll be alerted about jobs it posts after that.")


def main():
    root = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
    fields = parse_form(os.environ.get("ISSUE_BODY", ""))
    added, message = add_company(root, fields.get(URL_FIELD, ""), fields.get(NAME_FIELD, ""))
    out = root / "out"
    out.mkdir(exist_ok=True)
    (out / "add_comment.md").write_text(message + "\n")
    if added:
        (out / "add_ok").write_text("")
    print(message)


if __name__ == "__main__":
    main()
