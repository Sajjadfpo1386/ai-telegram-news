import re
import time
import html
import logging
import requests

from config import (
    MAX_TRANSLATIONS_PER_RUN,
    TRANSLATION_TIMEOUT,
    SOURCE_LANGUAGE,
    TARGET_LANGUAGE,
    RETRY_COUNT,
    RETRY_DELAY,
)

logger = logging.getLogger(__name__)

VERSION = "5.14"

GOOGLE_URL = "https://translate.googleapis.com/translate_a/single"
MYMEMORY_URL = "https://api.mymemory.translated.net/get"

HEADERS = {
    "User-Agent": "Mozilla/5.0 SouthEducationAI/5.14"
}

SESSION = requests.Session()
SESSION.headers.update(HEADERS)


# =====================================================
# واژه‌نامه تخصصی
# =====================================================

GLOSSARY = {
    "Large Language Models": "مدل‌های زبانی بزرگ",
    "Large Language Model": "مدل زبانی بزرگ",
    "Diffusion Language Models": "مدل‌های زبانی مبتنی بر انتشار",
    "Diffusion LLMs": "مدل‌های زبانی بزرگ مبتنی بر انتشار",
    "Autoregressive Paradigm": "الگوی خودرگرسیو",
    "Reinforcement Learning": "یادگیری تقویتی",
    "Natural Language Processing": "پردازش زبان طبیعی",
    "Computer Vision": "بینایی ماشین",
    "Machine Learning": "یادگیری ماشین",
    "Deep Learning": "یادگیری عمیق",
    "Artificial Intelligence": "هوش مصنوعی",
    "Neural Networks": "شبکه‌های عصبی",
    "Neural Network": "شبکه عصبی",
    "Transformer Architecture": "معماری ترنسفورمر",
    "Transformers": "ترنسفورمرها",
    "Transformer": "ترنسفورمر",
    "Inference Speed": "سرعت استنتاج",
    "Training Signal": "سیگنال آموزشی",
    "Continuous Diffusion": "انتشار پیوسته",
    "Discrete Diffusion": "انتشار گسسته",
    "Masked Diffusion": "انتشار مبتنی بر ماسک",
    "Remasking": "ماسک‌گذاری مجدد",
    "Masking": "ماسک‌گذاری",
    "Loss Function": "تابع زیان",
    "Objective Function": "تابع هدف",
    "Dataset": "مجموعه داده",
    "Algorithm": "الگوریتم",
    "Open Source": "متن‌باز",
    "Introduction": "مقدمه",
    "Conclusion": "جمع‌بندی",
    "Discussion": "بحث و بررسی",
    "Limitations": "محدودیت‌ها",
    "Motivation": "انگیزه",
    "Derivation": "استخراج ریاضی",
    "Inference": "استنتاج",
    "Training": "آموزش",
    "Lecture": "جلسه",
    "Autumn": "پاییز",
    "Fall": "پاییز",
    "Spring": "بهار",
    "Summer": "تابستان",
    "Winter": "زمستان",
    "Stanford University": "دانشگاه استنفورد",
    "Stanford": "استنفورد",
    "MIT OpenCourseWare": "آموزش آزاد دانشگاه MIT",
    "CME295": "درس CME295",
}


# =====================================================
# الگوهای محافظت از اطلاعات
# =====================================================

PRESERVE_PATTERN = re.compile(
    r"https?://[^\s<>]+"
    r"|www\.[^\s<>]+"
    r"|\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b"
    r"|\b\d{1,2}:\d{2}(?::\d{2})?\b"
)

DIGIT_MAP = str.maketrans(
    "0123456789",
    "۰۱۲۳۴۵۶۷۸۹"
)


# =====================================================
# تبدیل اعداد
# =====================================================

def to_persian_digits(text):
    return str(text).translate(DIGIT_MAP)


# =====================================================
# پاک‌سازی متن
# =====================================================

def clean_text(text):

    if not text:
        return ""

    text = html.unescape(str(text))

    text = re.sub(
        r"<br\s*/?>",
        "\n",
        text,
        flags=re.IGNORECASE
    )

    text = re.sub(
        r"</p\s*>",
        "\n",
        text,
        flags=re.IGNORECASE
    )

    text = re.sub(
        r"<[^>]+>",
        " ",
        text
    )

    text = text.replace("\r\n", "\n")
    text = text.replace("\r", "\n")

    text = re.sub(
        r"[ \t]+",
        " ",
        text
    )

    text = re.sub(
        r"\n{3,}",
        "\n\n",
        text
    )

    return text.strip()


# =====================================================
# تشخیص فارسی بودن
# =====================================================

def is_persian(text):

    if not text:
        return False

    persian_count = len(
        re.findall(r"[\u0600-\u06FF]", text)
    )

    latin_count = len(
        re.findall(r"[A-Za-z]", text)
    )

    return (
        persian_count >= 3
        and persian_count > latin_count * 0.25
    )


def is_mostly_persian(text):

    if not text:
        return False

    persian_count = len(
        re.findall(r"[\u0600-\u06FF]", text)
    )

    latin_count = len(
        re.findall(r"[A-Za-z]", text)
    )

    return (
        persian_count >= 3
        and persian_count >= latin_count
    )


# =====================================================
# اعمال واژه‌نامه
# =====================================================

def apply_glossary(text):

    terms = sorted(
        GLOSSARY.items(),
        key=lambda item: len(item[0]),
        reverse=True
    )

    for english, persian in terms:

        pattern = re.compile(
            r"(?<![A-Za-z0-9])"
            + re.escape(english)
            + r"(?![A-Za-z0-9])",
            re.IGNORECASE
        )

        text = pattern.sub(
            lambda match: persian,
            text
        )

    return text


# =====================================================
# تقسیم متن
# =====================================================

def split_text(text, max_length=300):

    if len(text) <= max_length:
        return [text]

    sentences = re.split(
        r"(?<=[.!?؟])\s+",
        text
    )

    chunks = []
    current = ""

    for sentence in sentences:

        sentence = sentence.strip()

        if not sentence:
            continue

        if len(sentence) > max_length:

            if current:
                chunks.append(current)
                current = ""

            for index in range(
                0,
                len(sentence),
                max_length
            ):

                chunks.append(
                    sentence[index:index + max_length]
                )

            continue

        candidate = (
            current + " " + sentence
        ).strip()

        if len(candidate) <= max_length:

            current = candidate

        else:

            if current:
                chunks.append(current)

            current = sentence

    if current:
        chunks.append(current)

    return chunks


# =====================================================
# موتور ترجمه Google
# =====================================================

def translate_google(text):

    params = {
        "client": "gtx",
        "sl": SOURCE_LANGUAGE,
        "tl": TARGET_LANGUAGE,
        "dt": "t",
        "q": text,
    }

    response = SESSION.get(
        GOOGLE_URL,
        params=params,
        timeout=TRANSLATION_TIMEOUT
    )

    response.raise_for_status()

    data = response.json()

    if not data or not data[0]:
        raise ValueError(
            "Google returned invalid response"
        )

    translated = ""

    for item in data[0]:

        if item and item[0]:
            translated += item[0]

    if not translated.strip():
        raise ValueError(
            "Google returned empty translation"
        )

    return translated.strip()


# =====================================================
# موتور ترجمه MyMemory
# =====================================================

def translate_mymemory(text):

    params = {
        "q": text,
        "langpair": (
            f"{SOURCE_LANGUAGE}|{TARGET_LANGUAGE}"
        )
    }

    response = SESSION.get(
        MYMEMORY_URL,
        params=params,
        timeout=TRANSLATION_TIMEOUT
    )

    response.raise_for_status()

    data = response.json()

    translated = data.get(
        "responseData", {}
    ).get(
        "translatedText",
        ""
    )

    translated = clean_text(translated)

    if not translated:
        raise ValueError(
            "MyMemory returned empty translation"
        )

    if "MYMEMORY WARNING" in translated.upper():
        raise ValueError(
            "MyMemory warning"
        )

    return translated


# =====================================================
# اجرای موتورهای ترجمه
# =====================================================

def translate_chunk(text):

    engines = [
        ("Google", translate_google),
        ("MyMemory", translate_mymemory),
    ]

    last_error = None

    for engine_name, engine in engines:

        for attempt in range(
            max(0, int(RETRY_COUNT)) + 1
        ):

            try:

                translated = engine(text)

                if not translated.strip():
                    raise ValueError(
                        "Empty translation"
                    )

                logger.info(
                    "Translation successful: %s",
                    engine_name
                )

                return translated

            except Exception as error:

                last_error = error

                logger.warning(
                    "%s failed, attempt %s: %s",
                    engine_name,
                    attempt + 1,
                    error
                )

                if attempt < int(RETRY_COUNT):

                    time.sleep(
                        max(1, int(RETRY_DELAY))
                        * (attempt + 1)
                    )

    raise RuntimeError(
        f"Translation engines failed: {last_error}"
    )


# =====================================================
# ترجمه یک بخش متنی
# =====================================================

def translate_plain_segment(text):

    if not text.strip():
        return text

    text = apply_glossary(text)

    if is_mostly_persian(text):
        return text

    chunks = split_text(text)

    translated_chunks = []

    for chunk in chunks:

        if not chunk.strip():
            continue

        translated = translate_chunk(chunk)

        translated_chunks.append(
            translated
        )

        time.sleep(0.3)

    return " ".join(translated_chunks)


# =====================================================
# ترجمه بدون تغییر لینک و زمان
# =====================================================

def translate_preserving_items(text):

    parts = []
    last_position = 0

    for match in PRESERVE_PATTERN.finditer(text):

        start, end = match.span()

        normal_text = text[
            last_position:start
        ]

        if normal_text:
            parts.append(
                translate_plain_segment(normal_text)
            )

        # زمان، لینک یا ایمیل بدون تغییر باقی می‌ماند.
        parts.append(
            match.group(0)
        )

        last_position = end

    remaining = text[last_position:]

    if remaining:
        parts.append(
            translate_plain_segment(remaining)
        )

    return "".join(parts)


# =====================================================
# ترجمه متن کامل
# =====================================================

def translate_text(text):

    text = clean_text(text)

    if not text:
        return ""

    translated_lines = []

    for line in text.split("\n"):

        if not line.strip():

            translated_lines.append("")
            continue

        translated = translate_preserving_items(
            line
        )

        translated_lines.append(
            translated
        )

    result = "\n".join(translated_lines)

    result = to_persian_digits(result)

    # جلوگیری از خروجی ناقص
    if re.search(
        r"ZXQ(?:KEEP|TERM)",
        result,
        flags=re.IGNORECASE
    ):

        raise ValueError(
            "Internal placeholder detected"
        )

    return result.strip()


# =====================================================
# اعتبارسنجی ترجمه
# =====================================================

def validate_translation(original, translated):

    if not translated or not translated.strip():
        return False

    if not original:
        return True

    if is_mostly_persian(original):
        return True

    if not is_persian(translated):
        return False

    if len(translated.strip()) < 2:
        return False

    if re.search(
        r"ZXQ(?:KEEP|TERM)",
        translated,
        flags=re.IGNORECASE
    ):
        return False

    return True


# =====================================================
# ترجمه عنوان
# =====================================================

def translate_title(video):

    title = clean_text(
        video.get("title", "")
    )

    if not title:
        video["title_translation_status"] = (
            "not_available"
        )
        return False

    try:

        if is_mostly_persian(title):

            translated = title

        else:

            translated = translate_text(title)

        if not validate_translation(
            title,
            translated
        ):

            raise ValueError(
                "Title translation validation failed"
            )

        video["persian_title"] = translated

        video["title_translation_status"] = (
            "completed"
        )

        video["title_translation_error"] = None

        return True

    except Exception as error:

        video["title_translation_status"] = (
            "failed"
        )

        video["title_translation_error"] = str(error)

        logger.error(
            "Title translation failed: %s",
            error
        )

        return False


# =====================================================
# ترجمه توضیحات
# =====================================================

def translate_description(video):

    description = clean_text(
        video.get("description", "")
    )

    if not description:

        video["description_translation_status"] = (
            "not_available"
        )

        video["description_translation_error"] = None

        video["persian_description"] = ""

        return True

    try:

        if is_mostly_persian(description):

            translated = description

        else:

            translated = translate_text(description)

        if not validate_translation(
            description,
            translated
        ):

            raise ValueError(
                "Description translation validation failed"
            )

        video["persian_description"] = translated

        video["description_translation_status"] = (
            "completed"
        )

        video["description_translation_error"] = None

        return True

    except Exception as error:

        video["description_translation_status"] = (
            "failed"
        )

        video["description_translation_error"] = str(error)

        logger.error(
            "Description translation failed: %s",
            error
        )

        return False


# =====================================================
# ترجمه ویدئو
# =====================================================

def translate_video(video):

    title_success = translate_title(video)

    description_success = translate_description(video)

    video["translation_version"] = VERSION
    video["translation_engine"] = (
        "South Translator 5.14"
    )

    if title_success and description_success:

        video["translation_status"] = "completed"

        video["translation_error"] = None

        logger.info(
            "Translation completed: %s",
            video.get("title", "Unknown")
        )

    else:

        video["translation_status"] = "partial"

        errors = []

        if not title_success:
            errors.append("Title translation failed")

        if not description_success:
            errors.append("Description translation failed")

        video["translation_error"] = "; ".join(errors)

        logger.warning(
            "Partial translation: %s",
            video.get("title", "Unknown")
        )

    return video


# =====================================================
# ترجمه گروهی
# =====================================================

def translate_pending(videos):

    pending = [
        video
        for video in videos
        if video.get("translation_status") not in (
            "completed",
            "approved"
        )
    ]

    limit = max(
        0,
        int(MAX_TRANSLATIONS_PER_RUN)
    )

    selected = pending[:limit]

    logger.info(
        "Translation queue: %s pending, processing: %s",
        len(pending),
        len(selected)
    )

    for index, video in enumerate(
        selected,
        start=1
    ):

        logger.info(
            "Translating %s/%s: %s",
            index,
            len(selected),
            video.get("title", "Untitled")
        )

        translate_video(video)

        time.sleep(2)

    return videos
