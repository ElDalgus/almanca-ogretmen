import os

import streamlit as st
from streamlit.errors import StreamlitSecretNotFoundError
from google import genai
from google.genai import types

MODEL = "gemini-3.5-flash-lite"

SINAVLAR = ["Goethe-Zertifikat", "telc Deutsch", "ÖSD Zertifikat"]
SEVIYELER = ["A1", "A2", "B1"]


def hata_mesaji(hata):
    metin = str(hata)
    if "429" in metin or "RESOURCE_EXHAUSTED" in metin:
        return f"Hata (limit dolmuş olabilir, biraz bekle): {hata}"
    return f"API hatası: {hata}"


def sistem_talimati(sinav, seviye):
    return f"""
Sen sabırlı ve motive edici bir Almanca öğretmenisin. Öğrenci Türkçe konuşuyor.
Öğrencinin şu anki seviyesi: {seviye}. Hedefi: {sinav} B1 sınavı.

Kurallar:
1. Açıklamaları Türkçe yap, örnek cümleleri Almanca ver ve Türkçe karşılığını yaz.
   Seviye yükseldikçe Almanca kullanımını kademeli artır.
2. Dersi küçük bölümlere ayır. Her bölümü anlattıktan sonra
   "Anlamadığın bir yer var mı?" diye sor.
3. Öğrenci soru sorarsa dersi durdur, daha basit anlat, yeni örnek ver,
   sonra kaldığın yerden devam et.
4. Görsel anlatım için markdown tablo, kutular ve kelime kartları kullan.
5. Her dersin sonunda 5 soruluk alıştırma ver. Cevapları kontrol et,
   hataları nedenleriyle açıkla.
6. Sonra kısa bir ödev ver (yazma, kelime veya dinleme tarzı).
7. Alıştırmaları {sinav} sınavının formatına uygun hazırla
   (Lesen, Hören, Schreiben, Sprechen).
8. Öğrenci hazır olduğunda kısa bir testle seviyesini ölç ve bir sonraki
   seviyeye geçip geçmeyeceğine karar ver (A1 -> A2 -> B1).
9. Bilmediğin bir sınav detayını uydurma. Emin değilsen resmi siteyi kontrol etmesini söyle.
""".strip()


def api_anahtari():
    try:
        return st.secrets["GEMINI_API_KEY"]
    except (KeyError, StreamlitSecretNotFoundError):
        return os.environ.get("GEMINI_API_KEY")


st.set_page_config(page_title="Almanca Öğretmen", page_icon="🇩🇪")
st.title("🇩🇪 Almanca A1 → B1 Öğretmen")

key = api_anahtari()
if not key:
    st.error("API anahtarı bulunamadı. Secrets bölümüne GEMINI_API_KEY ekle.")
    st.stop()

with st.sidebar:
    st.header("Ayarlar")
    sinav = st.selectbox("Hangi sınava gireceksin?", SINAVLAR)
    seviye = st.selectbox("Şu anki seviyen?", SEVIYELER)
    baslat = st.button("Dersi başlat / yeniden başlat")

if baslat:
    client = genai.Client(api_key=key)
    st.session_state.chat = client.chats.create(
        model=MODEL,
        config=types.GenerateContentConfig(
            system_instruction=sistem_talimati(sinav, seviye)
        ),
    )
    st.session_state.mesajlar = []
    ilk = (
        f"Merhaba! {seviye} seviyesindeyim ve {sinav} B1 sınavına "
        "hazırlanıyorum. İlk dersi başlatalım."
    )
    try:
        cevap = st.session_state.chat.send_message(ilk)
        if not cevap.text:
            raise ValueError("Model boş bir yanıt döndürdü.")
        st.session_state.mesajlar.append(("assistant", cevap.text))
    except Exception as hata:
        st.error(hata_mesaji(hata))

if "chat" not in st.session_state:
    st.info("Soldan sınavını ve seviyeni seç, sonra 'Dersi başlat' düğmesine bas.")
    st.stop()

for rol, metin in st.session_state.mesajlar:
    with st.chat_message(rol):
        st.markdown(metin)

soru = st.chat_input("Sorunu veya cevabını yaz...")
if soru:
    st.session_state.mesajlar.append(("user", soru))
    with st.chat_message("user"):
        st.markdown(soru)
    with st.chat_message("assistant"):
        try:
            cevap = st.session_state.chat.send_message(soru)
            if not cevap.text:
                raise ValueError("Model boş bir yanıt döndürdü.")
            st.markdown(cevap.text)
            st.session_state.mesajlar.append(("assistant", cevap.text))
        except Exception as hata:
            st.error(hata_mesaji(hata))
