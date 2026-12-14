"""
AAU Instructor Attendance Management questionnaire - descriptive analysis (n is very small).
Run from the repo root:  python analysis/instructor_analysis.py
Reads  data/AAU_Instructor_Attendance_Management_Interview.csv
       data/AAU Student Attendance Experience Survey.csv   (only for the comparison table)
Writes analysis/tables/instructor_*.csv
Requires: pandas
"""
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
INS = ROOT / "data" / "AAU Instructor Attendance Management Interview.csv"
STU = ROOT / "data" / "AAU Student Attendance Experience Survey.csv"
TAB = ROOT / "analysis" / "tables"
TAB.mkdir(parents=True, exist_ok=True)

ins = pd.read_csv(INS)
ins.columns = ["timestamp"] + [f"i{k}" for k in range(1, 11)]
N = len(ins)
print(f"Instructor responses: {N}")

# --- 1. Single-choice items: counts (percentages are NOT reported because n is tiny)
rows = []
for q in ["i1", "i2", "i3", "i5", "i6", "i7"]:
    for k, v in ins[q].str.strip().value_counts().items():
        rows.append({"item": q.upper(), "response": k, "n": int(v), "of": N})
pd.DataFrame(rows).to_csv(TAB / "instructor_single_choice_counts.csv", index=False)

# --- 2. Multi-select items (Q4 challenges, Q8 features, Q9 concerns): option counts
rows = []
for q in ["i4", "i8", "i9"]:
    opts = ins[q].str.split(";").explode().str.strip().value_counts()
    for k, v in opts.items():
        rows.append({"item": q.upper(), "option": k, "n": int(v), "of": N})
multi = pd.DataFrame(rows); multi.to_csv(TAB / "instructor_multi_select_counts.csv", index=False)

# --- 3. Open-ended recommendations (Q10): list for manual theme coding
THEMES = {
    "Adopt a digital system": r"digital|system|tracking",
    "QR code / biometric": r"qr|biometric",
    "Real-time notifications / updates": r"real-time|notif|updates",
    "Student access to own records": r"access to their|attendance records",
}
q10 = ins[["i10"]].copy(); q10.insert(0, "instructor_code", [f"I{k:02d}" for k in range(1, N + 1)])
for t, pat in THEMES.items():
    q10[t] = ins.i10.str.lower().str.contains(pat, regex=True).astype(int)
q10.to_csv(TAB / "instructor_q10_coding_REVIEW_MANUALLY.csv", index=False)

# --- 4. Side-by-side with students on the two items asked in both surveys
stu = pd.read_csv(STU)
stu_time = stu.iloc[:, 4].str.strip().value_counts()           # student Q4: time to record attendance
stu_fix = stu.iloc[:, 10].str.strip().value_counts()           # student Q10: difficulty correcting
cmp_rows = []
for label, s_counts, i_counts in [
    ("Time to record attendance", stu_time, ins.i2.str.strip().value_counts()),
    ("Difficulty correcting mistakes", stu_fix, ins.i6.str.strip().value_counts()),
]:
    for r in sorted(set(s_counts.index) | set(i_counts.index)):
        cmp_rows.append({"topic": label, "response": r,
                         f"students_n(of {len(stu)})": int(s_counts.get(r, 0)),
                         f"instructors_n(of {N})": int(i_counts.get(r, 0))})
pd.DataFrame(cmp_rows).to_csv(TAB / "students_vs_instructors.csv", index=False)

print(pd.DataFrame(rows).to_string(index=False))
print("\nSaved instructor_*.csv and students_vs_instructors.csv in analysis/tables")
