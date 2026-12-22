"""Makaledeki sayısız (nitel) yargıların veriye karşı sınanması.

Sayılar metne `\\val` ile girer; "hiçbir", "bütün", "daha uzun" gibi yargılar ise elle yazılır.
Buradaki bir yargı tutmazsa `dtqlab analyze` hata verir ve metin düzeltilmeden PDF üretilmez.
"""

from dataclasses import dataclass

import pandas as pd


@dataclass(frozen=True)
class Claim:
    section: str
    text: str
    holds: bool


def main_claims(summary: pd.DataFrame, load: pd.DataFrame, leftovers: pd.DataFrame) -> list[Claim]:
    s = summary.set_index(["condition", "config"])
    s0 = load[load["condition"] == "S0"]
    unguarded = [("S2F1", "K2"), ("S2F2", "K1"), ("S2F2", "K2")]
    slow = load.set_index(["condition", "config"])["bg_max"]

    def every(condition: str, configs: list[str], column: str, share: int) -> bool:
        part = s.loc[[(condition, c) for c in configs]]
        return bool((part[column] == share * part["targets"]).all())

    def result(text: str, holds: bool) -> Claim:
        return Claim("Sonuçlar", text, bool(holds))

    return [
        result("S0'da bütün işler tamamlandı", (s0["bg_completed"] == s0["bg_jobs"]).all()),
        result("Arka planda hiçbir iş kaybolmadı", (load["bg_completed"] == load["bg_jobs"]).all()),
        result("Arka planda çoklu deneme ve çift kayıt yok", load[["bg_multi", "bg_duplicate"]].sum().sum() == 0),
        result("S1-F1: K0, K1 ve K4 hiçbir hedefi kurtarmadı", every("S1F1", ["K0", "K1", "K4"], "completed", 0)),
        result("S1-F1: K2 ve K3 bütün hedefleri tamamladı", every("S1F1", ["K2", "K3"], "completed", 1)),
        result("S1-F2: K0 hiçbir hedefi kurtarmadı", every("S1F2", ["K0"], "completed", 0)),
        result("S1-F2: K1-K4 bütün hedefleri kurtardı", every("S1F2", ["K1", "K2", "K3", "K4"], "completed", 1)),
        result("S1-F2: bütün yeniden yürütmeler B'de", every("S1F2", ["K1", "K2", "K3", "K4"], "by_b", 1)),
        result(
            "S1-F1: işlerin bir bölümünü A geri aldı",
            0 < s.loc[("S1F1", "K2"), "by_b"] < s.loc[("S1F1", "K2"), "targets"],
        ),
        result(
            "S2: tamamlanma her yapılandırmada tam",
            all(every(c, ["K0", "K1", "K2", "K3", "K4"], "completed", 1) for c in ("S2F1", "S2F2")),
        ),
        result(
            "S2: korumasız yeniden yürütülen her hedef çift kayıt",
            all(every(c, [k], "duplicate", 1) for c, k in unguarded),
        ),
        result(
            "K0 ile S2-F1'deki K1 yeniden yürütülmedi",
            s.loc[[("S2F1", "K0"), ("S2F2", "K0"), ("S2F1", "K1")], "multi"].sum() == 0,
        ),
        result("Atomik korumada hiç çift kayıt yok", s.loc[(slice(None), ["K3", "K4"]), "duplicate"].sum() == 0),
        result("S2-F2: K3 ve K4 B'de yeniden yürütüldü", every("S2F2", ["K3", "K4"], "by_b", 1)),
        result("S2-F2: K3 ve K4'te B yeni satır yazmadı", every("S2F2", ["K3", "K4"], "b_wrote", 0)),
        result(
            "F2 kurtarması F1'den beş kattan fazla uzun",
            s.loc[("S1F2", "K2"), "recovery_median"] > 5 * s.loc[("S1F1", "K2"), "recovery_median"],
        ),
        result("F2 kurtarması 11 s'yi aşmıyor", s.loc[("S1F2", "K2"), "recovery_max"] <= 11),
        result(
            "F2'de K0'ın en yavaş arka plan işi K1'in yaklaşık üç katı",
            2.8 < slow[("S1F2", "K0")] / slow[("S1F2", "K1")] < 3.5,
        ),
        result("Pencere sonunda broker'da hedef mesaj kalmadı", leftovers[["unacked", "queued"]].sum().sum() == 0),
    ]


def remeasured_claims(table: pd.DataFrame) -> list[Claim]:
    same = all((table[f"{c}_first"] == table[f"{c}_final"]).all() for c in ("completed", "multi", "duplicate"))
    return [Claim("Deney ortamı", "Yinelenen koşularda sonuç sayıları ilk ölçümle aynı", bool(same))]


def visibility_claims(table: pd.DataFrame) -> list[Claim]:
    fast = table[table["sweep_s"] == 1].sort_values("visibility_timeout_s")
    slow = table[table["sweep_s"] == 100].iloc[0]
    same = fast[fast["visibility_timeout_s"] == 10].iloc[0]
    return [
        Claim("E1", "Bütün hedefler kurtarıldı", bool((table["recovered"] == table["targets"]).all())),
        Claim("E1", "Süre visibility timeout ile artıyor", bool(fast["median"].is_monotonic_increasing)),
        Claim(
            "E1",
            "1 s taramada ek bekleme 2 s'nin altında",
            bool((fast["max"] - fast["visibility_timeout_s"] < 2).all()),
        ),
        Claim("E1", "Varsayılan tarama ortancayı büyütüyor", bool(slow["median"] > 2 * same["median"])),
    ]


def backlog_claims(table: pd.DataFrame) -> list[Claim]:
    ordered = table.sort_values("waiting")
    return [
        Claim("E2", "Bütün hedefler kurtarıldı", bool((table["recovered"] == table["targets"]).all())),
        Claim("E2", "Kurtarma süresi kuyrukla büyüyor", bool(ordered["median"].is_monotonic_increasing)),
    ]


def retry_claims(table: pd.DataFrame) -> list[Claim]:
    t = table.set_index(["policy", "guard"])
    atomic = t.xs("atomic", level="guard")
    return [
        Claim("E3", "Retry kapalıyken hatasız biten yok", bool(t.loc["none", "succeeded"].sum() == 0)),
        Claim("E3", "Atomik korumada çift kayıt yok", bool(atomic["duplicate"].sum() == 0)),
        Claim(
            "E3",
            "Üstel politika sabitten çok işi bitirdi",
            bool(atomic.loc["exponential", "succeeded"] > atomic.loc["fixed", "succeeded"]),
        ),
        Claim(
            "E3",
            "Korumasız retry çift kayıt üretti",
            bool((t.loc[[("fixed", "none"), ("exponential", "none")], "duplicate"] > 0).all()),
        ),
    ]


def race_claims(table: pd.DataFrame) -> list[Claim]:
    t = table.set_index("guard")
    return [
        Claim(
            "E4",
            "Korumasız yazmada bütün çiftler iki satırlı",
            bool(t.loc["none", "duplicate"] == t.loc["none", "pairs"]),
        ),
        Claim("E4", "SELECT+INSERT çift kayıt üretebiliyor", bool(t.loc["check_then_insert", "duplicate"] > 0)),
        Claim(
            "E4",
            "ON CONFLICT ile ikinci satır ve eksik kayıt yok",
            bool(t.loc["atomic", ["duplicate", "missing"]].sum() == 0),
        ),
    ]
