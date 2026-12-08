"""Yol Masrafı uygulaması için il bazında güncel pompa fiyatlarını toplar.

1. kaynak: Opet (resmi olmayan web servisi, il bazında)
2. kaynak (yedek): Hemen Hesap il fiyat tablosu (CC BY 4.0, kaynak: hemenhesap.com)
Sonuç fiyatlar.json dosyasına yazılır. İki kaynak da çalışmazsa eski dosya korunur.
"""
import json, re, statistics, sys, html, datetime, pathlib
import urllib.request

CIKTI = pathlib.Path(__file__).with_name("fiyatlar.json")
OPET = "https://api.opet.com.tr/api/fuelprices"
OPET_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36",
    "Origin": "https://www.opet.com.tr",
    "Channel": "Web",
    "Accept-Language": "tr-TR",
}
HEMEN = "https://www.hemenhesap.com/arastirma/iller-arasi-akaryakit-fiyatlari-2026"


def get(url, headers=None, timeout=25):
    req = urllib.request.Request(url, headers=headers or {"User-Agent": OPET_HEADERS["User-Agent"]})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def tr_kucuk(s):
    return s.replace("I", "ı").replace("İ", "i").lower().strip()


def urun_turu(ad):
    a = tr_kucuk(ad)
    if any(k in a for k in ("gazyağı", "kalorifer", "fuel oil", "yakıt nafta")):
        return None
    if "otogaz" in a or "lpg" in a:
        return "lpg"
    if "motorin" in a or "diesel" in a or "dizel" in a:
        return "motorin"
    if "kurşunsuz" in a or "benzin" in a:
        return "benzin"
    return None


def opet():
    iller = json.loads(get(f"{OPET}/provinces", OPET_HEADERS))
    sonuc = {}
    for il in iller:
        kod = str(il["code"]).lstrip("0")
        try:
            veri = json.loads(get(f"{OPET}/prices?ProvinceCode={kod}&IncludeAllProducts=true", OPET_HEADERS))
        except Exception as e:  # tek ilin hatası tümünü bozmasın
            print("Opet hata", kod, e, file=sys.stderr)
            continue
        toplu = {"benzin": [], "motorin": [], "lpg": []}
        for ilce in veri or []:
            # Her ilçede her tür için en ucuz (standart) ürünü al
            enucuz = {}
            for p in ilce.get("prices", []):
                t = urun_turu(p.get("productName", ""))
                m = p.get("amount")
                if t and isinstance(m, (int, float)) and m > 0:
                    enucuz[t] = min(m, enucuz.get(t, m))
            for t, m in enucuz.items():
                toplu[t].append(m)
        fiyat = {t: round(statistics.median(v), 2) for t, v in toplu.items() if v}
        if fiyat:
            sonuc[kod] = {"ad": il["name"], **fiyat}
    return sonuc


PLAKA = ["Adana","Adıyaman","Afyonkarahisar","Ağrı","Amasya","Ankara","Antalya","Artvin","Aydın","Balıkesir",
"Bilecik","Bingöl","Bitlis","Bolu","Burdur","Bursa","Çanakkale","Çankırı","Çorum","Denizli","Diyarbakır","Edirne",
"Elazığ","Erzincan","Erzurum","Eskişehir","Gaziantep","Giresun","Gümüşhane","Hakkari","Hatay","Isparta","Mersin",
"İstanbul","İzmir","Kars","Kastamonu","Kayseri","Kırklareli","Kırşehir","Kocaeli","Konya","Kütahya","Malatya",
"Manisa","Kahramanmaraş","Mardin","Muğla","Muş","Nevşehir","Niğde","Ordu","Rize","Sakarya","Samsun","Siirt","Sinop",
"Sivas","Tekirdağ","Tokat","Trabzon","Tunceli","Şanlıurfa","Uşak","Van","Yozgat","Zonguldak","Aksaray","Bayburt",
"Karaman","Kırıkkale","Batman","Şırnak","Bartın","Ardahan","Iğdır","Yalova","Karabük","Kilis","Osmaniye","Düzce"]
AD2KOD = {tr_kucuk(a): str(i + 1) for i, a in enumerate(PLAKA)}


def sayi(s):
    s = s.strip().replace(".", "").replace(",", ".") if "," in s else s.strip()
    try:
        return float(s)
    except ValueError:
        return None


def hemenhesap():
    sayfa = get(HEMEN)
    sonuc = {}
    for satir in re.findall(r"<tr[^>]*>(.*?)</tr>", sayfa, re.S | re.I):
        hucre = [html.unescape(re.sub(r"<[^>]+>", "", h)).strip()
                 for h in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", satir, re.S | re.I)]
        if len(hucre) < 4:
            continue
        kod = AD2KOD.get(tr_kucuk(hucre[0]))
        b, m, l = (sayi(x) for x in hucre[1:4])
        if kod and b and m:
            sonuc[kod] = {"ad": PLAKA[int(kod) - 1], "benzin": b, "motorin": m, **({"lpg": l} if l else {})}
    return sonuc


def main():
    iller, kaynak = {}, None
    try:
        iller = opet()
        kaynak = "Opet"
    except Exception as e:
        print("Opet tamamen başarısız:", e, file=sys.stderr)
    # Eksik il ya da eksik yakıt (Opet LPG vermiyor) varsa yedek kaynakla tamamla
    if len(iller) < 81 or any("lpg" not in v for v in iller.values()):
        try:
            yedek = hemenhesap()
            kullanildi = False
            for k, v in yedek.items():
                for kk in ([k, "934"] if k == "34" else [k]):  # İstanbul iki yaka
                    if kk not in iller:
                        if kk == "934":
                            continue
                        iller[kk] = dict(v); kullanildi = True
                    else:
                        for t in ("benzin", "motorin", "lpg"):
                            if t not in iller[kk] and t in v:
                                iller[kk][t] = v[t]; kullanildi = True
            if kullanildi:
                kaynak = (kaynak + " + " if kaynak else "") + "Hemen Hesap (CC BY 4.0, hemenhesap.com)"
        except Exception as e:
            print("Hemen Hesap başarısız:", e, file=sys.stderr)
    for v in iller.values():  # "KOCAELİ" -> "Kocaeli"
        v["ad"] = " ".join(w[:1] + w[1:].replace("I", "ı").replace("İ", "i").lower() for w in v["ad"].split())
    if not iller:
        print("Hiç veri yok, eski dosya korunuyor.", file=sys.stderr)
        sys.exit(0)
    veri = {
        "guncelleme": datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=3))).strftime("%Y-%m-%d %H:%M"),
        "kaynak": kaynak,
        "iller": dict(sorted(iller.items(), key=lambda x: int(x[0]))),
    }
    CIKTI.write_text(json.dumps(veri, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(iller)} il yazıldı ({kaynak})")


if __name__ == "__main__":
    main()
