from __future__ import annotations

import html
import sys
import time
from datetime import date
from pathlib import Path

from PySide6.QtCore import QAbstractTableModel, QProcess, QRectF, QSortFilterProxyModel, Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QPainter, QPen
from PySide6.QtWidgets import (QApplication, QButtonGroup, QCheckBox, QComboBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout,
                               QHeaderView, QLabel, QLineEdit, QMainWindow, QProgressBar, QPushButton, QScrollArea,
                               QSpinBox, QStackedWidget, QTableView, QVBoxLayout, QWidget)

from app import packs, theme
from app.engine import Engine, MeaningCheck, Question, load_content
from app.store import Store, default_path

NAME = "Words in Context"
STEM = "Which choice completes the text with the most logical and precise word or phrase?"
SAT_DATES = ["2026-08-22", "2026-09-12", "2026-10-03", "2026-11-07", "2026-12-05", "2027-03-06", "2027-05-01"]


SOURCE = Path(__file__).resolve().parent.parent
CREDITS = """Word facts come from free research data: wordfreq (CC BY-SA 4.0), SUBTLEX-US and word prevalence norms
(CC BY-NC-SA 4.0), age-of-acquisition norms (CC BY 4.0), word counts from OpenStax textbooks (CC BY-NC-SA 4.0), WordNet
(Princeton University) and GloVe vectors (public domain). Reviews are timed with FSRS (MIT). The app itself is free and
noncommercial. SAT is a trademark of College Board, which isn't involved in this app and doesn't endorse it."""


def long_date(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d:%B} {d.day}, {d.year}"


def label(text: str = "", name: str = "", wrap: bool = True) -> QLabel:
    out = QLabel(text)
    out.setObjectName(name)
    out.setWordWrap(wrap)
    return out


def button(text: str, name: str, action=None) -> QPushButton:
    out = QPushButton(text)
    out.setObjectName(name)
    out.setCursor(Qt.CursorShape.PointingHandCursor)
    if action:
        out.clicked.connect(lambda: action())
    return out


class Page(QScrollArea):

    def __init__(self, title: str = "", width: int = 780):
        super().__init__()
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        outer = QWidget(objectName="page")
        row = QHBoxLayout(outer)
        row.setContentsMargins(48, 40, 48, 40)
        column = QWidget()
        column.setMaximumWidth(width)
        self.body = QVBoxLayout(column)
        self.body.setContentsMargins(0, 0, 0, 0)
        self.body.setSpacing(14)
        row.addWidget(column, 1)
        row.addStretch(0)
        if title:
            self.body.addWidget(label(title, "title"))
        self.setWidget(outer)

    def refresh(self) -> None:
        pass


class Today(Page):
    def __init__(self, app: "Window"):
        super().__init__()
        self.app = app
        self.title = label("", "title")
        self.detail = label("", "quiet")
        self.start = button("Start today's session", "primary", app.start_session)
        self.weak_title = label("Words to win back", "heading")
        self.weak = label("")
        self.body.addWidget(self.title)
        self.body.addWidget(self.detail)
        self.body.addSpacing(10)
        self.body.addWidget(self.start, 0, Qt.AlignmentFlag.AlignLeft)
        self.body.addSpacing(26)
        self.body.addWidget(self.weak_title)
        self.body.addWidget(self.weak)
        self.body.addSpacing(26)

        form = QGridLayout()
        form.setHorizontalSpacing(18)
        form.setVerticalSpacing(12)
        self.dates = QComboBox()
        for iso in SAT_DATES:
            past = date.fromisoformat(iso) < date.today()
            self.dates.addItem(long_date(iso) + (" (past)" if past else ""), iso)
        self.dates.activated.connect(self.change_date)
        self.minutes = QSpinBox(minimum=5, maximum=90, singleStep=5, suffix=" minutes")
        self.minutes.setValue(app.engine.store.get("minutes", 20))
        self.minutes.valueChanged.connect(lambda n: (app.engine.store.set("minutes", n), self.refresh()))
        for i, (text, widget) in enumerate((("Your SAT", self.dates), ("Session length", self.minutes))):
            name = label(text, "quiet")
            name.setBuddy(widget)
            form.addWidget(name, i, 0)
            form.addWidget(widget, i, 1)
        form.setColumnStretch(2, 1)
        self.body.addLayout(form)
        self.body.addStretch(1)

    def change_date(self) -> None:
        self.app.engine.store.set("test_date", self.dates.currentData())
        self.refresh()

    def refresh(self) -> None:
        engine = self.app.engine
        saved = engine.test_day().date().isoformat()
        self.dates.setCurrentIndex(max(self.dates.findData(saved), 0))
        days, minutes = engine.days_left(), self.minutes.value()
        self.title.setText(f"{days} days until your SAT" if days > 1 else "Your SAT is tomorrow" if days == 1
                           else "Your SAT is today" if days == 0 else f"The {long_date(saved)} SAT has passed")
        done = sum(a["kind"] == "placement" for a in engine.history)
        if not engine.placed():
            self.detail.setText(f"First, {engine.placement_length - done} quick questions find your level. "
                                "Skip the guesswork: tick “I'm not sure” whenever you aren't.")
            self.start.setText("Find my level" if not done else "Continue finding my level")
        else:
            streak = engine.streak()
            run = f" You've practiced {streak} days in a row." if streak > 1 else ""
            self.detail.setText(f"{minutes} minutes on the likely words you're most at risk of missing.{run}")
            self.start.setText("Start today's session")
        weak = engine.weak_spots()
        self.weak_title.setVisible(bool(weak))
        self.weak.setVisible(bool(weak))
        self.weak.setText("<br>".join(f"<b>{html.escape(w)}</b>&nbsp;&nbsp;{html.escape(engine.words[w].definition)}"
                                      for w in weak))


class Quiz(Page):
    def __init__(self, app: "Window"):
        super().__init__(width=820)
        self.app, self.item, self.session, self.done = app, None, [], False
        top = QHBoxLayout()
        self.bar = QProgressBar(textVisible=False)
        self.leave = button("End session", "plain", self.finish)
        top.addWidget(self.bar, 1)
        top.addSpacing(18)
        top.addWidget(self.leave)
        self.passage, self.stem = label("", "passage"), label("", "stem")
        self.passage.setTextFormat(Qt.TextFormat.RichText)
        self.body.addLayout(top)
        self.body.addSpacing(16)
        self.body.addWidget(self.passage)
        self.body.addSpacing(6)
        self.body.addWidget(self.stem)
        self.group = QButtonGroup(self, exclusive=True)
        self.choices = []
        for i in range(4):
            b = button("", "choice")
            b.setCheckable(True)
            b.setShortcut("ABCD"[i])
            self.group.addButton(b, i)
            self.choices.append(b)
            self.body.addWidget(b)
        self.group.idClicked.connect(lambda _: self.pick())
        self.unsure = QCheckBox("I'm not sure")
        self.go = button("Check answer", "primary", self.advance)
        self.go.setShortcut("Return")
        bottom = QHBoxLayout()
        bottom.addWidget(self.go)
        bottom.addSpacing(14)
        bottom.addWidget(self.unsure)
        bottom.addStretch(1)
        self.body.addSpacing(4)
        self.body.addLayout(bottom)
        self.verdict = label("")
        self.why = label("")
        self.why.setTextFormat(Qt.TextFormat.RichText)
        self.body.addSpacing(8)
        self.body.addWidget(self.verdict)
        self.body.addWidget(self.why)
        self.body.addStretch(1)

    def begin(self) -> None:
        self.session, self.began = [], time.monotonic()
        self.limit = 60 * self.app.engine.store.get("minutes", 20)
        self.placing = not self.app.engine.placed()
        self.load()

    def share_done(self) -> float:
        if self.placing:
            return sum(a["kind"] == "placement" for a in self.app.engine.history) / self.app.engine.placement_length
        return min((time.monotonic() - self.began) / self.limit, 1.0)

    def load(self) -> None:
        self.item, self.done, self.shown = self.app.engine.next(), False, time.monotonic()
        self.bar.setValue(round(100 * self.share_done()))
        self.group.setExclusive(False)
        for i, (b, text) in enumerate(zip(self.choices, self.item.choices)):
            b.setChecked(False)
            b.setEnabled(True)
            b.setVisible(True)
            b.setProperty("mark", "")
            b.setText(f"{'ABCD'[i]}   {text}")
            b.setShortcut("ABCD"[i])
            b.style().polish(b)
        self.group.setExclusive(True)
        self.unsure.setChecked(False)
        self.unsure.setVisible(True)
        self.verdict.clear()
        self.why.clear()
        self.go.setText("Check answer")
        self.go.setEnabled(False)
        self.stem.setText(STEM if isinstance(self.item, Question) else "Which choice is closest to its meaning?")
        self.draw()
        self.verticalScrollBar().setValue(0)

    def draw(self) -> None:
        item, chosen = self.item, self.group.checkedId()
        if isinstance(item, MeaningCheck):
            self.passage.setText(f"<span style='font-size:30px'>{html.escape(item.word)}</span>")
            return
        text = html.escape(item.passage, quote=False)
        if self.done:
            clue = html.escape(item.clue, quote=False)
            text = text.replace(clue, f"<span style='background-color:{theme.MARKER}'>{clue}</span>", 1)
            fill = f"<span style='color:{theme.RIGHT}; font-weight:600'><u>{html.escape(item.choices[item.answer])}</u></span>"
        elif chosen >= 0:
            fill = f"<span style='color:{theme.COBALT}'><u>{html.escape(item.choices[chosen])}</u></span>"
        else:
            fill = f"<span style='color:{theme.COBALT}'>______</span>"
        self.passage.setText(f"<div style='line-height:150%'>{text.replace('______', fill)}</div>")

    def pick(self) -> None:
        if not self.done:
            self.go.setEnabled(True)
            self.draw()

    def advance(self) -> None:
        if self.done:
            over = self.app.engine.placed() if self.placing else self.share_done() >= 1
            self.finish() if over else self.load()
        elif self.group.checkedId() >= 0:
            self.check()

    def check(self) -> None:
        item, chosen, engine = self.item, self.group.checkedId(), self.app.engine
        correct = engine.answer(item, chosen, unsure=self.unsure.isChecked(), seconds=time.monotonic() - self.shown)
        self.session.append((item.word, correct))
        self.done = True
        for i, b in enumerate(self.choices):
            b.setProperty("mark", "right" if i == item.answer else "wrong" if i == chosen else "")
            b.setEnabled(False)
            b.setVisible(i in (item.answer, chosen))
            b.style().polish(b)
        self.unsure.setVisible(False)
        self.verdict.setObjectName("right" if correct else "wrong")
        self.verdict.style().polish(self.verdict)
        self.verdict.setText("Correct" if correct else "Not this one")
        self.why.setText(self.explain(chosen, correct))
        self.go.setText("Next question")
        self.go.setEnabled(True)
        self.go.setFocus()
        self.bar.setValue(round(100 * self.share_done()))
        self.draw()
        QTimer.singleShot(30, lambda: self.ensureWidgetVisible(self.why))

    def explain(self, chosen: int, correct: bool) -> str:
        item, engine, e = self.item, self.app.engine, html.escape
        right = item.words[item.answer]
        if isinstance(item, MeaningCheck):
            parts = [f"<b>{e(right)}</b> means {e(engine.words[right].definition)}."]
            if not correct:
                parts.append(f"The meaning you chose belongs to <b>{e(item.words[chosen])}</b>.")
            return "<br><br>".join(parts)
        mark = f"<span style='background-color:{theme.MARKER}'>“{e(item.clue)}”</span>"
        parts = []
        if not correct:
            parts.append(f"<b>Why {e(item.choices[chosen])} fails:</b> {e(item.why_wrong[item.choices[chosen]])}")
        parts.append(f"<b>Why {e(item.choices[item.answer])} works:</b> {e(item.why_right)}")
        parts.append(f"<b>The clue:</b> {mark}")
        rest = [c for i, c in enumerate(item.choices) if i not in (item.answer, chosen)]
        parts.append("<br>".join(f"<b>{e(c)}:</b> {e(item.why_wrong[c])}" for c in rest))
        return "<br><br>".join(parts)

    def finish(self) -> None:
        self.app.end_session(self.session)


class Summary(Page):
    def __init__(self, app: "Window"):
        super().__init__()
        self.app = app
        self.title, self.text = label("", "title"), label("")
        self.body.addWidget(self.title)
        self.body.addWidget(self.text)
        self.body.addSpacing(10)
        row = QHBoxLayout()
        row.addWidget(button("Keep going", "primary", app.start_session))
        row.addWidget(button("Done for today", "plain", lambda: app.open(0)))
        row.addStretch(1)
        self.body.addLayout(row)
        self.body.addStretch(1)

    def fill(self, session: list[tuple[str, bool]]) -> None:
        right, missed = sum(c for _, c in session), list(dict.fromkeys(w for w, c in session if not c))
        self.title.setText(f"{right} of {len(session)} correct")
        words = self.app.engine.words
        self.text.setText("These will come back soon, in new sentences where possible:<br><br>" + "<br>".join(
            f"<b>{html.escape(w)}</b>&nbsp;&nbsp;{html.escape(words[w].definition)}" for w in missed)
            if missed else "Nothing missed. The next session brings harder or newer words.")


class Progress(Page):
    def __init__(self, app: "Window"):
        super().__init__("Progress")
        self.app = app
        self.figure, self.range = label("", "figure"), label("", "quiet")
        self.body.addWidget(self.figure)
        self.body.addWidget(self.range)
        self.body.addSpacing(18)
        self.body.addWidget(label("Your words", "heading"))
        grid = QGridLayout()
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(12)
        self.rows = {}
        for i, (key, text) in enumerate((("mastered", "Mastered"), ("learning", "Learning"), ("new", "Not studied yet"))):
            bar, count = QProgressBar(textVisible=False), label("", wrap=False)
            grid.addWidget(label(text, wrap=False), i, 0)
            grid.addWidget(bar, i, 1)
            grid.addWidget(count, i, 2)
            self.rows[key] = bar, count
        grid.setColumnStretch(1, 1)
        self.body.addLayout(grid)
        self.note = label("", "quiet")
        self.body.addSpacing(10)
        self.body.addWidget(self.note)
        self.body.addStretch(1)

    def refresh(self) -> None:
        engine = self.app.engine
        if engine.placed():
            mid, low, high = engine.readiness()
            self.figure.setText(f"{mid:.0%}")
            self.range.setText(f"of hard vocabulary questions you'd likely get right on test day (probably between {low:.0%} "
                               f"and {high:.0%}). This is an estimate from your answers here. It isn't an SAT score.")
        else:
            self.figure.setText("Not measured yet")
            self.range.setText("Answer the first questions on the Today page to see how ready you are.")
        counts = {k: 0 for k in self.rows}
        for w in engine.words:
            counts[engine.status(w)] += 1
        for key, (bar, count) in self.rows.items():
            bar.setMaximum(len(engine.words))
            bar.setValue(counts[key])
            count.setText(str(counts[key]))
        total = len(engine.history)
        right = sum(a["correct"] for a in engine.history)
        self.note.setText(f"{total} questions answered, {right / total:.0%} correct. A word counts as mastered once your "
                          "memory of it should last two weeks or more." if total else "")


class WordTable(QAbstractTableModel):
    HEADS = ("Rank", "Word", "Meaning", "Chance in one hard module", "You")

    def __init__(self, engine: Engine):
        super().__init__()
        self.engine = engine
        self.words = sorted(engine.words.values(), key=lambda w: -w.chance)

    def rowCount(self, parent=None):
        return len(self.words)

    def columnCount(self, parent=None):
        return len(self.HEADS)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if role == Qt.ItemDataRole.DisplayRole and orientation == Qt.Orientation.Horizontal:
            return self.HEADS[section]

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        w, column = self.words[index.row()], index.column()
        if role == Qt.ItemDataRole.DisplayRole:
            return (index.row() + 1, w.word, w.definition, f"{w.chance:.1%}",
                    {"new": "New", "learning": "Learning", "mastered": "Mastered"}[self.engine.status(w.word)])[column]
        if role == Qt.ItemDataRole.UserRole:
            return (index.row(), w.word, w.definition, w.chance, self.engine.status(w.word))[column]
        if role == Qt.ItemDataRole.ToolTipRole:
            return "Why it ranks here:\n" + "\n".join(w.reasons)


class Predictions(Page):
    def __init__(self, app: "Window"):
        super().__init__(width=1000)
        self.app = app
        self.heading = label("Predicted words", "title")
        self.body.addWidget(self.heading)
        self.note = label("", "quiet")
        self.search = QLineEdit(placeholderText="Find a word", clearButtonEnabled=True)
        self.table = QTableView(sortingEnabled=True, alternatingRowColors=False, showGrid=False)
        self.table.verticalHeader().hide()
        self.table.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.table.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        self.table.setMinimumHeight(430)
        self.body.addWidget(self.note)
        self.body.addWidget(self.search)
        self.body.addWidget(self.table, 1)
        self.proxy = QSortFilterProxyModel(self)
        self.proxy.setSortRole(Qt.ItemDataRole.UserRole)
        self.proxy.setFilterKeyColumn(1)
        self.proxy.setFilterCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.search.textChanged.connect(self.proxy.setFilterFixedString)
        self.table.setModel(self.proxy)

    def refresh(self) -> None:
        self.model = WordTable(self.app.engine)
        self.proxy.setSourceModel(self.model)
        self.table.sortByColumn(0, Qt.SortOrder.AscendingOrder)
        head = self.table.horizontalHeader()
        for i in range(5):
            head.setSectionResizeMode(i, QHeaderView.ResizeMode.Stretch if i == 2 else QHeaderView.ResizeMode.ResizeToContents)
        iso = self.app.engine.test_day().date().isoformat()
        made = self.app.about.get("made", "")
        starter = bool(self.app.about.get("starter"))
        self.heading.setText("Starter words" if starter else "Predicted words")
        self.table.setColumnHidden(3, starter)
        if starter:
            self.note.setText("This is a temporary order, not the prediction. It follows what College Board says in public: "
                              "words found across college textbooks, not too common and not too rare. It hasn't been "
                              "tested against real questions.")
            return
        past = date.fromisoformat(iso) < date.fromisoformat(made) if made else False
        self.note.setText(f"Forecast for {long_date(iso)}" + (f", made {long_date(made)}. " if made else ". ") + (
            "It was made after that test, and College Board doesn't publish the test, so it can't be checked."
            if past else "No one can name the exact words. These are the likeliest ones, best first.") +
            " The order is the same for every date, because nothing public shows word choice changing by month.")


RIVALS = {"list: all pooled": "All lists pooled", "frequency: most common": "Most common words",
          "frequency: tuned": "Best frequency range", "College Board bands": "College Board's published range",
          "saw the answers: PrepScholar 2025": "PrepScholar 2025 (saw the answers)"}


def rival(row: dict) -> str:
    return f"{RIVALS.get(row['over'], row['over'].removeprefix('list: '))}, top {row['cut']}"


class LeadChart(QWidget):
    ROW, LEFT, RIGHT_PAD = 44, 370, 150

    def __init__(self):
        super().__init__()
        self.rows: list[dict] = []
        self.setMouseTracking(True)

    def show_rows(self, rows: list[dict]) -> None:
        self.rows = rows
        self.setMinimumHeight(self.ROW * len(rows) + 34)
        self.update()

    def x(self, value: float) -> float:
        low = min([0.0, *(r["low"] for r in self.rows)]) - 0.02
        high = max([0.05, *(r["high"] for r in self.rows)]) + 0.02
        return self.LEFT + (value - low) / (high - low) * (self.width() - self.LEFT - self.RIGHT_PAD)

    def paintEvent(self, _event) -> None:
        if not self.rows:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        zero, bottom = self.x(0), self.ROW * len(self.rows)
        p.setPen(QPen(QColor(theme.SLATE), 1))
        p.drawLine(int(zero), 0, int(zero), bottom)
        p.drawText(QRectF(zero - 80, bottom + 6, 160, 22), Qt.AlignmentFlag.AlignCenter, "No difference")
        for i, r in enumerate(self.rows):
            y = i * self.ROW + self.ROW / 2
            p.setPen(QColor(theme.INK))
            p.drawText(QRectF(0, y - 14, self.LEFT - 16, 28), Qt.AlignmentFlag.AlignVCenter, rival(r))
            p.setPen(QPen(QColor(theme.COBALT), 2))
            p.drawLine(int(self.x(r["low"])), int(y), int(self.x(r["high"])), int(y))
            p.setBrush(QColor(theme.COBALT))
            p.setPen(QPen(QColor(theme.PAPER), 2))
            p.drawEllipse(QRectF(self.x(r["mean"]) - 6, y - 6, 12, 12))
            p.setPen(QColor(theme.INK))
            p.drawText(QRectF(self.width() - self.RIGHT_PAD + 12, y - 14, self.RIGHT_PAD - 12, 28),
                       Qt.AlignmentFlag.AlignVCenter, f"{100 * r['mean']:+.1f} points")

    def mouseMoveEvent(self, event) -> None:
        i = int(event.position().y() // self.ROW)
        if 0 <= i < len(self.rows):
            r = self.rows[i]
            self.setToolTip(f"Top {r['cut']} words, {r['n_questions']} questions\n"
                            f"Lead {100 * r['mean']:+.1f} points, 95% interval {100 * r['low']:+.1f} to {100 * r['high']:+.1f}")


class Proof(Page):
    TESTS = {"locked": "Locked exam: SAT practice tests 9, 10 and 11", "development": "Repeated checks on the other official questions"}

    def __init__(self, app: "Window"):
        super().__init__("Does it beat other word lists?", width=900)
        self.app = app
        self.verdict, self.filters = label(""), QWidget()
        self.which, self.level = QComboBox(), QComboBox()
        self.level.addItems(["medium and hard", "hard only", "every difficulty", "practice test 11"])
        row = QHBoxLayout(self.filters)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.which)
        row.addWidget(self.level)
        row.addStretch(1)
        self.caption, self.chart, self.table = label("", "quiet"), LeadChart(), label("")
        self.table.setTextFormat(Qt.TextFormat.RichText)
        for w in (self.verdict, self.filters, self.caption, self.chart, self.table):
            self.body.addWidget(w)
        self.body.addStretch(1)
        self.which.currentIndexChanged.connect(self.draw)
        self.level.currentIndexChanged.connect(self.draw)

    def refresh(self) -> None:
        proof = self.app.about.get("proof") or {}
        updates = {f"update {i}": u for i, u in enumerate(proof.get("updates", []))}
        self.results = {k: v for k, v in proof.items() if k != "updates"} | updates
        self.which.blockSignals(True)
        self.which.clear()
        for key, text in self.TESTS.items():
            self.which.addItem(text, key)
        for key, u in updates.items():
            self.which.addItem(f"New official questions added {long_date(u['date'])}", key)
        self.which.blockSignals(False)
        for w in (self.filters, self.caption, self.chart, self.table):
            w.setVisible(bool(self.results))
        self.verdict.setText(self.app.about.get("verdict") or
                             "No results yet. The model hasn't been trained on official questions, so nothing here is proven.")
        if self.results:
            self.draw()

    def draw(self) -> None:
        result, level = self.results.get(self.which.currentData()), self.level.currentText()
        if not result:
            return
        rows = [r for r in result["leads"] if r["questions"] == level and r["role"] == "choice" and r["cut"] not in (300, 1000)]
        rows.sort(key=lambda r: r["mean"])
        self.chart.show_rows(rows)
        self.table.setVisible(bool(rows))
        self.chart.setVisible(bool(rows))
        if not rows:
            self.caption.setText("Only the locked exam is reported this way.")
            return
        n = rows[0]["n_questions"]
        self.caption.setText(f"{n} questions the model had not seen. Each line shows how many more answer-choice words, out of "
                             "100, our list catches than a rival list of the same length. If the line touches “No difference”, "
                             "the lead isn't certain. PrepScholar made its 2025 list from the official practice tests, "
                             "answers included, so it isn't a fair rival except on practice test 11, which came out later.")
        scores = {(s["method"], s["cut"]): s for s in result["scores"] if s["questions"] == level and s["role"] == "choice"}
        ours = f"model: {result['model']}"
        body = "".join(
            f"<tr><td>{html.escape(rival(r))}</td>"
            f"<td align='right'>{scores[ours, r['cut']]['mean']:.1%}</td><td align='right'>{scores[r['over'], r['cut']]['mean']:.1%}</td>"
            f"<td align='right'>{100 * r['low']:+.1f} to {100 * r['high']:+.1f}</td></tr>" for r in rows)
        self.table.setText("<table cellpadding='7'><tr><th align='left'>Rival</th><th>Ours caught</th>"
                           f"<th>Rival caught</th><th>Lead, 95% interval (points)</th></tr>{body}</table>")


class Updates(Page):
    def __init__(self, app: "Window"):
        super().__init__("Updates")
        self.app, self.job = app, None
        self.now, self.result = label(""), label("")
        self.body.addWidget(self.now)
        self.body.addSpacing(14)
        self.body.addWidget(label("Word packs", "heading"))
        self.body.addWidget(label("A word pack holds the word order, the practice questions and the test results in one file. "
                                  "Opening a newer one keeps all your progress.", "quiet"))
        row = QHBoxLayout()
        row.addWidget(button("Open a word pack", "primary", self.open_pack))
        row.addWidget(button("Save this word pack for a friend", "plain", self.save_pack))
        row.addStretch(1)
        self.body.addLayout(row)
        self.trainer = not getattr(sys, "frozen", False) and (SOURCE / "model" / "update.py").exists()
        self.add = button("Add official PDFs", "plain", self.add_pdfs)
        if self.trainer:
            self.body.addSpacing(14)
            self.body.addWidget(label("New official material", "heading"))
            self.body.addWidget(label("When College Board releases new questions, download the test and a fresh question bank "
                                      "export, then add both here. The current model is tested on the new questions before it "
                                      "learns from them. The PDFs stay on this computer.", "quiet"))
            self.body.addWidget(self.add, 0, Qt.AlignmentFlag.AlignLeft)
        self.body.addSpacing(8)
        self.body.addWidget(self.result)
        self.body.addSpacing(20)
        self.body.addWidget(label("About the content", "heading"))
        self.body.addWidget(label("Every practice question was written for this app. The people, places and studies in them are "
                                  "invented unless they are well known.", "quiet"))
        self.body.addWidget(label(" ".join(CREDITS.split()), "quiet"))
        self.body.addStretch(1)

    def refresh(self) -> None:
        info, engine = self.app.about, self.app.engine
        kind = "Demo words" if info.get("demo") else "Starter words, not yet a prediction" if info.get("starter") else "Predicted words"
        made = f", made {long_date(info['made'])}" if info.get("made") else ""
        self.now.setText(f"You have: {kind}{made}. {len(engine.words):,} words and {len(engine.questions):,} practice questions.")
        measured = "development" in (info.get("proof") or {})
        self.add.setEnabled(self.job is None and measured)
        self.add.setToolTip("" if measured else "Available once the model has had its first full test.")

    def open_pack(self) -> None:
        name, _ = QFileDialog.getOpenFileName(self, "Open a word pack", "", f"Word packs (*{packs.SUFFIX})")
        if name:
            self.load_pack(Path(name))

    def load_pack(self, path: Path) -> None:
        try:
            packs.load(path)
        except packs.BadPack as error:
            self.result.setText(str(error))
            return
        self.app.reload(packs.current())
        self.result.setText("The new word pack is ready. Your progress was kept.")

    def save_pack(self) -> None:
        name, _ = QFileDialog.getSaveFileName(self, "Save this word pack", f"SAT words {self.app.about.get('made', '')}{packs.SUFFIX}",
                                              f"Word packs (*{packs.SUFFIX})")
        if name:
            try:
                saved = packs.save(self.app.folder, Path(name))
                self.result.setText(f"Saved as {saved.name}. It contains none of your answers.")
            except OSError:
                self.result.setText("Windows couldn't save the file there. Choose another folder.")

    def add_pdfs(self) -> None:
        names, _ = QFileDialog.getOpenFileNames(self, "Choose official PDFs", "", "PDF files (*.pdf)")
        if not names:
            return
        self.job, self.lines = QProcess(self), []
        self.job.setWorkingDirectory(str(SOURCE))
        self.job.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.job.readyReadStandardOutput.connect(self.hear)
        self.job.finished.connect(self.finished)
        self.job.errorOccurred.connect(lambda _: self.finished(1))
        self.add.setEnabled(False)
        self.result.setText("Starting. This takes a few minutes, and you can keep practicing.")
        self.job.start(sys.executable, ["-m", "model.update", *names])

    def hear(self) -> None:
        self.lines += [x for x in bytes(self.job.readAllStandardOutput()).decode("utf-8", "replace").splitlines() if x.strip()]
        if self.lines:
            self.result.setText(self.lines[-1])

    def finished(self, code: int, _status=None) -> None:
        if self.job is None:
            return
        last = self.lines[-1] if self.lines else "The update couldn't start."
        self.job = None
        if code == 0:
            self.app.reload(packs.current())
            self.result.setText("Finished. The word order is updated, and the test on the new questions is on the Proof page.")
        else:
            self.result.setText(f"Nothing was changed. {last}")
        self.refresh()


class Window(QMainWindow):
    def __init__(self, store: Store | None = None, folder: Path | None = None, seed: int | None = None):
        super().__init__()
        self.given_store, self.seed = store, seed
        self.use(folder or packs.current())
        self.setWindowTitle(NAME)
        self.resize(1120, 780)
        self.setMinimumSize(820, 600)
        root = QWidget()
        row = QHBoxLayout(root)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        self.rail = QWidget(objectName="rail")
        self.rail.setFixedWidth(200)
        side = QVBoxLayout(self.rail)
        side.setContentsMargins(0, 40, 0, 20)
        side.setSpacing(4)
        self.stack, self.nav = QStackedWidget(), QButtonGroup(self, exclusive=True)
        self.pages = [Today(self), Progress(self), Predictions(self), Proof(self), Updates(self)]
        for i, (name, page) in enumerate(zip(("Today", "Progress", "Words", "Proof", "Updates"), self.pages)):
            b = button(name, "nav")
            b.setCheckable(True)
            self.nav.addButton(b, i)
            side.addWidget(b)
            self.stack.addWidget(page)
        self.nav.idClicked.connect(self.open)
        side.addStretch(1)
        self.quiz, self.summary = Quiz(self), Summary(self)
        self.stack.addWidget(self.quiz)
        self.stack.addWidget(self.summary)
        right = QWidget(objectName="page")
        column = QVBoxLayout(right)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        self.notice = label("", "demo")
        column.addWidget(self.notice)
        self.show_notice()
        column.addWidget(self.stack, 1)
        row.addWidget(self.rail)
        row.addWidget(right, 1)
        self.setCentralWidget(root)
        self.open(0)

    def use(self, folder: Path) -> None:
        self.folder, self.about = folder, packs.about(folder)
        self.engine = Engine(self.given_store or Store(default_path(bool(self.about.get("demo")))), *load_content(folder),
                             seed=self.seed)

    def reload(self, folder: Path) -> None:
        busy = self.stack.currentWidget() is self.quiz
        self.use(folder)
        self.show_notice()
        if busy:
            self.quiz.load()
        else:
            self.pages[self.nav.checkedId()].refresh()

    def show_notice(self) -> None:
        self.notice.setText("Demo content. These words are placeholders, not predictions." if self.about.get("demo") else
                            "Starter words. The tested prediction isn't ready yet, but this practice counts toward your progress."
                            if self.about.get("starter") else "")
        self.notice.setVisible(bool(self.notice.text()))

    def open(self, i: int) -> None:
        self.rail.setVisible(True)
        self.nav.button(i).setChecked(True)
        self.pages[i].refresh()
        self.stack.setCurrentWidget(self.pages[i])

    def start_session(self) -> None:
        self.rail.setVisible(False)
        self.stack.setCurrentWidget(self.quiz)
        self.quiz.begin()

    def end_session(self, session) -> None:
        if not session:
            self.open(0)
            return
        self.rail.setVisible(True)
        self.summary.fill(session)
        self.stack.setCurrentWidget(self.summary)


def main() -> None:
    app = QApplication(sys.argv)
    app.setApplicationName(NAME)
    app.setStyle("Fusion")
    app.setStyleSheet(theme.QSS)
    app.setWindowIcon(QIcon(f"{theme.ART}/icon.png"))
    if "--uninstall" in sys.argv:
        from app.uninstall import ask
        ask()
        return
    window = Window()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
