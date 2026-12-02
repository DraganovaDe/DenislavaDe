"""Visual theme for the Streamlit UI: Bulgarian flag colours + folk-art motifs.

Motifs (original drawings in a traditional style, not copies of specific artworks):
* shevitsa: red/green/black geometric embroidery bands
* martenitsa: the red-and-white Pizho & Penda tassel dolls exchanged on 1 March (Baba Marta), gently swinging
* Troyan pottery "peacock eye": concentric ochre / green / brown dots
* Kazanlak rose: drifting rose petals
"""
from __future__ import annotations

import random
from urllib.parse import quote

WHITE, GREEN, RED = "#FFFFFF", "#00966E", "#D62612"
LINEN, INK, OCHRE, CLAY, ROSE = "#FBF5E9", "#2B2118", "#C88A2E", "#6B3E1F", "#E8577A"

CITY_STYLE = {
    # city: (icon, slug, gradient start, gradient end, tagline)
    "Sofia":        ("⛪", "sofia",        "#00966E", "#00684C", "Domes & Vitosha"),
    "Plovdiv":      ("🏛️", "plovdiv",      "#C2562B", "#8E3417", "Roman Old Town"),
    "Stara Zagora": ("🌳", "stara_zagora", "#C88A2E", "#93611A", "City of lindens"),
    "Burgas":       ("🦩", "burgas",       "#1F8A9E", "#14606F", "Lakes & sea"),
    "Varna":        ("⚓", "varna",        "#D62612", "#9E1B0F", "Sea Garden"),
}

LOADING_LINES = [
    "Pouring a cold glass of ayran…",
    "Asking a grandmother in Plovdiv's Old Town…",
    "Sprinkling a little sharena sol…",
    "Checking which way the Black Sea breeze blows…",
    "Tying a martenitsa for good luck…",
    "Counting the domes of Alexander Nevsky…",
    "Warming up a banitsa…",
    "Joining the horo for one more round…",
]

FUN_FACTS = [
    "In Bulgaria a nod usually means <b>no</b> and a head shake means <b>yes</b>.",
    "On 1 March (Baba Marta) people exchange red-and-white <b>martenitsi</b> for health and luck.",
    "The Rose Valley near Kazanlak produces a large share of the world's <b>rose oil</b>.",
    "<b>Plovdiv</b> is one of the oldest continuously inhabited cities in Europe.",
    "Both <b>Burgas</b> and <b>Varna</b> have a seaside park called the Sea Garden.",
]


def _svg_uri(svg: str) -> str:
    return "data:image/svg+xml," + quote(svg)


# ------------------------------------------------------------------------------------------- motifs
SHEVITSA_TILE = _svg_uri(f"""<svg xmlns='http://www.w3.org/2000/svg' width='40' height='40' viewBox='0 0 40 40'>
<polygon points='20,3 37,20 20,37 3,20' fill='{RED}'/>
<polygon points='20,9 31,20 20,31 9,20' fill='{LINEN}'/>
<polygon points='20,13 27,20 20,27 13,20' fill='{GREEN}'/>
<rect x='18' y='18' width='4' height='4' fill='{INK}'/>
<polygon points='0,15 5,20 0,25' fill='{INK}'/><polygon points='40,15 35,20 40,25' fill='{INK}'/>
<rect x='18.5' y='0' width='3' height='2' fill='{GREEN}'/><rect x='18.5' y='38' width='3' height='2' fill='{GREEN}'/>
<rect x='0' y='0' width='2' height='2' fill='{RED}'/><rect x='38' y='0' width='2' height='2' fill='{RED}'/>
<rect x='0' y='38' width='2' height='2' fill='{RED}'/><rect x='38' y='38' width='2' height='2' fill='{RED}'/>
</svg>""")

KILIM_TILE = _svg_uri(f"""<svg xmlns='http://www.w3.org/2000/svg' width='24' height='24' viewBox='0 0 24 24'>
<polygon points='12,2 22,12 12,22 2,12' fill='none' stroke='{RED}' stroke-width='1.2' opacity='.18'/>
<rect x='10.5' y='10.5' width='3' height='3' fill='{GREEN}' opacity='.22'/>
</svg>""")


def martenitsa_svg() -> str:
    """Pizho (white) and Penda (red) hanging from a twisted red-white cord."""
    fringe = lambda x0, color: "".join(  # noqa: E731
        f"<line x1='{x0 + i * 3}' y1='131' x2='{x0 + i * 3 + (i - 4) * 0.6}' y2='{146 + (i % 3) * 3}' stroke='{color}' stroke-width='1.6' stroke-linecap='round'/>"
        for i in range(9))
    return f"""
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 165" width="120" height="165">
  <style>
    .bg-doll {{ transform-box: view-box; transform-origin: 60px 42px; animation: sw 3.4s ease-in-out infinite; }}
    .bg-doll-b {{ animation-delay: -1.7s; }}
    @keyframes sw {{ 0%,100% {{ transform: rotate(-7deg); }} 50% {{ transform: rotate(7deg); }} }}
    @media (prefers-reduced-motion: reduce) {{ .bg-doll {{ animation: none; }} }}
  </style>
  <path d="M60 0 C 54 8, 66 14, 60 22 C 54 30, 66 34, 60 42" stroke="{RED}" stroke-width="3.5" fill="none" stroke-linecap="round"/>
  <path d="M60 0 C 66 8, 54 14, 60 22 C 66 30, 54 34, 60 42" stroke="#fff" stroke-width="3.5" fill="none" stroke-linecap="round"/>
  <g class="bg-doll bg-doll-a">
    <path d="M60 42 Q 46 52 35 70" stroke="#fff" stroke-width="2" fill="none"/>
    <circle cx="35" cy="80" r="10" fill="#fff" stroke="#E7DCC6" stroke-width="1.5"/>
    <circle cx="31.5" cy="79" r="1.3" fill="{INK}"/><circle cx="38.5" cy="79" r="1.3" fill="{INK}"/>
    <path d="M31.5 84 Q 35 87 38.5 84" stroke="{RED}" stroke-width="1.3" fill="none" stroke-linecap="round"/>
    <polygon points="27,91 43,91 46,131 24,131" fill="#fff" stroke="#E7DCC6" stroke-width="1.2"/>
    <rect x="25.5" y="104" width="19" height="5" fill="{RED}"/>
    {fringe(23, "#fff")}
  </g>
  <g class="bg-doll bg-doll-b">
    <path d="M60 42 Q 74 52 85 70" stroke="{RED}" stroke-width="2" fill="none"/>
    <circle cx="85" cy="80" r="10" fill="{RED}"/>
    <circle cx="81.5" cy="79" r="1.3" fill="#fff"/><circle cx="88.5" cy="79" r="1.3" fill="#fff"/>
    <path d="M81.5 84 Q 85 87 88.5 84" stroke="#fff" stroke-width="1.3" fill="none" stroke-linecap="round"/>
    <polygon points="78,91 92,91 100,131 70,131" fill="{RED}"/>
    <rect x="75" y="104" width="20" height="5" fill="#fff"/>
    <circle cx="85" cy="117" r="2.2" fill="#fff"/>
    {fringe(73, RED)}
  </g>
</svg>"""


def martenitsa_img() -> str:
    return f'<img class="bg-mart" src="{_svg_uri(martenitsa_svg())}" alt="" width="120" height="165"/>'


def _petals(n: int = 9) -> str:
    rnd = random.Random(7)
    out = []
    for i in range(n):
        left = rnd.randint(2, 96)
        delay = round(rnd.uniform(0, 9), 1)
        dur = round(rnd.uniform(9, 15), 1)
        size = rnd.randint(9, 15)
        out.append(f'<span class="bg-petal" style="left:{left}%;animation-delay:-{delay}s;animation-duration:{dur}s;'
                   f'width:{size}px;height:{size}px"></span>')
    return "".join(out)


# ------------------------------------------------------------------------------------------- CSS
def css() -> str:
    return f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Yeseva+One&family=Nunito:wght@400;600;700;800&display=swap');

:root {{
  --bg-red: {RED}; --bg-green: {GREEN}; --bg-linen: {LINEN}; --bg-ink: {INK};
  --bg-ochre: {OCHRE}; --bg-clay: {CLAY}; --bg-rose: {ROSE};
}}
html, body, [data-testid="stAppViewContainer"], [data-testid="stSidebar"], button, input, textarea {{
  font-family: 'Nunito', system-ui, sans-serif;
}}
[data-testid="stAppViewContainer"] {{
  background:
    radial-gradient(circle at 12% 8%, rgba(214,38,18,.06), transparent 40%),
    radial-gradient(circle at 92% 30%, rgba(0,150,110,.07), transparent 45%),
    url("{KILIM_TILE}"), var(--bg-linen);
}}
/* flag ribbon across the very top of the app */
[data-testid="stHeader"] {{ background: transparent; }}
[data-testid="stAppViewContainer"]::before {{
  content: ""; position: fixed; top: 0; left: 0; right: 0; height: 6px; z-index: 1000;
  background: linear-gradient(to bottom, #fff 0 33%, {GREEN} 33% 66%, {RED} 66% 100%);
  box-shadow: 0 1px 3px rgba(0,0,0,.15);
}}
.block-container {{ padding-top: 2.2rem; max-width: 1050px; }}
h1, h2, h3, .bg-display {{ font-family: 'Yeseva One', Georgia, serif; letter-spacing: .2px; }}

/* ------------------------------------------------------------------ hero */
.bg-hero {{
  position: relative; overflow: hidden; border-radius: 22px; margin-bottom: 1.1rem;
  background: linear-gradient(135deg, #fffdf8 0%, #fbf0dc 100%);
  box-shadow: 0 10px 30px -12px rgba(107,62,31,.35), inset 0 0 0 1px rgba(107,62,31,.12);
}}
.bg-band {{ height: 22px; background: url("{SHEVITSA_TILE}") repeat-x center / 22px 22px; }}
.bg-hero-inner {{ display: flex; align-items: center; gap: 1rem; padding: 1.1rem 1.6rem 1.2rem; position: relative; z-index: 2; }}
.bg-hero-text {{ flex: 1; min-width: 0; }}
.bg-kicker {{
  display: inline-block; font-weight: 800; color: {RED}; text-transform: uppercase; letter-spacing: 2px; font-size: .78rem;
  background: rgba(214,38,18,.08); padding: .2rem .7rem; border-radius: 999px;
}}
.bg-hero h1 {{ margin: .35rem 0 .3rem; font-size: clamp(1.7rem, 4vw, 2.6rem); line-height: 1.1; color: {INK}; padding: 0; }}
.bg-hero h1 .g {{ color: {GREEN}; }} .bg-hero h1 .r {{ color: {RED}; }}
.bg-hero p {{ margin: 0; color: #5a4a3a; font-size: 1.02rem; max-width: 560px; }}
.bg-flag {{ display: flex; width: 74px; height: 8px; border-radius: 6px; overflow: hidden; margin-top: .8rem;
           box-shadow: inset 0 0 0 1px rgba(0,0,0,.08); }}
.bg-flag span {{ flex: 1; }} .bg-flag span:nth-child(1) {{ background: #fff; }}
.bg-flag span:nth-child(2) {{ background: {GREEN}; }} .bg-flag span:nth-child(3) {{ background: {RED}; }}
.bg-hero.compact .bg-hero-inner {{ padding: .6rem 1.4rem .7rem; }}
.bg-hero.compact h1 {{ font-size: clamp(1.3rem, 3vw, 1.8rem); }}
.bg-hero.compact p, .bg-hero.compact .bg-flag {{ display: none; }}
.bg-hero.compact .bg-mart {{ width: 70px; height: 96px; }}

/* martenitsa swing */
.bg-mart {{ flex-shrink: 0; filter: drop-shadow(0 6px 6px rgba(107,62,31,.25)); }}
.bg-mart {{ animation: bg-sway 6s ease-in-out infinite; transform-origin: 50% 0; }}
@keyframes bg-sway {{ 0%,100% {{ transform: rotate(-2deg); }} 50% {{ transform: rotate(2deg); }} }}

/* rose petals */
.bg-petal {{
  position: absolute; top: -20px; z-index: 1; opacity: .75; pointer-events: none;
  background: radial-gradient(circle at 30% 30%, #ffc2d1, {ROSE} 70%);
  border-radius: 80% 0 80% 0; animation: bg-fall linear infinite;
}}
@keyframes bg-fall {{
  0% {{ transform: translate(0, -10px) rotate(0deg); opacity: 0; }}
  10% {{ opacity: .75; }}
  50% {{ transform: translate(25px, 120px) rotate(160deg); }}
  100% {{ transform: translate(-15px, 260px) rotate(340deg); opacity: 0; }}
}}

/* ------------------------------------------------------------------ city tiles */
.st-key-cities [data-testid="stHorizontalBlock"] {{ gap: .7rem; }}
.st-key-cities button {{
  width: 100%; min-height: 92px; border: none; border-radius: 18px; color: #fff; font-weight: 800;
  white-space: pre-line; line-height: 1.25; position: relative; overflow: hidden;
  box-shadow: 0 8px 18px -8px rgba(0,0,0,.35); transition: transform .18s ease, box-shadow .18s ease;
}}
.st-key-cities button > div {{ flex-direction: column; gap: .15rem; }}
.st-key-cities button p {{ font-size: 1.05rem; white-space: nowrap; overflow: visible; }}
.st-key-cities button::before {{
  order: 2; font-size: .74rem; font-weight: 600; opacity: .9; letter-spacing: .3px; margin-top: .1rem;
}}
.st-key-cities button {{ flex-direction: column; padding: .6rem .4rem 1rem; }}
.st-key-cities button::after {{  /* embroidered strip along the bottom of each tile */
  content: ""; position: absolute; left: 0; right: 0; bottom: 0; height: 9px; opacity: .9;
  background: url("{SHEVITSA_TILE}") repeat-x center / 9px 9px;
}}
.st-key-cities button:hover {{ transform: translateY(-4px) rotate(-1deg); box-shadow: 0 14px 24px -10px rgba(0,0,0,.45); color: #fff; }}
.st-key-cities button:active {{ transform: scale(.97); }}
{''.join(f'.st-key-city_{slug} button {{ background: linear-gradient(145deg, {a}, {b}); }} .st-key-city_{slug} button::before {{ content: "{tag}"; }}' for _, (_, slug, a, b, tag) in CITY_STYLE.items())}

/* ------------------------------------------------------------------ chat */
[data-testid="stChatMessage"] {{
  border-radius: 18px; padding: .9rem 1.1rem; margin-bottom: .7rem;
  background: #fffdf8; box-shadow: 0 6px 18px -12px rgba(107,62,31,.45), inset 0 0 0 1px rgba(107,62,31,.10);
  animation: bg-pop .35s ease-out backwards;  /* no lingering transform (it would trap position:fixed) */
}}
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]),
[data-testid="stChatMessage"]:has([aria-label="Chat message from user"]) {{
  background: linear-gradient(135deg, #eef8f3, #e3f3ec); box-shadow: inset 4px 0 0 {GREEN}, 0 6px 18px -12px rgba(0,104,76,.5);
}}
[data-testid="stChatMessage"]:has([aria-label="Chat message from assistant"]) {{
  box-shadow: inset 4px 0 0 {RED}, 0 6px 18px -12px rgba(107,62,31,.45), inset 0 0 0 1px rgba(107,62,31,.10);
}}
@keyframes bg-pop {{ from {{ opacity: 0; transform: translateY(8px) scale(.99); }} to {{ opacity: 1; transform: none; }} }}
[data-testid="stChatMessage"] strong {{ color: #8E1A0C; }}
[data-testid="stExpander"] details {{ border-radius: 14px; border: 1px dashed rgba(107,62,31,.35); background: rgba(251,245,233,.7); }}
[data-testid="stChatInput"] {{ border-radius: 18px; }}
[data-testid="stChatInput"] > div {{ border: 2px solid rgba(214,38,18,.35); border-radius: 18px; background: #fffdf8; }}
[data-testid="stChatInput"] > div:focus-within {{ border-color: {RED}; box-shadow: 0 0 0 4px rgba(214,38,18,.12); }}

/* loader: three hopping embroidery diamonds in flag colours */
.bg-loader {{ display: flex; align-items: center; gap: .9rem; padding: .3rem 0; color: #5a4a3a; font-weight: 700; }}
.bg-loader .d {{ width: 14px; height: 14px; transform: rotate(45deg); border-radius: 2px; animation: bg-hop 1s ease-in-out infinite; }}
.bg-loader .d:nth-child(1) {{ background: #fff; box-shadow: inset 0 0 0 2px #d8ccb4; }}
.bg-loader .d:nth-child(2) {{ background: {GREEN}; animation-delay: .15s; }}
.bg-loader .d:nth-child(3) {{ background: {RED}; animation-delay: .3s; }}
.bg-loader .dots {{ display: flex; gap: .5rem; }}
@keyframes bg-hop {{ 0%,100% {{ transform: translateY(0) rotate(45deg); }} 40% {{ transform: translateY(-9px) rotate(225deg); }} }}

/* booking celebration: red / white / green confetti */
.bg-confetti {{ position: fixed; inset: 0; pointer-events: none; z-index: 9999; overflow: hidden; }}
.bg-confetti i {{ position: absolute; top: -24px; width: 11px; height: 11px; border-radius: 2px; opacity: 0;
                  animation: bg-confetti 3.2s cubic-bezier(.25,.6,.4,1) forwards; }}
@keyframes bg-confetti {{
  0% {{ opacity: 1; transform: translateY(0) rotate(0); }}
  100% {{ opacity: 0; transform: translateY(105vh) translateX(var(--dx)) rotate(var(--rot)); }}
}}
.bg-cheer {{ font-family: 'Yeseva One', Georgia, serif; color: #00684C; font-size: 1.1rem; margin: .3rem 0 .4rem; }}

/* welcome card */
.bg-welcome {{
  border-radius: 18px; padding: 1rem 1.2rem; margin: .4rem 0 1rem; display: flex; gap: .9rem; align-items: flex-start;
  background: #fffdf8; box-shadow: inset 0 0 0 1px rgba(107,62,31,.12);
}}
.bg-eye {{
  flex-shrink: 0; width: 30px; height: 30px; border-radius: 50%; margin-top: 2px;
  background: radial-gradient(circle, #fffdf8 0 16%, {GREEN} 17% 36%, {OCHRE} 37% 58%, {CLAY} 59% 100%);
  box-shadow: 0 2px 6px rgba(107,62,31,.3);
}}
.bg-welcome b {{ color: {RED}; }}
.bg-welcome .bg-display {{ font-size: 1.1rem; color: {INK}; }}

/* ------------------------------------------------------------------ sidebar */
[data-testid="stSidebar"] > div:first-child {{
  background: linear-gradient(180deg, #fffaf0 0%, #f6ead2 100%);
  border-right: 1px solid rgba(107,62,31,.15);
}}
.bg-side-head {{ text-align: center; margin: -.4rem 0 .6rem; }}
.bg-side-head .bg-band {{ border-radius: 6px; }}
.bg-side-head h2 {{ margin: .5rem 0 0; font-size: 1.45rem; padding: 0; }}
.bg-side-head small {{ color: #7a6652; }}
.bg-side-title {{ font-family: 'Yeseva One', Georgia, serif; font-size: 1.05rem; margin: .4rem 0 .3rem; display: flex; align-items: center; gap: .45rem; }}
.bg-side-title::before {{ content: ""; width: 12px; height: 12px; transform: rotate(45deg); background: {RED}; box-shadow: 3px -3px 0 {GREEN}; }}
.st-key-examples button {{
  justify-content: flex-start; text-align: left; border-radius: 12px; border: 1px solid rgba(107,62,31,.18);
  background: #fffdf8; font-size: .86rem; transition: transform .15s ease, border-color .15s ease;
}}
.st-key-examples [data-testid="stElementContainer"]:nth-child(odd) button {{ border-left: 5px solid {RED}; }}
.st-key-examples [data-testid="stElementContainer"]:nth-child(even) button {{ border-left: 5px solid {GREEN}; }}
.st-key-examples button:hover {{ transform: translateX(3px); border-color: {RED}; color: {INK}; }}
.bg-status {{ font-size: .86rem; line-height: 1.6; }}
.bg-pill {{ display: inline-block; padding: .05rem .55rem; border-radius: 999px; font-weight: 700; font-size: .78rem; }}
.bg-pill.on {{ background: rgba(0,150,110,.14); color: #00684C; }}
.bg-pill.off {{ background: rgba(214,38,18,.12); color: #9E1B0F; }}

@media (max-width: 640px) {{
  .bg-hero-inner {{ padding: .9rem 1rem; }}
  .bg-mart {{ width: 76px; height: 104px; }}
  .bg-hero p {{ font-size: .95rem; }}
  .st-key-cities [data-testid="stHorizontalBlock"] {{ flex-wrap: nowrap !important; overflow-x: auto; padding-bottom: .4rem;
                                                      scroll-snap-type: x mandatory; }}
  .st-key-cities [data-testid="stColumn"] {{ min-width: 128px !important; flex: 0 0 128px !important; scroll-snap-align: start; }}
  .st-key-cities button {{ min-height: 84px; }}
}}
@media (prefers-reduced-motion: reduce) {{
  .bg-mart, .bg-petal, .bg-loader .d, .bg-confetti i, [data-testid="stChatMessage"] {{ animation: none !important; }}
  .bg-petal {{ display: none; }}
}}
</style>"""


# ------------------------------------------------------------------------------------------- HTML blocks
def hero(compact: bool = False) -> str:
    return f"""
<div class="bg-hero{' compact' if compact else ''}">
  <div class="bg-band"></div>
  {_petals()}
  <div class="bg-hero-inner">
    <div class="bg-hero-text">
      <span class="bg-kicker">Добре дошли · Welcome</span>
      <h1>Your <span class="g">Bulgaria</span> travel <span class="r">concierge</span></h1>
      <p>From the Roman stadium in Plovdiv to the Sea Gardens of Burgas and Varna: ask about sights, food,
         live weather and hotels, or let me plan the whole trip.</p>
      <div class="bg-flag"><span></span><span></span><span></span></div>
    </div>
    {martenitsa_img()}
  </div>
  <div class="bg-band"></div>
</div>"""


def welcome_card() -> str:
    fact = random.choice(FUN_FACTS)
    return f"""
<div class="bg-welcome">
  <div class="bg-eye"></div>
  <div>
    <div class="bg-display">Where shall we go first?</div>
    Tap a city above, pick a sample prompt in the sidebar, or just type your question below.<br/>
    <span style="color:#7a6652">💡 Did you know? {fact}</span>
  </div>
</div>"""


def loader() -> str:
    return (f'<div class="bg-loader"><div class="dots"><span class="d"></span><span class="d"></span>'
            f'<span class="d"></span></div><span>{random.choice(LOADING_LINES)}</span></div>')


def sidebar_head() -> str:
    return """
<div class="bg-side-head">
  <div class="bg-band"></div>
  <h2>🇧🇬 Concierge</h2>
  <small>Sofia · Plovdiv · Stara Zagora · Burgas · Varna</small>
</div>"""


def side_title(text: str) -> str:
    return f'<div class="bg-side-title">{text}</div>'


def status_line(label: str, ok: bool, detail: str) -> str:
    pill = '<span class="bg-pill on">online</span>' if ok else '<span class="bg-pill off">offline</span>'
    return f'<div class="bg-status"><b>{label}</b> {pill}<br/><span style="color:#7a6652">{detail}</span></div>'


def confetti() -> str:
    """Martenitsa-coloured confetti (pure CSS, fades out after ~3s). Render it outside chat bubbles."""
    rnd = random.Random()
    colors = ["#FFFFFF", GREEN, RED, RED, "#FFFFFF", ROSE]
    bits = []
    for _ in range(70):
        c = rnd.choice(colors)
        shape = "transform: rotate(45deg);" if rnd.random() < .5 else "border-radius: 50%;"
        bits.append(f'<i style="left:{rnd.randint(0, 100)}vw;background:{c};{shape}'
                    f'box-shadow: inset 0 0 0 1px rgba(0,0,0,.08);animation-delay:{rnd.uniform(0, .9):.2f}s;'
                    f'--dx:{rnd.randint(-120, 120)}px;--rot:{rnd.randint(-540, 540)}deg"></i>')
    return '<div class="bg-confetti">' + "".join(bits) + '</div>'


def cheer() -> str:
    return '<div class="bg-cheer">Наздраве! 🥂 Your stay is booked.</div>'
