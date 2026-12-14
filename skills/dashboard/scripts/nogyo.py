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

MAIN = "#2f6b45"
GOOD = "#2f6b45"
BAD = "#b3261e"
MUTED = "#6b6b6b"
IN_COLOR = "#2f6b45"
OUT_COLOR = "#c9822b"
TARGET_COLOR = "#9db8a6"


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
        "dashboard": {"artifact": "", "updated": ""},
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


# ---------- 確かめ ----------

def check(data):
    problems = []
    crop_ids = {c.get("id") for c in data["crops"]}
    for c in data["crops"]:
        if c.get("type") not in ("米", "野菜", "果実"):
            problems.append(f"作物「{c.get('name')}」の type は 米・野菜・果実 のどれかにしてください")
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


def field_harvests(data, crop_id, season):
    res = {}
    names = {f.get("id"): f.get("name") or f.get("id") for f in data["fields"]}
    for h in data["harvests"]:
        if h.get("crop_id") != crop_id:
            continue
        s = h.get("season") or (str(parse_date(h.get("date")).year) if parse_date(h.get("date")) else "不明")
        if s != season:
            continue
        key = names.get(h.get("field_id"), h.get("field_id") or "畑の指定なし")
        res[key] = res.get(key, 0) + (num(h.get("qty")) or 0)
    return res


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


def monthly_money(data):
    months = {}
    for e in data["money"]["entries"]:
        d = parse_date(e.get("date"))
        a = num(e.get("amount"))
        if not d or a is None:
            continue
        if e.get("category") == "カードの支払い":
            continue
        m = d.strftime("%Y-%m")
        months.setdefault(m, {"in": 0, "out": 0})
        months[m]["in" if e.get("kind") == "入金" else "out"] += a
    return dict(sorted(months.items()))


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


def hbar_chart(rows, unit="", color=MAIN, target_rows=None, width=640):
    """rows: [(ラベル, 値)]。値を図の中に必ず書く。target_rows: {ラベル: 目標値}"""
    rows = [(l, v) for l, v in rows if v is not None]
    if not rows:
        return '<p class="muted">記録がまだありません。</p>'
    vals = [v for _, v in rows] + [v for v in (target_rows or {}).values() if v is not None]
    mx = max(vals) or 1
    label_w, val_w, bar_h, gap = 170, 130, 22, 12
    plot_w = width - label_w - val_w
    h = len(rows) * (bar_h + gap) + gap
    parts = [f'<svg viewBox="0 0 {width} {h}" width="100%" role="img" aria-label="棒グラフ">']
    y = gap
    for label, v in rows:
        w = max(2, plot_w * v / mx)
        parts.append(f'<text x="{label_w - 8}" y="{y + bar_h * 0.7}" text-anchor="end" font-size="13" fill="currentColor">{esc(label)}</text>')
        parts.append(f'<rect x="{label_w}" y="{y}" width="{w:.1f}" height="{bar_h}" fill="{color}" rx="3"/>')
        txt = f"{fmt(v)} {unit}".strip()
        t = (target_rows or {}).get(label)
        if t is not None:
            tx = label_w + plot_w * t / mx
            parts.append(f'<line x1="{tx:.1f}" x2="{tx:.1f}" y1="{y - 3}" y2="{y + bar_h + 3}" stroke="{BAD}" stroke-width="2"/>')
            txt += f"（目標 {fmt(t)}）"
        parts.append(f'<text x="{label_w + w + 6:.1f}" y="{y + bar_h * 0.7}" font-size="13" font-weight="bold" fill="currentColor">{esc(txt)}</text>')
        y += bar_h + gap
    parts.append("</svg>")
    return "".join(parts)


def month_chart(months, width=640):
    if not months:
        return '<p class="muted">入出金の記録がまだありません。</p>'
    keys = list(months.keys())[-12:]
    mx = max(max(months[k]["in"], months[k]["out"]) for k in keys) or 1
    top, bottom, h_plot = 24, 40, 180
    n = len(keys)
    group_w = (width - 20) / n
    bw = min(26, group_w / 2.6)
    h = top + h_plot + bottom
    p = [f'<svg viewBox="0 0 {width} {h}" width="100%" role="img" aria-label="月ごとの入金と出金">']
    for i, k in enumerate(keys):
        x0 = 10 + i * group_w + group_w / 2 - bw
        for j, (key, col) in enumerate((("in", IN_COLOR), ("out", OUT_COLOR))):
            v = months[k][key]
            bh = h_plot * v / mx
            x = x0 + j * bw
            y = top + h_plot - bh
            p.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{bw - 2:.1f}" height="{bh:.1f}" fill="{col}"/>')
            label = f"{v / 10000:.1f}万" if v >= 10000 else fmt(v)
            p.append(f'<text x="{x + bw / 2 - 1:.1f}" y="{y - 4:.1f}" text-anchor="middle" font-size="10" fill="currentColor">{esc(label)}</text>')
        p.append(f'<text x="{10 + i * group_w + group_w / 2:.1f}" y="{top + h_plot + 16}" text-anchor="middle" font-size="11" fill="currentColor">{esc(k[2:].replace("-", "年") + "月")}</text>')
    p.append(f'<rect x="10" y="{h - 14}" width="10" height="10" fill="{IN_COLOR}"/><text x="24" y="{h - 5}" font-size="11" fill="currentColor">入金</text>')
    p.append(f'<rect x="70" y="{h - 14}" width="10" height="10" fill="{OUT_COLOR}"/><text x="84" y="{h - 5}" font-size="11" fill="currentColor">出金</text>')
    p.append("</svg>")
    return "".join(p)


def compare_chart(now_n, future_n, width=640):
    rows = [("今", now_n), ("2年後（計画）", future_n)]
    return hbar_chart(rows, unit="件", width=width)


# ---------- HTML ----------

CSS = f"""
:root {{ color-scheme: light dark; --bg: light-dark(#fbfbf8, #141815); --ink: light-dark(#1f2420, #e8ece8);
  --main: light-dark({MAIN}, #8fcfa3); --muted: light-dark(#5f665f, #a7b0a8); --bad: light-dark({BAD}, #ff8a80);
  --rule: light-dark(#cfd6cf, #3a443c); --head: light-dark(#eef3ee, #1f2a22); --band: light-dark({MAIN}, #1f3a29); }}
:root[data-theme=light] {{ color-scheme: light; }}
:root[data-theme=dark] {{ color-scheme: dark; }}
* {{ box-sizing: border-box; min-width: 0; }}
body {{ font: 16px/1.7 "Hiragino Sans", "Noto Sans JP", "Yu Gothic", Meiryo, sans-serif; color: var(--ink); background: var(--bg); margin: 0; overflow-x: clip; }}
header {{ background: var(--band); color: #fff; padding: 28px 18px 22px; }}
header div, main {{ max-width: 960px; margin: 0 auto; }}
header h1 {{ font-size: 30px; line-height: 1.2; margin: 0 0 6px; }}
header p {{ margin: 0; font-size: 14px; opacity: .9; }}
main {{ padding: 10px 18px 60px; }}
h2 {{ font-size: 21px; margin: 36px 0 8px; color: var(--main); }}
h3 {{ font-size: 17px; margin: 20px 0 6px; }}
p {{ margin: 6px 0; }}
svg {{ max-width: 100%; height: auto; color: var(--ink); }}
.muted {{ color: var(--muted); font-size: 13px; }}
.em, .good {{ color: var(--main); font-weight: bold; }}
.bad {{ color: var(--bad); font-weight: bold; }}
.scroll {{ overflow-x: auto; }}
table {{ border-collapse: collapse; width: 100%; margin: 6px 0 10px; font-size: 14px; }}
th, td {{ border: 1px solid var(--rule); padding: 5px 8px; text-align: left; vertical-align: top; }}
th {{ background: var(--head); }}
td.num {{ text-align: right; white-space: nowrap; }}
ul {{ margin: 4px 0 8px; padding-left: 1.3em; }}
.big {{ font-size: 26px; font-weight: bold; color: var(--main); }}
@media (max-width: 600px) {{ table {{ font-size: 13px; }} .stack thead {{ display: none; }} .stack tr {{ display: grid; padding-block: 8px; border-bottom: 1px solid var(--rule); }}
  .stack td {{ display: flow-root; border: 0; padding: 2px 0 2px 8em; text-align: start; }}
  .stack td::before {{ content: attr(data-l); float: left; width: 7.5em; margin-left: -8em; color: var(--muted); }} .stack td:empty {{ display: none; }} }}
"""


def table(headers, rows, num_cols=()):
    if not rows:
        return '<p class="muted">まだありません。</p>'
    h = "".join(f"<th>{esc(x)}</th>" for x in headers)
    body = []
    for r in rows:
        cells = []
        for i, c in enumerate(r):
            cls = ' class="num"' if i in num_cols else ""
            cells.append(f"<td{cls} data-l=\"{esc(headers[i]) if i < len(headers) else ''}\">{c if isinstance(c, Raw) else esc(c)}</td>")
        body.append("<tr>" + "".join(cells) + "</tr>")
    return f"<table class=\"stack\"><thead><tr>{h}</tr></thead><tbody>{''.join(body)}</tbody></table>"


class Raw(str):
    pass


def render_html(data, today):
    farm = data["farm"]
    crops = crop_by_id(data)
    out = []
    title = f"{farm.get('name') or '農園'}の経営ダッシュボード"
    updated = (data.get("dashboard") or {}).get("updated") or today.isoformat()
    head = (f"<header><div><h1>{esc(title)}</h1><p>最終更新 {esc(updated)}。農業AI（松本メソッドに沿った助言）が作成。"
            "数字は記録から集計したもので、見込みは記録や予定があるものだけです。</p></div></header>")

    # 前回からの変化
    out.append("<h2>前回からの変化</h2>")
    hist = data.get("history") or []
    if hist:
        last = hist[-1]
        if last.get("note"):
            out.append(f"<p><span class=\"em\">{esc(last.get('at'))}</span>　{esc(last.get('note'))}</p>")
        changes = last.get("changes") or []
        if changes:
            items = []
            for ch in changes:
                cls = {"good": "good", "bad": "bad"}.get(ch.get("mark"), "")
                items.append(f'<li><span class="{cls}">{esc(ch.get("text"))}</span></li>')
            out.append("<ul>" + "".join(items) + "</ul>")
        elif len(hist) > 1:
            out.append('<p class="muted">前回から数字の変化はありません。</p>')
        else:
            out.append('<p class="muted">初めての記録です。次の更新から、前回との違いをここに出します。</p>')
    else:
        out.append('<p class="muted">まだ更新の記録がありません。</p>')

    alerts = [d for d in data.get("diary", []) if d.get("alert")]
    overdue = []
    for o in data["orders"]:
        due = parse_date(o.get("due_date"))
        if o.get("status") == "請求済" and due and due < today:
            overdue.append(o)
    if alerts or overdue:
        out.append("<h3>すぐに見てほしいこと</h3><ul>")
        for d in alerts[-5:]:
            out.append(f'<li><span class="bad">{esc(d.get("date"))} {esc(d.get("alert"))}</span>（対処は経営者・指導員に確かめる）</li>')
        for o in overdue:
            out.append(f'<li><span class="bad">期日 {esc(o.get("due_date"))} を過ぎても入金が確かめられていない注文 {esc(o.get("id"))}（{fmt(order_amount(o))}円）</span></li>')
        out.append("</ul>")

    if data.get("next_actions"):
        out.append("<h3>次の一歩</h3><ul>" + "".join(f"<li>{esc(a)}</li>" for a in data["next_actions"]) + "</ul>")
    if data.get("next_data"):
        out.append("<h3>次に集める数字</h3><ul>" + "".join(f"<li>{esc(a)}</li>" for a in data["next_data"]) + "</ul>")

    # 農園の形
    out.append("<h2>農園の形</h2>")
    rows = []
    for c in data["crops"]:
        rows.append([c.get("name"), c.get("type"), fmt(crop_area_a(data, c)) + " a" if crop_area_a(data, c) is not None else "—", c.get("unit")])
    out.append(table(["作物", "型", "面積", "収穫量の単位"], rows, num_cols=(2,)))
    people = "、".join(f"{p.get('role')} {p.get('count')}人" for p in farm.get("people", []))
    channels = "、".join(f"{s.get('name')}" + (f" {s.get('share_pct')}%" if s.get("share_pct") is not None else "") for s in farm.get("sales_channels", []))
    out.append(f"<p>働く人：{esc(people or '未記入')}<br>売り先：{esc(channels or '未記入')}<br>経営の形：{esc(farm.get('form'))}、インボイス：{esc(farm.get('invoice'))}</p>")
    if farm.get("main_trouble"):
        out.append(f"<p>いちばんの困りごと：<span class=\"em\">{esc(farm.get('main_trouble'))}</span></p>")
    if farm.get("goal_3y"):
        out.append(f"<p>3年後の姿：{esc(farm.get('goal_3y'))}</p>")

    # 現場力
    out.append("<h2>現場力（収量・品質・効率・安定）</h2>")
    kpi_rows = []
    for k in KPI_NAMES:
        v = (data.get("kpi") or {}).get(k) or {}
        s = v.get("score")
        kpi_rows.append((k, s))
    if any(s is not None for _, s in kpi_rows):
        out.append(hbar_chart(kpi_rows, unit="点（5点満点）"))
        out.append(table(["指標", "見立ての根拠"], [[k, ((data.get("kpi") or {}).get(k) or {}).get("why", "")] for k in KPI_NAMES]))
    else:
        out.append('<p class="muted">4つの指標の見立ては、まだです。</p>')

    out.append("<h3>収穫量</h3>")
    summ = harvest_summary(data)
    if summ:
        for c in data["crops"]:
            rows_c = [r for r in summ if r["crop"].get("id") == c.get("id")]
            if not rows_c:
                continue
            unit = c.get("unit", "")
            out.append(f"<p class=\"em\">{esc(c.get('name'))}（作期ごとの合計）</p>")
            out.append(hbar_chart([(r["season"], r["qty"]) for r in rows_c], unit=unit))
            per = [(r["season"], round(r["per10a"], 1)) for r in rows_c if r["per10a"] is not None]
            if per:
                targets = {r["season"]: round(r["target10a"], 1) for r in rows_c if r["target10a"] is not None}
                out.append(f'<p class="muted">10アールあたり（赤い線は目標）</p>')
                out.append(hbar_chart(per, unit=f"{unit}/10a", color="#4f8a63", target_rows=targets))
            last = latest_season(data, c.get("id"))
            fh = field_harvests(data, c.get("id"), last)
            if len(fh) > 1:
                out.append(f'<p class="muted">{esc(last)} の畑ごとの収穫量</p>')
                out.append(hbar_chart(sorted(fh.items(), key=lambda x: -x[1]), unit=unit, color="#6fa383"))
    else:
        out.append('<p class="muted">収穫量の記録がまだありません。話すだけで記録できます（作業日誌）。</p>')

    if data.get("issues"):
        out.append("<h3>原因の見立て（6つの課題）</h3>")
        out.append(table(["課題", "どんな状態か", "根拠"], [[i.get("category"), i.get("text"), i.get("evidence", "")] for i in data["issues"]]))

    # 業務と任せる計画
    out.append("<h2>業務と任せる計画</h2>")
    tasks = data.get("tasks") or []
    if tasks:
        now_n = sum(1 for t in tasks if (t.get("now") or {}).get(OWNER_ROLE) == "●")
        fut_n = sum(1 for t in tasks if (t.get("future") or {}).get(OWNER_ROLE) == "●")
        head_only_n = sum(1 for t in tasks if t.get("head_only"))
        out.append(f"<p>作業 {len(tasks)} 件のうち、経営者が主担当：今 <span class=\"em\">{now_n} 件</span>、2年後の計画 <span class=\"em\">{fut_n} 件</span>。基準が書けていない「経営者の頭の中の仕事」：<span class=\"em\">{head_only_n} 件</span>。</p>")
        out.append(compare_chart(now_n, fut_n))
        roles = []
        for t in tasks:
            for r in list((t.get("now") or {}).keys()) + list((t.get("future") or {}).keys()):
                if r not in roles:
                    roles.append(r)
        rows = []
        for t in tasks:
            crop = crops.get(t.get("crop_id"), {}).get("name", "")
            def who(d):
                return "、".join(f"{r}{v}" for r, v in (d or {}).items() if v)
            goal = t.get("goal") or {}
            g = f"{goal.get('type', '')}：{goal.get('text', '')}" if goal.get("text") else ("（頭の中の仕事）" if t.get("head_only") else "")
            ai = (t.get("ai") or {}).get("class", "")
            rows.append([crop, t.get("period", ""), t.get("name", ""), who(t.get("now")), who(t.get("future")), g, ai])
        out.append(table(["作物", "時期", "作業", "今の担当", "2年後", "行動目標", "振り分け"], rows))
        out.append('<p class="muted">●は主担当、○は手伝い。</p>')
    else:
        out.append('<p class="muted">業務の棚卸しは、まだです。</p>')
    fs = data.get("first_step") or {}
    if fs.get("name"):
        out.append(f"<h3>最初の一歩</h3><p class=\"em\">{esc(fs.get('name'))}</p>")
        meas = fs.get("measure") or {}
        rows = []
        for k, v in meas.items():
            v = v or {}
            rows.append([k, fmt(num(v.get("before"))), fmt(num(v.get("after")))])
        out.append(table(["測るもの", "始める前", "始めた後"], rows, num_cols=(1, 2)))

    # お金
    out.append("<h2>お金</h2>")
    bal = data["money"].get("balance") or {}
    if num(bal.get("amount")) is not None:
        out.append(f"<p>手元のお金（{esc(bal.get('date'))} 時点）：<span class=\"big\">{fmt(num(bal.get('amount')))} 円</span></p>")
    out.append("<h3>月ごとの入金と出金</h3>")
    out.append(month_chart(monthly_money(data)))
    out.append('<p class="muted">カードの支払い（口座からの引き落とし）は、カード明細で記録した出金と二重にならないよう除いています。</p>')
    fc = data["money"].get("forecast") or []
    if fc:
        out.append("<h3>この先の見込み</h3>")
        running = num(bal.get("amount"))
        rows = []
        for f in fc:
            i_, o_ = num(f.get("in")), num(f.get("out"))
            if running is not None and i_ is not None and o_ is not None:
                running = running + i_ - o_
                end = Raw(f'<span class="{"bad" if running < 0 else ""}">{fmt(running)}</span>')
            else:
                end = "—"
                running = None
            rows.append([f.get("month"), fmt(i_), fmt(o_), end, f.get("basis", "")])
        out.append(table(["月", "入金の見込み", "出金の見込み", "月末の残高", "見込みの根拠"], rows, num_cols=(1, 2, 3)))
    pl = crop_pl(data)
    if pl:
        out.append("<h3>作物ごとの損益（記録した入出金から）</h3>")
        rows = []
        for k, v in pl.items():
            rows.append([k, fmt(v["in"]), fmt(v["out"]), Raw(f'<span class="{"bad" if v["in"] - v["out"] < 0 else "good"}">{fmt(v["in"] - v["out"])}</span>')])
        out.append(table(["作物", "入金", "出金", "差し引き"], rows, num_cols=(1, 2, 3)))
        out.append('<p class="muted">借入れ・返済の元金・カードの支払い・農業以外は除いています。「共通」はどの作物にも分けていない経費です。</p>')

    # 税金
    out.append("<h2>税金の期限と論点</h2>")
    dl = sorted(data["tax"]["deadlines"], key=lambda d: d.get("date") or "")
    upcoming = [d for d in dl if not d.get("done") and parse_date(d.get("date")) and parse_date(d.get("date")) >= today][:8]
    if upcoming:
        rows = []
        for d in upcoming:
            days = (parse_date(d.get("date")) - today).days
            mark = Raw(f'<span class="{"bad" if days <= 30 else ""}">あと{days}日</span>')
            rows.append([d.get("date"), mark, d.get("name"), d.get("note", "")])
        out.append(table(["日付（目安）", "残り", "期限", "メモ"], rows))
    else:
        out.append('<p class="muted">期限の一覧はまだありません。</p>')
    out.append('<p class="muted">期限は一般的な目安です。土日・祝日や条件で変わるので、税理士・JA・税務署に確かめてください。</p>')
    if data["tax"]["points"]:
        out.append("<h3>税理士・JAに聞くこと</h3>")
        out.append(table(["何があったか", "何を聞くか", "いつまでに"], [[p.get("what"), p.get("ask"), p.get("by", "")] for p in data["tax"]["points"]]))

    # 顧客
    out.append("<h2>顧客</h2>")
    if data["customers"]:
        year = today.year
        rows = []
        sales = []
        for c in data["customers"]:
            os_ = [o for o in data["orders"] if o.get("customer_id") == c.get("id") and parse_date(o.get("date")) and parse_date(o.get("date")).year == year and o.get("status") != "取消"]
            amt = sum(order_amount(o) or 0 for o in os_)
            nc = parse_date(c.get("next_contact"))
            mark = c.get("next_contact", "")
            if nc and nc < today:
                mark = Raw(f'<span class="bad">{esc(c.get("next_contact"))}（過ぎています）</span>')
            rows.append([c.get("name"), c.get("channel", ""), fmt(amt), len(os_), c.get("last_order", ""), c.get("last_contact", ""), mark])
            sales.append((c.get("name"), amt))
        out.append(hbar_chart(sorted(sales, key=lambda x: -x[1])[:10], unit="円"))
        out.append(table(["お客さん", "売り先", f"{year}年の注文額", "注文回数", "最後の注文", "最後の連絡", "次に声をかける時期"], rows, num_cols=(2, 3)))
    else:
        out.append('<p class="muted">顧客の記録はまだありません。</p>')

    # 受注・出荷
    out.append("<h2>受注・出荷</h2>")
    if data["orders"]:
        counts = [(s, sum(1 for o in data["orders"] if o.get("status") == s)) for s in ORDER_STATUSES if s != "取消"]
        out.append(hbar_chart(counts, unit="件"))
        names = {c.get("id"): c.get("name") for c in data["customers"]}
        open_orders = [o for o in data["orders"] if o.get("status") in ("受付", "出荷待ち", "出荷済", "請求済")]
        open_orders.sort(key=lambda o: o.get("ship_date") or o.get("date") or "")
        rows = []
        for o in open_orders:
            items = "、".join(f"{crops.get(i.get('crop_id'), {}).get('name', i.get('crop_id'))} {fmt(num(i.get('qty')))}{i.get('unit', '')}" for i in o.get("items", []))
            rows.append([o.get("id"), names.get(o.get("customer_id"), o.get("customer_id")), o.get("channel", ""), items, o.get("ship_date", ""), o.get("status"), fmt(order_amount(o))])
        out.append("<h3>終わっていない注文</h3>")
        out.append(table(["番号", "お客さん", "受け方", "品物", "出荷日", "状態", "金額"], rows, num_cols=(6,)))
    else:
        out.append('<p class="muted">注文の記録はまだありません。</p>')
    if data.get("inventory"):
        out.append("<h3>在庫</h3>")
        out.append(table(["作物", "数量", "記録日"], [[crops.get(i.get("crop_id"), {}).get("name", i.get("crop_id")), f"{fmt(num(i.get('qty')))} {i.get('unit', '')}", i.get("date", "")] for i in data["inventory"]]))

    # AI省力化
    out.append("<h2>AIでの省力化の進み</h2>")
    if data["ai_plan"]:
        counts = [(s, sum(1 for a in data["ai_plan"] if a.get("status") == s)) for s in AI_STATUSES]
        out.append(hbar_chart(counts, unit="件"))
        rows = []
        for a in data["ai_plan"]:
            hs = num(a.get("hours_saved_month"))
            rows.append([a.get("name"), a.get("area", ""), a.get("status"), {1: "今日から", 2: "少し準備", 3: "導入が必要"}.get(num(a.get("ease")), "—"),
                         f"{fmt(hs)} 時間" if hs is not None else "未測定", a.get("cost", ""), a.get("measure", "")])
        out.append(table(["AIに任せること", "分野", "状態", "始めやすさ", "減った時間（月）", "かかるお金", "測り方"], rows))
    else:
        out.append('<p class="muted">AIでの省力化の提案は、まだです。</p>')

    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    return (
        "<!DOCTYPE html>\n<html lang=\"ja\"><head><meta charset=\"utf-8\">"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
        f"<title>{esc(title)}</title>"
        "<meta name=\"claude:search\" content=\"農園の経営ダッシュボード。収穫量、業務と任せる計画、月ごとの入出金、税の期限、顧客、受注と出荷、AIでの省力化の進みを1枚にまとめたページ。農業AIプラグインが更新する。\">"
        f"<style>{CSS}</style></head><body>{head}<main>"
        + "\n".join(out)
        + f"</main><script type=\"application/json\" id=\"{DATA_ID}\">{payload}</script></body></html>\n"
    )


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


def cmd_check(a):
    data = load(a.data)
    probs = check(data)
    if probs:
        print("直すところがあります：")
        for p in probs:
            print(" - " + p)
        return 1
    print("問題ありません。")
    return 0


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
    return 0


def cmd_render(a):
    data = load(a.data)
    today = parse_date(a.today) or dt.date.today()
    write_html(data, a.out or default_out(a.data), today)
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
    s = sub.add_parser("check"); s.add_argument("data"); s.set_defaults(f=cmd_check)
    s = sub.add_parser("import-money"); s.add_argument("data"); s.add_argument("csv"); s.set_defaults(f=cmd_import_money)
    s = sub.add_parser("tax-calendar"); s.add_argument("data"); s.add_argument("--year", type=int); s.add_argument("--today"); s.set_defaults(f=cmd_tax_calendar)
    s = sub.add_parser("update"); s.add_argument("data"); s.add_argument("--note"); s.add_argument("--out"); s.add_argument("--today"); s.set_defaults(f=cmd_update)
    s = sub.add_parser("render"); s.add_argument("data"); s.add_argument("--out"); s.add_argument("--today"); s.set_defaults(f=cmd_render)
    s = sub.add_parser("extract"); s.add_argument("html"); s.add_argument("--out"); s.add_argument("--force", action="store_true"); s.set_defaults(f=cmd_extract)
    a = p.parse_args(argv)
    return a.f(a)


if __name__ == "__main__":
    sys.exit(main())
