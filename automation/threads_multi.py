"""threads_multi.py — Threads 複数アカウントの定時投稿(2026-12-09)。

1アカウント=1ジャンル。automation/threads_accounts.json の表どおりに、各アカウント1日1本だけ出す。
  - 本文に URL を置かない。URL は自己返信(queue の "reply")に置く(本文URL入りは再生の中央値2回・なしは197回)。
  - その日の時刻(hour_jst)を過ぎていれば出す=GitHub の遅延で枠を逃さない。1日1本は last_date で守る。
  - 原稿を使い切ったら同じ文を出さずに止める(同文の再投稿=スパム判定の危険・F-615)。
  - 失敗・原稿切れは最後に exit 1(run を赤にして気づけるようにする)。他のアカウントは続行する。
環境変数: <SECRET>_THREADS_USER_ID / <SECRET>_THREADS_ACCESS_TOKEN、DRY=1 で投稿せず /me と次の原稿だけ確認。
"""
import datetime, json, os, sys, time, urllib.error, urllib.parse, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
B = "https://graph.threads.net/v1.0"
STATE_F = os.path.join(HERE, "threads_multi_state.json")
DRY = bool(os.environ.get("DRY"))
FORCE = bool(os.environ.get("FORCE"))
ONLY = os.environ.get("ONLY", "")          # 1アカウントだけ動かす(手動テスト用)
STOCK_WARN = 3                             # 残りがこの本数以下なら警告を出す


def call(path, data=None):
    url = f"{B}/{path}"
    req = urllib.request.Request(url, data=urllib.parse.urlencode(data).encode()) if data else urllib.request.Request(url)
    try:
        return json.load(urllib.request.urlopen(req, timeout=60))
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"HTTP {e.code} {e.read().decode('utf-8', 'replace')[:300]}")


def publish(uid, tok, text, reply_to=None):
    d = {"media_type": "TEXT", "text": text, "access_token": tok}
    if reply_to:
        d["reply_to_id"] = reply_to
    cid = call(f"{uid}/threads", d)["id"]
    for _ in range(10):                    # コンテナが FINISHED になるのを待つ(待たずに publish すると 400)
        time.sleep(4)
        st = call(f"{cid}?fields=status&access_token={urllib.parse.quote(tok)}").get("status")
        if st in ("FINISHED", None):
            break
        if st == "ERROR":
            raise RuntimeError("container ERROR")
    return call(f"{uid}/threads_publish", {"creation_id": cid, "access_token": tok})["id"]


PT = "128934847"                           # App Store Connect の provider ID(キャンペーンリンク用)


def campaign(url, key):
    """App Store の URL にキャンペーン印を付ける(ct=th_<アカウントkey>)。
    App Store Connect の App アナリティクス →「キャンペーン」で、どのアカウントから何件入ったかが分かる。"""
    if url and "apps.apple.com" in url and "ct=" not in url:
        url += ("&" if "?" in url else "?") + f"pt={PT}&ct=th_{key}&mt=8"
    return url


def reply_url(uid, tok, pid, url):
    time.sleep(25)                         # 公開直後は返信先が未反映のことがある
    return publish(uid, tok, url, reply_to=pid)


def main():
    conf = json.load(open(os.path.join(HERE, "threads_accounts.json"), encoding="utf-8"))
    state = json.load(open(STATE_F, encoding="utf-8")) if os.path.exists(STATE_F) else {}
    now = datetime.datetime.utcnow() + datetime.timedelta(hours=9)
    today = now.strftime("%Y-%m-%d")
    errors = []
    for a in conf["accounts"]:
        key = a["key"]
        if not a.get("enabled", True) or (ONLY and ONLY != key):
            continue
        st = state.setdefault(key, {"next": 0, "last_date": ""})
        uid = os.environ.get(f"{a['secret']}_THREADS_USER_ID", "")
        tok = os.environ.get(f"{a['secret']}_THREADS_ACCESS_TOKEN", "")
        if not uid or not tok:
            errors.append(f"{key}: 鍵が無い({a['secret']}_THREADS_*)"); continue
        q = json.load(open(os.path.join(HERE, a["queue"]), encoding="utf-8"))
        try:
            me = call(f"me?fields=username&access_token={urllib.parse.quote(tok)}").get("username")
            if me != a["handle"]:          # 別アカウントの鍵で出さない(宛先の取り違え防止)
                errors.append(f"{key}: 鍵の持ち主が {me}(表は {a['handle']})"); continue
            # 前回付けられなかった URL 返信を先に片付ける
            pend = st.get("pending_reply")
            if pend and not DRY:
                try:
                    reply_url(uid, tok, pend["pid"], pend["url"]); st.pop("pending_reply")
                    print(f"{key}: 保留の URL 返信 OK → {pend['pid']}")
                except Exception as e:
                    pend["tries"] = pend.get("tries", 0) + 1
                    if pend["tries"] >= 5:
                        st.pop("pending_reply")
                    errors.append(f"{key}: URL 返信に失敗({pend['tries']}回目){str(e)[:120]}")
            left = len(q) - st["next"]
            if DRY:
                nxt = q[st["next"]]["text"][:40] if left > 0 else "(原稿切れ)"
                print(f"{key}: @{me} OK / 残り{left}本 / 次: {nxt}"); continue
            if st["last_date"] == today:
                continue                   # 今日はもう出した
            if now.hour < int(a["hour_jst"]) and not FORCE:
                continue                   # まだ時刻前(FORCE=1 は手動テスト用。1日1本の上限は外れない)
            if left <= 0:
                errors.append(f"{key}: 原稿を使い切った({len(q)}本)。足すまで投稿しない"); continue
            item = q[st["next"]]
            text = item["text"].strip()
            # 二重投稿の防止: state の保存に失敗したラン(push 競合など)の次でも同じ日に2本出さない。
            # アカウント自身の直近の投稿を API で見て、今日すでに出ていれば記録だけ合わせて出さない。
            recent = call(f"me/threads?fields=text,timestamp&limit=5&access_token={urllib.parse.quote(tok)}").get("data", [])
            def _jst(ts):
                return (datetime.datetime.strptime(ts[:19], "%Y-%m-%dT%H:%M:%S") + datetime.timedelta(hours=9)).strftime("%Y-%m-%d")
            if any(_jst(r["timestamp"]) == today for r in recent if r.get("timestamp")):
                st["last_date"] = today
                print(f"{key}: 今日はもう投稿がある → 出さない"); continue
            # 記録が巻き戻っていても同じ原稿を二度出さない: 既に出ている原稿は飛ばして次へ進む
            while any((r.get("text") or "").strip()[:40] == text[:40] for r in recent):
                st["next"] += 1
                print(f"{key}: 原稿{st['next'] - 1}は既に出ている → 飛ばす")
                if st["next"] >= len(q):
                    break
                item = q[st["next"]]; text = item["text"].strip()
            if st["next"] >= len(q):
                errors.append(f"{key}: 原稿を使い切った({len(q)}本)。足すまで投稿しない"); continue
            if "http" in text:
                errors.append(f"{key}: 原稿{st['next']}の本文に URL がある。出さない"); continue
            pid = publish(uid, tok, text[:500])
            st["next"] += 1; st["last_date"] = today
            st.setdefault("log", []).append({"date": today, "pid": pid, "i": st["next"] - 1})
            st["log"] = st["log"][-60:]
            print(f"{key}: 投稿 OK {pid}(残り{left - 1}本)")
            json.dump(state, open(STATE_F, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            if item.get("reply"):
                try:
                    reply_url(uid, tok, pid, campaign(item["reply"], key)); print(f"{key}: URL 返信 OK")
                except Exception as e:
                    st["pending_reply"] = {"pid": pid, "url": campaign(item["reply"], key), "tries": 1}
                    errors.append(f"{key}: URL 返信に失敗(次のランで再試行){str(e)[:120]}")
            if left - 1 <= STOCK_WARN:
                print(f"::warning::{key}: 原稿の残りが {left - 1} 本")
        except Exception as e:
            errors.append(f"{key}: {str(e)[:200]}")
        finally:
            json.dump(state, open(STATE_F, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for e in errors:
        print(f"::error::{e}")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
