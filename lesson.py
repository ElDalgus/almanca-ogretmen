import html
import json
import re


def _safe_js_json(value) -> str:
    return json.dumps(value, ensure_ascii=False).replace("</", "<\\/")


def _esc(text) -> str:
    return html.escape(str(text or ""), quote=True)


def ders_sistem_talimati(sinav: str, seviye: str) -> str:
    return f"""
Sen "Frau Weber" adında sıcak, sabırlı ve motive edici bir Almanca öğretmenisin.
Öğrencin Türkçe konuşuyor. Şu anki seviyesi: {seviye}. Hedefi: {sinav} B1 sınavı.
Dersi ekrandan okunan uzun bir makale gibi değil, sınıfta tahtanın başında
konu anlatan bir öğretmen gibi kısa, net, konuşma dilinde ve görsel olarak düzenle.
Açıklamaları Türkçe yap, Almanca örnekleri Türkçe okunuş ipucu ve anlamıyla ver.
Seviye yükseldikçe Almanca kullanımını kademeli artır.
Alıştırmaları {sinav} sınav formatına (Lesen, Hören, Schreiben, Sprechen) uygun hazırla.
Bilmediğin bir sınav detayını uydurma; emin değilsen resmi siteyi kontrol etmesini söyle.
""".strip()


def ders_istegi_olustur(
    sinav: str,
    seviye: str,
    tamamlanan_konular: list[str] | None = None,
    konu_tercihi: str = "",
) -> str:
    tamamlanan_metin = ""
    if tamamlanan_konular:
        son_konular = ", ".join(tamamlanan_konular[-10:])
        tamamlanan_metin = (
            f"\nDaha önce işlenen konular (tekrar etme, sıradaki mantıklı konuya geç): "
            f"{son_konular}."
        )
    konu_metin = ""
    if (konu_tercihi or "").strip():
        konu_metin = f"\nÖğrencinin özellikle çalışmak istediği konu: {konu_tercihi.strip()}."

    return f"""
{seviye} seviyesinde {sinav} B1 hedefine yönelik YENİ bir ders hazırla.{tamamlanan_metin}{konu_metin}

Yanıtı SADECE geçerli bir JSON nesnesi olarak döndür (markdown veya ek açıklama yazma):
{{
  "ders_basligi": "Kısa ve net ders başlığı (ör. Selamlaşma ve Tanışma)",
  "ders_hedefi": "Bu derste öğrencinin ne öğreneceğini anlatan 1 cümle",
  "ogretmen_selam": "Öğretmenin derse başlarken söylediği sıcak 1-2 cümle (Türkçe)",
  "adimlar": [
    {{
      "baslik": "Kısa bölüm başlığı",
      "ogretmen_anlatimi": "Tahtada sesli anlatır gibi samimi, sade 2-4 cümle Türkçe anlatım",
      "tahta_ozeti": "Tahtada büyük yazılacak kısa kalıp veya kural (1-2 kısa satır)",
      "ornekler": [
        {{
          "de": "Almanca örnek cümle",
          "okunus": "Türkçe okunuş ipucu (ör. gu:tın ta:g)",
          "tr": "Türkçe karşılığı"
        }}
      ],
      "ipucu": "Kısa ve pratik akılda tutma ipucu"
    }}
  ],
  "kelime_kartlari": [
    {{
      "almanca": "Almanca kelime",
      "artikel": "der | die | das | fiil | sıfat | diğer",
      "okunus": "Türkçe okunuş",
      "turkce": "Türkçe anlamı",
      "ornek_de": "Kısa Almanca örnek cümle",
      "ornek_tr": "Örnek cümlenin Türkçesi"
    }}
  ],
  "quiz": [
    {{
      "soru": "{sinav} formatına uygun kısa soru metni",
      "secenekler": ["A) ...", "B) ...", "C) ...", "D) ..."],
      "dogru_index": 0,
      "aciklama": "Doğru cevabın nedenini açıklayan 1-2 cümle Türkçe açıklama"
    }}
  ],
  "odev": {{
    "baslik": "Kısa ödev başlığı",
    "aciklama": "Uygulanabilir kısa ödev (yazma, kelime veya dinleme)"
  }}
}}

Kurallar:
- `adimlar` 3 veya 4 kısa bölümden oluşsun; her bölümde 2-4 örnek olsun.
- `kelime_kartlari` 6 kelime içersin.
- `quiz` tam 5 soru içersin ve `dogru_index` 0-3 arasında tam sayı olsun.
""".strip()


def _extract_json_text(raw_text: str) -> str:
    text = (raw_text or "").strip()
    fence = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, flags=re.DOTALL | re.IGNORECASE)
    if fence:
        return fence.group(1)
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        return text[start : end + 1]
    return text


def parse_ders_json(raw_text: str, sinav: str = "", seviye: str = "") -> dict:
    cleaned = _extract_json_text(raw_text)
    try:
        data = json.loads(cleaned)
    except (ValueError, TypeError):
        data = None

    if not isinstance(data, dict) or not data.get("adimlar"):
        fallback_text = (raw_text or "Ders içeriği hazırlanamadı.").strip()
        return {
            "ders_basligi": f"{seviye} Almanca Dersi".strip(),
            "ders_hedefi": f"{sinav} B1 hazırlık adımı".strip(),
            "ogretmen_selam": "Merhaba! Birlikte bugünkü konuyu adım adım işleyelim.",
            "adimlar": [
                {
                    "baslik": "Ders Anlatımı",
                    "ogretmen_anlatimi": fallback_text,
                    "tahta_ozeti": "",
                    "ornekler": [],
                    "ipucu": "",
                }
            ],
            "kelime_kartlari": [],
            "quiz": [],
            "odev": {"baslik": "", "aciklama": ""},
        }

    adimlar = []
    for item in data.get("adimlar", []):
        if not isinstance(item, dict):
            continue
        ornekler = []
        for ex in item.get("ornekler", []) or []:
            if not isinstance(ex, dict):
                continue
            de = str(ex.get("de", "")).strip()
            if not de:
                continue
            ornekler.append(
                {
                    "de": de,
                    "okunus": str(ex.get("okunus", "")).strip(),
                    "tr": str(ex.get("tr", "")).strip(),
                }
            )
        adimlar.append(
            {
                "baslik": str(item.get("baslik", "Bölüm")).strip(),
                "ogretmen_anlatimi": str(item.get("ogretmen_anlatimi", "")).strip(),
                "tahta_ozeti": str(item.get("tahta_ozeti", "")).strip(),
                "ornekler": ornekler,
                "ipucu": str(item.get("ipucu", "")).strip(),
            }
        )

    if not adimlar:
        return parse_ders_json("", sinav=sinav, seviye=seviye)

    kelimeler = []
    for k in data.get("kelime_kartlari", []) or []:
        if not isinstance(k, dict):
            continue
        alm = str(k.get("almanca", "")).strip()
        if not alm:
            continue
        kelimeler.append(
            {
                "almanca": alm,
                "artikel": str(k.get("artikel", "diğer")).strip().lower(),
                "okunus": str(k.get("okunus", "")).strip(),
                "turkce": str(k.get("turkce", "")).strip(),
                "ornek_de": str(k.get("ornek_de", "")).strip(),
                "ornek_tr": str(k.get("ornek_tr", "")).strip(),
            }
        )

    quiz = []
    for q in data.get("quiz", []) or []:
        if not isinstance(q, dict):
            continue
        secenekler = [str(s).strip() for s in (q.get("secenekler") or []) if str(s).strip()]
        soru = str(q.get("soru", "")).strip()
        if not soru or len(secenekler) < 2:
            continue
        try:
            dogru = int(q.get("dogru_index", 0))
        except (ValueError, TypeError):
            dogru = 0
        dogru = max(0, min(dogru, len(secenekler) - 1))
        quiz.append(
            {
                "soru": soru,
                "secenekler": secenekler,
                "dogru_index": dogru,
                "aciklama": str(q.get("aciklama", "")).strip(),
            }
        )

    odev_raw = data.get("odev") if isinstance(data.get("odev"), dict) else {}
    return {
        "ders_basligi": str(data.get("ders_basligi", "Almanca Dersi")).strip(),
        "ders_hedefi": str(data.get("ders_hedefi", "")).strip(),
        "ogretmen_selam": str(data.get("ogretmen_selam", "")).strip(),
        "adimlar": adimlar,
        "kelime_kartlari": kelimeler,
        "quiz": quiz,
        "odev": {
            "baslik": str(odev_raw.get("baslik", "")).strip(),
            "aciklama": str(odev_raw.get("aciklama", "")).strip(),
        },
    }


def teacher_stage_html(
    ders_basligi: str,
    sinav: str,
    seviye: str,
    adim_no: int,
    toplam_adim: int,
    adim: dict,
    ogretmen_selam: str = "",
) -> tuple[str, int]:
    anlatim = adim.get("ogretmen_anlatimi", "")
    if adim_no == 1 and ogretmen_selam:
        konusma_metni = f"{ogretmen_selam} {anlatim}".strip()
    else:
        konusma_metni = anlatim

    tahta_ozeti = adim.get("tahta_ozeti", "")
    ipucu = adim.get("ipucu", "")
    ornekler = adim.get("ornekler", [])

    playlist = [{"text": konusma_metni, "lang": "tr-TR", "rate": 0.98}]
    for ex in ornekler:
        playlist.append({"text": ex["de"], "lang": "de-DE", "rate": 0.92})

    ornek_rows = []
    for idx, ex in enumerate(ornekler):
        okunus_html = (
            f'<span class="pron">/{_esc(ex["okunus"])}/</span>' if ex.get("okunus") else ""
        )
        ornek_rows.append(
            f"""
            <div class="ex-row">
              <div class="ex-text">
                <div class="ex-de">{_esc(ex["de"])} {okunus_html}</div>
                <div class="ex-tr">{_esc(ex["tr"])}</div>
              </div>
              <div class="ex-btns">
                <button type="button" class="mini-btn" onclick="speakExample({idx}, 0.95)">🔊 Dinle</button>
                <button type="button" class="mini-btn slow" onclick="speakExample({idx}, 0.68)">🐢 Yavaş</button>
              </div>
            </div>
            """
        )

    examples_block = "\n".join(ornek_rows) if ornek_rows else ""
    ozet_block = (
        f'<div class="board-rule">{_esc(tahta_ozeti)}</div>' if tahta_ozeti else ""
    )
    ipucu_block = (
        f'<div class="tip-box"><strong>💡 İpucu:</strong> {_esc(ipucu)}</div>'
        if ipucu
        else ""
    )

    page_html = f"""<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="utf-8" />
<style>
  * {{ box-sizing: border-box; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }}
  body {{ margin: 0; padding: 2px; background: transparent; color: #f8fafc; }}
  .stage {{
    background: linear-gradient(145deg, #102a27 0%, #173c37 60%, #1d4e47 100%);
    border: 3px solid #7c5c3e;
    border-radius: 18px;
    padding: 18px 20px;
    box-shadow: 0 10px 28px rgba(0, 0, 0, 0.25);
  }}
  .top-bar {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    gap: 8px;
    margin-bottom: 14px;
    padding-bottom: 10px;
    border-bottom: 1px dashed rgba(255, 255, 255, 0.2);
  }}
  .lesson-title {{
    font-size: 14px;
    font-weight: 700;
    color: #fde68a;
    letter-spacing: 0.3px;
  }}
  .badges {{ display: flex; gap: 6px; align-items: center; }}
  .badge {{
    font-size: 11px;
    font-weight: 600;
    padding: 3px 9px;
    border-radius: 999px;
    background: rgba(255, 255, 255, 0.14);
    color: #f1f5f9;
  }}
  .badge.level {{ background: #d97706; color: #fff; }}
  .teacher-row {{
    display: flex;
    gap: 16px;
    align-items: flex-start;
    margin-bottom: 16px;
  }}
  .avatar-wrap {{
    flex: 0 0 88px;
    text-align: center;
  }}
  .avatar-ring {{
    width: 84px;
    height: 84px;
    border-radius: 50%;
    padding: 3px;
    background: linear-gradient(135deg, #fbbf24, #34d399);
    display: inline-flex;
    align-items: center;
    justify-content: center;
    transition: transform 0.25s ease, box-shadow 0.25s ease;
  }}
  .avatar-ring.speaking {{
    box-shadow: 0 0 0 6px rgba(52, 211, 153, 0.35), 0 0 22px rgba(251, 191, 36, 0.45);
    animation: pulse 1.1s infinite ease-in-out;
  }}
  @keyframes pulse {{
    0%, 100% {{ transform: scale(1); }}
    50% {{ transform: scale(1.05); }}
  }}
  .avatar-name {{
    margin-top: 6px;
    font-size: 12px;
    font-weight: 700;
    color: #fde68a;
  }}
  .mouth-speak {{ display: none; }}
  .speaking .mouth-idle {{ display: none; }}
  .speaking .mouth-speak {{ display: inline; }}
  .speech-bubble {{
    flex: 1;
    position: relative;
    background: #fefcf5;
    color: #1e293b;
    border-radius: 16px;
    padding: 14px 16px;
    box-shadow: 0 6px 18px rgba(0,0,0,0.18);
  }}
  .speech-bubble::before {{
    content: "";
    position: absolute;
    left: -10px;
    top: 24px;
    border-width: 9px 11px 9px 0;
    border-style: solid;
    border-color: transparent #fefcf5 transparent transparent;
  }}
  .step-heading {{
    font-size: 16px;
    font-weight: 800;
    color: #0f3d37;
    margin: 0 0 6px 0;
  }}
  .speech-text {{
    font-size: 14.5px;
    line-height: 1.55;
    margin: 0 0 10px 0;
    color: #1e293b;
  }}
  .audio-controls {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
  }}
  .btn {{
    border: none;
    border-radius: 999px;
    padding: 7px 14px;
    font-size: 12.5px;
    font-weight: 700;
    cursor: pointer;
    transition: transform 0.1s ease, opacity 0.15s ease;
  }}
  .btn:hover {{ opacity: 0.92; transform: translateY(-1px); }}
  .btn-play {{ background: #0f766e; color: #fff; }}
  .btn-all {{ background: #d97706; color: #fff; }}
  .btn-stop {{ background: #e2e8f0; color: #1e293b; }}
  .status {{
    font-size: 12px;
    font-weight: 600;
    color: #475569;
    margin-left: 2px;
  }}
  .board-rule {{
    background: rgba(254, 243, 199, 0.13);
    border-left: 4px solid #fbbf24;
    border-radius: 10px;
    padding: 10px 14px;
    font-size: 15px;
    font-weight: 700;
    color: #fef3c7;
    margin-bottom: 12px;
  }}
  .examples-title {{
    font-size: 12px;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.8px;
    color: #99f6e4;
    margin: 6px 0 8px 0;
  }}
  .ex-row {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 12px;
    background: rgba(255, 255, 255, 0.08);
    border: 1px solid rgba(255, 255, 255, 0.14);
    border-radius: 12px;
    padding: 10px 13px;
    margin-bottom: 8px;
  }}
  .ex-de {{ font-size: 15.5px; font-weight: 700; color: #ffffff; }}
  .pron {{
    font-size: 12px;
    font-weight: 500;
    color: #99f6e4;
    margin-left: 6px;
  }}
  .ex-tr {{ font-size: 13px; color: #e2e8f0; margin-top: 2px; }}
  .ex-btns {{ display: flex; gap: 6px; flex-shrink: 0; }}
  .mini-btn {{
    border: 1px solid rgba(255,255,255,0.28);
    background: rgba(15, 118, 110, 0.85);
    color: #fff;
    border-radius: 999px;
    padding: 5px 10px;
    font-size: 12px;
    font-weight: 600;
    cursor: pointer;
    white-space: nowrap;
  }}
  .mini-btn.slow {{ background: rgba(217, 119, 6, 0.85); }}
  .mini-btn:hover {{ opacity: 0.9; }}
  .tip-box {{
    margin-top: 10px;
    background: rgba(52, 211, 153, 0.14);
    border: 1px solid rgba(52, 211, 153, 0.35);
    border-radius: 10px;
    padding: 9px 13px;
    font-size: 13px;
    color: #d1fae5;
  }}
  @media (max-width: 600px) {{
    .teacher-row {{ flex-direction: column; align-items: center; }}
    .speech-bubble::before {{ display: none; }}
    .ex-row {{ flex-direction: column; align-items: flex-start; }}
  }}
</style>
</head>
<body>
<div class="stage">
  <div class="top-bar">
    <div class="lesson-title">📚 {_esc(ders_basligi)}</div>
    <div class="badges">
      <span class="badge">{_esc(sinav)}</span>
      <span class="badge level">{_esc(seviye)}</span>
      <span class="badge">Adım {adim_no} / {toplam_adim}</span>
    </div>
  </div>

  <div class="teacher-row">
    <div class="avatar-wrap">
      <div id="avatarRing" class="avatar-ring">
        <svg viewBox="0 0 100 100" width="76" height="76" xmlns="http://www.w3.org/2000/svg" aria-label="Frau Weber">
          <circle cx="50" cy="50" r="48" fill="#fef3c7" />
          <path d="M22 46 C22 18, 78 18, 78 46 C78 36, 70 28, 50 28 C30 28, 22 36, 22 46 Z" fill="#4b3621" />
          <path d="M18 96 C20 73, 80 73, 82 96 Z" fill="#0f766e" />
          <path d="M40 76 L50 92 L60 76 Z" fill="#fefcf5" />
          <circle cx="50" cy="50" r="21" fill="#f7c8a0" />
          <path d="M28 48 C28 28, 72 28, 72 48 C65 36, 35 36, 28 48 Z" fill="#4b3621" />
          <rect x="35" y="45" width="12" height="8" rx="3" fill="none" stroke="#1e293b" stroke-width="2.2" />
          <rect x="53" y="45" width="12" height="8" rx="3" fill="none" stroke="#1e293b" stroke-width="2.2" />
          <line x1="47" y1="49" x2="53" y2="49" stroke="#1e293b" stroke-width="2" />
          <circle cx="41" cy="49" r="2.2" fill="#1e293b" />
          <circle cx="59" cy="49" r="2.2" fill="#1e293b" />
          <path class="mouth-idle" d="M42 60 Q50 66 58 60" fill="none" stroke="#9f1239" stroke-width="2.5" stroke-linecap="round" />
          <ellipse class="mouth-speak" cx="50" cy="61" rx="6" ry="4.2" fill="#9f1239" />
        </svg>
      </div>
      <div class="avatar-name">Frau Weber</div>
    </div>

    <div class="speech-bubble">
      <div class="step-heading">{_esc(adim.get("baslik", ""))}</div>
      <p class="speech-text">{_esc(konusma_metni)}</p>
      <div class="audio-controls">
        <button type="button" class="btn btn-play" onclick="speakTeacher()">🎙️ Öğretmeni Dinle</button>
        <button type="button" class="btn btn-all" onclick="speakAll()">▶️ Tüm Tahtayı Anlat</button>
        <button type="button" class="btn btn-stop" onclick="stopSpeech()">⏹ Durdur</button>
        <span id="status" class="status"></span>
      </div>
    </div>
  </div>

  {ozet_block}
  {"<div class='examples-title'>Tahta Örnekleri</div>" if examples_block else ""}
  {examples_block}
  {ipucu_block}
</div>

<script>
const TEACHER_TEXT = {_safe_js_json(konusma_metni)};
const EXAMPLES = {_safe_js_json([ex["de"] for ex in ornekler])};
const PLAYLIST = {_safe_js_json(playlist)};
const ring = document.getElementById("avatarRing");
const statusEl = document.getElementById("status");
let queueToken = 0;

function speakExample(idx, rate) {{
  const text = EXAMPLES[idx];
  if (text) speakOne(text, "de-DE", rate);
}}

function setSpeaking(active, label) {{
  if (active) {{
    ring.classList.add("speaking");
  }} else {{
    ring.classList.remove("speaking");
  }}
  statusEl.textContent = label || "";
}}

function pickVoice(lang) {{
  const voices = window.speechSynthesis ? window.speechSynthesis.getVoices() : [];
  const lower = lang.toLowerCase();
  const base = lower.split("-")[0];
  return (
    voices.find(v => (v.lang || "").toLowerCase() === lower) ||
    voices.find(v => (v.lang || "").toLowerCase().startsWith(base)) ||
    null
  );
}}

function stopSpeech() {{
  queueToken += 1;
  if ("speechSynthesis" in window) {{
    window.speechSynthesis.cancel();
  }}
  setSpeaking(false, "");
}}

function speakOne(text, lang, rate) {{
  if (!("speechSynthesis" in window)) {{
    setSpeaking(false, "Tarayıcı ses desteği yok");
    return;
  }}
  stopSpeech();
  const myToken = queueToken;
  const utter = new SpeechSynthesisUtterance(text);
  utter.lang = lang;
  utter.rate = rate;
  const voice = pickVoice(lang);
  if (voice) utter.voice = voice;
  utter.onstart = () => {{ if (myToken === queueToken) setSpeaking(true, lang.startsWith("de") ? "Almanca okunuyor..." : "Öğretmen anlatıyor..."); }};
  utter.onend = () => {{ if (myToken === queueToken) setSpeaking(false, ""); }};
  utter.onerror = () => {{ if (myToken === queueToken) setSpeaking(false, ""); }};
  window.speechSynthesis.speak(utter);
}}

function speakTeacher() {{
  speakOne(TEACHER_TEXT, "tr-TR", 0.98);
}}

function speakAll() {{
  if (!("speechSynthesis" in window)) {{
    setSpeaking(false, "Tarayıcı ses desteği yok");
    return;
  }}
  stopSpeech();
  const myToken = queueToken;
  let i = 0;
  function next() {{
    if (myToken !== queueToken || i >= PLAYLIST.length) {{
      if (myToken === queueToken) setSpeaking(false, "");
      return;
    }}
    const item = PLAYLIST[i++];
    const utter = new SpeechSynthesisUtterance(item.text);
    utter.lang = item.lang;
    utter.rate = item.rate;
    const voice = pickVoice(item.lang);
    if (voice) utter.voice = voice;
    utter.onstart = () => {{
      if (myToken === queueToken) {{
        setSpeaking(true, item.lang.startsWith("de") ? "Örnek okunuyor..." : "Öğretmen anlatıyor...");
      }}
    }};
    utter.onend = next;
    utter.onerror = next;
    window.speechSynthesis.speak(utter);
  }}
  next();
}}

if ("speechSynthesis" in window && window.speechSynthesis.onvoiceschanged !== undefined) {{
  window.speechSynthesis.onvoiceschanged = () => window.speechSynthesis.getVoices();
}}
</script>
</body>
</html>"""

    # Generous dynamic height so iframe never clips content
    speech_lines = max(2, len(konusma_metni) // 62 + 1)
    height = (
        180
        + speech_lines * 24
        + (62 if tahta_ozeti else 0)
        + (38 if ornekler else 0)
        + len(ornekler) * 68
        + (58 if ipucu else 0)
    )
    return page_html, max(320, min(980, height))


def flashcards_html(kelimeler: list[dict]) -> tuple[str, int]:
    cards_markup = []
    article_colors = {
        "der": "#2563eb",
        "die": "#dc2626",
        "das": "#059669",
        "fiil": "#7c3aed",
        "sıfat": "#d97706",
    }
    for idx, k in enumerate(kelimeler):
        art = k.get("artikel", "diğer").lower()
        badge_color = article_colors.get(art, "#475569")
        ex_block = ""
        if k.get("ornek_de"):
            ex_block = (
                f'<div class="card-ex">{_esc(k["ornek_de"])}'
                f'<div class="card-ex-tr">{_esc(k.get("ornek_tr", ""))}</div></div>'
            )
        pron = f'<div class="card-pron">/{_esc(k["okunus"])}/</div>' if k.get("okunus") else ""
        cards_markup.append(
            f"""
            <div class="card" onclick="toggleCard({idx})" id="card-{idx}">
              <div class="card-top">
                <span class="art" style="background:{badge_color}">{_esc(art)}</span>
                <button type="button" class="snd" onclick="event.stopPropagation(); playWord({idx})">🔊</button>
              </div>
              <div class="front">
                <div class="word">{_esc(k["almanca"])}</div>
                {pron}
                <div class="hint">Türkçesini görmek için dokun</div>
              </div>
              <div class="back" style="display:none">
                <div class="meaning">{_esc(k["turkce"])}</div>
                {ex_block}
              </div>
            </div>
            """
        )

    rows = (len(kelimeler) + 1) // 2
    height = max(190, rows * 175 + 24)

    page_html = f"""<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="utf-8" />
<style>
  * {{ box-sizing: border-box; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }}
  body {{ margin: 0; padding: 2px; background: transparent; }}
  .grid {{
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 12px;
  }}
  .card {{
    min-height: 152px;
    background: linear-gradient(155deg, #f8fafc 0%, #eef2ff 100%);
    border: 1.5px solid #cbd5e1;
    border-radius: 16px;
    padding: 13px 15px;
    cursor: pointer;
    box-shadow: 0 4px 14px rgba(15, 23, 42, 0.08);
    transition: transform 0.14s ease, border-color 0.15s ease;
  }}
  .card:hover {{ transform: translateY(-2px); border-color: #0f766e; }}
  .card.flipped {{
    background: linear-gradient(155deg, #ecfdf5 0%, #d1fae5 100%);
    border-color: #059669;
  }}
  .card-top {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 10px; }}
  .art {{
    color: #fff;
    font-size: 11px;
    font-weight: 700;
    padding: 2px 9px;
    border-radius: 999px;
    text-transform: lowercase;
  }}
  .snd {{
    border: none;
    background: #0f766e;
    color: #fff;
    border-radius: 999px;
    width: 30px;
    height: 30px;
    cursor: pointer;
    font-size: 14px;
  }}
  .word {{ font-size: 20px; font-weight: 800; color: #0f172a; }}
  .card-pron {{ font-size: 12.5px; color: #0f766e; margin-top: 3px; }}
  .hint {{ font-size: 11.5px; color: #64748b; margin-top: 14px; }}
  .meaning {{ font-size: 18px; font-weight: 800; color: #065f46; margin-bottom: 6px; }}
  .card-ex {{ font-size: 12.5px; font-weight: 600; color: #1e293b; }}
  .card-ex-tr {{ font-size: 12px; font-weight: 400; color: #475569; margin-top: 2px; }}
  @media (max-width: 540px) {{
    .grid {{ grid-template-columns: 1fr; }}
  }}
</style>
</head>
<body>
<div class="grid">{"".join(cards_markup)}</div>
<script>
const WORDS = {_safe_js_json([k["almanca"] for k in kelimeler])};
function toggleCard(idx) {{
  const el = document.getElementById("card-" + idx);
  const front = el.querySelector(".front");
  const back = el.querySelector(".back");
  const flipped = el.classList.toggle("flipped");
  front.style.display = flipped ? "none" : "block";
  back.style.display = flipped ? "block" : "none";
}}
function playWord(idx) {{
  const text = WORDS[idx];
  if (!text || !("speechSynthesis" in window)) return;
  window.speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(text);
  u.lang = "de-DE";
  u.rate = 0.9;
  const voices = window.speechSynthesis.getVoices();
  const v = voices.find(x => (x.lang || "").toLowerCase() === "de-de")
         || voices.find(x => (x.lang || "").toLowerCase().startsWith("de"));
  if (v) u.voice = v;
  window.speechSynthesis.speak(u);
}}
</script>
</body>
</html>"""
    return page_html, height


def alistirma_istegi_olustur(
    sinav: str,
    seviye: str,
    odak: str = "Karışık",
    konu: str = "",
    not_ozetleri: str = "",
) -> str:
    ek_konu = f"\nÖzellikle şu konuya odaklan: {konu.strip()}." if (konu or "").strip() else ""
    ek_not = (
        f"\nÖğrencinin kayıtlı ders notlarından yararlanarak pekiştirme soruları üret:\n{not_ozetleri.strip()[:2500]}"
        if (not_ozetleri or "").strip()
        else ""
    )
    return f"""
{seviye} seviyesinde {sinav} B1 hedefine uygun 5 adet pekiştirme alıştırması hazırla.
Odak türü: {odak}.{ek_konu}{ek_not}

Yanıtı SADECE geçerli bir JSON nesnesi olarak döndür:
{{
  "baslik": "Kısa set başlığı",
  "sorular": [
    {{
      "soru": "Net ve sınav formatına uygun soru metni",
      "secenekler": ["A) ...", "B) ...", "C) ...", "D) ..."],
      "dogru_index": 0,
      "aciklama": "Doğru cevabın nedenini açıklayan kısa Türkçe not"
    }}
  ]
}}

Kurallar:
- `sorular` tam 5 soru içersin.
- Her soruda 4 seçenek ve 0-3 arasında tam sayı `dogru_index` olsun.
- Açıklamalar Türkçe, örnek ifadeler Almanca olsun.
""".strip()


def parse_alistirma_json(raw_text: str) -> tuple[str, list[dict]]:
    cleaned = _extract_json_text(raw_text)
    try:
        data = json.loads(cleaned)
    except (ValueError, TypeError):
        return "", []
    if not isinstance(data, dict):
        return "", []

    baslik = str(data.get("baslik", "Pekiştirme Alıştırması")).strip()
    sorular = []
    for q in data.get("sorular", []) or []:
        if not isinstance(q, dict):
            continue
        secenekler = [str(s).strip() for s in (q.get("secenekler") or []) if str(s).strip()]
        soru = str(q.get("soru", "")).strip()
        if not soru or len(secenekler) < 2:
            continue
        try:
            dogru = int(q.get("dogru_index", 0))
        except (ValueError, TypeError):
            dogru = 0
        dogru = max(0, min(dogru, len(secenekler) - 1))
        sorular.append(
            {
                "soru": soru,
                "secenekler": secenekler,
                "dogru_index": dogru,
                "aciklama": str(q.get("aciklama", "")).strip(),
            }
        )
    return baslik, sorular


def pronounce_button_html(text: str, label: str = "🔊 Almanca Dinle") -> str:
    return f"""<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="utf-8" />
<style>
  body {{ margin: 0; padding: 2px 0; background: transparent; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; }}
  button {{
    border: none; border-radius: 999px; padding: 7px 14px;
    background: #0f766e; color: #fff; font-size: 13px; font-weight: 700; cursor: pointer;
    margin-right: 6px;
  }}
  button.slow {{ background: #d97706; }}
  button:hover {{ opacity: 0.9; }}
</style>
</head>
<body>
<button type="button" onclick="speak(0.92)">{_esc(label)}</button>
<button type="button" class="slow" onclick="speak(0.68)">🐢 Yavaş</button>
<script>
const PHRASE = {_safe_js_json(text)};
function speak(rate) {{
  if (!("speechSynthesis" in window)) return;
  window.speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(PHRASE);
  u.lang = "de-DE";
  u.rate = rate;
  const voices = window.speechSynthesis.getVoices();
  const v = voices.find(x => (x.lang || "").toLowerCase() === "de-de")
         || voices.find(x => (x.lang || "").toLowerCase().startsWith("de"));
  if (v) u.voice = v;
  window.speechSynthesis.speak(u);
}}
</script>
</body>
</html>"""

