"""KGM'nin resmi köprü/otoyol tarife PDF'lerini indirir, metne çevirir.

- kgm/metin/<dosya>.txt : PDF'in metin hali (kontrol ve elle güncelleme için)
- kgm/durum.json        : her PDF'in özeti (hash); tarife değişince fark edilir
- gecisler.json         : uygulamanın okuduğu dosya; tek tablolu köprülerin
                          1. sınıf ücreti PDF'ten otomatik güncellenir.
Bir şey okunamazsa eski değerler korunur.
"""
import hashlib, json, os, re, sys, datetime
import requests, pdfplumber

SITE = "https://www.kgm.gov.tr"
SAYFA = SITE + "/Sayfalar/KGM/SiteTr/Otoyollar/UcretlerYeni.aspx"
BASLIK = {"User-Agent": "Mozilla/5.0 (YolMasrafi fiyat botu)"}

# gecisler.json içindeki kalem kimliği -> PDF adında geçen parça
# (sadece tek tablolu, 1. sınıf ücreti tek satır olan köprüler)
OTOMATIK = {
    "fsm_15temmuz": "15Temmuz-FSM",
    "osmangazi": "Osmangazi",
    "yss": "YSSKoprusu",
    "canakkale1915": "1915Canakkale",
}

os.makedirs("kgm/metin", exist_ok=True)


def tl(s):
    """'1.170,00 ₺' -> 1170.0"""
    s = re.sub(r"[^\d,\.]", "", s)
    if not s:
        return None
    return float(s.replace(".", "").replace(",", "."))


def pdf_listesi():
    html = requests.get(SAYFA, headers=BASLIK, timeout=30).text
    linkler = re.findall(r'href="([^"]+?\.pdf)"', html, re.I)
    return sorted({l for l in linkler if "Gecis_Ucret" in l})


def birinci_sinif(pdf):
    """Tablodaki '1' satırının ücretini döndürür."""
    for sayfa in pdf.pages:
        for tablo in sayfa.extract_tables():
            for satir in tablo:
                hucre = [(c or "").strip() for c in satir]
                if hucre and hucre[0].replace("​", "") == "1" and len(hucre) > 1:
                    # ilk TL biçimli hücre (FSM tablosunda son sütun eski tarife)
                    for c in hucre[1:]:
                        if re.fullmatch(r"\d{1,3}(\.\d{3})*,\d{2}\s*₺?", c.replace("​", "").strip()):
                            return tl(c)
    return None
    return None


def gecerlilik(metin):
    m = re.search(r"\((\d{2}/\d{2}/\d{4})", metin)
    return m.group(1) if m else None


def main():
    try:
        durum = json.load(open("kgm/durum.json", encoding="utf-8"))
    except Exception:
        durum = {"dosyalar": {}}
    try:
        gecisler = json.load(open("gecisler.json", encoding="utf-8"))
    except Exception:
        gecisler = None

    try:
        liste = pdf_listesi()
    except Exception as e:
        print("KGM sayfasi okunamadi:", e)
        sys.exit(0)
    print(len(liste), "PDF bulundu")
    if not liste:
        sys.exit(0)

    degisen = []
    for yol in liste:
        ad = yol.split("/")[-1]
        try:
            veri = requests.get(SITE + yol if yol.startswith("/") else yol,
                                headers=BASLIK, timeout=60).content
        except Exception as e:
            print("indirilemedi", ad, e)
            continue
        ozet = hashlib.sha256(veri).hexdigest()[:16]
        eski = durum["dosyalar"].get(ad, {})
        open("/tmp/k.pdf", "wb").write(veri)
        try:
            with pdfplumber.open("/tmp/k.pdf") as pdf:
                metin = "\n\n".join((p.extract_text() or "") for p in pdf.pages)
                tablolar = []
                for p in pdf.pages:
                    for t in p.extract_tables():
                        tablolar.append("\n".join(" | ".join((c or "").replace("\n", " ") for c in s) for s in t))
                ilk = birinci_sinif(pdf)
        except Exception as e:
            print("PDF okunamadi", ad, e)
            continue
        open(f"kgm/metin/{ad[:-4]}.txt", "w", encoding="utf-8").write(
            metin + "\n\n===== TABLOLAR =====\n\n" + "\n\n-----\n\n".join(tablolar))
        kayit = {"ozet": ozet, "gecerli": gecerlilik(metin), "sinif1": ilk}
        if eski.get("ozet") != ozet:
            degisen.append(ad)
        durum["dosyalar"][ad] = kayit

        if gecisler:
            for kimlik, parca in OTOMATIK.items():
                if parca in ad and ilk:
                    for k in gecisler["kalemler"]:
                        if k["id"] == kimlik and k.get("ucret") != ilk:
                            print(f"{kimlik}: {k.get('ucret')} -> {ilk}")
                            k["ucret"] = ilk
                            if kayit["gecerli"]:
                                k["tarife"] = kayit["gecerli"]

    durum["kontrol"] = datetime.datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")
    durum["son_degisenler"] = degisen
    json.dump(durum, open("kgm/durum.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    if gecisler:
        gecisler["kontrol"] = durum["kontrol"]
        json.dump(gecisler, open("gecisler.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("Degisen PDF'ler:", degisen or "yok")


if __name__ == "__main__":
    main()
