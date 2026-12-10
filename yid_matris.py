"""Özel işletmeli (YİD) otoyolların giriş × çıkış tablolarını (pdfplumber tablo metni) okur."""
import re, sys, unicodedata
def norm(s):
    s = s.replace('I', 'ı').replace('İ', 'i').lower()
    s = unicodedata.normalize('NFD', s)
    s = ''.join(c for c in s if unicodedata.category(c) != 'Mn').replace('ı', 'i')
    return re.sub(r'\s+', ' ', s).strip()
def sayi(c):
    t = c.replace('₺', '').replace(' ', '').replace('​', '')
    if not re.fullmatch(r'\d{1,3}(\.\d{3})*,\d{2}|\d+,\d{2}', t): return None
    return float(t.replace('.', '').replace(',', '.'))
def temiz_ad(s):
    s = re.sub(r'\s+', ' ', s.replace('\n', ' ')).strip()
    return s
def oku(dosya):
    metin = open(dosya, encoding='utf-8').read().split('===== TABLOLAR =====')[1]
    tablolar = []
    for parca in metin.split('\n-----\n'):
        satirlar = [[c.strip() for c in l.split('|')] for l in parca.splitlines() if '|' in l]
        if not satirlar: continue
        # başlık: "sınıf" hücresi olan ilk satır
        hi = next((i for i, r in enumerate(satirlar) if any(norm(c) == 'sinif' for c in r)), None)
        if hi is None: continue
        bas = satirlar[hi]
        si = next(i for i, c in enumerate(bas) if norm(c) == 'sinif')
        adlar = [temiz_ad(c) for c in bas[si+1:]]
        if sum(1 for a in adlar if a and 'cikis' not in norm(a)) < 2 and hi + 1 < len(satirlar):
            adlar = [temiz_ad(c) for c in satirlar[hi+1][si+1:]]
            veri = satirlar[hi+2:]
        else:
            veri = satirlar[hi+1:]
        adlar = [a for a in adlar]
        girisler = {}  # giris adı -> değerler (1. sınıf)
        bekleyen_ad = None; grup_degerleri = None; grup_ad = None
        def bitir():
            if grup_degerleri is not None and grup_ad:
                girisler[grup_ad] = grup_degerleri
        for r in veri:
            r = r + [''] * (len(bas) - len(r))
            sinif = r[si].strip() if si < len(r) else ''
            # ad: sınıf sütunundan önceki son dolu hücre (sol kenardaki dikey "GİRİŞ GİŞELERİ" yazısı hariç)
            ad = ''
            for c in r[:si][::-1]:
                c2 = temiz_ad(c)
                if c2 and 'giris' not in norm(c2.replace(' ', '')) and 'iresesig' not in norm(c2.replace(' ', '')) and 'irelesig' not in norm(c2.replace(' ', '')):
                    ad = c2; break
            if sinif == '1':
                bitir()
                grup_degerleri = [sayi(c) for c in r[si+1:si+1+len(adlar)]]
                grup_ad = ad or bekleyen_ad
                bekleyen_ad = None
            elif sinif == '' and ad:
                bitir(); grup_degerleri = None; grup_ad = None
                bekleyen_ad = ad
            elif ad and grup_degerleri is not None and not grup_ad:
                grup_ad = ad
        bitir()
        if girisler: tablolar.append({'cikislar': adlar, 'girisler': girisler})
    return tablolar
if __name__ == '__main__':
    for t in oku(sys.argv[1]):
        print('ÇIKIŞLAR:', t['cikislar'])
        for g, v in t['girisler'].items(): print('  ', g[:35].ljust(35), v)
