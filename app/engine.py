from __future__ import annotations

import json
import math
import random
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

import numpy as np
from fsrs import Card, Rating, Scheduler

from app.store import Store, now

GUESS = 0.25
PLACEMENT_LENGTH = 24
STRETCH_EVERY = 5
ABILITY = np.linspace(-4, 4, 81)
SLOW_SECONDS = 75.0


@dataclass(frozen=True)
class Word:
    word: str
    pos: str
    definition: str
    chance: float
    key_chance: float
    difficulty: float
    reasons: tuple[str, ...] = ()
    avoid: frozenset[str] = frozenset()


@dataclass(frozen=True)
class Question:
    id: str
    word: str
    passage: str
    choices: tuple[str, ...]
    words: tuple[str, ...]
    answer: int
    clue: str
    why_right: str
    why_wrong: dict[str, str]
    subject: str = ""
    level: int = 3


@dataclass(frozen=True)
class MeaningCheck:
    id: str
    word: str
    choices: tuple[str, ...]
    words: tuple[str, ...]
    answer: int


def load_content(folder: Path) -> tuple[dict[str, Word], list[Question]]:
    words = json.loads((folder / "words.json").read_text(encoding="utf-8"))
    questions = json.loads((folder / "questions.json").read_text(encoding="utf-8"))
    return (
        {w["word"]: Word(**(w | {"reasons": tuple(w.get("reasons", ())), "avoid": frozenset(w.get("avoid", ()))})) for w in words},
        [Question(**(q | {"choices": tuple(q["choices"]), "words": tuple(q["words"])})) for q in questions],
    )


def logistic(x):
    return 1 / (1 + np.exp(-x))


class Engine:
    def __init__(self, store: Store, words: dict[str, Word], questions: list[Question], seed: int | None = None):
        self.store, self.words, self.questions = store, words, questions
        self.scheduler = Scheduler(desired_retention=0.9, enable_fuzzing=False)
        self.random = random.Random(seed)
        self.cards = {w: Card.from_json(c) for w, c in store.cards().items()}
        self.placement_length = min(PLACEMENT_LENGTH, max(1, len(words) // 2))
        self.by_word: dict[str, list[Question]] = {}
        for q in questions:
            self.by_word.setdefault(q.word, []).append(q)
        self.posterior = np.exp(-0.5 * (ABILITY / 1.5) ** 2)
        self.posterior /= self.posterior.sum()
        self.history = [dict(a) for a in store.answers()]
        first: set[str] = set()
        for a in self.history:
            if a["word"] not in first:
                self._learn_ability(a["word"], bool(a["correct"]) and not a["unsure"])
                first.add(a["word"])
        self.last_seen = {a["question"]: i for i, a in enumerate(self.history)}

    def _learn_ability(self, word: str, correct: bool) -> None:
        if word not in self.words:
            return
        p = GUESS + (1 - GUESS) * logistic(1.6 * (ABILITY - self.words[word].difficulty))
        self.posterior *= p if correct else 1 - p
        self.posterior /= self.posterior.sum()

    def test_day(self) -> datetime:
        saved = self.store.get("test_date", "2027-03-06")
        return datetime.combine(date.fromisoformat(saved), time(13), timezone.utc)

    def know_now(self, word: str, at: datetime | None = None) -> float:
        return self._know(word, at or now())

    def know_on_test_day(self, word: str, at: datetime | None = None) -> float:
        return self._know(word, max(self.test_day(), at or now()))

    def _know(self, word: str, when: datetime) -> float:
        card = self.cards.get(word)
        if card is not None and card.last_review is not None:
            return float(self.scheduler.get_card_retrievability(card, max(when, card.last_review)))
        return float((self.posterior * logistic(1.6 * (ABILITY - self.words[word].difficulty))).sum())

    def priority(self, word: str, at: datetime | None = None) -> float:
        w = self.words[word]
        return (w.chance + 2 * w.key_chance) * (1 - self.know_on_test_day(word, at))

    def placed(self) -> bool:
        return sum(a["kind"] == "placement" for a in self.history) >= self.placement_length

    def next(self, at: datetime | None = None) -> Question | MeaningCheck:
        at = at or now()
        return self._next_study(at) if self.placed() else self._next_placement()

    def _next_placement(self) -> Question | MeaningCheck:
        asked = {a["word"] for a in self.history}
        level = float((self.posterior * ABILITY).sum())
        likely = sorted((w for w in self.words if w not in asked), key=lambda w: -self.words[w].chance)[:300]
        near = sorted(likely, key=lambda w: abs(self.words[w].difficulty - level))[:8]
        return self.meaning_check(self.random.choice(near))

    def _stretch(self, recent: set[str], at: datetime) -> Question | None:
        fresh = [q for q in self.questions if q.level >= 3 and q.id not in self.last_seen and q.word in self.words
                 and q.word not in recent]
        if not fresh:
            return None
        target = 4 if float((self.posterior * ABILITY).sum()) > -0.5 else 3
        return min(fresh, key=lambda q: (abs(q.level - target), -self.priority(q.word, at), q.id))

    def _next_study(self, at: datetime) -> Question | MeaningCheck:
        recent = {w for a in self.history[-6:] for w in (a["word"],)}
        if len(self.history) % STRETCH_EVERY == 0 and (hard := self._stretch(recent, at)):
            return hard
        pool = [w for w in self.words if w not in recent] or list(self.words)

        def value(w: str) -> float:
            card = self.cards.get(w)
            wait = 1.0
            if card is not None and card.due > at:
                wait = 0.05
            return self.priority(w, at) * wait

        best = sorted(pool, key=value, reverse=True)[:5]
        weights = [value(w) + 1e-12 for w in best]
        word = self.random.choices(best, weights)[0]
        fresh = [q for q in self.by_word.get(word, []) if q.id not in self.last_seen]
        if fresh:
            target = 3 + float((self.posterior * ABILITY).sum()) / 2 + (0.5 if word in self.cards else -0.5)
            return min(fresh, key=lambda q: (abs(q.level - target), q.id))
        old = [q for q in self.by_word.get(word, []) if len(self.history) - self.last_seen[q.id] > 120]
        return self.random.choice(old) if old else self.meaning_check(word)

    def meaning_check(self, word: str) -> MeaningCheck:
        w = self.words[word]
        others = [o for o in self.words.values() if o.word != word and o.pos == w.pos and o.definition != w.definition
                  and o.word not in w.avoid and word not in o.avoid and len(o.definition.split()) <= 10]
        self.random.shuffle(others)
        others.sort(key=lambda o: abs(o.difficulty - w.difficulty) > 0.8)
        picks: list[Word] = []
        for o in others:
            if len(picks) < 3 and all(o.word not in p.avoid and p.word not in o.avoid for p in picks):
                picks.append(o)
        options = [w, *picks]
        self.random.shuffle(options)
        return MeaningCheck(f"meaning:{word}", word, tuple(o.definition for o in options),
                            tuple(o.word for o in options), options.index(w))

    def answer(self, item: Question | MeaningCheck, choice: int, *, unsure: bool = False, seconds: float = 0.0,
               at: datetime | None = None) -> bool:
        at = at or now()
        correct = choice == item.answer
        kind = "placement" if not self.placed() else "meaning" if isinstance(item, MeaningCheck) else "sentence"
        ratings = {item.word: Rating.Again if not correct else
                   Rating.Hard if unsure or seconds > SLOW_SECONDS else Rating.Good}
        picked = item.words[choice]
        if not correct and picked in self.words:
            ratings[picked] = Rating.Again
        changed = {}
        for word, rating in ratings.items():
            card, _ = self.scheduler.review_card(self.cards.get(word) or Card(), rating, at)
            self.cards[word] = card
            changed[word] = card.to_json()
        if item.word not in {a["word"] for a in self.history}:
            self._learn_ability(item.word, correct and not unsure)
        self.store.record(at=at, kind=kind, question=item.id, word=item.word, chosen=picked, correct=correct,
                          unsure=unsure, seconds=seconds, cards=changed)
        self.history.append({"at": at.isoformat(), "kind": kind, "question": item.id, "word": item.word,
                             "chosen": picked, "correct": int(correct), "unsure": int(unsure), "seconds": seconds})
        self.last_seen[item.id] = len(self.history) - 1
        return correct

    def status(self, word: str) -> str:
        card = self.cards.get(word)
        if card is None:
            return "new"
        lasts = card.stability is not None and card.stability >= 14
        return "mastered" if lasts and self.know_now(word) >= 0.85 else "learning"

    def weak_spots(self, limit: int = 8) -> list[str]:
        missed = {a["word"] for a in self.history if not a["correct"]} | \
                 {a["chosen"] for a in self.history if not a["correct"]}
        ranked = [w for w in missed if w in self.words and self.status(w) != "mastered"]
        return sorted(ranked, key=self.priority, reverse=True)[:limit]

    def readiness(self, draws: int = 400, seed: int = 3) -> tuple[float, float, float]:
        rng = np.random.default_rng(seed)
        names = list(self.words)
        chance = np.array([self.words[w].chance for w in names])
        key = np.array([self.words[w].key_chance for w in names])
        difficulty = np.array([self.words[w].difficulty for w in names])
        carded = np.array([w in self.cards for w in names])
        memory = np.array([self.know_on_test_day(w) if c else 0.0 for w, c in zip(names, carded)])
        results = []
        for _ in range(draws):
            level = rng.choice(ABILITY, p=self.posterior)
            know = np.where(carded, memory, logistic(1.6 * (level - difficulty)))
            know = np.clip(know + rng.normal(0, 0.05), 0.01, 0.99)
            answers = rng.choice(len(names), 60, p=key / key.sum())
            wrong = rng.choice(len(names), (60, 3), p=chance / chance.sum())
            knows_answer = rng.random(60) < know[answers]
            ruled_out = (rng.random((60, 3)) < know[wrong]).sum(1)
            results.append(np.where(knows_answer, 0.93, 1 / (4 - ruled_out * 0.8)).mean())
        low, high = np.percentile(results, [5, 95])
        return float(np.mean(results)), float(low), float(high)

    def days_left(self, today: date | None = None) -> int:
        return (self.test_day().date() - (today or date.today())).days

    def streak(self, today: date | None = None) -> int:
        days = {datetime.fromisoformat(a["at"]).astimezone().date() for a in self.history}
        day = today or date.today()
        if day not in days:
            day -= timedelta(days=1)
        count = 0
        while day in days:
            count, day = count + 1, day - timedelta(days=1)
        return count
