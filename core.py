"""Çekirdek: senaryolar, otomatik hata etiketleyici, SQLite kaydı."""
import io, json, random, re, sqlite3, zlib
from pathlib import Path
import pandas as pd

BASE = Path(__file__).parent
LEVELS = ["A1", "A2", "B1", "B2", "C1"]
CATS = ["Çoğul / sayılabilirlik", "Artikel (a/an/the)", "Edat", "Zaman / fiil biçimi",
        "Sözdizimi / kelime sırası", "Kelime seçimi / kolokasyon",
        "Yanlış arkadaş (Türkçe etkisi)", "Nezaket / üslup"]
SC = json.loads((BASE / "scenarios.json").read_text(encoding="utf-8"))
DB, OVR = BASE / "results.db", BASE / "overrides.csv"

NUM = r"(two|three|four|five|six|eight|ten|twelve|fifteen|twenty|forty|many)"
RULES = [
    (7, lambda t, f: any(k in f for k in ["Kaba", "Aşırı resmi", "Tehdit", "Alaycı", "Savunmacı", "Yapıcı değil", "Korkutucu", "Gereksiz", "Kalıp dışı"])),
    (6, lambda t, f: "≠" in f or bool(re.search(r"\b(sensible|carte|politics|resistant|control if|desert|remove some cash|lecture)\b", t))),
    (0, lambda t, f: "çoğul" in f.lower() or bool(re.search(NUM + r" (dollar|night|year|block|kilo|minute|day|hour|pen|ticket|person|euro|month)\b", t))),
    (1, lambda t, f: "artikel" in f.lower() or "the yok" in f or bool(re.search(r"\b(is|am) (doctor|teacher)\b|\bin hospital\b|the lines pages|shelf the near|on shelf the|a lot time", t)) or bool(re.search(r"\bthe (turkey|football|tomorrow|next|lunch|breakfast|dessert|school|june|weekend|zero|all)\b", t))),
    (4, lambda t, f: any(k in f.lower() for k in ["soru yapısı", "söz dizimi", "emir kipi", "özne", "(it yok)", "mind", "+ -ing", "(for eksik)", "(to eksik)"])
        or bool(re.match(r"(where|how|what|when|why) (it|i|you|we|the|my|gate|bus|platform|station)\b", t))
        or bool(re.search(r"\b(must|can|could|should|will) to\b|\bwant (take|send|go|open|buy|order|know|be)\b|\bfor (put|take|make|keep)\b|\bmind to\b|\bto (swimming|sitting|cutting|overdoing)\b|\b(i|we) (no|not) (want|like|have)\b|\bhave not\b|\bwho (she|he)\b|\b(what|that|who) is (lukewarm|waiting|broken)\b|\bi no \w+|\bi (am|is) \w+ (want|need)\b", t))),
    (3, lambda t, f: bool(re.search(r"\b(since|yesterday|ago)\b|will be turn|should wear|must have|has been|have (transfer|moved|adopted|made)|didn’t noticed|\bam (living|swimming|coming|playing|wanting|preferring|trying)\b", t))
        or "zaman" in f.lower() or "should have" in f or "since" in f or bool(re.search(r"“(I’ve|He’ll|I’ll)", f))),
    (2, lambda t, f: "edat" in f.lower() or bool(re.search(r"depends? (of|from)|allergic (of|from)|near of|except of|waiting me|in (the )?(last|next) |at the july|in this hours|on name|at the name|in second floor|in the line|in what|from far|after of|behind of|at july", t)) or bool(re.search(r"depend|allergic|waiting for|proud of|hoping for|looking forward|good at|near here|at this time|across from|next to|just past|just after|except for|for \w+ (years|days|weeks)|under the name|on weekends|at seven|in june|next weekend|last spring|on the shelf|in packs|on foot|of all", f.lower()))),
]

def tag(bad, fb=""):
    """Yanlış seçeneği kural tabanlı olarak sınıflar (öğretmen onayı gerekir)."""
    t = bad.lower()
    for k, fn in RULES:
        if fn(t, fb):
            return CATS[k]
    return CATS[5]

def items():
    rows = []
    for lv, scenes in SC["levels"].items():
        for si, turns in enumerate(scenes):
            for ti, (g1, g2, bad, fb) in enumerate(turns):
                rows.append(dict(level=lv, scene=si, turn=ti, wrong=bad, feedback=fb, auto=tag(bad, fb)))
    df = pd.DataFrame(rows)
    df["etiket"] = df["auto"]
    if OVR.exists():
        o = pd.read_csv(OVR)
        m = {(r.level, r.scene, r.turn): r.etiket for r in o.itertuples()}
        df["etiket"] = [m.get((r.level, r.scene, r.turn), r.auto) for r in df.itertuples()]
    return df

def options(level, si, ti, seed=""):
    g1, g2, bad, fb = SC["levels"][level][si][ti]
    o = [dict(text=g1, correct=True, fb=""), dict(text=g2, correct=True, fb=""), dict(text=bad, correct=False, fb=fb)]
    random.Random(zlib.crc32(f"{seed}{level}{si}{ti}".encode())).shuffle(o)
    return o

def _con():
    c = sqlite3.connect(DB)
    c.execute("create table if not exists r(ts text default current_timestamp, user text, level text, scene int, turn int, chosen text, correct int, etype text, src text)")
    return c

def save(user, rows, src="uygulama"):
    """rows: level, scene, turn, chosen. Doğruluk ve hata türü senaryodan yeniden hesaplanır."""
    it = items().set_index(["level", "scene", "turn"])
    out = []
    for r in rows:
        lv, si, ti, ch = r["level"], int(r["scene"]), int(r["turn"]), str(r["chosen"])
        try:
            g1, g2, bad, fb = SC["levels"][lv][si][ti]
            ok = int(ch in (g1, g2))
            et = "" if ok else (it.loc[(lv, si, ti), "etiket"] if ch == bad else tag(ch))
        except (KeyError, IndexError):
            ok, et = int(r.get("correct", 0)), ""
        out.append((user, lv, si, ti, ch, ok, et, src))
    with _con() as c:
        c.executemany("insert into r(user,level,scene,turn,chosen,correct,etype,src) values(?,?,?,?,?,?,?,?)", out)
    return len(out)

def import_csv(text, user):
    df = pd.read_csv(io.StringIO(text))
    need = {"level", "scene", "turn", "chosen"}
    if not need <= set(df.columns):
        raise ValueError("CSV başlığı şu sütunları içermeli: level, scene, turn, chosen")
    return save(user, df.to_dict("records"), "3B sayfa")

def results():
    with _con() as c:
        return pd.read_sql("select * from r", c)
