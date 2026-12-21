# ♞ Satranç Asistanı

Bota karşı antrenman için iki parçalı bir araç:

1. **Satranç Asistanı (masaüstü penceresi)**: Ekrandaki tahtayı bulur, iki tarafın hamlelerini takip eder, sıra sende olunca Stockfish'in en iyi hamlesini ve nedenini gösterir. Oynanan oyunları `oyunlar/` klasörüne PGN olarak kaydeder.
2. **Oyun İncelemesi (web)**: Kaydedilen oyunları Chess.com "Game Review" tarzında analiz eder. Hamle sınıflandırma (Parlak, Harika, En İyi … Büyük Hata), doğruluk yüzdesi, değerlendirme çubuğu ve grafiği, koç yorumları, "Hatanı Düzelt" ve devam yolu oynatma var.

> Not: Bu araç bot ya da analiz tahtasıyla antrenman için yapıldı. Gerçek insanlara karşı oynanan canlı oyunlarda kullanmak hiledir ve siteler hesabı kapatır.

## Kurulum

**Gerekenler:** Python 3.11+, Node.js 22+

```bash
pip install mss opencv-python numpy chess pillow
cd analiz && npm install
```

**Stockfish:** [Stockfish indirme sayfasından](https://stockfishchess.org/download/) Windows sürümünü indir ve exe'yi `engine/stockfish.exe` olarak koy. Dosya 100 MB'tan büyük olduğu için depoda yok.

## Kullanım

| Dosya | Ne yapar |
|---|---|
| `baslat.bat` | Asistan penceresini açar. Tahtayı kendisi bulur, bulamazsa **✋ Elle seç** ile göster. Yeni oyun başlatınca rengini anlar ve taşları öğrenir. |
| `analiz.bat` | Oyun İncelemesi'ni tarayıcıda açar (http://localhost:5173). |

**İnceleme kısayolları:** `←` `→` hamle, `N` sonraki önemli an, `Boşluk` otomatik oynat, `F` tahtayı çevir, `Esc` moddan çık.

## Yapı

```
Satranc Asistani.pyw   tkinter pencere
otomatik_core.py       tahta bulma, kalibrasyon, hamle takibi (test edilebilir çekirdek)
asistan.py             ortak yardımcılar (taş tanıma, motor, PGN kaydı) + eski CLI
analiz/                Vite + React + TypeScript + Tailwind + framer-motion
  src/lib/engine.ts    Stockfish 19 WASM (Web Worker)
  src/lib/classify.ts  hamle sınıflandırma eşikleri
  src/lib/winprob.ts   Win% ve doğruluk (Lichess formülü)
  src/lib/coach.ts     Türkçe koç yorumları
oyunlar/               kaydedilen oyunlar (kişisel oyunlar git'e girmez)
```

## Lisanslar

- Stockfish ve stockfish.js: GPLv3
- Taş görselleri: lichess "cburnett" seti, CC BY-SA 3.0
- Açılış verisi: [lichess-org/chess-openings](https://github.com/lichess-org/chess-openings), CC0
