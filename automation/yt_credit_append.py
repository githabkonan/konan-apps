#!/usr/bin/env python3
"""yt_credit_append.py — 公開済み YouTube 動画の説明欄に、正しい VOICEVOX 話者クレジットを書き足す。

きっかけ(2026-10-07 council_log 20:35):
  VOICEVOX の各キャラ規約は「VOICEVOX:<キャラ名>」表記を要求する。過去動画の多くは「音声: VOICEVOX」のみ。
  **違うキャラ名を書くこと自体が規約違反(帰属の偽り)** なので、話者は動画ごとに証拠から決める。
  推測はしない。証拠が揃わない動画は一覧に出すだけで触らない。

証拠の鎖(全部そろった動画だけ書き換える):
  1. YouTube のアップロード ⇔ 動画ファイル名
       post_queue.json / post_queue_v3_archived_20260826.json / post_queue.json の git 全履歴 の
       yt_title(末尾 " #PR" の有無は無視)と、説明文本体(yt_desc か ig_caption+URL。後付けの
       Threads/note 行は除く)で照合する。
  2. 動画ファイル名 ⇔ 制作スクリプト
       factory/runs/** と marketing/video-pipeline/** の .py のうち、実際に音声を作るもの(producer)に
       ファイル名(拡張子なし)が語境界つきで書かれているもの。f-string で名前を組むスクリプトは
       GENERATED に1本ずつ根拠つきで登録。ラン単位の台帳(p3_produce.md / p4_stock.md / build_manifest.json)
       に名前があれば、そのランの producer も候補に入れる。
  3. 制作スクリプト ⇔ 話者
       スクリプト内の明示指定("sp": N / sp=N)。指定が無いシーンはエンジン既定:
       v3_engine / v4_engine は 2026-10-07 20:36 まで既定 13(青山龍星)
       (v3_engine は git 履歴で 2026-07-22 以降ずっと 13、v4 は v4_engine.py.bak_20261007)。
       自前 tts のスクリプトは def tts の既定値か、zundamon_tts.py への直書き引数。
       候補スクリプトが複数あって話者が食い違えば触らない。1本の動画に話者が2人以上でも触らない。
  4. 音声の裏取り(既定オン): 手元の mp4 の基本周波数の中央値で男声/女声を判定し、
       3 の結論と矛盾したら触らない(13/52=男声 ~130-160Hz、3/8=女声 ~390-420Hz)。
       手元に mp4 が無い・判定不能な動画も触らない(同名のナレ無し版が archive_no_narration/ にあるため)。
  5. 時点の裏取り: 聞いた mp4 か読んだ制作スクリプトの少なくとも一方の更新時刻が公開時刻以前であること。
       両方とも公開後に作り直されていたら、公開版の声を裏取りできないので触らない。
       (2026-10-08 追加) ただし mp4 は git 管理で、投稿工場は GitHub Pages(この repo の videos/)から取る。
       公開時刻以前に commit された全版の声を git から取り出して測り、全部が話者と一致すれば
       「公開版の声を聞いた」とする(evidence: audio_at_publish_git)。SAR 修理等で mtime だけ新しい物を救う。
  ※ 2 の字面照合は「stem.jpg」等 mp4 以外の拡張子が続く参照(カバー画像)を証拠にしない。

書き換えの種類(2026-10-08 追加。--apply 1回で上から順に --limit 本まで処理する):
  1. conflict  … 説明欄の「VOICEVOX:ずんだもん」等が証拠と食い違う動画のクレジットを、証拠の話者に置き換える。
                 「ナレーション: VOICEVOX:ずんだもん」「音声: VOICEVOX:ずんだもん」は表記ごと CREDIT[sp] にする。
                 強い証拠(制作スクリプトで話者が1人に決まる + 手元 mp4 の声の高さがその話者と一致 +
                 mp4 か台本の少なくとも一方が公開時点の物)だけ。弱い・矛盾する物は触らず一覧に出す。
                 キャラ名の誤記はそれ自体が規約違反なので、書き足しより先に直す。
  2. append    … クレジットが無い動画に CREDIT[sp] を書き足す(従来の処理)。
  3. audio_lang … defaultAudioLanguage が動画の言語と違う動画(説明欄は触らない)。
                 YouTube は snippet 更新時に defaultAudioLanguage が未設定だと en-US を自動で入れる
                 (#PR 一括更新 yt_admin.apply_pr_bulk と 10-08 の書き足しで発生)。誤値(en-US 等)を先、未設定を後に直す。
  1・2 の snippet 更新でも defaultAudioLanguage を動画の言語で必ず明示する。
  言語は推測しない(video_lang): defaultLanguage + 題名/説明文の文字(仮名=日本語にしか無い)+
  ナレーションの証拠(VOICEVOX は日本語専用エンジン / audio_lang.json の whisper 実測)が揃った物だけ。
  defaultLanguage と中身が矛盾し音声の証拠も無い物、日本語でない物(英語版 Esthetician 等)は触らず一覧に出す。
  検証: 再取得して、説明文は空白・改行(CRLF)を正規化して比較、defaultAudioLanguage は意図した値と一致、
  title / categoryId / tags / defaultLanguage は1文字でも変わったら FAIL。
  state["failed"] は毎回ライブの説明欄で照合し直し、意図したクレジットがちょうど1つあれば done に移す
  (note: "verified after normalize")。

使い方:
  python3 automation/yt_credit_append.py                 # = --dry-run。種類ごとの件数と差分サンプル5件ずつ
  python3 automation/yt_credit_append.py --apply         # conflict → append → audio_lang の順に --limit 本(既定60)
  python3 automation/yt_credit_append.py --apply --limit 20
  python3 automation/yt_credit_append.py --fix-conflicts             # conflict だけの dry-run(--apply で実行)
  python3 automation/yt_credit_append.py --fix-audio-lang --apply    # audio_lang だけ実行
  python3 automation/yt_credit_append.py --append-credits --apply    # 書き足しだけ実行(従来の --apply 相当)
  python3 automation/yt_credit_append.py --list unmapped # 触らない動画を全件表示
         (credited_conflict / conflict_fix / conflict_hold / todo / skipped / audio_lang / lang_unknown / failed も可)
  python3 automation/yt_credit_append.py --no-audio      # 音声の裏取りを省く(非推奨・--apply 不可)

クォータ: videos.update 50 + videos.list 1(取得) + 1(検証) ≒ 52 unit/本。計画に videos.list 約 N/50 unit。
  自動投稿も同じ 10,000/日 を 1本 1,600 unit × 約3本/日 使うので、既定 --limit 60(約3,100 unit)で止める。
  quotaExceeded / rateLimitExceeded で状態を保存して止まる(待てば直る物なので終了コード 0)。
  --apply で処理する物が何も残っていなければ何も出さずに終わる(日次 cron 用)。
状態: automation/yt_credit_append_state.json(done / conflict_fixed / audio_lang_fixed / failed /
  skipped / unmapped / credited_conflict / lang_unknown と理由)。
"""
import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
import time
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import yt_admin  # noqa: E402

DEPLOY = os.path.dirname(HERE)
VIDEOS_DIR = os.path.join(DEPLOY, "videos")
STATE_PATH = os.path.join(HERE, "yt_credit_append_state.json")
QUEUE_FILES = [os.path.join(HERE, "post_queue.json"),
               os.path.join(HERE, "post_queue_v3_archived_20260826.json")]
QUEUE_GIT_PATH = "automation/post_queue.json"

CT = "/Users/konan/claude-tools"
RUNS = f"{CT}/factory/runs"
VP = f"{CT}/marketing/video-pipeline"
NATIVE = f"{VP}/native"
SCRIPT_ROOTS = [RUNS, VP]
FF = "/Users/konan/.local/bin/ffmpeg"
API = yt_admin.API

SPEAKER_NAME = {13: "青山龍星", 3: "ずんだもん", 8: "春日部つむぎ", 52: "雀松朱司(CV:狐狗狸ラク)"}
CREDIT = {k: f"音声: VOICEVOX:{v}" for k, v in SPEAKER_NAME.items()}
MALE, FEMALE = {13, 52}, {3, 8}
AUDIO_LANG_JSON = os.path.join(HERE, "audio_lang.json")   # queue_lint.py --probe の whisper 実測 {mp4: lang}

# v3_engine / v4_engine の既定話者が 13 → 52 に変わった時刻(v4_engine.py.bak_20261007 の mtime 20:36 JST、
# council_log 2026-10-07 20:35)。これより後に公開された動画は既定話者を断定できないので触らない。
ENGINE_DEFAULT = 13
ENGINE_SWITCH_UTC = dt.datetime(2026, 10, 7, 11, 0, tzinfo=dt.timezone.utc)   # 20:00 JST(保守側)

# f-string でファイル名を組むスクリプト(ファイル名がソースに字面で出てこない)。1本ずつ目で確認して登録。
#   (ファイル名の正規表現, スクリプト, そのスクリプトに必ず含まれるべき文字列(根拠))
GENERATED = [
    (r"eigo_noh_([1-4])", f"{NATIVE}/eigo_noh.py", ['eigo_noh_{ep}.mp4']),
    (r"mil_test_([1-4])", f"{NATIVE}/mil_test.py", ['mil_test_{ep}.mp4']),
    (r"jsdf_hook_(ichijikin|kyufu120|shoninkyu)", f"{VP}/build_v2_variants.py", ['jsdf_hook_{k}.mp4']),
    (r"(kaiso|kusou)_saiyou", f"{VP}/build_saiyou_pack.py", ['{k}_saiyou.mp4']),
]
# ラン単位の台帳(制作物の一覧)。p1/p2 は過去動画の重複チェックで他ランの名前が出るので使わない。
RUN_LEDGERS = ("p3_produce.md", "p4_stock.md", "build_manifest.json")

# 台帳の記述とコード・音声が食い違うと分かっているもの(報告用の注記。判定はコードと音声で行う)
KNOWN_DOC_CONFLICTS = {
    "post_20260803_1600": ("p3_produce.md:164 は「ずんだもん(sp=3)」と書くが、実際の制作スクリプト "
                           "v3_batch_20260803_1600.py は build_v3 → v3_engine.tts(既定 13、git 履歴で 07-22 以降不変、"
                           "シーンの sp は渡さない) で、音声の基本周波数も男声(~130Hz)。コードと音声に従い 13。"),
}


# ───────────────────────── 1. アップロード ⇔ 動画ファイル ─────────────────────────
def norm_title(t):
    t = unicodedata.normalize("NFKC", t or "")
    t = re.sub(r"#\s*PR\b", "", t, flags=re.I)
    return re.sub(r"\s+", " ", t).strip()


DESC_TAIL_MARKERS = ("\n\nThreads: https://www.threads.com/", "\nThreads: https://www.threads.com/",
                     "\nnote: https://note.com/")


def norm_desc(d):
    d = d or ""
    for m in DESC_TAIL_MARKERS:
        i = d.find(m)
        if i >= 0:
            d = d[:i]
    d = unicodedata.normalize("NFKC", d)
    return re.sub(r"\s+", " ", d).strip()


def _queue_posts_from(text):
    try:
        q = json.loads(text)
    except Exception:
        return []
    posts = q.get("posts", []) if isinstance(q, dict) else q
    return [p for p in posts if isinstance(p, dict) and p.get("video")]


def load_queue_index():
    """title/desc → {video}。現行2ファイル + post_queue.json の git 全履歴。"""
    texts = []
    for f in QUEUE_FILES:
        if os.path.isfile(f):
            texts.append(open(f, encoding="utf-8").read())
    try:
        revs = subprocess.run(["git", "-C", DEPLOY, "log", "--format=%H", "--", QUEUE_GIT_PATH],
                              capture_output=True, text=True, check=True).stdout.split()
    except Exception as e:
        print(f"WARN git 履歴を読めない: {e}")
        revs = []
    for r in revs:
        out = subprocess.run(["git", "-C", DEPLOY, "show", f"{r}:{QUEUE_GIT_PATH}"],
                             capture_output=True, text=True)
        if out.returncode == 0:
            texts.append(out.stdout)
    by_title, by_desc, titles_long = {}, {}, {}
    for t in texts:
        for p in _queue_posts_from(t):
            v = p["video"]
            if p.get("yt_title"):
                nt = norm_title(p["yt_title"])
                by_title.setdefault(nt, set()).add(v)
                titles_long.setdefault(nt, set()).add(v)
            descs = []
            if p.get("yt_desc"):
                descs.append(p["yt_desc"])
            if p.get("ig_caption"):
                descs.append(p["ig_caption"] + "\n" + p.get("appstore_url", ""))
                descs.append(p["ig_caption"])
            for d in descs:
                nd = norm_desc(d)
                if len(nd) >= 20:
                    by_desc.setdefault(nd, set()).add(v)
    return by_title, by_desc, titles_long, len(revs)


def map_upload(up, qi, yt_posted):
    """→ (videos:set, how:str)。"""
    by_title, by_desc, titles_long, _ = qi
    nt, nd = norm_title(up["title"]), norm_desc(up["desc"])
    ct = set(by_title.get(nt, ()))
    how_t = "title"
    if not ct and len(nt) >= 40:
        # 100字丸め(cloud_post: title[:96]+" #PR")。YouTube 側が前方一致する長いタイトルだけ拾う
        for k, vs in titles_long.items():
            if len(k) > len(nt) and k.startswith(nt):
                ct |= vs
        how_t = "title-prefix"
    cd = set(by_desc.get(nd, ()))
    if ct and cd:
        inter = ct & cd
        if inter:
            vids, how = inter, f"{how_t}+desc"
        else:
            vids, how = ct | cd, f"{how_t}/desc-disagree"
    elif ct:
        vids, how = ct, how_t
    elif cd:
        vids, how = cd, "desc"
    else:
        return set(), "no-queue-match"
    posted = {v for v in vids if v in yt_posted}
    if posted and posted != vids:
        vids, how = posted, how + "(yt_posted)"
    return vids, how


# ───────────────────────── 2/3. 動画ファイル ⇔ 制作スクリプト ⇔ 話者 ─────────────────────────
def _read(p):
    try:
        return open(p, encoding="utf-8", errors="replace").read()
    except Exception:
        return ""


def classify_producer(text):
    """音声(VOICEVOX)を実際に作るスクリプトか。→ kind or None"""
    if re.search(r"\bbuild_v4\s*\(", text) and re.search(r"from\s+v4_engine\s+import|import\s+v4_engine", text):
        return "v4"
    if re.search(r"\bbuild_v3\s*\(", text) and re.search(r"from\s+v3_engine\s+import|import\s+v3_engine", text):
        return "v3"
    if "build_v2_all.py" in text and "exec(" in text:
        return "exec_v2"
    if re.search(r"^\s*import\s+news_promo2", text, re.M):
        return "news_promo2"
    if "zundamon_tts.py" in text and re.search(r"^\s*def\s+tts\b", text, re.M):
        return "own_tts"
    return None


def load_scripts():
    """producer スクリプトの一覧 {path: (kind, text)} とラン台帳 {run_root: text}。"""
    prods, ledgers = {}, {}
    for root in SCRIPT_ROOTS:
        for dp, dn, fn in os.walk(root):
            dn[:] = [d for d in dn if d not in ("node_modules", ".git", "imgs", "wd", "qa", "_cover_originals")]
            for f in fn:
                p = os.path.join(dp, f)
                if f.endswith(".py") and f not in ("v3_engine.py", "v4_engine.py"):
                    t = _read(p)
                    k = classify_producer(t)
                    if k:
                        prods[p] = (k, t)
                elif f in RUN_LEDGERS and dp.startswith(RUNS):
                    rel = os.path.relpath(dp, RUNS).split(os.sep)
                    run_root = os.path.join(RUNS, *rel[:2]) if rel[0] == "_archive" else os.path.join(RUNS, rel[0])
                    ledgers[run_root] = ledgers.get(run_root, "") + "\n" + _read(p)
    return prods, ledgers


def _wb(stem):
    # 語境界つき。ただし「stem.jpg」「stem.png」のように mp4 以外の拡張子が続く参照(カバー画像・背景素材)は
    # 制作の証拠にならないので除外する(2026-10-08: rikuso_saiyou.jpg を参照するだけの v3_batch_0712.py が
    # 07-10 公開の rikuso_saiyou.mp4 の制作者に化けていた)。
    return re.compile(r"(?<![A-Za-z0-9_])" + re.escape(stem) +
                      r"(?![A-Za-z0-9_])(?!\.(?!mp4\b)[A-Za-z0-9]{2,5}\b)")


def _own_tts_default(text):
    m = re.search(r"^\s*def\s+tts\s*\(([^)]*)\)\s*:(.*)$", text, re.M)
    if m:
        dm = re.search(r"\bsp\s*=\s*(\d+)", m.group(1))
        if dm:
            return int(dm.group(1))
    # def tts(text, out): subprocess.run(["python3", Z, text, out, "13", "1.22"])
    m2 = re.search(r"\[\s*[\"']python3[\"']\s*,\s*Z\s*,\s*text\s*,\s*out\s*,\s*[\"'](\d+)[\"']", text)
    if m2:
        return int(m2.group(1))
    return None


def _strip_comments(text):
    return "\n".join(l.split("#", 1)[0] if not l.lstrip().startswith(("\"", "'")) else l
                     for l in text.splitlines())


def script_speakers(path, kind, text, published_utc):
    """→ (set(speakers) | None, note)。None = 断定できない。"""
    code = _strip_comments(text)
    code_wo_def = "\n".join(l for l in code.splitlines() if not re.match(r"\s*def\s", l))
    explicit = {int(x) for x in re.findall(r"[\"']sp[\"']\s*:\s*(\d+)", code_wo_def)}
    explicit |= {int(x) for x in re.findall(r"(?<![\w.])sp\s*=\s*(\d+)", code_wo_def)}
    var_ref = (re.search(r"[\"']sp[\"']\s*:\s*[A-Za-z_]", code_wo_def)
               or re.search(r"(?<![\w.])sp\s*=\s*(?!\d)[A-Za-z_]\w*\s*[,)]", code_wo_def))
    if var_ref:
        return None, f"話者が変数で渡されている({var_ref.group(0).strip()})"

    if kind in ("v3", "v4"):
        if published_utc is None or published_utc >= ENGINE_SWITCH_UTC:
            default = None
        else:
            default = ENGINE_DEFAULT
    elif kind == "own_tts":
        default = _own_tts_default(text)
    elif kind == "exec_v2":
        default = _own_tts_default(_read(f"{VP}/build_v2_all.py"))
    elif kind == "news_promo2":
        default = _own_tts_default(_read(f"{NATIVE}/news_promo2.py"))
    else:
        default = None

    if not explicit:
        if default is None:
            return None, f"{kind}: 既定話者を断定できない(公開日時がエンジン切替後 or 既定値が読めない)"
        return {default}, f"{kind}: 明示指定なし → 既定 {default}"

    if kind == "v3":
        # v3_engine は tts(speak, wv) で sp を渡さない = シーンの sp は効かない。混乱の元なので断定しない
        return None, "v3 スクリプトに sp 指定がある(v3_engine は無視するはずだが断定しない)"
    if kind == "v4":
        sp_vars = set(re.findall(r"^\s*([A-Za-z_]\w*)\s*=\s*\{[^}\n]*[\"']sp[\"']\s*:", code, re.M))
        starts = [m.start() for m in re.finditer(r"\{\s*[\"']bg[\"']\s*:", code)]
        blocks = [code[s:(starts[i + 1] if i + 1 < len(starts) else len(code))] for i, s in enumerate(starts)]
        covered = sum(1 for b in blocks
                      if re.search(r"[\"']sp[\"']\s*:", b) or any(re.search(r"\*\*" + v + r"\b", b) for v in sp_vars))
        if blocks and covered == len(blocks):
            return explicit, f"v4: 全 {len(blocks)} シーンに明示指定 sp={sorted(explicit)}"
        if default is None:
            return None, f"v4: 一部シーンだけ sp={sorted(explicit)}、残りの既定を断定できない"
        return explicit | {default}, f"v4: {covered}/{len(blocks)} シーンに sp={sorted(explicit)}、残りは既定 {default}"
    if default is None:
        return None, f"{kind}: 明示 sp={sorted(explicit)} と既定の関係を断定できない"
    return explicit | {default}, f"{kind}: 明示 sp={sorted(explicit)} + 既定 {default}"


class Resolver:
    def __init__(self):
        self.prods, self.ledgers = load_scripts()
        self.run_prods = {}
        for p in self.prods:
            if p.startswith(RUNS + "/"):
                rel = os.path.relpath(p, RUNS).split(os.sep)
                rr = os.path.join(RUNS, *rel[:2]) if rel[0] == "_archive" else os.path.join(RUNS, rel[0])
                self.run_prods.setdefault(rr, []).append(p)

    def candidates(self, video):
        stem = video[:-4] if video.endswith(".mp4") else video
        rx = _wb(stem)
        cands = {}
        for p, (k, t) in self.prods.items():
            if rx.search(t):
                cands[p] = "literal"
        for pat, script, must in GENERATED:
            if re.fullmatch(pat, stem) and script in self.prods:
                t = self.prods[script][1]
                key = re.fullmatch(pat, stem).group(1)
                if all(m in t for m in must) and key in t:
                    cands.setdefault(script, "generated")
        for rr, lt in self.ledgers.items():
            if rx.search(lt):
                for p in self.run_prods.get(rr, []):
                    cands.setdefault(p, f"ledger:{os.path.basename(rr)}")
        return cands

    def resolve(self, video, published_utc):
        """→ dict(speaker=int|None, reason, scripts=[...])"""
        cands = self.candidates(video)
        if not cands:
            return {"speaker": None, "reason": "制作スクリプトが見つからない(ラン削除・手作業制作など)", "scripts": []}
        per = []
        for p, how in sorted(cands.items()):
            k, t = self.prods[p]
            sps, note = script_speakers(p, k, t, published_utc)
            per.append({"script": p.replace(CT + "/", ""), "how": how, "speakers": sorted(sps) if sps else None,
                        "note": note, "mtime": os.stat(p).st_mtime})
        if any(x["speakers"] is None for x in per):
            bad = [x for x in per if x["speakers"] is None]
            return {"speaker": None, "reason": "話者を断定できない候補がある: " + "; ".join(
                f"{x['script']}: {x['note']}" for x in bad), "scripts": per}
        sets = {tuple(x["speakers"]) for x in per}
        if len(sets) > 1:
            return {"speaker": None, "reason": "候補スクリプト間で話者が食い違う: " + "; ".join(
                f"{x['script']}={x['speakers']}" for x in per), "scripts": per}
        sps = list(sets)[0]
        if len(sps) != 1:
            return {"speaker": None, "reason": f"1本に複数話者 {list(sps)}(クレジットは手で決める)", "scripts": per}
        sp = sps[0]
        if sp not in SPEAKER_NAME:
            return {"speaker": None, "reason": f"話者 {sp} のクレジット表記が未登録", "scripts": per}
        return {"speaker": sp, "reason": per[0]["note"], "scripts": per}


# ───────────────────────── 4. 音声の裏取り ─────────────────────────
def voice_pitch(path, seconds=60):
    """先頭 seconds 秒の有声フレームの基本周波数の中央値(Hz)。BGM 入りでもナレが主なので男女は分かれる。"""
    import numpy as np
    raw = subprocess.run([FF, "-v", "error", "-i", path, "-t", str(seconds), "-ac", "1", "-ar", "16000",
                          "-f", "s16le", "-"], capture_output=True, check=True).stdout
    x = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768
    sr, fl, hop = 16000, 640, 320
    lo, hi = sr // 500, sr // 70
    rms_all = float(np.sqrt(np.mean(x ** 2))) + 1e-9
    win = np.hanning(fl)
    f0 = []
    for i in range(0, len(x) - fl, hop):
        f = x[i:i + fl] * win
        if np.sqrt(np.mean(f ** 2)) < rms_all * 0.8:
            continue
        f = f - f.mean()
        ac = np.correlate(f, f, "full")[fl - 1:]
        if ac[0] <= 0:
            continue
        ac = ac / ac[0]
        k = lo + int(np.argmax(ac[lo:hi]))
        if ac[k] > 0.5:
            f0.append(sr / k)
    if len(f0) < 20:
        return None, len(f0)
    return float(np.median(f0)), len(f0)


def audio_class(hz):
    if hz is None:
        return "unclear"
    if hz < 200:
        return "male"
    if hz > 260:
        return "female"
    return "unclear"


def audio_check(video, cache):
    path = os.path.join(VIDEOS_DIR, video)
    if not os.path.isfile(path):
        return {"cls": "nofile"}
    st = os.stat(path)
    key = f"{video}|{st.st_size}|{int(st.st_mtime)}"
    if key not in cache:
        try:
            hz, n = voice_pitch(path)
            cache[key] = {"cls": audio_class(hz), "hz": round(hz, 1) if hz else None, "n": n}
        except Exception as e:
            cache[key] = {"cls": "error", "err": str(e)[:120]}
    return dict(cache[key], mtime=int(st.st_mtime))


def audio_at_publish_git(video, pub_ts, cache):
    """公開時刻 pub_ts 以前に commit された videos/<video> の全版の声を測る。→ [{cls, hz, commit}]。

    版が無ければ []。測定は blob ハッシュでキャッシュ(audio_cache の "git:<blob>")。
    """
    rel = f"videos/{video}"
    try:
        log = subprocess.run(["git", "-C", DEPLOY, "log", "--format=%H %ct", "--", rel],
                             capture_output=True, text=True, check=True).stdout
    except Exception:
        return []
    out = []
    for line in log.splitlines():
        parts = line.split()
        if len(parts) != 2 or int(parts[1]) > pub_ts:
            continue
        h, t = parts[0], int(parts[1])
        r = subprocess.run(["git", "-C", DEPLOY, "rev-parse", "--verify", "-q", f"{h}:{rel}"],
                           capture_output=True, text=True)
        blob = r.stdout.strip() if r.returncode == 0 else ""
        if not re.fullmatch(r"[0-9a-f]{40}", blob):   # その commit で削除された版など
            out.append({"cls": "nofile", "commit": h[:8], "committed": t})
            continue
        key = f"git:{blob}"
        if key not in cache:
            import tempfile
            try:
                with tempfile.NamedTemporaryFile(suffix=".mp4") as tf:
                    subprocess.run(["git", "-C", DEPLOY, "cat-file", "blob", blob], stdout=tf,
                                   stderr=subprocess.DEVNULL, check=True)
                    tf.flush()
                    hz, n = voice_pitch(tf.name)
                cache[key] = {"cls": audio_class(hz), "hz": round(hz, 1) if hz else None, "n": n}
            except Exception as e:
                # 失敗はキャッシュしない(一時的な失敗で永久に「裏取り不能」にしない)。判定は不一致側に倒れる
                out.append({"cls": "error", "err": str(e)[:120], "commit": h[:8], "committed": t})
                continue
        out.append(dict(cache[key], commit=h[:8], committed=t))
    return out


# ───────────────────────── 計画 ─────────────────────────
CREDIT_RX = re.compile(r"VOICEVOX\s*[:：]\s*([^\s/\n|]+)")


def _pub(up):
    try:
        return dt.datetime.fromisoformat(up["at"].replace("Z", "+00:00"))
    except Exception:
        return None


def new_description(desc, sp):
    sep = "" if desc.endswith("\n") or desc == "" else "\n"
    return desc + sep + CREDIT[sp]


# ───────────────────────── 言語(defaultAudioLanguage) ─────────────────────────
# 仮名(ひらがな・カタカナ)は日本語にしか無い。漢字だけでは中国語と区別できないので数えない。
KANA_RX = re.compile(r"[ぁ-ゖァ-ヺ]")


def load_whisper_langs():
    try:
        return json.load(open(AUDIO_LANG_JSON, encoding="utf-8"))
    except Exception:
        return {}


def video_lang(sn, voicevox=False, whisper=()):
    """動画の言語を証拠から決める。→ (lang | None, 根拠)。None = 断定できない(触らない)。

    sn: videos.list の snippet / voicevox: ナレーションが VOICEVOX(日本語専用エンジン)だと分かっている
    whisper: audio_lang.json にある、この動画に対応する mp4 の実測言語。
    """
    if not sn:
        return None, "snippet を取得できていない"
    dl_raw = sn.get("defaultLanguage")
    dl = (dl_raw or "").split("-")[0].lower()
    kana = bool(KANA_RX.search((sn.get("title") or "") + "\n" + (sn.get("description") or "")))
    w = {x for x in whisper if x}
    if kana or dl == "ja":
        if w - {"ja"}:
            return None, f"whisper 実測 {sorted(w)} と日本語の題名/説明文・defaultLanguage={dl_raw} が矛盾"
        if dl == "ja" and kana:
            return "ja", "defaultLanguage=ja + 題名/説明文に仮名" + (" + whisper=ja" if w else "")
        if kana and (voicevox or w == {"ja"}):
            ev = " + ".join(x for x in ("VOICEVOX ナレ(日本語専用)" if voicevox else "",
                                        "whisper=ja" if w == {"ja"} else "") if x)
            return "ja", f"defaultLanguage={dl_raw} だが題名/説明文に仮名 + {ev}"
        return None, (f"defaultLanguage={dl_raw} と題名/説明文の文字(仮名{'あり' if kana else 'なし'})が"
                      "食い違い、ナレーションの証拠も無い")
    # 仮名が無く defaultLanguage も ja でない(英語版アプリ・API テスト動画など)
    if not dl:
        return None, "defaultLanguage 未設定で題名/説明文に仮名なし"
    if w == {dl}:
        return dl_raw, f"defaultLanguage={dl_raw} + whisper={dl}"
    if w:
        return None, f"defaultLanguage={dl_raw} だが whisper 実測は {sorted(w)}(音声と表記が矛盾)"
    return None, f"defaultLanguage={dl_raw} だが音声言語の実測が無い(表記と違う言語のナレを公開した前例 F-423)"


# ───────────────────────── 誤クレジットの置換 ─────────────────────────
CREDIT_LABEL = r"(?:音声|ナレーション|ナレ|読み上げ)"


def _wrong_credit_rx(name):
    """「(ラベル: )VOICEVOX:<name>」。名前の直後は空白・/・|・行末だけ(別名の前方一致を拾わない)。"""
    return re.compile(r"(?P<label>" + CREDIT_LABEL + r"\s*[:：]\s*)?VOICEVOX\s*[:：]\s*" + re.escape(name) +
                      r"(?=$|[\s/|｜])", re.M)


def credit_names(desc):
    return [m.group(1) for m in CREDIT_RX.finditer(desc or "")]


def fix_conflict_desc(desc, wrong, sp):
    """誤ったキャラ名のクレジットを証拠の話者に置き換える。
    → (new_desc, {"from": 置換前の表記, "to": 置換後の表記}) / 触らない時は (None, 理由)。

    冪等: 既に直っていれば (None, "already")。曖昧(複数箇所・他のキャラ名が混在)なら触らない。
    """
    right = SPEAKER_NAME[sp]
    names = credit_names(desc)
    ms = list(_wrong_credit_rx(wrong).finditer(desc or ""))
    if not ms:
        if names == [right]:
            return None, "already"
        return None, f"誤クレジット「VOICEVOX:{wrong}」が見つからない(説明欄のクレジット: {names})"
    if len(ms) > 1:
        return None, f"誤クレジット「VOICEVOX:{wrong}」が {len(ms)} 箇所ある(手で直す)"
    if any(n not in (wrong, right) for n in names) or names.count(wrong) != 1 or right in names:
        return None, f"説明欄に別のクレジットが混在: {names}(手で直す)"
    m = ms[0]
    repl = CREDIT[sp] if m.group("label") else f"VOICEVOX:{right}"
    new = desc[:m.start()] + repl + desc[m.end():]
    if credit_names(new) != [right]:
        return None, f"置換後のクレジットが想定外: {credit_names(new)}"
    if len(new.encode("utf-8")) > 5000:
        return None, "置換すると説明文が 5000 バイトを超える"
    if "<" in repl or ">" in repl:
        return None, "クレジットに YouTube 禁止文字"
    return new, {"from": m.group(0), "to": repl}


def conflict_hold_reason(row, sp, use_audio, fresh):
    """credited_conflict のうち「強い証拠」で直せる物は None、弱い・矛盾する物は理由を返す。"""
    if sp is None:
        return f"制作スクリプトから話者を断定できない: {row.get('reason')}"
    if sp not in SPEAKER_NAME:
        return f"話者 {sp} のクレジット表記が未登録"
    if row.get("credited_as") == SPEAKER_NAME[sp]:
        return "証拠の話者と同じ名前が既に書かれている(食い違いは音声側)"
    if not use_audio:
        return "音声の裏取りなし(--no-audio)"
    a = row.get("audio") or []
    bad = [x.get("cls") for x in a if x.get("cls") not in ("male", "female")]
    if not a or bad:
        return f"声の高さを測れない(手元の mp4: {', '.join(map(str, bad)) or 'なし'})"
    want = "male" if sp in MALE else "female"
    if any(x["cls"] != want for x in a):
        return f"声の高さ {[x.get('hz') for x in a]}Hz が話者 {sp}({want}) と矛盾"
    if not fresh:
        return "公開後に mp4 も制作スクリプトも更新されている(公開版の声を裏取りできない)"
    return None


def build_plan(uploads, use_audio=True, state=None, snips=None):
    state = state or {}
    snips = snips or {}
    cache = state.setdefault("audio_cache", {})
    qi = load_queue_index()
    yt_posted = set(json.load(open(os.path.join(HERE, "state.json"))).get("yt_posted", []))
    whisper = load_whisper_langs()
    res = Resolver()
    plan = {"todo": [], "already": [], "credited_conflict": [], "conflict_fix": [], "conflict_hold": [],
            "unmapped": [], "skipped": [], "audio_lang": [], "lang_unknown": [], "rows": {}}
    vcache = {}
    for up in uploads:
        vid = up["id"]
        pub = _pub(up)
        videos, how = map_upload(up, qi, yt_posted)
        row = {"id": vid, "title": up["title"], "at": up["at"], "videos": sorted(videos), "match": how}
        # 動画ファイルごとに話者を決める(複数候補なら全部一致が条件)
        rs = []
        for v in sorted(videos):
            k = (v, pub >= ENGINE_SWITCH_UTC if pub else None)
            if k not in vcache:
                vcache[k] = res.resolve(v, pub)
            rs.append((v, vcache[k]))
        sp, reason, scripts = None, None, []
        if not videos:
            reason = "キューのどの版にもタイトル/説明文が一致しない"
        elif any(r["speaker"] is None for _, r in rs):
            v, r = next((v, r) for v, r in rs if r["speaker"] is None)
            reason = f"{v}: {r['reason']}"
            scripts = r["scripts"]
        elif len({r["speaker"] for _, r in rs}) > 1:
            reason = "一致した動画ファイルが複数あり話者が食い違う: " + ", ".join(f"{v}={r['speaker']}" for v, r in rs)
        else:
            sp = rs[0][1]["speaker"]
            reason = rs[0][1]["reason"]
            scripts = rs[0][1]["scripts"]
        row.update({"speaker": sp, "reason": reason,
                    "scripts": [s["script"] for s in scripts]})
        notes = [KNOWN_DOC_CONFLICTS[r] for r in KNOWN_DOC_CONFLICTS
                 if any(f"/{r}" in s["script"] or r.replace("post_", "v3_batch_") in s["script"] for s in scripts)]
        if notes:
            row["doc_note"] = notes[0]
        # 音声の裏取り
        if use_audio and sp is not None and videos:
            a = [audio_check(v, cache) for v in sorted(videos)]
            row["audio"] = a
            want = "male" if sp in MALE else "female"
            if any(x["cls"] in ("male", "female") and x["cls"] != want for x in a):
                row["audio_conflict"] = True
        elif use_audio and videos and "VOICEVOX:" in up["desc"]:
            row["audio"] = [audio_check(v, cache) for v in sorted(videos)]

        # (2026-10-08 追加) 聞いた mp4 と読んだスクリプトの少なくとも一方が「公開時点の物」であること。
        # 両方とも公開後に更新されていたら、公開版がどの台本・どの声で作られたかを裏取りできない。
        pts = pub.timestamp() if pub else None
        a = row.get("audio") or []
        all_scripts = [s for _, r in rs for s in r["scripts"]]
        audio_fresh = pts is not None and bool(a) and all(x.get("mtime", 1e18) <= pts for x in a)
        script_fresh = pts is not None and bool(all_scripts) and all(s["mtime"] <= pts for s in all_scripts)
        git_fresh = False
        if use_audio and sp is not None and videos and pts is not None and not (audio_fresh or script_fresh):
            # (2026-10-08 追加) mtime は SAR 修理(F-424)等の一括書き換えで公開後になっている物が多い。
            # 投稿工場は GitHub Pages(= この repo の videos/)から mp4 を取るので、公開時刻以前に
            # commit されていた全版の声を測り、全部が話者と一致すれば「公開版の声を聞いた」とみなす。
            want = "male" if sp in MALE else "female"
            ga = {v: audio_at_publish_git(v, pts, cache) for v in sorted(videos)}
            row["audio_git"] = {v: [{k: x.get(k) for k in ("commit", "cls", "hz")} for x in xs]
                                for v, xs in ga.items()}
            git_fresh = all(xs and all(x["cls"] == want for x in xs) for xs in ga.values())
        fresh = audio_fresh or script_fresh or git_fresh

        # (2026-10-08 追加) 動画の言語。snippet 更新のたびに defaultAudioLanguage を明示するために使う。
        sn = snips.get(vid)
        row["voicevox"] = sp is not None or "VOICEVOX" in (up["desc"] or "")
        row["whisper"] = sorted({whisper[v] for v in videos if whisper.get(v)})
        row["lang"], row["lang_basis"] = video_lang(sn, row["voicevox"], row["whisper"])
        row["cur_audio_lang"] = (sn or {}).get("defaultAudioLanguage")
        row["has_snippet"] = sn is not None
        plan["rows"][vid] = row

        m = CREDIT_RX.search(up["desc"])
        if m or "VOICEVOX:" in up["desc"]:
            row["credited_as"] = m.group(1) if m else "?"
            plan["already"].append(row)
            exp = SPEAKER_NAME.get(sp) if sp is not None and not row.get("audio_conflict") else None
            heard = {x.get("cls") for x in row.get("audio", [])}
            named_female = row["credited_as"] in ("ずんだもん", "春日部つむぎ")
            named_male = row["credited_as"].startswith(("青山龍星", "雀松朱司"))
            if (exp and not exp.startswith(row["credited_as"]) and not row["credited_as"].startswith(exp.split("(")[0])) \
                    or (named_female and "male" in heard) or (named_male and "female" in heard):
                plan["credited_conflict"].append(row)
                # (2026-10-08 追加) 強い証拠の物だけ置換対象。弱い・矛盾する物は触らず一覧へ。
                hold = conflict_hold_reason(row, sp, use_audio, fresh)
                if hold is None:
                    if fresh:
                        row["evidence"] = "+".join(k for k, ok in (("audio_at_publish", audio_fresh),
                                                                  ("script_at_publish", script_fresh),
                                                                  ("audio_at_publish_git", git_fresh)) if ok)
                    new, how = fix_conflict_desc(up["desc"], row["credited_as"], sp)
                    if new is None:
                        hold = how if how != "already" else "既に直っている"
                    elif row["lang"] is None:
                        hold = f"動画の言語を断定できない({row['lang_basis']})。更新すると en-US が入る"
                    else:
                        row["fix_from"], row["fix_to"] = how["from"], how["to"]
                        row["old_desc"], row["new_desc"] = up["desc"], new
                if hold is None:
                    plan["conflict_fix"].append(row)
                else:
                    row["hold_reason"] = hold
                    plan["conflict_hold"].append(row)
            continue
        if sp is None:
            plan["unmapped"].append(row)
            continue
        if row.get("audio_conflict"):
            row["reason"] = f"音声が {sp}({SPEAKER_NAME[sp]}) と矛盾: {row['audio']}"
            plan["unmapped"].append(row)
            continue
        if use_audio:
            # (2026-10-08 追加) 音声が聞けない動画は書かない。videos/archive_no_narration/ に同名の
            # ナレ無し版(jsdf_v2_* / qc3 / otsu6)があり、ナレーションの有無すら断定できないため。
            bad = [x["cls"] for x in a if x["cls"] not in ("male", "female")]
            if not a or bad:
                row["reason"] = (f"音声を裏取りできない(手元の mp4: {', '.join(bad) or 'なし'})。"
                                 "ナレーションの有無も話者も確かめられない")
                plan["unmapped"].append(row)
                continue
            if not fresh:
                row["reason"] = ("公開後に mp4 も制作スクリプトも更新されている"
                                 "(公開版の音声・台本を裏取りできない)")
                plan["unmapped"].append(row)
                continue
            row["evidence"] = "+".join(k for k, ok in (("audio_at_publish", audio_fresh),
                                                      ("script_at_publish", script_fresh),
                                                      ("audio_at_publish_git", git_fresh)) if ok)
        nd = new_description(up["desc"], sp)
        if len(nd.encode("utf-8")) > 5000:
            row["reason"] = "追記すると説明文が 5000 バイトを超える"
            plan["skipped"].append(row)
            continue
        if "<" in CREDIT[sp] or ">" in CREDIT[sp]:
            row["reason"] = "クレジットに YouTube 禁止文字"
            plan["skipped"].append(row)
            continue
        if row["lang"] is None:
            # snippet を更新すると YouTube が defaultAudioLanguage に en-US を入れる。言語不明なら書かない。
            row["reason"] = f"動画の言語を断定できない({row['lang_basis']})。更新すると en-US が入る"
            plan["skipped"].append(row)
            continue
        row["new_tail"] = nd[-160:]
        row["old_tail"] = up["desc"][-120:]
        plan["todo"].append(row)

    # (2026-10-08 追加) 音声言語の修理対象。conflict_fix / todo は同じ更新で言語も明示するので除く。
    pending = {r["id"] for r in plan["todo"]} | {r["id"] for r in plan["conflict_fix"]}
    for vid, row in plan["rows"].items():
        if not row["has_snippet"]:
            continue
        if row["lang"] is None:
            plan["lang_unknown"].append(row)
        elif row["cur_audio_lang"] != row["lang"] and vid not in pending:
            plan["audio_lang"].append(row)
    # 誤値(en-US 等)を先、未設定を後。同じ組の中はアップロード一覧の順(新しい順)
    plan["audio_lang"].sort(key=lambda r: r["cur_audio_lang"] is None)
    return plan, qi[3]


# ───────────────────────── 状態 ─────────────────────────
def load_state():
    try:
        return json.load(open(STATE_PATH, encoding="utf-8"))
    except Exception:
        return {"done": {}, "skipped": {}, "unmapped": {}, "credited_conflict": {}, "audio_cache": {}}


def save_state(st):
    tmp = STATE_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False, indent=1)
    os.replace(tmp, STATE_PATH)


def record_plan(st, plan):
    st["unmapped"] = {r["id"]: {"title": r["title"], "at": r["at"], "videos": r["videos"], "match": r["match"],
                                "reason": r["reason"], "audio": r.get("audio")} for r in plan["unmapped"]}
    st["skipped"] = {r["id"]: {"title": r["title"], "reason": r["reason"]} for r in plan["skipped"]}
    for r in plan["already"]:
        if r["id"] not in st.get("done", {}) and r["id"] not in st.get("conflict_fixed", {}):
            st["skipped"][r["id"]] = {"title": r["title"], "reason": f"既に VOICEVOX:{r.get('credited_as')} あり"}
    st["credited_conflict"] = {r["id"]: {"title": r["title"], "at": r["at"], "videos": r["videos"],
                                         "credited_as": r.get("credited_as"),
                                         "evidence_speaker": r.get("speaker"),
                                         "evidence": r.get("reason"), "scripts": r.get("scripts"),
                                         "audio": r.get("audio"),
                                         "fix": r.get("hold_reason") is None,
                                         "hold_reason": r.get("hold_reason"),
                                         "fix_from": r.get("fix_from"), "fix_to": r.get("fix_to"),
                                         "lang": r.get("lang")} for r in plan["credited_conflict"]}
    st["plan"] = {r["id"]: {"speaker": r["speaker"], "videos": r["videos"], "scripts": r["scripts"],
                            "reason": r["reason"], "evidence": r.get("evidence"),
                            "doc_note": r.get("doc_note"), "lang": r.get("lang")} for r in plan["todo"]}
    st["audio_lang_plan"] = {r["id"]: {"from": r["cur_audio_lang"], "to": r["lang"], "basis": r["lang_basis"]}
                             for r in plan["audio_lang"]}
    st["lang_unknown"] = {r["id"]: {"title": r["title"], "at": r["at"], "videos": r["videos"],
                                    "cur_audio_lang": r["cur_audio_lang"], "reason": r["lang_basis"]}
                          for r in plan["lang_unknown"]}
    st["last_plan_at"] = dt.datetime.now().isoformat(timespec="seconds")


def _ws(s):
    """空白・改行の正規化(CRLF/CR → LF、空白の連なり → 1 つ、前後を除く)。比較専用。"""
    return re.sub(r"\s+", " ", (s or "").replace("\r\n", "\n").replace("\r", "\n")).strip()


def _sha(s):
    import hashlib
    return hashlib.sha256(_ws(s).encode("utf-8")).hexdigest()[:16]


def _credit_exactly(desc, sp):
    """説明欄のクレジットが意図した話者ちょうど1つだけ(他のキャラ名なし)。"""
    name = SPEAKER_NAME[sp]
    return credit_names(desc) == [name] and (desc or "").count(f"VOICEVOX:{name}") == 1


# 10-08 未明の旧記録(kind・before なし)で、完了に移してよい失敗理由はこの2つだけ
LEGACY_BENIGN = ("再取得した説明文が一致しない", "説明文以外が変わった: ['defaultAudioLanguage']")


def reconcile_failed(st, snips, rows):
    """state["failed"] をライブの snippet で照合し直す。意図した変更が入っていれば完了側へ移す。

    10-08 未明の FAIL 25 本は、説明文の軽い正規化と defaultAudioLanguage の自動補完(en-US)で
    検証が落ちただけで、クレジットは1つだけ入っていた(再取得で確認済み)。→ (moved, kept)
    """
    moved, kept = [], []
    now = dt.datetime.now().isoformat(timespec="seconds")
    for vid, f in list(st.get("failed", {}).items()):
        sn = snips.get(vid)
        if sn is None:
            kept.append((vid, f, "snippet 未取得(削除済み or オフライン実行)"))
            continue
        kind = f.get("kind", "append")
        row = rows.get(vid) or {}
        desc = sn.get("description") or ""
        # 説明文・音声言語以外(title 等)が変わって落ちた物は、クレジットが正しくても完了にしない
        if isinstance(f.get("before"), dict):
            drift = [k for k in OTHER_KEEP if sn.get(k) != f["before"].get(k)]
            if drift:
                kept.append((vid, f, f"失敗前から変わった項目 {drift}(人の目で確認)"))
                continue
        elif f.get("reason") not in LEGACY_BENIGN:
            kept.append((vid, f, "旧記録で失敗理由が説明文/音声言語以外を含む(人の目で確認)"))
            continue
        if kind in ("append", "conflict"):
            sp = f.get("speaker") if f.get("speaker") is not None else row.get("speaker")
            basis = "証拠の話者"
            if sp is None and kind == "append" and "kind" not in f:
                # kind の無い旧記録 = 10-08 01:43〜01:45 の書き足し。その回の done 55 本は全部 13(青山龍星)
                sp, basis = 13, "旧記録(10-08 未明の書き足しは全て 13)"
            if sp in SPEAKER_NAME and _credit_exactly(desc, sp):
                rec = {"at": now, "speaker": sp, "credit": CREDIT[sp], "videos": row.get("videos"),
                       "scripts": row.get("scripts"), "note": "verified after normalize",
                       "failed_reason": f.get("reason"), "failed_at": f.get("at"), "speaker_basis": basis}
                (st.setdefault("done", {}) if kind == "append" else st.setdefault("conflict_fixed", {}))[vid] = rec
                del st["failed"][vid]
                moved.append((vid, kind, CREDIT[sp]))
            else:
                kept.append((vid, f, f"説明欄のクレジット {credit_names(desc)}(意図 {SPEAKER_NAME.get(sp)})"))
        elif kind == "audio_lang":
            ok_lang = sn.get("defaultAudioLanguage") == f.get("to")
            ok_desc = f.get("desc_sha") is not None and _sha(desc) == f.get("desc_sha")
            if ok_lang and ok_desc:
                st.setdefault("audio_lang_fixed", {})[vid] = {"at": now, "from": f.get("from"), "to": f.get("to"),
                                                              "note": "verified after normalize",
                                                              "failed_reason": f.get("reason")}
                del st["failed"][vid]
                moved.append((vid, kind, f"defaultAudioLanguage={f.get('to')}"))
            else:
                kept.append((vid, f, f"defaultAudioLanguage={sn.get('defaultAudioLanguage')!r} "
                                     f"説明文{'一致' if ok_desc else '不一致'}"))
        else:
            kept.append((vid, f, f"未知の kind {kind}"))
    return moved, kept


# ───────────────────────── 実行 ─────────────────────────
def _put_snippet(tok, vid, snippet):
    body = json.dumps({"id": vid, "snippet": snippet}).encode()
    req = yt_admin.urllib.request.Request(f"{API}/videos?part=snippet", data=body, method="PUT",
                                          headers={"Authorization": f"Bearer {tok}",
                                                   "Content-Type": "application/json; charset=UTF-8"})
    return json.load(yt_admin.urllib.request.urlopen(req, timeout=60))


def fetch_snippets(tok, ids):
    """videos.list を 50 本ずつ(1 unit/回)。→ {id: snippet}"""
    out = {}
    for i in range(0, len(ids), 50):
        d = yt_admin._get(f"{API}/videos", tok, part="snippet", id=",".join(ids[i:i + 50]), maxResults=50)
        for it in d.get("items", []):
            out[it["id"]] = it["snippet"]
    return out


# 説明文と defaultAudioLanguage 以外は1文字でも変わったら FAIL
OTHER_KEEP = ("title", "categoryId", "tags", "defaultLanguage")


def _lang_now(sn, row):
    """取得した最新 snippet で言語を決め直す。計画時と食い違えば触らない。"""
    lang, basis = video_lang(sn, row.get("voicevox"), row.get("whisper") or ())
    if lang is None:
        return None, f"取得時点で言語を断定できない({basis})"
    if lang != row.get("lang"):
        return None, f"取得時点の言語 {lang} が計画時 {row.get('lang')} と違う"
    return lang, None


def put_and_verify(tok, vid, sn, before, lang):
    """sn(説明文を書き換え済み)に defaultAudioLanguage=lang を明示して更新し、再取得で検証する。

    許す変更: 説明文(空白・改行の正規化後に送った物と一致)と defaultAudioLanguage(= lang)。
    それ以外(OTHER_KEEP)が変わっていたら FAIL。→ (problems: list, after: dict)
    """
    sn["defaultAudioLanguage"] = lang
    _put_snippet(tok, vid, sn)
    # (2026-10-12 F-571) 書き込み直後の videos.list は古い snippet を返すことがある(反映遅延)。
    # 10-12 の FAIL 8 本は数時間後の再取得で全部 意図どおり(言語 ja・クレジット1つ)だった。
    # → 一致するまで最大4回取り直す(1 unit/回)。最後まで不一致なら本物の FAIL。
    for wait in (0, 3, 6, 10):
        if wait:
            time.sleep(wait)
        after = yt_admin._video_snippet(tok, vid) or {}
        problems = []
        if _ws(after.get("description")) != _ws(sn.get("description")):
            problems.append("再取得した説明文が一致しない(空白・改行を正規化しても)")
        if after.get("defaultAudioLanguage") != lang:
            problems.append(f"defaultAudioLanguage={after.get('defaultAudioLanguage')!r}(意図 {lang!r})")
        changed = [k for k in OTHER_KEEP if after.get(k) != before.get(k)]
        if changed:
            problems.append(f"説明文・音声言語以外が変わった: {changed}")
        if not problems:
            break
    return problems, after


def apply_append(tok, row):
    vid, sp = row["id"], row["speaker"]
    sn = yt_admin._video_snippet(tok, vid)
    if not sn:
        return "fail", "videos.list で見つからない", {"stage": "fetch"}
    cur = sn.get("description", "")
    if "VOICEVOX:" in cur or CREDIT_RX.search(cur):
        return "skip", "取得時点で既に VOICEVOX: あり", {}
    lang, why = _lang_now(sn, row)
    if lang is None:
        return "skip", why, {}
    before = {k: sn.get(k) for k in OTHER_KEEP}
    frm = sn.get("defaultAudioLanguage")
    sn["description"] = new_description(cur, sp)
    if len(sn["description"].encode("utf-8")) > 5000:
        return "skip", "5000 バイト超", {}
    problems, after = put_and_verify(tok, vid, sn, before, lang)
    if not problems and not _credit_exactly(after.get("description"), sp):
        problems.append(f"再取得したクレジットが想定外: {credit_names(after.get('description'))}")
    if problems:
        return "fail", "; ".join(problems), {"stage": "verify", "speaker": sp, "to": lang, "from": frm,
                                             "before": before}
    return "ok", f"{CREDIT[sp]} / defaultAudioLanguage {frm}→{lang}", {"from": frm, "to": lang}


def apply_conflict(tok, row):
    vid, sp = row["id"], row["speaker"]
    sn = yt_admin._video_snippet(tok, vid)
    if not sn:
        return "fail", "videos.list で見つからない", {"stage": "fetch"}
    new, how = fix_conflict_desc(sn.get("description", ""), row["credited_as"], sp)
    if new is None:
        return "skip", ("取得時点で既に直っている" if how == "already" else how), {}
    lang, why = _lang_now(sn, row)
    if lang is None:
        return "skip", why, {}
    before = {k: sn.get(k) for k in OTHER_KEEP}
    frm = sn.get("defaultAudioLanguage")
    sn["description"] = new
    problems, after = put_and_verify(tok, vid, sn, before, lang)
    if not problems and not _credit_exactly(after.get("description"), sp):
        problems.append(f"再取得したクレジットが想定外: {credit_names(after.get('description'))}")
    if problems:
        return "fail", "; ".join(problems), {"stage": "verify", "speaker": sp, "to": lang, "from": frm,
                                             "before": before}
    return "ok", f"「{how['from']}」→「{how['to']}」 / defaultAudioLanguage {frm}→{lang}", \
        {"from_credit": how["from"], "to_credit": how["to"], "from": frm, "to": lang}


def apply_audio_lang(tok, row):
    vid = row["id"]
    sn = yt_admin._video_snippet(tok, vid)
    if not sn:
        return "fail", "videos.list で見つからない", {"stage": "fetch"}
    lang, why = _lang_now(sn, row)
    if lang is None:
        return "skip", why, {}
    frm = sn.get("defaultAudioLanguage")
    if frm == lang:
        return "skip", f"取得時点で既に defaultAudioLanguage={lang}", {}
    before = {k: sn.get(k) for k in OTHER_KEEP}
    desc_sha = _sha(sn.get("description"))
    problems, _ = put_and_verify(tok, vid, sn, before, lang)   # 説明文は取得したまま送り返す
    if problems:
        return "fail", "; ".join(problems), {"stage": "verify", "to": lang, "from": frm, "desc_sha": desc_sha,
                                             "before": before}
    return "ok", f"defaultAudioLanguage {frm}→{lang}", {"from": frm, "to": lang}


APPLY = {"conflict": apply_conflict, "append": apply_append, "audio_lang": apply_audio_lang}


def _blocked(st, vid):
    """検証で落ちた物(書き込み後の不一致)は人の目が要るので自動で再試行しない。通信エラー等は3回まで。"""
    f = st.get("failed", {}).get(vid)
    if not f:
        return False
    return f.get("stage", "verify") == "verify" or f.get("tries", 1) >= 3


def build_targets(plan, st, cats):
    out = []
    if "conflict" in cats:
        out += [("conflict", r) for r in plan["conflict_fix"] if not _blocked(st, r["id"])]
    if "append" in cats:
        out += [("append", r) for r in plan["todo"] if r["id"] not in st["done"] and not _blocked(st, r["id"])]
    if "audio_lang" in cats:
        out += [("audio_lang", r) for r in plan["audio_lang"] if not _blocked(st, r["id"])]
    return out


def _desc_line_diff(old, new):
    """変わった行だけ(BEFORE/AFTER)。"""
    ol, nl = (old or "").split("\n"), (new or "").split("\n")
    i = 0
    while i < min(len(ol), len(nl)) and ol[i] == nl[i]:
        i += 1
    j = 0
    while j < min(len(ol), len(nl)) - i and ol[-1 - j] == nl[-1 - j]:
        j += 1
    return "⏎".join(ol[i:len(ol) - j]), "⏎".join(nl[i:len(nl) - j])


def _samples(rows, n=5):
    if not rows:
        return []
    step = max(1, len(rows) // n)
    return rows[::step][:n]


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--limit", type=int, default=60)
    ap.add_argument("--no-audio", action="store_true")
    ap.add_argument("--fix-conflicts", action="store_true", help="誤キャラ名の置換だけ(--apply で実行)")
    ap.add_argument("--append-credits", action="store_true", help="クレジット書き足しだけ(--apply で実行)")
    ap.add_argument("--fix-audio-lang", action="store_true", help="defaultAudioLanguage の修理だけ(--apply で実行)")
    ap.add_argument("--list", choices=["unmapped", "credited_conflict", "conflict_fix", "conflict_hold", "todo",
                                       "skipped", "audio_lang", "lang_unknown", "failed"])
    ap.add_argument("--uploads-json", help="all_uploads の結果を保存した JSON(dry-run の検証用。API を呼ばない)")
    ap.add_argument("--snippets-json", help="videos.list の snippet {id: snippet} を保存した JSON(--uploads-json と併用)")
    a = ap.parse_args(argv)
    if a.apply and (a.uploads_json or a.snippets_json):
        print("NG --apply は API の最新値でしか動かさない(--uploads-json / --snippets-json と併用不可)")
        return 2
    if a.apply and a.no_audio:
        print("NG --apply は音声の裏取りなしでは動かさない(--no-audio と併用不可)")
        return 2
    cats = [c for c, on in (("conflict", a.fix_conflicts), ("append", a.append_credits),
                            ("audio_lang", a.fix_audio_lang)) if on] or ["conflict", "append", "audio_lang"]

    st = load_state()
    st.setdefault("done", {})
    st.setdefault("failed", {})
    tok = None
    if a.uploads_json:
        uploads = json.load(open(a.uploads_json, encoding="utf-8"))
        snips = json.load(open(a.snippets_json, encoding="utf-8")) if a.snippets_json else {}
        if not snips:
            print("WARN --snippets-json が無いので言語を判定できない(conflict/append/audio_lang は全部保留になる)")
    else:
        tok = yt_admin.access_token(local=True)
        if a.apply:
            sc = yt_admin.token_scopes(tok)
            if not any(s.endswith(("/auth/youtube", "/auth/youtube.force-ssl")) for s in sc):
                print("NG 権限不足: videos.update には youtube.force-ssl が要る")
                return 2
        uploads = yt_admin.all_uploads(tok)
        snips = fetch_snippets(tok, [u["id"] for u in uploads])

    plan, nrev = build_plan(uploads, use_audio=not a.no_audio, state=st, snips=snips)
    moved, kept = reconcile_failed(st, snips, plan["rows"])
    record_plan(st, plan)
    save_state(st)

    targets = build_targets(plan, st, cats)
    # 日次 cron 用: --apply で書き換える物が残っていなければ何も出さずに終わる
    if a.apply and not a.list and not targets:
        return 0

    from collections import Counter
    if moved:
        print(f"state['failed'] の照合: {len(moved)} 本を完了側へ移動(note: verified after normalize)"
              f" — " + ", ".join(sorted({f'{k}={c}' for k, c in Counter(k for _, k, _ in moved).items()})))
    if kept:
        print(f"state['failed'] に残る(人の目が要る): {len(kept)} 本")
        for vid, f, why in kept[:20]:
            print(f"    {vid} [{f.get('kind', 'append')}] {f.get('reason', '')[:60]} / 現在: {why}")

    todo_by = Counter(r["speaker"] for r in plan["todo"])
    already_by = Counter(r.get("credited_as") for r in plan["already"])
    remaining_todo = [r for r in plan["todo"] if r["id"] not in st["done"]]
    al_from = Counter(r["cur_audio_lang"] for r in plan["audio_lang"])
    n_wrong = sum(n for k, n in al_from.items() if k is not None)
    print(f"アップロード総数: {len(uploads)}  snippet 取得: {len(snips)}  "
          f"(キュー照合: 現行2ファイル + post_queue.json の git {nrev} 版)")
    print(f"[1] conflict 誤キャラ名(証拠と食い違う既存クレジット): {len(plan['credited_conflict'])}  "
          f"→ 置換対象(強い証拠): {len(plan['conflict_fix'])} / 触らない(弱い・矛盾): {len(plan['conflict_hold'])}")
    fx = Counter(f"「{r['fix_from']}」→「{r['fix_to']}」" for r in plan["conflict_fix"])
    for k, n in fx.most_common():
        print(f"    {n:4d}  {k}")
    hr = Counter(r["hold_reason"].split("(")[0].split(":")[0][:50] for r in plan["conflict_hold"])
    for k, n in hr.most_common():
        print(f"    保留 {n:4d}  {k}")
    print(f"[2] append 書き足し対象(証拠そろい): {len(plan['todo'])}(未処理 {len(remaining_todo)})  " +
          "  ".join(f"{sp}={SPEAKER_NAME[sp]}:{n}" for sp, n in sorted(todo_by.items())))
    print(f"    既に VOICEVOX: あり(書き足さない): {len(plan['already'])}  " +
          "  ".join(f"{k}:{n}" for k, n in already_by.most_common()))
    print(f"    対応付け不能(触らない): {len(plan['unmapped'])}")
    rc = Counter(re.sub(r"^[^:]+\.mp4: ", "", r["reason"]).split("(")[0].split(":")[0][:40] for r in plan["unmapped"])
    for k, n in rc.most_common():
        print(f"        {n:4d}  {k}")
    print(f"    スキップ: {len(plan['skipped'])}")
    for k, n in Counter(r["reason"].split("(")[0][:50] for r in plan["skipped"]).most_common():
        print(f"        {n:4d}  {k}")
    notes = {r["doc_note"] for r in plan["todo"] if r.get("doc_note")}
    for n in notes:
        cnt = sum(1 for r in plan["todo"] if r.get("doc_note") == n)
        print(f"    注記({cnt}本): {n}")
    print(f"[3] audio_lang 音声言語の修理(説明文は触らない): {len(plan['audio_lang'])}  "
          f"(誤値 {n_wrong}: " + ", ".join(f"{k}→{Counter(r['lang'] for r in plan['audio_lang'] if r['cur_audio_lang'] == k).most_common(1)[0][0]}:{n}"
                                          for k, n in al_from.most_common() if k is not None) +
          f" / 未設定 {al_from.get(None, 0)})")
    lb = Counter(r["lang_basis"].split(" + ")[0] if r["lang_basis"].startswith("defaultLanguage=ja")
                 else r["lang_basis"][:60] for r in plan["audio_lang"])
    for k, n in lb.most_common():
        print(f"        {n:4d}  根拠: {k}")
    print(f"    言語を断定できない(触らない): {len(plan['lang_unknown'])}")
    al_done = len(st.get("audio_lang_fixed", {}))
    print(f"完了済み: append {len(st['done'])} / conflict {len(st.get('conflict_fixed', {}))} / audio_lang {al_done}"
          f"  failed {len(st['failed'])}")
    tk = Counter(k for k, _ in targets[:a.limit])
    print(f"--apply --limit {a.limit} で今回処理する物({'/'.join(cats)}): " +
          " → ".join(f"{k} {tk.get(k, 0)}" for k in ("conflict", "append", "audio_lang") if k in cats) +
          f"  (約 {min(len(targets), a.limit) * 52} unit。全 {len(targets)} 本 ≒ {len(targets) * 52} unit)")

    if a.list:
        if a.list == "failed":
            print(f"\n=== failed {len(st['failed'])} 本 ===")
            for vid, f in st["failed"].items():
                print(f"  {vid} [{f.get('kind', 'append')}] tries={f.get('tries', 1)} stage={f.get('stage', 'verify')}"
                      f" {f.get('title', '')[:40]}\n      理由: {f.get('reason')}")
            return 0
        rows = plan[a.list]
        print(f"\n=== {a.list} {len(rows)} 本 ===")
        for r in rows:
            extra = f" credited_as={r.get('credited_as')}" if "conflict" in a.list else ""
            au = ",".join(f"{x.get('cls')}:{x.get('hz')}" for x in r.get("audio", []) or [])
            print(f"  {r['id']} {r['at'][:10]} sp={r.get('speaker')}{extra} audio=[{au}] "
                  f"lang={r.get('lang')} dAL={r.get('cur_audio_lang')} {r['title'][:40]}")
            print(f"      videos={r['videos']} match={r['match']}")
            why = r.get("hold_reason") if a.list == "conflict_hold" else (
                r.get("lang_basis") if a.list in ("audio_lang", "lang_unknown") else r.get("reason"))
            print(f"      理由: {why}")
        return 0

    if not a.apply:
        if plan["conflict_hold"]:
            print(f"\n=== [1] 触らない conflict {len(plan['conflict_hold'])} 本(弱い・矛盾する証拠。全件) ===")
            for r in plan["conflict_hold"]:
                au = ",".join(f"{x.get('cls')}:{x.get('hz')}" for x in r.get("audio", []) or [])
                print(f"  {r['id']} {r['at'][:10]} credited_as={r.get('credited_as')} sp={r.get('speaker')} "
                      f"audio=[{au}] {r['videos']}\n      理由: {r['hold_reason']}")
        if plan["lang_unknown"]:
            print(f"\n=== [3] 言語を断定できない {len(plan['lang_unknown'])} 本(触らない。全件) ===")
            for r in plan["lang_unknown"]:
                print(f"  {r['id']} {r['at'][:10]} dAL={r['cur_audio_lang']} {r['title'][:50]}\n"
                      f"      videos={r['videos']} 理由: {r['lang_basis']}")
        if "conflict" in cats:
            print("\n=== [1] conflict 差分サンプル ===")
            for r in _samples(plan["conflict_fix"]):
                au = ",".join(f"{x.get('cls')}:{x.get('hz')}" for x in r.get("audio", []))
                o, n = _desc_line_diff(r["old_desc"], r["new_desc"])
                print(f"--- {r['id']} {r['at'][:10]} {r['videos']} sp={r['speaker']} audio=[{au}] "
                      f"{r.get('evidence')}")
                print(f"    根拠: {', '.join(r['scripts'][:2])} / {r['reason']}")
                print(f"    BEFORE {o}")
                print(f"    AFTER  {n}")
                print(f"    defaultAudioLanguage: {r['cur_audio_lang']} → {r['lang']}  ({r['lang_basis']})")
        if "append" in cats:
            print("\n=== [2] append 差分サンプル(説明文の末尾) ===")
            for r in _samples(remaining_todo):
                au = ",".join(f"{x.get('cls')}:{x.get('hz')}" for x in r.get("audio", []))
                print(f"--- {r['id']} {r['at'][:10]} {r['videos']} sp={r['speaker']} audio=[{au}]")
                print(f"    根拠: {', '.join(r['scripts'][:2])} / {r['reason']} / {r.get('evidence')}")
                print("    BEFORE …" + r["old_tail"].replace("\n", "⏎"))
                print("    AFTER  …" + r["new_tail"].replace("\n", "⏎"))
                print(f"    defaultAudioLanguage: {r['cur_audio_lang']} → {r['lang']}  ({r['lang_basis']})")
        if "audio_lang" in cats:
            print("\n=== [3] audio_lang 差分サンプル(説明文は変えない) ===")
            for r in _samples(plan["audio_lang"]):
                tag = "done" if r["id"] in st["done"] else ("credited" if r.get("credited_as") else "other")
                print(f"--- {r['id']} {r['at'][:10]} [{tag}] {r['title'][:50]}")
                print(f"    defaultAudioLanguage: {r['cur_audio_lang']} → {r['lang']}  ({r['lang_basis']})")
        print("\n(dry-run。書き換えるには --apply [--limit N]。種類を絞るなら --fix-conflicts / --append-credits / "
              "--fix-audio-lang)")
        return 0

    targets = targets[:a.limit]
    print(f"\n=== 書き換え {len(targets)} 本(--limit {a.limit}、約 {len(targets) * 52} unit) ===")
    ok = fail = skip = 0
    for i, (kind, r) in enumerate(targets, 1):
        info = {}
        try:
            status, msg, info = APPLY[kind](tok, r)
        except Exception as e:
            body = getattr(e, "read", lambda: b"")()
            msg = (body[:300].decode("utf-8", "replace") if body else "") or str(e)
            if "quotaExceeded" in msg or "rateLimitExceeded" in msg:
                print(f"  [{i}/{len(targets)}] クォータ超過で止める(待てば直る。続きは次回): {msg[:120]}")
                save_state(st)
                print(f"\n=== 中断: OK {ok} / FAIL {fail} / SKIP {skip} ===")
                return 0
            status, info = "fail", {"stage": "request"}
        now = dt.datetime.now().isoformat(timespec="seconds")
        vid = r["id"]
        if status == "ok":
            ok += 1
            if kind == "append":
                st["done"][vid] = {"at": now, "speaker": r["speaker"], "credit": CREDIT[r["speaker"]],
                                   "videos": r["videos"], "scripts": r["scripts"], "audio_lang": info.get("to")}
                st.get("plan", {}).pop(vid, None)
            elif kind == "conflict":
                st.setdefault("conflict_fixed", {})[vid] = {
                    "at": now, "speaker": r["speaker"], "from_credit": info.get("from_credit"),
                    "to_credit": info.get("to_credit"), "videos": r["videos"], "scripts": r["scripts"],
                    "evidence": r.get("evidence"), "audio": r.get("audio"), "audio_lang": info.get("to")}
            else:
                st.setdefault("audio_lang_fixed", {})[vid] = {"at": now, "from": info.get("from"),
                                                              "to": info.get("to"), "basis": r.get("lang_basis")}
            st["failed"].pop(vid, None)
        elif status == "skip":
            skip += 1
            st.setdefault("skipped", {})[vid] = {"title": r["title"], "reason": f"[{kind}] {msg}", "at": now}
        else:
            fail += 1
            prev = st["failed"].get(vid, {})
            st["failed"][vid] = {"title": r["title"], "kind": kind, "reason": msg, "at": now,
                                 "stage": info.get("stage", "verify"), "tries": prev.get("tries", 0) + 1,
                                 "speaker": r.get("speaker") if kind != "audio_lang" else None,
                                 "from": info.get("from"), "to": info.get("to") or r.get("lang"),
                                 "desc_sha": info.get("desc_sha"), "before": info.get("before")}
        print(f"  [{i}/{len(targets)}] {status.upper()} {kind} {vid} {msg}")
        save_state(st)
    left = build_targets(plan, st, cats)
    left = [t for t in left if t[1]["id"] not in {r["id"] for _, r in targets}]
    print(f"\n=== 完了: OK {ok} / FAIL {fail} / SKIP {skip} / 残り {len(left)} ===")
    return 0 if fail == 0 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
