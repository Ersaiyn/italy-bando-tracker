import json
import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin
import pymupdf
from pathlib import Path
from app.parser.schemas import MainExtraction, MoneyExtraction
import anthropic
from pydantic import ValidationError
from dotenv import load_dotenv

load_dotenv()

client = anthropic.Anthropic()
# Инструкции для модели
INSTRUCTIONS = """You extract admission information for ONE bachelor's or Master's programme at an Italian university.
The facts you return go into a database that an education agent uses to advise students from CIS countries,
so a wrong fact is worse than a missing one.

INPUT
- The first line names the university and the programme. Extract facts about that programme only:
  pages often list several programmes; ignore the others.
- Below it are one or more sources, each starting with a header '=== SOURCE: <url> ==='.
  Sources are web pages or PDF calls (bando). PDF pages are marked '--- PAGE N ---'.
- Ignore news, events and calls unrelated to admission (internships, scholarships for enrolled students, etc.).

WHICH YEAR
- Target the most recent academic year the sources mention for admission (e.g. 2026/27 -> start_year 2026).
- If that year's call is announced but not published yet, set cycle_status to 'not_published'
  and do not copy facts from older years into it.
- If sources cover several years, use only the target year. Never mix deadlines from different years.
- If the same call exists in Italian and English, take facts from the English version and do not duplicate them.

EVIDENCE (every fact)
-For dates in tables or lists, include the row label that says what the date is
  (e.g. 'Publication of the merit ranking 29 July 2026', not '29 July 2026').
- source_url: copy the URL exactly as written in the SOURCE header the fact comes from.
- quote: copy the exact passage that proves the fact, character for character. Never paraphrase or translate.
  The quote must contain every value you put in the fact's fields (dates, scores, levels).
  If a value is on a different line, extend the quote to include it, or leave that field null.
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


def find_pdf_links(html, page_url):
    """Находит на странице все ссылки на PDF и возвращает их полными адресами."""
    soup = BeautifulSoup(html, "html.parser")
    pdf_links = []
    seen = []
    for link in soup.find_all("a", href=True):
        full_link = urljoin(page_url, link["href"])
        # .lower() — чтобы ловить и ".PDF"; split("?") — чтобы ловить "file.pdf?version=2"
        if full_link.lower().split("?")[0].endswith(".pdf") and full_link not in seen:
            text = link.get_text(strip=True)
            seen.append(full_link)
            pdf_links.append((full_link, text))
    return pdf_links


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

KEYWORDS = ["bando", "call", "admission", "avviso", "entry", "requirements", "ammissione", "immatricolazione", "iscrizione", "tolc", "international"]
def is_relevant_pdf(url, title):
    all_lower = url.lower() + " " + title.lower()
    for word in KEYWORDS:
        if word in all_lower:
            return True
    return False
    

def extract(bundle, item):
    try: 
        response = client.messages.parse(
        model='claude-opus-5-5',
        max_tokens=16000,
        output_format=MainExtraction,
        messages=[{"role":'user', "content":f"University: {item['university']}\nProgramme: {item['program']}\n\n{bundle}"}],
        system=INSTRUCTIONS
        )
    except (ValidationError, anthropic.APIError) as e:
        print(f"Error during getting reponse from model: {e}")
        return None
    
    if response.stop_reason != "end_turn":
        print(f"Incomplete response: stop_reason={response.stop_reason}")
        return None
    return response.parsed_output
    

def verify_quotes(result, bundle):
    checked = []
    bundle_stripped = " ".join(bundle.split())
    for fact in result.requirements + result.deadlines:
        checked.append((fact, "draft" if " ".join(fact.quote.split()) in bundle_stripped else "needs_review"))
    return checked

BANDO_WORDS = ["bando", "call", "avviso"]
def pdf_type(link, title):
    # нужен для опредления типа пдф 
    text = (link + " " + title).lower()
    return "bando" if any(w in text for w in BANDO_WORDS) else "other"

def main():
    with open(Path(__file__).parent / "universities.json", encoding="utf-8") as f:
        programs = json.load(f)
    programs = programs[3:4] #эта линия здесь для теста, то есть тестить только Падую


        
        
    for item in programs:
        print("=" * 80)
        print(f"{item['university']} — {item['program']}")

        

        sources = {} # тут раньше был список, решил собирать в словарь что бы сохранять в файл
        try:    
            html, url = fetch_html(item['url'])
        except requests.RequestException as e:
            print(f"Couldn't download: {e}")
            continue

        # 1) Текст самой страницы — с заголовком, откуда он взят
        sources[url] = {"type": item.get("url_type", "program_page"), "text": extract_text(html)} # решил собирать в словарь а не в список
      

        # 2) PDF: считаем, сколько нашли / сколько подошло / сколько прочитали
        pdf_links = find_pdf_links(html, url)
        relevant = 0
        read_ok = 0
        for link, title in pdf_links:
            if not is_relevant_pdf(link, title):
                print(f"PDF skipped because of not matching KEYWORDS\nlink:{link}\ntitle:{title}")
                continue
            relevant += 1
            try:
                text = pdf_to_text(link)
            except (ValueError, requests.RequestException) as e:
                print(f"PDF skipped: {e}\n  URL: {link}")
                continue
            read_ok += 1
            sources[link] = {"type": pdf_type(link, title), "text": text}

            

        # 3) Склеиваем все куски в одну "пачку" для этой программы
        bundle = "\n\n".join(f"=== SOURCE: {u} ===\n{s['text']}" for u, s in sources.items())

        print(f"PDF found: {len(pdf_links)}, relevant: {relevant}, read: {read_ok}")
        print(f"Bundle length: {len(bundle)} chars")

        # тут мы сохраняем в папку текст из страницы пдф и сайта
        out = Path("out")
        out.mkdir(exist_ok=True)
        with open(out / f"{item['code']}_sources.json", "w", encoding="utf-8") as f:
            json.dump(sources, f, ensure_ascii=False, indent=2)
            
        # 4) Вызываем модель один раз, проверяем цитаты, сохраняем
        result = extract(bundle, item)
        if result is None:
            continue

        (out / f"{item['code']}_result.json").write_text(
            result.model_dump_json(indent=2), encoding="utf-8")

        for fact, status in verify_quotes(result, bundle):
            print(status, "|", fact.quote)
        
        



if __name__ == "__main__":
    main()
