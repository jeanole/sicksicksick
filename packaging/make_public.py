"""Make the public source tree (github.com/jeanole/sicksicksick) from this repository.

    python packaging/make_public.py OUT_DIR [REV]     (REV defaults to HEAD)

Writes the files of REV into OUT_DIR (which must hold no files but an optional .git), without
what belongs to others: the EzCad2 SDK (vendor/ezcad/MarkEzd.dll, Beijing JCZ) and the manuals
in docs/sdk/ (Beijing JCZ, SIC Marking), the real layouts in samples/ezd/ and the pictures and reports in samples/camera/ and docs/field-reports/. Links to the manuals become plain titles; the manuals
circulate under the names docs/sdk-notes.md gives. Stops if anything of theirs is left.

Then, in OUT_DIR: git add -A, commit, push, and publish a release named v<version>: CI there
builds the Windows zip and attaches it to the release (the updater downloads it from there).
"""

import io
import os
import re
import subprocess
import sys
import tarfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

LEFT_OUT = ("vendor/ezcad/MarkEzd.dll", "docs/sdk/", "samples/ezd/", "samples/camera/",
            "docs/field-reports/")  # the company's own layouts, pictures and reports
OUR_PDFS = ("docs/ideas/edge-markers/unterlage-gruen-A4.pdf", "docs/ideas/edge-markers/unterlage-nur-marken-A4.pdf")
GITIGNORE = ("# vendor files (Beijing JCZ, SIC Marking): not ours to publish, keep local copies out of git\n"
             "vendor/ezcad/*.dll\ndocs/sdk/\nsamples/ezd/\nsamples/camera/\ndocs/field-reports/\n")
VENDOR_NOTE = ("**Not included in this repository:** the DLL belongs to Beijing JCZ and is not ours to share. To\n"
               "run `tests/test_vendor_dll.py`, copy the `MarkEzd.dll` from your SIC Laser PC folder here; the\n"
               "test checks it is the file described below (SHA-256) and skips when it is missing.\n\n")
# *Title* and *Title* -> *Title*
LINK = re.compile(r"\[(\*[^\]]+\*)\]\((?:\.\./)?(?:docs/)?sdk/[^)]+\.pdf\)")
# a bare path to a manual, e.g. in a comment: (see docs/sdk-notes.md; not included here)
BARE = re.compile(r"\s*\(`?(?:docs/)?sdk/[^)`]+\.pdf`?\)")


def left_out(path: str) -> bool:
    return any(path == p or (p.endswith("/") and path.startswith(p)) for p in LEFT_OUT)


def rewrite(path: str, text: str) -> str:
    if path == ".gitignore":
        return text if GITIGNORE in text else text.rstrip("\n") + "\n" + GITIGNORE
    if path == "vendor/ezcad/README.md":
        first, rest = text.split("\n\n", 1)
        return first + "\n\n" + VENDOR_NOTE + rest
    if path == "docs/sdk-notes.md":
        text = text.replace("Sources (page numbers are PDF pages):",
                            "Sources (page numbers are PDF pages). The manuals and the DLL are Beijing JCZ's and SIC's\n"
                            "and are not included in this repository; they circulate under the names given.", 1)
    text = LINK.sub(r"\1", text)
    return BARE.sub(" (see docs/sdk-notes.md; not included here)" if path.endswith((".c", ".py")) else "", text)


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    out = os.path.abspath(sys.argv[1])
    rev = sys.argv[2] if len(sys.argv) > 2 else "HEAD"
    os.makedirs(out, exist_ok=True)
    stale = [n for n in os.listdir(out) if n != ".git"]
    if stale:
        sys.exit("%s is not empty (%s ...): empty it but keep .git" % (out, ", ".join(sorted(stale)[:3])))
    tar = tarfile.open(fileobj=io.BytesIO(subprocess.check_output(["git", "archive", rev], cwd=ROOT)))
    written = 0
    for m in tar.getmembers():
        if not m.isfile() or left_out(m.name):
            continue
        data = tar.extractfile(m).read()
        if m.name.endswith((".md", ".py", ".c", ".txt", ".toml", ".js", ".yml", ".cmd", ".sh")) or m.name == ".gitignore":
            data = rewrite(m.name, data.decode("utf-8")).encode("utf-8")
        dest = os.path.join(out, *m.name.split("/"))
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        with open(dest, "wb") as f:
            f.write(data)
        os.chmod(dest, m.mode & 0o777)
        written += 1
    problems = []
    for d, dirs, files in os.walk(out):
        dirs[:] = [x for x in dirs if x != ".git"]
        for name in files:
            p = os.path.join(d, name)
            rel = os.path.relpath(p, out).replace(os.sep, "/")
            if name.lower().endswith((".dll", ".pdf", ".exe", ".ezd")) and rel not in OUR_PDFS:
                problems.append(rel)
            elif name.endswith((".md", ".py", ".c")) and re.search(r"sdk/[\w.-]+\.pdf", open(p, encoding="utf-8").read()):
                problems.append(rel + " (links a manual)")
    if problems:
        sys.exit("not public, fix make_public.py: " + ", ".join(problems))
    print("%d files in %s" % (written, out))


if __name__ == "__main__":
    main()
