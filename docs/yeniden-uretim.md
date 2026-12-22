# Yeniden üretim

Komutlar depo kökünde, PowerShell'de çalıştırılır. Linux ve macOS'ta aynı komutlar geçerlidir; `make` varsa `make test`, `make pilot`, `make experiments`, `make analyze`, `make paper` kısayolları kullanılabilir.

## 1. İmaj ve testler

```powershell
docker compose build lab
```

```powershell
docker compose run --rm --entrypoint pytest lab -q
```

## 2. Deney planları

Depodaki ham veriler `results/` altındadır ve tamamlanmış koşular atlanır. Baştan ölçmek için `--out` ile yeni bir klasör verin; mevcut sonuçların üzerine yazılmaz.

| Plan | Koşu | Yaklaşık süre | Komut |
|---|---:|---:|---|
| Pilot | 75 | 30 dk | `docker compose run --rm lab run pilot --out results/yeni` |
| Ana deney | 250 | 100 dk | `docker compose run --rm lab run main --out results/yeni` |
| Görünürlük süresi | 30 | 45 dk | `docker compose run --rm lab run visibility --out results/yeni` |
| Kuyruk uzunluğu | 20 | 8 dk | `docker compose run --rm lab run backlog --out results/yeni` |
| Uygulama retry'ı | 30 | 12 dk | `docker compose run --rm lab run retry --out results/yeni` |
| Eşzamanlı yazma | 15 | 4 dk | `docker compose run --rm lab run race --out results/yeni` |

Koşu yarıda kesilirse aynı komut kaldığı yerden devam eder. Aynı anda tek plan çalışabilir. Süre ölçümleri diskteki ve işlemcideki başka yüklerden etkilenir; ana deneyi boş bir bilgisayarda çalıştırın.

## 3. Tablolar, şekiller ve makale

```powershell
docker compose run --rm lab analyze
```

Çıktılar `results/tables/`, `results/figures/` ve `makale/generated/` klasörlerine yazılır. `--out results/yeni` ile yapılmış yeni bir ölçümü çözümlemek için aşağıdaki komutu kullanın; çıktıların hepsi `results/yeni/` altında kalır, makalenin değerleri değişmez. Yeni ölçüm makaledeki yargılardan birini doğrulamazsa komut o yargıyı yazıp hata verir.

```powershell
docker compose run --rm lab analyze --results results/yeni
``` Makaleyi derlemek için:

```powershell
docker build -t dtq-tex:1 docker/tex
```

```powershell
docker run --rm -v "${PWD}/makale:/w" -w /w dtq-tex:1 latexmk -xelatex -interaction=nonstopmode main.tex
```

## 4. Kapatma

```powershell
docker compose down
```

Bu komut yalnızca `dtq-lab` projesinin konteynerlerini kapatır. Veri birimi (`dtq-lab_pgdata`) korunur.

## Ham veri biçimi

Her koşu `results/<plan>/raw/<koşu>.zip` içinde saklanır:

| Dosya | İçerik |
|---|---|
| `run.json` | Koşunun bütün parametreleri ve koşu bittiğindeki ölçüt denetimi |
| `manifest.csv` | Yayımdan önce yazılan iş listesi |
| `attempts.csv` | Her yürütme denemesi: worker, süreç, yeniden teslim bilgisi |
| `events.csv` | Yalnızca eklemeye açık olay günlüğü, ortak monotonik saat |
| `effects.csv` | Koşu sonunda veritabanından okunan kalıcı satırlar |

Bir koşunun çözümlemeye girip girmediğini `checkpoint.jsonl` belirler: geçerli ve geçersiz koşuların sırasını ve nedenlerini tutar. Dış yük nedeniyle sonradan dışlanan 50 koşunun `run.json` dosyası, koşu anındaki hâliyle bırakılmıştır.
