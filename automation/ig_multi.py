"""ig_multi.py — Instagram の追加3アカウント(クアン・カズヤ・電工)の投稿(2027-01-01 接続)。
@tyokobisakusaku は従来どおり cloud_post.py。ここでは扱わない。
出す物は ig_multi.json の posts に日時(pin "YYYY-MM-DD HH" JST)つきで書いた動画だけ。自動で選ばない・前倒ししない・取り戻さない。
さらに konan_ok.json に「出して良い」の記録があり、ファイルの大きさまで一致する動画だけ出す(無ければ出さずに警告)。
1アカウント1日1本。公開の直前に state へ控えるので、途中で失敗しても同じ動画を二度出さない。DRY=1 は接続と予定の確認だけ。
環境変数: IGM_<SECRET>_USER_ID / IGM_<SECRET>_TOKEN"""
import datetime, json, os, sys, time, urllib.error, urllib.parse, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__)); B = "https://graph.instagram.com/v21.0"; STATE_F = os.path.join(HERE, "ig_multi_state.json")
DRY = bool(os.environ.get("DRY")); WINDOW_H = 5


def call(path, data=None, **q):
    u = f"{B}/{path}" + ("?" + urllib.parse.urlencode(q) if q else "")
    try: return json.load(urllib.request.urlopen(urllib.request.Request(u, data=urllib.parse.urlencode(data).encode() if data else None), timeout=90))
    except urllib.error.HTTPError as e: raise RuntimeError(f"HTTP {e.code} {e.read().decode('utf-8', 'replace')[:300]}")


def load(n, d=None):
    f = os.path.join(HERE, n)
    return json.load(open(f, encoding="utf-8")) if os.path.exists(f) else d


def approved(p, ok):
    r = ok.get(p["video"]); f = os.path.join(HERE, "..", "videos", p["video"])
    return isinstance(r, dict) and bool(str(r.get("said") or "").strip()) and os.path.exists(f) and os.path.getsize(f) == r.get("size")


def app_ready(p):
    """need_app {"id","min"} がある動画は、その版が App Store に出てから出す(動画が案内する中身が、まだアプリに無い間は出さない)。読めない時も出さない。"""
    n = p.get("need_app")
    if not n: return True
    try:
        v = json.load(urllib.request.urlopen(f"https://itunes.apple.com/lookup?id={n['id']}&country=jp&t={int(time.time())}", timeout=30))["results"][0]["version"]
        return [int(x) for x in v.split(".")] >= [int(x) for x in n["min"].split(".")]
    except Exception: return False


def due(p, now):
    t = datetime.datetime.strptime(p["pin"], "%Y-%m-%d %H")
    return t <= now < t + datetime.timedelta(hours=WINDOW_H) and t.date() == now.date()


def select(conf, state, ok, now):
    """(今出す物, 未承認で止めた物)"""
    go, held = [], []
    for a in conf["accounts"]:
        done = state.get(a["handle"], {})
        if any(v["at"][:10] == now.strftime("%Y-%m-%d") for v in done.values()): continue
        for p in conf["posts"]:
            if p["account"] != a["handle"] or p["video"] in done or not due(p, now): continue
            if approved(p, ok): go.append((a, p)); break
            held.append(p)
    return go, held


def publish(a, p, state, base):
    uid, tok = os.environ[f"IGM_{a['secret']}_USER_ID"], os.environ[f"IGM_{a['secret']}_TOKEN"]
    assert call("me", fields="username", access_token=tok)["username"] == a["handle"], "鍵が別のアカウント"
    assert "#PR" in p["caption"], "#PR が無い"
    d = {"media_type": "REELS", "video_url": f"{base}/{p['video']}", "caption": p["caption"], "share_to_feed": "true", "access_token": tok}
    if p.get("cover"): d["cover_url"] = f"{base}/{p['cover']}"
    c = call(f"{uid}/media", d)["id"]
    for _ in range(30):
        time.sleep(6); s = call(c, fields="status_code,status", access_token=tok)
        if s.get("status_code") == "FINISHED": break
        if s.get("status_code") == "ERROR": raise RuntimeError(f"変換エラー {s.get('status')}")
    else: raise RuntimeError("変換が終わらない")
    rec = state.setdefault(a["handle"], {})[p["video"]] = {"at": (datetime.datetime.utcnow() + datetime.timedelta(hours=9)).isoformat()[:19], "id": "公開を試みた"}
    json.dump(state, open(STATE_F, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    rec["id"] = call(f"{uid}/media_publish", {"creation_id": c, "access_token": tok})["id"]
    json.dump(state, open(STATE_F, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return rec["id"]


def main():
    conf = load("ig_multi.json"); state = load("ig_multi_state.json", {}); ok = load("konan_ok.json", {}); base = "https://raw.githubusercontent.com/githabkonan/konan-apps/main/videos"   # 動画と表紙の置き場。Pages と違い push 直後から開ける
    now = datetime.datetime.utcnow() + datetime.timedelta(hours=9); err = 0
    go, held = select(conf, state, ok, now)
    for p in held: print(f"::warning::承認の記録が無いため出さない {p['account']} {p['video']}")
    if DRY:
        for a in conf["accounts"]:
            try: print("接続OK", call("me", fields="username,account_type", access_token=os.environ[f"IGM_{a['secret']}_TOKEN"])["username"], "予定", [x["pin"] + " " + x["video"] for x in conf["posts"] if x["account"] == a["handle"]])
            except Exception as e: err = 1; print("::error::接続NG", a["handle"], str(e)[:160])
        print("今出す物(DRY)", [(a["handle"], p["video"]) for a, p in go]); sys.exit(err)
    for a, p in go:
        if not app_ready(p): err = 1; print(f"::error::アプリの {p['need_app']['min']} 版が未公開なので出さない {p['account']} {p['video']}"); continue
        try: print("投稿OK", a["handle"], p["video"], publish(a, p, state, base))
        except Exception as e: err = 1; print(f"::error::Instagram {a['handle']} {p['video']} {str(e)[:250]}")
    if not go: print("今出す物は無い")
    sys.exit(err)


if __name__ == "__main__": main()
