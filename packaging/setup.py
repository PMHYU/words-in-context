import os
import shutil
import subprocess
import sys
import tkinter as tk
import winreg
import zipfile
from pathlib import Path
from tkinter import messagebox

NAME = "Words in Context"
KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\WordsInContext"
HOME = Path(os.environ["LOCALAPPDATA"]) / "Programs" / "WordsInContext"
PAYLOAD = Path(getattr(sys, "_MEIPASS", Path(__file__).parent)) / "app.zip"

LINKS = """
$shell = New-Object -ComObject WScript.Shell
foreach ($place in 'Desktop', 'Programs') {
  $link = $shell.CreateShortcut((Join-Path ([Environment]::GetFolderPath($place)) ($env:WIC_NAME + '.lnk')))
  $link.TargetPath = $env:WIC_EXE
  $link.WorkingDirectory = Split-Path $env:WIC_EXE
  $link.Save()
}
"""


class Busy(Exception):
    pass


def install() -> Path:
    fresh, old = HOME.with_name("WordsInContext-new"), HOME.with_name("WordsInContext-old")
    for folder in (fresh, old):
        shutil.rmtree(folder, ignore_errors=True)
    fresh.mkdir(parents=True)
    with zipfile.ZipFile(PAYLOAD) as z:
        z.extractall(fresh)
    (fresh / "installed.txt").write_text("Installed by Words in Context Setup.\n")
    if HOME.exists():
        try:
            HOME.rename(old)
        except OSError as error:
            shutil.rmtree(fresh, ignore_errors=True)
            raise Busy from error
    fresh.rename(HOME)
    shutil.rmtree(old, ignore_errors=True)
    exe = HOME / f"{NAME}.exe"
    subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", LINKS], check=True,
                   env=os.environ | {"WIC_NAME": NAME, "WIC_EXE": str(exe)}, creationflags=subprocess.CREATE_NO_WINDOW)
    size = sum(f.stat().st_size for f in HOME.rglob("*") if f.is_file()) // 1024
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, KEY) as key:
        for name, value in {"DisplayName": NAME, "DisplayIcon": str(exe), "InstallLocation": str(HOME),
                            "UninstallString": f'"{exe}" --uninstall', "Publisher": "Free, noncommercial"}.items():
            winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)
        for name, value in {"NoModify": 1, "NoRepair": 1, "EstimatedSize": size}.items():
            winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, value)
    return exe


def main() -> None:
    if "/quiet" in sys.argv:
        try:
            install()
        except Busy:
            sys.exit(2)
        return
    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    text = "Update Words in Context? Your progress is kept." if HOME.exists() else \
        "Install Words in Context?\n\nIt goes in your own user folder, with a desktop icon. It works without internet."
    if not messagebox.askokcancel(NAME, text):
        return
    wait = tk.Toplevel(root)
    wait.title(NAME)
    wait.attributes("-topmost", True)
    wait.resizable(False, False)
    tk.Label(wait, text="Installing. This takes a few seconds.", padx=40, pady=28).pack()
    wait.geometry(f"+{wait.winfo_screenwidth() // 2 - 150}+{wait.winfo_screenheight() // 2 - 60}")
    while True:
        try:
            wait.deiconify()
            wait.update()
            try:
                exe = install()
            finally:
                wait.withdraw()
            break
        except Busy:
            if not messagebox.askretrycancel(NAME, "Words in Context is open. Close it, then try again."):
                return
        except Exception as error:
            messagebox.showerror(NAME, f"The installation didn't finish. Nothing you had was changed.\n\n{error}")
            return
    if messagebox.askyesno(NAME, "Installed. Open Words in Context now?"):
        subprocess.Popen([str(exe)], cwd=exe.parent)


if __name__ == "__main__":
    main()
