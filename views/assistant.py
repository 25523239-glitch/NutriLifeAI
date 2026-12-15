"""AI Nutrition Assistant: chatbot edukasi nutrisi berbasis RAG lokal + LLM eksternal opsional."""
from __future__ import annotations

import streamlit as st

from nutrilife import assistant, db, design_system, ui
from nutrilife.config import AI_PROVIDER
from nutrilife.exceptions import RateLimitError, ValidationError
from nutrilife.foods import get_food
from nutrilife.timeutil import iso

design_system.render_page_header(
    "AI Nutrition Assistant",
    "Tanyakan kandungan gizi, kesesuaian makanan dengan profil, ide menu, atau ringkasan progres Anda. Jawaban selalu berlandaskan data terverifikasi dan tidak menggantikan dokter.",
)

if not ui.require_profile():
    st.stop()

u = ui.user()
prof = ui.profile()
tg = ui.targets(prof)
prefs = ui.preferences()

c_top1, c_top2 = st.columns([2.5, 1.5], vertical_alignment="center")
mode_label = "Basis Pengetahuan & Database Lokal (Offline-Ready)" if AI_PROVIDER == "local" else f"Provider Eksternal ({AI_PROVIDER}) dengan fallback lokal"
c_top1.caption(f"Mode aktif: **{mode_label}**")
share_ctx = c_top2.toggle(
    "Izinkan akses konteks profil & progres saya",
    value=bool(prefs.get("ai_share_profile", True)),
    help="Jika dimatikan, asisten hanya menjawab edukasi umum dan data katalog makanan tanpa membaca profil Anda.",
)
if share_ctx != bool(prefs.get("ai_share_profile", True)):
    db.save_preferences(u["id"], ai_share_profile=share_ctx)

# Manajemen percakapan
convs = db.get_ai_conversations(u["id"], limit=15)
if not convs:
    cid = db.create_ai_conversation(u["id"], "Diskusi Nutrisi Utama")
    convs = db.get_ai_conversations(u["id"], limit=15)

cc1, cc2 = st.columns([3, 1], vertical_alignment="bottom")
conv_ids = [c["id"] for c in convs]
cur_cid = cc1.selectbox(
    "Percakapan",
    conv_ids,
    format_func=lambda i: next(c["title"] for c in convs if c["id"] == i),
)
if cc2.button("Percakapan Baru", icon=":material/add_comment:", width="stretch"):
    new_id = db.create_ai_conversation(u["id"], f"Diskusi {iso(ui.user_today())}")
    st.session_state.pop("ai_pending_action", None)
    st.rerun()

# Tampilkan riwayat pesan
messages = db.get_ai_messages(u["id"], cur_cid)
if not messages:
    st.info(
        "Contoh pertanyaan yang bisa Anda coba:\n"
        "- *Berapa kalori dan natrium bakso, apakah cocok dengan profil saya?*\n"
        "- *Ide makan malam tinggi protein*\n"
        "- *Bagaimana progres kalori saya hari ini?*\n"
        "- *Catat minum air 250 ml*",
        icon=":material/tips_and_updates:",
    )

for msg in messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        if msg.get("sources"):
            st.caption("Sumber: " + " | ".join(msg["sources"]))

# Konfirmasi eksplisit bila ada usulan aksi perubahan data pengguna
pending = st.session_state.get("ai_pending_action")
if pending:
    st.warning(f"Konfirmasi tindakan yang diusulkan asisten: **{pending['summary']}**", icon=":material/verified_user:")
    b1, b2 = st.columns(2)
    if b1.button("Konfirmasi & Jalankan", type="primary", icon=":material/check:", width="stretch"):
        day_str = iso(ui.user_today())
        if pending["type"] == "log_water":
            daily = (db.get_daily(u["id"], day_str, day_str) or [{}])[0]
            cur_w = int(daily.get("water_ml") or 0)
            db.upsert_daily(u["id"], day_str, water_ml=cur_w + int(pending["params"]["water_ml"]))
            st.toast("Catatan air berhasil diperbarui.", icon=":material/check:")
        elif pending["type"] == "log_food":
            f = get_food(pending["params"]["food_id"], user_id=u["id"])
            db.add_food_log(u["id"], day_str, pending["params"]["meal"], f, float(pending["params"]["portion"]), "ai_assistant")
            st.toast(f"{f['name']} dicatat ke Food Diary.", icon=":material/check:")
        st.session_state.pop("ai_pending_action", None)
        st.rerun()
    if b2.button("Batal", icon=":material/close:", width="stretch"):
        st.session_state.pop("ai_pending_action", None)
        st.rerun()

prompt = st.chat_input("Tulis pertanyaan nutrisi, makanan, atau kebugaran Anda...")
if prompt:
    try:
        res = assistant.respond(
            u["id"],
            prompt,
            profile=prof,
            targets=tg,
            today_consumed=ui.today_consumed(),
            share_profile_context=share_ctx,
        )
        db.add_ai_message(u["id"], cur_cid, "user", prompt)
        db.add_ai_message(u["id"], cur_cid, "assistant", res["reply"], res["sources"])
        if res.get("pending_action"):
            st.session_state["ai_pending_action"] = res["pending_action"]
        st.rerun()
    except (ValidationError, RateLimitError) as exc:
        st.error(str(exc))
