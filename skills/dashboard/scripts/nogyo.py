#!/usr/bin/env python3
"""農業AI：農園のデータ（JSON）を扱い、ダッシュボード（1枚のHTML）を作る道具。

標準ライブラリだけで動きます。

使い方
  python3 nogyo.py init <データ.json> --name 農園の名前
  python3 nogyo.py check <データ.json>
  python3 nogyo.py import-money <データ.json> <入出金.csv>
  python3 nogyo.py tax-calendar <データ.json> [--year 2027]
  python3 nogyo.py update <データ.json> [--note 今回の要約] [--out dashboard.html]
  python3 nogyo.py render <データ.json> [--out dashboard.html]
  python3 nogyo.py sheets <データ.json> [--out sheets.json] [--csv-dir フォルダ]
  python3 nogyo.py extract <dashboard.html> [--out データ.json]

日付はすべて YYYY-MM-DD、月は YYYY-MM で持ちます。
"""
import argparse
import csv
import datetime as dt
import html
import json
import os
import re
import sys

SCHEMA_VERSION = 1
DATA_ID = "nogyo-ai-data"

KPI_NAMES = ["収量", "品質", "効率", "安定"]
ISSUE_NAMES = ["作業", "役割", "目標", "基準", "教育", "管理"]
ORDER_STATUSES = ["受付", "出荷待ち", "出荷済", "請求済", "入金済", "取消"]
AI_STATUSES = ["提案", "試し中", "定着", "見送り"]
OWNER_ROLE = "経営者"
# 作期の数え方（どの作物でも、この4つのどれか）
CYCLES = ("年1作", "年に何作", "長く取り続ける", "永年作物")
# 前の版のデータ（type が 米・野菜・果実）から作期の数え方を決める
TYPE_TO_CYCLE = {"米": "年1作", "野菜": "年に何作", "果実": "永年作物"}

# 信号の色（状態にだけ使う）：赤＝危ない、黄＝注意、緑＝問題なし
RED = "#d32f2f"
YELLOW = "#f0b400"
GREEN = "#2e9d4f"
LEVELS = {"red": ("危ない", "▲"), "yellow": ("注意", "！"), "green": ("問題なし", "✓")}
# 図の色（信号とまぎれない青と灰）
LINE = "#4f7cac"       # 残高の線・売上・いまの作
OTHER_IN = "#a9c3df"   # 補助金など
EXPENSE = "#9a9a9a"    # 経費
PREV = "#c7d3df"       # 前の作
KARI = "#9aa4ad"       # 仮
MUTED = "#6b6b6b"
BAD = RED


def empty_data(name=""):
    return {
        "schema_version": SCHEMA_VERSION,
        "farm": {
            "name": name,
            "form": "不明",
            "fiscal_month": 12,
            "invoice": "不明",
            "invoice_number": "",
            "employees": False,
            "people": [],
            "sales_channels": [],
            "main_trouble": "",
            "goal_3y": "",
        },
        "hearing": {"done": [], "skipped": [], "next_question": ""},
        "crops": [],
        "fields": [],
        "targets": [],
        "harvests": [],
        "diary": [],
        "kpi": {k: {"score": None, "why": ""} for k in KPI_NAMES},
        "issues": [],
        "tasks": [],
        "ai_plan": [],
        "first_step": {},
        "money": {"rules": "", "balance": {}, "entries": [], "forecast": []},
        "tax": {"deadlines": [], "points": [], "assets": []},
        "customers": [],
        "orders": [],
        "inventory": [],
        "next_actions": [],
        "next_data": [],
        "dashboard": {"artifact": "", "sheet_id": "", "sheet_url": "", "updated": ""},
        "history": [],
    }


# ---------- 読み書き ----------

def load(path):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    base = empty_data()
    for k, v in base.items():
        data.setdefault(k, v)
    for k, v in base["money"].items():
        data["money"].setdefault(k, v)
    for k, v in base["tax"].items():
        data["tax"].setdefault(k, v)
    for k, v in base["farm"].items():
        data["farm"].setdefault(k, v)
    return data


def save(path, data):
    d = os.path.dirname(os.path.abspath(path))
    os.makedirs(d, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, path)


def parse_date(s):
    if not s:
        return None
    try:
        return dt.date.fromisoformat(str(s)[:10])
    except ValueError:
        return None


def num(v):
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return v
    try:
        s = str(v).replace(",", "").replace("円", "").strip()
        return float(s) if "." in s else int(s)
    except ValueError:
        return None


def fmt(v, digits=0):
    if v is None:
        return "—"
    if isinstance(v, float) and digits == 0 and abs(v - round(v)) > 1e-9:
        digits = 1
    if digits:
        return f"{v:,.{digits}f}"
    return f"{int(round(v)):,}"


# ---------- 作物の特徴 ----------

def crop_cycle(c):
    """作期の数え方。cycle がなければ、前の版の type から決める。"""
    return c.get("cycle") or TYPE_TO_CYCLE.get(c.get("type"))


def same_season_last_year(season):
    """「2026春作」→「2025春作」。年が書かれていなければ None。"""
    m = re.match(r"(\d{4})(.*)", str(season or ""))
    return f"{int(m.group(1)) - 1}{m.group(2)}" if m else None


# ---------- 確かめ ----------

def check(data):
    problems = []
    crop_ids = {c.get("id") for c in data["crops"]}
    for c in data["crops"]:
        cyc = c.get("cycle")
        if cyc and cyc not in CYCLES:
            problems.append(f"作物「{c.get('name')}」の cycle（作期の数え方）は {'・'.join(CYCLES)} のどれかにしてください")
        if not crop_cycle(c):
            problems.append(f"作物「{c.get('name')}」の cycle（作期の数え方：{'・'.join(CYCLES)}）がありません")
        if not c.get("unit"):
            problems.append(f"作物「{c.get('name')}」の unit（収穫量の単位）がありません")
    for h in data["harvests"]:
        if h.get("crop_id") not in crop_ids:
            problems.append(f"収穫の記録 {h.get('date')} の crop_id「{h.get('crop_id')}」が作物にありません")
        if parse_date(h.get("date")) is None:
            problems.append(f"収穫の記録の日付「{h.get('date')}」が読めません")
        if num(h.get("qty")) is None:
            problems.append(f"収穫の記録 {h.get('date')} の数量がありません")
    for e in data["money"]["entries"]:
        if e.get("kind") not in ("入金", "出金"):
            problems.append(f"入出金 {e.get('date')} {e.get('amount')} の区分は 入金 か 出金 にしてください")
        if parse_date(e.get("date")) is None:
            problems.append(f"入出金の日付「{e.get('date')}」が読めません")
        if num(e.get("amount")) is None:
            problems.append(f"入出金 {e.get('date')} の金額が読めません")
    bal_d = parse_date((data["money"].get("balance") or {}).get("date"))
    for f in data["money"].get("forecast") or []:
        if not re.fullmatch(r"\d{4}-\d{2}", str(f.get("month") or "")):
            problems.append(f"見込みの月「{f.get('month')}」は YYYY-MM にしてください")
            continue
        if not f.get("basis"):
            problems.append(f"見込み {f.get('month')} に根拠（basis）がありません。根拠のない見込みは入れません")
        if bal_d and f.get("month") <= bal_d.strftime("%Y-%m"):
            problems.append(f"見込み {f.get('month')} は残高の日（{bal_d}）と同じ月か前の月です。見込みは残高の日より後の月について入れます")
    for o in data["orders"]:
        if o.get("status") not in ORDER_STATUSES:
            problems.append(f"注文 {o.get('id')} の状態は {'・'.join(ORDER_STATUSES)} のどれかにしてください")
    for a in data["ai_plan"]:
        if a.get("status") not in AI_STATUSES:
            problems.append(f"AI省力化「{a.get('name')}」の状態は {'・'.join(AI_STATUSES)} のどれかにしてください")
    for i in data["issues"]:
        if i.get("category") not in ISSUE_NAMES:
            problems.append(f"課題「{i.get('text')}」の category は {'・'.join(ISSUE_NAMES)} のどれかにしてください")
    return problems


# ---------- 集計 ----------

def crop_by_id(data):
    return {c.get("id"): c for c in data["crops"]}


def crop_area_a(data, crop):
    if num(crop.get("area_a")) is not None:
        return num(crop.get("area_a"))
    areas = [num(f.get("area_a")) for f in data["fields"] if f.get("crop_id") == crop.get("id")]
    areas = [a for a in areas if a is not None]
    return sum(areas) if areas else None


def latest_season(data, crop_id):
    best = None
    for h in data["harvests"]:
        if h.get("crop_id") != crop_id:
            continue
        d = parse_date(h.get("date"))
        if d and (best is None or d > best[0]):
            best = (d, h.get("season") or str(d.year))
    return best[1] if best else None


def harvest_summary(data):
    """作物ごとに、作期ごとの収穫量と10aあたりの量。"""
    out = []
    for c in data["crops"]:
        seasons = {}
        for h in data["harvests"]:
            if h.get("crop_id") != c.get("id"):
                continue
            s = h.get("season") or (str(parse_date(h.get("date")).year) if parse_date(h.get("date")) else "不明")
            q = num(h.get("qty")) or 0
            seasons.setdefault(s, 0)
            seasons[s] += q
        area = crop_area_a(data, c)
        for s, q in sorted(seasons.items()):
            per10a = q / area * 10 if area else None
            target = None
            for t in data["targets"]:
                if t.get("crop_id") == c.get("id") and (t.get("season") in (None, "", s)):
                    tq = num(t.get("qty"))
                    if tq is not None:
                        target = tq if t.get("per", "10a") == "10a" else (tq / area * 10 if area else None)
            out.append({"crop": c, "season": s, "qty": q, "area_a": area, "per10a": per10a, "target10a": target})
    return out


def order_amount(o):
    a = num(o.get("amount"))
    if a is not None:
        return a
    total = 0
    found = False
    for it in o.get("items", []):
        q, p = num(it.get("qty")), num(it.get("price"))
        if q is not None and p is not None:
            total += q * p
            found = True
    return total if found else None


def crop_pl(data):
    crops = crop_by_id(data)
    pl = {}
    for e in data["money"]["entries"]:
        a = num(e.get("amount"))
        if a is None or e.get("category") in ("カードの支払い", "借入れ", "借入の返済（元金）", "家族の生活費など農業以外"):
            continue
        cid = e.get("crop_id") or ""
        key = crops[cid]["name"] if cid in crops else "共通"
        pl.setdefault(key, {"in": 0, "out": 0})
        pl[key]["in" if e.get("kind") == "入金" else "out"] += a
    return pl


NON_FARM_IN = ("借入れ",)
NON_FARM_OUT = ("借入の返済（元金）", "カードの支払い", "家族の生活費など農業以外")
ONE_OFF = ("借入れ", "農機具・設備の購入")  # 仮の見込みに繰り返さない、一度きりの出入り
OUTLOOK_PAST = 12
OUTLOOK_AHEAD = 12


def mkey(y, m):
    return f"{y:04d}-{m:02d}"


def money_by_month(data):
    """実績を月ごとに集める。
    sales＝売上、other＝補助金・保険の受け取りなど、expense＝営農の経費（借入の元金返済・カードの引き落とし・生活費を除く）、
    cin・cout＝現金の出入り全部（カードの引き落としは、カード明細の行と二重にならないよう除く）。
    rin・rout＝cin・cout から借入れと大きな買い物を除いたもの（仮の見込みに使う）。"""
    months = {}
    for e in data["money"]["entries"]:
        d = parse_date(e.get("date"))
        a = num(e.get("amount"))
        if not d or a is None:
            continue
        cat = e.get("category") or ""
        if cat == "カードの支払い":
            continue
        r = months.setdefault(d.strftime("%Y-%m"), {"sales": 0, "other": 0, "expense": 0, "cin": 0, "cout": 0, "rin": 0, "rout": 0})
        if cat not in ONE_OFF:
            r["rin" if e.get("kind") == "入金" else "rout"] += a
        if e.get("kind") == "入金":
            r["cin"] += a
            if cat.startswith("売上"):
                r["sales"] += a
            elif cat not in NON_FARM_IN:
                r["other"] += a
        else:
            r["cout"] += a
            if cat not in NON_FARM_OUT:
                r["expense"] += a
    return months


def cash_outlook(data, today):
    """お金の見通し：過去12か月の実績と、先12か月の月末残高の見込み。
    見込みは money.forecast（予定）を使い、予定のない月だけ実績（前年の同じ月、なければ直近3か月の平均）で仮に延ばす。"""
    money = data["money"]
    bal = money.get("balance") or {}
    b0 = num(bal.get("amount"))
    bd = parse_date(bal.get("date"))
    base = bd or today
    by, bm = base.year, base.month
    actual = money_by_month(data)
    entry_dates = sorted(d for d in (parse_date(e.get("date")) for e in money["entries"]) if d)
    first = entry_dates[0] if entry_dates else None

    months = []
    # 過去（残高の月を含む）
    for k in range(-(OUTLOOK_PAST - 1), 1):
        y, m = add_months(by, bm, k)
        key = mkey(y, m)
        r = actual.get(key, {"sales": 0, "other": 0, "expense": 0, "cin": 0, "cout": 0})
        row = {"month": key, "k": k, "kind": "実績", "sales": r["sales"], "other": r["other"], "expense": r["expense"],
               "in": r["cin"], "out": r["cout"], "bal": None, "basis": "記録した入出金"}
        if b0 is not None and bd:
            if k == 0:
                row["bal"] = b0
                row["bal_note"] = f"{bd.isoformat()} 時点の残高"
            elif first and last_day(y, m) >= first - dt.timedelta(days=1):
                after = 0
                for e in money["entries"]:
                    d = parse_date(e.get("date")); a = num(e.get("amount"))
                    if not d or a is None or e.get("category") == "カードの支払い":
                        continue
                    if last_day(y, m) < d <= bd:
                        after += a if e.get("kind") == "入金" else -a
                row["bal"] = b0 - after
                row["bal_note"] = "記録から逆算"
        months.append(row)

    # 先（残高の月の次の月から）
    fc = {f.get("month"): f for f in money.get("forecast") or []}
    recent = [actual.get(mkey(*add_months(by, bm, k))) for k in (-2, -1, 0)]
    has_recent = any(recent)
    recent_in = sum((r or {}).get("rin", 0) for r in recent) / 3
    recent_out = sum((r or {}).get("rout", 0) for r in recent) / 3
    running = b0 if bd else None
    for k in range(1, OUTLOOK_AHEAD + 1):
        y, m = add_months(by, bm, k)
        key = mkey(y, m)
        f = fc.get(key)
        row = {"month": key, "k": k, "sales": None, "other": None, "expense": None}
        if f and num(f.get("in")) is not None and num(f.get("out")) is not None:
            row.update(kind="予定", basis=f.get("basis", ""))
            row["in"], row["out"] = num(f.get("in")), num(f.get("out"))
        elif mkey(y - 1, m) in actual:
            r = actual[mkey(y - 1, m)]
            row.update(kind="仮", basis=f"予定がないので、前の年の同じ月（{y - 1}年{m}月）の実績で仮に出しています（借入れと大きな買い物は除く）")
            row["in"], row["out"] = r["rin"], r["rout"]
        elif has_recent:
            row.update(kind="仮", basis="予定がないので、直近3か月の実績の平均で仮に出しています（借入れと大きな買い物は除く）")
            row["in"], row["out"] = round(recent_in), round(recent_out)
        else:
            row.update(kind="不明", basis="予定も実績もないので出せません", **{"in": None, "out": None})
        if running is not None and row["in"] is not None:
            running = running + row["in"] - row["out"]
            row["bal"] = running
        else:
            running = None
            row["bal"] = None
        months.append(row)

    future = [r for r in months if r["k"] > 0]
    short = next((r for r in future if r["bal"] is not None and r["bal"] < 0), None)
    known = [r for r in future if r["bal"] is not None]
    res = {"months": months, "balance": b0, "balance_date": bd, "short": short, "known_until": known[-1]["month"] if known else None}
    span = future[: short["k"]] if short else known
    if b0 is not None and span:
        net = sum(r["out"] - r["in"] for r in span)
        res["burn"] = net / len(span)
        res["burn_months"] = len(span)
        res["burn_net"] = net
        res["burn_has_kari"] = any(r["kind"] == "仮" for r in span)
    if known:
        low = min(known, key=lambda r: r["bal"])
        res["low"] = low
    past = [r for r in months if r["k"] <= 0]
    res["sales_12"] = sum(r["sales"] for r in past)
    res["other_12"] = sum(r["other"] for r in past)
    res["expense_12"] = sum(r["expense"] for r in past)
    res["has_entries"] = bool(first)
    return res


def month_label(key):
    y, m = key.split("-")
    return f"{int(y)}年{int(m)}月"


def money_questions(data, today, ol=None):
    """お金の見通しを出すのに足りないことを、農家さんに聞く文にする（多くても5つ、大事な順）。"""
    ol = ol or cash_outlook(data, today)
    q = []
    if ol["balance"] is None or not ol["balance_date"]:
        q.append("いま通帳にいくらありますか。何日時点の残高かも教えてください（口座が複数あれば合計で）。")
    elif (today - ol["balance_date"]).days > 45:
        q.append(f"残高が {ol['balance_date']} 時点のままです。いまの通帳の残高を教えてください。")
    neg = [r for r in ol["months"] if r["k"] < 0 and r.get("bal") is not None and r["bal"] < 0]
    if neg:
        q.append(f"記録から逆算すると、{month_label(neg[0]['month'])}末の残高がマイナス（{fmt(neg[0]['bal'])} 円）になります。"
                 "記録していない入金（借入れ、別の口座からの移し替え、JAの精算など）か、ほかの口座はありませんか。")
    if not ol["has_entries"]:
        q.append("この1年の通帳、カード明細、JAの精算書を、写真かファイルで見せてもらえますか。売上と経費の推移が出せます。")
    stop = ol["short"]["k"] if ol["short"] else OUTLOOK_AHEAD
    future = [r for r in ol["months"] if 0 < r["k"] <= stop]
    unknown = next((r for r in future if r["kind"] == "不明"), None)
    if unknown:
        q.append(f"{month_label(unknown['month'])}から先の、入金と出金の予定を教えてください（JAの精算、借入の返済、パート代、肥料・資材の支払いなど）。")
    kari = [r for r in future if r["kind"] == "仮" and r is not ol["short"]]
    if ol["short"] and ol["short"]["kind"] == "仮":
        q.append(f"{month_label(ol['short']['month'])}にお金が足りなくなる見込みです。この月の入金と出金の予定を教えてください（いまは実績から仮に出しています）。")
    if kari:
        span = month_label(kari[0]["month"]) + (f"〜{month_label(kari[-1]['month'])}" if len(kari) > 1 else "")
        q.append(f"{span}の入金と出金の予定はありますか（JAの精算、返済、大きな支払いなど）。いまは実績から仮に出しています。")
    return q[:5]


def compute_metrics(data, today):
    m = {}
    for row in harvest_summary(data):
        c = row["crop"]
        if row["season"] != latest_season(data, c.get("id")):
            continue
        m[f"収穫量（{c.get('name')}・{row['season']}）"] = {"v": row["qty"], "unit": c.get("unit", ""), "up": True}
        if row["per10a"] is not None:
            m[f"10aあたり（{c.get('name')}・{row['season']}）"] = {"v": round(row["per10a"], 1), "unit": c.get("unit", ""), "up": True}
    bal = data["money"].get("balance") or {}
    if num(bal.get("amount")) is not None:
        m["手元のお金"] = {"v": num(bal.get("amount")), "unit": "円", "up": True}
    ol = cash_outlook(data, today)
    if ol["has_entries"]:
        m["過去12か月の売上"] = {"v": ol["sales_12"], "unit": "円", "up": True}
        m["過去12か月の経費"] = {"v": ol["expense_12"], "unit": "円", "up": False}
    if ol["short"]:
        m["現金が足りなくなるまで（月）"] = {"v": ol["short"]["k"], "unit": "か月目", "up": True}
    if ol.get("burn") is not None:
        m["月あたりの現金の減り方（見込み）"] = {"v": round(ol["burn"]), "unit": "円", "up": False}
    unpaid = [order_amount(o) for o in data["orders"] if o.get("status") in ("出荷済", "請求済")]
    m["まだ入金されていない額"] = {"v": sum(a for a in unpaid if a), "unit": "円", "up": False}
    m["出荷を待っている注文"] = {"v": sum(1 for o in data["orders"] if o.get("status") in ("受付", "出荷待ち")), "unit": "件", "up": False}
    m["声をかける時期を過ぎたお客さん"] = {
        "v": sum(1 for c in data["customers"] if parse_date(c.get("next_contact")) and parse_date(c.get("next_contact")) < today),
        "unit": "人", "up": False}
    if data["tasks"]:
        m["経営者が主担当の作業（今）"] = {"v": sum(1 for t in data["tasks"] if (t.get("now") or {}).get(OWNER_ROLE) == "●"), "unit": "件", "up": False}
        m["経営者の頭の中の仕事"] = {"v": sum(1 for t in data["tasks"] if t.get("head_only")), "unit": "件", "up": False}
    if data["ai_plan"]:
        m["AI省力化で定着したもの"] = {"v": sum(1 for a in data["ai_plan"] if a.get("status") == "定着"), "unit": "件", "up": True}
        saved = [num(a.get("hours_saved_month")) for a in data["ai_plan"] if a.get("status") == "定着"]
        saved = [s for s in saved if s is not None]
        if saved:
            m["AIで減った時間（月あたり・測ったもの）"] = {"v": sum(saved), "unit": "時間", "up": True}
    soon = 0
    for d in data["tax"]["deadlines"]:
        dd = parse_date(d.get("date"))
        if dd and not d.get("done") and today <= dd <= today + dt.timedelta(days=30):
            soon += 1
    m["30日以内の税の期限"] = {"v": soon, "unit": "件", "up": False}
    return m


def diff_metrics(prev, cur):
    rows = []
    for k, c in cur.items():
        p = (prev or {}).get(k)
        if p is None:
            rows.append((k, None, c, "new"))
            continue
        pv, cv = p.get("v"), c.get("v")
        if pv == cv:
            continue
        better = (cv > pv) if c.get("up", True) else (cv < pv)
        rows.append((k, p, c, "good" if better else "bad"))
    for k, p in (prev or {}).items():
        if k not in cur:
            rows.append((k, p, None, "gone"))
    return rows


# ---------- 図（SVG） ----------

def esc(s):
    return html.escape("" if s is None else str(s))


W = 360  # 図の幅（スマホの幅に合わせる）


def man(v):
    """円を「万円」の短い字にする（図の中の数字用）。"""
    if v is None:
        return ""
    x = v / 10000
    return f"{x:,.0f}万" if abs(x) >= 10 else f"{x:,.1f}".replace(".0", "") + "万"


def month_ticks(p, months, x_of, y):
    """今の月から3か月おきに月の名前を書く。年が変わるところは年も書く。"""
    now_i = next(i for i, r in enumerate(months) if r["k"] == 0)
    last_y = None
    for i, r in enumerate(months):
        if (i - now_i) % 3:
            continue
        yy, mm = r["month"].split("-")
        p.append(f'<text x="{x_of(i):.1f}" y="{y}" text-anchor="middle" font-size="9" fill="currentColor">{int(mm)}月</text>')
        if yy != last_y:
            p.append(f'<text x="{x_of(i):.1f}" y="{y + 10}" text-anchor="middle" font-size="8" fill="{MUTED}">{yy}年</text>')
            last_y = yy


def balance_chart(ol):
    """月末の残高の線。実線＝実績・予定、点線＝仮、赤い帯＝足りなくなる見込みの月。大事な点だけ数字を書く。"""
    months = ol["months"]
    pts = [(i, r) for i, r in enumerate(months) if r.get("bal") is not None]
    left, right, top, hp = 6, 6, 16, 96
    step = (W - left - right) / len(months)
    x_of = lambda i: left + step * (i + 0.5)
    vals = [r["bal"] for _, r in pts] + [0]
    lo, hi = min(vals), max(vals)
    hi = hi if hi > lo else lo + 1
    pad = (hi - lo) * 0.15
    lo, hi = lo - (pad if lo < 0 else 0), hi + pad
    y_of = lambda v: top + hp * (hi - v) / (hi - lo)
    p = [f'<svg viewBox="0 0 {W} {top + hp + 24}" role="img" aria-label="月末の残高の推移と見込み">']
    now_i = next(i for i, r in enumerate(months) if r["k"] == 0)
    xf = x_of(now_i) + step / 2
    p.append(f'<rect x="{xf:.1f}" y="{top - 4}" width="{W - right - xf:.1f}" height="{hp + 4}" fill="currentColor" opacity=".05"/>')
    p.append(f'<text x="{xf + 3:.1f}" y="{top - 6}" font-size="8" fill="{MUTED}">見込み →</text>')
    if ol["short"]:
        si = next(i for i, r in enumerate(months) if r is ol["short"])
        p.append(f'<rect x="{x_of(si) - step / 2:.1f}" y="{top - 4}" width="{step:.1f}" height="{hp + 4}" fill="{BAD}" opacity=".18"/>')
    zy = y_of(0)
    p.append(f'<line x1="{left}" x2="{W - right}" y1="{zy:.1f}" y2="{zy:.1f}" stroke="{BAD}" stroke-width=".8" stroke-dasharray="3 2"/>')
    for (i0, a), (i1, b) in zip(pts, pts[1:]):
        if i1 == i0 + 1:
            kari = b["kind"] == "仮"
            p.append(f'<line x1="{x_of(i0):.1f}" y1="{y_of(a["bal"]):.1f}" x2="{x_of(i1):.1f}" y2="{y_of(b["bal"]):.1f}" '
                     f'stroke="{KARI if kari else LINE}" stroke-width="2"{" stroke-dasharray=\"3 3\"" if kari else ""}/>')
    # 数字を書く点：最初・今・いちばん少ない（または足りなくなる）月・最後
    show = {pts[0][0], pts[-1][0]}
    if any(i == now_i for i, _ in pts):
        show.add(now_i)
    key = ol["short"] or ol.get("low")
    if key:
        show.add(next(i for i, r in enumerate(months) if r is key))
    for i, r in pts:
        col = BAD if r["bal"] < 0 else (KARI if r["kind"] == "仮" else LINE)
        p.append(f'<circle cx="{x_of(i):.1f}" cy="{y_of(r["bal"]):.1f}" r="{2.6 if i in show else 1.6}" fill="{"none" if r["kind"] == "仮" else col}" stroke="{col}" stroke-width="1.2"/>')
        if i in show:
            ty = y_of(r["bal"]) - 6 if r["bal"] >= 0 else y_of(r["bal"]) + 12
            anchor = "start" if i == pts[0][0] else ("end" if i == pts[-1][0] else "middle")
            p.append(f'<text x="{x_of(i):.1f}" y="{ty:.1f}" text-anchor="{anchor}" font-size="9" font-weight="bold" fill="{BAD if r["bal"] < 0 else "currentColor"}">{esc(man(r["bal"]))}</text>')
    month_ticks(p, months, x_of, top + hp + 12)
    p.append("</svg>")
    return "".join(p)


def flow_chart(ol):
    """月ごとの売上（＋補助金など）と経費の棒。先の月は予定（薄い塗り）と仮（点線の枠）。いちばん大きい棒にだけ数字を書く。"""
    months = ol["months"]
    left, right, top, hp = 6, 6, 12, 62
    step = (W - left - right) / len(months)
    bw = step * 0.38
    x_of = lambda i: left + step * (i + 0.5)
    bars = []
    for i, r in enumerate(months):
        if r["k"] <= 0:
            bars.append((i, 0, [(r["sales"], LINE, 1), (r["other"], OTHER_IN, 1)]))
            bars.append((i, 1, [(r["expense"], EXPENSE, 1)]))
        elif r.get("in") is not None:
            op = .5 if r["kind"] == "予定" else 0
            bars.append((i, 0, [(r["in"], LINE, op)]))
            bars.append((i, 1, [(r["out"], EXPENSE, op)]))
    mx = max([sum(v for v, _, _ in st) for _, _, st in bars] + [1])
    base = top + hp
    p = [f'<svg viewBox="0 0 {W} {base + 22}" role="img" aria-label="月ごとの売上と経費">',
         f'<line x1="{left}" x2="{W - right}" y1="{base}" y2="{base}" stroke="{MUTED}" stroke-width=".6"/>']
    top_bar = max(bars, key=lambda b: sum(v for v, _, _ in b[2]), default=None)
    for i, j, st in bars:
        x = x_of(i) - bw + j * bw
        y = base
        for v, col, op in st:
            if not v:
                continue
            bh = hp * v / mx
            y -= bh
            if op:
                p.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{bw - .8:.1f}" height="{bh:.1f}" fill="{col}" fill-opacity="{op}"/>')
            else:
                p.append(f'<rect x="{x + .4:.1f}" y="{y + .4:.1f}" width="{bw - 1.6:.1f}" height="{max(bh - .8, 0):.1f}" fill="none" stroke="{col}" stroke-width=".8" stroke-dasharray="2 1.5"/>')
        if top_bar and (i, j) == top_bar[:2]:
            p.append(f'<text x="{x + bw / 2:.1f}" y="{y - 2:.1f}" text-anchor="middle" font-size="9" fill="currentColor">{esc(man(sum(v for v, _, _ in st)))}</text>')
    month_ticks(p, months, x_of, base + 11)
    p.append("</svg>")
    return "".join(p)


def legend(items):
    out = []
    for label, col, style in items:
        if style == "line":
            mark = f'<i style="border-top:2px solid {col};width:14px"></i>'
        elif style == "dash":
            mark = f'<i style="border-top:2px dashed {col};width:14px"></i>'
        elif style == "box":
            mark = f'<i style="border:1px dashed {col};width:9px;height:9px"></i>'
        else:
            mark = f'<i style="background:{col};opacity:{style};width:9px;height:9px"></i>'
        out.append(f"<span>{mark}{esc(label)}</span>")
    return '<p class="lg">' + "".join(out) + "</p>"


def harvest_bars(rows, unit):
    """作期ごとの収穫量の横棒（数字を棒の右に書く）。いまの作は濃く、前の作は薄く。"""
    mx = max([v for _, v in rows] + [1])
    lw, vw, bh, gap = 62, 92, 11, 5
    pw = W - lw - vw
    h = len(rows) * (bh + gap) + gap
    p = [f'<svg viewBox="0 0 {W} {h}" role="img" aria-label="収穫量">']
    y = gap
    for k, (label, v) in enumerate(rows):
        w = max(1.5, pw * v / mx)
        p.append(f'<text x="{lw - 4}" y="{y + bh * .8:.1f}" text-anchor="end" font-size="9" fill="currentColor">{esc(label)}</text>')
        p.append(f'<rect x="{lw}" y="{y}" width="{w:.1f}" height="{bh}" fill="{LINE if k == len(rows) - 1 else PREV}" rx="1.5"/>')
        p.append(f'<text x="{lw + w + 4:.1f}" y="{y + bh * .8:.1f}" font-size="9" font-weight="bold" fill="currentColor">{esc(fmt(v))} {esc(unit)}</text>')
        y += bh + gap
    p.append("</svg>")
    return "".join(p)


def bars(rows, unit="", color=LINE, targets=None):
    """汎用の横棒（ラベル・棒・数字）。rows: [(ラベル, 値)]。targets: {ラベル: 目標}（目標は数字で添える）。"""
    rows = [(l, x) for l, x in rows if x is not None]
    if not rows:
        return '<p class="muted">記録がまだありません。</p>'
    mx = max([x for _, x in rows] + [1])
    lw, vw, bh, gap = 72, 138, 12, 6
    pw = W - lw - vw
    h = len(rows) * (bh + gap) + gap
    p = [f'<svg viewBox="0 0 {W} {h}" role="img" aria-label="棒グラフ">']
    y = gap
    for label, x in rows:
        w = max(1.5, pw * x / mx)
        lab = str(label)
        lab = lab if len(lab) <= 9 else lab[:8] + "…"
        p.append(f'<text x="{lw - 4}" y="{y + bh * .8:.1f}" text-anchor="end" font-size="9.5" fill="currentColor">{esc(lab)}</text>')
        p.append(f'<rect x="{lw}" y="{y}" width="{w:.1f}" height="{bh}" fill="{color}" rx="1.5"/>')
        t = f"{fmt(round(x) if abs(x) >= 100 else x)} {unit}".strip()
        tg = (targets or {}).get(label)
        if tg is not None:
            t += f"（目標 {fmt(tg)}）"
        p.append(f'<text x="{lw + w + 4:.1f}" y="{y + bh * .8:.1f}" font-size="9.5" font-weight="bold" fill="currentColor">{esc(t)}</text>')
        y += bh + gap
    p.append("</svg>")
    return "".join(p)


class Raw(str):
    """表のセルにそのまま入れる HTML。"""


def table(headers, rows, num_cols=()):
    """表。スマホでは1行ずつ「見出し：値」のカードに並べ替える。"""
    if not rows:
        return '<p class="muted">まだありません。</p>'
    h = "".join(f"<th>{esc(x)}</th>" for x in headers)
    body = []
    for r in rows:
        cells = []
        for i, c in enumerate(r):
            cls = ' class="num"' if i in num_cols else ""
            lab = esc(headers[i]) if i < len(headers) else ""
            val = c if isinstance(c, Raw) else esc(c)
            cells.append(f'<td{cls} data-l="{lab}">{val}</td>')
        body.append("<tr>" + "".join(cells) + "</tr>")
    return f'<table class="stack"><thead><tr>{h}</tr></thead><tbody>{"".join(body)}</tbody></table>'


def field_harvests(data, crop_id, season):
    res = {}
    names = {f.get("id"): f.get("name") or f.get("id") for f in data["fields"]}
    for hv in data["harvests"]:
        if hv.get("crop_id") != crop_id:
            continue
        s_ = hv.get("season") or (str(parse_date(hv.get("date")).year) if parse_date(hv.get("date")) else "不明")
        if s_ != season:
            continue
        key = names.get(hv.get("field_id"), hv.get("field_id") or "畑の指定なし")
        res[key] = res.get(key, 0) + (num(hv.get("qty")) or 0)
    return res


def tag(level, text):
    """文の中の状態の印（色＋記号＋言葉）。"""
    word, mark = LEVELS[level]
    return f'<span class="t {level}">{mark} {esc(text or word)}</span>'



# ---------- 状態（信号） ----------

def money_status(ol):
    """お金の状態を 赤・黄・緑 で決める。(level, 見出し, 一言)
    赤：先12か月のうちに残高が0を下回る月がある
    黄：残高か予定が分からない／いちばん少ない月の残りが、ひと月分の出金より少ない
    緑：それ以外（見込みが出せる月まで、ひと月分以上の余裕がある）"""
    b0, sh = ol["balance"], ol["short"]
    if sh:
        sub = f"手元 {man(b0)}円 → 毎月 約{man(round(ol['burn']))}円減る → あと{sh['k']}か月"
        return "red", f"{month_label(sh['month'])}にお金が足りなくなる見込みです", sub
    if b0 is None or not ol.get("low"):
        return "yellow", "お金の見通しがまだ出せません", "通帳の残高と、この先の予定を教えてください"
    future = [r for r in ol["months"] if r["k"] > 0 and r.get("out") is not None]
    month_out = sum(r["out"] for r in future) / len(future) if future else 0
    low = ol["low"]
    if low["bal"] < month_out:
        return "yellow", f"{month_label(low['month'])}に残りが{man(low['bal'])}円まで減ります", f"ひと月分の支払い（約{man(round(month_out))}円）より少なくなります"
    return "green", f"{month_label(ol['known_until'])}までお金は足りる見込みです", f"いちばん少ない{month_label(low['month'])}でも{man(low['bal'])}円残ります"


def crop_status(row_last, row_prev, label="前の作"):
    """作物の収量の状態。赤：前の作より10%以上減った・目標の9割未満、黄：減った・目標に届かない・比べる記録がない、緑：それ以外。"""
    pct = None
    if row_prev and row_prev["qty"]:
        pct = (row_last["qty"] - row_prev["qty"]) / row_prev["qty"] * 100
    per, tg = row_last["per10a"], row_last["target10a"]
    ratio = per / tg if per is not None and tg else None
    if (pct is not None and pct <= -10) or (ratio is not None and ratio < 0.9):
        level = "red"
    elif (pct is not None and pct < 0) or (ratio is not None and ratio < 1):
        level = "yellow"
    elif pct is None and ratio is None:
        level = "yellow"
    else:
        level = "green"
    parts = []
    if pct is not None:
        parts.append(f"{label}より{'+' if pct > 0 else ''}{pct:.0f}%")
    if ratio is not None:
        parts.append(f"目標の{ratio * 100:.0f}%")
    if not parts:
        parts.append("比べる記録がまだありません")
    return level, "・".join(parts), pct, ratio


def worst(levels):
    for lv in ("red", "yellow", "green"):
        if lv in levels:
            return lv
    return "yellow"


def change_status(data, today):
    """変化タブ：すぐ見てほしいこと（日誌の気がかり・入金の遅れ）があれば赤。"""
    alerts = [d for d in data.get("diary", []) if d.get("alert")]
    overdue = overdue_orders(data, today)
    if alerts or overdue:
        return "red"
    return "green" if data.get("history") else None


def overdue_orders(data, today):
    res = []
    for o in data["orders"]:
        due = parse_date(o.get("due_date"))
        if o.get("status") == "請求済" and due and due < today:
            res.append(o)
    return res


def tax_level(days):
    """税の期限：赤＝14日以内、黄＝45日以内、緑＝それより先。"""
    return "red" if days <= 14 else ("yellow" if days <= 45 else "green")


def upcoming_deadlines(data, today):
    dl = sorted(data["tax"]["deadlines"], key=lambda d: d.get("date") or "")
    return [d for d in dl if not d.get("done") and parse_date(d.get("date")) and parse_date(d.get("date")) >= today]


def tax_status(data, today):
    up = upcoming_deadlines(data, today)
    if not up:
        return None
    return tax_level((parse_date(up[0].get("date")) - today).days)


def customer_status(data, today):
    if not data["customers"]:
        return None
    late = [c for c in data["customers"] if parse_date(c.get("next_contact")) and parse_date(c.get("next_contact")) < today]
    return "yellow" if late else "green"


def order_status(data, today):
    if not data["orders"]:
        return None
    if overdue_orders(data, today):
        return "red"
    late_ship = [o for o in data["orders"] if o.get("status") in ("受付", "出荷待ち") and parse_date(o.get("ship_date")) and parse_date(o.get("ship_date")) < today]
    return "yellow" if late_ship else "green"


def kpi_level(score):
    """現場力の点：赤＝2点以下、黄＝3点、緑＝4点以上。"""
    return "red" if score <= 2 else ("yellow" if score < 4 else "green")


def kpi_status(data):
    scores = [num(((data.get("kpi") or {}).get(k) or {}).get("score")) for k in KPI_NAMES]
    scores = [x for x in scores if x is not None]
    return worst([kpi_level(x) for x in scores]) if scores else None


# ---------- ページ（タブで切り替える） ----------

CSS = f"""
:root {{ color-scheme: light dark; --bg: light-dark(#fafafa, #15181b); --ink: light-dark(#1f2327, #e6e9ec);
  --muted: light-dark(#5f6870, #a3abb3); --rule: light-dark(#dde1e5, #343a40); --card: light-dark(#f0f2f4, #1f2429);
  --band: light-dark(#2b3640, #0f1316);
  --red: light-dark({RED}, #ff6b6b); --red-bg: light-dark(#fdecea, #3a1d1d);
  --yel: light-dark(#8a6400, #ffd54f); --yel-bg: light-dark(#fff6d6, #3a3216); --yel-mark: {YELLOW};
  --grn: light-dark(#1e7a3c, #6fd08c); --grn-bg: light-dark(#e7f5ec, #17301f); }}
:root[data-theme=light] {{ color-scheme: light; }}
:root[data-theme=dark] {{ color-scheme: dark; }}
* {{ box-sizing: border-box; min-width: 0; }}
body {{ font: 15px/1.5 "Hiragino Sans", "Noto Sans JP", "Yu Gothic", Meiryo, sans-serif; color: var(--ink); background: var(--bg); margin: 0; overflow-x: clip; }}
header {{ background: var(--band); color: #fff; padding: 10px 14px; }}
header h1 {{ font-size: 17px; line-height: 1.3; margin: 0; }}
header p {{ margin: 0; font-size: 12px; opacity: .8; }}
.wrap {{ max-width: 560px; margin: 0 auto; }}
.tabs > input {{ position: absolute; opacity: 0; }}
nav {{ display: grid; grid-template-columns: repeat(5, 1fr); border-bottom: 1px solid var(--rule); position: sticky; top: 0; background: var(--bg); z-index: 2; }}
nav label {{ display: flex; justify-content: center; align-items: center; gap: 4px; padding: 0 2px; min-height: 42px; font-weight: bold; font-size: 14px; border-bottom: 3px solid transparent; color: var(--muted); cursor: pointer; white-space: nowrap; }}
.dot {{ width: 9px; height: 9px; border-radius: 50%; display: inline-block; flex: none; }}
.dot.red {{ background: var(--red); }} .dot.yellow {{ background: var(--yel-mark); }} .dot.green {{ background: var(--grn); }}
.panel {{ display: none; padding: 10px 14px 12px; }}
.sig {{ border-radius: 8px; padding: 8px 12px; border-left: 6px solid; }}
.sig p {{ margin: 0; }}
.sig .h {{ font-size: 16px; font-weight: bold; line-height: 1.35; }}
.sig .s {{ font-size: 12.5px; margin-top: 2px; }}
.sig .tag {{ font-size: 12px; font-weight: bold; }}
.sig.red {{ background: var(--red-bg); border-color: var(--red); }} .sig.red .tag, .sig.red .h {{ color: var(--red); }}
.sig.yellow {{ background: var(--yel-bg); border-color: var(--yel-mark); }} .sig.yellow .tag, .sig.yellow .h {{ color: var(--yel); }}
.sig.green {{ background: var(--grn-bg); border-color: var(--grn); }} .sig.green .tag, .sig.green .h {{ color: var(--grn); }}
h2 {{ font-size: 13px; margin: 10px 0 0; color: var(--muted); font-weight: bold; }}
svg {{ display: block; width: 100%; height: auto; color: var(--ink); }}
.lg {{ display: flex; flex-wrap: wrap; gap: 0 10px; margin: 0; font-size: 10.5px; color: var(--muted); }}
.lg span {{ display: inline-flex; align-items: center; gap: 4px; }}
.lg i {{ display: inline-block; }}
.note {{ font-size: 12px; margin: 2px 0 0; }}
.ask {{ margin: 10px 0 0; padding: 6px 8px; font-size: 12px; line-height: 1.45; background: var(--card); border-radius: 6px; }}
.muted {{ color: var(--muted); font-size: 12px; }}
.crop {{ border-top: 1px solid var(--rule); padding-top: 6px; margin-top: 8px; }}
.crop h3 {{ margin: 0; font-size: 14px; display: flex; align-items: center; gap: 6px; }}
.crop h3 > b {{ white-space: nowrap; }}
.crop h3 small {{ font-weight: normal; font-size: 12px; }}
small.red {{ color: var(--red); }} small.yellow {{ color: var(--yel); }} small.green {{ color: var(--grn); }}
h3 {{ font-size: 14px; margin: 12px 0 4px; }}
p {{ margin: 4px 0; }}
ul {{ margin: 4px 0 6px; padding-left: 1.2em; font-size: 14px; }}
.t {{ font-weight: bold; white-space: nowrap; }}
.t.red {{ color: var(--red); }} .t.yellow {{ color: var(--yel); }} .t.green {{ color: var(--grn); }}
.kv {{ font-size: 14px; }}
.kv b {{ color: var(--muted); font-weight: normal; margin-right: 4px; }}
.kpi {{ display: grid; grid-template-columns: auto 1fr; gap: 2px 8px; align-items: baseline; font-size: 14px; margin: 6px 0; }}
.kpi p {{ margin: 0; }}
.kpi small {{ grid-column: 2; color: var(--muted); font-size: 12px; }}
details {{ margin: 10px 0 0; font-size: 14px; }} summary {{ cursor: pointer; font-weight: bold; min-height: 32px; }}
table {{ border-collapse: collapse; width: 100%; margin: 4px 0 8px; font-size: 13px; }}
th, td {{ border: 1px solid var(--rule); padding: 4px 6px; text-align: left; vertical-align: top; }}
th {{ background: var(--card); }}
td.num {{ text-align: right; white-space: nowrap; }}
@media (max-width: 600px) {{ .stack thead {{ display: none; }} .stack, .stack tbody, .stack tr {{ display: block; }}
  .stack tr {{ padding: 6px 0; border-bottom: 1px solid var(--rule); }}
  .stack td {{ display: flow-root; border: 0; padding: 1px 0 1px 7.5em; text-align: start; }}
  .stack td::before {{ content: attr(data-l); float: left; width: 7em; margin-left: -7.5em; color: var(--muted); font-size: 12px; }}
  .stack td:empty {{ display: none; }} }}
footer {{ padding: 0 14px 10px; font-size: 11px; color: var(--muted); }}
footer a {{ color: inherit; }}
"""


def signal(level, head, sub):
    word, mark = LEVELS[level]
    return (f'<div class="sig {level}" role="status"><p class="tag">{mark} {word}</p>'
            f'<p class="h">{esc(head)}</p><p class="s">{esc(sub)}</p></div>')


def money_panel(data, today, ol):
    out = [signal(*money_status(ol))]
    out.append("<h2>月末の残高</h2>")
    if any(r.get("bal") is not None for r in ol["months"]):
        out.append(balance_chart(ol))
        lg = [("実績・予定", LINE, "line"), ("仮", KARI, "dash")]
        if ol["short"]:
            lg.append(("足りなくなる月", RED, .35))
        out.append(legend(lg))
    else:
        out.append('<p class="muted">通帳の残高が分かれば、ここに残高の線を引きます。</p>')
    out.append("<h2>売上と経費（月ごと）</h2>")
    if ol["has_entries"] or any(r.get("in") is not None for r in ol["months"] if r["k"] > 0):
        out.append(flow_chart(ol))
        out.append(legend([("売上", LINE, 1), ("補助金など", OTHER_IN, 1), ("経費", EXPENSE, 1), ("仮", KARI, "box")]))
        if ol["has_entries"]:
            net = ol["sales_12"] + ol["other_12"] - ol["expense_12"]
            out.append(f'<p class="note">過去12か月　売上 <b>{esc(man(ol["sales_12"]))}</b>・経費 <b>{esc(man(ol["expense_12"]))}</b>・差し引き <b>{esc(man(net))}円</b></p>')
    else:
        out.append('<p class="muted">通帳・カード明細・JAの精算書が入ると、ここに売上と経費を出します。</p>')
    qs = money_questions(data, today, ol)
    if qs:
        out.append(f'<p class="ask"><b>教えてください</b>　{esc(qs[0])}</p>')
    return "".join(out)


def crop_rows(data):
    """作物ごとに (作物, 最近3作期の行, 状態, 理由, 増減%, 目標比, 比べた相手)。
    年に何作も回す作物は、去年の同じ作（「2026春作」なら「2025春作」）と比べる。
    それ以外は、すぐ前の作と比べる。"""
    summary = harvest_summary(data)
    res = []
    for c in data["crops"]:
        all_rows = [r for r in summary if r["crop"] is c]
        if not all_rows:
            continue
        last, prev, label = all_rows[-1], None, "前の作"
        if crop_cycle(c) == "年に何作":
            key = same_season_last_year(last["season"])
            prev = next((r for r in all_rows if r["season"] == key), None)
            label = "去年の同じ作"
        elif len(all_rows) > 1:
            prev = all_rows[-2]
        lv, why, pct, ratio = crop_status(last, prev, label)
        shown = [prev, last] if (label == "去年の同じ作" and prev) else all_rows[-3:]
        res.append((c, shown, lv, why, pct, ratio, label))
    return res


def crop_overall(items):
    if not items:
        return "yellow", "収穫の記録がまだありません", "「今日は○○を何キロ取った」と話すだけで記録できます"
    lv = worst([i[2] for i in items])
    if lv == "green":
        return "green", "どの作物も、比べた作と同じか増えています", "このまま記録を続けてください"
    def phrase(i):
        c, _, _, _, pct, ratio, label = i
        if pct is not None and pct < 0:
            return f"{c.get('name')}が{label}より{-pct:.0f}%減"
        if ratio is not None and ratio < 1:
            return f"{c.get('name')}が目標の{ratio * 100:.0f}%"
        return f"{c.get('name')}は比べる記録なし"
    bad = [i for i in items if i[2] == lv]
    sub = "原因を一緒に探しましょう。畑ごとの量は「現場力」タブに" if lv == "red" else "前の作と目標に比べて、少し気をつけたい作物です"
    return lv, "、".join(phrase(i) for i in bad), sub


def crop_panel(data):
    items = crop_rows(data)
    out = [signal(*crop_overall(items))]
    for c, rows, lv, why, pct, ratio, _label in items:
        unit = c.get("unit", "")
        last = rows[-1]
        per = f'10aあたり {fmt(round(last["per10a"]))} {unit}' if last["per10a"] is not None else ""
        if per and last["target10a"]:
            per += f'（目標 {fmt(last["target10a"])}）'
        out.append(f'<div class="crop"><h3><span class="dot {lv}"></span><b>{esc(c.get("name"))}</b><small class="{lv}">{esc(LEVELS[lv][0])}・{esc(why)}</small></h3>'
                   + harvest_bars([(r["season"], r["qty"]) for r in rows], unit)
                   + (f'<p class="note">{esc(per)}</p>' if per else "") + "</div>")
    if items:
        out.append(legend([("いまの作", LINE, 1), ("前の作", PREV, 1)]))
    return "".join(out)


def money_extra(data, today, ol):
    """お金タブの下に畳んでおく、くわしい中身（開いたときだけ見える）。"""
    out = []
    qs = money_questions(data, today, ol)
    if len(qs) > 1:
        out.append("<details><summary>ほかに教えてほしいこと</summary><ul>" + "".join(f"<li>{esc(q)}</li>" for q in qs[1:]) + "</ul></details>")
    pl = crop_pl(data)
    if pl:
        rows = []
        for k, x in pl.items():
            net = x["in"] - x["out"]
            rows.append([k, fmt(x["in"]), fmt(x["out"]), Raw(tag("red" if net < 0 else "green", fmt(net)))])
        out.append("<details><summary>作物ごとの損益</summary>"
                   + table(["作物", "入金", "出金", "差し引き"], rows, num_cols=(1, 2, 3))
                   + '<p class="muted">借入れ・返済の元金・カードの支払い・農業以外は除いています。「共通」はどの作物にも分けていない経費です。</p></details>')
    return "".join(out)


def change_panel(data, today):
    out = []
    alerts = [d for d in data.get("diary", []) if d.get("alert")]
    overdue = overdue_orders(data, today)
    if alerts or overdue:
        items = [f'<li>{tag("red", d.get("date"))} {esc(d.get("alert"))}（対処は経営者・指導員に確かめる）</li>' for d in alerts[-5:]]
        items += [f'<li>{tag("red", "入金の遅れ")} 期日 {esc(o.get("due_date"))} を過ぎても入金が確かめられていない注文 {esc(o.get("id"))}（{fmt(order_amount(o))}円）</li>' for o in overdue]
        out.append(signal("red", f"すぐに見てほしいことが{len(items)}件あります", "下の一覧を見てください"))
        out.append("<h2>すぐに見てほしいこと</h2><ul>" + "".join(items) + "</ul>")
    out.append("<h2>前回からの変化</h2>")
    hist = data.get("history") or []
    if hist:
        last = hist[-1]
        if last.get("note"):
            out.append(f'<p class="kv"><b>{esc(last.get("at"))}</b>{esc(last.get("note"))}</p>')
        changes = last.get("changes") or []
        if changes:
            lis = []
            for ch in changes:
                lv = {"good": "green", "bad": "red"}.get(ch.get("mark"))
                lis.append(f'<li>{tag(lv, LEVELS[lv][0]) + " " if lv else ""}{esc(ch.get("text"))}</li>')
            out.append("<ul>" + "".join(lis) + "</ul>")
        elif len(hist) > 1:
            out.append('<p class="muted">前回から数字の変化はありません。</p>')
        else:
            out.append('<p class="muted">初めての記録です。次の更新から、前回との違いをここに出します。</p>')
    else:
        out.append('<p class="muted">まだ更新の記録がありません。</p>')
    if data.get("next_actions"):
        out.append("<h2>次の一歩</h2><ul>" + "".join(f"<li>{esc(x)}</li>" for x in data["next_actions"]) + "</ul>")
    if data.get("next_data"):
        out.append("<h2>次に集める数字</h2><ul>" + "".join(f"<li>{esc(x)}</li>" for x in data["next_data"]) + "</ul>")
    return "".join(out)


def farm_panel(data):
    farm = data["farm"]
    out = ["<h2>作物</h2>"]
    rows = []
    for c in data["crops"]:
        ar = crop_area_a(data, c)
        rows.append([c.get("name"), crop_cycle(c) or "未記入", (fmt(ar) + " a") if ar is not None else "—", c.get("unit"),
                     c.get("quality") or "", "する" if c.get("storage") else "", c.get("note") or ""])
    out.append(table(["作物", "作期の数え方", "面積", "収穫量の単位", "品質の見方", "貯蔵して売る", "メモ"], rows, num_cols=(2,)))
    people = "、".join(f"{x.get('role')} {x.get('count')}人" for x in farm.get("people", []))
    channels = "、".join(f"{x.get('name')}" + (f" {x.get('share_pct')}%" if x.get("share_pct") is not None else "") for x in farm.get("sales_channels", []))
    out.append("<h2>人と売り先</h2>")
    out.append(f'<p class="kv"><b>働く人</b>{esc(people or "未記入")}</p><p class="kv"><b>売り先</b>{esc(channels or "未記入")}</p>'
               f'<p class="kv"><b>経営の形</b>{esc(farm.get("form") or "未記入")}・インボイス {esc(farm.get("invoice") or "未記入")}</p>')
    if farm.get("main_trouble") or farm.get("goal_3y"):
        out.append("<h2>困りごとと3年後</h2>")
        if farm.get("main_trouble"):
            out.append(f'<p class="kv"><b>いちばんの困りごと</b>{esc(farm.get("main_trouble"))}</p>')
        if farm.get("goal_3y"):
            out.append(f'<p class="kv"><b>3年後の姿</b>{esc(farm.get("goal_3y"))}</p>')
    return "".join(out)


def genba_panel(data):
    out = ["<h2>現場力（5点満点）</h2>"]
    kpi = data.get("kpi") or {}
    if any(num((kpi.get(k) or {}).get("score")) is not None for k in KPI_NAMES):
        rows = []
        for k in KPI_NAMES:
            x = kpi.get(k) or {}
            sc = num(x.get("score"))
            if sc is None:
                rows.append(f'<span class="dot"></span><p><b>{esc(k)}</b> まだ</p>')
            else:
                lv = kpi_level(sc)
                rows.append(f'<span class="dot {lv}"></span><p><b>{esc(k)}</b> {tag(lv, f"{fmt(sc)}点")}</p>')
            if x.get("why"):
                rows.append(f'<small>{esc(x.get("why"))}</small>')
        out.append('<div class="kpi">' + "".join(rows) + "</div>")
        out.append('<p class="muted">赤＝2点以下・黄＝3点・緑＝4点以上</p>')
    else:
        out.append('<p class="muted">4つの指標の見立ては、まだです。</p>')
    summ = harvest_summary(data)
    if summ:
        out.append("<h2>10aあたりの収穫量と畑ごとの量</h2>")
        for c in data["crops"]:
            rc = [r for r in summ if r["crop"] is c]
            if not rc:
                continue
            unit = c.get("unit", "")
            out.append(f"<h3>{esc(c.get('name'))}</h3>")
            per = [(r["season"], round(r["per10a"], 1)) for r in rc if r["per10a"] is not None]
            if per:
                tg = {r["season"]: round(r["target10a"], 1) for r in rc if r["target10a"] is not None}
                out.append(bars(per, f"{unit}/10a", targets=tg))
            last = latest_season(data, c.get("id"))
            fh = field_harvests(data, c.get("id"), last)
            if len(fh) > 1:
                out.append(f'<p class="muted">{esc(last)} の畑ごと</p>')
                out.append(bars(sorted(fh.items(), key=lambda x: -x[1]), unit, color=OTHER_IN))
    if data.get("issues"):
        out.append("<h2>原因の見立て（6つの課題）</h2>")
        out.append(table(["課題", "どんな状態か", "根拠"], [[i.get("category"), i.get("text"), i.get("evidence", "")] for i in data["issues"]]))
    return "".join(out)


def work_panel(data):
    crops = crop_by_id(data)
    tasks = data.get("tasks") or []
    out = ["<h2>業務と任せる計画</h2>"]
    if tasks:
        now_n = sum(1 for t in tasks if (t.get("now") or {}).get(OWNER_ROLE) == "●")
        fut_n = sum(1 for t in tasks if (t.get("future") or {}).get(OWNER_ROLE) == "●")
        head_only_n = sum(1 for t in tasks if t.get("head_only"))
        out.append(f'<p>作業 {len(tasks)} 件のうち、経営者が主担当の作業</p>')
        out.append(bars([("今", now_n), ("2年後（計画）", fut_n)], "件"))
        if head_only_n:
            out.append(f'<p>{tag("yellow", "注意")} 基準が書けていない「経営者の頭の中の仕事」が {head_only_n} 件あります</p>')
        rows = []
        for t in tasks:
            crop = crops.get(t.get("crop_id"), {}).get("name", "")
            def who(d):
                return "、".join(f"{r}{x}" for r, x in (d or {}).items() if x)
            goal = t.get("goal") or {}
            g = f"{goal.get('type', '')}：{goal.get('text', '')}" if goal.get("text") else ("（頭の中の仕事）" if t.get("head_only") else "")
            rows.append([t.get("name", ""), crop, t.get("period", ""), who(t.get("now")), who(t.get("future")), g, (t.get("ai") or {}).get("class", "")])
        out.append(table(["作業", "作物", "時期", "今の担当", "2年後", "行動目標", "振り分け"], rows))
        out.append('<p class="muted">●は主担当、○は手伝い。</p>')
    else:
        out.append('<p class="muted">業務の棚卸しは、まだです。</p>')
    fs = data.get("first_step") or {}
    if fs.get("name"):
        out.append(f"<h2>最初の一歩</h2><p><b>{esc(fs.get('name'))}</b></p>")
        rows = [[k, fmt(num((x or {}).get("before"))), fmt(num((x or {}).get("after")))] for k, x in (fs.get("measure") or {}).items()]
        out.append(table(["測るもの", "始める前", "始めた後"], rows, num_cols=(1, 2)))
    return "".join(out)


def tax_panel(data, today):
    out = []
    up = upcoming_deadlines(data, today)[:8]
    if up:
        d0 = up[0]
        days0 = (parse_date(d0.get("date")) - today).days
        lv = tax_level(days0)
        out.append(signal(lv, f"次の期限は{d0.get('name')}（あと{days0}日）", f"{d0.get('date')}まで。{d0.get('note') or ''}".strip()))
        out.append("<h2>税金の期限</h2>")
        rows = []
        for d in up:
            days = (parse_date(d.get("date")) - today).days
            rows.append([d.get("name"), d.get("date"), Raw(tag(tax_level(days), f"あと{days}日")), d.get("note", "")])
        out.append(table(["期限", "日付（目安）", "残り", "メモ"], rows))
        out.append('<p class="muted">赤＝14日以内・黄＝45日以内・緑＝それより先。期限は一般的な目安です。税理士・JA・税務署に確かめてください。</p>')
    else:
        out.append('<p class="muted">期限の一覧はまだありません。</p>')
    if data["tax"]["points"]:
        out.append("<h2>税理士・JAに聞くこと</h2>")
        out.append(table(["何があったか", "何を聞くか", "いつまでに"], [[x.get("what"), x.get("ask"), x.get("by", "")] for x in data["tax"]["points"]]))
    return "".join(out)


def customer_panel(data, today):
    if not data["customers"]:
        return '<p class="muted">顧客の記録はまだありません。</p>'
    year = today.year
    rows, sales, late = [], [], 0
    for c in data["customers"]:
        os_ = [o for o in data["orders"] if o.get("customer_id") == c.get("id") and parse_date(o.get("date")) and parse_date(o.get("date")).year == year and o.get("status") != "取消"]
        amt = sum(order_amount(o) or 0 for o in os_)
        nc = parse_date(c.get("next_contact"))
        mark = c.get("next_contact", "")
        if nc and nc < today:
            late += 1
            mark = Raw(tag("yellow", f"{c.get('next_contact')}（過ぎています）"))
        rows.append([c.get("name"), c.get("channel", ""), fmt(amt), len(os_), c.get("last_order", ""), c.get("last_contact", ""), mark])
        sales.append((c.get("name"), amt))
    out = []
    if late:
        out.append(signal("yellow", f"声をかける時期を過ぎたお客さんが{late}人います", "下の表の「次に声をかける時期」を見てください"))
    out.append(f"<h2>{year}年の注文額（多い順）</h2>")
    out.append(bars(sorted(sales, key=lambda x: -x[1])[:10], "円"))
    out.append("<h2>お客さんの一覧</h2>")
    out.append(table(["お客さん", "売り先", f"{year}年の注文額", "注文回数", "最後の注文", "最後の連絡", "次に声をかける時期"], rows, num_cols=(2, 3)))
    return "".join(out)


def order_panel(data, today):
    crops = crop_by_id(data)
    out = []
    if data["orders"]:
        od = overdue_orders(data, today)
        if od:
            out.append(signal("red", f"入金が遅れている注文が{len(od)}件あります", "お客さんに確かめてください"))
        out.append("<h2>注文の状態</h2>")
        out.append(bars([(st_, sum(1 for o in data["orders"] if o.get("status") == st_)) for st_ in ORDER_STATUSES if st_ != "取消"], "件"))
        names = {c.get("id"): c.get("name") for c in data["customers"]}
        open_orders = sorted([o for o in data["orders"] if o.get("status") in ("受付", "出荷待ち", "出荷済", "請求済")],
                             key=lambda o: o.get("ship_date") or o.get("date") or "")
        rows = []
        for o in open_orders:
            items = "、".join(f"{crops.get(i.get('crop_id'), {}).get('name', i.get('crop_id'))} {fmt(num(i.get('qty')))}{i.get('unit', '')}" for i in o.get("items", []))
            stv = o.get("status")
            if o in od:
                stv = Raw(tag("red", f"{stv}・入金の遅れ"))
            elif stv in ("受付", "出荷待ち") and parse_date(o.get("ship_date")) and parse_date(o.get("ship_date")) < today:
                stv = Raw(tag("yellow", f"{stv}・出荷日を過ぎています"))
            rows.append([o.get("id"), names.get(o.get("customer_id"), o.get("customer_id")), items, o.get("ship_date", ""), stv, fmt(order_amount(o)), o.get("channel", "")])
        out.append("<h2>終わっていない注文</h2>")
        out.append(table(["番号", "お客さん", "品物", "出荷日", "状態", "金額", "受け方"], rows, num_cols=(5,)))
    else:
        out.append('<p class="muted">注文の記録はまだありません。</p>')
    if data.get("inventory"):
        out.append("<h2>在庫</h2>")
        out.append(table(["作物", "数量", "記録日"], [[crops.get(i.get("crop_id"), {}).get("name", i.get("crop_id")), f"{fmt(num(i.get('qty')))} {i.get('unit', '')}", i.get("date", "")] for i in data["inventory"]]))
    return "".join(out)


def ai_panel(data):
    if not data["ai_plan"]:
        return '<p class="muted">AIでの省力化の提案は、まだです。</p>'
    out = ["<h2>AIに任せることの進み</h2>"]
    out.append(bars([(st_, sum(1 for x in data["ai_plan"] if x.get("status") == st_)) for st_ in AI_STATUSES], "件"))
    saved = sum(num(x.get("hours_saved_month")) or 0 for x in data["ai_plan"])
    if saved:
        out.append(f'<p>減った時間の合計：<b>月 {fmt(saved)} 時間</b></p>')
    rows = []
    for x in data["ai_plan"]:
        hs = num(x.get("hours_saved_month"))
        rows.append([x.get("name"), x.get("area", ""), x.get("status"), {1: "今日から", 2: "少し準備", 3: "導入が必要"}.get(num(x.get("ease")), "—"),
                     f"{fmt(hs)} 時間" if hs is not None else "未測定", x.get("cost", ""), x.get("measure", "")])
    out.append("<h2>一覧</h2>")
    out.append(table(["AIに任せること", "分野", "状態", "始めやすさ", "減った時間（月）", "かかるお金", "測り方"], rows))
    return "".join(out)


def render_html(data, today):
    farm = data["farm"]
    title = f"{farm.get('name') or '農園'}の経営ダッシュボード"
    dash = data.get("dashboard") or {}
    updated = dash.get("updated") or today.isoformat()
    ol = cash_outlook(data, today)
    tabs = [
        ("money", "お金", money_status(ol)[0], money_panel(data, today, ol) + money_extra(data, today, ol)),
        ("crop", "収量", crop_overall(crop_rows(data))[0], crop_panel(data)),
        ("change", "変化", change_status(data, today), change_panel(data, today)),
        ("farm", "農園", None, farm_panel(data)),
        ("genba", "現場力", kpi_status(data), genba_panel(data)),
        ("work", "業務", None, work_panel(data)),
        ("tax", "税金", tax_status(data, today), tax_panel(data, today)),
        ("cust", "顧客", customer_status(data, today), customer_panel(data, today)),
        ("order", "注文", order_status(data, today), order_panel(data, today)),
        ("ai", "AI", None, ai_panel(data)),
    ]
    sel = ",".join(f"#t-{k}:checked ~ .p-{k}" for k, *_ in tabs) + " { display: block; }"
    sel += ",".join(f"#t-{k}:checked ~ nav label[for=t-{k}]" for k, *_ in tabs) + " { color: var(--ink); border-bottom-color: var(--ink); }"
    sel += ",".join(f"#t-{k}:focus-visible ~ nav label[for=t-{k}]" for k, *_ in tabs) + " { outline: 2px solid var(--ink); outline-offset: -2px; }"
    inputs = "".join(f'<input type="radio" name="tab" id="t-{k}"{" checked" if i == 0 else ""} aria-label="{lab}">' for i, (k, lab, *_r) in enumerate(tabs))
    labels = "".join(f'<label for="t-{k}">' + (f'<span class="dot {lv}" aria-label="{LEVELS[lv][0]}"></span>' if lv else "") + f"{lab}</label>"
                     for k, lab, lv, _ in tabs)
    panels = "".join(f'<section class="panel p-{k}">{body}</section>' for k, _, _, body in tabs)
    sheet = dash.get("sheet_url") or ""
    foot = (f'同じ中身の表は<a href="{esc(sheet)}">スプレッドシート</a>にもあります。' if sheet else "")
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    return (
        "<!DOCTYPE html>\n<html lang=\"ja\"><head><meta charset=\"utf-8\">"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
        f"<title>{esc(title)}</title>"
        "<meta name=\"claude:search\" content=\"農園の経営ダッシュボード。お金・収量・変化・農園・現場力・業務・税金・顧客・注文・AIのタブで切り替える。状態は赤（危ない）・黄（注意）・緑（問題なし）の信号で示す。お金のタブには月末の残高の見込み、お金が足りなくなる月と月あたりの減り方、売上と経費がある。\">"
        f"<style>{CSS}{sel}</style></head><body>"
        f"<header><div class=\"wrap\"><h1>{esc(farm.get('name') or '農園')}</h1><p>経営ダッシュボード・最終更新 {esc(updated)}</p></div></header>"
        f'<main class="wrap tabs">{inputs}<nav aria-label="タブ">{labels}</nav>{panels}</main>'
        f'<footer class="wrap">{foot}赤＝危ない・黄＝注意・緑＝問題なし。農業AI（松本メソッドに沿った助言）</footer>'
        f"<script type=\"application/json\" id=\"{DATA_ID}\">{payload}</script></body></html>\n"
    )


# ---------- スプレッドシート（くわしい表） ----------

def v(x):
    """スプレッドシートのセルに入れる値（数は数のまま、空は空文字）。"""
    if x is None:
        return ""
    if isinstance(x, (int, float, str, bool)):
        return x
    if isinstance(x, (list, tuple)):
        return "・".join(str(i) for i in x)
    if isinstance(x, dict):
        return "、".join(f"{k}{i}" for k, i in x.items())
    return str(x)


def sheet_tables(data, today):
    """ダッシュボードに出さない中身を、シートごとの表にする。[(シート名, [行...])]。1行目は見出し。"""
    farm = data["farm"]
    crops = crop_by_id(data)
    fields = {f.get("id"): f.get("name") for f in data["fields"]}
    cname = lambda i: (crops.get(i) or {}).get("name", "") if i else ""
    ol = cash_outlook(data, today)
    hist = data.get("history") or []
    t = []

    rows = [["項目", "中身"],
            ["農園の名前", farm.get("name")], ["経営の形", farm.get("form")], ["インボイス", farm.get("invoice")],
            ["働く人", "、".join(f"{x.get('role')}{x.get('count')}人" for x in farm.get("people") or [])],
            ["売り先", "、".join(f"{x.get('name')} {x.get('share_pct')}%" for x in farm.get("sales_channels") or [])],
            ["いちばんの困りごと", farm.get("main_trouble")], ["3年後の姿", farm.get("goal_3y")],
            ["最終更新", (data.get("dashboard") or {}).get("updated")], ["", ""]]
    ms = money_status(ol)
    rows.append(["お金の状態", f"{LEVELS[ms[0]][0]}：{ms[1]}（{ms[2]}）"])
    for c, _, lv, why, _, _, _ in crop_rows(data):
        rows.append([f"収量の状態（{c.get('name')}）", f"{LEVELS[lv][0]}：{why}"])
    for d in [d for d in data["diary"] if d.get("alert")][-5:]:
        rows.append(["すぐ見てほしいこと", f"{d.get('date')} {d.get('alert')}（対処は経営者・指導員に確かめる）"])
    for o in data["orders"]:
        due = parse_date(o.get("due_date"))
        if o.get("status") == "請求済" and due and due < today:
            rows.append(["すぐ見てほしいこと", f"注文 {o.get('id')}：期日 {o.get('due_date')} を過ぎても入金が確かめられていない（{fmt(order_amount(o))}円）"])
    rows += [["次の一歩", x] for x in data.get("next_actions") or []]
    rows += [["次に集める数字", x] for x in data.get("next_data") or []]
    rows += [["農家さんに聞くこと（お金）", x] for x in money_questions(data, today, ol)]
    hr = data.get("hearing") or {}
    rows += [["聞き終えたこと", v(hr.get("done"))], ["飛ばしたこと", v(hr.get("skipped"))], ["次に聞くこと", hr.get("next_question")]]
    t.append(("概要", rows))

    t.append(("前回からの変化", [["日時", "要約", "変わった数字"]] +
              [[h.get("at"), h.get("note"), " / ".join(c.get("text", "") for c in h.get("changes") or [])] for h in reversed(hist)]))

    rows = [["月", "区分", "売上", "補助金など", "経費", "入金（全部）", "出金（全部）", "月末の残高", "根拠"]]
    for r in ol["months"]:
        rows.append([r["month"], "実績" if r["k"] <= 0 else r["kind"], v(r.get("sales")), v(r.get("other")), v(r.get("expense")),
                     v(r.get("in")), v(r.get("out")), v(r.get("bal")), r.get("bal_note", "") if r["k"] <= 0 else r.get("basis", "")])
    t.append(("お金の見通し", rows))

    t.append(("入出金", [["日付", "区分", "金額", "科目", "相手", "作物", "メモ", "出どころ"]] +
              [[e.get("date"), e.get("kind"), v(num(e.get("amount"))), e.get("category"), e.get("partner"), cname(e.get("crop_id")), e.get("memo"), e.get("source")]
               for e in sorted(data["money"]["entries"], key=lambda e: e.get("date") or "", reverse=True)]))

    t.append(("作物ごとの損益", [["作物", "入金", "出金", "差し引き"]] +
              [[k, x["in"], x["out"], x["in"] - x["out"]] for k, x in crop_pl(data).items()]))

    rows = [["作物", "作期", "収穫量", "単位", "面積(a)", "10aあたり", "10aあたりの目標"]]
    for r in harvest_summary(data):
        c = r["crop"]
        rows.append([c.get("name"), r["season"], r["qty"], c.get("unit"), v(r["area_a"]),
                     round(r["per10a"], 1) if r["per10a"] is not None else "", v(r["target10a"])])
    rows += [[""], ["日付", "畑", "作物", "作期", "数量", "単位", "品質", "メモ"]]
    rows += [[h.get("date"), fields.get(h.get("field_id"), h.get("field_id") or ""), cname(h.get("crop_id")), h.get("season"),
              v(num(h.get("qty"))), h.get("unit") or (crops.get(h.get("crop_id")) or {}).get("unit", ""), v(h.get("grade")), h.get("note")]
             for h in sorted(data["harvests"], key=lambda h: h.get("date") or "", reverse=True)]
    t.append(("収穫", rows))

    t.append(("作業日誌", [["日付", "畑", "作物", "作業", "人", "時間", "メモ", "すぐ見てほしいこと"]] +
              [[d.get("date"), fields.get(d.get("field_id"), d.get("field_id") or ""), cname(d.get("crop_id")), d.get("work"), d.get("people"),
                v(d.get("hours")), d.get("note"), d.get("alert")] for d in sorted(data["diary"], key=lambda d: d.get("date") or "", reverse=True)]))

    rows = [["4つの指標", "点（1〜5）", "根拠"]] + [[k, v((data["kpi"].get(k) or {}).get("score")), (data["kpi"].get(k) or {}).get("why")] for k in KPI_NAMES]
    rows += [[""], ["原因（6つの課題）", "どんな状態か", "根拠"]] + [[i.get("category"), i.get("text"), i.get("evidence")] for i in data["issues"]]
    t.append(("現場力と原因", rows))

    t.append(("業務と任せる計画", [["作物", "時期", "作業", "今の担当", "2年後の担当", "行動目標の種類", "行動目標", "頭の中の仕事", "振り分け"]] +
              [[cname(x.get("crop_id")), x.get("period"), x.get("name"), v(x.get("now")), v(x.get("future")),
                (x.get("goal") or {}).get("type", ""), (x.get("goal") or {}).get("text", ""), "はい" if x.get("head_only") else "",
                (x.get("ai") or {}).get("class", "")] for x in data["tasks"]]))

    rows = [["AIに任せること", "分野", "状態", "始めやすさ(1〜3)", "今の時間(月)", "減った時間(月)", "かかるお金", "測り方"]]
    rows += [[a.get("name"), a.get("area"), a.get("status"), v(a.get("ease")), v(a.get("hours_now_month")), v(a.get("hours_saved_month")), a.get("cost"), a.get("measure")]
             for a in data["ai_plan"]]
    fs = data.get("first_step") or {}
    if fs:
        rows += [[""], ["最初の一歩", fs.get("name")], ["測るもの", "始める前", "始めた後"]]
        rows += [[k, v(m.get("before")), v(m.get("after"))] for k, m in (fs.get("measure") or {}).items()]
    t.append(("AIでの省力化", rows))

    rows = [["日付（目安）", "期限", "メモ", "済み"]] + [[d.get("date"), d.get("name"), d.get("note"), "済" if d.get("done") else ""]
                                                       for d in sorted(data["tax"]["deadlines"], key=lambda d: d.get("date") or "")]
    rows += [[""], ["税理士・JAに聞くこと", "聞くこと", "いつまでに"]] + [[x.get("what"), x.get("ask"), x.get("by")] for x in data["tax"]["points"]]
    rows += [[""], ["長く使う物の買い物", "日付", "金額", "メモ"]] + [[x.get("name"), x.get("date"), v(num(x.get("amount"))), x.get("note")] for x in data["tax"]["assets"]]
    t.append(("税金", rows))

    t.append(("顧客", [["名前", "売り先", "いつもの間隔(日)", "最後の注文", "最後の連絡", "次に声をかける日", "メモ"]] +
              [[c.get("name"), c.get("channel"), v(c.get("interval_days")), c.get("last_order"), c.get("last_contact"), c.get("next_contact"), c.get("note")]
               for c in data["customers"]]))
    cust = {c.get("id"): c.get("name") for c in data["customers"]}
    t.append(("注文", [["番号", "受けた日", "お客さん", "受け方", "品物", "出荷日", "届け方", "状態", "支払い期日", "金額"]] +
              [[o.get("id"), o.get("date"), cust.get(o.get("customer_id"), o.get("customer_id")), o.get("channel"),
                "、".join(f"{cname(i.get('crop_id'))}{fmt(num(i.get('qty')))}{i.get('unit', '')}" for i in o.get("items") or []),
                o.get("ship_date"), o.get("delivery"), o.get("status"), o.get("due_date"), v(order_amount(o))]
               for o in sorted(data["orders"], key=lambda o: o.get("date") or "", reverse=True)]))
    t.append(("在庫", [["作物", "数量", "単位", "日付"]] + [[cname(i.get("crop_id")), v(num(i.get("qty"))), i.get("unit"), i.get("date")] for i in data["inventory"]]))
    return [(name, [[v(c) for c in row] for row in rows]) for name, rows in t]


# ---------- 税の期限 ----------

def last_day(y, m):
    if m == 12:
        return dt.date(y, 12, 31)
    return dt.date(y, m + 1, 1) - dt.timedelta(days=1)


def add_months(y, m, k):
    t = (y * 12 + (m - 1)) + k
    return t // 12, t % 12 + 1


def tax_calendar(data, year):
    farm = data["farm"]
    form = farm.get("form") or "不明"
    emp = bool(farm.get("employees"))
    items = []

    def add(d, name, note=""):
        items.append({"date": d.isoformat(), "name": name, "note": note, "auto": True, "done": False})

    add(dt.date(year, 1, 31), "償却資産の申告（市町村）", "農機や設備を持っている場合")
    if emp:
        add(dt.date(year, 1, 20), "源泉所得税の納付（7〜12月分）", "半年まとめて納める特例を使っている場合")
        add(dt.date(year, 1, 31), "法定調書・給与支払報告書の提出", "人を雇っている場合")
        add(dt.date(year, 7, 10), "源泉所得税の納付（1〜6月分）", "半年まとめて納める特例を使っている場合")
        add(dt.date(year, 12, 1), "年末調整の準備", "12月の給料の支払いまでに")
    if form.startswith("個人") or form == "不明":
        add(dt.date(year, 3, 15), "所得税の確定申告（前の年の分）", "2月中旬から受付。土日なら翌の平日")
        add(dt.date(year, 3, 31), "消費税の確定申告（前の年の分）", "消費税を納める事業者の場合")
        add(dt.date(year, 7, 31), "所得税の予定納税（第1期）", "前の年の税額が一定以上の場合に通知が届く")
        add(dt.date(year, 11, 30), "所得税の予定納税（第2期）", "前の年の税額が一定以上の場合に通知が届く")
        if form == "個人(白色)":
            add(dt.date(year, 3, 15), "青色申告の承認申請（この年から青色にする場合）", "出す時期の決まりを税務署に確かめる")
    if form == "法人" or form == "不明":
        fm = int(farm.get("fiscal_month") or 12)
        for y in (year - 1, year):
            ey, em = add_months(y, fm, 2)
            if ey == year:
                add(last_day(ey, em), f"法人の決算の申告と納付（{y}年{fm}月決算）", "法人税・消費税・住民税・事業税。延長の届けがある場合は別")
            my, mm = add_months(y, fm, 8)
            if my == year:
                add(last_day(my, mm), f"法人の中間申告（{y + (1 if fm < 12 else 0)}年{fm}月期の途中）", "前の年の税額が一定以上の場合")
    return items


# ---------- コマンド ----------

def cmd_init(a):
    if os.path.exists(a.data):
        print(f"すでにあります：{a.data}（上書きしません）")
        return 1
    save(a.data, empty_data(a.name or ""))
    print(f"作りました：{a.data}")
    return 0


def print_questions(data, today):
    qs = money_questions(data, today)
    if qs:
        print("農家さんに聞くこと（お金の見通し。1回に1つずつ聞く）：")
        for q in qs:
            print(" - " + q)


def cmd_check(a):
    data = load(a.data)
    today = parse_date(a.today) or dt.date.today()
    probs = check(data)
    if probs:
        print("直すところがあります：")
        for p in probs:
            print(" - " + p)
    else:
        print("問題ありません。")
    print_questions(data, today)
    return 1 if probs else 0


MONEY_COLS = {"日付": "date", "区分": "kind", "金額": "amount", "科目": "category", "相手": "partner",
              "作物": "crop", "メモ": "memo", "出どころ": "source"}


def cmd_import_money(a):
    data = load(a.data)
    crops_by_name = {c.get("name"): c.get("id") for c in data["crops"]}
    crop_ids = {c.get("id") for c in data["crops"]}
    existing = {(e.get("date"), e.get("kind"), num(e.get("amount")), e.get("partner", "")) for e in data["money"]["entries"]}
    by_date_amount = {}
    for e in data["money"]["entries"]:
        by_date_amount.setdefault((e.get("date"), num(e.get("amount"))), set()).add(e.get("source", ""))
    added = skipped = 0
    warnings = []
    with open(a.csv, encoding="utf-8-sig", newline="") as f:
        for i, row in enumerate(csv.DictReader(f), start=2):
            r = {MONEY_COLS.get(k.strip(), k.strip()): (v or "").strip() for k, v in row.items() if k}
            d = parse_date(r.get("date"))
            amt = num(r.get("amount"))
            if not d or amt is None or r.get("kind") not in ("入金", "出金"):
                warnings.append(f"{i}行目：日付・区分・金額のどれかが読めないので飛ばしました")
                continue
            crop = r.get("crop", "")
            crop_id = crops_by_name.get(crop, crop if crop in crop_ids else "")
            if crop and not crop_id:
                warnings.append(f"{i}行目：作物「{crop}」が作物の一覧にないので、作物は空にしました")
            key = (d.isoformat(), r["kind"], amt, r.get("partner", ""))
            if key in existing:
                skipped += 1
                continue
            other = by_date_amount.get((d.isoformat(), amt), set()) - {r.get("source", "")}
            if other:
                warnings.append(f"{i}行目：{d} {fmt(amt)}円は、別の出どころ（{'・'.join(sorted(other))}）にも同じ日・同じ金額があります。二重でないか確かめてください")
            e = {"date": d.isoformat(), "kind": r["kind"], "amount": amt, "category": r.get("category", ""),
                 "partner": r.get("partner", ""), "crop_id": crop_id, "memo": r.get("memo", ""), "source": r.get("source", "")}
            data["money"]["entries"].append(e)
            existing.add(key)
            by_date_amount.setdefault((d.isoformat(), amt), set()).add(e["source"])
            added += 1
    data["money"]["entries"].sort(key=lambda e: e.get("date") or "")
    save(a.data, data)
    print(f"取り込み：{added}件を足し、{skipped}件は同じ行がすでにあったので飛ばしました。")
    for w in warnings:
        print(" - " + w)
    return 0


def cmd_tax_calendar(a):
    data = load(a.data)
    today = parse_date(a.today) or dt.date.today()
    years = [a.year] if a.year else [today.year, today.year + 1]
    keep = [d for d in data["tax"]["deadlines"] if not d.get("auto")]
    done = {(d.get("date"), d.get("name")) for d in data["tax"]["deadlines"] if d.get("auto") and d.get("done")}
    new = []
    for y in years:
        for it in tax_calendar(data, y):
            if (it["date"], it["name"]) in done:
                it["done"] = True
            new.append(it)
    data["tax"]["deadlines"] = sorted(keep + new, key=lambda d: d.get("date") or "")
    save(a.data, data)
    print(f"期限の目安を {len(new)} 件入れました（{'・'.join(str(y) for y in years)}年）。手で足した期限はそのままです。")
    return 0


def write_html(data, out, today):
    with open(out, "w", encoding="utf-8") as f:
        f.write(render_html(data, today))
    print(f"ダッシュボード：{out}")


def default_out(data_path):
    return os.path.join(os.path.dirname(os.path.abspath(data_path)), "dashboard.html")


def cmd_update(a):
    data = load(a.data)
    today = parse_date(a.today) or dt.date.today()
    probs = check(data)
    for p in probs:
        print("注意：" + p)
    cur = compute_metrics(data, today)
    prev = data["history"][-1]["metrics"] if data["history"] else None
    changes = []
    for k, p, c, mark in diff_metrics(prev, cur):
        if prev is None:
            break
        unit = (c or p).get("unit", "")
        if mark == "new":
            text = f"{k}：{fmt(c['v'])} {unit}（新しく記録）"
            mark = "new"
        elif mark == "gone":
            text = f"{k}：記録がなくなりました"
        else:
            d = c["v"] - p["v"]
            text = f"{k}：{fmt(p['v'])} → {fmt(c['v'])} {unit}（{'+' if d > 0 else ''}{fmt(d)}）"
        changes.append({"text": text, "mark": mark})
    now = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    data["history"].append({"at": now, "note": a.note or "", "metrics": cur, "changes": changes})
    data["history"] = data["history"][-60:]
    data.setdefault("dashboard", {})["updated"] = now
    save(a.data, data)
    write_html(data, a.out or default_out(a.data), today)
    if changes:
        print("前回からの変化：")
        for ch in changes:
            print(" - " + ch["text"])
    print_questions(data, today)
    return 0


def cmd_render(a):
    data = load(a.data)
    today = parse_date(a.today) or dt.date.today()
    write_html(data, a.out or default_out(a.data), today)
    return 0


def cmd_sheets(a):
    data = load(a.data)
    today = parse_date(a.today) or dt.date.today()
    tables = sheet_tables(data, today)
    if a.csv_dir:
        os.makedirs(a.csv_dir, exist_ok=True)
        for name, rows in tables:
            with open(os.path.join(a.csv_dir, f"{name}.csv"), "w", encoding="utf-8-sig", newline="") as f:
                csv.writer(f).writerows(rows)
        print(f"表を {len(tables)} 個のCSVにしました：{a.csv_dir}")
    out = a.out or os.path.join(os.path.dirname(os.path.abspath(a.data)), "sheets.json")
    title = f"{data['farm'].get('name') or '農園'}の農業AI台帳"
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"title": title, "sheets": [{"name": n, "rows": r} for n, r in tables]}, f, ensure_ascii=False, indent=1)
    print(f"スプレッドシートに書く表：{out}（{len(tables)}シート：{'・'.join(n for n, _ in tables)}）")
    return 0


def cmd_extract(a):
    with open(a.html, encoding="utf-8") as f:
        text = f.read()
    m = re.search(r'<script type="application/json" id="' + DATA_ID + r'">(.*?)</script>', text, re.S)
    if not m:
        print("このページには農業AIのデータが入っていません。")
        return 1
    data = json.loads(m.group(1).replace("<\\/", "</"))
    if a.out:
        if os.path.exists(a.out) and not a.force:
            print(f"すでにあります：{a.out}（上書きするときは --force）")
            return 1
        save(a.out, data)
        print(f"データを取り出しました：{a.out}")
    else:
        json.dump(data, sys.stdout, ensure_ascii=False, indent=2)
        print()
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(description="農業AI：農園のデータとダッシュボード")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("init"); s.add_argument("data"); s.add_argument("--name"); s.set_defaults(f=cmd_init)
    s = sub.add_parser("check"); s.add_argument("data"); s.add_argument("--today"); s.set_defaults(f=cmd_check)
    s = sub.add_parser("import-money"); s.add_argument("data"); s.add_argument("csv"); s.set_defaults(f=cmd_import_money)
    s = sub.add_parser("tax-calendar"); s.add_argument("data"); s.add_argument("--year", type=int); s.add_argument("--today"); s.set_defaults(f=cmd_tax_calendar)
    s = sub.add_parser("update"); s.add_argument("data"); s.add_argument("--note"); s.add_argument("--out"); s.add_argument("--today"); s.set_defaults(f=cmd_update)
    s = sub.add_parser("render"); s.add_argument("data"); s.add_argument("--out"); s.add_argument("--today"); s.set_defaults(f=cmd_render)
    s = sub.add_parser("sheets"); s.add_argument("data"); s.add_argument("--out"); s.add_argument("--csv-dir"); s.add_argument("--today"); s.set_defaults(f=cmd_sheets)
    s = sub.add_parser("extract"); s.add_argument("html"); s.add_argument("--out"); s.add_argument("--force", action="store_true"); s.set_defaults(f=cmd_extract)
    a = p.parse_args(argv)
    return a.f(a)


if __name__ == "__main__":
    sys.exit(main())
