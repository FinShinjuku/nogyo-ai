# README の図（docs/images/*.svg）を作るスクリプト。使い方: python3 docs/images/make_images.py docs/images
"""README 用の SVG を作る（ロック: readme-lock.md）"""
import os, sys
from xml.sax.saxutils import escape

OUT = sys.argv[1]
os.makedirs(OUT, exist_ok=True)

W = 640
FONT = "'Hiragino Sans','Hiragino Kaku Gothic ProN','Noto Sans JP','Yu Gothic','Meiryo',sans-serif"
C = dict(bg="#FFFFFF", line="#D9D5CC", ink="#2B2B2B", sub="#5E5E5E",
         green="#3B7D3A", lgreen="#EAF3E6", blue="#2F5D8C", lblue="#E7EEF6",
         farm="#FFF4DA", farmline="#E2C46E",
         red="#C8372D", yellow="#D9A400", ok="#2E8B57")


def tw(s, size):
    """文字の幅の目安"""
    w = 0
    for ch in s:
        w += size * (0.6 if ord(ch) < 0x2E80 else 1.06)
    return w


def wrap(s, size, width):
    lines, cur = [], ""
    for part in s.split("\n"):
        cur = ""
        for ch in part:
            if tw(cur + ch, size) > width and cur:
                # 行頭に句読点を置かない
                if ch in "、。）」』・ー":
                    ch2 = cur[-1]
                    cur = cur[:-1]
                    lines.append(cur)
                    cur = ch2 + ch
                    continue
                lines.append(cur)
                cur = ch
            else:
                cur += ch
        lines.append(cur)
    return lines


class S:
    def __init__(self, title, desc):
        self.items = []
        self.title = title
        self.desc = desc

    def add(self, x):
        self.items.append(x)

    def rect(self, x, y, w, h, fill, stroke=None, r=14, sw=2, dash=None):
        st = f' stroke="{stroke}" stroke-width="{sw}"' if stroke else ""
        if dash:
            st += f' stroke-dasharray="{dash}"'
        self.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}"{st}/>')

    def text(self, x, y, s, size=22, color=None, weight="normal", anchor="start"):
        color = color or C["ink"]
        self.add(f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" font-weight="{weight}" text-anchor="{anchor}">{escape(s)}</text>')

    def para(self, x, y, s, size=22, width=300, color=None, weight="normal", anchor="start", lh=1.45):
        lines = wrap(s, size, width)
        for i, ln in enumerate(lines):
            self.text(x, y + i * size * lh, ln, size, color, weight, anchor)
        return len(lines) * size * lh

    def arrow_down(self, x, y1, y2, color=None):
        color = color or C["blue"]
        self.add(f'<line x1="{x}" y1="{y1}" x2="{x}" y2="{y2-12}" stroke="{color}" stroke-width="4" stroke-linecap="round"/>')
        self.add(f'<path d="M{x-11},{y2-14} L{x+11},{y2-14} L{x},{y2} Z" fill="{color}"/>')

    def arrow_right(self, x1, x2, y, color=None):
        color = color or C["blue"]
        self.add(f'<line x1="{x1}" y1="{y}" x2="{x2-12}" y2="{y}" stroke="{color}" stroke-width="4" stroke-linecap="round"/>')
        self.add(f'<path d="M{x2-14},{y-11} L{x2-14},{y+11} L{x2},{y} Z" fill="{color}"/>')

    def circle_num(self, cx, cy, n, fill=None, r=20):
        self.add(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{fill or C["green"]}"/>')
        self.text(cx, cy + 8, str(n), 22, "#FFFFFF", "bold", "middle")

    def heading(self, s, sub=None):
        self.text(32, 58, s, 30, C["ink"], "bold")
        y = 70
        if sub:
            y = 70 + self.para(32, 100, sub, 20, W - 64, C["sub"])
        self.add(f'<line x1="32" y1="{y+14}" x2="{W-32}" y2="{y+14}" stroke="{C["green"]}" stroke-width="3"/>')
        return y + 44

    def save(self, name, h):
        body = "\n  ".join(self.items)
        svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {h}" width="{W}" height="{h}" role="img" aria-labelledby="t d" font-family="{FONT}">
  <title id="t">{escape(self.title)}</title>
  <desc id="d">{escape(self.desc)}</desc>
  <rect x="1" y="1" width="{W-2}" height="{h-2}" rx="18" fill="{C["bg"]}" stroke="{C["line"]}" stroke-width="2"/>
  {body}
</svg>
'''
        open(os.path.join(OUT, name), "w").write(svg)


# 1. はじめに ---------------------------------------------------------------
s = S("農業AIのしくみ", "農家さんが話すと、農業AIが松本メソッドで考え、立て直しの計画・ダッシュボード・スプレッドシートを作ります。")
y = s.heading("話すだけで、農園の立て直しを手伝います")
s.rect(70, y, 500, 96, C["farm"], C["farmline"])
s.text(W/2, y+40, "農家さん", 26, C["ink"], "bold", "middle")
s.text(W/2, y+76, "困りごとを話す（声でも、文字でも）", 22, C["ink"], "normal", "middle")
y += 96
s.arrow_down(W/2, y+6, y+52)
y += 58
s.rect(70, y, 500, 120, C["lgreen"], C["green"])
s.text(W/2, y+42, "農業AI", 26, C["green"], "bold", "middle")
s.text(W/2, y+78, "松本メソッドで考える", 22, C["ink"], "normal", "middle")
s.text(W/2, y+106, "（富山の農業経営者・松本さんの立て直しの考え方）", 19, C["sub"], "normal", "middle")
y += 120
# 3 本の矢印
for cx in (130, 320, 510):
    s.arrow_down(cx, y+6, y+52)
y += 58
outs = [("立て直しの", "計画"), ("ダッシュ", "ボード"), ("スプレッド", "シート")]
subs = ["最初の一歩", "赤・黄・緑で今が分かる", "税理士・JAに渡せる"]
for i, cx in enumerate((130, 320, 510)):
    s.rect(cx-88, y, 176, 150, C["lblue"], C["blue"])
    s.text(cx, y+38, outs[i][0], 22, C["blue"], "bold", "middle")
    s.text(cx, y+66, outs[i][1], 22, C["blue"], "bold", "middle")
    s.para(cx, y+102, subs[i], 19, 150, C["ink"], anchor="middle", lh=1.35)
y += 150 + 32
s.save("01-shikumi.svg", y)

# 2. できること ---------------------------------------------------------------
rows = [
    ("農園を\n立て直したい", "弱いところと、\n明日からの\n最初の一歩が分かる"),
    ("通帳の写真を\n読んで", "お金があと何か月\nもつか、足りなくなる\n月が分かる"),
    ("申告の期限は\nいつ？", "税金の期限と、\n税理士・JAに\n聞くことの一覧"),
    ("LINEで\n注文が来たよ", "注文表に入り、\n請求書の下書きと\n入金の確認まで"),
    ("今日は梨を\n200kg取った", "作業日誌と\n収穫の記録に残り、\n去年と比べられる"),
    ("仕事を人に\n任せたい", "作業ごとに\n「AI・人・自分」の\n振り分け表ができる"),
]
s = S("農業AIでできること", "話しかける言葉と、その結果の6つの例。")
y = s.heading("こう話すと、こうなります", "話し方はこのとおりでなくてかまいません。ふだんの言葉で大丈夫です。")
for q, a in rows:
    h = 104
    s.rect(32, y, 250, h, C["farm"], C["farmline"], r=22)
    s.add(f'<path d="M282,{y+40} L304,{y+52} L282,{y+64} Z" fill="{C["farm"]}" stroke="{C["farmline"]}" stroke-width="2"/>')
    s.add(f'<rect x="276" y="{y+42}" width="8" height="20" fill="{C["farm"]}"/>')
    ql = q.split("\n"); lines = ["「" + ql[0]] + ql[1:-1] + [ql[-1] + "」"] if len(ql) > 1 else ["「" + q + "」"]
    oy = y + h/2 - (len(lines)-1)*16 + 8
    for i, ln in enumerate(lines):
        s.text(157, oy + i*32, ln, 22, C["ink"], "bold", "middle")
    s.arrow_right(314, 352, y + h/2)
    s.rect(358, y, 250, h, C["lgreen"], C["green"])
    lines = a.split("\n")
    oy = y + h/2 - (len(lines)-1)*14 + 7
    for i, ln in enumerate(lines):
        s.text(483, oy + i*28, ln, 20, C["ink"], "normal", "middle")
    y += h + 18
s.save("02-dekiru.svg", y + 14)

# 3. 入れ方 ---------------------------------------------------------------
s = S("農業AIの入れ方", "GitHub のURLを Claude に渡して、入れてもらいます。")
y = s.heading("入れ方は、URLを渡して頼むだけです", "用意するもの：Claude のアプリと、Claude のアカウント")
# 1. URL を写す
def step(n, title, sub, y, fill="#FAFAF7", line=None):
    lb = sub.split("\n") if sub else []
    h = 40 + 34 + len(lb) * 27 + 10
    s.rect(32, y, W-64, h, fill, line or C["line"])
    s.circle_num(76, y + h/2, n)
    s.text(116, y + 44, title, 22, C["ink"], "bold")
    for j, ln in enumerate(lb):
        s.text(116, y + 78 + j * 27, ln, 19, C["sub"])
    return y + h
s.rect(32, y, W-64, 136, "#FAFAF7", C["line"])
s.circle_num(76, y + 68, 1)
s.text(116, y + 44, "このURLを写す", 22, C["ink"], "bold")
s.rect(116, y + 64, 470, 52, "#FFFFFF", C["blue"], r=8)
s.text(351, y + 98, "https://github.com/FinShinjuku/nogyo-ai", 19, C["blue"], "bold", "middle")
y += 136
s.arrow_down(76, y + 2, y + 30); y += 32
# 2. Claude に頼む（吹き出し）
y0 = y
s.rect(32, y, W-64, 190, "#FAFAF7", C["line"])
s.circle_num(76, y + 95, 2)
s.text(116, y + 44, "Claude に貼って、こう頼む", 22, C["ink"], "bold")
s.rect(116, y + 64, 470, 108, C["farm"], C["farmline"], r=20)
s.text(136, y + 100, "このプラグインを入れて。", 21, C["ink"], "bold")
s.text(136, y + 136, "https://github.com/FinShinjuku/nogyo-ai", 19, C["blue"])
y += 190
s.arrow_down(76, y + 2, y + 30); y += 32
y = step(3, "Claude が入れてくれる", "「許可しますか」と聞かれたら、\n中身を見て「許可」を押す", y)
s.arrow_down(76, y + 2, y + 30); y += 32
y = step(4, "新しい会話を始める", "これで使えます", y, C["lgreen"], C["green"])
y += 20
s.text(32, y + 6, "うまくいかないときは、画面から入れる方法も", 19, C["sub"])
s.text(32, y + 34, "あります（このページの「詳細を見る」）。", 19, C["sub"])
s.save("03-irekata.svg", y + 60)

# 4. はじめ方 ---------------------------------------------------------------
s = S("最初の会話", "最初のひとことと、農業AIが聞く5つの質問、そのあと届くもの。")
y = s.heading("最初は、このひとことから始めます")
# 農家さんの吹き出し（右）
s.rect(150, y, 458, 132, C["farm"], C["farmline"], r=22)
s.text(170, y+32, "あなた", 19, C["sub"], "bold")
s.text(170, y+70, "農園の立て直しを相談したい。", 22)
s.text(170, y+106, "米と梨を作っています。", 22)
y += 132 + 22
# AI の吹き出し（左）
s.rect(32, y, 458, 132, C["lblue"], C["blue"], r=22)
s.text(52, y+32, "農業AI", 19, C["blue"], "bold")
s.text(52, y+70, "最初に5つだけ聞きます。", 22)
s.text(52, y+106, "1つずつ答えてください。", 22)
y += 132 + 26
qs = ["作っている作物と、だいたいの広さ", "いちばんの困りごと", "一緒に働いている人の数", "主な売り先", "通帳にあるお金（だいたいでよい）"]
for i, q in enumerate(qs, 1):
    s.circle_num(76, y+20, i, C["blue"], 18)
    s.text(110, y+28, q, 22)
    y += 50
y += 6
s.rect(32, y, W-64, 66, "#FAFAF7", C["line"], dash="6 6")
s.text(W/2, y+42, "答えたくない質問は飛ばせます。声で答えても大丈夫です。", 19, C["sub"], "normal", "middle")
y += 66
s.arrow_down(W/2, y+6, y+50)
y += 56
s.rect(32, y, W-64, 130, C["lgreen"], C["green"])
s.text(W/2, y+40, "すぐに届くもの", 22, C["green"], "bold", "middle")
s.text(W/2, y+76, "弱いところの見立てと、最初の一歩（1つ）", 21, C["ink"], "normal", "middle")
s.text(W/2, y+108, "ダッシュボードのリンク", 21, C["ink"], "normal", "middle")
y += 130 + 30
s.save("04-hajimeru.svg", y)

# 5. 毎日の使い方 ---------------------------------------------------------------
rows = [
    ("声", "「今日は田んぼの\n水管理、2時間」", "作業日誌"),
    ("写真", "通帳やJAの精算書を\n撮って渡す", "お金の見通し"),
    ("貼る", "LINEの注文の文を\nそのまま貼る", "注文表と\n請求書の下書き"),
    ("声", "「梨を200kg、\nA品が8割」", "収穫の記録"),
]
s = S("毎日の記録", "声・写真・貼り付けで渡したものが、それぞれの記録に入ります。")
y = s.heading("毎日の記録は、話すか、撮るだけです")
for kind, what, where in rows:
    h = 100
    s.add(f'<circle cx="74" cy="{y+h/2}" r="38" fill="{C["farm"]}" stroke="{C["farmline"]}" stroke-width="2"/>')
    s.text(74, y+h/2+8, kind, 22, C["ink"], "bold", "middle")
    s.rect(124, y+10, 270, h-20, "#FAFAF7", C["line"])
    lines = what.split("\n")
    oy = y + h/2 - (len(lines)-1)*14 + 7
    for i, ln in enumerate(lines):
        s.text(259, oy+i*28, ln, 20, C["ink"], "normal", "middle")
    s.arrow_right(402, 440, y+h/2)
    s.rect(446, y+10, 162, h-20, C["lgreen"], C["green"])
    lines = where.split("\n")
    oy = y + h/2 - (len(lines)-1)*14 + 7
    for i, ln in enumerate(lines):
        s.text(527, oy+i*28, ln, 20, C["green"], "bold", "middle")
    y += h + 10
y += 10
s.text(32, y+6, "足りないこと（どの畑か、何人か など）は、", 19, C["sub"])
s.text(32, y+34, "AIが1つだけ聞き返します。", 19, C["sub"])
s.save("05-mainichi.svg", y + 60)

# 6. ダッシュボード ---------------------------------------------------------------
s = S("ダッシュボードの見方", "スマホで見る1枚のページ。10のタブがあり、色で状態が分かります。")
y = s.heading("ダッシュボードは、色で分かります")
# スマホの枠
px, pw = 32, 330
s.rect(px, y, pw, 470, "#FFFFFF", C["ink"], r=28, sw=3)
s.rect(px+16, y+20, pw-32, 44, C["ink"], r=8)
s.text(px+30, y+50, "やまびこ農園（架空）", 20, "#FFFFFF", "bold")
tabs = [("お金", "red"), ("収量", "yellow"), ("変化", "ok"), ("農園", None), ("現場力", "red"),
        ("業務", None), ("税金", "yellow"), ("顧客", "ok"), ("注文", None), ("AI", None)]
tw_ = (pw-32)/5
for i, (t, col) in enumerate(tabs):
    r_, c_ = divmod(i, 5)
    tx = px+16 + c_*tw_
    ty = y+78 + r_*44
    s.rect(tx+2, ty, tw_-4, 38, C["lblue"] if i == 0 else "#F4F4F0", None, r=6)
    if col:
        s.add(f'<circle cx="{tx+tw_/2}" cy="{ty+9}" r="5" fill="{C[col]}"/>')
    s.text(tx+tw_/2, ty+33, t, 15 if len(t) > 2 else 17, C["ink"], "bold", "middle")
by = y+178
s.rect(px+16, by, pw-32, 96, "#FBE9E7", C["red"], r=10)
s.text(px+30, by+34, "▲ 危ない", 20, C["red"], "bold")
s.text(px+30, by+68, "7月にお金が足りなくなる", 19)
s.rect(px+16, by+112, pw-32, 60, "#FFF7DC", C["yellow"], r=10)
s.text(px+30, by+150, "！ 注意　売上と経費", 19, C["ink"], "bold")
s.rect(px+60, by+190, pw-120, 48, "#FFFFFF", C["blue"], r=24)
s.text(px+pw/2, by+222, "詳細を見る ▼", 19, C["blue"], "bold", "middle")
# 凡例（右）
lx = 390
s.text(lx, y+30, "色の意味", 22, C["ink"], "bold")
leg = [("red", "▲", "危ない", "すぐ手を打つ"), ("yellow", "！", "注意", "気にしておく"), ("ok", "✓", "問題なし", "このままでよい")]
ly = y+56
for col, mk, w1, w2 in leg:
    s.rect(lx, ly, 218, 78, "#FFFFFF", C[col], r=12, sw=3)
    s.text(lx+18, ly+34, f"{mk} {w1}", 22, C[col], "bold")
    s.text(lx+18, ly+64, w2, 19, C["ink"])
    ly += 92
for i, ln in enumerate(["タブの上の点の色で、", "開かなくても状態が", "分かります。", "", "「詳細を見る」を押すと、", "グラフや説明が開きます。"]):
    s.text(lx, ly+20+i*28, ln, 18, C["sub"])
y += 520
s.save("06-dashboard.svg", y)

# 7. 記録の残り方 ---------------------------------------------------------------
s = S("記録はどこに残るか", "会話の内容はダッシュボードのページに入り、次の会話はそこから続きを始めます。")
y = s.heading("話した内容は、消えずに次へ続きます")
s.rect(32, y, 260, 90, C["farm"], C["farmline"])
s.text(162, y+38, "今日の会話", 22, C["ink"], "bold", "middle")
s.text(162, y+70, "話したこと・数字", 19, C["sub"], "normal", "middle")
s.arrow_right(300, 340, y+45)
s.rect(348, y, 260, 90, C["lgreen"], C["green"])
s.text(478, y+38, "ダッシュボード", 22, C["green"], "bold", "middle")
s.text(478, y+70, "記録が丸ごと入っている", 19, C["ink"], "normal", "middle")
s.arrow_down(478, y+96, y+140)
y += 146
s.rect(348, y, 260, 90, C["lblue"], C["blue"])
s.text(478, y+38, "スプレッドシート", 22, C["blue"], "bold", "middle")
s.text(478, y+70, "同じ中身を表で", 19, C["ink"], "normal", "middle")
y += 120
s.rect(32, y, W-64, 120, "#FAFAF7", C["line"])
s.text(52, y+38, "次の会話では", 22, C["ink"], "bold")
s.text(52, y+74, "ダッシュボードのリンクを貼って「続きから」と", 20)
s.text(52, y+102, "言うと、前回の続きから始まります。", 20)
y += 150
s.save("07-nokoru.svg", y)

# 8. 約束 ---------------------------------------------------------------
rows = [
    ("農薬の種類や量、\n肥料の量", "農薬のラベル、\n普及指導員、\nJAに確かめる"),
    ("税金の額、\n申告のやり方", "税理士・JA・\n税務署に確かめる"),
    ("お客さんへの連絡、\n支払い", "AIは下書きまで。\n送るのは農家さん"),
    ("数字がないときの\n見込み", "作らない。\n何を数えればよいか\nを伝える"),
    ("口座番号・カード番号・\nパスワード", "記録しない"),
]
s = S("AIが決めないこと・しないこと", "大事なことは人が決めます。")
y = s.heading("大事なことは、人が決めます")
s.text(32+128, y+6, "AIは決めない", 21, C["red"], "bold", "middle")
s.text(380+114, y+6, "どうするか", 21, C["green"], "bold", "middle")
y += 24
for a, b in rows:
    h = 92
    s.rect(32, y, 256, h, "#FBEDEB", C["red"], r=12)
    lines = a.split("\n")
    oy = y + h/2 - (len(lines)-1)*14 + 7
    for i, ln in enumerate(lines):
        s.text(160, oy+i*28, ln, 20, C["ink"], "bold", "middle")
    s.arrow_right(298, 370, y+h/2, C["sub"])
    s.rect(380, y, 228, h, C["lgreen"], C["green"], r=12)
    lines = b.split("\n")
    oy = y + h/2 - (len(lines)-1)*14 + 7
    for i, ln in enumerate(lines):
        s.text(494, oy+i*28, ln, 20, C["ink"], "normal", "middle")
    y += h + 14
s.save("08-yakusoku.svg", y + 20)

# 9. 中身 ---------------------------------------------------------------
s = S("プラグインの中身", "5つのスキルと、それぞれが書き込むダッシュボードのタブ。")
y = s.heading("中身は5つの道具（スキル）です", "作る人・手伝う人向けの図です。")
s.rect(150, y, 340, 84, C["farm"], C["farmline"])
s.text(320, y+36, "立て直し相談（入口）", 22, C["ink"], "bold", "middle")
s.text(320, y+66, "skills/tatenaoshi", 19, C["sub"], "normal", "middle")
y += 84
s.arrow_down(320, y+4, y+44)
y += 50
mids = [("お金と税金", "okane-zeikin", "お金・税金"), ("注文と出荷", "kokyaku-shukka", "顧客・注文"), ("作業日誌", "nisshi", "収量・変化")]
for i, (n, d, tab) in enumerate(mids):
    cx = 130 + i*190
    s.rect(cx-88, y, 176, 120, "#FAFAF7", C["line"])
    s.text(cx, y+36, n, 21, C["ink"], "bold", "middle")
    s.text(cx, y+64, d, 17 if len(d) > 12 else 19, C["sub"], "normal", "middle")
    s.text(cx, y+100, "→ " + tab, 19, C["green"], "normal", "middle")
y += 120
for i in range(3):
    s.arrow_down(130 + i*190, y+4, y+44)
y += 50
s.rect(32, y, W-64, 96, C["lgreen"], C["green"])
s.text(W/2, y+40, "ダッシュボードとスプレッドシート", 22, C["green"], "bold", "middle")
s.text(W/2, y+72, "skills/dashboard（scripts/nogyo.py で作る）", 19, C["sub"], "normal", "middle")
y += 126
s.save("09-nakami.svg", y)

# 10. 使い方の流れ ---------------------------------------------------------------
s = S("使い方の流れ", "入れて最初の5問に答えたあと、毎日の記録、ダッシュボードを見る、月に1回の見直しをくり返します。")
y = s.heading("使い方は、この輪をくり返すだけです")
steps = [
    ("はじめの日", "入れて、最初の5問に答える", C["farm"], C["farmline"]),
    ("毎日", "話す・撮る・貼る\n（作業、収穫、通帳、注文）", "#FAFAF7", C["line"]),
    ("週に1回", "ダッシュボードの色を見る\n（赤があれば、そこから）", "#FAFAF7", C["line"]),
    ("月に1回", "「見直したい」と話しかけて\n計画と次の一歩を直す", C["lgreen"], C["green"]),
]
top = None
for i, (when, what, fill, line) in enumerate(steps):
    lines = what.split("\n")
    h = 46 + len(lines) * 30 + 14
    s.rect(32, y, 470, h, fill, line)
    s.text(52, y + 36, when, 20, C["green"], "bold")
    for j, ln in enumerate(lines):
        s.text(52, y + 72 + j * 30, ln, 21, C["ink"])
    if i == 1:
        top = y + h / 2
    y += h
    if i < len(steps) - 1:
        s.arrow_down(267, y + 4, y + 40)
        y += 44
bottom = y - h / 2
# くり返しの矢印（右側を上へ）
s.add(f'<path d="M502,{bottom} H566 V{top} H520" fill="none" stroke="{C["blue"]}" stroke-width="4" stroke-linejoin="round"/>')
s.add(f'<path d="M522,{top-11} L522,{top+11} L506,{top} Z" fill="{C["blue"]}"/>')
s.text(590, (top + bottom) / 2 - 20, "く", 21, C["blue"], "bold", "middle")
s.text(590, (top + bottom) / 2 + 8, "り", 21, C["blue"], "bold", "middle")
s.text(590, (top + bottom) / 2 + 36, "返", 21, C["blue"], "bold", "middle")
s.text(590, (top + bottom) / 2 + 64, "す", 21, C["blue"], "bold", "middle")
y += 30
s.save("10-nagare.svg", y)

# 11. スマホで入れる ---------------------------------------------------------------
s = S("スマホで入れる手順", "スマホのブラウザで claude.ai を開き、Customize の Plugins から入れます。")
y = s.heading("スマホでは、ブラウザから入れます", "スマホの Claude アプリには入れる画面がありません。\n一度入れれば、アプリでも使えます。")
def step2(n, title, sub, y, fill="#FAFAF7", line=None, box=None):
    la = title.split("\n")
    lb = sub.split("\n") if sub else []
    h = 26 + len(la) * 32 + len(lb) * 27 + (62 if box else 0) + 16
    s.rect(32, y, W-64, h, fill, line or C["line"])
    s.circle_num(76, y + h/2, n)
    ty = y + 42
    for ln in la:
        s.text(116, ty, ln, 22, C["ink"], "bold"); ty += 32
    for ln in lb:
        s.text(116, ty - 4, ln, 19, C["sub"]); ty += 27
    if box:
        s.rect(116, ty - 14, 470, 48, "#FFFFFF", C["blue"], r=8)
        s.text(351, ty + 18, box, 20, C["blue"], "bold", "middle")
    return y + h
st = [
    ("Safari か Chrome で\nclaude.ai を開く", "いつもと同じアカウントでログイン", None),
    ("左のメニューから\n「Customize」→「Plugins」", "日本語の画面では「カスタマイズ」「プラグイン」", None),
    ("「Add」→「Add marketplace」→\n「Add from a repository」", "次の文字を入れる", "FinShinjuku/nogyo-ai"),
    ("「Discover」で「nogyo-ai」を\n選び、「Add」を押す", "", None),
    ("Claude アプリに戻り、\n新しい会話を始める", "これでスマホのアプリでも使えます", None),
]
for i, (a, b, box) in enumerate(st, 1):
    last = i == len(st)
    y = step2(i, a, b, y, C["lgreen"] if last else "#FAFAF7", C["green"] if last else None, box)
    if not last:
        s.arrow_down(76, y + 2, y + 30); y += 32
y += 20
s.text(32, y + 6, "画面の名前は、Claude の公式の説明の表記です。", 19, C["sub"])
s.save("11-sumaho.svg", y + 40)
print("ok")
