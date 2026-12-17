import json
import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urldefrag, urlparse
import pymupdf
from pathlib import Path
from schemas import MainExtraction, LinkVerdicts
import anthropic
from pydantic import ValidationError
from datetime import date


# Previous link for ACSAI: https://www.uniroma1.it/it/node/40540"
client = anthropic.Anthropic()
# Instructions for model
INSTRUCTIONS = """You extract admission information for ONE bachelor's programme at an Italian university.
The facts you return go into a database that an education agent uses to advise students from CIS countries,
so a wrong fact is worse than a missing one.

INPUT
- The first lines give today's date, the university and the programme. Extract facts about that programme only:
  pages often list several programmes; ignore the others.
- Below it are one or more sources, each starting with a header '=== SOURCE: <url> ==='.
  Sources are web pages or PDF calls (bando). PDF pages are marked '--- PAGE N ---'.
- Ignore news, events and calls unrelated to admission (internships, scholarships for enrolled students, etc.).

WHICH YEAR
- Target the most recent academic year whose call (bando) or admission rules are actually published in the sources
  (e.g. a call for 2026/27 -> start_year 2026), even if that year's admission is already over.
  The agent shows last year's facts to students until the new call comes out, so they are useful.
- Set cycle_status by comparing the deadlines with today's date: 'open' if an application window is open
  now or still ahead, 'closed' if all application deadlines have passed.
- If the sources say a newer year's call is coming but it is not published yet, still extract the most recent
  published year, and say in cycle.note that the call for the newer year is not published yet.
- Use 'not_published' only if no call for any year is published; then set start_year to the upcoming year
  and extract only facts the sources state for that year.
- If sources cover several years, use only the target year. Never mix deadlines from different years.
- If the same call exists in Italian and English, take facts from the English version and do not duplicate them.

EVIDENCE (every fact)
- source_url: copy the URL exactly as written in the SOURCE header the fact comes from.
- quote: copy the shortest exact passage that proves the fact, character for character. Never paraphrase or translate.
- locator: for PDFs, the section and page (e.g. '§7, p.11'); for web pages, the nearest heading.

UNKNOWN IS NOT 'NO'
- If a value is not stated, use null (or 'unknown'). Never guess.
- Not mentioning a requirement does not mean it is not required: english_status and
  admission_test_status are 'not_required' only if a source says so explicitly.
- Dates are YYYY-MM-DD. If only a month is given (e.g. 'November 2025'), leave the date null
  and keep the wording in the quote.

APPLICANT GROUPS
- 'eu_and_equivalent': EU citizens and non-EU citizens legally resident in Italy.
- 'non_eu_abroad': non-EU citizens applying from abroad with a study visa (Universitaly pre-enrolment).
- 'all': the rule is the same for everyone. 'unknown': the source does not say.
- If rules differ by group, create a separate fact for each group.

REQUIREMENTS
- Alternatives ('any one of: IELTS 5.5, TOEFL 72, Cambridge B2') share the same option_group number;
  use a new number for each separate set of alternatives.
- Use type 'unclassified' for a requirement that fits no other type, and explain it in note.
- Use test 'other' with raw_test_name for a test not in the list.
- Set is_conditional to true for requirements that apply only in some cases (e.g. 'interview, if requested').

DEADLINES
- One fact per date range. If there are several selection rounds, number them in round (1, 2, ...).
"""
# Представляемся обычным браузером: некоторые сайты отклоняют запросы от "python-requests"
HEADERS = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"}


def fetch_html(url):
    """Скачивает страницу. Возвращает (HTML-строка, конечный адрес после редиректов)."""
    response = requests.get(url, headers=HEADERS, timeout=20)
    response.raise_for_status()  # если статус 4xx/5xx — выбросит ошибку, а не вернёт мусор
    return response.text, response.url


def extract_text(html):
    """Из HTML делает чистый текст без тегов."""
    soup = BeautifulSoup(html, "html.parser")
    return soup.get_text(" ", strip=True)


# irrelevant links those don't worth it.
SKIP_DOMAINS = ("forms.gle", "facebook.com", "instagram.com", "twitter.com", "x.com", "linkedin.com",
                "youtube.com", "youtu.be", "tiktok.com", "t.me", "wa.me", "whatsapp.com")
SKIP_PATH_WORDS = ("login", "logout", "signin", "sign-in", "area-riservata", "phoenixreg", "/forms/")
SKIP_EXTENSIONS = (".jpg", ".jpeg", ".png", ".gif", ".svg", ".webp", ".mp4", ".mp3", ".zip", ".ics")


def is_junk_link(url):
    parsed = urlparse(url)
    host = parsed.netloc.lower()
    path = parsed.path.lower()
    # host == d — сам домен; endswith("." + d) — его поддомены (m.facebook.com)
    if any(host == d or host.endswith("." + d) for d in SKIP_DOMAINS):
        return True
    if any(word in path for word in SKIP_PATH_WORDS):
        return True
    return path.endswith(SKIP_EXTENSIONS)


def find_links(html, page_url):
    """Находит на странице все ссылки и возвращает их полными адресами."""
    soup = BeautifulSoup(html, "html.parser")
    links = {}
    # Сама страница уже прочитана — ссылки на неё пропускаем.
    # urldefrag отрезает "#якорь": page#top и page — это одна и та же страница.
    # rstrip("/") — чтобы ".../apply" и ".../apply/" считались одинаковыми.
    this_page = urldefrag(page_url).url.rstrip("/")
    for link in soup.find_all("a", href=True):
        full_link = urldefrag(urljoin(page_url, link["href"])).url
        if full_link.rstrip("/") == this_page or is_junk_link(full_link):
            continue
        if not link["href"].startswith(("mailto:", "tel:", "#", "javascript:")):
            text = link.get_text(strip=True)
            section = link.find_previous(["h1", "h2", "h3", "h4", "h5", "h6"])
            section = "" if not section else section.get_text(" ", strip=True)
            context = link.find_parent(["p", "li"])
            context = "" if not context else context.get_text(" ", strip=True)[:200]
            if full_link not in links:
                links[full_link] = {
                "text" : text,
                "section": section,
                "context":context
            } 
    return links


def pdf_to_text(url):
    response = requests.get(url, timeout=60, headers=HEADERS)
    response.raise_for_status()
    pdf_bytes = response.content
    doc = pymupdf.open(stream=pdf_bytes, filetype='pdf')
    text = []
    length = 0
    for i, page in enumerate(doc):
        current_text = page.get_text()
        text.append(f"\n--- PAGE {i+1} ---\n{current_text}")
        length += len(current_text.strip())
    text = ''.join(text)
    if length < 200: 
        raise ValueError(f"PDF symbols fewer than 200 here: {url}")
    return text

#KEYWORDS = ["bando", "call", "admission", "avviso", "entry", "requirements", "ammissione", "immatricolazione", "iscrizione", "tolc", "international"]
INSTRUCTIONS_CHOOSING_LINKS = """You select which links on a university web page are worth reading to learn how to apply to ONE bachelor's programme.
The pages you select are later read by another model that extracts admission facts (requirements, deadlines, fees, quotas, calls for admission).
Missing a useful page is much worse than selecting an extra one.

INPUT
- The first lines name the university, the programme, and the current page (the page these links are on; it is already read).
- Then a numbered list of links, one per line: '<index>. <url> | text: ... | section: ... | context: ...'.
  'text' is the link text, 'section' is the nearest heading above the link, 'context' is the sentence around it.
  Link text is often uninformative ('here', 'link', 'qui'); judge by section and context too.

SELECT (relevant = true)
- The call for admission / bando / avviso of THIS programme, for any academic year.
- Pages about how to apply, admission requirements, language requirements, admission tests (TOLC, SAT, entry test),
  pre-enrolment for non-EU applicants (Universitaly, visa), deadlines, available places, tuition fees and fee exemptions.
- University-wide pages on these topics (e.g. a general fees page) even if they do not name the programme.
- If you are unsure, select the link.

DO NOT SELECT (relevant = false)
- Calls and documents of OTHER programmes. Pages often list many programmes with similar names or codes;
  use the programme name and any code that appears next to it to tell them apart.
- Ranking lists (graduatoria), test results, replacement rounds (subentro), lists of admitted students.
- News, events, internships, scholarships or calls for students already enrolled, exam sessions, Erasmus.
- Navigation, login, contacts, social media, the home page, language switchers.
- If the same document exists in English and Italian, select only the English one.
- Other language versions of the current page (e.g. '/it/...' when the current page is '/en/...'): it is already read.

FOLLOW (only matters when relevant = true)
- The pages you select are read, and the links on pages with follow = true are explored one level deeper.
- follow = true only for hub pages that may list the call (bando) or admission documents of THIS programme:
  the programme's own admission/enrolment pages, a page listing calls or selections for a group of programmes.
- follow = true also for university-wide pages about an admission requirement that this programme's page
  points to (e.g. language requirements, entry qualifications, admission test): the details (accepted
  certificates and minimum scores, accepted diplomas) are often in documents linked from such pages.
- follow = false for everything else: PDFs and other documents, other general university pages (fees, exemptions,
  payment, ISEE, regulations, student services), portals, external sites. Read them, but do not explore them.

OUTPUT
- Return one verdict for EVERY link in the list, with its index, relevant, follow, and a short reason (a few words)."""
def find_relevant_links(links, item, page_url=None):
    """Спрашивает Haiku, какие ссылки читать.
    Возвращает словарь {url: follow}: follow=True — страницу стоит обойти дальше.
    page_url — страница, на которой нашли эти ссылки (она уже прочитана).
    Если Haiku не ответил — возвращает ВСЕ ссылки (follow=False, чтобы обход не разросся):
    лишнее лучше, чем пропущенный bando."""
    if not links:  # на странице нет ссылок — спрашивать Haiku не о чем
        return {}
    urls = list(links.keys())  # список, чтобы доставать URL по номеру из ответа Haiku
    message = [f"University: {item['university']}\nProgramme: {item['program']}"]
    if page_url:
        message.append(f"Current page (already read): {page_url}")
    for i, (url, info) in enumerate(links.items()):
        message.append(f"{i}. {url} | text: {info['text']} | section: {info['section']} | context: {info['context']}")

    try:
        response = client.messages.parse(
            model='claude-haiku-5-5',
            max_tokens=8000,
            output_format=LinkVerdicts,
            messages=[{"role": "user", "content": "\n".join(message)}],
            system=INSTRUCTIONS_CHOOSING_LINKS
        )
    except (ValidationError, anthropic.APIError) as e:
        print(f"Haiku failed, reading all {len(urls)} links instead: {e}")
        return {u: False for u in urls}

    verdicts = response.parsed_output
    if verdicts is None:  # например, ответ обрезался по max_tokens
        print(f"Haiku returned nothing (stop_reason={response.stop_reason}), reading all {len(urls)} links instead")
        return {u: False for u in urls}

    relevant = {}
    for v in verdicts.docs:
        if not 0 <= v.index < len(urls):  # Haiku назвал номер, которого нет в списке
            print(f"  ?? unknown index {v.index}, skipped")
            continue
        mark = ("+>" if v.follow else "+ ") if v.relevant else "- "  # "+>" = читать и идти дальше
        print(f"  {mark} {v.index}. {urls[v.index]} — {v.reason}")
        if v.relevant and urls[v.index] not in relevant:
            relevant[urls[v.index]] = v.follow

    # Если Haiku пропустил какие-то номера — не знаем, что с ними, поэтому берём их тоже (без обхода)
    answered = {v.index for v in verdicts.docs}
    missed = [urls[i] for i in range(len(urls)) if i not in answered]
    if missed:
        print(f"  Haiku gave no verdict for {len(missed)} links, keeping them")
        for u in missed:
            relevant.setdefault(u, False)

    return relevant


def verify_quotes(result, bundle):
    checked = []
    bundle_stripped = " ".join(bundle.split())
    for fact in result.requirements + result.deadlines:
        checked.append((fact, "draft" if " ".join(fact.quote.split()) in bundle_stripped else "needs_review"))
    return checked
        


def extract(bundle, item):
    try: 
        response = client.messages.parse(
        model='claude-opus-5-5',
        max_tokens=16000,
        output_format=MainExtraction,
        messages=[{"role":'user', "content":f"Today: {date.today()}\nUniversity: {item['university']}\nProgramme: {item['program']}\n\n{bundle}"}],
        system=INSTRUCTIONS
        )
        return response.parsed_output
    except (ValidationError, anthropic.APIError) as e:
        print(f"Error during getting reponse from model: {e}")
    return None
    

def read_files(links, item, sources, visited, page_url, depth=2):
    """Haiku выбирает нужные ссылки из links (они найдены на странице page_url),
    выбранное читается в item_texts. HTML-страницы обходятся дальше, пока depth > 0."""
    if depth <= 0:
        return

    print(f"\n--- Choosing links on {page_url} (depth {depth}) ---")
    for link, follow in find_relevant_links(links, item, page_url).items():
        if link in visited:  # уже прочитано — на этой или другой странице
            continue
        visited.add(link)    # отмечаем СРАЗУ, до чтения и до рекурсии
        try:
            if link.lower().split("?")[0].endswith(".pdf"):
                #tem_texts.append(f"=== SOURCE: {link} ===\n{pdf_to_text(link)}")
                sources[link] = {"type":"bando", "text":pdf_to_text(link)}
            else:
                page_html, final_url = fetch_html(link)
                visited.add(final_url)  # после редиректа адрес мог поменяться
                # Ссылка могла выглядеть нормально, а редирект привёл на логин
                # (кнопка "Apply now" -> id.dreamapply.com/login): такие страницы не читаем
                if is_junk_link(final_url):
                    print(f"  redirected to junk, skipped: {link} -> {final_url}")
                    continue
                #item_texts.append(f"=== SOURCE: {final_url} ===\n{extract_text(page_html)}")
                sources[final_url] = {"type":"other", "text":extract_text(page_html)}
                # Ссылки ЭТОЙ страницы — и тот же процесс для них, на уровень глубже
                if follow:
                    read_files(find_links(page_html, final_url), item, sources, visited,
                           page_url=final_url, depth=depth - 1)
        # RuntimeError — так pymupdf сообщает о битом/пустом PDF
        except (ValueError, RuntimeError, requests.RequestException) as e:
            print(f"link skipped: {e}\nURL: {link}")



def main():
    with open(Path(__file__).parent / "universities.json", encoding="utf-8") as f:
        programs = json.load(f)
    programs = programs[0:1] #Эта линия здесь для теста, то есть тест ACSAI
    
        
    for item in programs:
        print("=" * 80)
        print(f"{item['university']} — {item['program']}")

        sources = {}
        Path(f"out/{item['code']}_result.json").unlink(missing_ok=True)
        Path(f"out/{item['code']}_sources.json").unlink(missing_ok=True)
        
        try:
            html, url = fetch_html(item['url'])
        except requests.RequestException as e:
            print(f"Couldn't download: {e}")
            continue

        # 1) Текст самой страницы — с заголовком, откуда он взят
        #item_texts.append(f"=== SOURCE: {url} ===\n{extract_text(html)}")
        sources[url] = {"type": item["url_type"], "text":extract_text(html)}

        # 2) Обходим ссылки: Haiku выбирает, что читать, на 2 уровня вглубь
        links = find_links(html, url)
        visited = {item['url'], url}  # стартовая страница уже прочитана (оба адреса — на случай редиректа)
        read_files(links, item, sources, visited, page_url=url)
        # for link in find_relevant_links(links, item):
        #     try: 
        #         if link.lower().split("?")[0].endswith(".pdf"):
        #             item_texts.append(f"=== SOURCE: {link} ===\n{pdf_to_text(link)}")
        #         else:
        #             page_html, final_url = fetch_html(link)
        #             item_texts.append(f"=== SOURCE: {final_url} ===\n{extract_text(page_html)}")
        #         read_ok += 1
        #     except (ValueError, requests.RequestException) as e:
        #         print(f"link skipped: {e}\nURL: {link}")
            

        # 3) Склеиваем все куски в одну "пачку" для этой программы
        bundle = "\n\n".join(f"=== SOURCE: {source[0]} ===\n{source[1]["text"]}" for source in sources.items())

        print(f"Links found: {len(links)}")
        print(f"Bundle length: {len(bundle)} chars")
        
        # 4) Выводим результат и проверяем цитаты
        result = extract(bundle, item)
        if result is not None: 
            verified_quotes = verify_quotes(result, bundle)
            print(f"\n\nRESULTS: {result.model_dump_json(indent=2)}")
            for fact, status in verified_quotes:
                print(status, "|", fact.quote)
        
            # Записываем результат для скрипта который вставит в БД
            out = Path("out")
            out.mkdir(exist_ok=True) 
            file_path = out / item['code']
            with open(f"{file_path}_result.json", "w", encoding='utf-8') as f:
                f.write(result.model_dump_json(indent=2))
            with open(f"{file_path}_sources.json", "w", encoding='utf-8') as f:
                json.dump(sources, f, ensure_ascii=False, indent=2)
if __name__ == "__main__":
    main()
