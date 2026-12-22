"""Ham koşu dosyalarının okunması. Yalnız kontrol noktasında geçerli işaretli koşular kullanılır."""

import io
import json
import zipfile
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

RUN_COLUMNS = [
    "scenario",
    "config",
    "fault_point",
    "fault_type",
    "guard",
    "repeat",
    "jobs",
    "targets",
    "visibility_timeout_s",
    "restore_interval_s",
    "restore_throttle",
    "observation_s",
    "retry_policy",
]


@dataclass(frozen=True)
class Campaign:
    name: str
    runs: pd.DataFrame
    manifest: pd.DataFrame
    attempts: pd.DataFrame
    events: pd.DataFrame
    effects: pd.DataFrame
    invalid: list[dict]


def read_checkpoint(folder: Path) -> list[dict]:
    text = (folder / "checkpoint.jsonl").read_text(encoding="utf-8")
    return [json.loads(line) for line in text.splitlines() if line.strip()]


def load_campaign(folder: Path, valid: bool = True) -> Campaign:
    """`valid=False` dışlanmış koşuları okur; yalnız ilk ve yinelenen ölçümü karşılaştırmak içindir."""
    entries = read_checkpoint(folder)
    parts: dict[str, list[pd.DataFrame]] = {k: [] for k in ("manifest", "attempts", "events", "effects")}
    runs = []
    for entry in (e for e in entries if e["valid"] == valid):
        with zipfile.ZipFile(folder / "raw" / f"{entry['run_id']}.zip") as archive:
            meta = json.loads(archive.read("run.json"))
            runs.append(
                {
                    "run_id": entry["run_id"],
                    "key": entry["key"],
                    **{c: meta["config"][c] for c in RUN_COLUMNS},
                }
            )
            for name, frames in parts.items():
                frame = pd.read_csv(io.BytesIO(archive.read(f"{name}.csv")), dtype={"logical_job_id": "string"})
                frames.append(frame.assign(run_id=entry["run_id"]))
    tables = {name: pd.concat(frames, ignore_index=True) for name, frames in parts.items()}
    tables["events"]["details"] = tables["events"]["details"].map(json.loads)
    for name in ("manifest", "attempts"):
        for column in ("is_target", "redelivered"):
            if column in tables[name]:
                tables[name][column] = tables[name][column].map({"t": True, "f": False, True: True, False: False})
    table = pd.DataFrame(runs)
    table["condition"] = table["fault_point"] + table["fault_type"].where(table["fault_type"] != "none", "")
    return Campaign(folder.name, table, invalid=[e for e in entries if not e["valid"]], **tables)
