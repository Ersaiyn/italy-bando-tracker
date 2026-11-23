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
INSTRUCTIONS = """You extract admission information for ONE bachelor's programme at an Italian university.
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
        return response.parsed_output
    except (ValidationError, anthropic.APIError) as e:
        print(f"Error during getting reponse from model: {e}")
    return None
    

def main():
    with open(Path(__file__).parent / "universities.json", encoding="utf-8") as f:
        programs = json.load(f)
    programs = programs[:1] #эта линия здесь для теста, то есть тестить только Падую
        
        
    for item in programs:
        print("=" * 80)
        print(f"{item['university']} — {item['program']}")

        item_texts = []
        try:
            html, url = fetch_html(item['url'])
        except requests.RequestException as e:
            print(f"Couldn't download: {e}")
            continue

        # 1) Текст самой страницы — с заголовком, откуда он взят
        item_texts.append(f"=== SOURCE: {url} ===\n{extract_text(html)}")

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
            item_texts.append(f"=== SOURCE: {link} ===\n{text}")
            

        # 3) Склеиваем все куски в одну "пачку" для этой программы
        bundle = "\n\n".join(item_texts)

        print(f"PDF found: {len(pdf_links)}, relevant: {relevant}, read: {read_ok}")
        print(f"Bundle length: {len(bundle)} chars")
        
            
        result = extract(bundle, item)
        if result is not None: 
            print(f"\n\nRESULTS: {result.model_dump_json(indent=2)}")
        
        



if __name__ == "__main__":
    main()
