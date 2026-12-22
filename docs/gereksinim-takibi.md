# Akademik gereksinim takibi

Vize raporundaki her taahhüt, onu karşılayan kod ve üretilen kanıtla eşleştirilmiştir. Dersin güncel final yönergesine erişilemedi. 25–30 sayfa bilgisi önceki notlardan gelen, doğrulanmamış bir varsayımdır ve zorunlu kural gibi uygulanmadı.

| # | Gereksinim (vizedeki yeri) | Uygulama | Doğrulama | Kanıt | Durum |
|---|---|---|---|---|---|
| 1 | İki bağımsız worker, ayrı konteyner ve ağ bağlantısı (Kabul 1–3) | `harness/containers.py` | `test_fault_free_run_uses_both_workers` | `results/tables/main_workers.csv` | Tamam |
| 2 | Görev ve işlem kimliği ayrı (Kabul 4) | `db/schema.sql`, `db/records.py` | `test_manifest.py` | Ham ZIP'lerde `manifest.csv`, `attempts.csv` | Tamam |
| 3 | Commit'in bağımsız SQL ile doğrulanması (Kabul 5) | `runner._collect_evidence` | `test_validity.py` | `fault_evidence` olayları | Tamam |
| 4 | Worker kaybı ile geçici hatanın ayrılması (Kabul 6, H4) | `plans.retry`, `worker/tasks.py` | `test_retry_policies_face_identical_outages` | `results/tables/retry.csv` | Tamam |
| 5 | Temiz başlangıç durumu (Kabul 7) | `export.clear_tables`, koşuya özgü Redis öneki | `test_runner_touches_only_its_own_redis_keys` | Koşu başına ayrı ZIP | Tamam |
| 6 | Sürüm ve ayar kaydı (Kabul 8) | `worker/app.py` `worker_ready` olayı | `test_config.py` | Ham ZIP'lerde `run.json`, `events.csv` | Tamam |
| 7 | K0–K4 yapılandırmaları | `config.py` | `test_k_groups_match_the_midterm_report` | `main_fault_summary.csv` | Tamam |
| 8 | S0, S1, S2; S3 ayrı arıza sayılmaz | `config.py`, izleme penceresi | `test_matrix_has_25_conditions…` | `main_runs.csv` | Tamam |
| 9 | F1 ve F2'nin ayrılması (AS4) | `kill_children`, `kill_container` | `test_child_kill`, `test_container_kill` | `fig_recovery` | Tamam |
| 10 | Arızanın hedeflenen anda uygulanması | `worker/barrier.py`, `harness/validity.py` | `test_validity.py` | `checkpoint.jsonl` geçerlilik kaydı | Tamam |
| 11 | Atomik idempotency ve yarış testi | Kısmi benzersiz indeks, `insert_effect` | `test_concurrent_atomic_writers_leave_one_row` | `results/tables/race.csv` | Tamam |
| 12 | Uygulama retry'ının ana deneyde kapalı olması | `max_retries=0` | `worker_ready` olayındaki değer | Ham olaylar | Tamam |
| 13 | Karar tablosu sınıfları | `metrics.outcome_class` | `test_outcome_classes_follow_the_decision_table` | `main_outcome_classes.csv` | Tamam |
| 14 | Devir oranında yalnız A'daki hedeflerin paydada olması | `metrics.job_table` | `test_same_worker_rerun_is_not_a_takeover` | `main_fault_summary.csv` | Tamam |
| 15 | Karışık koşul sırası, eşit yük ve pencere | `plans._matrix` | `test_all_matrix_runs_share…` | `checkpoint.jsonl` sırası | Tamam |
| 16 | Pilot 25 × 3 × 50 | `plans.pilot` | Kontrol noktası | `results/pilot/` | Tamam |
| 17 | Ana deney: 300–500 iş, en az 5 tekrar | `plans.main` (300 iş, 10 tekrar) | Kontrol noktası | `results/main/` | Tamam |
| 18 | Geçersiz ve belirsiz enjeksiyonların saklanması | `campaign.Checkpoint` | `test_checkpoint.py` | `checkpoint.jsonl` | Tamam |
| 19 | Güven aralığı, p50/p95, dağılım | `analysis/stats.py`, `figures.py` | `test_stats.py` | `makale/generated/` | Tamam |
| 20 | Sonuç, tartışma ve kapanış bölümleri | `makale/sections/07`–`10` | Sayılar `values.tex` üzerinden | `makale/main.pdf` | Tamam |

## Ölçüm sırasında dış yük (karar: 22 Aralık 2026, 15:28 UTC)

Ana deneyin ilk 14 dakikasında aynı bilgisayarda başka testler çalıştı. Etkilenen koşular sonuca göre değil saate göre belirlendi; karar anında yalnızca yazma sürelerine bakılmıştı: 1. ve 2. blokların 50 koşusunun tamamı, bütün deneyler bittikten sonra yeniden ölçüldü. İlk ölçümler silinmedi: `results/main/raw/` içinde `-t1` sonekiyle duruyor, `checkpoint.jsonl` bunları nedeniyle birlikte geçersiz gösteriyor.

Karşılaştırma: 50 koşunun hepsinde tamamlanan, yeniden yürütülen ve çift kayıt bırakan hedef sayısı aynı. Altı koşuda işi geri alan worker (A ya da B) değişti.
