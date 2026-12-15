"""Smart Reminder & Notification Center: jadwal berulang, zona waktu, quiet hours, snooze, dan opt-in/out."""
from __future__ import annotations

import streamlit as st

from nutrilife import db, design_system, reminders, ui
from nutrilife.config import SUPPORTED_TIMEZONES
from nutrilife.timeutil import DAY_NAMES

design_system.render_page_header(
    "Pengingat & Notifikasi Sehat",
    "Kelola jadwal pengingat makan, minum air, olahraga, tidur, dan timbang berat badan sesuai zona waktu dan jam hening Anda.",
)

if not ui.require_profile():
    st.stop()

u = ui.user()
prof = ui.profile()
prefs = ui.preferences()

st.info(
    "Catatan transparansi: Pengingat aktif tampil di dalam aplikasi saat sesi web terbuka. "
    "Notifikasi push saat browser ditutup memerlukan background worker / layanan push OS eksternal yang belum dikonfigurasi pada mode lokal.",
    icon=":material/info:",
)

# Preferensi opt-in/out & quiet hours
with st.expander("Preferensi Notifikasi, Zona Waktu & Jam Hening (Quiet Hours)", expanded=False):
    with st.form("rem_prefs"):
        c1, c2, c3, c4 = st.columns(4)
        notif_on = c1.checkbox("Aktifkan pengingat (opt-in)", value=bool(prefs.get("notifications_enabled", True)))
        tz_sel = c2.selectbox("Zona waktu", SUPPORTED_TIMEZONES, index=SUPPORTED_TIMEZONES.index(prefs.get("timezone", "Asia/Jakarta")) if prefs.get("timezone") in SUPPORTED_TIMEZONES else 0)
        q_start = c3.text_input("Mulai jam hening (HH:MM)", value=prefs.get("quiet_start") or "22:00")
        q_end = c4.text_input("Selesai jam hening (HH:MM)", value=prefs.get("quiet_end") or "06:00")
        if st.form_submit_button("Simpan Preferensi Notifikasi", type="primary"):
            if (q_start.strip() and not reminders.is_valid_hhmm(q_start)) or (q_end.strip() and not reminders.is_valid_hhmm(q_end)):
                st.error("Format jam hening harus HH:MM (00:00 sampai 23:59).")
            else:
                db.save_preferences(u["id"], notifications_enabled=notif_on, timezone=tz_sel, quiet_start=q_start.strip(), quiet_end=q_end.strip())
                st.toast("Preferensi notifikasi disimpan.", icon=":material/check:")
                st.rerun()

rem_list = db.get_reminders(u["id"])
if not rem_list:
    design_system.render_empty_state(
        "Belum ada pengingat terjadwal",
        "Anda dapat membuat pengingat otomatis dari jadwal makan & tidur di Profil Kesehatan.",
        "Klik tombol di bawah untuk membuat paket pengingat awal.",
    )
    if st.button("Buat Pengingat Otomatis dari Profil", type="primary", icon=":material/auto_awesome:"):
        for r in reminders.default_reminders_from_profile(prof):
            db.add_reminder(u["id"], r["category"], r["title"], r["schedule_time"], r["days_of_week"])
        st.toast("Pengingat awal dibuat.", icon=":material/check:")
        st.rerun()

ev = reminders.evaluate_reminders(rem_list, prefs)
if ev["in_quiet_hours"]:
    st.caption(f"Saat ini sedang jam hening ({prefs.get('quiet_start')} - {prefs.get('quiet_end')}). Notifikasi ditunda.")

if ev["active_alerts"]:
    st.subheader("Pengingat Aktif Sekarang")
    for r in ev["active_alerts"]:
        c = st.columns([4, 1.2, 1.2], vertical_alignment="center")
        c[0].warning(f"**{r['schedule_time']}** | {reminders.REMINDER_CATEGORIES.get(r['category'], r['category'])}: {r['title']}", icon=":material/notifications_active:")
        if c[1].button("Selesai", key=f"rem_done_{r['id']}", type="primary", width="stretch"):
            tkey = f"{r['id']}:{ev['today']}"
            db.log_reminder_trigger(u["id"], r["id"], tkey, "done")
            db.update_reminder(u["id"], r["id"], last_done_date=ev["today"], snoozed_until=None)
            st.rerun()
        if c[2].button("Tunda 30m", key=f"rem_snz_{r['id']}", width="stretch"):
            db.update_reminder(u["id"], r["id"], snoozed_until=reminders.snooze_timestamp(30, prefs.get("timezone", "Asia/Jakarta")))
            st.rerun()

st.subheader("Semua Jadwal Pengingat")
for r in rem_list:
    rc = st.columns([3.8, 1.2, 1.2, 0.8], vertical_alignment="center")
    rc[0].markdown(f"**{r['schedule_time']}** | {reminders.REMINDER_CATEGORIES.get(r['category'], r['category'])}: {r['title']}")
    done_today = r.get("last_done_date") == ev["today"]
    rc[1].caption("Selesai hari ini" if done_today else ("Aktif" if r["enabled"] else "Nonaktif"))
    if rc[2].button("Matikan" if r["enabled"] else "Aktifkan", key=f"rem_tog_{r['id']}", width="stretch"):
        db.update_reminder(u["id"], r["id"], enabled=0 if r["enabled"] else 1)
        st.rerun()
    if rc[3].button("", key=f"rem_del_{r['id']}", icon=":material/delete:", help="Hapus pengingat"):
        db.delete_reminder(u["id"], r["id"])
        st.rerun()

with st.expander("Tambah Pengingat Baru"):
    with st.form("add_rem_form", clear_on_submit=True):
        a1, a2, a3 = st.columns([1.5, 2.5, 1])
        rcat = a1.selectbox("Kategori", list(reminders.REMINDER_CATEGORIES), format_func=reminders.REMINDER_CATEGORIES.get)
        rtitle = a2.text_input("Judul pengingat*", placeholder="mis. Minum air 1 gelas")
        rtime = a3.text_input("Jam (HH:MM)", value="10:00")
        rdays = st.multiselect("Hari aktif", list(range(7)), default=list(range(7)), format_func=lambda i: DAY_NAMES[i])
        if st.form_submit_button("Tambah Pengingat", type="primary", icon=":material/add:"):
            if not rtitle.strip():
                st.error("Judul pengingat wajib diisi.")
            elif not reminders.is_valid_hhmm(rtime):
                st.error("Format jam pengingat harus HH:MM (00:00 sampai 23:59).")
            else:
                db.add_reminder(u["id"], rcat, rtitle, rtime.strip(), ",".join(str(d) for d in rdays) or "0,1,2,3,4,5,6")
                st.toast("Pengingat ditambahkan.", icon=":material/check:")
                st.rerun()
