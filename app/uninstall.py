from __future__ import annotations

import os
import shutil
import subprocess
import sys
import winreg
from pathlib import Path

NAME = "Words in Context"
KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\WordsInContext"


def special(name: str) -> Path:
    out = subprocess.run(["powershell", "-NoProfile", "-Command", f"[Console]::OutputEncoding=[Text.Encoding]::UTF8;[Environment]::GetFolderPath('{name}')"],
                         capture_output=True, encoding="utf-8", creationflags=subprocess.CREATE_NO_WINDOW, check=True)
    return Path(out.stdout.strip())


def remove(progress: bool) -> None:
    home = Path(sys.executable).parent
    for folder in ("Desktop", "Programs"):
        (special(folder) / f"{NAME}.lnk").unlink(missing_ok=True)
    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, KEY)
    except FileNotFoundError:
        pass
    data = Path(os.environ["LOCALAPPDATA"]) / "WordsInContext"
    shutil.rmtree(data / "pack", ignore_errors=True)
    if progress:
        shutil.rmtree(data, ignore_errors=True)
    if getattr(sys, "frozen", False) and home.name == "WordsInContext" and (home / "installed.txt").exists():
        script = (f"Wait-Process -Id {os.getpid()} -Timeout 60 -ErrorAction SilentlyContinue; "
                  "foreach ($i in 1..60) { Remove-Item -LiteralPath $env:WIC_HOME -Recurse -Force -ErrorAction SilentlyContinue; "
                  "if (-not (Test-Path -LiteralPath $env:WIC_HOME)) { break }; Start-Sleep 1 }")
        subprocess.Popen(["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", script], cwd=os.environ["TEMP"],
                         env=os.environ | {"WIC_HOME": str(home)}, creationflags=subprocess.CREATE_NO_WINDOW)


def ask() -> None:
    if "/quiet" in sys.argv:
        remove(progress=False)
        return
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QCheckBox, QMessageBox
    box = QMessageBox(QMessageBox.Icon.Question, NAME, "Uninstall Words in Context?")
    box.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
    box.setInformativeText("Your study progress stays on this computer unless you tick the box.")
    delete = QCheckBox("Also delete my progress for good")
    box.setCheckBox(delete)
    yes = box.addButton("Uninstall", QMessageBox.ButtonRole.AcceptRole)
    box.addButton("Cancel", QMessageBox.ButtonRole.RejectRole)
    box.exec()
    if box.clickedButton() is yes:
        remove(delete.isChecked())
