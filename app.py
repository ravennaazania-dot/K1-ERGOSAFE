import hashlib
import html
import io
import json
import os
import urllib.error
import urllib.request
import altair as alt
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

st.set_page_config(page_title="K1-ERGOSAFE", layout="wide")


DEFAULT_GEMINI_MODEL="gemini-3.1-flash-lite"

NBM_PARTS = [
    "Leher Atas",
    "Leher Bawah",
    "Bahu Kiri",
    "Bahu Kanan",
    "Lengan Atas Kiri",
    "Punggung",
    "Lengan Atas Kanan",
    "Pinggang",
    "Pantat",
    "Bokong",
    "Siku Kiri",
    "Siku Kanan",
    "Lengan Bawah Kiri",
    "Lengan Bawah Kanan",
    "Pergelangan Tangan Kiri",
    "Pergelangan Tangan Kanan",
    "Tangan Kiri",
    "Tangan Kanan",
    "Paha Kiri",
    "Paha Kanan",
    "Lutut Kiri",
    "Lutut Kanan",
    "Betis Kiri",
    "Betis Kanan",
    "Pergelangan Kaki Kiri",
    "Pergelangan Kaki Kanan",
    "Kaki Kiri",
    "Kaki Kanan",
]

# Koordinat titik 28 bagian tubuh Nordic Body Map (Tampak Belakang, viewBox 0 0 360 600)
# Kiri pasien berada di sisi kiri gambar, Kanan pasien berada di sisi kanan gambar
NBM_BODY_POINTS = {
    "Leher Atas": (180, 100),
    "Leher Bawah": (180, 126),
    "Bahu Kiri": (128, 142),
    "Bahu Kanan": (232, 142),
    "Lengan Atas Kiri": (98, 190),
    "Punggung": (180, 188),
    "Lengan Atas Kanan": (262, 190),
    "Pinggang": (180, 244),
    "Pantat": (156, 286),
    "Bokong": (204, 286),
    "Siku Kiri": (86, 238),
    "Siku Kanan": (274, 238),
    "Lengan Bawah Kiri": (76, 280),
    "Lengan Bawah Kanan": (284, 280),
    "Pergelangan Tangan Kiri": (68, 318),
    "Pergelangan Tangan Kanan": (292, 318),
    "Tangan Kiri": (62, 352),
    "Tangan Kanan": (298, 352),
    "Paha Kiri": (150, 354),
    "Paha Kanan": (210, 354),
    "Lutut Kiri": (150, 424),
    "Lutut Kanan": (210, 424),
    "Betis Kiri": (150, 486),
    "Betis Kanan": (210, 486),
    "Pergelangan Kaki Kiri": (150, 536),
    "Pergelangan Kaki Kanan": (210, 536),
    "Kaki Kiri": (142, 570),
    "Kaki Kanan": (218, 570),
}


def nbm_score_to_hex(score):
    """Interpolasi warna mulus dari hijau (1=Tidak Sakit) ke merah (4=Sangat Sakit)."""
    s = max(1.0, min(4.0, float(score)))
    stops = [
        (1.0, (34, 197, 94)),    # #22c55e - Hijau
        (2.0, (234, 179, 8)),    # #eab308 - Kuning
        (3.0, (249, 115, 22)),   # #f97316 - Oranye
        (4.0, (239, 68, 68)),    # #ef4444 - Merah
    ]
    for i in range(len(stops) - 1):
        v0, c0 = stops[i]
        v1, c1 = stops[i + 1]
        if v0 <= s <= v1:
            t = (s - v0) / (v1 - v0)
            r = int(round(c0[0] + (c1[0] - c0[0]) * t))
            g = int(round(c0[1] + (c1[1] - c0[1]) * t))
            b = int(round(c0[2] + (c1[2] - c0[2]) * t))
            return f"#{r:02x}{g:02x}{b:02x}"
    return "#ef4444"


def nbm_score_text_color(score):
    s = max(1.0, min(4.0, float(score)))
    return "#1f2937" if 1.6 <= s <= 2.4 else "#ffffff"


def nbm_score_label(score):
    s = float(score)
    if s < 1.5:
        return "Tidak Sakit"
    if s < 2.5:
        return "Agak Sakit"
    if s < 3.5:
        return "Sakit"
    return "Sangat Sakit"


def render_nbm_body_map_svg_html(score_map, title="Rata-rata Semua Responden"):
    circles_svg = []
    for part, (x, y) in NBM_BODY_POINTS.items():
        if part not in score_map:
            continue
        score = float(score_map[part])
        color = nbm_score_to_hex(score)
        text_color = nbm_score_text_color(score)
        label = nbm_score_label(score)
        radius = 10.5 + ((max(1.0, min(4.0, score)) - 1.0) / 3.0) * 3.5
        safe_part = html.escape(part)
        safe_label = html.escape(label)
        circles_svg.append(
            f'<g class="nbm-node" tabindex="0">'
            f'<circle cx="{x}" cy="{y}" r="{radius:.1f}" fill="{color}" '
            f'stroke="#ffffff" stroke-width="2" filter="url(#dotShadow)" />'
            f'<text x="{x}" y="{y + 3.2}" text-anchor="middle" '
            f'font-size="8.2" font-weight="700" fill="{text_color}">{score:.1f}</text>'
            f'<title>{safe_part}: {score:.2f} ({safe_label})</title>'
            f'</g>'
        )

    safe_title = html.escape(title)
    nodes_markup = "\n".join(circles_svg)

    return f"""
    <!DOCTYPE html>
    <html>
    <head>
      <meta charset="utf-8" />
      <style>
        body {{
          margin: 0;
          padding: 0;
          font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
          color: #1f2937;
          background: transparent;
        }}
        .map-card {{
          display: flex;
          flex-direction: column;
          align-items: center;
          background: #ffffff;
          border: 1px solid #e5e7eb;
          border-radius: 12px;
          padding: 12px 10px 8px 10px;
          box-sizing: border-box;
        }}
        .map-title {{
          font-size: 13px;
          font-weight: 700;
          color: #111827;
          margin-bottom: 2px;
          text-align: center;
        }}
        .map-sub {{
          font-size: 11px;
          color: #6b7280;
          margin-bottom: 4px;
          text-align: center;
        }}
        .nbm-node {{
          cursor: pointer;
          transition: transform 0.12s ease;
          transform-origin: center;
          transform-box: fill-box;
        }}
        .nbm-node:hover {{
          transform: scale(1.22);
        }}
        .nbm-node:hover circle {{
          stroke: #111827;
          stroke-width: 2.2;
        }}
        .hint {{
          font-size: 10.5px;
          color: #6b7280;
          margin-top: 2px;
          text-align: center;
        }}
      </style>
    </head>
    <body>
      <div class="map-card">
        <div class="map-title">Tampak Belakang (28 Titik)</div>
        <div class="map-sub">{safe_title}</div>
        <svg viewBox="0 0 360 600" width="100%" style="max-width: 320px; height: auto;" aria-label="Peta Tubuh Nordic Body Map">
          <defs>
            <linearGradient id="bodyGrad" x1="0%" y1="0%" x2="100%" y2="0%">
              <stop offset="0%" stop-color="#e5e7eb" />
              <stop offset="50%" stop-color="#f9fafb" />
              <stop offset="100%" stop-color="#e5e7eb" />
            </linearGradient>
            <filter id="dotShadow" x="-30%" y="-30%" width="160%" height="160%">
              <feDropShadow dx="0" dy="1.2" stdDeviation="1.4" flood-color="#0f172a" flood-opacity="0.22" />
            </filter>
          </defs>

          <!-- Siluet tubuh anatomis halus (tampak belakang) -->
          <g fill="url(#bodyGrad)" stroke="#64748b" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round">
            <!-- Telinga -->
            <ellipse cx="151" cy="54" rx="4.5" ry="9" />
            <ellipse cx="209" cy="54" rx="4.5" ry="9" />
            <!-- Kepala -->
            <path d="M180,22 C160,22 152,38 153,58 C154,76 164,86 180,86 C196,86 206,76 207,58 C208,38 200,22 180,22 Z" />
            <!-- Leher & Trapezius -->
            <path d="M167,82 L166,104 C160,118 140,124 126,128 C116,132 108,138 104,148 L120,148 L240,148 L256,148 C252,138 244,132 234,128 C220,124 200,118 194,104 L193,82 Z" />
            <!-- Lengan Kiri (lebih anatomis) -->
            <path d="M122,129
                     C104,136 92,154 88,180
                     C85,204 79,224 75,244
                     C71,264 66,286 60,312
                     C56,326 52,340 53,352
                     C54,362 64,366 70,358
                     C74,352 75,342 78,334
                     C82,326 84,322 76,314
                     C82,292 90,268 96,246
                     C102,226 108,208 114,190
                     L122,162 Z" />
            <!-- Lengan Kanan (lebih anatomis) -->
            <path d="M238,129
                     C256,136 268,154 272,180
                     C275,204 281,224 285,244
                     C289,264 294,286 300,312
                     C304,326 308,340 307,352
                     C306,362 296,366 290,358
                     C286,352 285,342 282,334
                     C278,326 276,322 284,314
                     C278,292 270,268 264,246
                     C258,226 252,208 246,190
                     L238,162 Z" />
            <!-- Kaki Kiri -->
            <path d="M128,302
                     C126,338 128,376 132,412
                     C134,436 130,466 132,494
                     C134,514 136,532 134,548
                     C130,564 126,576 142,578
                     C156,580 164,572 162,552
                     C162,534 164,516 168,494
                     C172,468 172,438 170,414
                     C174,382 178,346 180,316
                     L128,302 Z" />
            <!-- Kaki Kanan -->
            <path d="M232,302
                     C234,338 232,376 228,412
                     C226,436 230,466 228,494
                     C226,514 224,532 226,548
                     C230,564 234,576 218,578
                     C204,580 196,572 198,552
                     C198,534 196,516 192,494
                     C188,468 188,438 190,414
                     C186,382 182,346 180,316
                     L232,302 Z" />
            <!-- Torso, Pinggang & Pinggul -->
            <path d="M124,128
                     Q180,118 236,128
                     C248,136 248,158 240,180
                     C232,202 226,222 226,244
                     C226,264 238,284 232,308
                     C224,324 202,328 180,320
                     C158,328 136,324 128,308
                     C122,284 134,264 134,244
                     C134,222 128,202 120,180
                     C112,158 112,136 124,128 Z" />
          </g>

          <!-- Garis kontur anatomis halus (bahu, tulang belakang, glutes) -->
          <g fill="none" stroke="#cbd5e1" stroke-width="1.5" stroke-linecap="round">
            <!-- Tulang belakang -->
            <line x1="180" y1="108" x2="180" y2="262" stroke-dasharray="4 4" />
            <!-- Tulang belikat (scapula) kiri & kanan -->
            <path d="M142,152 Q158,158 164,186 Q156,198 144,184" />
            <path d="M218,152 Q202,158 196,186 Q204,198 216,184" />
            <!-- Kontur pinggang & bokong -->
            <path d="M140,264 Q160,268 178,274" />
            <path d="M220,264 Q200,268 182,274" />
            <line x1="180" y1="274" x2="180" y2="316" />
          </g>

          <!-- Label sisi Kiri / Kanan -->
          <text x="58" y="108" text-anchor="middle" font-size="11" font-weight="700" fill="#64748b">KIRI</text>
          <text x="302" y="108" text-anchor="middle" font-size="11" font-weight="700" fill="#64748b">KANAN</text>

          <!-- Titik lingkaran 28 bagian tubuh -->
          {nodes_markup}
        </svg>
        <div class="hint">Arahkan kursor ke titik lingkaran untuk detail skor.</div>
      </div>
    </body>
    </html>
    """


def render_nbm_legend_panel_html(score_map):
    ranked = sorted(
        [(p, float(s)) for p, s in score_map.items() if p in NBM_BODY_POINTS],
        key=lambda item: item[1],
        reverse=True,
    )
    top_rows_html = []
    for part, score in ranked[:8]:
        color = nbm_score_to_hex(score)
        label = nbm_score_label(score)
        safe_part = html.escape(part)
        top_rows_html.append(
            f'<div class="rank-item">'
            f'<span class="dot" style="background:{color};"></span>'
            f'<span class="part-name">{safe_part}</span>'
            f'<span class="part-score">{score:.2f}</span>'
            f'<span class="part-label">{label}</span>'
            f'</div>'
        )
    ranking_markup = "\n".join(top_rows_html)
    return f"""
    <!DOCTYPE html>
    <html>
    <head>
      <meta charset="utf-8" />
      <style>
        body {{
          margin: 0;
          padding: 0;
          font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
          color: #1f2937;
          background: transparent;
        }}
        .panel {{
          background: #ffffff;
          border: 1px solid #e5e7eb;
          border-radius: 12px;
          padding: 16px;
          box-sizing: border-box;
        }}
        .section-title {{
          font-size: 13px;
          font-weight: 700;
          margin: 0 0 10px 0;
          color: #111827;
        }}
        .legend-bar {{
          height: 12px;
          border-radius: 999px;
          background: linear-gradient(90deg, #22c55e 0%, #eab308 33%, #f97316 67%, #ef4444 100%);
          margin-bottom: 6px;
          border: 1px solid rgba(0,0,0,0.08);
        }}
        .legend-labels {{
          display: flex;
          justify-content: space-between;
          font-size: 10.5px;
          color: #4b5563;
          margin-bottom: 18px;
        }}
        .rank-item {{
          display: grid;
          grid-template-columns: 14px 1fr auto auto;
          align-items: center;
          gap: 7px;
          padding: 8px 0;
          border-bottom: 1px solid #f3f4f6;
          font-size: 12px;
        }}
        .rank-item:last-child {{
          border-bottom: none;
        }}
        .dot {{
          width: 10px;
          height: 10px;
          border-radius: 50%;
          display: inline-block;
        }}
        .part-name {{
          font-weight: 500;
          color: #111827;
        }}
        .part-score {{
          font-weight: 700;
          font-variant-numeric: tabular-nums;
          color: #111827;
        }}
        .part-label {{
          font-size: 10.5px;
          color: #6b7280;
          min-width: 72px;
          text-align: right;
        }}
      </style>
    </head>
    <body>
      <div class="panel">
        <div class="section-title">Skala Tingkat Keparahan (1 – 4)</div>
        <div class="legend-bar"></div>
        <div class="legend-labels">
          <span><b>1.0</b> Tidak Sakit</span>
          <span><b>2.0</b> Agak</span>
          <span><b>3.0</b> Sakit</span>
          <span><b>4.0</b> Sangat</span>
        </div>
        <div class="section-title">Top 8 Keluhan Tertinggi</div>
        {ranking_markup}
      </div>
    </body>
    </html>
    """


def call_gemini_nbm_recommendations(top3_items, context_label, api_key, model_name=DEFAULT_GEMINI_MODEL):
    if not api_key:
        raise ValueError("GEMINI_API_KEY belum diisi pada panel Pengaturan Gemini AI di bagian atas.")

    prompt = (
        "Anda adalah ahli ergonomi & K3. Berikan rekomendasi perbaikan ergonomi yang praktis, "
        "spesifik, dan singkat (maksimal 2 kalimat Bahasa Indonesia per bagian tubuh) "
        "untuk 3 keluhan Nordic Body Map (NBM) tertinggi berikut.\n\n"
        f"Konteks data: {context_label}\n"
        f"Top 3 keluhan:\n{json.dumps(top3_items, ensure_ascii=False)}\n\n"
        "Balas HANYA dalam format JSON array berisi objek dengan key tepat:\n"
        '  "Bagian_Tubuh" (str), "Rekomendasi" (str).'
    )

    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{model_name}:generateContent?key={api_key}"
    )
    body = json.dumps(
        {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": 0.3,
                "responseMimeType": "application/json",
            },
        }
    ).encode("utf-8")

    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=45) as resp:
            raw = resp.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Gemini API error ({e.code}): {detail}") from e
    except urllib.error.URLError as e:
        raise RuntimeError(f"Gagal terhubung ke Gemini API: {e.reason}") from e

    data = json.loads(raw)
    try:
        text = data["candidates"][0]["content"]["parts"][0]["text"]
    except (KeyError, IndexError, TypeError) as e:
        raise RuntimeError(f"Format respons Gemini tidak terduga: {data}") from e

    recs = json.loads(text)
    if not isinstance(recs, list):
        raise RuntimeError("Respons JSON Gemini bukan array.")
    return recs


HIRADC_BASE_REQUIRED = [
    "Aktivitas",
    "Bahaya",
]

HIRADC_COLUMNS = [
    "Aktivitas",
    "Bahaya",
    "Risiko",
    "Kemungkinan",
    "Keparahan",
    "Pengendalian",
]

def read_uploaded_file(uploaded_file):
    if uploaded_file.name.lower().endswith(".csv"):
        return pd.read_csv(uploaded_file)
    return pd.read_excel(uploaded_file)


def kategori_risiko_nbm(skor):
    if skor <= 49:
        return "Rendah"
    elif skor <= 70:
        return "Sedang"
    elif skor <= 91:
        return "Tinggi"
    else:
        return "Sangat Tinggi"


def kategori_risiko_hiradc(skor):
    if pd.isna(skor) or skor <= 0:
        return "Belum Dinilai"
    if skor <= 4:
        return "Rendah"
    elif skor <= 9:
        return "Sedang"
    elif skor <= 16:
        return "Tinggi"
    else:
        return "Ekstrem"


def is_valid_scale_1_5(val):
    num = pd.to_numeric(val, errors="coerce")
    return pd.notna(num) and 1 <= num <= 5


def is_blank_text(val):
    return pd.isna(val) or str(val).strip() == ""


def prepare_hiradc_working_df(df):
    working = df.copy()
    for col in HIRADC_COLUMNS:
        if col not in working.columns:
            working[col] = pd.NA

    # Keep known HIRADC columns first, preserve any extra columns after them
    extra_cols = [c for c in working.columns if c not in HIRADC_COLUMNS]
    working = working[HIRADC_COLUMNS + extra_cols].copy()

    working["Kemungkinan"] = pd.to_numeric(working["Kemungkinan"], errors="coerce")
    working["Keparahan"] = pd.to_numeric(working["Keparahan"], errors="coerce")
    working.loc[~working["Kemungkinan"].between(1, 5), "Kemungkinan"] = pd.NA
    working.loc[~working["Keparahan"].between(1, 5), "Keparahan"] = pd.NA
    working["Kemungkinan"] = working["Kemungkinan"].astype("Int64")
    working["Keparahan"] = working["Keparahan"].astype("Int64")

    for text_col in ["Aktivitas", "Bahaya", "Risiko", "Pengendalian"]:
        working[text_col] = working[text_col].fillna("").astype(str).str.strip()

    sumber_list = []
    disetujui_list = []
    for _, row in working.iterrows():
        complete = (
            not is_blank_text(row["Risiko"])
            and is_valid_scale_1_5(row["Kemungkinan"])
            and is_valid_scale_1_5(row["Keparahan"])
        )
        if complete:
            sumber_list.append("Manual")
            disetujui_list.append(True)
        else:
            sumber_list.append("Perlu Dilengkapi")
            disetujui_list.append(False)

    working["Sumber_LS"] = sumber_list
    working["Alasan_AI"] = ""
    working["Disetujui"] = disetujui_list
    return working


def get_row_incomplete_mask(df):
    return (
        df["Risiko"].apply(is_blank_text)
        | ~df["Kemungkinan"].apply(is_valid_scale_1_5)
        | ~df["Keparahan"].apply(is_valid_scale_1_5)
    )


def get_default_gemini_api_key():
    env_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if env_key:
        return env_key
    try:
        secret_key = st.secrets.get("GEMINI_API_KEY", "")
        if secret_key:
            return str(secret_key).strip()
    except Exception:
        pass
    return ""


def call_gemini_suggest_hiradc(rows_payload, api_key, model_name=DEFAULT_GEMINI_MODEL):
    if not api_key:
        raise ValueError("GEMINI_API_KEY belum diisi.")

    rubric = (
        "Anda adalah ahli K3 (ISO 45001 / HIRADC). Tugas Anda memberikan DRAFT rekomendasi "
        "Risiko, Kemungkinan (L: 1-5), Keparahan (S: 1-5), dan Pengendalian (jika kosong) "
        "untuk setiap baris HIRADC yang belum lengkap.\n\n"
        "Skala Kemungkinan (L):\n"
        "1 = Sangat Jarang (hampir tidak pernah terjadi)\n"
        "2 = Jarang (mungkin terjadi sesekali)\n"
        "3 = Mungkin/Sedang (dapat terjadi beberapa kali)\n"
        "4 = Sering (kemungkinan besar terjadi)\n"
        "5 = Sangat Sering (hampir pasti terjadi)\n\n"
        "Skala Keparahan (S):\n"
        "1 = Tidak Signifikan (luka ringan tanpa kehilangan hari kerja)\n"
        "2 = Minor (P3K / cedera ringan)\n"
        "3 = Sedang (perawatan medis / kehilangan hari kerja)\n"
        "4 = Berat (cacat permanen / cedera serius)\n"
        "5 = Katastropik (kematian / kerusakan besar)\n\n"
        "Aturan:\n"
        "- Jangan mengubah index baris.\n"
        "- Jika kolom sudah terisi pada input, pertahankan atau gunakan sebagai konteks.\n"
        "- Berikan alasan singkat (1 kalimat Bahasa Indonesia) mengapa L dan S dipilih.\n"
        "- Balas HANYA dalam format JSON array berisi objek dengan key tepat:\n"
        '  "index" (int), "Risiko" (str), "Kemungkinan" (int 1-5), '
        '"Keparahan" (int 1-5), "Pengendalian" (str), "Alasan_AI" (str).\n\n'
        f"Data baris:\n{json.dumps(rows_payload, ensure_ascii=False)}"
    )

    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{model_name}:generateContent?key={api_key}"
    )
    body = json.dumps(
        {
            "contents": [{"parts": [{"text": rubric}]}],
            "generationConfig": {
                "temperature": 0.2,
                "responseMimeType": "application/json",
            },
        }
    ).encode("utf-8")

    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=45) as resp:
            raw = resp.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Gemini API error ({e.code}): {detail}") from e
    except urllib.error.URLError as e:
        raise RuntimeError(f"Gagal terhubung ke Gemini API: {e.reason}") from e

    data = json.loads(raw)
    try:
        text = data["candidates"][0]["content"]["parts"][0]["text"]
    except (KeyError, IndexError, TypeError) as e:
        raise RuntimeError(f"Format respons Gemini tidak terduga: {data}") from e

    suggestions = json.loads(text)
    if not isinstance(suggestions, list):
        raise RuntimeError("Respons JSON Gemini bukan array.")
    return suggestions


def apply_hiradc_suggestions(working_df, suggestions):
    updated = working_df.copy()
    applied = 0
    for item in suggestions:
        idx = item.get("index")
        if idx not in updated.index:
            continue
        changed = False
        if is_blank_text(updated.at[idx, "Risiko"]) and item.get("Risiko"):
            updated.at[idx, "Risiko"] = str(item["Risiko"]).strip()
            changed = True
        if not is_valid_scale_1_5(updated.at[idx, "Kemungkinan"]):
            l_val = pd.to_numeric(item.get("Kemungkinan"), errors="coerce")
            if pd.notna(l_val) and 1 <= int(round(l_val)) <= 5:
                updated.at[idx, "Kemungkinan"] = int(round(l_val))
                changed = True
        if not is_valid_scale_1_5(updated.at[idx, "Keparahan"]):
            s_val = pd.to_numeric(item.get("Keparahan"), errors="coerce")
            if pd.notna(s_val) and 1 <= int(round(s_val)) <= 5:
                updated.at[idx, "Keparahan"] = int(round(s_val))
                changed = True
        if is_blank_text(updated.at[idx, "Pengendalian"]) and item.get("Pengendalian"):
            updated.at[idx, "Pengendalian"] = str(item["Pengendalian"]).strip()
            changed = True

        if changed or item.get("Alasan_AI"):
            updated.at[idx, "Alasan_AI"] = str(item.get("Alasan_AI", "")).strip()
            updated.at[idx, "Sumber_LS"] = "Draft AI (terinput otomatis)"
            updated.at[idx, "Disetujui"] = False
            applied += 1
    return updated, applied


def to_excel_bytes(sheets):
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        for sheet_name, dataframe in sheets.items():
            dataframe.to_excel(writer, sheet_name=sheet_name[:31], index=False)
    buffer.seek(0)
    return buffer.getvalue()


st.title("K1-ERGOSAFE")
st.subheader("Risk Assessment System")

default_gemini_key = get_default_gemini_api_key()
with st.expander(
    "Pengaturan Gemini AI (digunakan untuk rekomendasi NBM & draft otomatis HIRADC)",
    expanded=not bool(default_gemini_key),
):
    top_ai_col1, top_ai_col2 = st.columns([2, 1])
    gemini_api_key = top_ai_col1.text_input(
        "GEMINI_API_KEY (atau atur di .streamlit/secrets.toml / environment variable)",
        value=default_gemini_key,
        type="password",
        key="global_gemini_api_key",
    )
    gemini_model = top_ai_col2.text_input(
        "Model Gemini",
        value=DEFAULT_GEMINI_MODEL,
        key="global_gemini_model",
    )
    if gemini_api_key.strip():
        st.caption("Status: API key terdeteksi dan siap digunakan.")
    else:
        st.caption("Status: API key belum diisi.")

st.divider()

# ========================
# 1. ANALISIS NBM
# ========================
st.header("1. Analisis Nordic Body Map (NBM)")
st.write(
    "Format kolom yang dibutuhkan: Responden, Departemen, dan 28 bagian tubuh "
    "(nilai skala 1-4: 1=Tidak Sakit, 2=Agak Sakit, 3=Sakit, 4=Sangat Sakit)."
)

nbm_ctrl1, nbm_ctrl2, nbm_ctrl3 = st.columns([2.2, 1, 1])
nbm_use_dummy = nbm_ctrl1.checkbox("Gunakan data contoh NBM (dummy_nbm.csv)", value=True)
try:
    _nbm_dummy_df = pd.read_csv("dummy_nbm.csv")
    nbm_ctrl2.download_button(
        label="Unduh Contoh CSV",
        data=_nbm_dummy_df.to_csv(index=False).encode("utf-8"),
        file_name="dummy_nbm.csv",
        mime="text/csv",
        key="dl_dummy_nbm_csv",
        use_container_width=True,
    )
    nbm_ctrl3.download_button(
        label="Unduh Contoh Excel",
        data=to_excel_bytes({"Dummy_NBM": _nbm_dummy_df}),
        file_name="dummy_nbm.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        key="dl_dummy_nbm_xlsx",
        use_container_width=True,
    )
except Exception as e:
    st.error(f"Gagal menyiapkan file dummy NBM: {e}")
nbm_file = st.file_uploader("Upload file NBM (CSV atau Excel)", type=["csv", "xlsx", "xls"], key="nbm")

nbm_df = None
if nbm_file is not None:
    try:
        nbm_df = read_uploaded_file(nbm_file)
    except Exception as e:
        st.error(f"Gagal membaca file NBM: {e}")
elif nbm_use_dummy:
    try:
        nbm_df = pd.read_csv("dummy_nbm.csv")
    except Exception as e:
        st.error(f"Gagal membaca dummy_nbm.csv: {e}")

nbm_result = None
nbm_summary = None

if nbm_df is not None:
    available_parts = [col for col in NBM_PARTS if col in nbm_df.columns]
    if len(available_parts) == 0:
        st.error("Kolom bagian tubuh NBM tidak ditemukan pada file yang diunggah.")
    else:
        nbm_result = nbm_df.copy()
        for col in available_parts:
            nbm_result[col] = pd.to_numeric(nbm_result[col], errors="coerce").fillna(0)

        nbm_result["Total_Skor"] = nbm_result[available_parts].sum(axis=1)
        nbm_result["Rata_Rata_Skor"] = nbm_result[available_parts].mean(axis=1).round(2)
        nbm_result["Kategori_Risiko"] = nbm_result["Total_Skor"].apply(kategori_risiko_nbm)

        nbm_summary = pd.DataFrame({
            "Bagian_Tubuh": available_parts,
            "Total_Skor": [nbm_result[col].sum() for col in available_parts],
            "Rata_Rata": [round(nbm_result[col].mean(), 2) for col in available_parts],
            "Skor_Maks": [nbm_result[col].max() for col in available_parts],
        }).sort_values(by="Rata_Rata", ascending=False).reset_index(drop=True)

        col1, col2, col3 = st.columns(3)
        col1.metric("Jumlah Responden", len(nbm_result))
        col2.metric("Rata-rata Total Skor", round(nbm_result["Total_Skor"].mean(), 2))
        col3.metric("Keluhan Tertinggi", nbm_summary.iloc[0]["Bagian_Tubuh"])

        st.write("Data dan Hasil Penilaian NBM")
        st.dataframe(nbm_result, use_container_width=True)

        st.write("Ringkasan Skor per Bagian Tubuh")
        st.dataframe(nbm_summary, use_container_width=True)

        st.write("Peta Tubuh Ergonomi (Nordic Body Map)")
        opsi_peta = ["Rata-rata Semua Responden"]
        if "Responden" in nbm_result.columns:
            opsi_peta.extend(nbm_result["Responden"].astype(str).tolist())
        pilihan_peta = st.selectbox(
            "Pilih data yang ditampilkan pada peta tubuh:",
            options=opsi_peta,
            key="nbm_body_map_selector",
        )

        if pilihan_peta == "Rata-rata Semua Responden":
            body_score_map = dict(zip(nbm_summary["Bagian_Tubuh"], nbm_summary["Rata_Rata"]))
            map_title = f"Rata-rata ({len(nbm_result)} responden)"
        else:
            row_selected = nbm_result[nbm_result["Responden"].astype(str) == pilihan_peta].iloc[0]
            body_score_map = {part: float(row_selected[part]) for part in available_parts}
            dept_info = f" — {row_selected['Departemen']}" if "Departemen" in nbm_result.columns else ""
            map_title = f"Responden {pilihan_peta}{dept_info}"

        body_map_col1, body_map_col2, body_map_col3 = st.columns([1.2, 0.95, 1.15])

        with body_map_col1:
            body_map_svg_html = render_nbm_body_map_svg_html(body_score_map, title=map_title)
            components.html(body_map_svg_html, height=580, scrolling=False)

        with body_map_col2:
            legend_panel_html = render_nbm_legend_panel_html(body_score_map)
            components.html(legend_panel_html, height=580, scrolling=False)

        with body_map_col3:
            top3_sorted = sorted(
                [(p, float(s)) for p, s in body_score_map.items() if p in NBM_BODY_POINTS],
                key=lambda item: item[1],
                reverse=True,
            )[:3]

            with st.container(border=True):
                st.markdown("**Top 3 Teratas & Rekomendasi Perbaikan**")
                for rank_idx, (part, score) in enumerate(top3_sorted, start=1):
                    dot_color = nbm_score_to_hex(score)
                    label = nbm_score_label(score)
                    st.markdown(
                        f'<div style="display:flex;align-items:center;gap:8px;margin-bottom:6px;font-size:13px;">'
                        f'<span style="width:10px;height:10px;border-radius:50%;background:{dot_color};display:inline-block;flex-shrink:0;"></span>'
                        f'<span><b>{rank_idx}. {html.escape(part)}</b> — {score:.2f} '
                        f'<span style="color:#6b7280;font-size:11.5px;">({label})</span></span>'
                        f'</div>',
                        unsafe_allow_html=True,
                    )

                if "nbm_ai_recs" not in st.session_state:
                    st.session_state["nbm_ai_recs"] = {}

                if st.button("Lihat Rekomendasi Perbaikan", key="btn_nbm_ai_recs", use_container_width=True):
                    top3_payload = [
                        {
                            "Bagian_Tubuh": p,
                            "Skor": round(s, 2),
                            "Kategori": nbm_score_label(s),
                        }
                        for p, s in top3_sorted
                    ]
                    with st.spinner("Menghasilkan rekomendasi perbaikan dengan Gemini AI..."):
                        try:
                            recs = call_gemini_nbm_recommendations(
                                top3_payload,
                                context_label=map_title,
                                api_key=gemini_api_key.strip(),
                                model_name=gemini_model.strip() or DEFAULT_GEMINI_MODEL,
                            )
                            st.session_state["nbm_ai_recs"][pilihan_peta] = recs
                        except Exception as e:
                            st.error(f"Gagal mengambil rekomendasi Gemini AI: {e}")

                saved_recs = st.session_state["nbm_ai_recs"].get(pilihan_peta)
                if saved_recs:
                    st.divider()
                    st.caption("Rekomendasi AI (Gemini):")
                    for rec in saved_recs:
                        part_name = str(rec.get("Bagian_Tubuh", "")).strip()
                        rec_text = str(rec.get("Rekomendasi", "")).strip()
                        st.markdown(f"**{part_name}**  \n{rec_text}")
                else:
                    st.caption("Klik tombol di atas untuk membuat rekomendasi perbaikan ergonomi berbasis Gemini AI.")

        chart_col1, chart_col2 = st.columns(2)
        with chart_col1:
            st.write("Visualisasi Rata-rata Skor per Bagian Tubuh")
            nbm_part_chart = (
                alt.Chart(nbm_summary)
                .mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4)
                .encode(
                    x=alt.X("Bagian_Tubuh:N", sort="-y", title="Bagian Tubuh", axis=alt.Axis(labelAngle=-45)),
                    y=alt.Y("Rata_Rata:Q", title="Rata-rata Skor", scale=alt.Scale(domain=[0, 4])),
                    color=alt.Color(
                        "Rata_Rata:Q",
                        title="Skor",
                        scale=alt.Scale(
                            domain=[1, 2, 3, 4],
                            range=["#22c55e", "#eab308", "#f97316", "#ef4444"],
                        ),
                    ),
                    tooltip=["Bagian_Tubuh", "Rata_Rata", "Total_Skor", "Skor_Maks"],
                )
                .properties(height=320)
            )
            st.altair_chart(nbm_part_chart, use_container_width=True)
        with chart_col2:
            st.write("Visualisasi Distribusi Kategori Risiko NBM")
            nbm_dist_df = nbm_result["Kategori_Risiko"].value_counts().reset_index()
            nbm_dist_df.columns = ["Kategori_Risiko", "Jumlah"]
            nbm_risk_order = ["Rendah", "Sedang", "Tinggi", "Sangat Tinggi"]
            nbm_risk_colors = ["#22c55e", "#eab308", "#f97316", "#ef4444"]
            nbm_dist_chart = (
                alt.Chart(nbm_dist_df)
                .mark_bar(cornerRadiusTopLeft=6, cornerRadiusTopRight=6)
                .encode(
                    x=alt.X("Kategori_Risiko:N", sort=nbm_risk_order, title="Kategori Risiko", axis=alt.Axis(labelAngle=0)),
                    y=alt.Y("Jumlah:Q", title="Jumlah Responden"),
                    color=alt.Color(
                        "Kategori_Risiko:N",
                        title="Kategori",
                        scale=alt.Scale(domain=nbm_risk_order, range=nbm_risk_colors),
                        legend=None,
                    ),
                    tooltip=["Kategori_Risiko", "Jumlah"],
                )
                .properties(height=320)
            )
            st.altair_chart(nbm_dist_chart, use_container_width=True)

st.divider()

# ========================
# 2. ANALISIS HIRADC
# ========================
st.header("2. Analisis HIRADC")
st.write(
    "Format kolom wajib: Aktivitas, Bahaya. "
    "Kolom Risiko, Kemungkinan (1-5), Keparahan (1-5), dan Pengendalian boleh kosong "
    "untuk dilengkapi manual atau dibantu rekomendasi draft Gemini AI (dengan tinjauan & persetujuan admin)."
)

hiradc_ctrl1, hiradc_ctrl2, hiradc_ctrl3 = st.columns([2.2, 1, 1])
hiradc_use_dummy = hiradc_ctrl1.checkbox("Gunakan data contoh HIRADC (dummy_hiradc.csv)", value=True)
try:
    _hiradc_dummy_df = pd.read_csv("dummy_hiradc.csv")
    hiradc_ctrl2.download_button(
        label="Unduh Contoh CSV",
        data=_hiradc_dummy_df.to_csv(index=False).encode("utf-8"),
        file_name="dummy_hiradc.csv",
        mime="text/csv",
        key="dl_dummy_hiradc_csv",
        use_container_width=True,
    )
    hiradc_ctrl3.download_button(
        label="Unduh Contoh Excel",
        data=to_excel_bytes({"Dummy_HIRADC": _hiradc_dummy_df}),
        file_name="dummy_hiradc.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        key="dl_dummy_hiradc_xlsx",
        use_container_width=True,
    )
except Exception as e:
    st.error(f"Gagal menyiapkan file dummy HIRADC: {e}")
hiradc_file = st.file_uploader("Upload file HIRADC (CSV atau Excel)", type=["csv", "xlsx", "xls"], key="hiradc")

hiradc_df = None
hiradc_source_sig = None
if hiradc_file is not None:
    try:
        file_bytes = hiradc_file.getvalue()
        hiradc_source_sig = f"upload:{hiradc_file.name}:{hashlib.md5(file_bytes).hexdigest()}"
        hiradc_df = read_uploaded_file(hiradc_file)
    except Exception as e:
        st.error(f"Gagal membaca file HIRADC: {e}")
elif hiradc_use_dummy:
    try:
        hiradc_source_sig = "dummy:dummy_hiradc.csv"
        hiradc_df = pd.read_csv("dummy_hiradc.csv")
    except Exception as e:
        st.error(f"Gagal membaca dummy_hiradc.csv: {e}")

hiradc_result = None
hiradc_summary = None

if hiradc_df is not None:
    missing_base = [col for col in HIRADC_BASE_REQUIRED if col not in hiradc_df.columns]
    if missing_base:
        st.error(f"Kolom wajib HIRADC belum lengkap: {', '.join(missing_base)}")
    else:
        if (
            st.session_state.get("hiradc_source_sig") != hiradc_source_sig
            or "hiradc_working_df" not in st.session_state
        ):
            st.session_state["hiradc_working_df"] = prepare_hiradc_working_df(hiradc_df)
            st.session_state["hiradc_source_sig"] = hiradc_source_sig

        working_df = st.session_state["hiradc_working_df"]
        incomplete_mask = get_row_incomplete_mask(working_df)
        unapproved_mask = ~working_df["Disetujui"].fillna(False).astype(bool)
        needs_attention = bool(incomplete_mask.any() or unapproved_mask.any())

        if incomplete_mask.any():
            st.warning(
                f"Ditemukan {int(incomplete_mask.sum())} baris HIRADC yang belum lengkap "
                "(Risiko, Kemungkinan, atau Keparahan kosong/tidak valid). "
                "Lengkapi manual pada tabel di bawah atau gunakan rekomendasi draft Gemini AI."
            )
        elif unapproved_mask.any():
            st.info(
                f"Ada {int(unapproved_mask.sum())} baris yang menunggu tinjauan & persetujuan admin "
                "sebelum masuk ke laporan final."
            )

        # Panel Gemini AI (otomatis terbuka bila ada baris kosong)
        if incomplete_mask.any():
            with st.expander("Rekomendasi Draft Otomatis dengan Gemini AI", expanded=True):
                st.caption(
                    "AI hanya mengisi kolom yang kosong sebagai DRAFT dan diberi tanda "
                    "**(terinput otomatis)**. Admin tetap wajib meninjau, mengedit jika perlu, "
                    "dan mencentang kolom Disetujui. API key diambil dari panel Pengaturan Gemini AI di bagian atas."
                )
                if st.button("Sarankan Risiko / L / S dengan Gemini AI"):
                    rows_payload = []
                    for idx, row in working_df[incomplete_mask].iterrows():
                        rows_payload.append(
                            {
                                "index": int(idx),
                                "Aktivitas": str(row["Aktivitas"]),
                                "Bahaya": str(row["Bahaya"]),
                                "Risiko": str(row["Risiko"]),
                                "Kemungkinan": None if pd.isna(row["Kemungkinan"]) else int(row["Kemungkinan"]),
                                "Keparahan": None if pd.isna(row["Keparahan"]) else int(row["Keparahan"]),
                                "Pengendalian": str(row["Pengendalian"]),
                            }
                        )
                    with st.spinner("Meminta rekomendasi draft dari Gemini AI..."):
                        try:
                            suggestions = call_gemini_suggest_hiradc(
                                rows_payload,
                                api_key=gemini_api_key.strip(),
                                model_name=gemini_model.strip() or DEFAULT_GEMINI_MODEL,
                            )
                            updated_df, applied_count = apply_hiradc_suggestions(working_df, suggestions)
                            st.session_state["hiradc_working_df"] = updated_df
                            st.success(
                                f"Berhasil mengisi draft AI untuk {applied_count} baris. "
                                "Silakan tinjau, edit, lalu setujui pada tabel di bawah."
                            )
                            st.rerun()
                        except Exception as e:
                            st.error(f"Gagal mengambil rekomendasi Gemini AI: {e}")

        # Editor Tinjau, Edit & Setujui
        show_editor = st.checkbox(
            "Tinjau / Edit / Setujui baris HIRADC",
            value=needs_attention,
            key="hiradc_show_editor",
        )
        if show_editor:
            st.write("Tinjau, edit nilai bila perlu, dan centang **Disetujui** setelah diperiksa admin:")
            edited_df = st.data_editor(
                working_df,
                use_container_width=True,
                hide_index=True,
                key="hiradc_data_editor",
                column_config={
                    "Aktivitas": st.column_config.TextColumn("Aktivitas", disabled=False),
                    "Bahaya": st.column_config.TextColumn("Bahaya", disabled=False),
                    "Risiko": st.column_config.TextColumn("Risiko", disabled=False),
                    "Kemungkinan": st.column_config.NumberColumn(
                        "Kemungkinan (L: 1-5)", min_value=1, max_value=5, step=1
                    ),
                    "Keparahan": st.column_config.NumberColumn(
                        "Keparahan (S: 1-5)", min_value=1, max_value=5, step=1
                    ),
                    "Pengendalian": st.column_config.TextColumn("Pengendalian", disabled=False),
                    "Sumber_LS": st.column_config.TextColumn("Sumber L/S", disabled=True),
                    "Alasan_AI": st.column_config.TextColumn("Alasan AI", disabled=True),
                    "Disetujui": st.column_config.CheckboxColumn("Disetujui"),
                },
            )

            # Perbarui status sumber & simpan perubahan edit
            edited_df = edited_df.copy()
            for idx in edited_df.index:
                prev_row = working_df.loc[idx]
                curr_row = edited_df.loc[idx]
                complete = (
                    not is_blank_text(curr_row["Risiko"])
                    and is_valid_scale_1_5(curr_row["Kemungkinan"])
                    and is_valid_scale_1_5(curr_row["Keparahan"])
                )
                prev_l = None if pd.isna(prev_row["Kemungkinan"]) else int(prev_row["Kemungkinan"])
                curr_l = None if pd.isna(curr_row["Kemungkinan"]) else int(curr_row["Kemungkinan"])
                prev_s = None if pd.isna(prev_row["Keparahan"]) else int(prev_row["Keparahan"])
                curr_s = None if pd.isna(curr_row["Keparahan"]) else int(curr_row["Keparahan"])
                edited_fields = (
                    str(curr_row["Risiko"]).strip() != str(prev_row["Risiko"]).strip()
                    or curr_l != prev_l
                    or curr_s != prev_s
                )
                if not complete:
                    edited_df.at[idx, "Disetujui"] = False
                    edited_df.at[idx, "Sumber_LS"] = "Perlu Dilengkapi"
                elif bool(curr_row["Disetujui"]):
                    if prev_row["Sumber_LS"] == "Draft AI (terinput otomatis)":
                        edited_df.at[idx, "Sumber_LS"] = "Disetujui Admin (terinput otomatis)"
                    elif prev_row["Sumber_LS"] == "Perlu Dilengkapi" or edited_fields:
                        edited_df.at[idx, "Sumber_LS"] = "Disetujui Admin"
                elif edited_fields:
                    if "(terinput otomatis)" in str(prev_row["Sumber_LS"]):
                        edited_df.at[idx, "Sumber_LS"] = "Draft AI (terinput otomatis)"
                    else:
                        edited_df.at[idx, "Sumber_LS"] = "Manual (Belum Disetujui)"

            st.session_state["hiradc_working_df"] = edited_df
            working_df = edited_df

            btn_col1, btn_col2 = st.columns([1, 3])
            if btn_col1.button("Setujui Semua Baris Lengkap"):
                approved_df = working_df.copy()
                for idx, row in approved_df.iterrows():
                    complete = (
                        not is_blank_text(row["Risiko"])
                        and is_valid_scale_1_5(row["Kemungkinan"])
                        and is_valid_scale_1_5(row["Keparahan"])
                    )
                    if complete and not bool(row["Disetujui"]):
                        approved_df.at[idx, "Disetujui"] = True
                        if approved_df.at[idx, "Sumber_LS"] == "Draft AI (terinput otomatis)":
                            approved_df.at[idx, "Sumber_LS"] = "Disetujui Admin (terinput otomatis)"
                        elif approved_df.at[idx, "Sumber_LS"] != "Manual":
                            approved_df.at[idx, "Sumber_LS"] = "Disetujui Admin"
                st.session_state["hiradc_working_df"] = approved_df
                st.rerun()

        # Perhitungan deterministik Skor Risiko (L x S) di Python
        hiradc_result = working_df.copy()
        l_num = pd.to_numeric(hiradc_result["Kemungkinan"], errors="coerce")
        s_num = pd.to_numeric(hiradc_result["Keparahan"], errors="coerce")
        hiradc_result["Skor_Risiko"] = (l_num * s_num).astype("Int64")
        hiradc_result["Tingkat_Risiko"] = hiradc_result["Skor_Risiko"].apply(kategori_risiko_hiradc)

        scored_df = hiradc_result.dropna(subset=["Skor_Risiko"])
        approved_count = int(hiradc_result["Disetujui"].fillna(False).astype(bool).sum())
        total_count = len(hiradc_result)

        hiradc_summary = (
            hiradc_result["Tingkat_Risiko"]
            .value_counts()
            .reset_index()
        )
        hiradc_summary.columns = ["Tingkat_Risiko", "Jumlah"]

        col1, col2, col3, col4 = st.columns(4)
        col1.metric("Jumlah Bahaya Teridentifikasi", total_count)
        col2.metric("Baris Disetujui", f"{approved_count}/{total_count}")
        col3.metric(
            "Rata-rata Skor Risiko",
            round(float(scored_df["Skor_Risiko"].mean()), 2) if not scored_df.empty else 0,
        )
        col4.metric(
            "Skor Risiko Tertinggi",
            int(scored_df["Skor_Risiko"].max()) if not scored_df.empty else 0,
        )

        st.write("Data dan Hasil Penilaian HIRADC")
        st.dataframe(hiradc_result, use_container_width=True)

        st.write("Ringkasan Distribusi Tingkat Risiko HIRADC")
        st.dataframe(hiradc_summary, use_container_width=True)

        h_chart1, h_chart2 = st.columns(2)
        hiradc_risk_order = ["Belum Dinilai", "Rendah", "Sedang", "Tinggi", "Ekstrem"]
        hiradc_risk_colors = ["#94a3b8", "#22c55e", "#eab308", "#f97316", "#ef4444"]
        with h_chart1:
            st.write("Visualisasi Skor Risiko per Aktivitas")
            if not scored_df.empty:
                h_act_df = scored_df.copy()
                h_act_df["Skor_Risiko"] = h_act_df["Skor_Risiko"].astype(float)
                h_act_chart = (
                    alt.Chart(h_act_df)
                    .mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4)
                    .encode(
                        x=alt.X("Aktivitas:N", sort="-y", title="Aktivitas", axis=alt.Axis(labelAngle=-35)),
                        y=alt.Y("Skor_Risiko:Q", title="Skor Risiko (L × S)", scale=alt.Scale(domain=[0, 25])),
                        color=alt.Color(
                            "Tingkat_Risiko:N",
                            title="Tingkat Risiko",
                            scale=alt.Scale(domain=hiradc_risk_order, range=hiradc_risk_colors),
                        ),
                        tooltip=["Aktivitas", "Kemungkinan", "Keparahan", "Skor_Risiko", "Tingkat_Risiko"],
                    )
                    .properties(height=320)
                )
                st.altair_chart(h_act_chart, use_container_width=True)
            else:
                st.info("Belum ada skor risiko lengkap untuk ditampilkan.")
        with h_chart2:
            st.write("Visualisasi Distribusi Tingkat Risiko HIRADC")
            h_dist_chart = (
                alt.Chart(hiradc_summary)
                .mark_bar(cornerRadiusTopLeft=6, cornerRadiusTopRight=6)
                .encode(
                    x=alt.X("Tingkat_Risiko:N", sort=hiradc_risk_order, title="Tingkat Risiko", axis=alt.Axis(labelAngle=0)),
                    y=alt.Y("Jumlah:Q", title="Jumlah Bahaya"),
                    color=alt.Color(
                        "Tingkat_Risiko:N",
                        title="Tingkat Risiko",
                        scale=alt.Scale(domain=hiradc_risk_order, range=hiradc_risk_colors),
                        legend=None,
                    ),
                    tooltip=["Tingkat_Risiko", "Jumlah"],
                )
                .properties(height=320)
            )
            st.altair_chart(h_dist_chart, use_container_width=True)

st.divider()

# ========================
# 3. EKSPOR LAPORAN
# ========================
st.header("3. Ekspor Laporan Analisis")

opsi_laporan = []
if nbm_result is not None:
    opsi_laporan.extend(["Hasil NBM", "Ringkasan NBM per Bagian Tubuh"])
if hiradc_result is not None:
    opsi_laporan.extend(["Hasil HIRADC", "Ringkasan HIRADC"])

if not opsi_laporan:
    st.warning("Belum ada data analisis untuk diekspor.")
else:
    if hiradc_result is not None:
        pending_export = int((~hiradc_result["Disetujui"].fillna(False).astype(bool)).sum())
        if pending_export > 0:
            st.warning(
                f"Catatan: {pending_export} baris HIRADC belum disetujui admin. "
                "Kolom Sumber_LS, Alasan_AI, dan Disetujui akan tetap disertakan pada laporan."
            )
    pilihan_bagian = st.multiselect(
        "Pilih bagian laporan yang ingin disertakan:",
        options=opsi_laporan,
        default=opsi_laporan,
    )
    format_ekspor = st.radio("Pilih format file laporan:", ["CSV", "Excel (XLSX)"])
    nama_file = st.text_input("Nama file laporan (tanpa ekstensi):", value="laporan_k3_ergonomi")

    sheets = {}
    if "Hasil NBM" in pilihan_bagian and nbm_result is not None:
        sheets["Hasil_NBM"] = nbm_result
    if "Ringkasan NBM per Bagian Tubuh" in pilihan_bagian and nbm_summary is not None:
        sheets["Ringkasan_NBM"] = nbm_summary
    if "Hasil HIRADC" in pilihan_bagian and hiradc_result is not None:
        sheets["Hasil_HIRADC"] = hiradc_result
    if "Ringkasan HIRADC" in pilihan_bagian and hiradc_summary is not None:
        sheets["Ringkasan_HIRADC"] = hiradc_summary

    if not sheets:
        st.warning("Pilih minimal satu bagian laporan untuk diekspor.")
    elif format_ekspor == "Excel (XLSX)":
        excel_data = to_excel_bytes(sheets)
        st.download_button(
            label="Download Laporan Excel (XLSX)",
            data=excel_data,
            file_name=f"{nama_file}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
    else:
        csv_parts = []
        for name, dataframe in sheets.items():
            csv_parts.append(f"=== {name} ===")
            csv_parts.append(dataframe.to_csv(index=False))
        csv_data = "\n".join(csv_parts).encode("utf-8")
        st.download_button(
            label="Download Laporan CSV",
            data=csv_data,
            file_name=f"{nama_file}.csv",
            mime="text/csv",
        )
