"""Bir planın kalıcı kontrol noktasıyla yürütülmesi."""

import json
from collections import Counter
from pathlib import Path

from dtqlab.clock import utc_now
from dtqlab.config import RunConfig
from dtqlab.db.connection import observation_connection
from dtqlab.harness.containers import remove_stale_workers
from dtqlab.harness.export import clear_tables, export_run
from dtqlab.harness.runner import Runner

MAX_TRIES = 3


class Checkpoint:
    """Tamamlanan ve geçersiz sayılan koşuların yalnız eklemeli kaydı (JSON Lines)."""

    def __init__(self, path: Path):
        self._path = path
        self.entries = (
            [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
            if path.exists()
            else []
        )

    def add(self, *, key: str, run_id: str, valid: bool, problems: list[str]) -> None:
        entry = {
            "key": key,
            "run_id": run_id,
            "valid": valid,
            "problems": problems,
            "finished_utc": utc_now().isoformat(),
        }
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with self._path.open("a", encoding="utf-8") as file:
            file.write(json.dumps(entry, ensure_ascii=False) + "\n")
        self.entries.append(entry)

    def is_done(self, key: str) -> bool:
        return any(e["key"] == key and e["valid"] for e in self.entries)

    def next_try(self, key: str, raw: Path) -> int:
        """Kesilen koşunun yarım kalan dosyasıyla da çakışmayan sıradaki deneme numarası."""
        number = 1 + sum(e["key"] == key for e in self.entries)
        while (raw / f"{key}-t{number}.zip").exists():
            number += 1
        return number


def run_plan(plan: list[RunConfig], folder: Path) -> Counter:
    """Geçerli sonucu olan koşuları atlar, geçersiz olanları en çok MAX_TRIES kez dener."""
    _require_exclusive_database()
    checkpoint = Checkpoint(folder / "checkpoint.jsonl")
    raw = folder / "raw"
    remove_stale_workers()
    totals: Counter = Counter()
    for index, planned in enumerate(plan, start=1):
        key = planned.run_id
        if checkpoint.is_done(key):
            totals["atlandı"] += 1
            continue
        while (attempt := checkpoint.next_try(key, raw)) <= MAX_TRIES:
            clear_tables()
            run = planned.with_id(f"{key}-t{attempt}")
            try:
                outcome = Runner(run).execute()
            except Exception as error:
                reason = f"beklenmeyen hata: {type(error).__name__}: {error}"
                checkpoint.add(key=key, run_id=run.run_id, valid=False, problems=[reason])
                raise
            export_run(outcome, raw)
            checkpoint.add(key=key, run_id=outcome.run_id, valid=outcome.valid, problems=outcome.problems)
            totals["geçerli" if outcome.valid else "geçersiz"] += 1
            note = "" if outcome.valid else f"  GEÇERSİZ: {'; '.join(outcome.problems)}"
            print(f"[{index}/{len(plan)}] {outcome.run_id}{note}", flush=True)
            if outcome.valid:
                break
    return totals


def _require_exclusive_database() -> None:
    """Koşular tabloları boşaltarak başladığı için aynı anda tek plan yürütülebilir."""
    locked = observation_connection().execute("SELECT pg_try_advisory_lock(770001)").fetchone()[0]
    if not locked:
        raise SystemExit("Başka bir deney planı şu anda yürütülüyor.")
