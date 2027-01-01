
import os
import re
import json
import time
import html
import hashlib
import urllib.request
import urllib.error

from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse


# ==========================================
# تنظیمات اصلی
# ==========================================

TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHANNEL = "@GolranTimes"

NEWS_PAGES = [
    "https://www.afintl.com/",
    "https://www.afintl.com/pa",
]

STATE_FILE = "published.json"

MAX_NEWS_PER_RUN = 5

TELEGRAM_URL = (
    f"https://api.telegram.org/bot{TOKEN}/sendMessage"
)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": (
        "text/html,application/xhtml+xml,"
        "application/xml;q=0.9,*/*;q=0.8"
    ),
    "Accept-Language": "fa,ps;q=0.9,en;q=0.5",
}


# ==========================================
# دسته‌بندی خبرها
# ==========================================

CATEGORY_KEYWORDS = {
    "⚽ ورزش": [
        "فوتبال", "ورزش", "تیم ملی", "بازیکن",
        "مسابقه", "لیگ", "جام", "کریکت",
        "ورزشکار", "کرېکټ", "لوبډله", "لوبغاړی",
        "فوټبال", "سیالي"
    ],

    "💻 تکنولوژی": [
        "تکنولوژی", "فناوری", "انترنت",
        "هوش مصنوعی", "موبایل", "کمپیوتر",
        "ټکنالوژي", "مصنوعي ځیرکتیا"
    ],

    "💰 اقتصاد": [
        "اقتصاد", "بازار", "بانک", "تجارت",
        "سرمایه", "قیمت", "صادرات", "واردات",
        "اقتصادي", "سوداګري", "بازار"
    ],

    "🚨 حوادث": [
        "حادثه", "زلزله", "سیلاب", "انفجار",
        "آتش", "تلفات", "تصادف", "چاودنه",
        "زلزله", "اورښت", "سیلاب"
    ],

    "🌍 سیاست و جهان": [
        "دولت", "حکومت", "وزیر", "رئیس جمهور",
        "سیاست", "سازمان ملل", "جهان",
        "طالبان", "پاکستان", "امریکا",
        "حکومت", "ولسمشر", "ملګري ملتونه"
    ],

    "🎬 فرهنگ و سرگرمی": [
        "سینما", "هنرمند", "فیلم", "موسیقی",
        "فرهنگ", "بازیگر", "کلتور", "هنر"
    ],
}


# ==========================================
# پاک‌سازی متن
# ==========================================

def clean_text(value):
    value = html.unescape(str(value or ""))
    value = re.sub(r"<[^>]+>", " ", value)
    value = re.sub(r"\s+", " ", value)
    return value.strip()


# ==========================================
# تشخیص زبان دری و پشتو
# ==========================================

def is_dari_or_pashto(text):
    if not text:
        return False

    letters = re.findall(
        r"[A-Za-z\u0600-\u06FF]",
        text
    )

    if not letters:
        return False

    arabic_letters = re.findall(
        r"[\u0600-\u06FF]",
        text
    )

    return len(arabic_letters) / len(letters) >= 0.45


# ==========================================
# بررسی دامنه رسمی
# ==========================================

def is_official_link(link):
    try:
        host = urlparse(link).hostname

        if not host:
            return False

        host = host.lower()

        return (
            host == "afintl.com"
            or host.endswith(".afintl.com")
        )

    except Exception:
        return False


# ==========================================
# دریافت لینک‌ها و عنوان‌ها از صفحه
# ==========================================

class NewsParser(HTMLParser):

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.current_link = None
        self.current_text = []
        self.news = []

    def handle_starttag(self, tag, attrs):
        if tag.lower() != "a":
            return

        attrs = dict(attrs)
        href = attrs.get("href")

        if href:
            self.current_link = href
            self.current_text = []

    def handle_data(self, data):
        if self.current_link:
            self.current_text.append(data)

    def handle_endtag(self, tag):
        if tag.lower() != "a":
            return

        if self.current_link:
            title = clean_text(
                " ".join(self.current_text)
            )

            self.news.append({
                "title": title,
                "link": self.current_link
            })

        self.current_link = None
        self.current_text = []


# ==========================================
# دریافت صفحه وب
# ==========================================

def download_page(url):

    request = urllib.request.Request(
        url,
        headers=HEADERS
    )

    with urllib.request.urlopen(
        request,
        timeout=35
    ) as response:

        content = response.read()

        charset = response.headers.get_content_charset()

        if charset:
            return content.decode(
                charset,
                errors="replace"
            )

        return content.decode(
            "utf-8",
            errors="replace"
        )


# ==========================================
# بررسی اعتبار خبر
# ==========================================

def is_valid_news(title, link):

    if not title or not link:
        return False

    if len(title) < 20 or len(title) > 350:
        return False

    if not is_official_link(link):
        return False

    if not is_dari_or_pashto(title):
        return False

    blocked = [
        "facebook.com",
        "youtube.com",
        "instagram.com",
        "tiktok.com",
        "twitter.com",
        "x.com",
        "تماس با ما",
        "درباره ما",
        "شرایط استفاده",
        "سیاست حفظ حریم خصوصی",
    ]

    combined = (title + " " + link).lower()

    for word in blocked:
        if word.lower() in combined:
            return False

    path = urlparse(link).path.strip("/")

    if not path:
        return False

    return True


# ==========================================
# تشخیص دسته خبر
# ==========================================

def detect_category(title):

    text = title.lower()

    for category, keywords in CATEGORY_KEYWORDS.items():

        for keyword in keywords:

            if keyword.lower() in text:
                return category

    return "🇦🇫 افغانستان"


# ==========================================
# دریافت خبرها از افغانستان اینترنشنال
# ==========================================

def fetch_news():

    all_news = []
    seen_links = set()

    for page_url in NEWS_PAGES:

        print("در حال دریافت:", page_url)

        try:
            page = download_page(page_url)

            parser = NewsParser()
            parser.feed(page)

            print(
                "تعداد لینک‌های صفحه:",
                len(parser.news)
            )

            for item in parser.news:

                title = clean_text(item["title"])

                link = urljoin(
                    page_url,
                    item["link"]
                )

                if not is_valid_news(title, link):
                    continue

                if link in seen_links:
                    continue

                seen_links.add(link)

                all_news.append({
                    "title": title,
                    "link": link,
                    "category": detect_category(title)
                })

        except Exception as error:

            print(
                "خطا در دریافت صفحه:",
                page_url,
                error
            )

    print(
        "تعداد خبرهای معتبر دریافت‌شده:",
        len(all_news)
    )

    return all_news


# ==========================================
# ذخیره خبرهای منتشرشده
# ==========================================

def load_state():

    if not os.path.exists(STATE_FILE):
        return []

    try:
        with open(
            STATE_FILE,
            "r",
            encoding="utf-8"
        ) as file:

            data = json.load(file)

        if isinstance(data, list):
            return data

        return []

    except Exception:
        return []


def save_state(published):

    with open(
        STATE_FILE,
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            published[-5000:],
            file,
            ensure_ascii=False,
            indent=2
        )


def news_hash(link):

    return hashlib.sha256(
        link.encode("utf-8")
    ).hexdigest()


# ==========================================
# ارسال به تلگرام
# ==========================================

def send_telegram(news):

    title = html.escape(news["title"])
    category = html.escape(news["category"])
    link = html.escape(news["link"], quote=True)

    message = (
        f"{category}\n\n"
        f"<b>{title}</b>\n\n"
        f"🔗 <a href=\"{link}\">ادامه خبر در افغانستان اینترنشنال</a>\n\n"
        f"📢 <b>گلران تایمز</b>\n"
        f"@GolranTimes"
    )

    payload = {
        "chat_id": CHANNEL,
        "text": message,
        "parse_mode": "HTML",
        "disable_web_page_preview": False
    }

    data = json.dumps(payload).encode("utf-8")

    request = urllib.request.Request(
        TELEGRAM_URL,
        data=data,
        headers={
            "Content-Type": "application/json",
            "User-Agent": "GolranTimesBot/1.0"
        },
        method="POST"
    )

    try:

        with urllib.request.urlopen(
            request,
            timeout=30
        ) as response:

            result = json.loads(
                response.read().decode("utf-8")
            )

        if result.get("ok"):

            print(
                "خبر منتشر شد:",
                news["title"]
            )

            return True

        print("خطای تلگرام:", result)

        return False

    except Exception as error:

        print("خطا در ارسال تلگرام:", error)

        return False


# ==========================================
# اجرای اصلی
# ==========================================

def main():

    print("================================")
    print("ربات گلران تایمز شروع شد")
    print("منبع: افغانستان اینترنشنال")
    print("زبان: دری و پشتو")
    print("================================")

    published = load_state()
    published_set = set(published)

    news_list = fetch_news()

    sent_count = 0

    for news in news_list:

        if sent_count >= MAX_NEWS_PER_RUN:
            break

        news_id = news_hash(news["link"])

        if news_id in published_set:
            continue

        success = send_telegram(news)

        if success:

            published.append(news_id)
            published_set.add(news_id)

            sent_count += 1

            time.sleep(2)

    save_state(published)

    print("================================")
    print("تعداد خبرهای منتشرشده:", sent_count)
    print("پایان اجرای گلران تایمز")
    print("================================")


if __name__ == "__main__":
    main()
