# -*- coding: utf-8 -*-
"""
雑学ネタ探しツール
  python neta.py              … 画面（ブラウザ）を開く
  python neta.py discover     … 今日のネタを集めて レポート/ に保存
  python neta.py check 猫     … キーワードの需要チェック
追加インストール不要（Python 標準ライブラリだけで動きます）
"""
import datetime as dt
import hashlib
import json
import math
import os
import re
import statistics
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import webbrowser
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

BASE = os.path.dirname(os.path.abspath(__file__))
CACHE_DIR = os.path.join(BASE, "cache")
REPORT_DIR = os.path.join(BASE, "レポート")
CONFIG_PATH = os.path.join(BASE, "設定.json")
NOTE_PATH = os.path.join(BASE, "ネタ帳.json")
UI_PATH = os.path.join(BASE, "ui.html")

UA_BROWSER = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Safari/537.36"
UA_WIKI = "NetaFinder/1.0 (personal trivia research tool; python-urllib)"

STATUSES = ["アイデア", "台本中", "制作中", "投稿予定", "投稿済み", "ボツ"]
RESULT_VERSION = 3

DEFAULT_CONFIG = {
    "youtube_api_key": "",
    "genres": {
        "動物": ["猫", "犬", "ペンギン", "カラス", "イルカ", "サメ", "タコ", "パンダ", "ゴキブリ", "蚊", "鳥"],
        "人体・健康": ["人間", "睡眠", "夢", "あくび", "しゃっくり", "鳥肌", "脳", "目", "血液型", "髪"],
        "食べ物": ["カレー", "ラーメン", "寿司", "コーラ", "チョコ", "卵", "納豆", "おにぎり", "コンビニ", "牛乳"],
        "歴史": ["江戸時代", "戦国時代", "織田信長", "縄文時代", "ピラミッド", "忍者", "侍", "古代ローマ"],
        "宇宙・自然": ["宇宙", "月", "太陽", "地球", "雷", "雪", "虹", "地震", "海", "火山"],
        "暮らし・日本": ["日本", "正月", "クリスマス", "新幹線", "電車", "お金", "信号", "自販機", "トイレ", "学校"],
        "言葉・文化": ["日本語", "ことわざ", "苗字", "漢字", "都市伝説", "心理学", "童話"],
        "怖い・闇": ["深海", "寄生虫", "毒", "刑務所", "死刑", "未解決事件", "心霊", "災害", "樹海", "呪い", "人体実験"],
        "お金・欲": ["年収", "宝くじ", "お金持ち", "給料", "値段", "高級", "税金", "億万長者", "ダイエット", "モテる"],
    },
    "question_seeds": ["なぜ ", "なんで ", "どうして ", "なぜ 今", "なんで 最近"],
    # ジャンルの言葉のうしろにつけて「感情が動く検索」を探す言葉
    "hook_suffixes": ["怖い", "危険", "闇"],
    # 単独で検索候補を集める「強い言葉」（恐怖・欲・損・秘密・意外）
    "hook_seeds": ["本当は怖い ", "閲覧注意 ", "ゾッとする ", "知ってはいけない ", "都市伝説 ", "未解決事件 ",
                   "やってはいけない ", "食べてはいけない ", "知らないと損 ", "日本だけ なぜ", "海外では ありえない",
                   "お金持ち なぜ", "世界一 怖い", "世界一 高い", "放送禁止 ", "人類 滅亡"],
    "exclude_words": [
        "英語", "韓国語", "中国語", "フランス語", "スペイン語", "ドイツ語", "イタリア語", "ロシア語",
        "言い換え", "類語", "歌詞", "カラオケ", "歌ってみた", "踊ってみた", "ピアノ", "ギター", "ベース",
        "ダンス", "answer", "アンサー", "カバー", "cover", "mad", "主題歌", "なんの曲", "何の曲", "曲名",
        "の曲", "mv", "読み方", "敬語", "尊敬語", "謙譲語", "ビジネス", "男性心理", "女性心理", "漢文",
        "ドラマ", "歌い方", "歌手", "ライブ", "bgm", "asmr", "作業用", "睡眠用", "ゆっくり", "ずんだもん",
        "広告なし", "音源", "知恵袋", "なんj", "チャンステーマ", "歌い手", "実況",
    ],
}

# ─────────────────────────── インパクト（感情フック） ───────────────────────────
# 伸びる雑学は「恐怖・欲・損・秘密・意外」など、気持ちが動くものが強い。
# 検索された言葉にこれらが入っていれば、「その感情で見たい人がいる」証拠になる。
EMOTIONS = [
    ("恐怖", "😱", 1.0, ["怖い", "怖すぎ", "恐怖", "恐ろしい", "最恐", "ホラー", "心霊", "幽霊", "呪い", "呪われ", "祟り", "不気味",
                       "閲覧注意", "トラウマ", "怪談", "怪奇", "ゾッと", "戦慄", "狂気", "悲劇", "惨劇", "グロ", "異常"]),
    ("死・危険", "☠️", 1.0, ["死", "致死", "危険", "危ない", "猛毒", "毒", "殺", "絶滅", "滅亡", "災害", "被害", "人食い", "凶暴",
                          "襲", "事件", "事故", "失踪", "行方不明", "遭難", "未解決", "寄生", "感染", "病気", "がん", "癌", "処刑"]),
    ("秘密・闇", "🤫", 0.9, ["闇", "裏側", "裏の", "真実", "秘密", "正体", "タブー", "禁止", "禁断", "封印", "消された", "隠された",
                          "隠蔽", "黒歴史", "陰謀", "都市伝説", "極秘", "機密", "知られざる", "放送禁止", "知ってはいけない", "本当は"]),
    ("損・不安", "⚠️", 0.9, ["知らないと損", "損する", "損して", "やってはいけない", "してはいけない", "食べてはいけない", "ダメ",
                          "ng", "罰金", "違法", "逮捕", "詐欺", "騙", "太る", "老化", "寿命", "副作用", "後悔", "地獄", "末路"]),
    ("欲・得", "💰", 0.9, ["お金", "金持ち", "年収", "給料", "稼", "儲", "億", "値段", "高額", "高級", "得する", "裏技", "無料",
                        "痩せ", "ダイエット", "モテ", "恋愛", "美人", "宝くじ", "給付金", "補助金",
                        "もらえる", "節約", "資産", "相続", "セレブ"]),
    ("驚き・意外", "😲", 0.7, ["日本だけ", "海外では", "外国人", "実は", "意外", "勘違い", "間違い", "嘘", "99", "ほとんどの人",
                           "誰も知らない", "世界一", "日本一", "史上最", "最強", "最悪", "やばい", "ヤバい", "衝撃", "ありえない",
                           "驚", "天才", "奇跡", "巨大", "伝説"]),
]
EMO_ICON = {name: icon for name, icon, _, _ in EMOTIONS}

# 需要チェックで「この感情の切り口で検索されているか」を調べる言葉と、タイトルの型
ANGLE_PROBES = [("恐怖", "怖い", False), ("恐怖", "怖い", True), ("死・危険", "危険", False),
                ("秘密・闇", "闇", False), ("秘密・闇", "本当は", False), ("損・不安", "やってはいけない", False),
                ("欲・得", "高級", False), ("欲・得", "儲かる", False), ("驚き・意外", "実は", False),
                ("驚き・意外", "日本だけ", False)]
ANGLE_TITLES = {
    "恐怖": ["【閲覧注意】{kw}の本当は怖い話", "知ったら眠れない…{kw}の恐ろしい事実"],
    "死・危険": ["実は命に関わる…{kw}の知られざる危険", "{kw}の意外な危険性とは"],
    "秘密・闇": ["{kw}の誰も語らない闇", "{kw}の正体を知ってますか？"],
    "損・不安": ["9割が間違えている{kw}の常識", "知らないと損する{kw}の真実"],
    "欲・得": ["{kw}の値段がヤバすぎる理由", "高級な{kw}はなぜ高い？"],
    "驚き・意外": ["なぜ日本だけ？{kw}の意外な真実", "世界一ヤバい{kw}"],
}


# 雑学の動画になりやすい形（疑問・理由・その後…）と、なりにくい形（画像・グッズ探しなど）
TRIVIA_WORDS = ["なぜ", "何故", "なんで", "どうして", "理由", "原因", "末路", "正体", "真実", "由来", "いつ", "本当は",
                "実は", "事件", "とは", "仕組み", "違い", "その後", "起源", "歴史", "どうなる", "どうなった"]
MEDIA_WORDS = ["画像", "イラスト", "顔", "絵", "壁紙", "映画", "ゲーム", "漫画", "アニメ", "グッズ", "ぬいぐるみ", "曲",
               "動画", "映像", "写真", "攻略", "pixiv", "コスプレ", "スタンプ", "アイコン", "通販", "販売", "おすすめ"]


def trivia_fit(s):
    low = (s or "").lower()
    f = 1.0
    if any(w in low for w in TRIVIA_WORDS):
        f *= 1.4
    if any(w.lower() in low for w in MEDIA_WORDS):
        f *= 0.5
    return f


def emotions_of(s):
    low = (s or "").lower()
    return [(name, w) for name, _, w, words in EMOTIONS if any(x.lower() in low for x in words)]


def impact_of(s):
    """(インパクト点, 感情の名前リスト, ★1〜5)"""
    cats = emotions_of(s)
    if not cats:
        return 0.0, [], 1
    score = max(w for _, w in cats) + 0.25 * (len(cats) - 1)
    stars = 5 if score >= 1.2 else 4 if score >= 0.9 else 3
    return round(score, 2), [n for n, _ in cats], stars

COUNTRY = {
    "JPN": "日本", "USA": "アメリカ", "CHN": "中国", "KOR": "韓国", "PRK": "北朝鮮", "TWN": "台湾",
    "GBR": "イギリス", "UK": "イギリス", "FRA": "フランス", "DEU": "ドイツ", "GER": "ドイツ", "ITA": "イタリア",
    "RUS": "ロシア", "IND": "インド", "AUS": "オーストラリア", "CAN": "カナダ", "BRA": "ブラジル",
    "ESP": "スペイン", "MEX": "メキシコ", "NZL": "ニュージーランド", "THA": "タイ", "VNM": "ベトナム",
    "PHL": "フィリピン", "IDN": "インドネシア", "TUR": "トルコ", "EGY": "エジプト", "UKR": "ウクライナ",
    "POL": "ポーランド", "NLD": "オランダ", "SWE": "スウェーデン", "FIN": "フィンランド", "NOR": "ノルウェー",
}

# ─────────────────────────── 設定・ネタ帳 ───────────────────────────

_file_lock = threading.Lock()


def _read_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default
    except Exception:
        return default


def _write_json(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def load_config():
    cfg = _read_json(CONFIG_PATH, None)
    if not isinstance(cfg, dict):
        cfg = json.loads(json.dumps(DEFAULT_CONFIG))
        _write_json(CONFIG_PATH, cfg)
    for k, v in DEFAULT_CONFIG.items():
        cfg.setdefault(k, json.loads(json.dumps(v)))
    env_key = os.environ.get("YOUTUBE_API_KEY")
    if env_key and not cfg.get("youtube_api_key"):
        cfg["youtube_api_key"] = env_key
    return cfg


def save_config(cfg):
    with _file_lock:
        _write_json(CONFIG_PATH, cfg)


def load_notes():
    notes = _read_json(NOTE_PATH, [])
    return notes if isinstance(notes, list) else []


def save_notes(notes):
    with _file_lock:
        _write_json(NOTE_PATH, notes)


def norm_key(s):
    s = (s or "").lower().replace("　", " ").replace("何故", "なぜ")
    return re.sub(r"[\s・、。！？!?「」『』（）()]", "", s)


# ─────────────────────────── 通信・キャッシュ ───────────────────────────

class FetchError(Exception):
    pass


def _cache_path(key):
    return os.path.join(CACHE_DIR, hashlib.sha1(key.encode("utf-8")).hexdigest() + ".json")


def cache_get(key, ttl):
    if not ttl:
        return None
    p = _cache_path(key)
    try:
        if time.time() - os.path.getmtime(p) < ttl:
            with open(p, encoding="utf-8") as f:
                return json.load(f)["v"]
    except Exception:
        pass
    return None


def cache_put(key, value):
    os.makedirs(CACHE_DIR, exist_ok=True)
    try:
        _write_json(_cache_path(key), {"v": value})
    except Exception:
        pass


_wiki_lock = threading.Lock()
_wiki_last = [0.0]


def _throttle_wiki():
    """Wikipedia は問い合わせが多いと断られるので、間をあけて 1 件ずつ聞く"""
    with _wiki_lock:
        wait = _wiki_last[0] + 1.0 - time.time()
        if wait > 0:
            time.sleep(wait)
        _wiki_last[0] = time.time()


def http_get(url, ttl=3600, wiki=False, cache_key=None, timeout=20, max_wait=20):
    key = cache_key or url
    hit = cache_get(key, ttl)
    if hit is not None:
        return hit
    headers = {"User-Agent": UA_WIKI if wiki else UA_BROWSER, "Accept-Language": "ja,en;q=0.5"}
    last = None
    for attempt in range(3):
        if wiki:
            _throttle_wiki()
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                raw = r.read()
                charset = r.headers.get_content_charset() or "utf-8"
            try:
                text = raw.decode(charset)
            except (LookupError, UnicodeDecodeError):
                text = raw.decode("utf-8", "replace")
            if ttl:
                cache_put(key, text)
            return text
        except urllib.error.HTTPError as e:
            last = e
            if e.code == 404:
                raise FetchError("404")
            if e.code == 429:
                try:
                    ra = int(e.headers.get("Retry-After") or 5)
                except ValueError:
                    ra = 5
                if ra > max_wait:
                    raise FetchError("混み合っています。少し時間をおいてもう一度試してください")
                time.sleep(ra + 0.5)
                continue
            if e.code in (500, 502, 503, 504):
                time.sleep(1.5 * (attempt + 1))
                continue
            body = ""
            try:
                body = e.read().decode("utf-8", "replace")[:500]
            except Exception:
                pass
            raise FetchError(f"HTTP {e.code} {body}")
        except Exception as e:  # 通信エラー
            last = e
            time.sleep(1.0 * (attempt + 1))
    raise FetchError(str(last))


# ─────────────────────────── 進み具合（画面用） ───────────────────────────

PROGRESS = {"running": False, "stage": "", "done": 0, "total": 0}
_progress_lock = threading.Lock()


def progress(stage=None, done=None, total=None, add=0, running=None):
    with _progress_lock:
        if stage is not None:
            PROGRESS["stage"] = stage
        if total is not None:
            PROGRESS["total"] = total
        if done is not None:
            PROGRESS["done"] = done
        if add:
            PROGRESS["done"] += add
        if running is not None:
            PROGRESS["running"] = running


# ─────────────────────────── 情報源 ───────────────────────────

def suggest(q, yt=False, ttl=12 * 3600):
    """Google / YouTube の検索候補（みんなが実際に検索している言葉）"""
    u = ("https://suggestqueries.google.com/complete/search?client=firefox&hl=ja&gl=JP&ie=utf-8&oe=utf-8"
         + ("&ds=yt" if yt else "") + "&q=" + urllib.parse.quote(q))
    try:
        data = json.loads(http_get(u, ttl=ttl))
        return [s.replace("　", " ").strip() for s in data[1] if isinstance(s, str)]
    except Exception:
        return []


def is_noise(s, exclude, keep=None):
    low = s.lower()
    for w in exclude:
        if keep and w.lower() in keep.lower():
            continue
        if w.lower() in low:
            return True
    return len(norm_key(s)) < 3


def mine_questions(cfg, force=False):
    """ジャンルの言葉 × 「なぜ」「怖い」「危険」「闇」… で、みんなが検索している言葉を集める"""
    ttl = 0 if force else 12 * 3600
    tasks = []
    suffixes = [s.strip() for s in cfg.get("hook_suffixes", []) if s.strip()]
    for genre, words in cfg.get("genres", {}).items():
        for w in words:
            w = w.strip()
            if not w:
                continue
            tasks.append((genre, w, f"{w} なぜ", True))
            tasks.append((genre, w, f"{w} なぜ", False))
            tasks.append((genre, w, f"なぜ {w}", False))
            for sfx in suffixes:
                tasks.append((genre, w, f"{w} {sfx}", False))
            if suffixes:
                tasks.append((genre, w, f"{w} {suffixes[0]}", True))
    for p in cfg.get("question_seeds", []):
        tasks.append(("今話題の疑問", "", p, False))  # YouTube 側は曲名ばかりになるので Google だけ
    for p in cfg.get("hook_seeds", []):
        tasks.append(("強い言葉から", p.strip(), p, False))
        tasks.append(("強い言葉から", p.strip(), p, True))
    exclude = cfg.get("exclude_words", [])
    progress(stage="みんなが検索している言葉を集めています", done=0, total=len(tasks))
    fails = [0]

    def run(t):
        genre, seed, q, yt = t
        if fails[0] >= 25:  # Google に断られ続けたら、それ以上は聞かない
            progress(add=1)
            return t, []
        res = suggest(q, yt=yt, ttl=ttl)
        if res:
            fails[0] = 0
        else:
            fails[0] += 1
        progress(add=1)
        time.sleep(0.1)
        return t, res

    found = {}
    with ThreadPoolExecutor(max_workers=4) as ex:
        for (genre, seed, q, yt), res in ex.map(run, tasks):
            hot = genre == "今話題の疑問"
            for i, s in enumerate(res):
                if norm_key(s) == norm_key(q) or is_noise(s, exclude, keep=seed):
                    continue
                if hot:
                    rest = re.sub(r"^(なぜ|何故|なんで|どうして)\s*", "", s).strip()
                    # 「どうして サカナクション」のような曲名だけのものは除く
                    if not re.search(r"[ぁ-ん]", rest) and " " not in rest:
                        continue
                if len(norm_key(s.replace(seed, " ") if seed else s)) < 2:
                    continue  # 「都市伝説 関」のように、残りが 1 文字だけのものは除く
                k = norm_key(s)
                pts = (10 - i) * (1.3 if yt else 1.0) * (1.4 if hot else 1.0)
                it = found.get(k)
                if not it:
                    it = found[k] = {"q": s, "genre": genre, "seed": seed, "score": 0.0,
                                     "yt": False, "web": False, "hot": hot, "best_rank": 99}
                it["score"] += pts
                it["yt"] = it["yt"] or yt
                it["web"] = it["web"] or not yt
                it["hot"] = it["hot"] or hot
                it["best_rank"] = min(it["best_rank"], i + 1)
    items = list(found.values())
    for it in items:
        if it["yt"] and it["web"]:
            it["score"] *= 1.25  # YouTube でも Google でも検索されている
        it["score"] = round(it["score"], 1)
        imp, emos, istars = impact_of(it["q"])
        if emos and it["seed"] and it["genre"] not in ("強い言葉から", "今話題の疑問"):
            # 「給料 なし」のように、もとの言葉にしか感情の言葉がないものは少し弱めに見る
            if not emotions_of(it["q"].replace(it["seed"], " ")):
                imp, istars = round(imp * 0.6, 2), max(2, istars - 1)
        it["impact"], it["emotions"], it["impact_stars"] = imp, emos, istars
        # 総合点 = 検索の多さ × 気持ちの動きやすさ × 雑学の動画になりやすい形か
        it["fit"] = trivia_fit(it["q"])
        it["final"] = round(it["score"] * (0.5 + imp) * it["fit"], 1)
        it["pattern"] = norm_key(it["q"].replace(it["seed"], " ") if it["seed"] else it["q"])
    items.sort(key=lambda x: -x["score"])
    for group in ([x for x in items if not x["hot"]], [x for x in items if x["hot"]]):
        n = max(1, len(group))
        for idx, it in enumerate(group):  # 今日集まった中での順位で ★ をつける
            pct = idx / n
            it["stars"] = 5 if pct < 0.08 else 4 if pct < 0.25 else 3 if pct < 0.5 else 2 if pct < 0.8 else 1
    items.sort(key=lambda x: -x["final"])
    return items


def diversify(items, per_pattern=2, per_seed=3):
    """「〇〇 怖い話」のような同じ型・同じ言葉が並びすぎないように間引く"""
    pat, seed, out = {}, {}, []
    for it in items:
        p, s = it.get("pattern", ""), it.get("seed", "")
        if pat.get(p, 0) >= per_pattern or (s and seed.get(s, 0) >= per_seed):
            continue
        pat[p] = pat.get(p, 0) + 1
        seed[s] = seed.get(s, 0) + 1
        out.append(it)
    return out


def _parse_traffic(s):
    s = (s or "").replace(",", "").replace("+", "").strip()
    m = re.match(r"([\d.]+)\s*(万)?", s)
    if not m:
        return 0
    v = float(m.group(1))
    return int(v * 10000) if m.group(2) else int(v)


def google_trends(force=False):
    """Google で今日急上昇している言葉（日本）"""
    progress(stage="Google の急上昇ワードを集めています")
    xml = http_get("https://trends.google.co.jp/trending/rss?geo=JP", ttl=0 if force else 3600)
    ns = {"ht": "https://trends.google.com/trending/rss"}
    root = ET.fromstring(xml)
    out = []
    for item in root.iter("item"):
        title = (item.findtext("title") or "").strip()
        if not title:
            continue
        news = []
        for n in item.findall("ht:news_item", ns):
            news.append({
                "title": (n.findtext("ht:news_item_title", default="", namespaces=ns) or "").strip(),
                "url": (n.findtext("ht:news_item_url", default="", namespaces=ns) or "").strip(),
                "source": (n.findtext("ht:news_item_source", default="", namespaces=ns) or "").strip(),
            })
        traffic_s = item.findtext("ht:approx_traffic", default="", namespaces=ns)
        out.append({"title": title, "traffic": _parse_traffic(traffic_s), "traffic_label": traffic_s,
                    "pub": item.findtext("pubDate") or "", "news": news[:3]})
    out.sort(key=lambda x: -x["traffic"])
    return out


WIKI_SKIP_PREFIX = ("特別:", "Wikipedia:", "ファイル:", "Help:", "Category:", "Portal:", "プロジェクト:",
                    "ノート:", "利用者:", "Template:", "MediaWiki:", "File:", "Special:")


def _views_series(title, start, end, ttl=12 * 3600):
    t = urllib.parse.quote(title.replace(" ", "_"), safe="")
    u = (f"https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/ja.wikipedia/all-access/user/"
         f"{t}/daily/{start:%Y%m%d}/{end:%Y%m%d}")
    data = json.loads(http_get(u, ttl=ttl, wiki=True))
    return [(i["timestamp"][:8], i["views"]) for i in data.get("items", [])]


def _top_day(d, ttl):
    u = f"https://wikimedia.org/api/rest_v1/metrics/pageviews/top/ja.wikipedia/all-access/{d:%Y/%m/%d}"
    data = json.loads(http_get(u, ttl=ttl, wiki=True))
    return {a["article"]: a["views"] for a in data["items"][0]["articles"]}


def wiki_top(force=False, limit=50):
    """Wikipedia（日本語）で今よく読まれている記事＋急上昇度
    （1週・2週・3週前の「よく読まれた記事ランキング」と比べるので、問い合わせは 4 回だけ）"""
    progress(stage="Wikipedia で読まれている記事を調べています")
    today = dt.datetime.now(dt.timezone.utc).date()
    top, day = None, None
    for back in (1, 2, 3):
        d = today - dt.timedelta(days=back)
        try:
            top = _top_day(d, ttl=0 if force else 6 * 3600)
            day = d
            break
        except FetchError:
            continue
    if not top:
        return {"day": None, "items": []}
    prev = []
    for k in (7, 14, 21):
        try:
            p = _top_day(day - dt.timedelta(days=k), ttl=30 * 86400)  # 過去の日は変わらない
            prev.append((p, min(p.values()) if p else 0))
        except Exception:
            pass
    arts = []
    for t, views in sorted(top.items(), key=lambda kv: -kv[1]):
        if t in ("メインページ", "-") or t.startswith(WIKI_SKIP_PREFIX):
            continue
        before, missing = [], 0
        for p, floor in prev:
            if t in p:
                before.append(p[t])
            else:
                before.append(floor)  # ランキング外 → 実際はこれより少ない
                missing += 1
        base = statistics.median(before) if before else 0
        ratio = round(views / base, 1) if base else None
        if ratio is not None and missing == len(prev):
            tag = "急上昇"  # 前の週はランキング外だった
        elif ratio is not None:
            tag = "急上昇" if ratio >= 3 else "定番人気"
        else:
            tag = ""
        arts.append({"title": t.replace("_", " "), "views": views, "rank": len(arts) + 1,
                     "ratio": ratio, "ratio_min": missing > 0, "tag": tag,
                     "url": "https://ja.wikipedia.org/wiki/" + urllib.parse.quote(t)})
        if len(arts) >= limit:
            break
    return {"day": day.isoformat(), "items": arts}


def _wikitext(page, ttl):
    u = ("https://ja.wikipedia.org/w/api.php?action=parse&prop=wikitext&format=json&formatversion=2&redirects=1&page="
         + urllib.parse.quote(page))
    data = json.loads(http_get(u, ttl=ttl, wiki=True))
    return data.get("parse", {}).get("wikitext", "")


def clean_wiki(s):
    s = re.sub(r"<!--.*?-->", "", s, flags=re.S)
    s = re.sub(r"<ref[^>]*/>", "", s)
    s = re.sub(r"<ref[^>]*>.*?</ref>", "", s, flags=re.S)
    s = re.sub(r"\{\{仮リンク\|([^|{}]+)[^{}]*\}\}", r"\1", s)
    s = re.sub(r"\{\{lang\|[^|{}]+\|([^|{}]+)\}\}", r"\1", s, flags=re.I)
    s = re.sub(r"\{\{([A-Z]{2,3})\}\}", lambda m: COUNTRY.get(m.group(1), ""), s)
    for _ in range(5):
        n = re.sub(r"\{\{[^{}]*\}\}", "", s)
        if n == s:
            break
        s = n
    s = re.sub(r"\[\[(?:ファイル|画像|File|Image):[^\]]*\]\]", "", s, flags=re.I)
    s = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]+)\]\]", r"\1", s)
    s = re.sub(r"\[https?://\S+\s+([^\]]+)\]", r"\1", s)
    s = re.sub(r"\[https?://\S+\]", "", s)
    s = s.replace("'''", "").replace("''", "")
    s = re.sub(r"<[^>]+>", "", s)
    s = s.replace("（）", "").replace("()", "")
    return re.sub(r"\s+", " ", s).strip(" 　")


def nannohi(days=7):
    """今日から1週間の記念日（Wikipedia の「〇月〇日」より）"""
    progress(stage="今週は何の日か調べています")
    out = []
    today = dt.date.today()
    dates = [today + dt.timedelta(days=i) for i in range(days)]
    names = [f"{d.month}月{d.day}日" for d in dates]
    u = ("https://ja.wikipedia.org/w/api.php?action=query&prop=revisions&rvprop=content&rvslots=main"
         "&format=json&formatversion=2&titles=" + urllib.parse.quote("|".join(names)))
    texts = {}
    try:
        data = json.loads(http_get(u, ttl=2 * 86400, wiki=True))
        for pg in data.get("query", {}).get("pages", []):
            try:
                texts[pg["title"]] = pg["revisions"][0]["slots"]["main"]["content"]
            except (KeyError, IndexError):
                pass
    except Exception:
        return out
    for i, d in enumerate(dates):
        w = texts.get(names[i], "")
        m = re.search(r"==\s*記念日・年中行事\s*==(.*?)(?:\n==[^=]|\Z)", w, flags=re.S)
        if not m:
            continue
        cur = None
        for line in m.group(1).splitlines():
            line = line.strip()
            if re.match(r"^\*+\s*:", line):
                if cur is not None:
                    desc = clean_wiki(re.sub(r"^\*+\s*:", "", line))
                    cur["desc"] = (cur["desc"] + " " + desc).strip()
            elif line.startswith("*"):
                name = clean_wiki(line.lstrip("*").strip())
                if name:
                    cur = {"date": d.isoformat(), "label": f"{d.month}/{d.day}（{'月火水木金土日'[d.weekday()]}）",
                           "name": name, "desc": "", "days_ahead": i}
                    out.append(cur)
    return out


def wiki_new_articles():
    """Wikipedia の「新しい記事」（意外な豆知識の宝庫）"""
    progress(stage="Wikipedia の新着記事を読んでいます")
    try:
        w = _wikitext("Template:新しい記事", ttl=6 * 3600)
    except Exception:
        return []
    w = re.sub(r"<noinclude>.*?</noinclude>", "", w, flags=re.S)
    out = []
    for line in w.splitlines():
        if not line.startswith("*"):
            continue
        m = re.search(r"'''\[\[([^|\]]+)(?:\|([^\]]+))?\]\]'''", line)
        title = (m.group(2) or m.group(1)) if m else ""
        art = m.group(1) if m else ""
        summary = clean_wiki(line.lstrip("*").strip()).rstrip("…").strip()
        if title:
            out.append({"title": title, "summary": summary,
                        "url": "https://ja.wikipedia.org/wiki/" + urllib.parse.quote(art.replace(" ", "_"))})
    return out


def discover(force=False):
    cfg = load_config()
    progress(running=True, stage="準備中", done=0, total=0)
    errors = []
    result = {"generated": dt.datetime.now().strftime("%Y-%m-%d %H:%M"), "version": RESULT_VERSION}
    try:
        for name, fn in (("trends", lambda: google_trends(force)),
                         ("wiki", lambda: wiki_top(force)),
                         ("days", nannohi),
                         ("new_articles", wiki_new_articles),
                         ("questions", lambda: mine_questions(cfg, force))):
            try:
                result[name] = fn()
            except Exception as e:
                errors.append(f"{name}: {e}")
                result[name] = {"day": None, "items": []} if name == "wiki" else []
    finally:
        progress(running=False, stage="完了")
    result["errors"] = errors
    os.makedirs(CACHE_DIR, exist_ok=True)
    _write_json(os.path.join(CACHE_DIR, "discover_latest.json"), result)
    return result


# ─────────────────────────── 需要チェック ───────────────────────────

def wiki_article_stats(kw):
    u = ("https://ja.wikipedia.org/w/api.php?action=opensearch&limit=3&namespace=0&format=json&redirects=resolve&search="
         + urllib.parse.quote(kw))
    try:
        data = json.loads(http_get(u, ttl=7 * 86400, wiki=True))
        titles = data[1]
    except Exception:
        return None
    if not titles:
        return None
    title = titles[0]
    for t in titles:
        if norm_key(t) == norm_key(kw):
            title = t
            break
    end = dt.datetime.now(dt.timezone.utc).date() - dt.timedelta(days=1)
    start = end - dt.timedelta(days=89)
    try:
        series = _views_series(title, start, end)
    except Exception:
        return {"title": title, "series": [], "avg30": 0, "avg90": 0}
    vals = [v for _, v in series]
    if not vals:
        return {"title": title, "series": [], "avg30": 0, "avg90": 0}
    avg30 = sum(vals[-30:]) / len(vals[-30:])
    avg90 = sum(vals) / len(vals)
    last7 = vals[-7:]
    prev = vals[-37:-7] or vals
    trend = round((sum(last7) / len(last7)) / max(1, sum(prev) / len(prev)), 2)
    return {"title": title, "url": "https://ja.wikipedia.org/wiki/" + urllib.parse.quote(title.replace(" ", "_")),
            "series": series, "avg30": round(avg30), "avg90": round(avg90), "trend": trend, "max": max(vals)}


def _iso_duration(s):
    m = re.match(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", s or "")
    if not m:
        return 0
    d, h, mi, se = (int(x or 0) for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + se


def youtube_stats(kw, key):
    """YouTube Data API で、そのキーワードの上位動画（＝ライバル）を調べる"""
    if not key:
        return None
    api = "https://www.googleapis.com/youtube/v3/"

    def call(path, params):
        params = dict(params, key=key)
        url = api + path + "?" + urllib.parse.urlencode(params)
        ck = "yt:" + path + "?" + urllib.parse.urlencode(sorted((k, v) for k, v in params.items() if k != "key"))
        return json.loads(http_get(url, ttl=24 * 3600, cache_key=ck))

    try:
        s = call("search", {"part": "snippet", "type": "video", "maxResults": 25, "q": kw,
                            "regionCode": "JP", "relevanceLanguage": "ja", "safeSearch": "none"})
        ids = [i["id"]["videoId"] for i in s.get("items", []) if i.get("id", {}).get("videoId")]
        if not ids:
            return {"videos": [], "total": 0}
        v = call("videos", {"part": "snippet,statistics,contentDetails", "id": ",".join(ids)})
        chans = list({i["snippet"]["channelId"] for i in v.get("items", [])})
        c = call("channels", {"part": "statistics", "id": ",".join(chans[:50])})
    except FetchError as e:
        msg = str(e)
        if "quotaExceeded" in msg:
            msg = "今日の YouTube API の利用上限に達しました（日本時間の夕方ごろにリセットされます）"
        elif "API key not valid" in msg or "keyInvalid" in msg or "API_KEY_INVALID" in msg:
            msg = "YouTube API キーが正しくないようです。設定を確認してください"
        elif "accessNotConfigured" in msg or "has not been used" in msg or "SERVICE_DISABLED" in msg:
            msg = "Google Cloud で「YouTube Data API v3」が有効になっていません"
        else:
            msg = "YouTube の情報を取れませんでした: " + re.sub(r"key=[^&\s]+", "key=***", msg)[:200]
        return {"error": msg}
    subs = {}
    for ch in c.get("items", []):
        st = ch.get("statistics", {})
        subs[ch["id"]] = None if st.get("hiddenSubscriberCount") else int(st.get("subscriberCount", 0))
    now = dt.datetime.now(dt.timezone.utc)
    order = {vid: n for n, vid in enumerate(ids)}
    videos = []
    for it in v.get("items", []):
        sn, st = it["snippet"], it.get("statistics", {})
        views = int(st.get("viewCount", 0))
        pub = dt.datetime.fromisoformat(sn["publishedAt"].replace("Z", "+00:00"))
        age = max(1, (now - pub).days)
        sub = subs.get(sn["channelId"])
        thumbs = sn.get("thumbnails", {})
        videos.append({
            "id": it["id"], "title": sn["title"], "channel": sn["channelTitle"],
            "url": "https://www.youtube.com/watch?v=" + it["id"],
            "thumb": (thumbs.get("medium") or thumbs.get("default") or {}).get("url", ""),
            "views": views, "published": pub.date().isoformat(), "age_days": age,
            "per_day": round(views / age), "subs": sub,
            "buzz": round(views / sub, 1) if sub else None,
            "seconds": _iso_duration(it.get("contentDetails", {}).get("duration")),
            "rank": order.get(it["id"], 99),
        })
    videos.sort(key=lambda x: x["rank"])
    return {"videos": videos, "total": s.get("pageInfo", {}).get("totalResults", 0)}


def _stars(v, steps):
    for n, th in zip((5, 4, 3, 2), steps):
        if v >= th:
            return n
    return 1


def check(kw):
    kw = re.sub(r"\s+", " ", (kw or "").replace("　", " ")).strip()
    if not kw:
        return {"error": "キーワードを入れてください"}
    cfg = load_config()
    exclude = cfg.get("exclude_words", [])
    queries = [(kw, True), (kw, False), (f"{kw} なぜ", True), (f"{kw} なぜ", False), (f"なぜ {kw}", False),
               (f"{kw} 由来", False), (f"{kw} 雑学", True), (f"{kw} とは", False), (f"{kw} 理由", False)]
    probes = [(f"{kw} {w}", yt) for _, w, yt in ANGLE_PROBES]
    with ThreadPoolExecutor(max_workers=6) as ex:
        wiki_f = ex.submit(wiki_article_stats, kw)
        yt_f = ex.submit(youtube_stats, kw, cfg.get("youtube_api_key", ""))
        sugg = list(ex.map(lambda t: (t, suggest(t[0], yt=t[1])), queries + probes))
        wiki = wiki_f.result()
        yt = yt_f.result()
    related, seen = [], set()
    yt_sugg_count = 0
    probe_set = set(probes)
    for (q, is_yt), res in sugg:
        for i, s in enumerate(res):
            k = norm_key(s)
            if k == norm_key(kw) or k == norm_key(q) or k in seen or is_noise(s, exclude, keep=kw):
                continue
            seen.add(k)
            imp, emos, istars = impact_of(s.replace(kw, " "))  # キーワード自体の言葉は数えない
            related.append({"q": s, "yt": is_yt, "rank": i + 1, "probe": (q, is_yt) in probe_set,
                            "question": bool(re.search(r"なぜ|何故|なんで|どうして|理由|由来|正体|とは", s)),
                            "emotions": emos, "impact": imp})
            if is_yt:
                yt_sugg_count += 1
    related.sort(key=lambda r: (-r["impact"], not r["question"], r["rank"]))

    # 感情の切り口：その感情の言葉と一緒に検索されている数
    kw_imp, kw_emos, kw_istars = impact_of(kw)
    nprobe = {}
    for name, _, _ in ANGLE_PROBES:
        nprobe[name] = nprobe.get(name, 0) + 1
    angles = []
    for name, icon, weight, _ in EMOTIONS:
        ex_list = [r["q"] for r in related if name in r["emotions"]]
        if ex_list or name in kw_emos:
            evidence = min(10.0, len(ex_list) / nprobe.get(name, 1))  # 1回の検索あたり何件出てきたか
            angles.append({"name": name, "icon": icon, "count": len(ex_list), "examples": ex_list[:8],
                           "score": round(evidence * weight, 2),
                           "titles": [t.format(kw=kw) for t in ANGLE_TITLES.get(name, [])]})
    angles.sort(key=lambda a: -a["score"])
    best = angles[0] if angles else None
    # 一般的な（感情の言葉をつけていない）検索だけで需要を数える
    plain_related = [r for r in related if not r["probe"]]
    # インパクト：ふつうの検索候補にまで感情の言葉が出てくる＝その気持ちで見たい人が多い
    plain_emo = [r for r in plain_related if r["emotions"]]
    top_score = best["score"] if best else 0
    strength = 1 + (top_score >= 1.5) + (top_score >= 4) + (len(plain_emo) >= 1) + (len(plain_emo) >= 3)
    if kw_emos:
        strength = max(strength, kw_istars)
    strength = min(5, strength)

    parts = {}
    parts["検索候補の多さ"] = _stars(len(plain_related), (45, 30, 18, 8))
    if wiki and wiki.get("series"):
        parts["Wikipedia閲覧数"] = _stars(wiki["avg30"], (5000, 1000, 300, 80))
    comp = None
    yt_note = None
    if yt and not yt.get("error") and yt.get("videos"):
        vids = yt["videos"]
        med = statistics.median([x["views"] for x in vids])
        yt["median_views"] = int(med)
        parts["YouTube再生数"] = _stars(med, (500000, 100000, 30000, 5000))
        strong_recent = [x for x in vids if x["age_days"] <= 365 and x["views"] >= 10000]
        yt["strong_recent"] = len(strong_recent)
        comp = _stars(len(strong_recent), (12, 8, 5, 2))
        buzz = [x for x in vids if x["buzz"] and x["buzz"] >= 5 and x["views"] >= 50000]
        yt["buzz_count"] = len(buzz)
        if buzz:
            yt_note = f"登録者が少ないのに伸びている動画が {len(buzz)} 本 → このネタ自体に力があるサイン"
    demand = round(sum(parts.values()) / len(parts)) if parts else 1
    if comp is None:
        verdict = ""
        rec = round((demand + strength) / 2)
    elif demand >= 4 and comp <= 2:
        verdict, rec = "🎯 狙い目！ 見たい人が多いのに、最近の強いライバル動画が少ないです。", 5
    elif demand >= 4 and comp >= 4:
        verdict, rec = "🔥 人気ジャンル。ライバルも多いので、下の「感情の切り口」で差をつけましょう。", 4
    elif demand >= 3 and comp <= 3:
        verdict, rec = "👍 まずまず狙えます。タイトルに検索されている言葉を入れると見つけてもらいやすいです。", 4
    elif demand <= 2 and comp <= 2:
        verdict, rec = "🌱 需要は小さめ。ショート動画や、他のネタとまとめた回に向いています。", 2
    elif demand <= 2:
        verdict, rec = "⚠️ 見たい人のわりにライバルが多めです。別の切り口を探すのがおすすめ。", 1
    else:
        verdict, rec = "🙂 ふつう。切り口しだいで伸びる可能性があります。", 3
    if comp is not None:
        rec = round((rec * 2 + strength) / 3)
    if best and best["count"]:
        verdict = (f"💥 いちばん強い切り口は「{best['icon']}{best['name']}」（一緒に検索されている言葉 {best['count']} 件）。"
                   + verdict)
    elif kw_emos:
        verdict = f"💥 このネタ自体に「{'・'.join(EMO_ICON[e] + e for e in kw_emos)}」の強さがあります。" + verdict
    else:
        verdict = ("😐 恐怖・欲・闇などの気持ちが動く検索が見つかりませんでした。このままだとインパクトは弱め。"
                   "「今日のネタ」の💥から、強いネタと組み合わせるのがおすすめ。") + verdict
    if wiki and wiki.get("trend") and wiki["trend"] >= 2:
        verdict += f" しかも今週は Wikipedia の閲覧数がふだんの {wiki['trend']} 倍で、旬のネタです。"
    return {"keyword": kw, "demand": demand, "competition": comp, "recommend": rec, "parts": parts,
            "impact": strength, "angles": angles,
            "verdict": verdict, "yt_note": yt_note, "related": related[:70], "wiki": wiki, "youtube": yt,
            "has_key": bool(cfg.get("youtube_api_key"))}


# ─────────────────────────── レポート（Markdown） ───────────────────────────

def to_markdown(r):
    notes = {norm_key(n.get("title", "")) for n in load_notes()}
    L = [f"# 今日の雑学ネタ（{r['generated']}）", ""]
    qs = r.get("questions", [])
    L += ["## 💥 インパクトの強いネタ（恐怖・欲・損・秘密・意外 × 検索の多さ）", ""]
    for it in diversify([x for x in qs if x.get("impact") and not x["hot"]])[:50]:
        mark = " ✔ネタ帳" if norm_key(it["q"]) in notes else ""
        emo = "".join(EMO_ICON.get(e, "") + e for e in it["emotions"])
        L.append(f"- インパクト{'★' * it['impact_stars']} 需要{'★' * it['stars']} {it['q']}（{emo}・{it['genre']}）{mark}")
    L += ["", "## 🌡️ いま気になっている疑問", ""]
    for it in [x for x in qs if x["hot"]][:16]:
        L.append(f"- 需要{'★' * it['stars']} {it['q']}")
    L += ["", "## ❓ 定番の「なぜ？」（需要の高い順）", ""]
    for it in sorted([x for x in qs if not x.get("impact") and not x["hot"]], key=lambda x: -x["score"])[:30]:
        mark = " ✔ネタ帳" if norm_key(it["q"]) in notes else ""
        src = "/".join(x for x, f in (("YouTube", it["yt"]), ("Google", it["web"])) if f)
        L.append(f"- {'★' * it['stars']}{'☆' * (5 - it['stars'])} {it['q']}（{it['genre']}・{src}）{mark}")
    L += ["", "## 🔥 Google 急上昇ワード", ""]
    for t in r.get("trends", [])[:20]:
        news = t["news"][0]["title"] if t.get("news") else ""
        L.append(f"- {t['title']}（{t['traffic_label']}）{(' — ' + news) if news else ''}")
    w = r.get("wiki", {})
    L += ["", f"## 📈 Wikipedia で読まれている記事（{w.get('day')}）", ""]
    for a in w.get("items", [])[:25]:
        extra = f"・ふだんの{a['ratio']}倍{'以上' if a.get('ratio_min') else ''}" if a.get("ratio") else ""
        L.append(f"- {a['title']}（{a['views']:,}回・{a['tag']}{extra}）")
    L += ["", "## 📅 今週は何の日", ""]
    for d in r.get("days", []):
        L.append(f"- {d['label']} {d['name']}" + (f" — {d['desc'][:80]}" if d.get("desc") else ""))
    L += ["", "## 🆕 Wikipedia 新着記事", ""]
    for a in r.get("new_articles", []):
        L.append(f"- **{a['title']}** — {a['summary'][:120]}")
    if r.get("errors"):
        L += ["", "## うまく取れなかった情報", ""] + [f"- {e}" for e in r["errors"]]
    return "\n".join(L) + "\n"


def save_report(r):
    os.makedirs(REPORT_DIR, exist_ok=True)
    p = os.path.join(REPORT_DIR, f"ネタ_{dt.date.today():%Y-%m-%d}.md")
    with open(p, "w", encoding="utf-8") as f:
        f.write(to_markdown(r))
    return p


# ─────────────────────────── 画面（ローカルサーバー） ───────────────────────────

_discover_lock = threading.Lock()
_last = {"result": None}


class Handler(BaseHTTPRequestHandler):
    server_version = "NetaFinder/1.0"

    def log_message(self, fmt, *args):
        pass

    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        if not isinstance(body, (bytes, bytearray)):
            body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n <= 0 or n > 2_000_000:
            return {}
        try:
            return json.loads(self.rfile.read(n).decode("utf-8"))
        except Exception:
            return {}

    def _same_origin(self):
        origin = self.headers.get("Origin")
        host = self.headers.get("Host", "")
        return origin is None or origin in (f"http://{host}",)

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        try:
            if u.path in ("/", "/index.html"):
                with open(UI_PATH, "rb") as f:
                    return self._send(200, f.read(), "text/html; charset=utf-8")
            if u.path == "/api/progress":
                return self._send(200, dict(PROGRESS))
            if u.path == "/api/discover":
                force = q.get("refresh", ["0"])[0] == "1"
                if not force and _last["result"] is None:
                    cached = _read_json(os.path.join(CACHE_DIR, "discover_latest.json"), None)
                    if (cached and cached.get("version") == RESULT_VERSION
                            and cached.get("generated", "")[:10] == dt.date.today().isoformat()):
                        _last["result"] = cached
                if force or _last["result"] is None:
                    with _discover_lock:
                        _last["result"] = discover(force=force)
                        save_report(_last["result"])
                return self._send(200, _last["result"])
            if u.path == "/api/check":
                return self._send(200, check(q.get("q", [""])[0]))
            if u.path == "/api/notes":
                return self._send(200, {"notes": load_notes(), "statuses": STATUSES})
            if u.path == "/api/config":
                cfg = load_config()
                key = cfg.get("youtube_api_key", "")
                return self._send(200, {"has_key": bool(key), "key_hint": ("…" + key[-4:]) if key else "",
                                        "genres": cfg["genres"], "exclude_words": cfg["exclude_words"],
                                        "question_seeds": cfg["question_seeds"],
                                        "hook_suffixes": cfg["hook_suffixes"], "hook_seeds": cfg["hook_seeds"]})
            return self._send(404, {"error": "not found"})
        except Exception as e:
            return self._send(500, {"error": str(e)})

    def do_POST(self):
        if not self._same_origin():
            return self._send(403, {"error": "forbidden"})
        u = urllib.parse.urlparse(self.path)
        b = self._body()
        try:
            if u.path == "/api/notes/add":
                notes = load_notes()
                title = (b.get("title") or "").strip()
                if not title:
                    return self._send(400, {"error": "タイトルが空です"})
                if any(norm_key(n["title"]) == norm_key(title) for n in notes):
                    return self._send(200, {"ok": True, "dup": True, "notes": notes})
                notes.insert(0, {
                    "id": uuid.uuid4().hex[:10], "title": title, "memo": b.get("memo", ""),
                    "status": "アイデア", "source": b.get("source", "手入力"), "url": b.get("url", ""),
                    "demand": b.get("demand"), "planned": "", "created": dt.date.today().isoformat(),
                })
                save_notes(notes)
                return self._send(200, {"ok": True, "notes": notes})
            if u.path == "/api/notes/update":
                notes = load_notes()
                for n in notes:
                    if n["id"] == b.get("id"):
                        for k in ("title", "memo", "status", "planned", "demand"):
                            if k in b:
                                n[k] = b[k]
                save_notes(notes)
                return self._send(200, {"ok": True, "notes": notes})
            if u.path == "/api/notes/delete":
                notes = [n for n in load_notes() if n["id"] != b.get("id")]
                save_notes(notes)
                return self._send(200, {"ok": True, "notes": notes})
            if u.path == "/api/config":
                cfg = load_config()
                if b.get("clear_key"):
                    cfg["youtube_api_key"] = ""
                elif (b.get("youtube_api_key") or "").strip():
                    cfg["youtube_api_key"] = b["youtube_api_key"].strip()
                if isinstance(b.get("genres"), dict):
                    cfg["genres"] = {g: [w for w in ws if w] for g, ws in b["genres"].items() if g}
                if isinstance(b.get("exclude_words"), list):
                    cfg["exclude_words"] = [w for w in b["exclude_words"] if w]
                for k in ("question_seeds", "hook_suffixes", "hook_seeds"):
                    if isinstance(b.get(k), list):
                        cfg[k] = [w for w in b[k] if w.strip()]
                save_config(cfg)
                return self._send(200, {"ok": True})
            return self._send(404, {"error": "not found"})
        except Exception as e:
            return self._send(500, {"error": str(e)})


def serve(port=8765, open_browser=True):
    load_config()
    srv = None
    for p in range(port, port + 20):
        try:
            srv = ThreadingHTTPServer(("127.0.0.1", p), Handler)
            port = p
            break
        except OSError:
            continue
    if srv is None:
        print("空いているポートが見つかりませんでした")
        return
    url = f"http://127.0.0.1:{port}/"
    print("=" * 50)
    print(" 雑学ネタ探しツール を起動しました")
    print(f" ブラウザで開く: {url}")
    print(" 終わるときは この黒い画面を閉じてください")
    print("=" * 50)
    if open_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


def build_site(out_dir):
    """携帯で見る用の、サーバーがいらないページを作る（GitHub Actions で毎朝実行）"""
    out = os.path.abspath(out_dir)
    os.makedirs(out, exist_ok=True)
    r = discover(force=True)
    qs = r.get("questions", [])
    imp = [x for x in qs if x.get("impact") and not x["hot"]][:800]
    hot = [x for x in qs if x["hot"]]
    plain = sorted([x for x in qs if not x.get("impact") and not x["hot"]], key=lambda x: -x["score"])[:300]
    keep = {"q", "genre", "seed", "score", "yt", "web", "hot", "stars", "impact", "emotions", "impact_stars",
            "final", "pattern"}
    r["questions"] = [{k: v for k, v in x.items() if k in keep}
                      for x in sorted(imp + hot + plain, key=lambda x: -x["final"])]
    r["meta"] = {
        "emotions": [[n, i, w, words] for n, i, w, words in EMOTIONS],
        "angle_probes": [list(x) for x in ANGLE_PROBES], "angle_titles": ANGLE_TITLES,
        "exclude_words": load_config().get("exclude_words", []), "statuses": STATUSES,
    }
    with open(os.path.join(out, "data.json"), "w", encoding="utf-8") as f:
        json.dump(r, f, ensure_ascii=False, separators=(",", ":"))
    with open(UI_PATH, encoding="utf-8") as f:
        html = f.read()
    assert html.count("<!--STATIC_FLAG-->") == 1
    html = html.replace("<!--STATIC_FLAG-->", "<script>window.STATIC_MODE = true;</script>")
    with open(os.path.join(out, "index.html"), "w", encoding="utf-8") as f:
        f.write(html)
    open(os.path.join(out, ".nojekyll"), "w").close()
    n = len(r["questions"])
    print(f"携帯用ページを作りました: {out}（ネタ {n} 件、エラー {len(r['errors'])} 件）")
    for e in r["errors"]:
        print("  ", e)
    return r


def main(argv):
    cmd = argv[1] if len(argv) > 1 else "serve"
    if cmd == "discover":
        r = discover(force="--refresh" in argv)
        p = save_report(r)
        print(to_markdown(r))
        print(f"保存しました: {p}")
    elif cmd == "check":
        kw = " ".join(a for a in argv[2:] if not a.startswith("--"))
        r = check(kw)
        if "--json" in argv:
            print(json.dumps(r, ensure_ascii=False, indent=1))
            return
        if r.get("error"):
            print(r["error"])
            return
        print(f"■ {r['keyword']}  需要 {'★' * r['demand']}  "
              + (f"競合 {'★' * r['competition']}  " if r["competition"] else "")
              + f"おすすめ度 {'★' * r['recommend']}")
        print(f"インパクト {'★' * r['impact']}")
        print(r["verdict"])
        for a in r.get("angles", []):
            if a["count"]:
                print(f"  {a['icon']}{a['name']}（{a['count']}件）: " + " / ".join(a["examples"][:6]))
        if r.get("yt_note"):
            print(r["yt_note"])
        print("内訳:", "、".join(f"{k} {'★' * v}" for k, v in r["parts"].items()))
        if r["wiki"]:
            w = r["wiki"]
            print(f"Wikipedia「{w['title']}」1日平均 {w.get('avg30', 0):,} 回（最近7日はふだんの {w.get('trend', '-')} 倍）")
        print("関連する検索:", " / ".join(x["q"] for x in r["related"][:25]))
        yt = r.get("youtube")
        if yt and yt.get("error"):
            print("YouTube:", yt["error"])
        elif yt:
            for v in yt["videos"][:10]:
                print(f"  {v['views']:>10,}回  {v['published']}  {v['channel']}｜{v['title']}")
    elif cmd == "build-site":
        build_site(argv[2] if len(argv) > 2 else "docs")
    elif cmd == "serve":
        serve(open_browser="--no-browser" not in argv)
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv)
