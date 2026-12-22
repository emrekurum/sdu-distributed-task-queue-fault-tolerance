"""Dış yükle çakışan blokları kontrol noktasında geçersiz işaretler; ham dosyalar silinmez.

Ölçüt sonuç değil zamandır; karar 22 Aralık 2026 15:28 UTC'de verildi (docs/gereksinim-takibi.md).
İşaretlenen koşular `dtqlab run main` ile yeniden ölçülür.
"""

import json
import sys
from pathlib import Path

BLOCKS = ("main-r01-", "main-r02-")
REASON = "dış yük: aynı bilgisayarda başka testler çalıştı (blok 1-2, saate göre karar)"

path = Path(sys.argv[1])
entries = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
marked = 0
for entry in entries:
    if entry["key"].startswith(BLOCKS) and entry["run_id"].endswith("-t1") and entry["valid"]:
        entry.update(valid=False, problems=[REASON])
        marked += 1
path.write_text("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in entries), encoding="utf-8", newline="\n")
print(f"{marked} koşu işaretlendi")
