import re
import shutil
import sys
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OWN = {"ritual-overlay"}
LICENSE_FILE = re.compile(r"licen[sc]e|copying|notice", re.I)
NOTE = """Lantern is distributed under the MIT License, see Lantern.txt.

The libraries inside keep their own licenses, listed below. Their texts are in this folder.
Pictures and names from the game belong to Grinding Gear Games and are not covered by the MIT License.

Qt and PySide6 are used under the GNU LGPL version 3 (LGPL-3.0.txt, GPL-3.0.txt). They are separate
files in resources/engine/_internal/PySide6 and shiboken6 and can be replaced with your own build of
the same version.
Source code of Qt: https://download.qt.io/official_releases/qt/
Source code of PySide6: https://download.qt.io/official_releases/QtForPython/pyside6/

Electron and Chromium: LICENSE.electron.txt and LICENSES.chromium.html next to Lantern.exe.

"""


def key(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def bundled():
    found, queue = {}, ["ritual-overlay"]
    while queue:
        name = key(queue.pop())
        if name in found:
            continue
        try:
            found[name] = dist = metadata.distribution(name)
        except metadata.PackageNotFoundError:
            continue
        for need in dist.requires or []:
            if "extra ==" not in need:
                queue.append(re.match(r"[\w.-]+", need).group())
    return {name: dist for name, dist in found.items() if name not in OWN}


def license_name(info):
    name = info.get("License-Expression") or info.get("License") or ""
    if not name or len(name) > 80:
        name = ", ".join(c.split(" :: ")[-1] for c in info.get_all("Classifier", []) if c.startswith("License"))
    return name or "see the text"


def main(out):
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    lines = []
    if "pyside6-essentials" not in bundled():
        sys.exit("PySide6 is not among the dependencies, reinstall the project first")
    for name, dist in sorted(bundled().items()):
        lines.append(f"{dist.metadata['Name']} {dist.version}: {license_name(dist.metadata)}")
        texts = [f for f in dist.files or [] if ".dist-info" in str(f) and LICENSE_FILE.search(f.name)]
        if texts:
            body = "\n\n".join(f"{f.name}\n\n{f.locate().read_text('utf-8', 'replace')}" for f in texts)
            (out / f"{name}.txt").write_text(body, "utf-8")
    python = next((p for p in (Path(sys.base_prefix) / "LICENSE.txt",
                               Path(sys.base_prefix) / f"lib/python{sys.version_info[0]}.{sys.version_info[1]}/LICENSE.txt")
                   if p.exists()), None)
    if python:
        shutil.copy(python, out / "python.txt")
    lines.append(f"Python {sys.version.split()[0]}: PSF-2.0")
    lines.append("Vue: MIT")
    lines.append("Forum, Onest, JetBrains Mono: OFL-1.1")
    shutil.copy(ROOT / "launcher/node_modules/vue/LICENSE", out / "vue.txt")
    shutil.copy(ROOT / "LICENSE", out / "Lantern.txt")
    for text in (ROOT / "packaging/licenses").glob("*.txt"):
        shutil.copy(text, out)
    (out / "README.txt").write_text(NOTE + "\n".join(lines) + "\n", "utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
