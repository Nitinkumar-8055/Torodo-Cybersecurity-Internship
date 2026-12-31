"""Task 2 access review. Run inside the kit folder: python access_review.py"""
import csv
from datetime import datetime, date, timedelta

REVIEW = date(2026, 11, 30)

def read(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))

def day(text):  # HR files mix two date formats
    fmt = "%Y-%m-%d" if text[4:5] == "-" else "%d-%m-%Y"
    return datetime.strptime(text.strip(), fmt).date()

def ist(text):  # UTC text -> IST
    clean = text.replace(" UTC", "").replace("T", " ").replace("Z", "").strip()
    return datetime.fromisoformat(clean) + timedelta(hours=5, minutes=30) if clean else None

def mail(text):  # old and new domain are the same mailbox
    return text.strip().lower().replace("@ghatpathcoaches.", "@ghatpath.")

# 1. Who left? Keep only the newest HR row for each employee.
current = {}
for r in read("hr/hr_roster.csv"):
    old = current.get(r["employee_id"])
    if not old or day(r["join_date"]) > day(old["join_date"]):
        current[r["employee_id"]] = r

gone = {}  # id -> (name, last allowed day)
for pid, r in current.items():
    if r["status"] == "Left" and r["exit_date"] and day(r["exit_date"]) <= REVIEW:
        gone[pid] = (" ".join(r["full_name"].split()), day(r["exit_date"]))

contractors = read("hr/contractors.csv")
for c in contractors:
    if day(c["access_end"]) < REVIEW:
        gone[c["contractor_id"]] = (c["full_name"], day(c["access_end"]))

# 2. Link every account to a person.
directory = read("exports/directory_accounts.csv")
work_mail = {mail(c["work_email"]): c["contractor_id"] for c in contractors}
by_user, by_mail = {}, dict(work_mail)
for a in directory:
    pid = a["employee_id"] or work_mail.get(mail(a["email"]))
    by_user[a["username"]] = pid
    if pid:
        by_mail[mail(a["email"])] = pid

found = []

def check(pid, system, account, enabled, used):
    if pid not in gone:
        return
    name, end = gone[pid]
    late = sorted(t for t in used if t and t.date() > end)
    if not enabled and not late:
        return
    seen = "; ".join(t.strftime("%d %b %H:%M") for t in late)
    found.append({
        "person": name, "id": pid, "system": system, "account": account,
        "last_allowed_day": end.isoformat(), "enabled": "yes" if enabled else "no",
        "used_after_exit_IST": seen,
        "action": "Escalate today, disable, keep logs, do not contact" if late
                  else "Disable within 1 working day" + (" and tell the sponsor" if pid.startswith("CTR") else ""),
    })

# 3. Check the four systems.
for a in directory:
    check(by_user[a["username"]], "directory", a["username"],
          a["enabled"] == "TRUE", [ist(a["last_logon_utc"])])

for a in read("exports/booking_console_users.csv"):
    t = a["last_login_ist"]  # already IST, day/month/year
    used = [datetime.strptime(t, "%d/%m/%Y %H:%M")] if t else []
    check(by_mail.get(mail(a["login_email"])), "booking_console", a["login_email"],
          a["status"] in ("Active", "Locked"), used)

for a in read("exports/finance_users.csv"):
    code = a["user_code"]
    check(code[:3] + "-" + code[3:], "finance", code,
          a["active"] == "Y", [ist(a["last_login"])])

sessions = read("exports/vpn_sessions.csv")
for a in read("exports/vpn_accounts.csv"):
    used = [ist(s["start_utc"]) for s in sessions if s["username"] == a["username"]]
    check(by_user.get(a["username"]), "vpn", a["username"], a["enabled"] == "yes", used)

found.sort(key=lambda r: (not r["used_after_exit_IST"], r["person"], r["system"]))
with open("access_review.csv", "w", encoding="utf-8", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(found[0]) if found else ["person"])
    w.writeheader()
    w.writerows(found)

print(f"{len(found)} findings written to access_review.csv")
for r in found:
    print(r["person"], "|", r["system"], "|", r["used_after_exit_IST"] or "no use after exit")
