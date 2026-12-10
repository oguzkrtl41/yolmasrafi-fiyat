"""Gişeden gişeye otoyol ücretleri (gise.json).

1) kgm/metin/*.txt (kgm_cek.py'nin PDF'lerden çıkardığı metin) → istasyon listesi + 1. sınıf ücret matrisi
2) Her gişenin konumu: OpenStreetMap (Overpass) gişe/kavşak adları, bulunamazsa Photon ile adres araması.
   Konum bulunamayan gişe null kalır; uygulama orada km başı tahmine döner.
Önceki gise.json'daki konumlar korunur (gereksiz sorgu yapılmaz).
"""
import json, os, re, sys, time, unicodedata, urllib.parse
import requests
from kgm_matris import oku as kgm_oku
from yid_matris import oku as yid_oku

BASLIK = {"User-Agent": "YolMasrafi-gise-botu (github.com/oguzkrtl41/yolmasrafi-fiyat)"}

# dosya önekine göre otoyol tanımı: id, ad, OSM ref'leri, arama kutusu (güney, batı, kuzey, doğu), tür
OTOYOLLAR = [
    ("5-", "anadolu", "Anadolu Otoyolu", ["O-4"], (39.8, 28.9, 41.2, 33.0), "kgm"),
    ("6-", "izmir_cesme", "İzmir–Çeşme Otoyolu", ["O-32"], (38.1, 26.1, 38.6, 27.2), "kgm"),
    ("7-", "izmir_aydin", "İzmir–Aydın Otoyolu", ["O-31"], (37.6, 26.9, 38.6, 28.0), "kgm"),
    ("8-", "cukurova_adana_gaziantep", "Çukurova Otoyolu (Adana–Gaziantep)", ["O-52", "O-53"], (36.4, 35.2, 37.5, 37.5), "kgm"),
    ("9-", "cukurova_gaziantep_urfa", "Çukurova Otoyolu (Gaziantep–Şanlıurfa)", ["O-54"], (36.9, 37.3, 37.4, 38.9), "kgm"),
    ("11-", "avrupa", "Avrupa Otoyolu", ["O-3"], (40.8, 26.4, 41.9, 29.0), "kgm"),
    ("12-", "gebze_izmir", "İstanbul–İzmir Otoyolu", ["O-5"], (38.4, 27.0, 40.9, 29.6), "yid"),
    ("13-", "kuzey_cevre", "Kuzey Marmara (YSS ve Kuzey Çevre)", ["O-7"], (40.8, 28.5, 41.4, 29.6), "yid"),
    ("14-", "kmo_avrupa", "Kuzey Marmara (Kınalı–Odayeri)", ["O-7"], (40.9, 27.9, 41.4, 28.9), "yid"),
    ("15-", "kmo_anadolu", "Kuzey Marmara (Kurnaköy–Akyazı)", ["O-7"], (40.6, 29.2, 41.1, 30.6), "yid"),
    ("16-", "menemen_candarli", "Menemen–Aliağa–Çandarlı Otoyolu", ["O-33"], (38.4, 26.5, 39.2, 27.3), "yid"),
    ("17-", "ankara_nigde", "Ankara–Niğde Otoyolu", ["O-21"], (37.8, 32.7, 40.0, 35.0), "yid"),
    ("18-", "malkara_canakkale", "Malkara–Çanakkale Otoyolu", ["O-6"], (40.2, 26.3, 41.0, 27.2), "yid"),
]
# Ücreti tabloya dahil olan köprüler (istasyon adı → gecisler.json kalemi): uygulama çift saymasın
KOPRULER = [("osmangazi", "osmangazi"), ("canakkale", "canakkale1915"), ("1915", "canakkale1915")]


def norm(s):
    s = s.replace("I", "ı").replace("İ", "i").lower()
    s = unicodedata.normalize("NFD", s)
    s = "".join(c for c in s if unicodedata.category(c) != "Mn").replace("ı", "i")
    return re.sub(r"\s+", " ", s).strip()


def cekirdek(ad):
    """Gişe adının ayırt edici kelimeleri: 'KINALI (G11)' → ['kinali']"""
    s = norm(ad)
    s = re.sub(r"\(.*?\)", " ", s)
    s = re.sub(r"\bg-?\d+\b", " ", s)
    s = re.sub(r"\b(alin|gisesi|giseleri|gise|kavsagi|kavsak|giris|cikis|hgs|org\.?|san\.?|osb|yonu|istasyonu)\b", " ", s)
    s = re.sub(r"[^a-z0-9 ]", " ", s)
    return [k for k in s.split() if len(k) > 1 and not k.isdigit()]


def kopru(ad):
    n = norm(ad)
    for anahtar, kalem in KOPRULER:
        if anahtar in n and "kopru" in n:
            return kalem
    return None


def tablo_olustur(dosya, tur):
    if tur == "kgm":
        tablolar = kgm_oku(dosya)
        if not tablolar:
            return None
        t = max(tablolar, key=lambda x: len(x["istasyonlar"]))
        adlar = t["istasyonlar"]; n = len(adlar)
        m = [[None] * n for _ in range(n)]
        for j, satir in enumerate(t["satirlar"]):
            for i in range(j):
                if i < len(satir) - 1:
                    m[i][j] = m[j][i] = satir[i]
        return [(adlar, m)]
    out = []
    for t in yid_oku(dosya):
        adlar = t["cikislar"]; n = len(adlar)
        m = [[None] * n for _ in range(n)]
        girisler = list(t["girisler"].items())
        for gi, (gad, degerler) in enumerate(girisler):
            # giriş adını çıkış listesindeki karşılığıyla eşle (önce isim, olmazsa sıra)
            gk = cekirdek(gad)
            aday = [i for i, a in enumerate(adlar) if gk and cekirdek(a)[:1] == gk[:1]]
            if len(aday) > 1:
                aday = [i for i in aday if cekirdek(adlar[i]) == gk] or aday[:1]
            i = aday[0] if aday else (gi if gi < n else None)
            if i is None:
                continue
            for j, v in enumerate(degerler[:n]):
                if j != i and v:
                    m[i][j] = v
        out.append((adlar, m))
    return out


def overpass_adaylar(kutu):
    g, b, k, d = kutu
    q = f"""[out:json][timeout:60];
(
  node["barrier"="toll_booth"]({g},{b},{k},{d});
  way["barrier"="toll_booth"]({g},{b},{k},{d});
  node["highway"="toll_gantry"]({g},{b},{k},{d});
  node["highway"="motorway_junction"]["name"]({g},{b},{k},{d});
);
out center tags;"""
    for deneme in range(3):
        try:
            r = requests.post("https://overpass-api.de/api/interpreter", data={"data": q}, headers=BASLIK, timeout=120)
            if r.status_code == 200:
                sonuc = []
                for e in r.json().get("elements", []):
                    t = e.get("tags", {})
                    ad = t.get("name") or t.get("name:tr") or t.get("description") or ""
                    lat = e.get("lat") or (e.get("center") or {}).get("lat")
                    lon = e.get("lon") or (e.get("center") or {}).get("lon")
                    if ad and lat and lon:
                        oncelik = 2 if t.get("barrier") == "toll_booth" else 1 if t.get("highway") == "toll_gantry" else 0
                        sonuc.append((ad, lat, lon, oncelik))
                return sonuc
        except Exception as e:
            print("overpass hata:", e)
        time.sleep(10 * (deneme + 1))
    return []


def photon(ad, kutu):
    g, b, k, d = kutu
    temiz = re.sub(r"\(.*?\)|\bG-?\d+\b", " ", ad)
    parantez = re.findall(r"\((.*?)\)", ad)
    adlar = [temiz.strip()] + [p.strip() for p in parantez if p.strip()]
    sorgular = []
    for x in adlar:
        sorgular += [f"{x} gişeleri", f"{x} gişesi", f"{x} otoyol kavşağı", f"{x} kavşağı", x]
    for q in sorgular:
        try:
            r = requests.get("https://photon.komoot.io/api/", params={"q": q, "limit": 8, "bbox": f"{b},{g},{d},{k}"},
                             headers=BASLIK, timeout=30)
            adaylar = []
            for f in r.json().get("features", []):
                lon, lat = f["geometry"]["coordinates"]
                if not (g <= lat <= k and b <= lon <= d):
                    continue
                p = f.get("properties", {})
                tur = (p.get("osm_key", ""), p.get("osm_value", ""))
                oncelik = 3 if tur[1] in ("toll_booth", "toll_gantry") else 2 if tur[1] == "motorway_junction" else \
                    1 if tur[0] == "highway" else 0
                adaylar.append((oncelik, lat, lon))
            if adaylar:
                adaylar.sort(key=lambda x: -x[0])
                # sade ad sorgusunda (son sorgu) sadece yol/gişe sonuçlarını kabul et
                if q == adlar[-1] and adaylar[0][0] == 0:
                    continue
                print(f"  photon: {ad} <- '{q}'", flush=True)
                return adaylar[0][1], adaylar[0][2]
        except Exception as e:
            print("photon hata:", e, flush=True)
        time.sleep(1)
    return None


def konum_bul(ad, adaylar, kutu):
    ck = cekirdek(ad)
    if not ck:
        return None
    en_iyi = None
    for (aad, lat, lon, onc) in adaylar:
        ack = cekirdek(aad)
        ortak = len(set(ck) & set(ack))
        if ortak == 0:
            continue
        puan = ortak * 10 + onc - abs(len(ack) - len(ck))
        if en_iyi is None or puan > en_iyi[0]:
            en_iyi = (puan, lat, lon)
    if en_iyi:
        return en_iyi[1], en_iyi[2]
    return photon(ad, kutu)


def mesafe_km(a, b):
    import math
    p1, p2 = math.radians(a[0]), math.radians(b[0])
    dp = p2 - p1; dl = math.radians(b[1] - a[1])
    return 2 * 6371 * math.asin(math.sqrt(math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2))


def dogrula(istasyonlar, sinir_km=60):
    """Şüpheli konumları siler: tablodaki komşularından (yol sırası) çok uzak olanlar ve
    komşusu olmayan başka bir gişeyle aynı noktaya düşenler. Yanlış konum yerine tahmin daha iyidir."""
    n = len(istasyonlar)
    nokta = lambda i: (istasyonlar[i]["lat"], istasyonlar[i]["lon"]) if istasyonlar[i]["lat"] is not None else None
    silinecek = set()
    for i in range(n):
        p = nokta(i)
        if p is None:
            continue
        # aynı nokta: yalnız yan yana gişelerde (ör. aynı kavşağın iki yönü) kabul
        for j in range(n):
            q = nokta(j)
            if j != i and q and abs(j - i) > 1 and mesafe_km(p, q) < 0.3:
                silinecek.add(i)
        komsular = [nokta(j) for j in (i - 1, i + 1) if 0 <= j < n and nokta(j)]
        if komsular and min(mesafe_km(p, q) for q in komsular) > sinir_km:
            silinecek.add(i)
    for i in silinecek:
        print("  şüpheli konum silindi:", istasyonlar[i]["ad"], flush=True)
        istasyonlar[i]["lat"] = None; istasyonlar[i]["lon"] = None
    return istasyonlar


# Elle kontrol edilip yanlış bulunan otomatik eşleşmeler: bunlara konum verilmez (tahmin kullanılır)
YANLIS_ESLESME = {("kuzey_cevre", "Ağaçlı"), ("avrupa", "KÜÇÜKILIÇLI"), ("izmir_aydin", "TAHTALIÇAY (HAVALİMANI)")}


def main(konumsuz=False):
    try:
        eski = json.load(open("gise.json", encoding="utf-8"))
    except Exception:
        eski = {"otoyollar": []}
    eski_konum = {}
    for o in eski.get("otoyollar", []):
        for s in o["istasyonlar"]:
            if s.get("lat") is not None:
                eski_konum[(o["id"], s["ad"])] = (s["lat"], s["lon"])

    dosyalar = sorted(os.listdir("kgm/metin"))
    otoyollar = []
    for onek, oid, ad, refler, kutu, tur in OTOYOLLAR:
        dosya = next((f for f in dosyalar if f.startswith(onek)), None)
        if not dosya:
            continue
        tablolar = tablo_olustur(os.path.join("kgm/metin", dosya), tur) or []
        adaylar = None
        for ti, (adlar, m) in enumerate(tablolar):
            kid = oid if len(tablolar) == 1 else f"{oid}_{ti + 1}"
            istasyonlar = []
            for a in adlar:
                konum = eski_konum.get((kid, a))
                if (kid, a) in YANLIS_ESLESME:
                    konum = None
                elif konum is None and not konumsuz:
                    if adaylar is None:
                        adaylar = overpass_adaylar(kutu)
                        print(ad, len(adaylar), "gişe/kavşak adayı", flush=True)
                        time.sleep(2)
                    konum = konum_bul(a, adaylar, kutu)
                    time.sleep(1)
                if konum is None:
                    print("  bulunamadı:", a, flush=True)
                istasyonlar.append({"ad": a, "lat": konum[0] if konum else None, "lon": konum[1] if konum else None,
                                    **({"kopru": kopru(a)} if kopru(a) else {})})
            for st in istasyonlar:
                if (kid, st["ad"]) in YANLIS_ESLESME:
                    st["lat"] = None; st["lon"] = None
            istasyonlar = dogrula(istasyonlar)
            bulunan = sum(1 for s in istasyonlar if s["lat"] is not None)
            print(f"{kid}: {len(adlar)} gişe, konumu bulunan {bulunan}", flush=True)
            otoyollar.append({"id": kid, "ad": ad, "refler": refler, "istasyonlar": istasyonlar, "ucret": m})

    veri = {"surum": 1, "kaynak": "KGM resmi tarifeleri (1. sınıf); gişe konumları OpenStreetMap",
            "guncelleme": time.strftime("%d.%m.%Y"), "otoyollar": otoyollar}
    json.dump(veri, open("gise.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print("gise.json yazıldı:", len(otoyollar), "otoyol")


if __name__ == "__main__":
    main(konumsuz="--konumsuz" in sys.argv)
