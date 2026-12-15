"""
Fon Radari - resmi kaynaklardaki tarih degisikliklerini otomatik isleme.

Neden?
Bir cagrinin suresi uzatildiginda (or. 1832 2026-3: kapanis 04.01.2027 -> 11.01.2027)
kurum cogu zaman yalnizca cagri belgesini/cagri sayfasini gunceller. Eskiden izleme
yalnizca "sayfa degisti, yeniden teyit gerekli" diye isaretleyip insan bekliyordu;
uzatma bir hafta sitede eski tarihle kaldi. Bu modul tarihi kendisi gunceller.

Nasil (yanlis tarihe karismamak icin "capa" yontemi):
1. Kaydin her tarih alani (basvuru_bitis, ara_tarihler[*]) resmi kaynaktaki bir
   tarihe baglanir: kaynak metinde tam olarak kayittaki tarih gecen ve hemen
   onundeki etiket metni ("...cagrikapanistarihi***", "...onkayiticinsontarih")
   o kaynakta TEK olan yer bulunur. Bu (kaynak, etiket) ciftine "capa" denir.
   Capa yalnizca kayittaki tarih kaynakta bire bir gectiginde kurulur; yani
   ilk baglanti insan teyidine dayanir.
2. Sonraki kontrollerde ayni kaynakta ayni etiketin yanindaki tarih okunur.
   Tarih degismisse kayit otomatik guncellenir, eski/yeni deger, kaynak ve
   alinti dogrulama.otomatik_guncellemeler listesine yazilir; sitede kartta
   "otomatik guncellendi" uyarisi gorunur.
3. Etiket kaynakta birden fazla kez geciyor ya da artik bulunamiyorsa hicbir
   sey degistirilmez, insan teyidi istenir.
"""
import re
from datetime import date

AY_UZUN = ["ocak", "subat", "mart", "nisan", "mayis", "haziran", "temmuz", "agustos", "eylul", "ekim", "kasim", "aralik"]
AY_KISA = ["oca", "sub", "mar", "nis", "may", "haz", "tem", "agu", "eyl", "eki", "kas", "ara"]
AY_EN = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"]
AY_NO = {}
for _liste in (AY_KISA, AY_EN, AY_UZUN):  # uzun adlar en son: ayni anahtar varsa onlar kalir
    for _i, _a in enumerate(_liste):
        AY_NO[_a] = _i + 1
_AY_DESEN = "|".join(sorted(AY_NO, key=len, reverse=True))

# Bosluklari kaldirilmis, Turkce-katlanmis metinde tarih
TARIH = re.compile(
    r"(?<!\d)(\d{1,2})(%s)(20\d\d)(?!\d)|(?<!\d)(\d{1,2})[./](\d{1,2})[./](20\d\d)(?!\d)" % _AY_DESEN
)
ETIKET_UZUNLUK = 28


def katla(s):
    s = s.replace("İ", "i").replace("I", "ı").lower()
    s = s.translate(str.maketrans("ıişğüöçâî", "iisguocai"))
    return re.sub(r"\s+", "", s)


def _iso(m):
    try:
        if m.group(1):
            g, a, y = int(m.group(1)), AY_NO[m.group(2)], int(m.group(3))
        else:
            g, a, y = int(m.group(4)), int(m.group(5)), int(m.group(6))
        return date(y, a, g).isoformat()
    except (ValueError, KeyError):
        return None


def _katla_eslem(metin):
    """katla() ile ayni sonucu verir; ek olarak her karakterin orijinal metindeki konumu."""
    parca, konum = [], []
    for i, ch in enumerate(metin):
        if ch.isspace():
            continue
        for c in katla(ch):
            parca.append(c)
            konum.append(i)
    return "".join(parca), konum


def tarihleri_cikar(metin):
    """Metindeki tarihleri [(iso, etiket, alinti)] olarak dondurur.
    etiket: tarihin hemen onundeki metin (rakamlar ve diger tarihler atilmis).
    alinti: orijinal metinden okunabilir kesit."""
    k, konum = _katla_eslem(metin)
    sonuc = []
    for m in TARIH.finditer(k):
        iso = _iso(m)
        if not iso:
            continue
        onu = k[max(0, m.start() - 90):m.start()]
        onu = TARIH.sub("#", onu)
        onu = re.sub(r"\d", "", onu)
        etiket = onu[-ETIKET_UZUNLUK:]
        bas = konum[max(0, m.start() - 60)]
        son = konum[min(len(konum) - 1, m.end() + 10)]
        alinti = "…" + re.sub(r"\s+", " ", metin[bas:son + 1]).strip() + "…"
        sonuc.append((iso, etiket, alinti))
    return sonuc


def _alanlar(call):
    """[(alan_anahtari, gorunen_ad, deger)]"""
    out = []
    if call.get("basvuru_bitis"):
        out.append(("basvuru_bitis", "Son başvuru tarihi", call["basvuru_bitis"][:10]))
    for at in call.get("ara_tarihler") or []:
        if at.get("ad") and at.get("tarih"):
            out.append(("ara:" + at["ad"], at["ad"], at["tarih"][:10]))
    return out


def isle(call, kaynaklar, onceki_capalar):
    """
    kaynaklar: [(url, metin)] - bu kontrolde okunabilen resmi kaynaklar
    onceki_capalar: {alan: {url, etiket, deger}}
    Dondurur: (capalar, degisiklikler, bulgular)
      degisiklikler: [{alan, ad, eski, yeni, kaynak, alinti}]
    """
    okunan = {}
    for url, metin in kaynaklar:
        if metin:
            okunan[url] = tarihleri_cikar(metin)
    capalar, degisiklikler, bulgular = {}, [], []
    for alan, ad, deger in _alanlar(call):
        capa = (onceki_capalar or {}).get(alan)
        if capa and capa.get("url") in okunan:
            eslesen = {iso for iso, et, _ in okunan[capa["url"]] if et == capa["etiket"]}
            if len(eslesen) == 1:
                yeni = eslesen.pop()
                capalar[alan] = dict(capa, deger=yeni)
                if yeni != deger:
                    alinti = next(a for iso, et, a in okunan[capa["url"]] if et == capa["etiket"])
                    degisiklikler.append({"alan": alan, "ad": ad, "eski": deger, "yeni": yeni,
                                          "kaynak": capa["url"], "alinti": alinti})
                continue
            if len(eslesen) > 1:
                bulgular.append("%s: izlenen etiket kaynakta birden fazla tarihle geçiyor, otomatik güncellenmedi" % ad)
            else:
                bulgular.append("%s: izlenen tarih kaynakta artık bulunamadı (belge değişmiş olabilir)" % ad)
            capalar[alan] = capa
            continue
        if capa:  # kaynak bu kontrolde okunamadi: capayi koru
            capalar[alan] = capa
            continue
        # Capa yok: kayittaki tarihin kaynakta tek bir etiketle gectigi yeri bul
        for url, tarihler in okunan.items():
            etiket_sayisi = {}
            for iso, et, _ in tarihler:
                etiket_sayisi[et] = etiket_sayisi.get(et, 0) + 1
            adaylar = [et for iso, et, _ in tarihler if iso == deger and etiket_sayisi[et] == 1 and len(et) >= 8]
            if len(adaylar) == 1:
                capalar[alan] = {"url": url, "etiket": adaylar[0], "deger": deger}
                break
    return capalar, degisiklikler, bulgular


def kayda_uygula(call, degisiklikler, bugun_iso):
    for d in degisiklikler:
        if d["alan"] == "basvuru_bitis":
            call["basvuru_bitis"] = d["yeni"] + call["basvuru_bitis"][10:]
        else:
            ad = d["alan"][4:]
            for at in call.get("ara_tarihler") or []:
                if at.get("ad") == ad:
                    at["tarih"] = d["yeni"] + at["tarih"][10:]
    # notlar metnine dokunulmaz: "ilk belgede kapanis 4 Ocak idi" gibi gecmis cumleleri
    # de degistirip yanlis bilgi uretebiliyordu. Sitede notlarin ustunde degisen tarihler gosterilir.
    dg = call.setdefault("dogrulama", {})
    dg.setdefault("otomatik_guncellemeler", []).extend(
        {"tarih": bugun_iso, "alan": d["ad"], "eski": d["eski"], "yeni": d["yeni"],
         "kaynak": d["kaynak"], "alinti": d["alinti"]} for d in degisiklikler)
