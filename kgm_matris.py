"""KGM merdiven biçimli tarife metinlerinden istasyon listesi + 1. sınıf ücret matrisi çıkarır.
Satır j: önceki istasyonlardan (0..j-1) j'ye ücretler + en sonda istasyonun kendi (dönüş) ücreti."""
import re, json, sys
SAYI = r'\d{1,3}(?:\.\d{3})*,\d{2}'
SATIR1 = re.compile(r'^(.*?)(?:^|\s)1 ((?:' + SAYI + r' ?)+)$')
def tl(x): return float(x.replace('.', '').replace(',', '.'))
def temiz(s):
    s = re.sub(r'[\d\.,]+ km', '', s)
    s = re.sub(r'\s+', ' ', s).strip(' -')
    return s
def oku(dosya):
    satirlar = open(dosya, encoding='utf-8').read().split('===== TABLOLAR')[0].splitlines()
    tablolar = []; cur = None
    for i, l in enumerate(satirlar):
        m = SATIR1.match(l.strip())
        if not m: continue
        vals = [tl(v) for v in m.group(2).split()]
        on = temiz(m.group(1))
        onceki = satirlar[i-1] if i > 0 else ''
        ad = temiz(onceki) if 'km' in onceki or not on else ''
        ad = (ad + ' ' + on).strip() if on else ad
        if not ad: ad = temiz(onceki)
        n = len(vals)
        if cur is None or n != len(cur['istasyonlar']) + 1:
            if n == 1:
                cur = {'istasyonlar': [], 'satirlar': []}; tablolar.append(cur)
            else:
                continue  # beklenmedik; atla
        cur['istasyonlar'].append(ad); cur['satirlar'].append(vals)
    return tablolar
if __name__ == '__main__':
    for t in oku(sys.argv[1]):
        print(len(t['istasyonlar']), 'istasyon')
        for a, v in zip(t['istasyonlar'], t['satirlar']): print('  ', a[:40].ljust(40), v[0], v[-1], len(v))
