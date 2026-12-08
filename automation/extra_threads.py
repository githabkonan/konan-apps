"""別アカの Threads 定時投稿(sakutto=One Life 21時 / UF=発信 8,12,21時)。
状態なし: 2026-12-08 からの経過日数 × 1日の枠数 + 枠番号 で queue を巡回する。"""
import json, os, sys, time, datetime, urllib.request, urllib.parse
acct = sys.argv[1]
q = json.load(open(f"automation/extra_threads_{acct}.json", encoding="utf-8"))
now = datetime.datetime.utcnow() + datetime.timedelta(hours=9)
slots = q["slots_jst"]
if now.hour not in slots and not os.environ.get("FORCE"):
    print("not my hour", now.hour); sys.exit(0)
slot = slots.index(now.hour) if now.hour in slots else 0
day = (now.date() - datetime.date(2026, 12, 8)).days
posts = q["posts"]
text = posts[(day * len(slots) + slot) % len(posts)]
uid, tok = os.environ["TH_UID"], os.environ["TH_TOK"]
def call(path, d):
    return json.load(urllib.request.urlopen(urllib.request.Request(
        f"https://graph.threads.net/v1.0/{path}", data=urllib.parse.urlencode(d).encode())))
cid = call(f"{uid}/threads", {"media_type": "TEXT", "text": text, "access_token": tok})["id"]
time.sleep(8)
pid = call(f"{uid}/threads_publish", {"creation_id": cid, "access_token": tok})["id"]
print("posted", acct, pid)
