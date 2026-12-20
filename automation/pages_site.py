#!/usr/bin/env python3
"""pages_site.py — GitHub Pages に載せる物だけを _site/ に集める(2026-12-12)。

背景: videos/ が約5GB に育ち、旧式(legacy)の Pages ビルドが 12/11 から連続で失敗した
(Pages の公開サイトは 1GB まで)。新しいページ(denkolife の privacy など)が 404 のまま公開されない。
対策: Pages を GitHub Actions 配信に替え、動画は「これから投稿で使う物」だけ載せる。

載せる物:
  - videos/ 以外の追跡ファイルすべて(アプリのページ・review_demo.mp4 など)
  - videos/ の mp4 以外(covers・サムネ等の画像)
  - videos/ の mp4 のうち、
      ① post_queue.json の投稿で YouTube か Instagram のどちらかに未投稿の物
      ② 直近 KEEP_DAYS 日に追加・更新された物(時事動画・作り置きの取りこぼし防止)
投稿済みの動画は git の履歴に残るので、消えるのは公開 URL だけ(yt_credit_append.py は履歴を読むので影響なし)。

使い方: python3 automation/pages_site.py [--out _site] [--dry]
"""
import json, os, shutil, subprocess, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEEP_DAYS = 10
LIMIT_BYTES = 950 * 1000 * 1000  # Pages の上限 1GB の手前で止める


def git(*a):
    return subprocess.run(["git", "-C", ROOT, *a], capture_output=True, text=True, check=True).stdout


def main():
    out = "_site"
    if "--out" in sys.argv:
        out = sys.argv[sys.argv.index("--out") + 1]
    dry = "--dry" in sys.argv
    out = os.path.join(ROOT, out)

    st = json.load(open(os.path.join(ROOT, "automation/state.json"), encoding="utf-8"))
    yt = set(st.get("yt_posted", []))
    ig = set(st.get("ig_posted", [])) | set(st.get("hist", {}).get("instagram", {}).keys())
    posts = json.load(open(os.path.join(ROOT, "automation/post_queue.json"), encoding="utf-8"))["posts"]

    need = set()
    for p in posts:
        v = p.get("video")
        if v and (v not in yt or v not in ig):
            need.add("videos/" + v)
            for k in ("cover", "yt_thumb"):
                if p.get(k):
                    need.add("videos/" + p[k])

    # 直近 KEEP_DAYS 日に触られた videos/ のファイル
    since = time.strftime("%Y-%m-%d", time.localtime(time.time() - KEEP_DAYS * 86400))
    # CI は浅い clone。境目のコミットは親が無く「全ファイル追加」に見えるので除外する(.git/shallow)
    excl = []
    shallow = os.path.join(ROOT, ".git", "shallow")
    if os.path.exists(shallow):
        excl = ["^" + c.strip() for c in open(shallow) if c.strip()]
    recent = set(x for x in git("log", f"--since={since}", "--name-only", "--pretty=format:", *excl, "--", "videos").split("\n") if x)

    files = [f for f in git("ls-files", "-z").split("\0") if f]
    pick, skipped, skipped_img = [], 0, 0
    for f in files:
        if f.startswith("videos/") and f.lower().endswith(".mp4") and f not in need and f not in recent:
            skipped += 1
            continue
        # 2026-12-20: 投稿済み動画の表紙・サムネ(jpg/png 計150MB)も同じ扱いで外す。未投稿の動画104本(796MB)と
        # 合わせて 1.00GB を超え、Pages の公開が朝から全部止まった(アプリのページ更新も反映されない)。
        # 表紙は投稿の時に各媒体へ渡した後は公開 URL が要らない(html からの参照なし)。
        if f.startswith("videos/") and f.lower().endswith((".jpg", ".jpeg", ".png")) and f not in need and f not in recent:
            skipped_img += 1
            continue
        if f.startswith((".github/", "_site/")):
            continue
        if os.path.isfile(os.path.join(ROOT, f)):
            pick.append(f)

    total = sum(os.path.getsize(os.path.join(ROOT, f)) for f in pick)
    mp4 = sum(1 for f in pick if f.startswith("videos/") and f.lower().endswith(".mp4"))
    missing = sorted(x for x in need if x not in set(pick) and x.lower().endswith(".mp4"))
    print(f"載せる {len(pick)} 件 / {total/1e9:.2f}GB(動画 {mp4} 本)/ 外した投稿済み動画 {skipped} 本・画像 {skipped_img} 枚")
    if missing:
        print(f"⚠️ キューにあるのにリポジトリに無い動画 {len(missing)} 本: {missing[:5]}")
    if total > LIMIT_BYTES:
        print(f"🛑 {total/1e9:.2f}GB は Pages の上限 1GB に近すぎる — KEEP_DAYS を縮めるか投稿済みを整理する")
        sys.exit(2)
    if dry:
        return
    if os.path.exists(out):
        shutil.rmtree(out)
    for f in pick:
        dst = os.path.join(out, f)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(os.path.join(ROOT, f), dst)
    open(os.path.join(out, ".nojekyll"), "w").close()
    print(f"_site を作成: {out}")


if __name__ == "__main__":
    main()
