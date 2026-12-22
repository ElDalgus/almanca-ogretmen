import os
import time

import streamlit as st
import streamlit.components.v1 as components
from streamlit.errors import StreamlitSecretNotFoundError
from google import genai
from google.genai import types

import auth
import lesson
import study

MODEL_FALLBACKS = [
    "gemini-3.5-flash-lite",
    "gemini-3.6-flash",
    "gemini-3.8-flash",
    "gemini-3.1-flash-lite",
]
MODEL = MODEL_FALLBACKS[0]

SINAVLAR = ["Goethe-Zertifikat", "telc Deutsch", "ÖSD Zertifikat"]
SEVIYELER = ["A1", "A2", "B1"]

_FALLBACK_ERROR_TOKENS = (
    "503",
    "UNAVAILABLE",
    "504",
    "DEADLINE_EXCEEDED",
    "429",
    "RESOURCE_EXHAUSTED",
    "404",
    "NOT_FOUND",
)


def _is_retryable_api_error(hata):
    metin = str(hata).upper()
    return any(token in metin for token in _FALLBACK_ERROR_TOKENS)


def _call_gemini(key, contents, config):
    client = genai.Client(api_key=key)
    son_hata = None
    for idx, model_name in enumerate(MODEL_FALLBACKS):
        try:
            cevap = client.models.generate_content(
                model=model_name,
                contents=contents,
                config=config,
            )
            if not cevap.text:
                raise ValueError("Model boş bir yanıt döndürdü.")
            return cevap.text
        except Exception as hata:
            son_hata = hata
            if not _is_retryable_api_error(hata):
                raise
            if idx < len(MODEL_FALLBACKS) - 1:
                time.sleep(0.4)
    raise son_hata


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
    study.init_study_db()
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
    metin = str(hata).upper()
    if "503" in metin or "UNAVAILABLE" in metin:
        return (
            "Gemini sunucuları şu an çok yoğun (geçici 503 hatası). "
            "Yedek modeller de denendi; birkaç saniye sonra tekrar dene."
        )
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
        "practice_idx",
        "practice_feedback",
        "practice_reveal",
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
    global_study = study.get_global_study_counts()

    c1, c2, c3, c4, c5, c6 = st.columns(6)
    c1.metric("Toplam Kullanıcı", toplam_kullanici)
    c2.metric("Aktif", aktif_kullanici)
    c3.metric("Admin", admin_sayisi)
    c4.metric("Mesaj", toplam_mesaj)
    c5.metric("Ders Notu", global_study["notes"])
    c6.metric("Alıştırma", global_study["practice_items"])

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
    text = _call_gemini(
        key,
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
    return lesson.parse_ders_json(text, sinav=sinav, seviye=seviye)


def ask_teacher(key, sinav, seviye, ders, adim, qa_history, soru):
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
    return _call_gemini(
        key,
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction=lesson.ders_sistem_talimati(sinav, seviye),
        ),
    )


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

        c_save_note, c_save_hint = st.columns([1.2, 2])
        with c_save_note:
            if st.button("📌 Bu adımı notlara kaydet", key=f"save_slide_{ders_uid}_{adim_idx}"):
                not_baslik, not_icerik = study.format_slide_note(aktif_adim)
                ok, mesaj = study.add_note(
                    user_id=user["id"],
                    title=not_baslik,
                    content=not_icerik,
                    note_type="kural",
                    lesson_title=ders.get("ders_basligi", ""),
                    exam=aktif_sinav,
                    level=aktif_seviye,
                )
                if ok:
                    st.success(mesaj)
                else:
                    st.info(mesaj)
        with c_save_hint:
            st.caption("Önemli kurallar ve örnekler soldaki **Ders Notları** bölümüne kaydedilir.")

        basit_metin = st.session_state.get("basit_anlatim", {}).get(adim_idx)
        if basit_metin:
            with st.container(border=True):
                st.markdown("**🧑‍🏫 Frau Weber'in sade anlatımı:**")
                st.markdown(basit_metin)
                if st.button("📌 Sade anlatımı notlara kaydet", key=f"save_simple_{ders_uid}_{adim_idx}"):
                    ok, mesaj = study.add_note(
                        user_id=user["id"],
                        title=f"{aktif_adim.get('baslik', 'Bölüm')} (Sade Anlatım)",
                        content=basit_metin,
                        note_type="ipucu",
                        lesson_title=ders.get("ders_basligi", ""),
                        exam=aktif_sinav,
                        level=aktif_seviye,
                    )
                    if ok:
                        st.success(mesaj)
                    else:
                        st.info(mesaj)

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
            if st.button(
                "📌 Tüm kelimeleri notlara ve alıştırmalara kaydet",
                key=f"save_vocab_{ders_uid}",
            ):
                v_title, v_content = study.format_vocab_note(
                    ders.get("ders_basligi", ""), kelimeler
                )
                ok_note, _ = study.add_note(
                    user_id=user["id"],
                    title=v_title,
                    content=v_content,
                    note_type="kelime",
                    lesson_title=ders.get("ders_basligi", ""),
                    exam=aktif_sinav,
                    level=aktif_seviye,
                )
                eklenen_kelime = study.save_vocab_practice_items(
                    user_id=user["id"],
                    kelimeler=kelimeler,
                    lesson_title=ders.get("ders_basligi", ""),
                    exam=aktif_sinav,
                    level=aktif_seviye,
                )
                if ok_note or eklenen_kelime:
                    st.success(
                        f"Kelime listesi Ders Notları'na kaydedildi; "
                        f"{eklenen_kelime} yeni kelime Alıştırmalar'a eklendi."
                    )
                else:
                    st.info("Bu kelimeler zaten notlarında ve alıştırmalarında kayıtlı.")
            cards_html, cards_height = lesson.flashcards_html(kelimeler)
            components.html(cards_html, height=cards_height, scrolling=True)

    with tab_quiz:
        sorular = ders.get("quiz", [])
        if not sorular:
            st.info("Bu derste kısa sınav sorusu bulunmuyor.")
        else:
            if st.button("🎯 Bu soruları alıştırmalara kaydet", key=f"save_quiz_{ders_uid}"):
                eklenen = study.save_quiz_items(
                    user_id=user["id"],
                    quiz=sorular,
                    lesson_title=ders.get("ders_basligi", ""),
                    exam=aktif_sinav,
                    level=aktif_seviye,
                )
                if eklenen:
                    st.success(f"{eklenen} soru Alıştırmalar bölümüne kaydedildi.")
                else:
                    st.info("Bu sorular zaten Alıştırmalar bölümünde kayıtlı.")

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
                yanlislar = [
                    q for idx, q in enumerate(sorular) if secimler[idx] != q["dogru_index"]
                ]
                if yanlislar:
                    eklenen_yanlis = study.save_quiz_items(
                        user_id=user["id"],
                        quiz=yanlislar,
                        lesson_title=ders.get("ders_basligi", ""),
                        exam=aktif_sinav,
                        level=aktif_seviye,
                    )
                    if eklenen_yanlis:
                        st.info(
                            f"Yanlış veya boş bıraktığın {eklenen_yanlis} soru "
                            "tekrar çalışman için **Alıştırmalar** bölümüne eklendi."
                        )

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


def generate_practice_drill(key, sinav, seviye, odak="Karışık", konu="", not_ozetleri=""):
    text = _call_gemini(
        key,
        contents=lesson.alistirma_istegi_olustur(
            sinav=sinav,
            seviye=seviye,
            odak=odak,
            konu=konu,
            not_ozetleri=not_ozetleri,
        ),
        config=types.GenerateContentConfig(
            system_instruction=lesson.ders_sistem_talimati(sinav, seviye),
            response_mime_type="application/json",
        ),
    )
    return lesson.parse_alistirma_json(text)


def show_notes_panel(user):
    st.subheader("📝 Ders Notlarım")
    st.caption(
        "Derslerden kaydettiğin kurallar, kelime listeleri, ipuçları ve kendi notların burada toplanır."
    )

    stats = study.get_study_stats(user["id"])
    by_type = stats["notes_by_type"]
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Toplam Not", stats["total_notes"])
    c2.metric("Kural / Özet", by_type.get("kural", 0))
    c3.metric("Kelime Listesi", by_type.get("kelime", 0))
    c4.metric("İpucu & Özel", by_type.get("ipucu", 0) + by_type.get("ozel", 0))

    with st.expander("➕ Yeni Not Ekle"):
        with st.form("new_note_form", clear_on_submit=True):
            n_title = st.text_input("Başlık", placeholder="Örn: Artikel kuralları")
            col_a, col_b = st.columns(2)
            with col_a:
                n_type = st.selectbox(
                    "Kategori",
                    list(study.VALID_NOTE_TYPES),
                    format_func=lambda t: study.NOTE_TYPE_LABELS.get(t, t),
                )
            with col_b:
                n_level = st.selectbox(
                    "Seviye",
                    SEVIYELER,
                    index=SEVIYELER.index(user["preferred_level"])
                    if user["preferred_level"] in SEVIYELER
                    else 0,
                )
            n_content = st.text_area("Not içeriği", height=130)
            n_save = st.form_submit_button("Notu Kaydet", type="primary")
        if n_save:
            ok, mesaj = study.add_note(
                user_id=user["id"],
                title=n_title,
                content=n_content,
                note_type=n_type,
                exam=user["preferred_exam"],
                level=n_level,
            )
            if ok:
                st.success(mesaj)
                st.rerun()
            else:
                st.error(mesaj)

    f1, f2, f3, f4 = st.columns([2, 1.2, 1, 1.2])
    arama = f1.text_input("Notlarda ara", placeholder="Kelime, kural veya ders adı...")
    tur_secim = f2.selectbox(
        "Kategori",
        ["Tümü"] + list(study.VALID_NOTE_TYPES),
        format_func=lambda t: "Tümü" if t == "Tümü" else study.NOTE_TYPE_LABELS.get(t, t),
        key="notes_filter_type",
    )
    seviye_secim = f3.selectbox("Seviye", ["Tümü"] + SEVIYELER, key="notes_filter_level")

    all_notes = study.list_notes(user["id"])
    filtered_notes = study.list_notes(
        user["id"],
        search=arama,
        note_type=None if tur_secim == "Tümü" else tur_secim,
        level=seviye_secim,
    )

    with f4:
        st.write("")
        st.download_button(
            "⬇️ İndir (.md)",
            data=study.export_notes_markdown(all_notes),
            file_name="almanca-ders-notlarim.md",
            mime="text/markdown",
            disabled=not all_notes,
        )

    if not filtered_notes:
        st.info(
            "Henüz gösterilecek not yok. **Ders Paneli** içinden **Bu adımı notlara kaydet** "
            "düğmesini kullanabilir veya yukarıdan yeni not ekleyebilirsin."
        )
        return

    for n in filtered_notes:
        tur_etiket = study.NOTE_TYPE_LABELS.get(n["note_type"], n["note_type"])
        meta = " · ".join(
            p for p in [tur_etiket, n.get("level"), n.get("exam"), n.get("lesson_title")] if p
        )
        with st.container(border=True):
            st.markdown(f"#### {n['title']}")
            st.caption(f"{meta} — {n['created_at']}")
            st.markdown(n["content"])

            b_edit, b_del = st.columns([3, 1])
            with b_edit:
                with st.expander("Düzenle"):
                    with st.form(f"edit_note_{n['id']}"):
                        e_title = st.text_input("Başlık", value=n["title"])
                        e_type = st.selectbox(
                            "Kategori",
                            list(study.VALID_NOTE_TYPES),
                            index=list(study.VALID_NOTE_TYPES).index(n["note_type"])
                            if n["note_type"] in study.VALID_NOTE_TYPES
                            else 3,
                            format_func=lambda t: study.NOTE_TYPE_LABELS.get(t, t),
                        )
                        e_content = st.text_area("İçerik", value=n["content"], height=120)
                        e_ok = st.form_submit_button("Değişiklikleri Kaydet")
                    if e_ok:
                        ok, mesaj = study.update_note(
                            user["id"], n["id"], e_title, e_content, e_type
                        )
                        if ok:
                            st.success(mesaj)
                            st.rerun()
                        else:
                            st.error(mesaj)
            with b_del:
                if st.button("🗑️ Sil", key=f"del_note_{n['id']}"):
                    ok, mesaj = study.delete_note(user["id"], n["id"])
                    if ok:
                        st.success(mesaj)
                        st.rerun()
                    else:
                        st.error(mesaj)


def show_practice_panel(user):
    st.subheader("🎯 Alıştırmalar & Pekiştirme")
    st.caption(
        "Derslerden kaydedilen soruları ve kelimeleri tekrar çöz, yanlışlarını pekiştir "
        "veya yapay zekâdan yeni alıştırma seti üret."
    )

    stats = study.get_study_stats(user["id"])
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Toplam Soru / Kelime", stats["total_practice"])
    c2.metric("Toplam Deneme", stats["attempts"])
    c3.metric("Doğruluk Oranı", f"%{stats['accuracy']}")
    c4.metric("Tekrar Bekleyen (Yanlış)", stats["wrong"])

    tab_calis, tab_uret = st.tabs(["🏋️ Pekiştirme Çalışması", "✨ Yeni Alıştırma Üret"])

    with tab_calis:
        f1, f2, f3 = st.columns([1.4, 1, 1.3])
        mod = f1.selectbox(
            "Çalışma modu",
            ["Tümü", "Sadece Yanlışlarım", "Henüz Çözülmemişler"],
            key="practice_mode",
        )
        seviye_f = f2.selectbox("Seviye", ["Tümü"] + SEVIYELER, key="practice_level")
        tur_f = f3.selectbox(
            "Tür",
            ["Tümü", "mcq", "vocab"],
            format_func=lambda k: {
                "Tümü": "Tümü",
                "mcq": "Çoktan Seçmeli",
                "vocab": "Kelime Tekrarı",
            }[k],
            key="practice_kind",
        )

        items = study.list_practice_items(
            user["id"],
            mode=mod,
            level=seviye_f,
            kind=None if tur_f == "Tümü" else tur_f,
        )
        if not items:
            st.info(
                "Bu filtrede henüz alıştırma yok. **Ders Paneli** içindeki kısa sınav/kelime "
                "kartlarını kaydedebilir veya **Yeni Alıştırma Üret** sekmesinden soru oluşturabilirsin."
            )
        else:
            idx = st.session_state.get("practice_idx", 0)
            idx = max(0, min(idx, len(items) - 1))
            st.session_state.practice_idx = idx
            item = items[idx]

            durum_etiket = (
                "🟢 Son: Doğru"
                if item.get("last_result") == "correct"
                else "🔴 Son: Yanlış"
                if item.get("last_result") == "wrong"
                else "⚪ Yeni"
            )
            meta = " · ".join(
                p
                for p in [
                    item.get("level"),
                    item.get("exam"),
                    item.get("lesson_title"),
                    durum_etiket,
                    f"Deneme: {item['attempts']}",
                ]
                if p
            )
            st.progress((idx + 1) / len(items), text=f"Soru {idx + 1} / {len(items)}")

            with st.container(border=True):
                st.caption(meta)
                if item["kind"] == "mcq":
                    st.markdown(f"### {item['question']}")
                    opts = item.get("options") or []
                    with st.form(f"prac_mcq_{item['id']}"):
                        secim = st.radio(
                            "Seçeneğini belirle",
                            options=list(range(len(opts))),
                            format_func=lambda i, o=opts: o[i],
                            index=None,
                            key=f"prac_radio_{item['id']}",
                        )
                        cevapla = st.form_submit_button("Cevabı Kontrol Et", type="primary")
                    if cevapla:
                        if secim is None:
                            st.warning("Önce bir seçenek işaretle.")
                        else:
                            dogru = secim == item["answer_index"]
                            study.record_practice_result(user["id"], item["id"], dogru)
                            if dogru:
                                st.session_state.practice_feedback = (
                                    item["id"],
                                    "success",
                                    f"Harika! Doğru cevap. {item.get('explanation', '')}",
                                )
                            else:
                                st.session_state.practice_feedback = (
                                    item["id"],
                                    "error",
                                    f"Yanlış oldu. Doğru cevap: **{opts[item['answer_index']]}**. "
                                    f"{item.get('explanation', '')}",
                                )
                            st.rerun()
                else:
                    st.markdown(f"### {item['question']}")
                    components.html(
                        lesson.pronounce_button_html(item["question"]),
                        height=46,
                    )
                    if st.button("👁️ Türkçesini Göster", key=f"rev_{item['id']}"):
                        st.session_state.practice_reveal = item["id"]

                    if st.session_state.get("practice_reveal") == item["id"]:
                        st.info(
                            f"**Anlamı:** {item['answer_text']}"
                            + (f"\n\n{item['explanation']}" if item.get("explanation") else "")
                        )
                        g1, g2 = st.columns(2)
                        if g1.button("✅ Bildim", type="primary", key=f"know_{item['id']}"):
                            study.record_practice_result(user["id"], item["id"], True)
                            st.toast(f"✅ `{item['question']}` doğru olarak işaretlendi.")
                            st.session_state.practice_feedback = None
                            st.session_state.practice_reveal = None
                            st.session_state.practice_idx = (idx + 1) % len(items)
                            st.rerun()
                        if g2.button("🔁 Tekrar etmeliyim", key=f"again_{item['id']}"):
                            study.record_practice_result(user["id"], item["id"], False)
                            st.toast(f"🔁 `{item['question']}` tekrar listesine alındı.")
                            st.session_state.practice_feedback = None
                            st.session_state.practice_reveal = None
                            st.session_state.practice_idx = (idx + 1) % len(items)
                            st.rerun()

                fb = st.session_state.get("practice_feedback")
                if fb and fb[0] == item["id"]:
                    _, kind_fb, msg_fb = fb
                    if kind_fb == "success":
                        st.success(msg_fb)
                    else:
                        st.error(msg_fb)

            p_prev, p_del, p_next = st.columns([1, 1, 1])
            with p_prev:
                if st.button("◀ Önceki", disabled=(idx == 0), key="prac_prev"):
                    st.session_state.practice_idx = idx - 1
                    st.session_state.practice_feedback = None
                    st.session_state.practice_reveal = None
                    st.rerun()
            with p_del:
                if st.button("🗑️ Bu soruyu sil", key=f"prac_del_{item['id']}"):
                    study.delete_practice_item(user["id"], item["id"])
                    st.session_state.practice_feedback = None
                    st.session_state.practice_reveal = None
                    st.session_state.practice_idx = max(0, idx - 1)
                    st.rerun()
            with p_next:
                if st.button("Sonraki ▶", disabled=(idx >= len(items) - 1), key="prac_next"):
                    st.session_state.practice_idx = idx + 1
                    st.session_state.practice_feedback = None
                    st.session_state.practice_reveal = None
                    st.rerun()

    with tab_uret:
        key = get_config("GEMINI_API_KEY")
        if not key:
            st.error("API anahtarı bulunamadı. Secrets bölümüne GEMINI_API_KEY ekle.")
            return

        with st.form("generate_drill_form"):
            g1, g2, g3 = st.columns(3)
            sinav = g1.selectbox(
                "Sınav",
                SINAVLAR,
                index=SINAVLAR.index(user["preferred_exam"])
                if user["preferred_exam"] in SINAVLAR
                else 0,
            )
            seviye = g2.selectbox(
                "Seviye",
                SEVIYELER,
                index=SEVIYELER.index(user["preferred_level"])
                if user["preferred_level"] in SEVIYELER
                else 0,
            )
            odak = g3.selectbox(
                "Odak",
                ["Karışık", "Kelime", "Dilbilgisi", "Okuma (Lesen)", "Günlük Diyalog"],
            )
            konu = st.text_input(
                "Konu (isteğe bağlı)",
                placeholder="Örn: Akkusativ, saatler, alışveriş...",
            )
            notlardan_uret = st.checkbox("Kayıtlı ders notlarımdan soru üret", value=False)
            uret = st.form_submit_button("✨ 5 Yeni Pekiştirme Sorusu Üret", type="primary")

        if uret:
            not_ozeti = ""
            if notlardan_uret:
                kayitli_notlar = study.list_notes(user["id"])[:6]
                if not kayitli_notlar:
                    st.warning("Henüz kayıtlı ders notun yok; genel konulardan üretilecek.")
                else:
                    not_ozeti = "\n\n".join(
                        f"- {n['title']}: {n['content'][:350]}" for n in kayitli_notlar
                    )
            try:
                with st.spinner("Frau Weber pekiştirme sorularını hazırlıyor..."):
                    set_baslik, sorular = generate_practice_drill(
                        key, sinav, seviye, odak=odak, konu=konu, not_ozetleri=not_ozeti
                    )
                if not sorular:
                    st.error("Sorular oluşturulamadı, lütfen tekrar dene.")
                else:
                    eklenen = study.save_quiz_items(
                        user_id=user["id"],
                        quiz=sorular,
                        lesson_title=set_baslik or f"{seviye} Pekiştirme",
                        exam=sinav,
                        level=seviye,
                    )
                    auth.increment_usage(user["id"], messages=1)
                    st.session_state.practice_idx = 0
                    st.session_state.practice_feedback = None
                    st.success(
                        f"**{set_baslik}** setinden {eklenen} yeni soru eklendi! "
                        "**Pekiştirme Çalışması** sekmesinden hemen çözebilirsin."
                    )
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

        menu_items = ["🧑‍🏫 Ders Paneli", "📝 Ders Notları", "🎯 Alıştırmalar"]
        if user["role"] == "admin":
            menu_items.append("🛡️ Admin Paneli")

        gorunum = st.radio("Menü", menu_items, key="gorunum")

        s_stats = study.get_study_stats(user["id"])
        st.caption(
            f"📌 {s_stats['total_notes']} not · 🎯 {s_stats['total_practice']} alıştırma"
        )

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
        if gorunum == "🧑‍🏫 Ders Paneli":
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

    if gorunum == "🛡️ Admin Paneli" and user["role"] == "admin":
        show_admin_panel(user)
    elif gorunum == "📝 Ders Notları":
        show_notes_panel(user)
    elif gorunum == "🎯 Alıştırmalar":
        show_practice_panel(user)
    else:
        show_tutor_panel(user, sinav, seviye, konu_tercihi, baslat)


main()
