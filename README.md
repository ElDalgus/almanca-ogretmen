# almanca-ogretmen

Türkçe açıklamalarla Almanca A1–B1 sınavlarına hazırlık için Streamlit uygulaması.

## Kurulum ve çalıştırma

```bash
pip install -r requirements.txt
streamlit run app.py
```

Gemini API anahtarını ortam değişkeni olarak tanımlayın:

```bash
export GEMINI_API_KEY="api-anahtarınız"
```

Streamlit secrets kullanmak için `.streamlit/secrets.toml` dosyasına şu satırı ekleyin:

```toml
GEMINI_API_KEY = "api-anahtarınız"
```