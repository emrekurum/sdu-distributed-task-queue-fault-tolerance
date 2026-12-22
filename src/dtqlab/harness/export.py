"""Koşunun ham kayıtlarının tek bir ZIP içinde CSV olarak saklanması."""

import io
import json
import zipfile
from pathlib import Path

from dtqlab.db.connection import observation_connection
from dtqlab.harness.runner import RunOutcome

_TABLES = {
    "manifest": "SELECT * FROM manifest WHERE run_id = {run} ORDER BY logical_job_id, task_id",
    "attempts": "SELECT * FROM attempts WHERE run_id = {run} ORDER BY started_mono",
    "events": "SELECT * FROM events WHERE run_id = {run} ORDER BY mono_ns, event_id",
    "effects": "SELECT * FROM effects WHERE run_id = {run} ORDER BY effect_id",
}
_FIXED_DATE = (2026, 1, 1, 0, 0, 0)


def export_run(outcome: RunOutcome, folder: Path) -> Path:
    """Var olan çıktının üzerine yazmaz."""
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{outcome.run_id}.zip"
    if path.exists():
        raise FileExistsError(path)
    connection = observation_connection()
    config, created = connection.execute(
        "SELECT config, created_utc FROM runs WHERE run_id = %s", (outcome.run_id,)
    ).fetchone()
    meta = {
        "run_id": outcome.run_id,
        "valid": outcome.valid,
        "problems": outcome.problems,
        "created_utc": created.isoformat(),
        "config": config,
    }
    temporary = path.with_suffix(".part")
    with zipfile.ZipFile(temporary, "w", zipfile.ZIP_DEFLATED) as archive:
        _add(archive, "run.json", json.dumps(meta, ensure_ascii=False, indent=2, sort_keys=True).encode())
        for name, sql in _TABLES.items():
            _add(archive, f"{name}.csv", _copy_csv(connection, sql, outcome.run_id))
    temporary.rename(path)
    return path


def _add(archive: zipfile.ZipFile, name: str, data: bytes) -> None:
    info = zipfile.ZipInfo(name, date_time=_FIXED_DATE)
    info.compress_type = zipfile.ZIP_DEFLATED
    archive.writestr(info, data)


def _copy_csv(connection, sql: str, run_id: str) -> bytes:
    buffer = io.BytesIO()
    with (
        connection.cursor() as cursor,
        cursor.copy(f"COPY ({sql.format(run='%s')}) TO STDOUT WITH (FORMAT csv, HEADER)", (run_id,)) as copy,
    ):
        for block in copy:
            buffer.write(block)
    return buffer.getvalue()


def clear_tables() -> None:
    """Her koşu boş tablolarla başlar. Önceki koşunun kayıtları dosyaya aktarılmış durumdadır."""
    observation_connection().execute("TRUNCATE effects, events, attempts, manifest, runs")
