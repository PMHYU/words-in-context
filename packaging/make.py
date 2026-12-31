import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NAME = "Words in Context"
ICON = ROOT / "app" / "art" / "icon.ico"
SKIP = ["pandas", "scipy", "sklearn", "nltk", "wordfreq", "matplotlib", "PIL", "model", "tkinter", "torch", "pytest", "openpyxl",
        "PySide6.QtNetwork", "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtPdf", "PySide6.QtWebEngineCore"]


def pyinstaller(*args) -> None:
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--log-level", "WARN", "--windowed", "--icon", str(ICON),
                    "--distpath", str(ROOT / "dist"), "--workpath", str(ROOT / "build"), "--specpath", str(ROOT / "build"),
                    *map(str, args)], check=True, cwd=ROOT)


def main() -> None:
    content = [x for n in ("words.json", "questions.json", "about.json") for x in ("--add-data", f"{ROOT / 'content' / n};content")]
    pyinstaller("--onedir", "--name", NAME, "--paths", ROOT, *content, "--add-data", f"{ROOT / 'app' / 'art'};app/art",
                *[x for s in SKIP for x in ("--exclude-module", s)], ROOT / "app" / "main.py")
    folder, payload = ROOT / "dist" / NAME, ROOT / "build" / "app.zip"
    with zipfile.ZipFile(payload, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(folder.rglob("*")):
            if f.is_file():
                z.write(f, f.relative_to(folder))
    pyinstaller("--onefile", "--name", f"{NAME} Setup", "--add-data", f"{payload};.", ROOT / "packaging" / "setup.py")
    out = ROOT / "dist" / f"{NAME} Setup.exe"
    print(out, f"{out.stat().st_size / 1e6:.0f} MB")


if __name__ == "__main__":
    main()
