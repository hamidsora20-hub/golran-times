
import os
import re
import json
import time
import html
import hashlib
import urllib.request
import urllib.parse
import xml.etree.ElementTree as ET

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

# =====================================
# تنظیمات اصلی گلران تایمز
# =====================================

TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHANNEL = "@GolranTimes"

MAX_NEWS_PER_RUN = 5
MAX_AGE_HOURS = 48
STATE_FILE = "published.json"

BASE_URL = f"https://api.telegram.org/bot{TOKEN}/sendMessage"

# =====================================
# منابع و موضوعات خبری
# =====================================

BLOCKED_SOURCES = [
    "youtube", "یوتیوب",
    "facebook", "فیسبوک",
    "instagram", "اینستاگرام",
    "tiktok", "تیک تاک",
    "twitter", "x.com",
    "telegram", "تلگرام",
    "reddit", "ردیت",
    "whatsapp", "واتساپ"
]

CATEGORIES = {
    "🇦🇫 افغانستان": {
        "query": 'اخبار افغانستان -YouTube -Facebook -TikTok',
        "keywords": [
            "افغانستان", "افغان", "کابل", "هرات", "قندهار",
            "بلخ", "مزار", "بدخشان", "غزنی", "جاغوری",
            "بامیان", "پنجشیر", "ننگرهار", "هلمند",
            "فراه", "فاریاب", "تخار", "کندز", "پکتیا",
            "پکتیکا", "لوگر", "وردک", "دایکندی",
            "نورستان", "کنر", "لغمان", "زابل",
            "طالبان", "حکومت افغانستان", "امارت اسلامی",
            "مرز افغانستان", "مهاجران افغان"
        ]
    },

    "🌍 جهان": {
        "query": 'اخبار مهم جهان -YouTube -Facebook -TikTok',
        "keywords": []
    },

    "⚽ ورزش": {
        "query": 'اخبار فوتبال ورزش مسابقات -YouTube -Facebook',
        "keywords": [
            "فوتبال", "ورزش", "مسابقه", "لیگ", "باشگاه",
            "بازیکن", "تیم ملی", "قهرمان", "گل", "مربی",
            "کریکت", "والیبال", "بسکتبال", "تنیس",
            "رئال", "بارسلونا", "منچستر", "لیورپول",
            "بایرن", "پاری سن ژرمن", "جام جهانی",
            "champions league", "premier league",
            "football", "soccer", "cricket"
        ]
    },

    "💻 تکنولوژی": {
        "query": 'اخبار فناوری تکنولوژی هوش مصنوعی -YouTube -Facebook',
        "keywords": [
            "تکنولوژی", "فناوری", "هوش مصنوعی", "موبایل",
            "گوشی", "اینترنت", "کمپیوتر", "نرم افزار",
            "ربات", "اپلیکیشن", "گوگل", "اپل",
            "مایکروسافت", "سامسونگ", "شیائومی",
            "هوش مصنوعی", "امنیت سایبری",
            "technology", "artificial intelligence",
            "software", "smartphone"
        ]
    },

    "💰 اقتصاد": {
        "query": 'اخبار اقتصاد بازار تجارت -YouTube -Facebook',
        "keywords": [
            "اقتصاد", "بازار", "قیمت", "تجارت", "سرمایه",
            "بانک", "دلار", "افغانی", "تورم", "نفت",
            "طلا", "صادرات", "واردات", "بورس",
            "اقتصادی", "کسب و کار", "سرمایه گذاری",
            "economy", "business", "market"
        ]
    },

    "🚨 حوادث": {
        "query": 'اخبار حوادث رویدادها تصادف آتش سوزی -YouTube -Facebook',
        "keywords": [
            "حادثه", "تصادف", "آتش سوزی", "انفجار",
            "زلزله", "سیل", "طوفان", "نجات", "سقوط",
            "کشته", "زخمی", "مجروح", "مفقود",
            "آتش", "حوادث", "امداد"
        ]
    },

    "🏛️ سیاست": {
        "query": 'اخبار سیاسی دولت انتخابات روابط بین الملل -YouTube -Facebook',
        "keywords": [
            "سیاست", "سیاسی", "دولت", "رئیس جمهور",
            "پارلمان", "انتخابات", "وزیر", "حزب",
            "دیپلماسی", "سفارت", "مذاکرات", "تحریم",
            "مجلس", "حکومت", "رهبر", "سازمان ملل",
            "politics", "president", "government"
        ]
    },

    "🎬 سرگرمی": {
        "query": 'اخبار سینما هنر موسیقی سرگرمی -YouTube -Facebook',
        "keywords": [
            "سینما", "فیلم", "هنر", "موسیقی", "بازیگر",
            "خواننده", "جشنواره", "تلویزیون", "سریال",
            "هنرمند", "فرهنگ", "اسکار", "کارگردان",
            "entertainment", "movie", "music"
        ]
    }
}

# =====================================
# پاک‌سازی عنوان خبر
# =====================================

def clean_title(title):
    title = html.unescape(title)
    title = re.sub(r"<[^>]+>", "", title)
    title = re.sub(r"\s+", " ", title)
    return title.strip()


# =====================================
# بررسی اعتبار عنوان و دسته‌بندی
# =====================================

def is_valid_news(title, category):

    if not title:
        return False

    lower_title = title.lower()

    # عنوان‌های بیش از حد کوتاه یا طولانی
    if len(title) < 15 or len(title) > 250:
        return False

    # حذف عنوان‌های مربوط به شبکه‌های اجتماعی
    for source in BLOCKED_SOURCES:
        if source in lower_title:
            print("رد شد؛ منبع شبکه اجتماعی:", title)
            return False

    # حذف عنوان‌های تبلیغاتی و بی‌کیفیت
    bad_phrases = [
        "مجموعه خبری",
        "لایو اینستاگرام",
        "ویدیو اختصاصی",
        "کانال یوتیوب",
        "youtube video",
        "facebook video",
        "watch now",
        "تبلیغات",
        "ثبت نام کنید"
    ]

    for phrase in bad_phrases:
        if phrase in lower_title:
            print("رد شد؛ عنوان نامعتبر:", title)
            return False

    # بررسی ارتباط خبر با موضوع انتخاب‌شده
    keywords = CATEGORIES[category]["keywords"]

    if keywords:
        if not any(word.lower() in lower_title for word in keywords):
            print("رد شد؛ خبر نامرتبط با دسته:", title)
            return False

    return True


# =====================================
# دریافت اخبار از Google News RSS
# =====================================

def get_feed_url(query):

    params = urllib.parse.urlencode({
        "q": query,
        "hl": "fa",
        "gl": "AF",
        "ceid": "AF:fa"
    })

    return "https://news.google.com/rss/search?" + params


def fetch_feed(category, settings):

    url = get_feed_url(settings["query"])

    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 GolranTimes/2.0"
        }
    )

    try:
        with urllib.request.urlopen(request, timeout=25) as response:
            data = response.read()

        root = ET.fromstring(data)
        items = root.findall(".//item")

        results = []

        now = datetime.now(timezone.utc).timestamp()
        minimum_time = now - (MAX_AGE_HOURS * 3600)

        for item in items:

            title = clean_title(item.findtext("title", ""))
            link = item.findtext("link", "").strip()
            pub_date = item.findtext("pubDate", "").strip()

            if not title or not link:
                continue

            # حذف شبکه‌های اجتماعی از عنوان
            if not is_valid_news(title, category):
                continue

            # تاریخ انتشار باید معتبر باشد
            try:
                published = parsedate_to_datetime(pub_date)

                if published.tzinfo is None:
                    published = published.replace(
                        tzinfo=timezone.utc
                    )

                timestamp = published.timestamp()

            except Exception:
                print("رد شد؛ تاریخ نامعتبر:", title)
                continue

            # خبر نباید قدیمی یا مربوط به آینده باشد
            if timestamp < minimum_time:
                print("رد شد؛ خبر قدیمی:", title)
                continue

            if timestamp > now + 7200:
                print("رد شد؛ تاریخ آینده:", title)
                continue

            results.append({
                "category": category,
                "title": title,
                "link": link,
                "timestamp": timestamp
            })

        print(
            f"خبرهای معتبر {category}: {len(results)}"
        )

        return results

    except Exception as error:
        print(f"خطا در دریافت {category}: {error}")
        return []


# =====================================
# مدیریت خبرهای تکراری
# =====================================

def load_state():

    try:
        with open(STATE_FILE, "r", encoding="utf-8") as file:
            return set(json.load(file))

    except Exception:
        return set()


def save_state(published):

    with open(STATE_FILE, "w", encoding="utf-8") as file:
        json.dump(
            list(published)[-3000:],
            file,
            ensure_ascii=False
        )


def news_hash(news):

    value = news["link"] or news["title"]

    return hashlib.sha256(
        value.encode("utf-8")
    ).hexdigest()


# =====================================
# ارسال پیام به تلگرام
# =====================================

def send_telegram(news):

    title = html.escape(news["title"])
    link = html.escape(news["link"], quote=True)

    message = (
        f"<b>🔴 گلران تایمز | GOLRAN TIMES</b>\n\n"
        f"<b>{news['category']}</b>\n\n"
        f"📰 <b>{title}</b>\n\n"
        f"🔗 <a href=\"{link}\">منبع خبر</a>\n\n"
        f"━━━━━━━━━━━━━━\n"
        f"📡 @GolranTimes"
    )

    payload = json.dumps({
        "chat_id": CHANNEL,
        "text": message,
        "parse_mode": "HTML",
        "disable_web_page_preview": False
    }).encode("utf-8")

    request = urllib.request.Request(
        BASE_URL,
        data=payload,
        headers={
            "Content-Type": "application/json"
        }
    )

    try:
        with urllib.request.urlopen(request, timeout=30) as response:

            result = json.loads(
                response.read().decode("utf-8")
            )

        if result.get("ok"):

            print("خبر منتشر شد:", news["title"])
            return True

        print("خطای تلگرام:", result)
        return False

    except Exception as error:

        print("خطا در ارسال:", error)
        return False


# =====================================
# اجرای اصلی ربات
# =====================================

def main():

    print("================================")
    print("ربات گلران تایمز شروع شد")
    print("================================")

    published = load_state()
    all_news = []

    # دریافت خبرها از دسته‌بندی‌ها
    for category, settings in CATEGORIES.items():

        print("\nدریافت:", category)

        news_list = fetch_feed(category, settings)

        all_news.extend(news_list)

        time.sleep(1)

    print("\nتعداد خبرهای معتبر دریافت‌شده:", len(all_news))

    # مرتب‌سازی بر اساس جدیدترین خبر
    all_news.sort(
        key=lambda news: news["timestamp"],
        reverse=True
    )

    sent = 0
    checked_titles = set()

    for news in all_news:

        if sent >= MAX_NEWS_PER_RUN:
            break

        identifier = news_hash(news)

        if identifier in published:
            continue

        # جلوگیری از عنوان‌های تکراری در دسته‌های مختلف
        normalized_title = re.sub(
            r"[\W_]+",
            "",
            news["title"].lower()
        )

        if normalized_title in checked_titles:
            continue

        checked_titles.add(normalized_title)

        if send_telegram(news):

            published.add(identifier)
            save_state(published)

            sent += 1

            time.sleep(2)

    print("\nتعداد خبرهای منتشرشده:", sent)
    print("ربات گلران تایمز پایان یافت.")


if __name__ == "__main__":
    main()
