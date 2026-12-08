import math
import pandas as pd
import plotly.express as px
import streamlit as st
import core
from core import CATS, LEVELS, SC

st.set_page_config(page_title="İngilizce 3B Konuşma · Veri ve Analiz", page_icon="🗣️", layout="wide")
URL = "https://claude.ai/artifact/CGYAVwtDGbG5HnQYKVyFLf"
SN = [f'{s["emoji"]} {s["name"]}' for s in SC["scenes"]]
S = st.session_state

@st.cache_data
def get_items():
    return core.items()

st.title("🗣️ 3B İngilizce Konuşma Stüdyosu: Veri ve Analiz")
t1, t2, t3, t4 = st.tabs(["🎯 Pratik", "📥 3B sayfadan aktar", "📊 Analiz", "🏷️ Hata etiketleri"])

with t1:
    c1, c2, c3 = st.columns(3)
    user = c1.text_input("Rumuz (gerçek ad yazmayın)", "ogrenci1")
    level = c2.selectbox("Seviye", LEVELS)
    scene = c3.selectbox("Sahne", list(range(len(SC["levels"][level]))), format_func=lambda i: SN[i])
    st.link_button("🎬 3B sahneyi aç", URL)
    cfg = (user, level, scene)
    if S.get("cfg") != cfg:
        S.cfg, S.t, S.ans, S.n_ok = cfg, 0, None, 0
    turns = SC["scenes"][scene]["turns"]
    if S.t >= len(turns):
        st.success(f"Bitti! Puan: {S.n_ok} / {len(turns)}")
        if st.button("Yeniden başla"):
            S.t, S.ans, S.n_ok = 0, None, 0
            st.rerun()
    else:
        st.progress(S.t / len(turns), text=f"Tur {S.t + 1} / {len(turns)}")
        st.subheader(f"🧑 {turns[S.t]['npc']}")
        opts = core.options(level, scene, S.t, user)
        if S.ans is None:
            for k, o in enumerate(opts):
                if st.button(o["text"], key=f"o{S.t}_{k}", use_container_width=True):
                    S.ans = k
                    S.n_ok += int(o["correct"])
                    core.save(user, [dict(level=level, scene=scene, turn=S.t, chosen=o["text"])], "uygulama")
                    st.rerun()
        else:
            o = opts[S.ans]
            if o["correct"]:
                st.success(f"✓ {o['text']}")
            else:
                et = core.tag(o["text"], o["fb"])
                st.error(f"✗ {o['text']}\n\n{o['fb']}  ·  **{et}**")
            if st.button("Devam →"):
                S.t += 1
                S.ans = None
                st.rerun()

with t2:
    st.write("3B sayfada bir sahneyi bitirince çıkan **“Sonuçları kopyala (CSV)”** metnini buraya yapıştırın.")
    u2 = st.text_input("Katılımcı rumuzu", "ogrenci1", key="u2")
    txt = st.text_area("CSV", height=200, placeholder="level,scene,turn,chosen,correct")
    if st.button("İçe aktar") and txt.strip():
        try:
            st.success(f"{core.import_csv(txt, u2)} yanıt kaydedildi.")
        except Exception as e:
            st.error(str(e))

with t3:
    df = core.results()
    if df.empty:
        st.info("Henüz veri yok. Pratik sekmesinden veya 3B sayfadan veri ekleyin.")
    else:
        a, b = st.columns(2)
        us = a.multiselect("Katılımcı", sorted(df.user.unique()), default=sorted(df.user.unique()))
        lv = b.multiselect("Seviye", LEVELS, default=LEVELS)
        d = df[df.user.isin(us) & df.level.isin(lv)]
        if d.empty:
            st.warning("Seçime uygun veri yok.")
            st.stop()
        m1, m2, m3 = st.columns(3)
        m1.metric("Yanıt", len(d)); m2.metric("Doğruluk", f"{d.correct.mean() * 100:.1f}%"); m3.metric("Katılımcı", d.user.nunique())
        acc = d.groupby("level").correct.mean().reindex(LEVELS).dropna().mul(100).reset_index()
        st.plotly_chart(px.bar(acc, x="level", y="correct", text_auto=".0f", labels={"correct": "Doğruluk %", "level": "Seviye"}, title="Seviyeye göre doğruluk"), use_container_width=True)
        err = d[d.correct == 0]
        if len(err):
            ct = pd.crosstab(err.etype, err.level).reindex(columns=[x for x in LEVELS if x in err.level.unique()])
            st.plotly_chart(px.imshow(ct, text_auto=True, aspect="auto", labels=dict(x="Seviye", y="Hata türü", color="Sayı"), title="Hata türü × seviye"), use_container_width=True)
            top = err.groupby(["level", "scene", "turn", "chosen"]).size().reset_index(name="sayı").sort_values("sayı", ascending=False).head(10)
            top["sahne"] = top.scene.map(lambda i: SN[i]); top["soru"] = [SC["scenes"][r.scene]["turns"][r.turn]["npc"] for r in top.itertuples()]
            st.subheader("En çok yapılan 10 hata"); st.dataframe(top[["level", "sahne", "soru", "chosen", "sayı"]], use_container_width=True, hide_index=True)
        pv = d.assign(sahne=d.scene.map(lambda i: SN[i])).pivot_table(index="sahne", columns="level", values="correct", aggfunc="mean").mul(100).round(0)
        st.plotly_chart(px.imshow(pv, text_auto=True, aspect="auto", color_continuous_scale="RdYlGn", title="Sahne × seviye doğruluk %"), use_container_width=True)
        st.subheader("İstatistiksel testler")
        try:
            from scipy import stats
            pu = d.groupby(["user", "level"]).correct.mean().reset_index()
            g = [x.correct.values for _, x in pu.groupby("level")]
            if len(g) > 1 and all(len(x) >= 2 for x in g):
                h, p = stats.kruskal(*g); st.write(f"Kruskal–Wallis (katılımcı doğruluğu, seviyeler arası): H = {h:.2f}, p = {p:.4f}")
            else:
                st.caption("Kruskal–Wallis için her seviyede en az 2 katılımcı gerekir.")
            if len(err) and ct.shape[0] > 1 and ct.shape[1] > 1:
                chi, p, dof, exp = stats.chi2_contingency(ct)
                v = math.sqrt(chi / (ct.values.sum() * (min(ct.shape) - 1)))
                st.write(f"Ki-kare (hata türü × seviye): χ² = {chi:.2f}, sd = {dof}, p = {p:.4f}, Cramér V = {v:.2f}")
                if (exp < 5).mean() > .2:
                    st.caption("Uyarı: beklenen değerlerin %20'sinden fazlası 5'ten küçük; sonuç temkinle yorumlanmalı.")
        except Exception as e:
            st.caption(f"İstatistik hesaplanamadı: {e}")
        st.download_button("CSV indir", d.to_csv(index=False).encode("utf-8-sig"), "sonuclar.csv")

with t4:
    st.write("Etiketler **otomatik kurallarla** üretilir; bir İngilizce öğretmeniyle gözden geçirip düzeltin.")
    it = get_items()
    lvl = st.selectbox("Seviye", LEVELS, key="lt")
    v = it[it.level == lvl].copy(); v["sahne"] = v.scene.map(lambda i: SN[i])
    ed = st.data_editor(v[["sahne", "turn", "wrong", "feedback", "etiket"]], hide_index=True, use_container_width=True,
                        column_config={"etiket": st.column_config.SelectboxColumn("Etiket", options=CATS, required=True)},
                        disabled=["sahne", "turn", "wrong", "feedback"], key="ed")
    st.caption(f"Dağılım: " + ", ".join(f"{k}: {n}" for k, n in ed.etiket.value_counts().items()))
    if st.button("Etiketleri kaydet"):
        o = core.OVR.exists() and pd.read_csv(core.OVR) or pd.DataFrame(columns=["level", "scene", "turn", "etiket"])
        new = v[["level", "scene", "turn"]].assign(etiket=ed.etiket.values)
        pd.concat([o[o.level != lvl], new]).to_csv(core.OVR, index=False)
        get_items.clear(); st.success("Kaydedildi.")
