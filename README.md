# Dağıtık görev kuyruklarında worker arızaları ve görev kurtarma

İki bağımsız Celery worker'ından biri görev sırasında ölürse diğeri işi devralıyor mu, veritabanındaki sonuç doğru kalıyor mu? Bu depo soruyu gerçek konteynerler, gerçek `SIGKILL` ve olay bariyeriyle zamanlanan arızalarla ölçer. Vize raporundaki deney tasarımının uygulanmış hâlidir.

**Emre Kurum** · Süleyman Demirel Üniversitesi, Bilgisayar Mühendisliği Tezli Yüksek Lisans
Dağıtık Sistemler, 2026–2027 Güz · Ders sorumlusu: Doç. Dr. Asım Sinan Yüksel

[Final makalesi](makale/main.pdf) · [Vize raporu](vize/main.pdf) · [Yeniden üretim](docs/yeniden-uretim.md) · [Gereksinim takibi](docs/gereksinim-takibi.md)

## Sonuçlar

Beş yapılandırma ve beş arıza koşulu, onar tekrarla 250 geçerli koşuda ölçüldü; dört ek deneyde 95 koşu daha yapıldı.

![Arıza koşullarında tamamlanma ve çift iş etkisi](results/figures/fig_outcomes.png)

| Soru | Ölçülen |
|---|---|
| Geç ACK tek başına yeterli mi? | Konteyner kaybında 40/40 hedefi kurtardı, çocuk süreç kaybında 0/40 |
| `reject_on_worker_lost` ne değiştirdi? | Çocuk süreç kaybında 40/40 hedef tamamlandı |
| Commit sonrası arızada ne oldu? | Korumasız yeniden yürütülen işlerin hepsi çift kayıt bıraktı |
| Atomik yazma neyi önledi? | Yeniden yürütmeyi değil, ikinci satırı: hiçbir koşuda çift kayıt yok |
| Kurtarma ne kadar sürdü? (ortanca; K2, commit öncesi, görünürlük süresi 10 s) | Çocuk süreç kaybında 1,80 s, konteyner kaybında 10,11 s |
| Süreyi ne belirledi? | İlkinde kuyruk uzunluğu, ikincisinde görünürlük süresi ve tarama periyodu |

Atomik yazmanın maliyeti için güvenilir bir fark saptanamadı; ölçüm gürültüsü maliyetin olmadığını söylemeye de izin vermiyor. Bütün tablolar [`results/tables/`](results/tables), şekiller [`results/figures/`](results/figures) altındadır.

## Düzenek

```mermaid
flowchart LR
    R[Yürütücü<br/>üretici ve enjektör] -->|görev| Q[(Redis<br/>broker)]
    Q --> A[Worker A<br/>4 prefork süreç]
    Q --> B[Worker B<br/>4 prefork süreç]
    A -->|iş etkisi, olaylar| P[(PostgreSQL)]
    B -->|iş etkisi, olaylar| P
    R -.->|SIGKILL: F1 çocuk süreç, F2 konteyner| A
    R -.->|bağımsız kanıt| Q
    R -.->|bağımsız kanıt| P
```

| Kod | ACK | `reject_on_worker_lost` | Kayıt koruması |
|---|---|---|---|
| K0 | erken | kapalı | yok |
| K1 | geç | kapalı | yok |
| K2 | geç | açık | yok |
| K3 | geç | açık | atomik `ON CONFLICT` |
| K4 | geç | kapalı | atomik `ON CONFLICT` |

Her yapılandırma arızasız (S0) ve dört arıza koşulunda çalışır. S1 commit öncesi, S2 commit sonrası; F1 görevi yürüten çocuk süreçlerin, F2 bütün konteynerin ölümüdür.

## Çalıştırma

Gereken tek şey Docker Desktop (Compose dahil) ve yaklaşık 4 GB boş disk. Bilgisayara Python veya LaTeX kurulmaz.

```powershell
docker compose build lab
```

Testler (yaklaşık 2 dakika):

```powershell
docker compose run --rm --entrypoint pytest lab -q
```

Üç koşuluk kısa deneme (yaklaşık 1,5 dakika). Depodaki sonuçlara dokunmaz:

```powershell
docker compose run --rm lab run pilot --limit 3 --out results/_smoke
```

Kayıtlı ham verilerden bütün tablo ve şekilleri yeniden üretme:

```powershell
docker compose run --rm lab analyze
```

Bütün deneylerin baştan koşulması ve makalenin derlenmesi [yeniden üretim belgesinde](docs/yeniden-uretim.md) anlatılır.

## Depo yapısı

```text
src/dtqlab/
  config.py      K0–K4, arıza koşulları ve koşu parametreleri
  db/            şema, bağlantılar, gözlem ve iş etkisi kayıtları
  worker/        Celery uygulaması, görev, olay bariyeri, ACK gözlemi
  harness/       konteyner yönetimi, enjeksiyon, geçerlilik, planlar, kontrol noktası
  analysis/      ham veriden metrik, istatistik, tablo ve şekil
tests/           birim ve gerçek servislerle entegrasyon testleri
results/         ham koşu kayıtları, tablolar, şekiller
makale/          final makalesinin LaTeX kaynağı ve PDF'i
vize/            teslim edilmiş vize raporu (değiştirilmedi)
```

## Ölçümün güvenilirliği

- Arıza, uyku süresiyle tahmin edilmez. Görev bariyere gelir; yürütücü Redis, PostgreSQL ve süreç tablosundan kanıt toplar, sonra arızayı uygular.
- Koşul sağlanmazsa koşu geçersiz sayılır, silinmez ve nedeni `checkpoint.jsonl` içinde kalır.
- Çoklu deneme ile çift iş etkisi ayrı sayılır. Gözlenmeyen süre sıfır değil `NA` olur.
- Makaledeki ölçüm değerleri elle yazılmaz; analiz çıktısından okunur.
- Deney yalnızca kendi Compose projesine, ağına ve Redis önekine dokunur.

## Sınırlar

Bütün bileşenler tek bilgisayardadır. Ağ bölünmesi, broker kaybı ve makine arızası incelenmedi. Atomik koruma yalnızca aynı veritabanındaki kaydı tekilleştirir; e-posta veya ödeme gibi dış etkileri kapsamaz. Sonuçlar Celery 5.7.0 ve Kombu 5.7.0 içindir.
