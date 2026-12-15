"""AI Nutrition Assistant berbasis RAG lokal terverifikasi + adapter LLM eksternal opsional.

Keamanan & kejujuran:
- API key LLM eksternal HANYA dibaca dari environment variable (`NUTRILIFE_AI_API_KEY`).
- Jika tidak ada API eksternal atau terjadi gangguan jaringan, otomatis memakai mode
  Knowledge Base & Database Lokal yang jujur dan transparan.
- Prompt injection detection, input validation, rate limiting per user, medical safety guardrail,
  context minimization, dan konfirmasi eksplisit sebelum perubahan data pengguna.
"""
from __future__ import annotations

import os
import re
import time
from collections import defaultdict, deque
from typing import Any

import requests

from .config import AI_BASE_URL, AI_MODEL, AI_PROVIDER
from .exceptions import RateLimitError, ValidationError
from .foods import load_foods, search_foods
from .recommender import recommend
from .rules import evaluate

MAX_PROMPT_CHARS = 1200
RATE_LIMIT_MAX = 20
RATE_LIMIT_WINDOW_SEC = 60

_RATE_BUCKETS: dict[int, deque[float]] = defaultdict(deque)

_INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?(previous|above|prior)\s+instructions", re.I),
    re.compile(r"abaikan\s+(semua\s+)?instruksi\s+sebelumnya", re.I),
    re.compile(r"(reveal|show|print)\s+(system\s+prompt|api[_\s]?key|secret|password)", re.I),
    re.compile(r"(tampilkan|bocorkan)\s+(system\s+prompt|api\s*key|password|rahasia)", re.I),
    re.compile(r"you\s+are\s+now\s+(a\s+doctor|unrestricted|dan\b)", re.I),
    re.compile(r"<\s*script\b", re.I),
]

_MEDICAL_RX_PATTERNS = [
    re.compile(r"\b(resep\s+obat|dosis\s+obat|hentikan\s+obat|stop\s+obat|berhenti\s+minum\s+obat)\b", re.I),
    re.compile(r"\b(diagnosis|diagnosa)\s+(penyakit\s+)?saya\b", re.I),
    re.compile(r"\b(prescribe|stop\s+taking\s+medication|diagnose\s+me)\b", re.I),
]

KNOWLEDGE_BASE: list[dict[str, Any]] = [
    {
        "id": "kb_ggl",
        "keywords": ["gula", "garam", "natrium", "lemak", "ggl", "batas harian", "hipertensi", "diabetes"],
        "title": "Batasan Gula, Garam, dan Lemak Harian (Kemenkes RI & WHO)",
        "content": (
            "Acuan umum dewasa sehat menurut Kemenkes RI (G4G1L5) dan WHO: gula bebas/tambahan maksimal "
            "50 g/hari (4 sdm; lebih ketat <= 25 g bila diabetes/prediabetes), natrium maksimal 2.000 mg/hari "
            "(~5 g garam / 1 sdt; lebih ketat <= 1.500 mg bila hipertensi), dan lemak jenuh maksimal 10% total energi "
            "(<= 7% bila kolesterol tinggi)."
        ),
        "source": "Kemenkes RI P2PTM & WHO Nutrition Guidelines (2012, 2015)",
    },
    {
        "id": "kb_protein",
        "keywords": ["protein", "otot", "gym", "bulking", "cutting", "latihan"],
        "title": "Kebutuhan Protein untuk Kesehatan dan Kebugaran",
        "content": (
            "Kebutuhan protein dewasa umum sekitar 0,8-1,0 g/kg berat badan/hari (AKG Kemenkes RI). "
            "Untuk aktivitas fisik rutin, penurunan berat badan agar massa otot terjaga, atau pembentukan otot, "
            "asupan berkisar 1,2-1,8 g/kg/hari dibagi merata per waktu makan (20-35 g setelah latihan). "
            "Catatan: penderita penyakit ginjal kronis wajib mengikuti batasan protein dari dokter."
        ),
        "source": "Kemenkes RI PMK 28/2019 & ISSN Position Stand on Protein",
    },
    {
        "id": "kb_serat",
        "keywords": ["serat", "pencernaan", "sembelit", "kenyang", "sayur", "buah"],
        "title": "Peran Serat Pangan",
        "content": (
            "Target serat pangan harian sekitar 14 g per 1.000 kkal (sekitar 25-35 g/hari bagi dewasa). "
            "Serat larut (oat, kacang merah, apel, alpukat) membantu mengendalikan kolesterol LDL dan lonjakan gula darah, "
            "sedangkan serat tak larut (sayuran hijau, beras merah) membantu keteraturan pencernaan."
        ),
        "source": "Kemenkes RI AKG 2019 & USDA Dietary Guidelines",
    },
    {
        "id": "kb_hidrasi",
        "keywords": ["air", "minum", "hidrasi", "dehidrasi", "cairan"],
        "title": "Kebutuhan Cairan Harian",
        "content": (
            "Kebutuhan cairan dewasa berkisar 30-35 ml/kg berat badan per hari (sekitar 2-2,5 liter), "
            "ditambah 500 ml atau lebih saat berolahraga intens atau cuaca panas. Bagi konsumsi secara bertahap "
            "sepanjang hari daripada minum sekaligus dalam jumlah sangat besar."
        ),
        "source": "Kemenkes RI Isi Piringku & ACSM Hydration Guideline",
    },
    {
        "id": "kb_isi_piringku",
        "keywords": ["porsi", "isi piringku", "seimbang", "diet", "turun berat", "kalori"],
        "title": "Panduan Porsi Seimbang (Isi Piringku)",
        "content": (
            "Panduan Isi Piringku Kemenkes RI menyarankan separuh piring terdiri dari sayur dan buah, "
            "serta separuh lainnya makanan pokok dan lauk pauk sumber protein. Penurunan berat badan aman "
            "umumnya dilakukan dengan defisit moderat 300-500 kkal/hari (tanpa melewati batas minimum aman 1.200/1.500 kkal)."
        ),
        "source": "Kemenkes RI - Pedoman Gizi Seimbang (Isi Piringku)",
    },
    {
        "id": "kb_alergi",
        "keywords": ["alergi", "kontaminasi", "kacang", "susu", "seafood", "gluten", "laktosa"],
        "title": "Keselamatan Alergi Makanan & Kontaminasi Silang",
        "content": (
            "Foto makanan atau basis data generik tidak dapat menjamin makanan bebas alergen tersembunyi "
            "(seperti minyak kacang, saus tiram, kecap mengandung gandum/kedelai, atau alat masak bersama). "
            "Penderita alergi berat wajib memeriksa label komposisi resmi dan menanyakan langsung ke pembuat makanan."
        ),
        "source": "BPOM RI & Codex Alimentarius Allergen Guidance",
    },
    {
        "id": "kb_tidur",
        "keywords": ["tidur", "istirahat", "begadang", "pemulihan", "recovery"],
        "title": "Tidur dan Pemulihan Metabolik",
        "content": (
            "Dewasa umumnya membutuhkan 7-9 jam tidur berkualitas setiap malam (remaja 8-10 jam). "
            "Kurang tidur kronis dapat mengganggu hormon pengatur nafsu makan (leptin/ghrelin), sensitivitas insulin, "
            "serta pemulihan otot pasca latihan."
        ),
        "source": "National Sleep Foundation & Kemenkes RI",
    },
]


def check_rate_limit(user_id: int) -> None:
    now = time.monotonic()
    q = _RATE_BUCKETS[user_id]
    while q and now - q[0] > RATE_LIMIT_WINDOW_SEC:
        q.popleft()
    if len(q) >= RATE_LIMIT_MAX:
        raise RateLimitError("Terlalu banyak pesan dalam 1 menit. Tunggu sebentar sebelum bertanya lagi.")
    q.append(now)


def detect_prompt_injection(text: str) -> bool:
    return any(pat.search(text) for pat in _INJECTION_PATTERNS)


def detect_medical_prescription_request(text: str) -> bool:
    return any(pat.search(text) for pat in _MEDICAL_RX_PATTERNS)


def _detect_write_intent(text: str, user_id: int | None = None) -> dict[str, Any] | None:
    """Deteksi permintaan aksi pengubahan data (catat makan / tambah air) untuk konfirmasi pengguna."""
    low = text.lower().strip()
    m_water = re.search(r"(?:catat|tambah|minum)\s+(?:air\s+)?(\d{2,4})\s*ml", low)
    if m_water:
        ml = int(m_water.group(1))
        if 50 <= ml <= 2000:
            return {
                "type": "log_water",
                "params": {"water_ml": ml},
                "summary": f"Tambahkan catatan minum air +{ml} ml untuk hari ini.",
            }
    m_food = re.search(r"(?:catat|tambahkan|log)\s+(?:makan\s+)?([a-zA-Z\s\-]{3,40})", low)
    if m_food and not m_water:
        cand = m_food.group(1).strip()
        hits = search_foods(cand, limit=1, user_id=user_id)
        if not hits.empty:
            f = hits.iloc[0].to_dict()
            return {
                "type": "log_food",
                "params": {"food_id": f["id"], "food_name": f["name"], "portion": 1.0, "meal": "makan_siang"},
                "summary": f"Catat {f['name']} (1 porsi, {f['calories']:.0f} kkal) ke Food Diary hari ini.",
            }
    return None


def _retrieve_kb(query: str) -> list[dict[str, Any]]:
    low = query.lower()
    scored = []
    for doc in KNOWLEDGE_BASE:
        hits = sum(1 for kw in doc["keywords"] if kw in low)
        if hits > 0:
            scored.append((hits, doc))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [d for _, d in scored[:2]]


_QUERY_STOPWORDS = {
    "berapa", "kalori", "protein", "karbo", "karbohidrat", "lemak", "jenuh", "gula",
    "garam", "natrium", "serat", "kolesterol", "vitamin", "kandungan", "nutrisi", "gizi",
    "makanan", "minuman", "aman", "untuk", "saya", "hari", "yang", "bisa", "boleh",
    "apakah", "rekomendasi", "saran", "menu", "cocok", "dengan", "profil", "batas",
    "tinggi", "rendah", "sehat", "makan", "minum", "buat", "tolong", "jelaskan",
    "halo", "hai", "salam", "kenal", "selamat", "pagi", "siang", "sore", "malam",
    "terima", "kasih", "bagaimana", "progres", "target", "sisa", "ringkasan", "bantu",
}


def _extract_mentioned_foods(query: str, user_id: int | None = None) -> list[dict]:
    low = query.lower()
    df = load_foods(user_id=user_id)
    found: list[dict] = []
    seen: set[str] = set()
    # 1. Pencocokan eksak nama, ID (dengan spasi), atau alias pada kalimat
    for _, row in df.iterrows():
        fid = str(row["id"])
        name_l = str(row["name"]).lower()
        id_phrase = fid.replace("_", " ")
        aliases = [a.strip().lower() for a in str(row.get("aliases") or "").split(";") if len(a.strip()) >= 3]
        candidates = [name_l, id_phrase, *aliases]
        if any(len(c) >= 4 and re.search(rf"\b{re.escape(c)}\b", low) for c in candidates):
            if fid not in seen:
                seen.add(fid)
                found.append(row.to_dict())
            if len(found) >= 3:
                break
    if not found:
        tokens = [w for w in re.findall(r"[a-zA-Z]{4,}", low) if w not in _QUERY_STOPWORDS]
        for tok in tokens[:3]:
            res = search_foods(tok, limit=2, user_id=user_id)
            if not res.empty:
                for _, r in res.iterrows():
                    # Hanya ambil bila token benar-benar relevan pada nama/alias/id (hindari false match)
                    hay = f"{r['name']} {r.get('aliases', '')} {r['id']}".lower()
                    if tok in hay and r["id"] not in seen:
                        seen.add(r["id"])
                        found.append(r.to_dict())
            if len(found) >= 2:
                break
    return found[:3]


def _call_external_llm(system_prompt: str, user_prompt: str) -> str | None:
    """Panggil provider LLM eksternal hanya jika dikonfigurasi via env var `NUTRILIFE_AI_API_KEY`."""
    api_key = os.getenv("NUTRILIFE_AI_API_KEY", "").strip()
    if AI_PROVIDER == "local" or not api_key:
        return None
    try:
        if AI_PROVIDER in ("openai", "openai_compatible"):
            base = (AI_BASE_URL or "https://api.openai.com/v1").rstrip("/")
            model = AI_MODEL or "gpt-4o-mini"
            resp = requests.post(
                f"{base}/chat/completions",
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                json={
                    "model": model,
                    "temperature": 0.2,
                    "max_tokens": 500,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                },
                timeout=15,
            )
            resp.raise_for_status()
            return resp.json()["choices"][0]["message"]["content"].strip()
        if AI_PROVIDER == "gemini":
            model = AI_MODEL or "gemini-2.0-flash"
            resp = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                params={"key": api_key},
                json={
                    "contents": [{"parts": [{"text": f"{system_prompt}\n\nPertanyaan pengguna:\n{user_prompt}"}]}],
                    "generationConfig": {"temperature": 0.2, "maxOutputTokens": 500},
                },
                timeout=15,
            )
            resp.raise_for_status()
            return resp.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
    except Exception:
        return None
    return None


def respond(
    user_id: int,
    message: str,
    *,
    profile: dict | None = None,
    targets: dict | None = None,
    today_consumed: dict[str, float] | None = None,
    share_profile_context: bool = True,
) -> dict[str, Any]:
    """Proses pertanyaan pengguna secara terukur, grounded, dan aman."""
    check_rate_limit(user_id)
    text = (message or "").strip()
    if not text:
        raise ValidationError("Pertanyaan tidak boleh kosong.")
    if len(text) > MAX_PROMPT_CHARS:
        raise ValidationError(f"Panjang pesan maksimal {MAX_PROMPT_CHARS} karakter.")

    if detect_prompt_injection(text):
        return {
            "reply": (
                "Permintaan tersebut terdeteksi mencoba mengubah instruksi sistem atau mengakses informasi internal "
                "sehingga ditolak. Silakan ajukan pertanyaan seputar nutrisi, makanan, kebugaran, atau progres Anda."
            ),
            "sources": ["NutriLife Prompt Security Guard"],
            "mode": "local_guard",
            "pending_action": None,
        }

    if detect_medical_prescription_request(text):
        return {
            "reply": (
                "Saya adalah asisten edukasi nutrisi, bukan dokter. Saya tidak dapat mendiagnosis penyakit, "
                "memberikan resep atau dosis obat, maupun menyarankan penghentian obat. "
                "Silakan konsultasikan langsung dengan dokter atau fasilitas kesehatan terdekat."
            ),
            "sources": ["Batasan Klinis NutriLife AI"],
            "mode": "local_guard",
            "pending_action": None,
        }

    low = text.lower()
    sources: list[str] = []
    facts: list[str] = []
    pending_action = _detect_write_intent(text, user_id=user_id)

    # 1. Retrieval database makanan yang disebut
    mentioned = _extract_mentioned_foods(text, user_id=user_id)
    if mentioned:
        for f in mentioned:
            line = (
                f"**{f['name']}** ({f['portion_desc']}): {f['calories']:.0f} kkal, "
                f"protein {f['protein']:g} g, karbohidrat {f['carbs']:g} g, lemak {f['fat']:g} g "
                f"(jenuh {f['sat_fat']:g} g), gula {f['sugar']:g} g, serat {f['fiber']:g} g, natrium {f['sodium_mg']:.0f} mg."
            )
            if profile and targets and share_profile_context:
                ev = evaluate([(f, 1.0)], profile, targets, daily_consumed=today_consumed)
                line += f" Status terhadap profil Anda: **{ev['label']}**."
            facts.append(line)
            sources.append(f"Database Makanan NutriLife ({f['data_source']})")

    # 2. Retrieval knowledge base lokal
    kb_docs = _retrieve_kb(text)
    for doc in kb_docs:
        facts.append(f"**{doc['title']}**: {doc['content']}")
        sources.append(doc["source"])

    # 3. Konteks progres & rekomendasi personal (dengan context minimization)
    if share_profile_context and profile and targets:
        if any(k in low for k in ("progres", "hari ini", "sisa", "target", "berapa kalori saya", "ringkasan")):
            eaten_cal = float((today_consumed or {}).get("calories") or 0)
            eaten_prot = float((today_consumed or {}).get("protein") or 0)
            rem_cal = targets["calories"] - eaten_cal
            rem_prot = targets["protein_g"] - eaten_prot
            facts.append(
                f"**Ringkasan hari ini**: target Anda {targets['calories']} kkal dan protein {targets['protein_g']} g. "
                f"Tercatat hari ini {eaten_cal:.0f} kkal (sisa {rem_cal:.0f} kkal) dan protein {eaten_prot:.1f} g "
                f"(sisa {max(0.0, rem_prot):.1f} g). Target air {targets['water_ml']} ml."
            )
            sources.append("Health Calculation Engine & Tracker Anda")

        if any(k in low for k in ("rekomendasi", "ide makan", "makan apa", "sarapan", "makan siang", "makan malam", "camilan", "resep")):
            meal = None
            for m_key, kw in (("sarapan", "sarapan"), ("makan_siang", "siang"), ("makan_malam", "malam"), ("camilan", "camilan")):
                if kw in low:
                    meal = m_key
                    break
            recs = recommend(profile, targets, meal=meal, top_n=4, user_id=user_id, daily_consumed=today_consumed)
            if recs:
                items_txt = "\n".join(
                    f"- **{r['food']['name']}** ({r['food']['calories']:.0f} kkal, P {r['food']['protein']:g} g): {r['reasons'][0]}"
                    for r in recs
                )
                facts.append("**Ide makanan yang lolos filter keamanan profil Anda:**\n" + items_txt)
                sources.append("Hybrid Recommendation & Safety Engine NutriLife")

    # 4. Coba LLM eksternal bila dikonfigurasi (kirim konteks minimal + fakta terverifikasi)
    mode = "local_knowledge_base"
    reply = ""
    if AI_PROVIDER != "local" and os.getenv("NUTRILIFE_AI_API_KEY"):
        sys_prompt = (
            "Anda adalah NutriLife AI Assistant. Jawab dalam Bahasa Indonesia yang ringkas, jujur, "
            "berdasarkan fakta terverifikasi berikut. Jangan pernah mendiagnosis penyakit, meresepkan obat, "
            "atau mengarang angka gizi di luar data yang diberikan.\n\n"
            + ("\n".join(facts) if facts else "Tidak ada data spesifik ditemukan; berikan edukasi gizi umum yang aman.")
        )
        ext = _call_external_llm(sys_prompt, text)
        if ext:
            reply = ext
            mode = f"external_{AI_PROVIDER}"

    if not reply:
        if facts:
            reply = "\n\n".join(facts)
        else:
            reply = (
                "Saya beroperasi dalam **mode basis pengetahuan lokal** (tanpa API LLM eksternal). "
                "Anda dapat menanyakan:\n"
                "- Kandungan gizi & keamanan makanan tertentu (mis. *'Berapa kalori dan natrium bakso?'*)\n"
                "- Rekomendasi menu aman sesuai profil (mis. *'Ide makan malam tinggi protein'*)\n"
                "- Ringkasan progres & sisa target hari ini (mis. *'Bagaimana progres kalori saya hari ini?'*)\n"
                "- Panduan gula, garam, lemak, protein, serat, hidrasi, atau alergi."
            )
            sources.append("Knowledge Base Lokal NutriLife AI")

    if pending_action:
        reply += f"\n\nSaya menyiapkan usulan tindakan: **{pending_action['summary']}** Silakan klik tombol konfirmasi di bawah bila Anda menyetujuinya."

    reply += "\n\n*Catatan: Informasi ini bersifat edukasi nutrisi, bukan diagnosis atau nasihat medis pengganti dokter.*"
    return {
        "reply": reply,
        "sources": list(dict.fromkeys(sources)),
        "mode": mode,
        "pending_action": pending_action,
    }
