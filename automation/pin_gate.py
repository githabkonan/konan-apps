#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""pin_gate.py — 日時指定(pin)の動画が、配信側で本当に出る状態でコミットされているかを push 前に見る(2026-12-26)。
経緯: 手元では検査OKでも video_text_audit.json(焼き込み文字の検査台帳)のコミットを忘れると、配信側の
queue_lint が「未検査」として黙って隔離する。1/14〜1/20 の7本がそうなりかけた。
見るのは作業ツリーではなく HEAD。未来の pin がある投稿について 動画の実体 と 台帳の合格記録 が HEAD にあるか。"""
import datetime, json, subprocess, sys

def git(*a):
    return subprocess.run(["git", *a], capture_output=True, text=True, check=True).stdout

def check(posts, audit, sizes, today):
    bad = []
    for p in posts:
        v = p.get("video")
        if not v or p.get("pin", "")[:10] < today:
            continue
        size = sizes.get("videos/" + v)
        if size is None:
            bad.append(f"{p['pin']} {v}: 動画がコミットされていない")
        elif not (audit.get(f"{v}:{size}") or {}).get("ok"):
            bad.append(f"{p['pin']} {v}: 検査台帳に合格記録が無い → git add automation/video_text_audit.json")
    return bad

def main():
    posts = json.loads(git("show", "HEAD:automation/post_queue.json"))["posts"]
    audit = json.loads(git("show", "HEAD:automation/video_text_audit.json"))
    sizes = {}
    for l in git("ls-tree", "-l", "HEAD", "videos/").splitlines():
        meta, path = l.split("\t", 1)
        if meta.split()[1] == "blob":
            sizes[path] = int(meta.split()[3])
    bad = check(posts, audit, sizes, datetime.date.today().isoformat())
    for b in bad:
        print("NG", b)
    n = sum(1 for p in posts if p.get("pin", "")[:10] >= datetime.date.today().isoformat())
    print(f"{'NG' if bad else 'OK'} pin_gate: 日時指定 {n} 本中 不備 {len(bad)} 本")
    return 1 if bad else 0

if __name__ == "__main__":
    sys.exit(main())
