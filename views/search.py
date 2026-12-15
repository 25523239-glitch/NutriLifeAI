import streamlit as st

from nutrilife import ui
from nutrilife.foods import categories, load_foods, search_foods

st.title("Cari Makanan")
st.caption("Cari berdasarkan nama untuk melihat gizi, kesesuaian dengan profil Anda, dan alternatif.")

if not ui.require_profile():
    st.stop()

c1, c2 = st.columns([3, 1])
query = c1.text_input("Nama makanan", placeholder="mis. soto, tempe, pisang", label_visibility="collapsed")
category = c2.selectbox("Kategori", ["Semua"] + categories(), label_visibility="collapsed")

results = search_foods(query, category, limit=60)
if results.empty:
    st.info("Makanan tidak ditemukan. Coba kata kunci lain, atau catat makanan sendiri di menu Tracker.")
    st.stop()

st.caption(f"{len(results)} makanan ditemukan")
chosen = st.selectbox("Pilih makanan", list(results.index), format_func=lambda i: f"{results.loc[i, 'name']}  |  {results.loc[i, 'calories']:.0f} kkal / {results.loc[i, 'portion_desc']}")
st.divider()
ui.food_detail(load_foods().loc[chosen].to_dict(), key=f"search_{chosen}", source="search")
