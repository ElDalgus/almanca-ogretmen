import os

import streamlit as st
from streamlit.errors import StreamlitSecretNotFoundError
from google import genai
from google.genai import types

import auth

MODEL = "gemini-3.5-flash-lite"

SINAVLAR = ["Goethe-Zertifikat", "telc Deutsch", "ÖSD Zertifikat"]
SEVIYELER = ["A1", "A2", "B1"]


def get_config(name):
    try:
        value = st.secrets[name]
        if value:
            return str(value)
    except (KeyError, StreamlitSecretNotFoundError, FileNotFoundError):
        pass
    value = os.environ.get(name)
    return value if value else None


def bootstrap_admin():
    auth.init_db()
    admin_username = get_config("ADMIN_USERNAME")
    admin_password = get_config("ADMIN_PASSWORD")
    admin_password_hash = get_config("ADMIN_PASSWORD_HASH")

    if not admin_username and not admin_password and not admin_password_hash:
        if not auth.has_admin():
            return (
                "Admin hesabı henüz yapılandırılmadı. "
                "Streamlit Secrets veya ortam değişkenlerine `ADMIN_USERNAME` ve "
                "`ADMIN_PASSWORD` (veya `ADMIN_PASSWORD_HASH`) ekleyin."
            )
        return None
    if not admin_username:
        return "Secrets ayarlarında `ADMIN_USERNAME` eksik."
    ok_user, user_err = auth.validate_username(admin_username)
    if not ok_user:
        return f"`ADMIN_USERNAME` geçersiz: {user_err}"
    if admin_password_hash and not auth.is_valid_password_hash(admin_password_hash):
        return (
            "`ADMIN_PASSWORD_HASH` geçerli bir `pbkdf2_sha256$...` hash değil. "
            "Düz şifre kullanıyorsanız anahtar adı `ADMIN_PASSWORD` olmalıdır."
        )
    if not admin_password and not admin_password_hash:
        return (
            "Secrets ayarlarında `ADMIN_PASSWORD` (veya `ADMIN_PASSWORD_HASH`) eksik."
        )

    auth.ensure_admin(
        admin_username,
        password=admin_password,
        password_hash=admin_password_hash,
    )
    return None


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


def cikis_yap():
    for anahtar in ("user_id", "chat", "mesajlar", "gorunum"):
        st.session_state.pop(anahtar, None)


def show_auth_screen(config_warning=None):
    st.title("🇩🇪 Almanca A1 → B1 Öğretmen")
    st.caption("Panele erişmek için giriş yap veya yeni bir hesap oluştur.")

    if config_warning:
        st.warning(config_warning)

    tab_giris, tab_kayit = st.tabs(["Giriş Yap", "Hesap Oluştur"])

    with tab_giris:
        with st.form("login_form"):
            kullanici_adi = st.text_input("Kullanıcı adı")
            sifre = st.text_input("Şifre", type="password")
            gonder = st.form_submit_button("Giriş Yap", type="primary")
        if gonder:
            user, hata = auth.authenticate(kullanici_adi, sifre)
            if user:
                cikis_yap()
                st.session_state.user_id = user["id"]
                st.rerun()
            else:
                st.error(hata)

    with tab_kayit:
        with st.form("register_form"):
            yeni_ad_soyad = st.text_input("Ad Soyad (isteğe bağlı)")
            yeni_kullanici = st.text_input(
                "Kullanıcı adı",
                help="3-32 karakter; harf, rakam, '.', '_' veya '-'.",
            )
            yeni_sifre = st.text_input("Şifre", type="password")
            yeni_sifre_tekrar = st.text_input("Şifre (tekrar)", type="password")
            kayit_gonder = st.form_submit_button("Hesap Oluştur")
        if kayit_gonder:
            configured_admin = auth.normalize_username(get_config("ADMIN_USERNAME") or "")
            if yeni_sifre != yeni_sifre_tekrar:
                st.error("Şifreler birbiriyle eşleşmiyor.")
            elif configured_admin and auth.normalize_username(yeni_kullanici) == configured_admin:
                st.error("Bu kullanıcı adı sistem tarafından ayrılmış.")
            else:
                ok, mesaj = auth.create_user(
                    yeni_kullanici,
                    yeni_sifre,
                    display_name=yeni_ad_soyad,
                    role="user",
                )
                if ok:
                    user, _ = auth.authenticate(yeni_kullanici, yeni_sifre)
                    if user:
                        cikis_yap()
                        st.session_state.user_id = user["id"]
                        st.rerun()
                    st.success(mesaj)
                else:
                    st.error(mesaj)


def show_admin_panel(current_user):
    st.subheader("🛡️ Admin Paneli")

    users = auth.list_users()
    toplam_kullanici = len(users)
    aktif_kullanici = sum(1 for u in users if u["is_active"])
    admin_sayisi = sum(1 for u in users if u["role"] == "admin")
    toplam_mesaj = sum(u["message_count"] for u in users)

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Toplam Kullanıcı", toplam_kullanici)
    c2.metric("Aktif Kullanıcı", aktif_kullanici)
    c3.metric("Admin", admin_sayisi)
    c4.metric("Toplam Mesaj", toplam_mesaj)

    st.markdown("#### Kayıtlı Hesaplar")
    tablo = [
        {
            "ID": u["id"],
            "Kullanıcı Adı": u["username"],
            "Ad": u["display_name"],
            "Rol": "Admin" if u["role"] == "admin" else "Öğrenci",
            "Durum": "Aktif" if u["is_active"] else "Pasif",
            "Sınav": u["preferred_exam"],
            "Seviye": u["preferred_level"],
            "Ders": u["lesson_count"],
            "Mesaj": u["message_count"],
            "Kayıt": u["created_at"],
            "Son Giriş": u["last_login_at"] or "-",
        }
        for u in users
    ]
    st.dataframe(tablo, hide_index=True)

    st.markdown("#### Kullanıcı Yönetimi")
    secenekler = {
        f"{u['username']} ({u['display_name']}) — #{u['id']}": u for u in users
    }
    secili_etiket = st.selectbox("İşlem yapılacak kullanıcı", list(secenekler.keys()))
    hedef = secenekler[secili_etiket]

    col_rol, col_durum = st.columns(2)
    with col_rol:
        yeni_rol = st.selectbox(
            "Rol",
            ["user", "admin"],
            index=0 if hedef["role"] == "user" else 1,
            format_func=lambda r: "Admin" if r == "admin" else "Öğrenci",
            key=f"role_{hedef['id']}",
        )
        if st.button("Rolü Güncelle", key=f"btn_role_{hedef['id']}"):
            ok, mesaj = auth.admin_set_role(current_user["id"], hedef["id"], yeni_rol)
            if ok:
                st.success(mesaj)
                st.rerun()
            else:
                st.error(mesaj)

    with col_durum:
        durum_metni = "Pasif Yap" if hedef["is_active"] else "Aktif Yap"
        st.write(f"Mevcut durum: **{'Aktif' if hedef['is_active'] else 'Pasif'}**")
        if st.button(durum_metni, key=f"btn_active_{hedef['id']}"):
            ok, mesaj = auth.admin_set_active(
                current_user["id"], hedef["id"], not bool(hedef["is_active"])
            )
            if ok:
                st.success(mesaj)
                st.rerun()
            else:
                st.error(mesaj)

    with st.expander("Seçili kullanıcının şifresini sıfırla"):
        with st.form(f"reset_pw_{hedef['id']}"):
            yeni_sifre = st.text_input("Yeni şifre", type="password")
            sifirla = st.form_submit_button("Şifreyi Sıfırla")
        if sifirla:
            ok, mesaj = auth.admin_set_password(hedef["id"], yeni_sifre)
            if ok:
                st.success(mesaj)
            else:
                st.error(mesaj)

    with st.expander("Seçili kullanıcıyı sil"):
        onay = st.checkbox(
            f"`{hedef['username']}` hesabını kalıcı olarak silmeyi onayla",
            key=f"confirm_del_{hedef['id']}",
        )
        if st.button("Kullanıcıyı Sil", key=f"btn_del_{hedef['id']}", disabled=not onay):
            ok, mesaj = auth.admin_delete_user(current_user["id"], hedef["id"])
            if ok:
                st.success(mesaj)
                st.rerun()
            else:
                st.error(mesaj)

    with st.expander("Yeni kullanıcı ekle"):
        with st.form("admin_create_user"):
            c_ad = st.text_input("Ad Soyad (isteğe bağlı)")
            c_kullanici = st.text_input("Kullanıcı adı")
            c_sifre = st.text_input("Şifre", type="password")
            c_rol = st.selectbox(
                "Rol",
                ["user", "admin"],
                format_func=lambda r: "Admin" if r == "admin" else "Öğrenci",
            )
            ekle = st.form_submit_button("Kullanıcı Oluştur")
        if ekle:
            ok, mesaj = auth.create_user(
                c_kullanici, c_sifre, display_name=c_ad, role=c_rol
            )
            if ok:
                st.success(mesaj)
                st.rerun()
            else:
                st.error(mesaj)

    st.info(
        "Not: Hesap verileri yerel SQLite (`data/users.db`) dosyasında saklanır. "
        "Streamlit Community Cloud üzerinde uygulama uyuduğunda veya yeniden "
        "başlatıldığında yerel dosya sistemi sıfırlanabilir; admin hesabın "
        "Secrets ayarlarından otomatik olarak tekrar oluşturulur."
    )


def show_tutor_panel(user, sinav, seviye, baslat):
    key = get_config("GEMINI_API_KEY")
    if not key:
        st.error("API anahtarı bulunamadı. Secrets bölümüne GEMINI_API_KEY ekle.")
        return

    if baslat:
        auth.update_preferences(user["id"], sinav, seviye)
        client = genai.Client(api_key=key)
        yeni_chat = client.chats.create(
            model=MODEL,
            config=types.GenerateContentConfig(
                system_instruction=sistem_talimati(sinav, seviye)
            ),
        )
        ilk = (
            f"Merhaba! {seviye} seviyesindeyim ve {sinav} B1 sınavına "
            "hazırlanıyorum. İlk dersi başlatalım."
        )
        try:
            cevap = yeni_chat.send_message(ilk)
            if not cevap.text:
                raise ValueError("Model boş bir yanıt döndürdü.")
            st.session_state.chat = yeni_chat
            st.session_state.mesajlar = [("assistant", cevap.text)]
            auth.increment_usage(user["id"], lessons=1, messages=1)
        except Exception as hata:
            st.error(hata_mesaji(hata))

    if "chat" not in st.session_state:
        st.info("Soldan sınavını ve seviyeni seç, sonra 'Dersi başlat' düğmesine bas.")
        return

    for rol, metin in st.session_state.get("mesajlar", []):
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
                auth.increment_usage(user["id"], messages=1)
            except Exception as hata:
                st.error(hata_mesaji(hata))


def main():
    st.set_page_config(page_title="Almanca Öğretmen", page_icon="🇩🇪")
    config_warning = bootstrap_admin()

    user_id = st.session_state.get("user_id")
    user = auth.get_user_by_id(user_id) if user_id else None
    if not user or not user["is_active"]:
        if user_id:
            cikis_yap()
        show_auth_screen(config_warning)
        return

    st.title("🇩🇪 Almanca A1 → B1 Öğretmen")

    with st.sidebar:
        rol_etiket = "Admin" if user["role"] == "admin" else "Öğrenci"
        st.markdown(f"**{user['display_name']}** (`@{user['username']}`)")
        st.caption(f"Rol: {rol_etiket}")

        gorunum = "Ders Paneli"
        if user["role"] == "admin":
            gorunum = st.radio("Görünüm", ["Ders Paneli", "Admin Paneli"], key="gorunum")

        st.divider()
        sinav_index = (
            SINAVLAR.index(user["preferred_exam"])
            if user["preferred_exam"] in SINAVLAR
            else 0
        )
        seviye_index = (
            SEVIYELER.index(user["preferred_level"])
            if user["preferred_level"] in SEVIYELER
            else 0
        )

        baslat = False
        sinav = user["preferred_exam"]
        seviye = user["preferred_level"]
        if gorunum == "Ders Paneli":
            st.header("Ayarlar")
            sinav = st.selectbox("Hangi sınava gireceksin?", SINAVLAR, index=sinav_index)
            seviye = st.selectbox("Şu anki seviyen?", SEVIYELER, index=seviye_index)
            baslat = st.button("Dersi başlat / yeniden başlat")

        st.divider()
        with st.expander("Şifre Değiştir"):
            with st.form("change_own_pw"):
                mevcut = st.text_input("Mevcut şifre", type="password")
                yeni = st.text_input("Yeni şifre", type="password")
                yeni_tekrar = st.text_input("Yeni şifre (tekrar)", type="password")
                guncelle = st.form_submit_button("Güncelle")
            if guncelle:
                if yeni != yeni_tekrar:
                    st.error("Yeni şifreler eşleşmiyor.")
                else:
                    ok, mesaj = auth.change_own_password(user["id"], mevcut, yeni)
                    if ok:
                        st.success(mesaj)
                    else:
                        st.error(mesaj)

        if st.button("Çıkış Yap"):
            cikis_yap()
            st.rerun()

    if gorunum == "Admin Paneli" and user["role"] == "admin":
        show_admin_panel(user)
    else:
        show_tutor_panel(user, sinav, seviye, baslat)


main()
