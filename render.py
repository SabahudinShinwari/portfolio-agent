"""Turns the portfolio data into one complete HTML page. No AI is used here."""
import colorsys
import re
from html import escape

from portfolio import normalise

BACKGROUNDS = {"paper": "#FBFBF8", "bold": "#FFFFFF"}
PANELS = {"paper": "#F0F0EA", "bold": "#F1F2F4"}  # the colour of the project cards in the light styles
FONTS = {
    "paper": ("Newsreader:opsz,wght@6..72,400;6..72,500", "'Newsreader', Georgia, serif", "Source+Sans+3:wght@400;600",
              "'Source Sans 3', 'Segoe UI', sans-serif"),
    "night": ("Sora:wght@400;600", "'Sora', 'Segoe UI', sans-serif", "Figtree:wght@400;600",
              "'Figtree', 'Segoe UI', sans-serif"),
    "bold": ("Archivo:wght@500;800", "'Archivo', 'Arial Black', sans-serif", "Archivo:wght@400;500",
             "'Archivo', 'Segoe UI', sans-serif"),
}
PHOTO_SLOT = '<div class="photo" id="photo"></div>'


def _rgb(colour):
    return [int(colour[i:i + 2], 16) for i in (1, 3, 5)]


def _light(colour):
    parts = [c / 255 for c in _rgb(colour)]
    parts = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in parts]
    return 0.2126 * parts[0] + 0.7152 * parts[1] + 0.0722 * parts[2]


def contrast(a, b):
    high, low = sorted((_light(a), _light(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def readable(colour, background, target=4.5):
    """Make a colour darker or lighter, but keep its hue, until text in this colour is easy to read."""
    hue, light, strength = colorsys.rgb_to_hls(*(c / 255 for c in _rgb(colour)))
    end = 0 if _light(background) > 0.18 else 1
    for step in range(41):
        changed = shade(hue, light + (end - light) * step / 40, strength)
        if contrast(changed, background) >= target:
            return changed
    return changed


def shade(hue, light, strength):
    return "#" + "".join(f"{round(c * 255):02X}" for c in colorsys.hls_to_rgb(hue, light, strength))


def night_colours(accent):
    """A dark page that keeps the colour the person asked for: dark blue, dark green, dark red..."""
    hue, _, strength = colorsys.rgb_to_hls(*(c / 255 for c in _rgb(accent)))
    strength = min(strength, 0.58)
    return {name: shade(hue, light, strength) for name, light in (("bg", 0.125), ("panel", 0.185), ("line", 0.28))}


def mix(colour, other, part):
    """Move a colour a part of the way (0 to 1) to another colour."""
    return "#" + "".join(f"{round(a + (b - a) * part):02X}" for a, b in zip(_rgb(colour), _rgb(other)))


def own_colours(background, accent):
    """The person chose a colour for the whole page. Every text colour is made to fit it, so it stays easy to read."""
    light = _light(background) > 0.18
    ink = readable("#1B1D21" if light else "#FFFFFF", background, 7)
    if contrast(ink, background) > 9:
        panel = mix(background, ink, 0.07)
    else:  # there is no room to come closer to the text colour, so the cards go the other way
        panel = mix(background, "#FFFFFF" if light else "#000000", 0.18)
    hardest = min(background, panel, key=lambda c: contrast(ink, c))
    link = readable(accent, hardest)
    if min(contrast(link, background), contrast(link, panel)) < 4.5:
        link = ink  # a middle grey: the colour fits the page but not the cards
    return {"bg": background, "ink": ink, "soft": readable(mix(ink, background, 0.22), hardest),
            "line": mix(background, ink, 0.28), "panel": panel, "accent": link,
            "block": background, "on-block": ink}


CSS = """
*{box-sizing:border-box}html{scroll-behavior:smooth;scroll-padding-top:64px}@media(prefers-reduced-motion:reduce){html{scroll-behavior:auto}}
body{margin:0;background:var(--bg);color:var(--ink);font:400 17px/1.6 var(--body);-webkit-font-smoothing:antialiased;overflow-wrap:break-word}
h1,h2,h3{font-family:var(--head);line-height:1.15;margin:0;text-wrap:balance}p{margin:0;text-wrap:pretty}ul{margin:0;padding:0;list-style:none}
a{color:var(--accent);text-underline-offset:3px}a:focus-visible{outline:3px solid var(--accent);outline-offset:3px}
.wrap{width:min(1000px,100% - 48px);margin:0 auto}
nav{position:sticky;top:0;z-index:2;background:var(--bg);border-bottom:1px solid var(--line)}
nav .wrap{display:flex;gap:4px 28px;overflow-x:auto;scrollbar-width:none}nav .wrap::-webkit-scrollbar{display:none}
nav a{flex:none;padding:14px 0;color:var(--ink);text-decoration:none;font-size:16px}nav a:hover{color:var(--accent);text-decoration:underline}nav a:focus-visible{outline-offset:-3px}
.pic:empty{display:none}.pic summary{display:inline-block;margin-top:12px;cursor:zoom-in;list-style:none}.pic summary::-webkit-details-marker{display:none}
.pic img{display:block;max-width:min(100%,260px);max-height:190px;border:1px solid var(--line);border-radius:6px}.pic summary:focus-visible{outline:3px solid var(--accent);outline-offset:3px}
.pic [open] summary{position:fixed;inset:0;z-index:3;margin:0;padding:20px;display:grid;place-items:center;background:rgba(0,0,0,.86);cursor:zoom-out}
.pic [open] img{max-width:100%;max-height:calc(100vh - 40px);border:0}
.photo:empty{display:none}.photo img{display:block;width:132px;height:132px;object-fit:cover}
.links{display:flex;flex-wrap:wrap;gap:6px 22px;margin-top:22px}.contact .links{margin-top:0}
header .about{margin-top:20px;max-width:64ch}.headline{margin-top:10px;font-size:21px;line-height:1.4;max-width:46ch}
.item h3{font-size:20px}.meta{color:var(--soft);font-size:15.5px;margin-top:3px}.item p+p,.item .text{margin-top:8px;max-width:66ch}
.paper .certificates .item+.item{margin-top:18px}.certificates h3{font-size:18px!important}
.tech{margin-top:10px;color:var(--soft);font-size:15px}.item .links{margin-top:10px}
.skills div+div{margin-top:10px}.skills strong{font-weight:600}
footer{padding:36px 0 52px;color:var(--soft);font-size:15px}
.paper header{padding:88px 0 56px}.paper h1{font-size:clamp(42px,7vw,66px);font-weight:400;letter-spacing:-.015em}
.paper h2{font-size:25px;font-weight:400;color:var(--accent)}.paper h3{font-weight:500;font-size:22px}
.paper section{display:grid;grid-template-columns:210px 1fr;gap:32px;padding:38px 0;border-top:1px solid var(--line)}
.paper .item+.item{margin-top:30px}.paper .photo{margin-bottom:26px}.paper .photo img{border-radius:50%}
.night header{padding:84px 0 44px}.night h1{font-size:clamp(36px,6vw,56px);font-weight:600;letter-spacing:-.025em}
.night h2{font-size:22px;font-weight:600;margin-bottom:20px}.night h3{font-weight:600;font-size:18px}.night section{padding:34px 0}
.night .headline{color:var(--accent)}.night .photo{margin-bottom:24px}.night .photo img{border-radius:22px}
.projects .items{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,380px),1fr));gap:16px}
.projects .item{background:var(--panel);border-radius:14px;padding:24px}
.paper .projects .items{grid-template-columns:repeat(auto-fit,minmax(min(100%,300px),1fr))}
.paper .projects .item{border:1px solid var(--line);border-radius:10px}.paper .projects .item+.item{margin-top:0}
.bold .projects .item{border-radius:0;padding:22px 24px 24px}
.night section:not(.projects) .item{padding:18px 0;border-top:1px solid var(--line)}
.bold .top{background:var(--block);color:var(--on-block)}.bold header{padding:76px 0 68px}.bold header a{color:inherit}.bold header a:focus-visible{outline-color:currentColor}
.bold h1{font-size:clamp(46px,9.5vw,104px);font-weight:800;letter-spacing:-.045em;line-height:.95}
.bold .headline{font-size:24px;font-weight:500;margin-top:22px}.bold .photo{margin-bottom:28px}.bold .photo img{border-radius:0;width:150px;height:150px}
.bold h2{font-size:clamp(30px,4.6vw,46px);font-weight:800;letter-spacing:-.03em;margin-bottom:24px}.bold h3{font-weight:800;font-size:22px;letter-spacing:-.01em}
.bold section{padding:52px 0 10px}.bold .item{padding:20px 0;border-top:3px solid var(--ink)}
@media(max-width:680px){body{font-size:16.5px}.paper header,.night header,.bold header{padding-top:52px}.paper section{grid-template-columns:1fr;gap:16px}.wrap{width:min(1000px,100% - 40px)}}
@media(max-width:680px) and (hover:hover){html{scroll-padding-top:92px}nav .wrap{flex-wrap:wrap;padding:7px 0}nav a{padding:6px 0}}
@media print{nav{display:none}.bold .top{background:none;color:var(--ink)}}
"""


def _link(url, label):
    return f'<a href="{escape(url, quote=True)}" target="_blank" rel="noopener">{escape(label)}</a>'


def _items(section, items):
    html = []
    for item in items:
        parts = [f"<h3>{escape(item['title'])}</h3>"]
        meta = ", ".join(v for v in (item.get("organisation"), item.get("period")) if v)
        if meta:
            parts.append(f'<p class="meta">{escape(meta)}</p>')
        if item["description"]:
            parts.append(f'<p class="text">{escape(item["description"])}</p>')
        if item.get("tech"):
            parts.append(f'<p class="tech">Built with {escape(", ".join(item["tech"]))}</p>')
        links = [_link(item[f], label) for f, label in (("link", "View live"), ("repo", "View code")) if item.get(f)]
        if links:
            parts.append(f'<p class="links">{"".join(links)}</p>')
        if section == "certificates":
            parts.append(f'<div class="pic" id="pic-{item["id"]}"></div>')  # the browser puts the picture here
        html.append(f'<div class="item">{"".join(parts)}</div>')
    return f'<div class="items">{"".join(html)}</div>'


def _section(css_class, title, content):
    return f'<section class="{css_class}" id="{css_class}"><h2>{title}</h2>{content}</section>'


def render(raw):
    data = normalise(raw)
    profile, design = data["profile"], data["design"]
    style = design["style"]
    dark = style == "night"
    night = night_colours(design["accent"])
    background = night["bg"] if dark else BACKGROUNDS[style]
    panel = night["panel"] if dark else PANELS[style]
    accent = readable(design["accent"], panel)  # links are also inside the cards
    block = design["accent"]
    on_block = max(("#FFFFFF", "#111111"), key=lambda c: contrast(c, block))
    head_url, head, body_url, body = FONTS[style]
    variables = {
        "bg": background, "ink": "#EDF0F4" if dark else "#1B1D21", "soft": "#B4BCC9" if dark else "#5B616B",
        "line": night["line"] if dark else "#DEDFDA", "panel": panel, "accent": accent, "block": block,
        "on-block": on_block, "head": head, "body": body,
    }
    paper_vars = ""
    if design["background"]:
        variables.update(own_colours(design["background"], design["accent"]))
        # Printers leave the background out, so the text must be dark on paper.
        paper_vars = ("@media print{:root{--bg:#FFFFFF;--panel:#FFFFFF;--ink:#1B1D21;--soft:#5B616B;--line:#DEDFDA;"
                      f"--accent:{readable(design['accent'], '#FFFFFF')}}}}}")
    css_vars = ";".join(f"--{k}:{v}" for k, v in variables.items())
    name = profile["name"] or "Your name"

    contact = []
    if profile["email"]:
        contact.append(f'<a href="mailto:{escape(profile["email"], quote=True)}">{escape(profile["email"])}</a>')
    if profile["phone"]:
        # A tel: link, so people on a phone can tap the number to call. Only + and digits go into the link.
        number = ("+" if profile["phone"].lstrip().startswith("+") else "") + re.sub(r"\D", "", profile["phone"])
        contact.append(f'<a href="tel:{number}">{escape(profile["phone"])}</a>' if len(number.lstrip("+")) >= 6
                       else f"<span>{escape(profile['phone'])}</span>")
    contact += [_link(profile[f], label) for f, label in
                (("linkedin", "LinkedIn"), ("github", "GitHub"), ("website", "Website")) if profile[f]]

    top = [PHOTO_SLOT, f"<h1>{escape(name)}</h1>"]
    if profile["headline"]:
        top.append(f'<p class="headline">{escape(profile["headline"])}</p>')
    if profile["about"]:
        top.append(f'<p class="about">{escape(profile["about"])}</p>')
    if contact:
        top.append(f'<div class="links">{"".join(contact)}</div>')

    sections, menu = [], []
    if data["projects"]:
        menu.append(("projects", "Projects"))
        sections.append(_section("projects", "Projects", _items("projects", data["projects"])))
    if data["skills"]:
        groups = "".join(f'<div><strong>{escape(g["group"])}:</strong> {escape(", ".join(g["items"]))}</div>'
                         for g in data["skills"])
        menu.append(("skills", "Skills"))
        sections.append(_section("skills", "Skills", f'<div class="list">{groups}</div>'))
    for key, title in (("experience", "Experience"), ("education", "Education"),
                       ("certificates", "Certificates"), ("achievements", "Achievements")):
        if data[key]:
            menu.append((key, title))
            sections.append(_section(key, title, _items(key, data[key])))

    if contact and sections:
        menu.append(("contact", "Contact"))
        sections.append(_section("contact", "Contact", f'<div class="links">{"".join(contact)}</div>'))
    links = "".join(f'<a href="#{key}">{title}</a>' for key, title in menu)
    nav = f'<nav aria-label="Sections"><div class="wrap">{links}</div></nav>' if len(menu) > 1 else ""

    footer = escape(name) + (f", {escape(profile['location'])}" if profile["location"] else "")
    description = escape(profile["headline"] or f"Portfolio of {name}", quote=True)
    fonts = "&family=".join(dict.fromkeys((head_url, body_url)))
    policy = ("default-src 'none'; img-src data:; style-src 'unsafe-inline' https://fonts.googleapis.com; "
              "font-src https://fonts.gstatic.com; base-uri 'none'; form-action 'none'")
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="{policy}">
<title>{escape(name)} | Portfolio</title>
<meta name="description" content="{description}">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family={fonts}&display=swap">
<style>:root{{{css_vars}}}{CSS}{paper_vars}</style>
</head>
<body class="{style}">
{nav}
<div class="top"><header class="wrap">{"".join(top)}</header></div>
<main class="wrap">{"".join(sections)}</main>
<footer class="wrap">{footer}</footer>
</body>
</html>"""
