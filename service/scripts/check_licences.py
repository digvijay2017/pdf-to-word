"""Fails when a package has a licence we did not agree to, and writes THIRD_PARTY_LICENSES.

Run in service/: uv run python -m scripts.check_licences
"""

import json
import re
import shutil
import subprocess
import sys
from fnmatch import fnmatch
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

ALLOWED = {
    "0BSD", "APACHE-2.0", "APACHE 2.0", "APACHE 2.0 LICENSE", "APACHE-2.0 WITH LLVM-EXCEPTION",
    "APACHE SOFTWARE LICENSE", "BLUEOAK-1.0.0", "BSD", "BSD LICENSE", "BSD-2-CLAUSE", "BSD-3-CLAUSE", "BSL-1.0",
    "CC0-1.0", "ISC", "ISC LICENSE", "ISC LICENSE (ISCL)", "MIT", "MIT LICENSE", "MIT-0", "MIT-CMU", "PSF-2.0",
    "PYTHON SOFTWARE FOUNDATION LICENSE", "UNLICENSE", "ZLIB",
}  # fmt: skip

#: Looked at one by one: package and the licence it may have.
EXCEPTIONS = {
    # In the service, unchanged: the MPL asks for the source of changed files only.
    "certifi": "MPL-2.0*",
    "tqdm": "MPL-2.0 AND MIT",
    # Free licences under another name.
    "shellingham": "ISC License; ISC License (ISCL)",
    "accelerate": "Apache; Apache Software License",
    "defusedxml": "PSFL; Python Software Foundation License",
    "mpmath": "BSD; BSD License",
    "olefile": "BSD; BSD License",
    "pypdfium2": "BSD-3-Clause, Apache-2.0, dependency licenses",
    "pywin32": "PSF; Python Software Foundation License",  # only on Windows
    "regex": "Apache-2.0 AND CNRI-Python",
    # BSD; the ready-made package brings the GCC runtime, whose exception allows every use.
    "scipy": "BSD License; Copyright (c) 2001-2002 Enthought, Inc. 2003, SciPy Developers.",
    # Only for building and testing.
    "reportlab": "BSD License; BSD license (see license.txt for details)*",  # makes the samples
    "pathspec": "Mozilla Public License 2.0 (MPL 2.0)",  # part of mypy, a check
    "axe-core": "MPL-2.0",  # tests
    "@axe-core/playwright": "MPL-2.0",  # tests
    "lightningcss*": "MPL-2.0",  # builds the CSS
    "caniuse-lite": "CC-BY-4.0",  # a list of browsers, read while building
    "@img/sharp-*": "*LGPL-3.0-or-later*",  # optional part of Next.js; the exported website does not use it
}

Package = tuple[str, str]


def problems(packages: list[Package], exceptions: dict[str, str]) -> list[str]:
    def agreed(name: str, licence: str) -> bool:
        if any(fnmatch(name, package) and fnmatch(licence, allowed) for package, allowed in exceptions.items()):
            return True
        parts = re.split(r";|\bAND\b", licence.replace("(MIT OR", "MIT OR"))
        return all(any(one.strip(" ()").upper() in ALLOWED for one in re.split(r"\bOR\b", part)) for part in parts)

    return [f"{name}: {licence}" for name, licence in packages if not agreed(name, licence)]


def _run(command: list[str], folder: Path) -> str:
    program = shutil.which(command[0])
    if not program:
        sys.exit(f"{command[0]} is not installed")
    return subprocess.run(  # noqa: S603 - fixed commands
        [program, *command[1:]], cwd=folder, check=True, capture_output=True, encoding="utf-8"
    ).stdout


def python_packages() -> list[Package]:
    found = json.loads(_run(["pip-licenses", "--format=json", "--from=mixed"], ROOT / "service"))
    return sorted((each["Name"], each["License"].splitlines()[0]) for each in found if each["Name"] != "editable-pdf")


def web_packages() -> list[Package]:
    found = json.loads(_run(["pnpm", "licenses", "list", "--json"], ROOT / "web"))
    return sorted({(each["name"], licence) for licence, packages in found.items() for each in packages})


def main() -> None:
    python, web = python_packages(), web_packages()
    lines = ["Packages used to build, test and run Editable, and their licences.", ""]
    for title, packages in (("Python", python), ("Website", web)):
        # Parts for one kind of computer differ from machine to machine.
        shown = [each for each in packages if not re.search(r"(win32|linux|darwin)-", each[0])]
        lines += [title, *(f"  {name}: {licence}" for name, licence in shown), ""]
    (ROOT / "THIRD_PARTY_LICENSES").write_text("\n".join(lines), encoding="utf-8", newline="\n")
    wrong = problems(python + web, EXCEPTIONS)
    if wrong:
        sys.exit("Not agreed to:\n" + "\n".join(wrong))
    print(f"{len(python) + len(web)} packages, all agreed to")


if __name__ == "__main__":
    main()
