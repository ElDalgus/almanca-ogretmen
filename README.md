# almanca-ogretmen

Türkçe açıklamalarla Almanca A1–B1 sınavlarına hazırlık için hesap girişli ve admin panelli Streamlit uygulaması.

## Kurulum ve çalıştırma

```bash
pip install -r requirements.txt
streamlit run app.py
```

## Gizli ayarlar (Secrets / ortam değişkenleri)

Streamlit secrets kullanmak için `.streamlit/secrets.toml` dosyasına (veya Streamlit Community Cloud **Secrets** bölümüne) şu ayarları ekleyin:

```toml
GEMINI_API_KEY = "gemini-api-anahtariniz"
ADMIN_USERNAME = "admin-kullanici-adi"
ADMIN_PASSWORD = "guclu-bir-admin-sifresi"
```

İsterseniz düz şifre yerine PBKDF2 hash kullanmak için `python3 auth.py --hash` çıktısını `ADMIN_PASSWORD_HASH` olarak tanımlayabilirsiniz:

```toml
GEMINI_API_KEY = "gemini-api-anahtariniz"
ADMIN_USERNAME = "admin-kullanici-adi"
ADMIN_PASSWORD_HASH = "pbkdf2_sha256$..."
```

Aynı değerler ortam değişkeni (`export GEMINI_API_KEY=...`, `ADMIN_USERNAME`, `ADMIN_PASSWORD` / `ADMIN_PASSWORD_HASH`) olarak da verilebilir.

> **Not:** Kullanıcı verileri yerel SQLite (`data/users.db`) dosyasında tutulur ve `.gitignore` ile repoya dahil edilmez. Streamlit Community Cloud üzerinde dosya sistemi geçici olabileceğinden uygulama uyuduğunda veya yeniden dağıtıldığında kullanıcı verileri sıfırlanabilir; admin hesabınız Secrets ayarlarından otomatik olarak tekrar oluşturulur.