"""Backup reader for public employer job pages that stay empty because they need JavaScript.

    python -I tools/js_page.py <job page address> [--title "Job title"] [--company "Employer"] [--save]
    python -I tools/js_page.py --check       is it installed and working?
    python -I tools/js_page.py --install     put the pinned standard Windows build in place (official release, checksum checked)

Runs the standard Obscura headless browser (Apache-2.0, https://github.com/h4ckf0r0day/obscura), when it is
installed under <home>/jobtools/obscura/<version>/ or named in OBSCURA_EXE. Not installed = nothing happens.
board_jd.py calls backup() last, only for employer pages that the normal readers left empty.

Limits, on purpose:
  - never a job board (LinkedIn, Indeed, Naukri, Glassdoor, Foundit ...): BOARDS below;
  - never a page or site that refused, paused or failed to connect in the same run: only the reasons in EMPTY;
  - robots.txt is obeyed; no stealth build or flag, no proxy, no sign-in, no form;
  - one page at a time per site with a pause, at most MAX_PAGES a run; a refusal stops that site.
"""
import argparse
import hashlib
import io
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
import jd_store  # noqa: E402

VERSION = "0.2.9"
RELEASE = f"https://github.com/h4ckf0r0day/obscura/releases/download/v{VERSION}/obscura-x86_64-windows.zip"
SHA256 = "3f0b770e5eee4aa2f3de8c0fff871cab47f5ec3c315312f7659b420acc9554e9"
FILES = {"obscura.exe", "obscura-worker.exe", "vcruntime140.dll", "vcruntime140_1.dll"}
MAX_PAGES, PAGE_SECONDS, PAUSE, SITES_AT_ONCE = 20, 30, 3, 4
BOARDS = re.compile(r"(^|\.)(linkedin|indeed|naukri|naukrigulf|glassdoor|foundit|monsterindia|iimjobs|shine|timesjobs|"
                    r"bayt|gulftalent|ziprecruiter)\.", re.I)
# What the normal readers write when a page opened but gave no job text. Everything else (PermissionError,
# ConnectionError, host paused, robots, guard review ...) is a refusal or a doubt and stays a gap.
EMPTY = {None, "", "no text", "no verified text", "no approved reader or paused", "snippet only",
         "existing description needs review", "ValueError", "KeyError", "IndexError", "TypeError"}
REFUSED = re.compile(r"access denied|attention required|verify (that )?you are (a )?human|you.{0,3}re human|"
                     r"unusual traffic|too many requests|request blocked|are you a robot|robots\.txt|"
                     r"\b(403|406|429)\b.{0,20}(forbidden|error|too many)|http(/\d)?[ /:]*(403|406|429)\b", re.I)
# Tenant boilerplate alone ("About us", "Apply now") is not a description.
DUTIES = re.compile(r"responsibilit|dut(y|ies)\b|job description|job purpose|your role|you will|you.ll|what you|"
                    r"job profile|key accountabilit|role overview|qualification|years.{0,20}experience", re.I)
END = re.compile(r"\n\s*(similar jobs|related jobs|jobs you might|recommended jobs|share this job|cookie preferences)\b", re.I)


def program():
    named = os.environ.get("OBSCURA_EXE")
    if named:
        return Path(named) if Path(named).is_file() else None
    found = [p for n in ("obscura.exe", "obscura") for p in (Path.home() / "jobtools" / "obscura").glob("*/" + n)]
    return max(found, key=lambda p: [int(x) for x in re.findall(r"\d+", p.parent.name)], default=None)


def download():
    import requests
    r = requests.get(RELEASE, timeout=(10, 60))
    r.raise_for_status()
    return r.content


def install(get=download, home=None):
    """Same steps for any AI: official file, fixed checksum, only the four expected files, never over an existing copy."""
    folder = (home or Path.home()) / "jobtools" / "obscura" / ("v" + VERSION)
    if (folder / "obscura.exe").is_file():
        return "already installed: " + str(folder)
    data = get()
    if hashlib.sha256(data).hexdigest() != SHA256:
        return "STOPPED: the file does not match the pinned checksum; nothing installed"
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        if set(z.namelist()) != FILES:
            return "STOPPED: unexpected files in the archive; nothing installed"
        folder.mkdir(parents=True, exist_ok=True)
        z.extractall(folder)
    return "installed: " + str(folder)


def check(run=subprocess.run):
    exe = program()
    if not exe:
        return False, "not installed; run --install"
    r = run([str(exe), "fetch", "https://example.com", "--timeout", "20", "--dump", "text"], capture_output=True, timeout=40)
    ok = b"domain" in r.stdout.lower()
    return ok, f"{'working' if ok else 'NOT working'}: {exe}"


def allowed(url):
    p = urlsplit(url or "")
    return p.scheme == "https" and bool(p.hostname) and p.netloc == p.hostname and not BOARDS.search(p.hostname)


def words(text):
    return " ".join(re.findall(r"\w+", str(text).casefold()))


def job_text(page, title):
    """The part of the page that belongs to this job: from its title to the list of other jobs."""
    if title:
        at = [m.start() for m in re.finditer(re.escape(title.strip()), page, re.I)]
        if not at and words(title) not in words(page):
            return "", "title not on page"
        page = page[at[0]:] if at else page
    end = END.search(page)
    page = (page[:end.start()] if end else page).strip()
    if not DUTIES.search(page):
        return "", "no duties on page"
    return page, "read"


def read(url, title="", run=subprocess.run):
    """(text, outcome). Outcome "refused" means: do not ask this site again."""
    exe = program()
    if not allowed(url):
        return "", "not allowed"
    if not exe:
        return "", "Obscura not installed"
    try:
        r = run([str(exe), "fetch", url, "--obey-robots", "--timeout", str(PAGE_SECONDS), "--wait-until", "networkidle0",
                 "--dump", "text"], capture_output=True, timeout=PAGE_SECONDS + 15)
    except subprocess.TimeoutExpired:
        return "", "timeout"
    page, said = (x.decode("utf-8", "replace") for x in (r.stdout, r.stderr))
    if REFUSED.search(said) or (len(page) < 1500 and REFUSED.search(page)):
        return "", "refused"
    if r.returncode or not page.strip():
        return "", "no page"
    return job_text(page, title)


def backup(rows, accept, reader=read, sleep=time.sleep):
    """Fill rows the normal readers left empty. accept(row, source, method) is board_jd's own check."""
    host = lambda x: urlsplit(x.get("url") or "").hostname  # noqa: E731
    waiting = [x for x in rows if not x.get("jd_evidence") and str(x.get("site") or "").startswith("career-site:")]
    refused = {host(x) for x in waiting if x.get("reason") not in EMPTY}
    todo = [x for x in waiting if allowed(x.get("url")) and host(x) not in refused][:MAX_PAGES]
    if not todo or (reader is read and not program()):
        return 0, 0
    groups = {}
    for x in todo:
        groups.setdefault(host(x), []).append(x)

    def site(items):
        got = 0
        for i, x in enumerate(items):
            if i:
                sleep(PAUSE)
            text, outcome = reader(x["url"], x.get("title") or "")
            if text and accept(x, dict(x, description=text), "Obscura page"):
                x.pop("reason", None)
                got += 1
                continue
            x["reason"] = "Obscura: " + (outcome if outcome != "read" else "no verified text")
            if outcome == "refused":
                for rest in items[i + 1:]:
                    rest["reason"] = "Obscura: site refused"
                break
        return got
    with ThreadPoolExecutor(SITES_AT_ONCE) as pool:
        return sum(pool.map(site, groups.values())), len(todo)


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("url", nargs="?")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--install", action="store_true")
    ap.add_argument("--title", default="")
    ap.add_argument("--company", default="")
    ap.add_argument("--location", default="")
    ap.add_argument("--save", action="store_true", help="keep the text in the shared description store (needs --title and --company)")
    a = ap.parse_args()
    if a.install:
        said = install()
        print(said)
        if said.startswith("STOPPED"):
            return 1
    if a.install or a.check:
        ok, said = check()
        print(said)
        return 0 if ok else 1
    if not a.url:
        ap.error("give a job page address, --check or --install")
    if a.save and not (a.title and a.company):
        ap.error("--save needs --title and --company")
    text, outcome = read(a.url, a.title)
    print(text or outcome)
    if text and a.save:
        print(jd_store.save_jd(a.url, text, title=a.title, company=a.company, location=a.location, source="Obscura page")["action"])
    return 0 if text else 1


if __name__ == "__main__":
    sys.exit(main())
