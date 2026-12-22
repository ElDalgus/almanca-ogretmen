import os

import streamlit as st
import streamlit.components.v1 as components
from streamlit.errors import StreamlitSecretNotFoundError
from google import genai
from google.genai import types

import auth
import lesson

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


def cikis_yap():
    for anahtar in (
        "user_id",
        "chat",
        "mesajlar",
        "gorunum",
        "ders",
        "ders_adim",
        "ders_sinav",
        "ders_seviye",
        "ders_qa",
        "tamamlanan_konular",
        "quiz_sonuc",
        "basit_anlatim",
        "ders_uid",
    ):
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


def generate_lesson(key, sinav, seviye, tamamlanan_konular, konu_tercihi=""):
    client = genai.Client(api_key=key)
    cevap = client.models.generate_content(
        model=MODEL,
        contents=lesson.ders_istegi_olustur(
            sinav,
            seviye,
            tamamlanan_konular=tamamlanan_konular,
            konu_tercihi=konu_tercihi,
        ),
        config=types.GenerateContentConfig(
            system_instruction=lesson.ders_sistem_talimati(sinav, seviye),
            response_mime_type="application/json",
        ),
    )
    if not cevap.text:
        raise ValueError("Model boş bir yanıt döndürdü.")
    return lesson.parse_ders_json(cevap.text, sinav=sinav, seviye=seviye)


def ask_teacher(key, sinav, seviye, ders, adim, qa_history, soru):
    client = genai.Client(api_key=key)
    gecmis_satirlar = []
    for rol, metin in qa_history[-6:]:
        etiket = "Öğrenci" if rol == "user" else "Frau Weber"
        gecmis_satirlar.append(f"{etiket}: {metin}")
    gecmis = "\n".join(gecmis_satirlar)
    prompt = (
        f"Aktif ders: {ders.get('ders_basligi', '')}\n"
        f"Bulunduğumuz bölüm: {adim.get('baslik', '')}\n"
        f"Tahtadaki anlatım: {adim.get('ogretmen_anlatimi', '')}\n"
        f"Tahta özeti: {adim.get('tahta_ozeti', '')}\n"
        f"{('Önceki konuşma:' + chr(10) + gecmis + chr(10)) if gecmis else ''}"
        f"Öğrencinin sorusu: {soru}\n\n"
        "Bir öğretmen gibi sıcak, sade, kısa ve örnekli yanıt ver. "
        "Almanca cümlelerin okunuş ipucu ve Türkçe karşılığını yaz."
    )
    cevap = client.models.generate_content(
        model=MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction=lesson.ders_sistem_talimati(sinav, seviye),
        ),
    )
    if not cevap.text:
        raise ValueError("Model boş bir yanıt döndürdü.")
    return cevap.text


def _yeni_ders_baslat(user, key, sinav, seviye, konu_tercihi=""):
    auth.update_preferences(user["id"], sinav, seviye)
    tamamlanan = list(st.session_state.get("tamamlanan_konular", []))
    with st.spinner("Frau Weber tahtayı hazırlıyor..."):
        yeni_ders = generate_lesson(
            key,
            sinav,
            seviye,
            tamamlanan_konular=tamamlanan,
            konu_tercihi=konu_tercihi,
        )
    st.session_state.ders = yeni_ders
    st.session_state.ders_adim = 0
    st.session_state.ders_sinav = sinav
    st.session_state.ders_seviye = seviye
    st.session_state.ders_qa = []
    st.session_state.quiz_sonuc = {}
    st.session_state.basit_anlatim = {}
    st.session_state.ders_uid = st.session_state.get("ders_uid", 0) + 1
    baslik = yeni_ders.get("ders_basligi", "").strip()
    if baslik and baslik not in tamamlanan:
        tamamlanan.append(baslik)
    st.session_state.tamamlanan_konular = tamamlanan
    auth.increment_usage(user["id"], lessons=1, messages=1)


def show_tutor_panel(user, sinav, seviye, konu_tercihi, baslat):
    key = get_config("GEMINI_API_KEY")
    if not key:
        st.error("API anahtarı bulunamadı. Secrets bölümüne GEMINI_API_KEY ekle.")
        return

    if baslat:
        try:
            _yeni_ders_baslat(user, key, sinav, seviye, konu_tercihi=konu_tercihi)
        except Exception as hata:
            st.error(hata_mesaji(hata))

    ders = st.session_state.get("ders")
    if not ders:
        st.markdown(
            """
            <div style="background:linear-gradient(135deg,#102a27,#1d4e47);
                        border:2px solid #7c5c3e;border-radius:16px;padding:24px;color:#f8fafc;">
              <h3 style="margin-top:0;color:#fde68a;">🧑‍🏫 Frau Weber'in Sınıfına Hoş Geldin!</h3>
              <p style="margin-bottom:6px;line-height:1.6;">
                Soldan sınavını ve seviyeni seç, istersen çalışmak istediğin konuyu yaz ve
                <b>Dersi başlat</b> düğmesine bas.
              </p>
              <p style="margin:0;color:#99f6e4;font-size:14px;">
                Dersler düz yazı yerine adım adım sesli tahta anlatımı, dinlemeli örnekler,
                tıkla-çevir kelime kartları ve etkileşimli kısa sınav şeklinde açılır.
              </p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        return

    aktif_sinav = st.session_state.get("ders_sinav", sinav)
    aktif_seviye = st.session_state.get("ders_seviye", seviye)
    adimlar = ders.get("adimlar", [])
    toplam_adim = len(adimlar)
    adim_idx = max(0, min(st.session_state.get("ders_adim", 0), toplam_adim - 1))
    st.session_state.ders_adim = adim_idx
    aktif_adim = adimlar[adim_idx]
    ders_uid = st.session_state.get("ders_uid", 0)

    if ders.get("ders_hedefi"):
        st.caption(f"🎯 **Ders Hedefi:** {ders['ders_hedefi']}")

    st.progress(
        (adim_idx + 1) / max(1, toplam_adim),
        text=f"İlerleme: Adım {adim_idx + 1} / {toplam_adim} — {aktif_adim.get('baslik', '')}",
    )

    tab_tahta, tab_kelime, tab_quiz, tab_sor = st.tabs(
        ["🧑‍🏫 Ders Tahtası", "🗂️ Kelime Kartları", "✅ Kısa Sınav", "💬 Öğretmene Sor"]
    )

    with tab_tahta:
        stage_html, stage_height = lesson.teacher_stage_html(
            ders_basligi=ders.get("ders_basligi", "Almanca Dersi"),
            sinav=aktif_sinav,
            seviye=aktif_seviye,
            adim_no=adim_idx + 1,
            toplam_adim=toplam_adim,
            adim=aktif_adim,
            ogretmen_selam=ders.get("ogretmen_selam", ""),
        )
        components.html(stage_html, height=stage_height, scrolling=True)

        c_prev, c_simple, c_next = st.columns([1, 1.4, 1.2])
        with c_prev:
            if st.button(
                "◀ Önceki Adım",
                disabled=(adim_idx == 0),
                key=f"prev_{ders_uid}_{adim_idx}",
            ):
                st.session_state.ders_adim = adim_idx - 1
                st.rerun()

        with c_simple:
            if st.button(
                "🤔 Bunu daha basit anlat",
                key=f"simple_{ders_uid}_{adim_idx}",
            ):
                try:
                    with st.spinner("Frau Weber daha sade bir anlatım hazırlıyor..."):
                        yanit = ask_teacher(
                            key,
                            aktif_sinav,
                            aktif_seviye,
                            ders,
                            aktif_adim,
                            [],
                            "Bu bölümü hiç bilmeyen birine anlatır gibi çok daha basit anlat ve 2 günlük örnek ver.",
                        )
                    basit_map = dict(st.session_state.get("basit_anlatim", {}))
                    basit_map[adim_idx] = yanit
                    st.session_state.basit_anlatim = basit_map
                    auth.increment_usage(user["id"], messages=1)
                except Exception as hata:
                    st.error(hata_mesaji(hata))

        with c_next:
            if adim_idx < toplam_adim - 1:
                if st.button(
                    "Sonraki Adım ▶",
                    type="primary",
                    key=f"next_{ders_uid}_{adim_idx}",
                ):
                    st.session_state.ders_adim = adim_idx + 1
                    st.rerun()
            else:
                if st.button(
                    "➡️ Sonraki Derse Geç",
                    type="primary",
                    key=f"next_lesson_{ders_uid}",
                ):
                    try:
                        _yeni_ders_baslat(user, key, aktif_sinav, aktif_seviye)
                        st.rerun()
                    except Exception as hata:
                        st.error(hata_mesaji(hata))

        basit_metin = st.session_state.get("basit_anlatim", {}).get(adim_idx)
        if basit_metin:
            with st.container(border=True):
                st.markdown("**🧑‍🏫 Frau Weber'in sade anlatımı:**")
                st.markdown(basit_metin)

        odev = ders.get("odev") or {}
        if adim_idx == toplam_adim - 1 and (odev.get("baslik") or odev.get("aciklama")):
            st.success(
                f"**📝 Ödev — {odev.get('baslik', 'Günlük Çalışma')}**\n\n"
                f"{odev.get('aciklama', '')}"
            )

    with tab_kelime:
        kelimeler = ders.get("kelime_kartlari", [])
        if not kelimeler:
            st.info("Bu derste kelime kartı bulunmuyor.")
        else:
            st.caption(
                "Anlamını ve örnek cümlesini görmek için karta dokun. "
                "🔊 düğmesiyle Almanca telaffuzunu dinle."
            )
            cards_html, cards_height = lesson.flashcards_html(kelimeler)
            components.html(cards_html, height=cards_height, scrolling=True)

    with tab_quiz:
        sorular = ders.get("quiz", [])
        if not sorular:
            st.info("Bu derste kısa sınav sorusu bulunmuyor.")
        else:
            with st.form(f"quiz_form_{ders_uid}"):
                secimler = []
                for idx, q in enumerate(sorular):
                    st.markdown(f"**{idx + 1}. {q['soru']}**")
                    secim = st.radio(
                        f"Soru {idx + 1}",
                        options=list(range(len(q["secenekler"]))),
                        format_func=lambda i, opts=q["secenekler"]: opts[i],
                        index=None,
                        label_visibility="collapsed",
                        key=f"q_{ders_uid}_{idx}",
                    )
                    secimler.append(secim)
                    st.divider()
                kontrol = st.form_submit_button("Cevapları Kontrol Et", type="primary")

            if kontrol:
                st.session_state.quiz_sonuc = {"secimler": secimler}

            sonuc = st.session_state.get("quiz_sonuc") or {}
            kayitli = sonuc.get("secimler")
            if kayitli and len(kayitli) == len(sorular):
                dogru_sayisi = 0
                for idx, q in enumerate(sorular):
                    verilen = kayitli[idx]
                    dogru_idx = q["dogru_index"]
                    if verilen == dogru_idx:
                        dogru_sayisi += 1
                        st.success(f"{idx + 1}. soru doğru! {q.get('aciklama', '')}")
                    else:
                        secim_metni = (
                            q["secenekler"][verilen]
                            if verilen is not None
                            else "Boş bırakıldı"
                        )
                        st.error(
                            f"{idx + 1}. soru hatalı (Senin cevabın: {secim_metni} · "
                            f"Doğru: {q['secenekler'][dogru_idx]}). {q.get('aciklama', '')}"
                        )
                st.metric("Puanın", f"{dogru_sayisi} / {len(sorular)}")

    with tab_sor:
        st.caption(
            f"Aktif bölüm: **{aktif_adim.get('baslik', '')}** — "
            "Anlamadığın her şeyi Frau Weber'e sorabilirsin."
        )
        qa_list = list(st.session_state.get("ders_qa", []))
        for rol, metin in qa_list:
            with st.chat_message(rol, avatar="🧑‍🏫" if rol == "assistant" else "🙋"):
                st.markdown(metin)

        hizli_soru = None
        h1, h2, h3 = st.columns(3)
        if h1.button("Daha fazla örnek ver", key=f"quick1_{ders_uid}"):
            hizli_soru = "Bu bölüm için 3 yeni günlük hayat örneği verir misin?"
        if h2.button("Sınavda nasıl çıkar?", key=f"quick2_{ders_uid}"):
            hizli_soru = f"Bu konu {aktif_sinav} sınavında nasıl sorulur?"
        if h3.button("Kısa özet çıkar", key=f"quick3_{ders_uid}"):
            hizli_soru = "Bu bölümü 3 kısa maddede özetler misin?"

        with st.form(f"ask_form_{ders_uid}", clear_on_submit=True):
            yazilan = st.text_input("Sorunu veya ödev cevabını yaz...")
            gonder = st.form_submit_button("Öğretmene Gönder")

        soru = hizli_soru or (yazilan.strip() if gonder and yazilan.strip() else None)
        if soru:
            try:
                with st.spinner("Frau Weber cevaplıyor..."):
                    yanit = ask_teacher(
                        key,
                        aktif_sinav,
                        aktif_seviye,
                        ders,
                        aktif_adim,
                        qa_list,
                        soru,
                    )
                qa_list.append(("user", soru))
                qa_list.append(("assistant", yanit))
                st.session_state.ders_qa = qa_list
                auth.increment_usage(user["id"], messages=1)
                st.rerun()
            except Exception as hata:
                st.error(hata_mesaji(hata))


def main():
    st.set_page_config(page_title="Almanca Öğretmen", page_icon="🇩🇪", layout="wide")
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
        konu_tercihi = ""
        if gorunum == "Ders Paneli":
            st.header("Ayarlar")
            sinav = st.selectbox("Hangi sınava gireceksin?", SINAVLAR, index=sinav_index)
            seviye = st.selectbox("Şu anki seviyen?", SEVIYELER, index=seviye_index)
            konu_tercihi = st.text_input(
                "Konu (isteğe bağlı)",
                placeholder="Örn: Kendini tanıtma, sayılar...",
            )
            baslat = st.button("Dersi başlat / yeni ders", type="primary")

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
        show_tutor_panel(user, sinav, seviye, konu_tercihi, baslat)


main()
