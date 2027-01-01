"""threads_multi.py — Threads 複数アカウントの定時投稿(2026-12-09)。

1アカウント=1ジャンル。automation/threads_accounts.json の表どおりに、各アカウント1日2本(konan 2026-12-09 決定):
  朝6時も夜18時も同じ型(時刻は konan 2026-12-16 12:34 指示): 本文=たわいもない普通の情報発信(2〜3文)。アプリの話・「返信に」は本文に書かない。
  3段階(konan 2026-12-16 12:26「URLと繋がってない時がある。3段階返信構成にして繋げて」):
    ①本文 → ②本文への返信=話題とアプリをつなぐ一文(queue の "bridge") → ③②への返信=アプリの URL だけ(queue の "reply")。
    bridge が無い原稿は従来どおり ①→URL の2段階で出す。
    原稿に bridge_after = {app_id, version, bridge} があれば、その版が App Store で配信中になってからは、つなぎをそちらに替える(pick_bridge)。
  時刻・本数・割当は konan の了承なしに変えない(「運用方法は勝手に変えるな」12/9)。
  - 本文に URL を置かない。URL は自己返信(queue の "reply")に置く(本文URL入りは再生の中央値2回・なしは197回)。
  - 枠の時刻から5時間以内なら出す(朝6〜10時台 / 夜18〜22時台)=GitHub の遅延で枠を逃さない。窓を過ぎた枠は捨てる(取り戻しの連投をしない)。
  - 原稿を使い切ったら同じ文を出さずに止める(同文の再投稿=スパム判定の危険・F-615)。
  - 失敗・原稿切れは最後に exit 1(run を赤にして気づけるようにする)。他のアカウントは続行する。
環境変数: <SECRET>_THREADS_USER_ID / <SECRET>_THREADS_ACCESS_TOKEN、DRY=1 で投稿せず /me と次の原稿だけ確認。
"""
import datetime, json, os, re, sys, time, urllib.error, urllib.parse, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
B = "https://graph.threads.net/v1.0"
STATE_F = os.path.join(HERE, "threads_multi_state.json")
DRY = bool(os.environ.get("DRY"))
FORCE = bool(os.environ.get("FORCE"))
ONLY = os.environ.get("ONLY", "")          # 1アカウントだけ動かす(手動テスト用)
WINDOW_H = 5                               # 枠の時刻から何時間以内なら出すか(GitHub の遅延の吸収)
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


def ok_key(item):
    import hashlib
    return hashlib.sha1("|".join((item.get(k) or "").strip() for k in ("text", "bridge", "reply")).encode()).hexdigest()[:16]


def konan_ok(item):
    """konan 2027-01-01 19:20「文章の投稿も俺が確認する」。threads_ok.json に承認の記録がある原稿だけ出す。
    文章を1字でも直すと記録と合わなくなり、もう一度確認が要る。「all」に said があれば全部任された状態。"""
    try:
        ok = json.load(open(os.path.join(HERE, "threads_ok.json"), encoding="utf-8"))
    except Exception:
        return False
    return any(isinstance(ok.get(k), dict) and bool(str(ok[k].get("said") or "").strip()) for k in ("all", ok_key(item)))


def waiting_reauth(a, msg, now):
    """本人の再許可待ちと分かっている鍵切れか(threads_accounts.json の reauth_since から14日間だけ True)。

    2026-12-29: 1アカの鍵切れで run が毎回赤になり、他の工程が壊れても見分けが付かなかった。
    投稿は毎回試すので、鍵が直れば何も触らず再開する。14日を過ぎるか、鍵切れ以外の失敗なら赤に戻す。
    """
    since = a.get("reauth_since")
    if not since or "Session has expired" not in msg:
        return False
    return 0 <= (now.date() - datetime.date.fromisoformat(since)).days <= 14


PT = "128934847"                           # App Store Connect の provider ID(キャンペーンリンク用)


def campaign(url, key):
    """App Store の URL にキャンペーン印を付ける(ct=th_<アカウントkey>)。
    App Store Connect の App アナリティクス →「キャンペーン」で、どのアカウントから何件入ったかが分かる。"""
    if url and "apps.apple.com" in url and "ct=" not in url:
        url += ("&" if "?" in url else "?") + f"pt={PT}&ct=th_{key}&mt=8"
    return url


def reply_url(uid, tok, pid, url):
    time.sleep(25)                         # 公開直後は返信先が未反映のことがある
    try:
        return publish(uid, tok, url, reply_to=pid)
    except RuntimeError as e:              # 12/9 it・12/10 saku と2日続けて直後の返信だけ HTTP 400 → 同じランでもう1回
        print(f"::warning::URL 返信 1回目失敗 → 60秒後に再試行 {str(e)[:160]}")
        time.sleep(60)
        return publish(uid, tok, url, reply_to=pid)


def reply_chain(uid, tok, pend, on_step):
    """pend = {pid, url, bridge?, bridge_pid?}。つなぎの返信 → その返信に URL、の順に付ける。
    つなぎが済んだら bridge_pid を控えるので、URL だけ失敗した時の再試行でつなぎを二重に出さない。"""
    if pend.get("bridge") and not pend.get("bridge_pid"):
        pend["bridge_pid"] = reply_url(uid, tok, pend["pid"], pend["bridge"])
        on_step()
    if pend.get("url"):
        reply_url(uid, tok, pend.get("bridge_pid") or pend["pid"], pend["url"])


def save(state):
    json.dump(state, open(STATE_F, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def live_version(app_id):
    """App Store(日本)で今配信中の版。鍵の要らない iTunes Lookup で引く。取れなければ None。
    t= を付けないと Apple 側の古い控えが返り、公開済みの版を見落とす(2026-12-25 CCNA 1.3.0 で実測)。"""
    try:
        d = json.load(urllib.request.urlopen(f"https://itunes.apple.com/lookup?id={app_id}&country=jp&t={int(time.time())}", timeout=20))
        return d["results"][0]["version"]
    except Exception:
        return None


def _ver(v):
    return tuple(int(x) for x in re.findall(r"\d+", v or "")[:4])


def pick_bridge(item, lookup=live_version):
    """つなぎの一文を選ぶ。原稿に bridge_after = {app_id, version, bridge} があり、その版が App Store で
    配信中になっていれば、そちらを使う。新しい版に入れた内容(例: CCNA の新範囲 v2.0 対応)を、
    版が公開される前に言わないための決まり(2026-12-23)。引けない時・版が古い時は、ふだんの bridge を使う。"""
    ba = item.get("bridge_after") or {}
    if ba.get("bridge") and ba.get("app_id") and ba.get("version"):
        lv = lookup(ba["app_id"])
        if lv and _ver(lv) >= _ver(ba["version"]):
            return ba["bridge"].strip()
    return (item.get("bridge") or "").strip()


def pick_queue(slot, st, now, lookup=live_version):
    """枠に alt = {queue, app_id} があり、そのアプリが App Store で配信中なら、1日おきに alt の原稿を出す。
    未公開のアプリを宣伝しないための決まり(2026-12-29 3億分の1)。未公開・引けない時・alt の原稿切れは、ふだんの原稿。"""
    alt = slot.get("alt") or {}
    f = os.path.join(HERE, alt.get("queue", ""))
    if not alt.get("app_id") or not os.path.isfile(f) or now.toordinal() % 2:
        return slot
    if st["q"].get(alt["queue"], 0) >= len(json.load(open(f, encoding="utf-8"))) or not lookup(alt["app_id"]):
        return slot
    return {**slot, "queue": alt["queue"]}


def main():
    conf = json.load(open(os.path.join(HERE, "threads_accounts.json"), encoding="utf-8"))
    state = json.load(open(STATE_F, encoding="utf-8")) if os.path.exists(STATE_F) else {}
    now = datetime.datetime.utcnow() + datetime.timedelta(hours=9)
    today = now.strftime("%Y-%m-%d")
    errors = []

    def _jst(ts):
        return datetime.datetime.strptime(ts[:19], "%Y-%m-%dT%H:%M:%S") + datetime.timedelta(hours=9)

    for a in conf["accounts"]:
        key = a["key"]
        if not a.get("enabled", True) or (ONLY and ONLY != key):
            continue
        slots = sorted(a["slots"], key=lambda x: int(x["hour_jst"]))
        st = state.setdefault(key, {})
        if "next" in st or "last_date" in st:          # 旧形式(1日1枠)からの移行: 夜枠=宣伝の原稿として引き継ぐ
            st.setdefault("q", {})[slots[-1]["queue"]] = st.pop("next", 0)
            st.setdefault("done", {})[str(slots[-1]["hour_jst"])] = st.pop("last_date", "")
        st.setdefault("q", {}); st.setdefault("done", {})
        uid = os.environ.get(f"{a['secret']}_THREADS_USER_ID", "")
        tok = os.environ.get(f"{a['secret']}_THREADS_ACCESS_TOKEN", "")
        if not uid or not tok:
            errors.append(f"{key}: 鍵が無い({a['secret']}_THREADS_*)"); continue
        try:
            me = call(f"me?fields=username&access_token={urllib.parse.quote(tok)}").get("username")
            if me != a["handle"]:          # 別アカウントの鍵で出さない(宛先の取り違え防止)
                errors.append(f"{key}: 鍵の持ち主が {me}(表は {a['handle']})"); continue
            # 前回付けられなかった URL 返信を先に片付ける
            pend = st.get("pending_reply")
            if pend and not DRY:
                try:
                    reply_chain(uid, tok, pend, lambda: save(state)); st.pop("pending_reply")
                    print(f"{key}: 保留の URL 返信 OK → {pend['pid']}")
                except Exception as e:
                    pend["tries"] = pend.get("tries", 0) + 1
                    if pend["tries"] >= 5:
                        st.pop("pending_reply")
                    errors.append(f"{key}: URL 返信に失敗({pend['tries']}回目){str(e)[:120]}")
            if DRY:
                for s in slots:
                    f = os.path.join(HERE, s["queue"])
                    q = json.load(open(f, encoding="utf-8")) if os.path.exists(f) else None
                    n = st["q"].get(s["queue"], 0)
                    if q is None:
                        print(f"{key}: @{me} {s['hour_jst']}時 原稿ファイルがまだ無い(この枠は休み)")
                    else:
                        nxt = q[n]["text"][:36] if n < len(q) else "(原稿切れ)"
                        print(f"{key}: @{me} {s['hour_jst']}時 残り{len(q) - n}本 / 済={st['done'].get(str(s['hour_jst']), '') == today} / 次: {nxt}")
                continue
            # 1日2枠(朝=事実だけ / 夜=事実+アプリ)。出すのは「いま来ている最後の枠」だけ。
            # 朝を逃したまま夜になったら朝の分は出さない(取り戻しの連投をしない)。
            # 枠の窓: 朝=6〜10時台 / 夜=18〜22時台。窓の外では出さない(朝を逃して昼に出す、をしない)。
            def win(i):
                h = int(slots[i]["hour_jst"])
                end = int(slots[i + 1]["hour_jst"]) if i + 1 < len(slots) else 24
                return h, min(h + WINDOW_H, end)
            due = [i for i in range(len(slots)) if win(i)[0] <= now.hour < win(i)[1]]
            if FORCE and not due:
                due = [len(slots) - 1]                 # 手動テスト: 時刻前でも夜枠を1本だけ出す
            if not due:
                continue
            idx = due[-1]; s = slots[idx]; hk = str(s["hour_jst"]); w0, w1 = win(idx)
            if st["done"].get(hk) == today:
                continue                               # この枠は今日もう出した
            s = pick_queue(s, st, now)
            f = os.path.join(HERE, s["queue"])
            if not os.path.exists(f):
                continue                               # 原稿ファイルが無い枠は休み(エラーにしない)
            q = json.load(open(f, encoding="utf-8"))
            n = st["q"].get(s["queue"], 0)
            # 二重投稿の防止: state の保存に失敗したランの次でも同じ枠で2本出さない。
            # アカウント自身の直近の投稿を API で見て、今日この枠の窓の中に投稿が既にあれば出さない。
            recent = call(f"me/threads?fields=text,timestamp&limit=10&access_token={urllib.parse.quote(tok)}").get("data", [])
            if any(r.get("timestamp") and _jst(r["timestamp"]).strftime("%Y-%m-%d") == today
                   and w0 <= _jst(r["timestamp"]).hour < w1 for r in recent):
                st["done"][hk] = today
                print(f"{key}: {hk}時枠の時間帯に今日の投稿が既にある → 出さない"); continue
            # 記録が巻き戻っていても同じ原稿を二度出さない: 既に出ている原稿は飛ばして次へ進む
            while n < len(q) and any((r.get("text") or "").strip()[:40] == q[n]["text"].strip()[:40] for r in recent):
                print(f"{key}: {s['queue']} の原稿{n}は既に出ている → 飛ばす"); n += 1
            st["q"][s["queue"]] = n
            if n >= len(q):
                errors.append(f"{key}: {hk}時枠の原稿を使い切った({s['queue']} {len(q)}本)。足すまで投稿しない"); continue
            item = q[n]; text = item["text"].strip()
            if "http" in text:
                errors.append(f"{key}: {s['queue']} の原稿{n}の本文に URL がある。出さない"); continue
            if not konan_ok(item):
                print(f"::warning::{key}: {hk}時枠は konan の確認待ちのため出さない({s['queue']} の原稿{n})"); continue
            pid = publish(uid, tok, text[:500])
            st["q"][s["queue"]] = n + 1; st["done"][hk] = today
            st.setdefault("log", []).append({"date": today, "slot": hk, "pid": pid, "queue": s["queue"], "i": n})
            st["log"] = st["log"][-90:]
            print(f"{key}: {hk}時枠 投稿 OK {pid}(残り{len(q) - n - 1}本)")
            save(state)
            if item.get("reply"):
                bridge = pick_bridge(item)
                if "http" in bridge:
                    errors.append(f"{key}: {s['queue']} の原稿{n}のつなぎに URL がある。つなぎを省く"); bridge = ""
                # 先に保留として記録してから付ける。途中でランが落ちても次のランが続きから付ける
                st["pending_reply"] = pend = {"pid": pid, "url": campaign(item["reply"], key), "bridge": bridge, "tries": 0}
                save(state)
                try:
                    reply_chain(uid, tok, pend, lambda: save(state)); st.pop("pending_reply")
                    print(f"{key}: {'つなぎ+' if bridge else ''}URL 返信 OK")
                except Exception as e:
                    pend["tries"] = 1
                    errors.append(f"{key}: URL 返信に失敗(次のランで再試行){str(e)[:120]}")
            if len(q) - n - 1 <= STOCK_WARN:
                print(f"::warning::{key}: {s['queue']} の残りが {len(q) - n - 1} 本")
        except Exception as e:
            if waiting_reauth(a, str(e), now):
                print(f"::warning::{key}: 鍵切れ・再許可待ち({a['reauth_since']} から)。他のアカウントは続行")
            else:
                errors.append(f"{key}: {str(e)[:200]}")
        finally:
            save(state)
    for e in errors:
        print(f"::error::{e}")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
