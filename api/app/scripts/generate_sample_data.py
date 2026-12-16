"""Generate a MOCK IMIS export and ~3 months of sample reports for the demo.

    python -m app.scripts.generate_sample_data --out data --end 2026-12-08

Writes
  data/imis_mock/schools.csv   - IMIS-style school list (fictional schools)
  data/imis_mock/users.csv     - IMIS-style users (fictional people, fake numbers)
  data/sample/submissions.jsonl
All names are made up. Same --seed gives the same data every time.

Shape of the demo world
  Bihar (demo):     1 district, 6 blocks (A-F), 520 schools - PBL (+ Shikshagraha in ~40%),
                    with end-of-project assessments in most schools running PBL
  Karnataka (demo): 1 district, 4 blocks (G-J), 320 schools - STEP (+ Shikshagraha ~45%,
                    Missing Millions ~25%), 40 schools with STEM labs
Blocks are deliberately uneven (A/G strong ... F/J weak) so dashboards have a story.
"""
from __future__ import annotations

import argparse
import csv
import json
import random
from datetime import date, timedelta
from pathlib import Path

FIRST = ["Asha", "Ravi", "Sunita", "Manoj", "Priya", "Arjun", "Kavya", "Imran", "Lakshmi", "Deepak", "Nandini",
         "Suresh", "Farah", "Vijay", "Rekha", "Anil", "Meena", "Rahul", "Shabnam", "Ganesh", "Pooja", "Kiran",
         "Sana", "Mahesh", "Divya", "Ramesh", "Geeta", "Naveen", "Anjali", "Prakash", "Shilpa", "Harish"]
INITIALS = "ABCDGHKLMNPRSTVY"

STATES = [
    {"code": "BR", "name": "Bihar (demo)", "district": "Demo District, Bihar", "lang": "Hindi", "school": "Govt. Middle School",
     "blocks": [("A", 96, 0.95), ("B", 84, 0.85), ("C", 102, 0.70), ("D", 71, 0.60), ("E", 88, 0.40), ("F", 79, 0.30)]},
    {"code": "KA", "name": "Karnataka (demo)", "district": "Demo District, Karnataka", "lang": "Kannada", "school": "Govt. Higher Primary School",
     "blocks": [("G", 82, 0.90), ("H", 76, 0.75), ("I", 90, 0.60), ("J", 72, 0.45)]},
]
CLUSTERS_PER_BLOCK = 5

PBL_PROJECTS = {
    "science": ["Water filtration", "Plant growth", "Simple machines", "Waste segregation", "Solar cooker", "Air quality survey"],
    "maths": ["Kitchen garden budget", "Class survey and graphs", "Measuring our school", "Shapes in our village", "Market price tracker"],
}
PBL_CHALLENGES = ["Not enough materials", "Many students absent (harvest season)", "Power cut, could not show the video", "Timetable clash with exams"]
MATERIALS = ["chart paper and sketch pens", "measuring tapes", "seeds and pots", "plastic bottles and sand", "graph paper"]
STEM_ACTIVITIES = ["Build a simple circuit", "Measure a pendulum swing", "Magnet experiments", "Make a water rocket", "Microscope: onion cells", "Tangram and shapes"]
STEM_ISSUES = ["Microscope lens broken", "Battery packs not charged", "Projector not working", "Missing circuit kit parts"]
CRP_ACTIONS = ["Start a daily reading period in grades 3-5", "Use the learning-level chart in every class",
               "Plan peer observation between two teachers", "Share attendance data with SDMC", "Set up a class library corner"]
MIP_PROJECTS = ["reading_corner", "foundational_numeracy", "student_attendance", "parent_engagement", "library_activation", "school_safety"]
MIP_TASKS = ["Formed the project team", "Collected baseline data", "Held a meeting with parents", "Set up the reading corner",
             "Ran the first activity with students", "Uploaded evidence to the app", "Reviewed progress with the CRP"]
MIP_BLOCKERS = ["Waiting for materials from the block office", "Teacher on long leave", "Exams this month", "Need guidance on next task"]


class World:
    def __init__(self, seed: int, end: date):
        self.seed = seed
        self.rng = random.Random(seed)
        self.end = end
        self.start = end - timedelta(days=89)
        self.schools: list[dict] = []
        self.users: list[dict] = []
        self.subs: list[dict] = []
        self.staff: dict[str, list[dict]] = {}  # school/block/cluster code -> users
        self._phone = 0

    # ------------------------------------------------------------ helpers
    def person(self) -> str:
        return f"{self.rng.choice(FIRST)} {self.rng.choice(INITIALS)}."

    def phone(self) -> str:
        self._phone += 1
        return f"90000{self._phone:05d}"  # obviously fake numbers

    def day(self, offset: int) -> date:
        return self.start + timedelta(days=max(0, min(89, offset)))

    def add_user(self, uid, name, designation, lang, level, code, programmes):
        u = {"user_id": uid, "full_name": name, "designation": designation, "mobile": self.phone(),
             "preferred_language": lang, "jurisdiction_level": level, "jurisdiction_code": code,
             "programmes": ";".join(programmes)}
        self.users.append(u)
        self.staff.setdefault(code, []).append(u)
        return u

    def add_sub(self, template, programme, school, user, when: date, data: dict, lang: str, channels=(45, 20, 30, 5), rng=None):
        rng = rng or self.rng
        channel = rng.choices(["voice", "call", "form", "photo"], weights=channels)[0]
        if channel == "form":
            status = "submitted"
        else:
            status = "needs_review" if when >= self.end - timedelta(days=6) and rng.random() < 0.35 else "approved"
        self.subs.append({"template_code": template, "programme_code": programme, "school_imis_code": school["school_code"],
                          "user_imis_id": user["user_id"], "channel": channel, "language": lang, "status": status,
                          "report_date": when.isoformat(), "data": data})

    @staticmethod
    def clip(v, lo, hi):
        return max(lo, min(hi, v))

    # ------------------------------------------------------------ geography + people
    def build_geography(self):
        rng = self.rng
        for st in STATES:
            d_code = f"{st['code']}-D01"
            for b_letter, n_schools, quality in st["blocks"]:
                b_code = f"{d_code}-B{b_letter}"
                per_cluster = [n_schools // CLUSTERS_PER_BLOCK + (1 if i < n_schools % CLUSTERS_PER_BLOCK else 0) for i in range(CLUSTERS_PER_BLOCK)]
                for c in range(1, CLUSTERS_PER_BLOCK + 1):
                    c_code = f"{b_code}-C{c}"
                    for n in range(1, per_cluster[c - 1] + 1):
                        progs = ["pbl"] if st["code"] == "BR" else ["step"]
                        if rng.random() < (0.40 if st["code"] == "BR" else 0.45):
                            progs.append("shikshagraha")
                        if st["code"] == "KA" and b_letter in ("I", "J") and rng.random() < 0.55:
                            progs.append("missing_millions")
                        self.schools.append({
                            "school_code": f"{st['code']}-{b_letter}{c}-{n:03d}",
                            "school_name": f"{st['school']} {b_letter}{c}-{n:02d}",
                            "state_code": st["code"], "state_name": st["name"],
                            "district_code": d_code, "district_name": st["district"],
                            "block_code": b_code, "block_name": f"Block {b_letter}",
                            "cluster_code": c_code, "cluster_name": f"Cluster {b_letter}{c}",
                            "management": "government",
                            "lowest_class": 1, "highest_class": 8,
                            "total_enrolment": rng.randint(140, 460),
                            "programmes": progs, "_quality": quality, "_lang": st["lang"], "_block": b_letter,
                        })
        # the two demo schools must be in Shikshagraha too
        for code in ("BR-A1-001", "KA-G1-001"):
            s = self.school(code)
            if "shikshagraha" not in s["programmes"]:
                s["programmes"].append("shikshagraha")

    def school(self, code: str) -> dict:
        return next(s for s in self.schools if s["school_code"] == code)

    def build_people(self):
        self.add_user("DEMO-LEAD", "Leadership (demo)", "Leadership", "English", "all", "", ["step", "pbl", "shikshagraha", "missing_millions"])
        self.add_user("DEMO-PL-KA", "Karnataka programme lead (demo)", "Programme Lead", "English", "state", "KA", ["step", "shikshagraha", "missing_millions"])
        self.add_user("DEMO-PL-BR", "Bihar programme lead (demo)", "Programme Lead", "English", "state", "BR", ["pbl", "shikshagraha"])
        for s in self.schools:
            code, lang = s["school_code"], s["_lang"]
            ht_progs = [p for p in s["programmes"]]
            if code == "BR-A1-001":
                self.add_user("DEMO-HT-BR", self.person(), "Head Teacher", lang, "school", code, ht_progs)
                self.add_user("DEMO-T-BR", self.person(), "Teacher", lang, "school", code, ["pbl"])
                extra_teachers = 2
            elif code == "KA-G1-001":
                self.add_user("DEMO-HT-KA", self.person(), "Head Teacher", lang, "school", code, ht_progs)
                extra_teachers = 2
            else:
                self.add_user(f"U-{code}-HT", self.person(), "Head Teacher", lang, "school", code, ht_progs)
                extra_teachers = 3 if s["state_code"] == "BR" else 2
            main = "pbl" if s["state_code"] == "BR" else "step"
            for i in range(1, extra_teachers + 1):
                self.add_user(f"U-{code}-T{i}", self.person(), "Teacher", lang, "school", code, [main])
        blocks = sorted({(s["block_code"], s["state_code"], s["_block"], s["_lang"]) for s in self.schools})
        for b_code, st, letter, lang in blocks:
            if st == "BR":
                for i in (1, 2):
                    uid = "DEMO-BRP-A" if (letter == "A" and i == 1) else f"U-{b_code}-BRP{i}"
                    self.add_user(uid, self.person(), "BRP", lang, "block", b_code, ["pbl", "shikshagraha"])
        clusters = sorted({(s["cluster_code"], s["state_code"], s["_lang"]) for s in self.schools})
        for c_code, st, lang in clusters:
            if st == "KA":
                uid = {"BG-C1": "DEMO-CRP-G1", "BG-C2": "DEMO-CRP-G2"}.get(c_code[-5:], f"U-{c_code}-CRP")
                # Cluster G2 is a border cluster: its CRP works in Telugu (the demo's Telugu login).
                self.add_user(uid, self.person(), "CRP", "Telugu" if uid == "DEMO-CRP-G2" else lang, "cluster", c_code,
                              ["step", "shikshagraha"])

    def teachers(self, s):
        return [u for u in self.staff[s["school_code"]] if u["designation"] == "Teacher"]

    def head(self, s):
        return next(u for u in self.staff[s["school_code"]] if u["designation"] == "Head Teacher")

    # ------------------------------------------------------------ reports
    def pbl(self, s):
        rng, q = self.rng, s["_quality"]
        lang = "hi"
        teachers = self.teachers(s)
        enrolled = {g: rng.randint(30, 55) for g in (6, 7, 8)}
        running = s["school_code"] == "BR-A1-001" or rng.random() < 0.50 + 0.42 * q
        if running:
            offsets = [rng.randint(0, 89) for _ in range(rng.randint(6, 10))] + [rng.randint(69, 89)]
        else:
            offsets = [rng.randint(0, 66) for _ in range(rng.randint(0, 4))]
        for off in offsets:
            grade = rng.choices([6, 7, 8], weights=[33, 36, 31])[0]
            subject = "science" if rng.random() < 0.55 else "maths"
            present = round(enrolled[grade] * rng.uniform(0.68, 0.95))
            data = {"session_date": self.day(off).isoformat(), "grade": grade, "subject": subject,
                    "project_title": rng.choice(PBL_PROJECTS[subject]),
                    "stage": rng.choice(["launch", "investigation", "investigation", "presentation", "reflection"]),
                    "students_enrolled": enrolled[grade], "students_present": present}
            if rng.random() < 0.3:
                data["challenges"] = rng.choice(PBL_CHALLENGES)
            teacher = rng.choices(teachers, weights=[5, 3, 2, 1][: len(teachers)])[0]
            self.add_sub("pbl_session_log", "pbl", s, teacher, self.day(off), data, lang)

        brps = self.staff[s["block_code"]]
        brp = brps[int(s["school_code"][-3:]) % len(brps)]  # deterministic split of schools between the 2 BRPs
        visit_offsets = [rng.randint(0, 59) for _ in range(rng.choice([0, 1, 1, 2]))]
        if rng.random() < 0.38 + 0.45 * q:
            visit_offsets.append(rng.randint(60, 89))
        base = 2.0 + 1.1 * q
        for off in visit_offsets:
            grade = rng.choice([6, 7, 8])
            data = {"visit_date": self.day(off).isoformat(), "grade": grade,
                    "subject": "science" if rng.random() < 0.55 else "maths",
                    "session_observed": rng.random() < 0.9,
                    "students_enrolled": enrolled[grade], "students_present": round(enrolled[grade] * rng.uniform(0.65, 0.95)),
                    "materials_available": rng.random() < 0.55 + 0.35 * q}
            if data["session_observed"]:
                trend = -0.55 * (1 - off / 89)
                data["observation_score"] = int(self.clip(round(base + trend + rng.gauss(0, 0.45)), 1, 4))
            if not data["materials_available"]:
                data["materials_missing"] = rng.choice(MATERIALS)
            if rng.random() < 0.6:
                data["support_needed"] = rng.sample(["materials", "teacher_training", "timetable_slot", "community_support"], rng.randint(1, 2))
            self.add_sub("pbl_brp_visit", "pbl", s, brp, self.day(off), data, lang, channels=(40, 35, 20, 5))
        self.pbl_assessments(s, enrolled, running)

    def pbl_assessments(self, s, enrolled, running):
        # Own random stream, added after the rest: the reports above stay exactly as they were.
        rng, q = random.Random(f"{self.seed}-assessment-{s['school_code']}"), s["_quality"]
        if not running and rng.random() < 0.7:
            return
        for _ in range(rng.choice([1, 2, 2, 3]) if running else 1):
            off = rng.randint(10, 89)
            grade = rng.choice([6, 7, 8])
            assessed = round(enrolled[grade] * rng.uniform(0.8, 0.97))
            below = round(assessed * self.clip(0.55 - 0.45 * q + rng.gauss(0, 0.08), 0.02, 0.9))
            data = {"assessment_date": self.day(off).isoformat(), "grade": grade,
                    "subject": "science" if rng.random() < 0.55 else "maths", "students_assessed": assessed,
                    "average_score_pct": round(self.clip(36 + 32 * q + 0.04 * off + rng.gauss(0, 7), 12, 95)),
                    "students_below_40": below}
            teacher = rng.choice(self.teachers(s))
            self.add_sub("pbl_assessment", "pbl", s, teacher, self.day(off), data, "hi", channels=(30, 15, 40, 15), rng=rng)

    def step(self, s):
        rng, q = self.rng, s["_quality"]
        lang = "kn"
        head = self.head(s)
        month_starts = []
        m = self.start.replace(day=1)
        while m <= self.end:
            month_starts.append(m)
            m = (m + timedelta(days=32)).replace(day=1)
        for idx, ms in enumerate(month_starts):
            is_current = ms.year == self.end.year and ms.month == self.end.month
            if rng.random() > (0.45 if is_current else 0.55 + 0.4 * q):
                continue
            day = rng.randint(1, self.end.day) if is_current else rng.randint(18, 28)
            when = ms.replace(day=day)
            if when < self.start:
                continue
            data = {"month": ms.strftime("%Y-%m"),
                    "attendance_pct": round(self.clip(72 + 18 * q + idx * 1.2 + rng.gauss(0, 4), 40, 100)),
                    "assessment_done": rng.random() < 0.7,
                    "classroom_observations": 0 if rng.random() < 0.1 else rng.randint(1, 8),
                    "leadership_goal_status": rng.choices(["not_started", "in_progress", "achieved"], weights=[15, 60, 25])[0],
                    "sdmc_meeting_held": rng.random() < 0.45 + 0.35 * q}
            if data["assessment_done"]:
                data["assessment_avg_pct"] = round(self.clip(38 + 26 * q + idx * 1.6 + rng.gauss(0, 7), 10, 100))
            if data["classroom_observations"]:
                data["teacher_practice_score"] = int(self.clip(round(2.0 + 1.1 * q + rng.gauss(0, 0.55)), 1, 4))
            if data["sdmc_meeting_held"]:
                data["parents_attended"] = rng.randint(12, 70)
            reporter = head if rng.random() < 0.85 else self.staff[s["cluster_code"]][0]
            self.add_sub("step_indicator_checkin", "step", s, reporter, when, data, lang, channels=(35, 25, 40, 0))

        crp = self.staff[s["cluster_code"]][0]
        offsets = [rng.randint(0, 59) for _ in range(rng.choice([0, 1, 1, 2]))]
        if rng.random() < 0.45 + 0.42 * q:
            offsets.append(rng.randint(60, 89))
        for off in offsets:
            when = self.day(off)
            data = {"visit_date": when.isoformat(), "classrooms_observed": 0 if rng.random() < 0.05 else rng.randint(1, 4),
                    "hm_discussion_done": rng.random() < 0.85}
            if data["classrooms_observed"]:
                data["observation_score"] = int(self.clip(round(2.0 + 1.1 * q - 0.4 * (1 - off / 89) + rng.gauss(0, 0.5)), 1, 4))
            if data["hm_discussion_done"]:
                data["action_points"] = rng.choice(CRP_ACTIONS)
                data["follow_up_date"] = (when + timedelta(days=rng.randint(14, 30))).isoformat()
            if rng.random() < 0.5:
                data["support_needed"] = rng.sample(["teacher_training", "learning_materials", "leadership_coaching", "community_support"], rng.randint(1, 2))
            self.add_sub("step_crp_visit", "step", s, crp, when, data, lang, channels=(40, 35, 20, 5))

    def stem(self, s):
        rng = self.rng
        for _ in range(rng.randint(5, 12)):
            off = rng.randint(0, 89)
            data = {"session_date": self.day(off).isoformat(), "grade": rng.choice([5, 6, 7, 8]),
                    "activity": rng.choice(STEM_ACTIVITIES), "students_present": rng.randint(20, 45),
                    "equipment_working": rng.random() < 0.85}
            if not data["equipment_working"]:
                data["equipment_issue"] = rng.choice(STEM_ISSUES)
            self.add_sub("step_stem_lab_log", "step", s, rng.choice(self.teachers(s)), self.day(off), data, "kn")

    def mip(self, s, programme):
        rng, q = self.rng, s["_quality"]
        lang = "hi" if s["state_code"] == "BR" else "kn"
        if s["school_code"] not in ("BR-A1-001", "KA-G1-001") and rng.random() < 0.28 - 0.18 * q:
            return  # some schools have not started a project yet
        field_staff = self.staff[s["block_code"]] if s["state_code"] == "BR" else self.staff[s["cluster_code"]]
        projects = rng.sample(MIP_PROJECTS, 1 if rng.random() < 0.8 else 2)
        for project in projects:
            off = rng.randint(0, 45)
            pct = rng.randint(5, 20)
            for _ in range(rng.randint(1, 4)):
                if off > 89:
                    break
                status = "started" if pct < 25 else "in_progress"
                if pct >= 90 and rng.random() < 0.7 + 0.2 * q:
                    status, pct = "submitted", 100
                data = {"project": project, "status": status, "percent_complete": pct, "task_done": rng.choice(MIP_TASKS)}
                if status != "submitted" and rng.random() < 0.35:
                    data["blocker"] = rng.choice(MIP_BLOCKERS)
                reporter = self.head(s) if rng.random() < 0.75 else field_staff[0]
                self.add_sub("mip_progress_update", programme, s, reporter, self.day(off), data, lang)
                if status == "submitted":
                    break
                off += rng.randint(10, 28)
                pct = min(100, pct + rng.randint(10, 30 + int(15 * q)))

    def build_reports(self):
        rng = self.rng
        lab_schools: set[str] = set()
        for b in sorted({s["block_code"] for s in self.schools if s["state_code"] == "KA"}):
            lab_schools.update(sorted(s["school_code"] for s in self.schools if s["block_code"] == b)[:10])
        for s in self.schools:
            if "pbl" in s["programmes"]:
                self.pbl(s)
            if "step" in s["programmes"]:
                self.step(s)
                if s["school_code"] in lab_schools:
                    self.stem(s)
            if "shikshagraha" in s["programmes"]:
                self.mip(s, "shikshagraha")
            elif "step" in s["programmes"] and rng.random() < 0.5:
                self.mip(s, "step")

    # ------------------------------------------------------------ output
    def write(self, out: Path):
        imis = out / "imis_mock"
        sample = out / "sample"
        imis.mkdir(parents=True, exist_ok=True)
        sample.mkdir(parents=True, exist_ok=True)
        school_cols = ["school_code", "school_name", "state_code", "state_name", "district_code", "district_name",
                       "block_code", "block_name", "cluster_code", "cluster_name", "management", "lowest_class",
                       "highest_class", "total_enrolment", "programmes"]
        with open(imis / "schools.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=school_cols)
            w.writeheader()
            for s in self.schools:
                w.writerow({k: (";".join(s[k]) if k == "programmes" else s[k]) for k in school_cols})
        with open(imis / "users.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(self.users[0]))
            w.writeheader()
            w.writerows(self.users)
        with open(sample / "submissions.jsonl", "w", encoding="utf-8") as f:
            for row in sorted(self.subs, key=lambda r: r["report_date"]):
                f.write(json.dumps(row, ensure_ascii=False) + "\n")


def generate(out: Path, end: date, seed: int = 42) -> dict:
    world = World(seed, end)
    world.build_geography()
    world.build_people()
    world.build_reports()
    world.write(out)
    return {"schools": len(world.schools), "users": len(world.users), "submissions": len(world.subs),
            "from": world.start.isoformat(), "to": end.isoformat()}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default="data")
    ap.add_argument("--end", default=date.today().isoformat(), help="last day of sample data (YYYY-MM-DD)")
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()
    print(generate(Path(args.out), date.fromisoformat(args.end), args.seed))


if __name__ == "__main__":
    main()
