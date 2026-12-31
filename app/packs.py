from __future__ import annotations

import json
import os
import shutil
import sys
import zipfile
from pathlib import Path

from app.engine import load_content

FILES = ("words.json", "questions.json", "about.json")
SUFFIX = ".wordpack"
LIMIT = 20_000_000


class BadPack(ValueError):
    pass


def built_in() -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent)) / "content"
    return base if (base / "words.json").exists() else base / "demo"


def imported() -> Path:
    return Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "WordsInContext" / "pack"


def about(folder: Path) -> dict:
    return json.loads((folder / "about.json").read_text(encoding="utf-8"))


def rank(info: dict) -> tuple:
    return (0 if info.get("demo") else 1 if info.get("starter") else 2, info.get("saved", info.get("made", "")))


def current() -> Path:
    mine, theirs = built_in(), imported()
    try:
        if rank(about(theirs)) > rank(about(mine)):
            check(theirs)
            return theirs
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return mine


def check(folder: Path) -> dict:
    try:
        info = about(folder)
        words, questions = load_content(folder)
        assert isinstance(info, dict) and len(words) >= 4
        for w in words.values():
            assert isinstance(w.word, str) and isinstance(w.definition, str) and w.pos
            assert 0 <= w.chance <= 1 and 0 <= w.key_chance <= 1 and -9 < w.difficulty < 9
        for q in questions:
            assert len(q.choices) == len(q.words) == 4 and 0 <= q.answer < 4
            assert q.passage.count("______") == 1 and q.clue in q.passage
            assert set(q.why_wrong) == {c for i, c in enumerate(q.choices) if i != q.answer}
    except (OSError, ValueError, KeyError, TypeError, AttributeError, AssertionError) as error:
        raise BadPack("This file is damaged or isn't a word pack. Ask for a new copy.") from error
    return info


def save(folder: Path, target: Path) -> Path:
    target = target if target.suffix == SUFFIX else target.with_name(target.name + SUFFIX)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        for name in FILES:
            z.write(folder / name, name)
    return target


def load(source: Path) -> dict:
    home = imported()
    fresh, old = home.with_name("pack-new"), home.with_name("pack-old")
    for folder in (fresh, old):
        shutil.rmtree(folder, ignore_errors=True)
    fresh.mkdir(parents=True)
    try:
        with zipfile.ZipFile(source) as z:
            for name in FILES:
                if z.getinfo(name).file_size > LIMIT:
                    raise BadPack("This file is too large to be a word pack.")
                (fresh / name).write_bytes(z.read(name))
        info = check(fresh)
        if rank(info) <= rank(about(current())):
            raise BadPack("You already have this word pack or a newer one.")
        if home.exists():
            home.rename(old)
        fresh.rename(home)
        return info
    except (zipfile.BadZipFile, KeyError, OSError) as error:
        raise BadPack("This file is damaged or isn't a word pack. Ask for a new copy.") from error
    finally:
        shutil.rmtree(fresh, ignore_errors=True)
        shutil.rmtree(old, ignore_errors=True)
