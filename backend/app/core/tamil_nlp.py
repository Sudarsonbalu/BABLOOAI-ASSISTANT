"""Advanced Tamil, Spoken Tamil, and Tanglish NLP normalization & intent extraction."""

from __future__ import annotations

import re
from dataclasses import dataclass

# Common Tanglish lexical markers (Tamil written in Latin script)
TANGLISH_MARKERS = {
    "pannu",
    "panni",
    "panna",
    "pannunga",
    "kodu",
    "kodunga",
    "sollu",
    "sollunga",
    "pesu",
    "pesunga",
    "irukku",
    "iruku",
    "irukka",
    "evlo",
    "evalo",
    "epdi",
    "eppadi",
    "enna",
    "enaku",
    "enakku",
    "naalaikku",
    "nalaiku",
    "ippo",
    "ippove",
    "thira",
    "openpannu",
    "nyabagam",
    "nyabagapaduthu",
    "puriyura",
    "maari",
    "madhiri",
    "theriyuma",
    "vanakkam",
    "paapom",
    "paaru",
    "kudu",
    "machi",
    "machan",
    "thala",
    "sari",
    "seri",
    "aama",
    "illa",
    "illai",
    "romba",
    "nalla",
    "konjam",
    "venum",
    "vendaam",
    "podu",
    "adhukku",
    "apram",
    "pannalam",
    "pannuvom",
    "neenga",
    "naan",
    "unga",
    "unakku",
    "inga",
    "anga",
    "intha",
    "antha",
    "da",
    "di",
}

# Canonical Tamil script -> normalized English/canonical tokens
TAMIL_TOKEN_MAP: dict[str, str] = {
    "யூடியூப்": "youtube",
    "யூட்யூப்": "youtube",
    "கூகுள்": "google",
    "கூகிள்": "google",
    "குரோம்": "chrome",
    "கால்குலேட்டர்": "calculator",
    "கணக்கிடு": "calculator",
    "நோட்பேட்": "notepad",
    "வாட்ஸ்அப்": "whatsapp",
    "வாட்சப்": "whatsapp",
    "வைஃபை": "wifi",
    "வைபை": "wifi",
    "ப்ளூடூத்": "bluetooth",
    "புளூடூத்": "bluetooth",
    "பேட்டரி": "battery",
    "லெவல்": "level",
    "ஃபைல்": "file",
    "பைல்": "file",
    "கோப்பு": "file",
    "எக்ஸ்ப்ளோரர்": "file explorer",
    "செட்டிங்ஸ்": "windows settings",
    "அமைப்புகள்": "windows settings",
    "டைம்": "time",
    "நேரம்": "time",
    "மணி": "time",
    "நாளைக்கு": "tomorrow",
    "நாளை": "tomorrow",
    "இப்போ": "now",
    "இப்போது": "now",
    "எவ்வளவு": "how much",
    "என்": "my",
    "எனக்கு": "for me",
    "லேப்டாப்": "laptop",
    "கணினி": "pc",
    "போன்": "phone",
    "மொபைல்": "mobile",
    "திற": "open",
    "திறக்க": "open",
    "ஓபன்": "open",
    "ஆன்": "on",
    "கனெக்ட்": "connect",
    "இணை": "connect",
    "பண்ணு": "do",
    "பண்ணி": "do",
    "கொடு": "give",
    "சொல்லு": "tell",
    "பேசு": "speak",
    "ஞாபகப்படுத்து": "remember",
    "நினைவுபடுத்து": "remember",
    "நினைவில்": "remember",
    "வணக்கம்": "hello",
    "பாப்லூ": "babloo",
    "என்ன": "what",
    "பண்ற": "doing",
    "பண்றீங்க": "doing",
    "உதவி": "help",
    "பண்ணுவ": "do",
    "புரியுற": "understandable",
    "மாதிரி": "like",
    "விளக்கு": "explain",
    "ஷெட்யூல்": "schedule",
}

# Tanglish spelling variants -> canonical tokens
TANGLISH_TOKEN_MAP: dict[str, str] = {
    "yt": "youtube",
    "youtub": "youtube",
    "calc": "calculator",
    "calci": "calculator",
    "explorer": "file explorer",
    "settings": "windows settings",
    "wi-fi": "wifi",
    "evlo": "how much",
    "evalo": "how much",
    "evvalavu": "how much",
    "iruku": "is there",
    "irukku": "is there",
    "pannu": "do",
    "panni": "do",
    "panna": "do",
    "pannunga": "do",
    "kodu": "give",
    "sollu": "tell",
    "pesu": "speak",
    "thira": "open",
    "nyabagam": "remember",
    "nyabagapaduthu": "remember",
    "naalaikku": "tomorrow",
    "nalaiku": "tomorrow",
    "vanakkam": "hello",
    "babloo": "babloo",
}


@dataclass
class MultilingualAnalysis:
    """Result of Tamil/Tanglish/English normalization."""

    detected_language: str  # ta | tanglish | en | hi | ar | zh | es | fr
    has_tamil_script: bool
    has_tanglish: bool
    normalized_text: str
    language_switch_target: str | None = None  # ta | tanglish | en | auto | None
    conversational_intent: str | None = None  # greeting | status_chat | help_query | time_query


def detect_language_mode(text: str) -> tuple[str, bool, bool]:
    """Detect Tamil, Malayalam, Telugu, Kannada, Tanglish, English, or other scripts."""
    has_tamil = bool(re.search(r"[\u0B80-\u0BFF]", text))
    words = set(re.findall(r"[a-zA-Z]+", text.lower()))
    has_tanglish = bool(words & TANGLISH_MARKERS)

    if has_tamil:
        return "ta", True, has_tanglish
    if re.search(r"[\u0D00-\u0D7F]", text):
        return "ml", False, False  # Malayalam
    if re.search(r"[\u0C00-\u0C7F]", text):
        return "te", False, False  # Telugu
    if re.search(r"[\u0C80-\u0CFF]", text):
        return "kn", False, False  # Kannada
    if has_tanglish:
        return "tanglish", False, True
    if re.search(r"[\u0900-\u097F]", text):
        return "hi", False, False
    if re.search(r"[\u0600-\u06FF]", text):
        return "ar", False, False
    if re.search(r"[\u4E00-\u9FFF]", text):
        return "zh", False, False
    # Romanized Manglish / Tenglish / Kanglish / Hinglish detection
    if words & {"cheyyu", "thurakku", "parayu", "enthanu", "njan", "ningal", "samsarikku", "vendath", "alle"}:
        return "manglish", False, False
    if words & {"cheppu", "teruvu", "cheyi", "cheyandi", "emiti", "ela", "unnavu", "nenu", "matladu", "kavali"}:
        return "tenglish", False, False
    if words & {"maadu", "tere", "helu", "hegiddira", "nanu", "matanadu", "beku", "illa", "yake"}:
        return "kanglish", False, False
    if words & {"kholo", "chalao", "batao", "kaise", "kya", "nahi", "haan", "theek", "karo", "samjhao"}:
        return "hinglish", False, False
    if re.search(r"\b(hola|abrir|memoria|sistema)\b", text, re.IGNORECASE):
        return "es", False, False
    if re.search(r"\b(bonjour|ouvrir|mémoire|système)\b", text, re.IGNORECASE):
        return "fr", False, False
    return "en", False, False


def normalize_tamil_tanglish(text: str) -> MultilingualAnalysis:
    """Normalize Tamil script and Tanglish expressions into canonical intent tokens."""
    lang, has_tamil, has_tanglish = detect_language_mode(text)
    lower = text.strip().lower()

    # 1. Explicit language-switching commands
    if any(
        p in lower
        for p in (
            "தமிழில் பேசு",
            "தமிழ்ல பேசு",
            "தமிழ்ல பதில் சொல்லு",
            "தமிழில் பதில்",
            "tamil la pesu",
            "tamilil pesu",
            "speak in tamil",
        )
    ):
        return MultilingualAnalysis(
            detected_language=lang,
            has_tamil_script=has_tamil,
            has_tanglish=has_tanglish,
            normalized_text="switch language to tamil",
            language_switch_target="ta",
        )

    if any(p in lower for p in ("tanglish la pesu", "tanglish-la pesu", "speak in tanglish")):
        return MultilingualAnalysis(
            detected_language=lang,
            has_tamil_script=has_tamil,
            has_tanglish=has_tanglish,
            normalized_text="switch language to tanglish",
            language_switch_target="tanglish",
        )

    if any(p in lower for p in ("speak in english", "english la pesu", "ஆங்கிலத்தில் பேசு")):
        return MultilingualAnalysis(
            detected_language=lang,
            has_tamil_script=has_tamil,
            has_tanglish=has_tanglish,
            normalized_text="switch language to english",
            language_switch_target="en",
        )

    if any(
        p in lower
        for p in (
            "മലയാളത്തിൽ സംസാരിക്കൂ",
            "മലയാളത്തിൽ പറയൂ",
            "speak in malayalam",
            "malayalamil samsarikku",
            "malayalathil parayu",
        )
    ):
        return MultilingualAnalysis(
            detected_language=lang,
            has_tamil_script=has_tamil,
            has_tanglish=has_tanglish,
            normalized_text="switch language to malayalam",
            language_switch_target="ml",
        )

    if any(
        p in lower
        for p in (
            "తెలుగులో మాట్లాడు",
            "తెలుగులో చెప్పు",
            "speak in telugu",
            "telugulo matladu",
            "telugu lo cheppu",
        )
    ):
        return MultilingualAnalysis(
            detected_language=lang,
            has_tamil_script=has_tamil,
            has_tanglish=has_tanglish,
            normalized_text="switch language to telugu",
            language_switch_target="te",
        )

    if any(
        p in lower
        for p in (
            "ಕನ್ನಡದಲ್ಲಿ ಮಾತನಾಡು",
            "ಕನ್ನಡದಲ್ಲಿ ಹೇಳು",
            "speak in kannada",
            "kannadadalli matanadu",
            "kannada dalli helu",
        )
    ):
        return MultilingualAnalysis(
            detected_language=lang,
            has_tamil_script=has_tamil,
            has_tanglish=has_tanglish,
            normalized_text="switch language to kannada",
            language_switch_target="kn",
        )

    if any(p in lower for p in ("हिंदी में बोलो", "हिन्दी में बात करो", "speak in hindi", "hindi mein bolo")):
        return MultilingualAnalysis(
            detected_language=lang,
            has_tamil_script=has_tamil,
            has_tanglish=has_tanglish,
            normalized_text="switch language to hindi",
            language_switch_target="hi",
        )

    # 2. Token-by-token normalization (Tamil + Malayalam + Telugu + Kannada + Hindi + Tanglish)
    tokens = re.findall(r"[\u0900-\u097F\u0B80-\u0BFF\u0D00-\u0D7F\u0C00-\u0C7F\u0C80-\u0CFF]+|[a-zA-Z0-9._-]+", lower)
    south_indian_tokens: dict[str, str] = {
        "തുറക്കൂ": "open",
        "തുറക്കുക": "open",
        "ഓപ്പൺ": "open",
        "യൂട്യൂബ്": "youtube",
        "കാൽക്കുലേറ്റർ": "calculator",
        "खोलो": "open",
        "खोलें": "open",
        "चलाओ": "play",
        "यूट्यूब": "youtube",
        "ओपन": "open",
        "ओపెన్": "open",
        "ఓపెన్": "open",
        "తెరువు": "open",
        "చేయి": "do",
        "యూట్యూబ్": "youtube",
        "క్యాలిక్యులేటర్": "calculator",
        "ತೆರೆ": "open",
        "ಓಪನ್": "open",
        "ಮಾಡು": "do",
        "ಯೂಟ್ಯೂಬ್": "youtube",
        "ಕ್ಯಾಲ್ಕುಲೇಟರ್": "calculator",
    }
    norm_tokens: list[str] = []
    for tok in tokens:
        if tok in TAMIL_TOKEN_MAP:
            norm_tokens.append(TAMIL_TOKEN_MAP[tok])
        elif tok in TANGLISH_TOKEN_MAP:
            norm_tokens.append(TANGLISH_TOKEN_MAP[tok])
        elif tok in south_indian_tokens:
            norm_tokens.append(south_indian_tokens[tok])
        else:
            norm_tokens.append(tok)

    normalized = " ".join(norm_tokens)

    # 3. Conversational intents (greetings, status, help, Tamil capability, wellbeing)
    conv_intent: str | None = None
    if any(
        k in lower
        for k in (
            "can you speak tamil",
            "do you speak tamil",
            "do you know tamil",
            "can you talk in tamil",
            "தமிழில் பேச முடியுமா",
            "தமிழ்ல பேச முடியுமா",
            "தமிழ் தெரியுமா",
            "unakku tamil theriyuma",
            "tamil pesa mudiyuma",
            "tamil theriyuma",
        )
    ):
        conv_intent = "tamil_capability_query"
    elif any(
        k in lower
        for k in (
            "இன்று எப்படி இருக்கிறது",
            "எப்படி இருக்கீங்க",
            "எப்படி இருக்க",
            "eppadi irukke",
            "eppadi irukkinga",
        )
    ):
        conv_intent = "wellbeing_query"
    elif any(k in lower for k in ("வணக்கம்", "vanakkam", "നമസ്കാരം", "నమస్కారం", "నమస్తే", "ನಮಸ್ಕಾರ")) and len(tokens) <= 4:
        conv_intent = "greeting"
    elif any(k in lower for k in ("என்ன பண்ற", "என்ன பண்றீங்க", "enna panra", "enna pandra")):
        conv_intent = "status_chat"
    elif any(k in lower for k in ("என்ன உதவி", "enna udhavi", "what can you do")):
        conv_intent = "help_query"
    elif any(k in lower for k in ("என்ன time", "என்ன நேரம்", "இப்போ என்ன time", "ippo enna time")):
        conv_intent = "time_query"

    return MultilingualAnalysis(
        detected_language=lang,
        has_tamil_script=has_tamil,
        has_tanglish=has_tanglish,
        normalized_text=normalized,
        conversational_intent=conv_intent,
    )


def format_tamil_reply(key: str, lang: str, **kwargs: str) -> str:
    """Return natural, grammatically sound Tamil / Tanglish / Indic / English OS responses."""
    norm_lang = {
        "manglish": "ml",
        "tenglish": "te",
        "kanglish": "kn",
        "hinglish": "hi",
    }.get(lang, lang)
    is_ta = norm_lang == "ta"
    is_tanglish = norm_lang == "tanglish"

    if key == "tamil_capability_query":
        if is_tanglish:
            return "Aama, enaku Tamil theriyum! Neenga Tamil-layo illa Tanglish-layo enkitta pesalam."
        return "ஆம், என்னால் தமிழில் பேச முடியும்! நீங்கள் தமிழிலேயே என்னிடம் பேசலாம்."

    if key == "wellbeing_query":
        if is_ta:
            return "நான் நன்றாக இருக்கிறேன், நன்றி! இன்று உங்களுக்கு என்ன உதவி செய்ய வேண்டும்?"
        if is_tanglish:
            return "Naan nalla irukken, thanks! Inniku ungalukku enna udhavi venum?"
        return "I'm doing great, thank you! How can I assist you today?"

    if key == "greeting":
        if is_ta:
            return "வணக்கம்! நான் பாப்லூ. இன்று உங்களுக்கு என்ன உதவி செய்ய வேண்டும்?"
        if is_tanglish:
            return "Vanakkam! Naan BABLOO. Inniku ungalukku enna udhavi venum?"
        if norm_lang == "ml":
            return "നമസ്കാരം! ഞാൻ ബാബ്ലൂ ആണ്. ഇന്ന് നിങ്ങൾക്ക് എന്ത് സഹായമാണ് വേണ്ടത്?"
        if norm_lang == "te":
            return "నమస్కారం! నేను బాబ్లూని. ఈరోజు మీకు ఏ సహాయం కావాలి?"
        if norm_lang == "kn":
            return "ನಮಸ್ಕಾರ! ನಾನು ಬಾಬ್ಲೂ. ಇಂದು ನಿಮಗೆ ಏನು ಸಹಾಯ ಬೇಕು?"
        if norm_lang == "hi":
            return "नमस्ते! मैं बाब्लू हूँ। आज मैं आपकी क्या मदद कर सकता हूँ?"
        return "Hello! I am BABLOO. How can I assist you today?"

    if key == "status_chat":
        if is_ta:
            return "உங்களுக்காகக் காத்திருக்கிறேன்! என்ன செய்ய வேண்டும்?"
        if is_tanglish:
            return "Ungalukkaga wait pannitu irukken! Enna seiyanum?"
        if norm_lang == "ml":
            return "ഞാൻ തയ്യാറാണ്! എന്താണ് ചെയ്യേണ്ടത്?"
        if norm_lang == "te":
            return "నేను సిద్ధంగా ఉన్నాను! ఏం చేయాలో చెప్పండి?"
        if norm_lang == "kn":
            return "ನಾನು ಸಿದ್ಧವಾಗಿದ್ದೇನೆ! ಏನು ಮಾಡಬೇಕು ಹೇಳಿ?"
        if norm_lang == "hi":
            return "मैं तैयार हूँ! बताइए क्या करना है?"
        return "Standing by and ready. What would you like me to do?"

    if key == "help_query":
        if is_ta:
            return (
                "நான் உங்கள் சாதனங்களைக் கட்டுப்படுத்த, செயலிகளைத் திறக்க, பேட்டரி மற்றும் "
                "நினைவகத்தை நிர்வகிக்க, மேலும் உங்கள் கேள்விகளுக்குப் பதிலளிக்க உதவ முடியும்."
            )
        if is_tanglish:
            return (
                "Naan apps open panna, battery & system status paaka, memory save panna, "
                "appuram unga kelvigalukku bathil solla udhavi pannuven."
            )
        if norm_lang == "hi":
            return "मैं ऐप्स खोल सकता हूँ, सिस्टम स्टेटस देख सकता हूँ, मेमोरी सेव कर सकता हूँ और आपके सवालों के जवाब दे सकता हूँ।"
        return "I can launch approved apps, check device telemetry, manage your memory, and answer questions."

    if key == "confirm_app_launch":
        app = kwargs.get("display", "application")
        if is_ta:
            return f"சரி! {app} திறக்கத் தயாராக இருக்கிறேன். அனுமதி தேவைப்பட்டால் உறுதிப்படுத்துங்கள்."
        if is_tanglish:
            return f"Sari! {app} open panna ready-aa irukken. Permission confirm pannunga."
        if norm_lang == "hi":
            return f"{app} खोलने के लिए आपकी अनुमति आवश्यक है।"
        return f"Opening {app} requires your approval."

    if key == "windows_offline":
        if is_ta:
            return "Windows agent இப்போது இணைப்பில் இல்லை. தயவுசெய்து BABLOO Desktop Agent-ஐ இயக்கவும்."
        if is_tanglish:
            return "Windows agent ippo offline-la irukku. Please BABLOO Desktop Agent-a start pannunga."
        if norm_lang == "hi":
            return "Windows agent ऑफ़लाइन है। कृपया BABLOO Desktop Agent शुरू करें।"
        return "Windows agent is offline. Please start BABLOO Desktop Agent."

    if key == "lang_switched":
        target = kwargs.get("target", "en")
        if target == "ta":
            return "சரி! இனி தமிழில் பேசுகிறேன்."
        if target == "tanglish":
            return "Sari! Ini Tanglish-la pesuren."
        if target == "ml":
            return "ശരി! ഇനി മലയാളത്തിൽ സംസാരിക്കാം."
        if target == "te":
            return "సరే! ఇకపై తెలుగులో మాట్లాడతాను."
        if target == "kn":
            return "ಸರಿ! ಇನ್ನು ಮುಂದೆ ಕನ್ನಡದಲ್ಲಿ ಮಾತನಾಡುತ್ತೇನೆ."
        if target == "hi":
            return "ठीक है! अब से मैं हिंदी में बात करूँगा।"
        return "Sure! I will respond in English from now on."

    return ""
