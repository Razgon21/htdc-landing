#!/usr/bin/env python3
"""Собирает длинные страницы сайта по одному шаблону.

  статьи:     content/articles/*.docx  →  articles/<slug>.html и articles/index.html
  документы:  content/legal/*.txt      →  terms.html, policy.html, consent.html

Запуск из корня проекта:  python3 tools/longreads.py
Нужен только Python 3.8+, без зависимостей.

Статьи — авторские тексты методолога. Генератор меняет только оформление: заголовки
из прописных переводит в обычный регистр, ставит неразрывный пробел перед тире, выделяет
вводные слова, заменяет заглушки ссылок настоящими адресами. Сам текст не правится.
"""
import html
import pathlib
import re
import zipfile
import xml.etree.ElementTree as ET

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = ROOT / "content"

# ---------------------------------------------------------------- реестр статей
# Порядок списка — рекомендуемый порядок чтения. Сначала инструменты: статьи о Plasma
# и инструкции опираются на статью об аватаре.
GROUPS = {
    "tools": ("Об инструментах", "Как устроены аватар компании, Plasma и управленческая инструкция: из чего они состоят, откуда берут данные и чем отличаются от привычных отчётов."),
    "method": ("О методе", "Почему решения не исполняются, хотя все согласились, на что опирается метод и какую работу в нём делает искусственный интеллект."),
}
ARTICLES = [
    dict(slug="avatar", group="tools", short="Аватар компании",
         dek="Модель, в которой производство, финансы, продажи и люди видны вместе. Из каких слоёв она состоит и как находит одно ограничение, которое держит всю систему.",
         example=("../example.html?doc=avatar", "Посмотреть пример аватара")),
    dict(slug="plasma", group="tools", short="Plasma: экран состояния компании",
         dek="Откуда экран берёт данные, что означают метрики вокруг сферы и её цвет, и что делать, когда показатель изменился.",
         example=("../example.html?doc=plasma", "Посмотреть пример экрана")),
    dict(slug="instruction", group="tools", short="Управленческая инструкция",
         dek="Документ о том, как человек встроится в компанию: что он несёт, что проверить в первые 60 дней и что делать, если прогноз не сбылся.",
         example=("../tools.html#instructions", "Посмотреть примеры инструкции")),
    dict(slug="attention", group="method", short="Главная идея метода",
         dek="Почему решения не исполняются и проблема остаётся, хотя люди меняются. И почему ключ к этому в том, куда направлено внимание команды.",
         example=None),
    dict(slug="ai", group="method", short="Искусственный интеллект в методе",
         dek="Как короткий опрос превращается в подробную картину, что делает модель и чего она не делает.",
         example=None),
    dict(slug="mission", group="method", short="Миссия в понедельник утром",
         dek="Два мастера у одного станка: как смысл работы виден в действиях и почему его нельзя спустить сверху.",
         example=None),
    dict(slug="science", group="method", short="На чём стоит метод",
         dek="Как связаны между собой блоки сайта, инструменты и эксперимент, и на какие научные работы опирается каждая связь.",
         example=None),
]

# Заглушки ссылок в текстах методолога → настоящие адреса (относительно articles/)
PLACEHOLDERS = {
    "аватар": ("../example.html?doc=avatar", "Посмотреть пример аватара компании"),
    "plasma": ("../example.html?doc=plasma", "Посмотреть пример экрана Plasma"),
    "плазму": ("../example.html?doc=plasma", "Посмотреть пример экрана Plasma"),
    "пример": ("../tools.html#instructions", "Посмотреть три примера управленческой инструкции"),
    "главную": ("../index.html#process", "Как проходит диагностика"),
    "диагностику": None,   # опросника на сайте пока нет: строка убирается (см. DRAFTS.md)
}

# Фразы, которые требуют решения команды: на странице подчёркнуты пунктиром, как прочие черновики
DRAFT_PHRASES = [
    "Данные компании обезличены в силу коммерческой тайны. Название изменено, показатели — реальные.",
]

# Заголовки, которые после перевода в обычный регистр нужно поправить вручную
HEADING_FIX = {
    "Как миссия связана с «держим форму, когда всё гнётся»": "Как миссия связана с «Держим форму, когда всё гнётся»",
}

# Слова, которые в заголовках остаются как в тексте
KEEP = ["V7", "ИИ", "HR", "KPI", "ИРК", "РМ", "ИФ", "КС", "CORE", "Plasma", "Плазма", "Шлюз", "Нано-Шлюз", "Франкл"]

# Реквизиты владельца сайта: одно место для всех документов. Пока черновик.
OPERATOR = "[полное наименование организации]"
REQUISITES = [
    ("Наименование", "[полное наименование организации]"),
    ("ИНН", "[ИНН]"),
    ("ОГРН", "[ОГРН или ОГРНИП]"),
    ("Адрес", "[адрес места нахождения]"),
    ("Электронная почта", "hello@htdc.example"),
]
AUTHOR = "Центр развития гуманитарных технологий"
YEAR = "2026"

# ---------------------------------------------------------------- общие куски страниц
FONTS = ('<link rel="preconnect" href="https://fonts.googleapis.com">\n'
         '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>\n'
         '<link href="https://fonts.googleapis.com/css2?family=Cormorant+Garamond:ital,wght@0,500;0,600;1,500&family=Golos+Text:wght@400;500;600&display=swap" rel="stylesheet">')
ICON = "<link rel=\"icon\" href=\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Crect width='32' height='32' fill='%2306080d'/%3E%3Ccircle cx='16' cy='16' r='10' fill='%23d6e6f5'/%3E%3C/svg%3E\">"

NAV = [("index.html#situations", "Ваша ситуация"), ("index.html#approach", "Подход"), ("index.html#process", "Как проходит"),
       ("index.html#formats", "Форматы"), ("tools.html", "Инструменты"), ("articles/index.html", "Статьи"),
       ("history.html", "Кто мы"), ("index.html#faq", "Вопросы")]


def head(p, title, description):
    return f"""<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(description)}">
<meta name="theme-color" content="#06080D">
<meta name="color-scheme" content="dark">
{ICON}
{FONTS}
<link rel="stylesheet" href="{p}styles.css">
</head>
<body>
<a class="skip" href="#main">К содержанию</a>
<div class="progress" aria-hidden="true"><i></i></div>

<div class="backdrop" aria-hidden="true">
  <canvas class="fog"></canvas>
  <canvas class="sphere"></canvas>
</div>
"""


def nav(p, current=None):
    links = []
    for href, label in NAV:
        mark = ""
        if href == current:
            mark = ' aria-current="page"'
        elif current and current.startswith("articles/") and href == "articles/index.html":
            mark = ' aria-current="true"'
        links.append(f'    <a href="{p}{href}"{mark}>{label}</a>')
    return f"""
<!-- На внутренних страницах шапка ведёт к разделам главной и на соседние страницы -->
<header class="nav" data-nav>
  <a class="nav__mark" href="{p}index.html" aria-label="HTDC, на главную">HTDC</a>
  <nav class="nav__links" id="nav-links" aria-label="Разделы сайта">
{chr(10).join(links)}
  </nav>
  <a class="btn btn--small nav__cta" href="{p}index.html#contact">Обсудить<span class="nav__more">&nbsp;диагностику</span></a>
  <button class="nav__toggle" type="button" aria-expanded="false" aria-controls="nav-links"><span class="sr-only">Меню</span></button>
</header>
"""


def footer(p, current=None):
    pages = [("index.html", "Главная"), ("tools.html", "Инструменты и примеры"), ("articles/index.html", "Статьи"), ("history.html", "История подхода")]
    legal = [("terms.html", "Пользовательское соглашение"), ("policy.html", "Политика обработки персональных данных"), ("consent.html", "Согласие на обработку персональных данных")]
    here = ' aria-current="page"'
    row = lambda items: "\n".join(f'    <a class="link" href="{p}{h}"{here if h == current else ""}>{t}</a>' for h, t in items)
    return f"""
<footer class="footer">
  <p class="footer__mark" aria-hidden="true">HTDC</p>
  <nav class="footer__nav" aria-label="Страницы сайта">
{row(pages)}
  </nav>
  <nav class="footer__legal" aria-label="Правовая информация">
{row(legal)}
  </nav>
  <div class="footer__row">
    <p>Human Technology &amp; Development Center. Организационная диагностика.</p>
    <p>Владелец сайта: <span class="draft">наименование, ИНН, ОГРН</span></p>
    <p><a class="link" href="mailto:hello@htdc.example"><span class="draft">hello@htdc.example</span></a></p>
    <p>© {YEAR}</p>
  </div>
  <p class="footer__proto">Прототип. Пунктиром подчёркнуты черновые данные для согласования.</p>
</footer>

<script src="{p}main.js" defer></script>
</body>
</html>
"""


def esc(s):
    return html.escape(s, quote=True)


def typo(s):
    """Неразрывный пробел перед тире: тире не начинает строку."""
    return s.replace(" — ", "&nbsp;— ").replace(" —,", "&nbsp;—,")


def inline(s):
    """Экранирование, **жирный**, [текст](ссылка), [[черновик]], тире."""
    s = esc(s)
    s = re.sub(r"\[\[(.+?)\]\]", r'<span class="draft">\1</span>', s)
    s = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", r'<a class="link" href="\2">\1</a>', s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    return typo(s)


def words(text):
    return len(re.findall(r"[\wЁё-]+", text))


def minutes(n):
    m = max(1, round(n / 180))
    if m % 10 == 1 and m % 100 != 11:
        w = "минута"
    elif 2 <= m % 10 <= 4 and not 12 <= m % 100 <= 14:
        w = "минуты"
    else:
        w = "минут"
    return f"{m} {w}"


def toc(sections):
    items = "\n".join(f'          <li><a href="#{s["id"]}">{s["toc"]}</a></li>' for s in sections if s.get("toc"))
    return f"""      <details class="toc" open data-toc>
        <summary>Содержание</summary>
        <ol role="list">
{items}
        </ol>
      </details>"""


def read_row(a, num=None, p=""):
    n = f'<span class="read__num">{num:02d}</span>' if num else ""
    return f"""      <li>
        <a class="read" href="{p}{a['slug']}.html">
          {n}<span class="read__title">{esc(a['short'])}</span>
          <span class="read__dek">{esc(a['dek'])}</span>
          <span class="read__meta">{a['minutes']} · {esc(a['audience_short'])}</span>
        </a>
      </li>"""


# ---------------------------------------------------------------- разбор статьи
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def docx_paragraphs(path):
    with zipfile.ZipFile(path) as z:
        root = ET.fromstring(z.read("word/document.xml"))
    out = []
    for p in root.iter(W + "p"):
        text = []
        for node in p.iter():
            if node.tag == W + "t":
                text.append(node.text or "")
            elif node.tag == W + "tab":
                text.append(" ")
            elif node.tag == W + "br":
                text.append("\n")
        s = "".join(text).strip()
        if s:
            out.extend(x.strip() for x in s.split("\n") if x.strip())
    return out


def is_caps(s):
    letters = [c for c in s if c.isalpha()]
    return len(letters) >= 4 and sum(c.isupper() for c in letters) / len(letters) > 0.85


def sentence_case(s):
    s = s.lower()
    s = re.sub(r"^([^\wЁё]*)(\w)", lambda m: m.group(1) + m.group(2).upper(), s)
    s = re.sub(r"([.!?]\s+)(\w)", lambda m: m.group(1) + m.group(2).upper(), s)
    for word in KEEP:
        s = re.sub(r"(?<![\w-])" + re.escape(word) + r"(?!\w)", word, s, flags=re.I)
    return HEADING_FIX.get(s, s)


ORDINALS = r"(Первое|Второе|Третье|Четвёртое|Пятое|Шестое|Седьмое|Первый|Второй|Третий|Четвёртый|Пятый|Шестой|Седьмой|Восьмой)"
LEAD_INS = [
    re.compile(ORDINALS + r"\.\s"),                                        # «Первое. Посмотрите…»
    re.compile(ORDINALS + r" (уровень|слой|источник|шаг)[^.]*?\.\s"),       # «Первый слой — плазма.»
    re.compile(r"[А-ЯЁ][а-яё]+ [А-ЯЁ][а-яё]+ \([^)]*\)\.\s"),             # «Герберт Саймон (Нобелевская премия 1978).»
    re.compile(r"Научное основание\.\s"),
    re.compile(r"[А-ЯЁ][а-яё-]+ \(ИРК [^)]+\)\.\s"),                       # «Бордовый (ИРК 21–40).»
    re.compile(r"От \d+ до \d+ — [а-яё]+\.\s"),                            # «От 0 до 20 — застой.»
    re.compile(r"(Воля|Концентрация|Смысл|Сомнения|Страх ошибиться)\.\s"),
]


def paragraph(s):
    """Один абзац статьи → HTML."""
    plain = s.replace("**", "")
    # Целиком жирная короткая строка — подзаголовок внутри раздела
    if s.startswith("**") and s.endswith("**") and s.count("**") == 2 and len(plain) < 70:
        return f"<h3>{typo(esc(plain.rstrip('.')))}</h3>"
    if " = " in plain and ("×" in plain or "/" in plain):
        return f'<p class="formula">{typo(esc(plain))}</p>'
    body = inline(s)
    if not s.startswith("**"):
        for rx in LEAD_INS:
            m = rx.match(s)
            if m:
                lead = inline(m.group(0).rstrip())
                body = f"<strong>{lead}</strong> " + inline(s[m.end():])
                break
    for phrase in DRAFT_PHRASES:
        body = body.replace(inline(phrase), f'<span class="draft">{inline(phrase)}</span>')
    body = body.replace("Или напишите нам&nbsp;—", 'Или <a class="link" href="../index.html#contact">напишите нам</a>&nbsp;—')
    return f"<p>{body}</p>"


def parse_article(path):
    title = audience = None
    sections = [dict(id=None, toc=None, label=None, blocks=[])]
    text = []
    for s in docx_paragraphs(path):
        plain = s.replace("**", "").strip()
        if re.fullmatch(r"[-—_\s]+", plain):
            continue
        if plain in (AUTHOR, YEAR) or plain.startswith("Методология V7 ·"):
            continue                                   # колофон собирается в шаблоне
        if title is None and is_caps(plain):
            title = sentence_case(plain)
            continue
        if audience is None and plain.startswith("Статья для"):
            audience = plain
            continue
        if is_caps(plain):
            label = None
            m = re.match(r"(ЧАСТЬ [IVXLC]+)\.\s*(.+)", plain) or re.match(r"(МОСТ \w+):\s*(.+)", plain)
            if m:
                label, plain = m.group(1).capitalize(), m.group(2)
                label = re.sub(r"\b([ivxlc]+)$", lambda r: r.group(1).upper(), label)
            head = sentence_case(plain)
            sections.append(dict(id=f"r{len(sections)}", toc=typo(esc(head)), label=label, title=head, blocks=[]))
            text.append(head)
            continue
        link = re.search(r"\[ссылка на ([^\]]+)\]", plain)
        if link:
            # Предложение со ссылкой становится строкой списка ссылок, текст перед ним остаётся абзацем
            before = re.sub(r"[^.!?]*\[ссылка на [^\]]+\][^.!?]*[.!?]?\s*$", "", s).strip()
            if before:
                text.append(before.replace("**", ""))
                sections[-1]["blocks"].append(("p", paragraph(before)))
            target = PLACEHOLDERS[link.group(1).strip().lower()]
            if target:
                sections[-1]["blocks"].append(("link", target))
            continue
        text.append(plain)
        sections[-1]["blocks"].append(("p", paragraph(s)))
    return title, audience, [x for x in sections if x["blocks"] or x["id"]], " ".join(text)


def render_blocks(blocks):
    out, links = [], []
    for kind, value in blocks + [("end", None)]:
        if kind == "link":
            links.append(value)
            continue
        if links:
            items = "\n".join(f'          <li><a class="link" href="{h}">{esc(t)}</a></li>' for h, t in links)
            out.append(f'        <ul class="doc-links" role="list">\n{items}\n        </ul>')
            links = []
        if kind == "p":
            out.append("        " + value)
    return "\n".join(out)


def render_sections(sections):
    out = []
    for s in sections:
        if s["id"]:
            label = f'<span class="prose__label">{esc(s["label"])}</span>' if s.get("label") else ""
            out.append(f'      <section class="prose__part" aria-labelledby="{s["id"]}">\n        <h2 id="{s["id"]}">{label}{typo(esc(s["title"]))}</h2>')
        else:
            out.append('      <section class="prose__part prose__intro">')
        out.append(render_blocks(s["blocks"]))
        out.append("      </section>")
    return "\n".join(out)


def audience_short(audience):
    s = audience.replace("Статья для ", "для ")
    return s


def build_articles():
    for a in ARTICLES:
        title, audience, sections, text = parse_article(SRC / "articles" / f"{a['slug']}.docx")
        a.update(title=title, audience=audience, sections=sections, minutes=minutes(words(text)), audience_short=audience_short(audience))
    order = ARTICLES
    for i, a in enumerate(order):
        group_name = GROUPS[a["group"]][0]
        nxt = [order[(i + 1) % len(order)], order[(i + 2) % len(order)]]
        example = a["example"]
        actions = '          <a class="btn" href="../index.html#contact">Обсудить вашу ситуацию</a>'
        if example:
            actions += f'\n          <a class="link" href="{example[0]}">{example[1]}</a>'
        else:
            actions += '\n          <a class="link" href="index.html">Все статьи</a>'
        page = head("../", f"{a['short']}. Статья HTDC", a["dek"]) + nav("../", f"articles/{a['slug']}.html") + f"""
<main id="main">

  <!-- Сфера на длинных страницах: крупный размытый свет за шапкой. data-pin держит её здесь,
       она уезжает вместе с шапкой и не идёт за текстом -->
  <section class="doc-head" data-fog="0.8">
    <div class="doc-head__halo" data-anchor="halo" data-pin aria-hidden="true"></div>
    <div class="doc-head__main">
      <p class="crumb"><a class="link" href="index.html">Все статьи</a></p>
      <p class="doc-head__kicker">{group_name} · {i + 1} из {len(order)}</p>
      <h1 class="doc-head__title{' doc-head__title--long' if len(a['title']) > 70 else ''}" id="doc-title">{typo(esc(a['title']))}</h1>
      <p class="lead doc-head__lead">{esc(a['audience'])}.</p>
      <dl class="doc-head__meta">
        <div><dt>Время чтения</dt><dd>{a['minutes']}</dd></div>
        <div><dt>Автор</dt><dd>{AUTHOR}</dd></div>
      </dl>
    </div>
  </section>

  <section class="doc" data-fog="0.28">
    <aside class="doc__aside" aria-label="Содержание статьи">
{toc(a['sections'])}
    </aside>
    <article class="prose" aria-labelledby="doc-title">
{render_sections(a['sections'])}
      <p class="prose__colophon">{AUTHOR} · {YEAR}</p>
    </article>
  </section>

  <section class="library library--next" aria-labelledby="next-title" data-fog="0.5">
    <div class="split head">
      <h2 id="next-title" class="h2">Читать дальше</h2>
    </div>
    <ol class="reads" role="list">
{chr(10).join(read_row(n, order.index(n) + 1) for n in nxt)}
    </ol>
  </section>

  <section class="closing" data-fog="0.9">
    <div class="split">
      <div class="closing__text">
        <h2 class="h2">Проверить на своей компании</h2>
        <p class="lead">Расскажите, что происходит. На первой встрече разберём, где может быть ограничение и с чего начать: с диагностики, инструкции или экрана.</p>
        <div class="closing__actions">
{actions}
        </div>
      </div>
    </div>
  </section>

</main>
""" + footer("../")
        (ROOT / "articles" / f"{a['slug']}.html").write_text(page, encoding="utf-8")

    groups = []
    for key, (name, lead) in GROUPS.items():
        rows = "\n".join(read_row(a, order.index(a) + 1) for a in order if a["group"] == key)
        groups.append(f"""
  <section class="library" id="{key}" aria-labelledby="g-{key}" data-fog="0.5">
    <div class="split head">
      <h2 id="g-{key}" class="h2">{name}</h2>
      <p class="lead">{lead}</p>
    </div>
    <ol class="reads" role="list">
{rows}
    </ol>
  </section>""")
    page = head("../", "Статьи HTDC: инструменты и метод", "Статьи для собственника, генерального директора и управленческой команды: как устроены аватар компании, Plasma и управленческая инструкция и на чём стоит метод HTDC.") + nav("../", "articles/index.html") + f"""
<main id="main">

  <section class="split page-head" data-fog="0.85">
    <div class="page-head__text">
      <p class="crumb"><a class="link" href="../index.html#articles">На главную</a></p>
      <h1 class="page-head__title">Статьи</h1>
      <p class="lead">Для тех, кто хочет разобраться глубже: как устроены наши инструменты и на чём стоит метод. Тексты написаны для собственника, генерального директора и управленческой команды.</p>
      <p class="page-head__hint">Если читаете впервые, начните со статьи об аватаре компании: остальные опираются на неё.</p>
    </div>
    <div class="page-head__orb" data-anchor="pearl" aria-hidden="true"></div>
  </section>
{"".join(groups)}

  <section class="closing" data-fog="0.9">
    <div class="split">
      <div class="closing__text">
        <h2 class="h2">Остались вопросы?</h2>
        <p class="lead">Их удобнее разобрать на первой встрече, на примере вашей компании. Она ни к чему не обязывает.</p>
        <div class="closing__actions">
          <a class="btn" href="../index.html#contact">Обсудить вашу ситуацию</a>
          <a class="link" href="../tools.html">Посмотреть примеры инструментов</a>
        </div>
      </div>
      <div class="closing__orb" data-anchor="beacon" aria-hidden="true"></div>
    </div>
  </section>

</main>
""" + footer("../", None)
    (ROOT / "articles" / "index.html").write_text(page, encoding="utf-8")
    return order


# ---------------------------------------------------------------- правовые документы
LEGAL = ["terms", "policy", "consent"]


def requisites():
    rows = "\n".join(f'          <div><dt>{k}</dt><dd><span class="draft">{esc(v)}</span></dd></div>' for k, v in REQUISITES)
    return f'        <dl class="requisites">\n{rows}\n        </dl>'


def parse_legal(path):
    meta, body = path.read_text(encoding="utf-8").split("\n---\n", 1)
    info = dict(line.split(": ", 1) for line in meta.strip().splitlines())
    sections, n = [], 0
    for chunk in re.split(r"\n\s*\n", body.strip()):
        chunk = chunk.strip()
        if chunk.startswith("## "):
            n += 1
            t = chunk[3:].strip()
            sections.append(dict(id=f"p{n}", title=t, toc=typo(esc(t)), blocks=[]))
            continue
        chunk = chunk.replace("{{operator}}", f"[[{OPERATOR}]]")
        if chunk == "{{requisites}}":
            sections[-1]["blocks"].append(requisites())
        elif chunk.startswith("- "):
            items = "\n".join(f"          <li>{inline(x[2:].strip())}</li>" for x in chunk.splitlines())
            sections[-1]["blocks"].append(f'        <ul class="prose__list" role="list">\n{items}\n        </ul>')
        else:
            m = re.match(r"(\d+\.\d+\.)\s+(.*)", chunk, re.S)
            if m:
                sections[-1]["blocks"].append(f'        <p class="clause"><span class="clause__n">{m.group(1)}</span> <span>{inline(m.group(2))}</span></p>')
            else:
                sections[-1]["blocks"].append(f"        <p>{inline(chunk)}</p>")
    return info, sections


def build_legal():
    titles = {name: parse_legal(SRC / "legal" / f"{name}.txt")[0]["short"] for name in LEGAL}
    for name in LEGAL:
        info, sections = parse_legal(SRC / "legal" / f"{name}.txt")
        parts = "\n".join(
            f'      <section class="prose__part" aria-labelledby="{s["id"]}">\n        <h2 id="{s["id"]}">{typo(esc(s["title"]))}</h2>\n' + "\n".join(s["blocks"]) + "\n      </section>"
            for s in sections)
        others = "\n".join(f'        <li><a class="link" href="{o}.html">{titles[o]}</a></li>' for o in LEGAL if o != name)
        page = head("", f"{info['title']} · HTDC", info["description"]) + nav("", None) + f"""
<main id="main">

  <section class="doc-head doc-head--legal" data-fog="0.7">
    <div class="doc-head__halo" data-anchor="halo" data-pin aria-hidden="true"></div>
    <div class="doc-head__main">
      <p class="crumb"><a class="link" href="index.html">На главную</a></p>
      <p class="doc-head__kicker">Правовая информация</p>
      <h1 class="doc-head__title" id="doc-title">{esc(info['title'])}</h1>
      <p class="lead doc-head__lead">{esc(info['lead'])}</p>
      <dl class="doc-head__meta">
        <div><dt>Редакция</dt><dd>от {info['updated']}</dd></div>
        <div><dt>Действует</dt><dd>с момента публикации</dd></div>
      </dl>
    </div>
  </section>

  <section class="doc doc--legal" data-fog="0.22">
    <aside class="doc__aside" aria-label="Разделы документа">
{toc(sections)}
      <div class="doc__related">
        <p class="doc__related-title">Другие документы</p>
        <ul role="list">
{others}
        </ul>
      </div>
    </aside>
    <article class="prose prose--legal" aria-labelledby="doc-title">
{parts}
    </article>
  </section>

</main>
""" + footer("", f"{name}.html")
        (ROOT / f"{name}.html").write_text(page, encoding="utf-8")


if __name__ == "__main__":
    (ROOT / "articles").mkdir(exist_ok=True)
    done = build_articles()
    build_legal()
    for a in done:
        print(f"articles/{a['slug']}.html  {a['minutes']:>10}  {len([s for s in a['sections'] if s['id']])} разделов  {a['title']}")
    print("terms.html, policy.html, consent.html")
