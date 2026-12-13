"""
AAU Student Attendance Experience Survey - analysis script.
Run from the repo root:  python analysis/survey_analysis.py
Reads  data/AAU Student Attendance Experience Survey.csv
Writes data/cleaned_survey.csv, analysis/tables/*.csv, analysis/figures/*.png
Requires: pandas, numpy, scipy, matplotlib
"""
import re
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy import stats

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "AAU Student Attendance Experience Survey.csv"
CLEAN = ROOT / "data" / "cleaned_survey.csv"
TAB = ROOT / "analysis" / "tables"
FIG = ROOT / "analysis" / "figures"
TAB.mkdir(parents=True, exist_ok=True); FIG.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------- 1. LOAD
raw = pd.read_csv(RAW)
df = raw.copy()
df.columns = ["timestamp"] + [f"q{i}" for i in range(1, 17)]
QTEXT = dict(zip(df.columns[1:], [c.split(". ", 1)[1] for c in raw.columns[1:]]))
N = len(df)
print(f"Loaded {N} responses")

# ---------------------------------------------------------------- 2. CLEAN
# Anonymize: keep date only (drop clock time), add respondent ID
df["date"] = pd.to_datetime(df["timestamp"].str[:10], format="%Y/%m/%d")
df.insert(0, "respondent_id", [f"R{i:03d}" for i in range(1, N + 1)])
df = df.drop(columns="timestamp")

# Strip whitespace everywhere
for c in df.columns[df.apply(pd.api.types.is_string_dtype)]:
    df[c] = df[c].str.strip()

# Q16: flag unusable open-text answers (gibberish / non-informative)
def usable(t):
    if pd.isna(t) or not t: return False
    t = t.lower()
    if t in {"idk", "good"}: return False
    if len(t) > 15 and " " not in t: return False          # keyboard mash
    if len(re.findall(r"[aeiou]", t)) / max(len(t), 1) < 0.15 and len(t) > 10: return False
    return True
df["q16_usable"] = df["q16"].apply(usable)

# Q6 multi-select -> one 0/1 column per option
q6 = df["q6"].str.split(";").apply(lambda xs: [x.strip() for x in xs])
q6_opts = sorted({o for xs in q6 for o in xs})
for o in q6_opts:
    df["q6_" + re.sub(r"\W+", "_", o.lower()).strip("_")[:40]] = q6.apply(lambda xs: int(o in xs))
# consistency check: "no difficulties" should not co-occur with other choices
none_col = [c for c in df if c.startswith("q6_i_have_not")][0]
other_cols = [c for c in df if c.startswith("q6_") and c != none_col]
df["q6_inconsistent"] = ((df[none_col] == 1) & (df[other_cols].sum(axis=1) > 0)).astype(int)
print("Q6 contradictory responses:", int(df["q6_inconsistent"].sum()))

# Ordinal coding (higher = more)
ORD = {
 "q5":  ["Never", "Rarely", "Sometimes", "Often", "Very often"],
 "q8":  ["Not at all", "Slightly", "Moderately", "Significantly", "Very significantly"],
 "q11": ["Not confident at all", "Not confident", "Neutral", "Confident", "Very confident"],
 "q10": ["Very difficult", "Difficult", "Neither easy nor difficult", "Easy", "Very easy"],
}
for q, order in ORD.items():
    df[q + "_score"] = df[q].map({v: i + 1 for i, v in enumerate(order)})  # q10: NaN for "never needed"

# Grouped year for cross-tabs (cells for Year I / IV / V are too small)
df["year_group"] = df["q1"].map(lambda y: y if y in ("Year II", "Year III") else "Other years (I, IV, V+)")
df["prefers_digital_any"] = df["q15"].isin(["Digital attendance", "A combination of both"])
df["marked_absent_yes"] = df["q9"].eq("Yes")
df.to_csv(CLEAN, index=False)

# ---------------------------------------------------------------- 3. DESCRIPTIVES
rows = []
for q in [f"q{i}" for i in range(1, 16) if i != 6]:
    vc = df[q].value_counts()
    for k, v in vc.items():
        rows.append({"question": q.upper(), "text": QTEXT[q], "response": k, "n": v, "percent": round(100 * v / N, 1)})
q6_tbl = df[[c for c in df if c.startswith("q6_") and c != "q6_inconsistent"]].sum().sort_values(ascending=False)
for k, v in q6_tbl.items():
    rows.append({"question": "Q6", "text": QTEXT["q6"], "response": k.replace("q6_", ""), "n": int(v), "percent": round(100 * v / N, 1)})
freq = pd.DataFrame(rows)
freq.to_csv(TAB / "frequency_tables.csv", index=False)

summ = []
for q in ["q5", "q8", "q11", "q10"]:
    s = df[q + "_score"].dropna()
    summ.append({"item": q.upper(), "valid_n": len(s), "mean": round(s.mean(), 2), "sd": round(s.std(), 2),
                 "median": s.median(), "pct_top2": round(100 * (s >= 4).mean(), 1), "pct_bottom2": round(100 * (s <= 2).mean(), 1)})
pd.DataFrame(summ).to_csv(TAB / "likert_summary.csv", index=False)
print(pd.DataFrame(summ).to_string(index=False))

# ---------------------------------------------------------------- 4. INFERENTIAL
def chi_or_fisher(a, b, name, out):
    ct = pd.crosstab(a, b)
    chi2, p, dof, exp = stats.chi2_contingency(ct)
    low = (exp < 5).mean() * 100
    n = ct.values.sum(); v = np.sqrt(chi2 / (n * (min(ct.shape) - 1)))
    res = {"test": name, "chi2": round(chi2, 3), "df": dof, "p": round(p, 4), "cramers_v": round(v, 3),
           "pct_cells_expected_lt5": round(low, 1), "note": "interpret with caution" if low > 20 else ""}
    ct.to_csv(TAB / f"crosstab_{out}.csv"); out_rows.append(res)

out_rows = []
chi_or_fisher(df["year_group"], df["prefers_digital_any"], "Year group x prefers digital/combined", "year_pref")
chi_or_fisher(df["q3"], df["q9"], "Recording method x marked absent while present", "method_absent")
chi_or_fisher(df["q4"], df["q15"], "Time taken x preferred method", "time_pref")
chi_or_fisher(df["q9"], df["q15"], "Marked absent x preferred method", "absent_pref")

# Confidence (Q11) by "marked absent" Yes vs No - Mann-Whitney U
a = df.loc[df.q9 == "Yes", "q11_score"]; b = df.loc[df.q9 == "No", "q11_score"]
u, p = stats.mannwhitneyu(a, b, alternative="two-sided")
r_rb = 1 - 2 * u / (len(a) * len(b))
out_rows.append({"test": "Q11 confidence: marked absent Yes vs No (Mann-Whitney)", "chi2": u, "df": "", "p": round(p, 4),
                 "cramers_v": round(r_rb, 3), "pct_cells_expected_lt5": "", "note": f"median Yes={a.median()}, No={b.median()}; effect=rank-biserial"})
# Spearman: perceived learning-time loss (Q8) vs interruption frequency (Q5)
rho, p = stats.spearmanr(df.q5_score, df.q8_score)
out_rows.append({"test": "Spearman Q5 interruption vs Q8 learning-time impact", "chi2": round(rho, 3), "df": "", "p": round(p, 4),
                 "cramers_v": "", "pct_cells_expected_lt5": "", "note": "chi2 column holds rho"})
# 95% Wilson CI for key proportions
def wilson(k, n, z=1.96):
    ph = k / n; d = 1 + z**2 / n
    c = (ph + z**2 / (2 * n)) / d; h = z * np.sqrt(ph * (1 - ph) / n + z**2 / (4 * n**2)) / d
    return round(100 * ph, 1), round(100 * (c - h), 1), round(100 * (c + h), 1)
key = {"Attendance takes >10 min": (df.q4 == "More than 10 minutes").sum(),
       "Not confident in record accuracy (Q11 bottom-2)": (df.q11_score <= 2).sum(),
       "Marked absent while present": (df.q9 == "Yes").sum(),
       "Prefers digital": (df.q15 == "Digital attendance").sum(),
       "Prefers digital or combination": df.prefers_digital_any.sum(),
       "Top concern: internet connectivity": (df.q14 == "Internet connectivity problems").sum()}
ci = pd.DataFrame([{"indicator": k, "n": int(v), "percent": wilson(v, N)[0], "ci95_low": wilson(v, N)[1], "ci95_high": wilson(v, N)[2]} for k, v in key.items()])
ci.to_csv(TAB / "key_proportions_ci.csv", index=False); print(ci.to_string(index=False))
inf = pd.DataFrame(out_rows); inf.to_csv(TAB / "inferential_tests.csv", index=False); print(inf.to_string(index=False))

# ---------------------------------------------------------------- 5. Q16 THEMATIC CODING
THEMES = {
 "Biometric/QR methods (face scan, QR, authentication)": r"qr|face|facial|authentic",
 "Speed / automation / accuracy":                         r"fast|quick|second|automat|accurate|real time",
 "Absence/sick-leave submission":                         r"sick|absent request|submit",
 "Anti-proxy / fraud prevention":                         r"prevent",
 "Connectivity / availability":                           r"internet",
 "Usability (UI)":                                        r"\bui\b",
}
q16 = df.loc[df.q16_usable, ["respondent_id", "q16"]].copy()
for t, pat in THEMES.items():
    q16[t] = q16.q16.str.lower().str.contains(pat, regex=True).astype(int)
q16["uncoded"] = (q16[list(THEMES)].sum(axis=1) == 0).astype(int)
q16.to_csv(TAB / "q16_coding_REVIEW_MANUALLY.csv", index=False)
th = q16[list(THEMES) + ["uncoded"]].sum().rename("n").to_frame()
th["percent_of_usable"] = (100 * th.n / len(q16)).round(1); th.to_csv(TAB / "q16_theme_counts.csv")
print(f"Q16: {df.q16.notna().sum()} answered, {len(q16)} usable\n", th)

# ---------------------------------------------------------------- 6. FIGURES
plt.rcParams.update({"font.family": "serif", "font.size": 10, "axes.spines.top": False, "axes.spines.right": False})
def hbar(series, title, fname, order=None):
    s = series.value_counts()
    s = s.reindex(order) if order else s.sort_values()
    fig, ax = plt.subplots(figsize=(7, 0.55 * len(s) + 1.2))
    ax.barh(s.index, s.values, color="#3b6ea5")
    for i, v in enumerate(s.values): ax.text(v + 0.3, i, f"{v} ({100*v/N:.0f}%)", va="center", fontsize=9)
    ax.set_xlim(0, s.max() * 1.25); ax.set_xlabel("Respondents"); ax.set_title(title, fontsize=11, loc="left")
    fig.tight_layout(); fig.savefig(FIG / fname, dpi=200); plt.close(fig)

hbar(df.q1, "Fig. 1 Respondents by academic year (N=60)", "fig1_year.png", ["Year I","Year II","Year III","Year IV","Year V or above"][::-1])
hbar(df.q3, "Fig. 2 How attendance is usually recorded", "fig2_method.png")
hbar(df.q4, "Fig. 3 Time taken to record attendance", "fig3_duration.png",
     ["Less than 2 minutes","2–5 minutes","6–10 minutes","More than 10 minutes","It varies significantly"][::-1])
q6s = q6_tbl.copy(); q6s.index = [i.replace("_", " ") for i in q6s.index]
fig, ax = plt.subplots(figsize=(7, 3.8)); q6s.sort_values().plot.barh(ax=ax, color="#3b6ea5")
ax.set_title("Fig. 4 Difficulties with manual attendance (multi-select)", fontsize=11, loc="left"); ax.set_xlabel("Respondents")
fig.tight_layout(); fig.savefig(FIG / "fig4_difficulties.png", dpi=200); plt.close(fig)
hbar(df.q14, "Fig. 6 Biggest concern about digital attendance", "fig6_concerns.png")
hbar(df.q15, "Fig. 7 Preferred attendance method", "fig7_preference.png")

# Diverging stacked bars for Likert items
fig, ax = plt.subplots(figsize=(8, 3.2))
cols = ["#b2182b", "#ef8a62", "#d9d9d9", "#67a9cf", "#2166ac"]
for y, q in enumerate(["q5", "q8", "q11"]):
    pct = df[q].value_counts(normalize=True).reindex(ORD[q]).fillna(0) * 100
    left = -(pct.iloc[0] + pct.iloc[1] + pct.iloc[2] / 2)
    for k, (lab, v) in enumerate(pct.items()):
        ax.barh(y, v, left=left, color=cols[k]); left += v
ax.set_yticks(range(3)); ax.set_yticklabels(["Q5 Interruption\nfrequency", "Q8 Learning-time\nimpact", "Q11 Confidence in\nrecord accuracy"])
ax.axvline(0, color="k", lw=.6); ax.set_xlabel("% of respondents (low ← → high)")
ax.set_title("Fig. 5 Likert-type items (lowest to highest category)", fontsize=11, loc="left")
fig.tight_layout(); fig.savefig(FIG / "fig5_likert.png", dpi=200); plt.close(fig)
print("Done. Outputs in data/, analysis/tables, analysis/figures")
