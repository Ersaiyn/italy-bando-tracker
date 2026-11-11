import json
import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin
import pymupdf
from pathlib import Path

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

def main():
    with open(Path(__file__).parent / "universities.json", encoding="utf-8") as f:
        programs = json.load(f)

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



if __name__ == "__main__":
    main()
