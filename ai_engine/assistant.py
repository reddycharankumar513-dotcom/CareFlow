"""Consent-first, deterministic intake graph. No autonomous diagnosis or external calls."""

import re
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

LANGUAGES = {
    "en": "English",
    "te": "తెలుగు",
    "hi": "हिन्दी",
    "ta": "தமிழ்",
    "kn": "ಕನ್ನಡ",
    "ml": "മലയാളം",
    "bn": "বাংলা",
    "mr": "मराठी",
    "gu": "ગુજરાતી",
    "pa": "ਪੰਜਾਬੀ",
    "ur": "اردو",
    "or": "ଓଡ଼ିଆ",
}
FIELDS = (
    "age",
    "symptoms",
    "duration",
    "severity",
    "medical_history",
    "medications",
    "allergies",
    "associated_symptoms",
    "recent_procedures",
    "vital_signs",
)
QUESTIONS = {
    "en": [
        "What is your age or age group?",
        "What symptoms would you like to report?",
        "How long have you had these symptoms?",
        "How severe do they feel in your own words?",
        "What existing conditions or recent procedures should the clinician know about?",
        "What medicines are you currently taking?",
        "Do you have any known allergies?",
    ],
    "te": [
        "మీ వయస్సు లేదా వయస్సు వర్గం ఏమిటి?",
        "మీరు ఏ లక్షణాలను తెలియజేయాలనుకుంటున్నారు?",
        "ఈ లక్షణాలు ఎంతకాలంగా ఉన్నాయి?",
        "లక్షణాల తీవ్రతను మీ మాటల్లో వివరించండి.",
        "మీకు ఉన్న వ్యాధులు లేదా ఇటీవల జరిగిన వైద్య ప్రక్రియలు ఏమిటి?",
        "ప్రస్తుతం మీరు ఏ మందులు తీసుకుంటున్నారు?",
        "మీకు తెలిసిన అలెర్జీలు ఏమైనా ఉన్నాయా?",
    ],
    "hi": [
        "आपकी उम्र या आयु वर्ग क्या है?",
        "आप कौन से लक्षण बताना चाहते हैं?",
        "ये लक्षण कब से हैं?",
        "अपने शब्दों में बताएं कि लक्षण कितने गंभीर हैं।",
        "क्या कोई पुरानी बीमारी या हाल की चिकित्सा प्रक्रिया है?",
        "आप अभी कौन सी दवाएं ले रहे हैं?",
        "क्या आपको कोई ज्ञात एलर्जी है?",
    ],
}
QUESTIONS["en"].extend(
    [
        "Are there any other symptoms you want to report? You may say unknown or skip.",
        "Have you had any recent medical procedures? You may say unknown or skip.",
        "Do you have any measured vital signs to share? Please include units; do not guess. You may skip.",
    ]
)
QUESTIONS["te"].extend(
    [
        "మీకు ఇతర లక్షణాలు ఏమైనా ఉన్నాయా? తెలియకపోతే దాటవేయవచ్చు.",
        "ఇటీవల వైద్య ప్రక్రియలు ఏమైనా జరిగాయా? తెలియకపోతే దాటవేయవచ్చు.",
        "కొలిచిన వైద్య విలువలు ఉంటే యూనిట్లతో చెప్పండి. ఊహించవద్దు. దాటవేయవచ్చు.",
    ]
)
QUESTIONS["hi"].extend(
    [
        "क्या कोई और लक्षण हैं? आप अज्ञात या छोड़ें कह सकते हैं।",
        "क्या हाल में कोई चिकित्सा प्रक्रिया हुई है? आप छोड़ सकते हैं।",
        "क्या आपके पास मापे गए महत्वपूर्ण संकेत हैं? इकाइयां बताएं, अनुमान न लगाएं। आप छोड़ सकते हैं।",
    ]
)
REFUSAL = {
    "en": "I cannot diagnose, prescribe medication, change doses, or interpret scans as a diagnosis. Please ask a qualified clinician. I can collect your reported symptoms for review.",
    "te": "నేను రోగ నిర్ధారణ, మందుల సూచన లేదా మోతాదు మార్పులు చేయలేను. అర్హతగల వైద్యుని సంప్రదించండి. సమీక్ష కోసం మీరు తెలిపే లక్షణాలను నమోదు చేయగలను.",
    "hi": "मैं निदान, दवा लिखना या खुराक बदलना नहीं कर सकता। कृपया योग्य चिकित्सक से पूछें। समीक्षा के लिए आपके बताए लक्षण दर्ज कर सकता हूं।",
}
EMERGENCY = {
    "en": "This may be an emergency. Seek immediate professional medical help or contact your local emergency services now. Do not wait for this chat. No emergency service has been contacted by this assistant.",
    "te": "ఇది అత్యవసర పరిస్థితి కావచ్చు. వెంటనే వైద్య సహాయం పొందండి లేదా స్థానిక అత్యవసర సేవలను సంప్రదించండి. ఈ చాట్ కోసం వేచి ఉండకండి. ఈ సహాయకుడు అత్యవసర సేవలను సంప్రదించలేదు.",
    "hi": "यह आपात स्थिति हो सकती है। तुरंत चिकित्सा सहायता लें या स्थानीय आपातकालीन सेवाओं से संपर्क करें। इस चैट का इंतजार न करें। इस सहायक ने आपातकालीन सेवाओं से संपर्क नहीं किया है।",
}
# Conservative prototype rules: require clinician and native-speaker validation before deployment.
WARNING_PATTERNS = [
    r"\b(chest pain|can'?t breathe|cannot breathe|difficulty breathing|not breathing|unconscious|uncontrolled bleeding|severe bleeding|seizure|stroke|anaphylaxis|overdose)\b",
    r"ఛాతీ నొప్పి|శ్వాస తీసుకోలే|ఊపిరి ఆడ|అపస్మారక|తీవ్ర రక్తస్రావం",
    r"सीने में दर्द|सांस नहीं|साँस नहीं|बेहोश|बहुत खून|दौरा",
    r"saans nahi|saans nahin|behoosh|chati mein dard|oopiri aad|chati noppi",
]
SOURCE = {
    "title": "NHS: When to call emergency services (UK reference; use your local service)",
    "url": "https://www.nhs.uk/nhs-services/urgent-and-emergency-care-services/when-to-call-999/",
}


class IntakeState(TypedDict, total=False):
    # API owns message/language/consent; intake owns facts; safety owns emergency/response.
    message: str
    language: str
    consent: bool
    facts: dict[str, str]
    awaiting: str | None
    is_emergency: bool
    response: str
    selected_agent: str
    sources: list[dict]


def language_for(text: str, requested: str, previous: str = "en") -> str:
    if requested != "auto":
        return requested
    if re.search(r"[\u0c00-\u0c7f]", text):
        return "te"
    if re.search(r"[\u0900-\u097f]", text):
        # Devanagari is shared: ask for explicit selection rather than infer Hindi vs Marathi.
        return previous if previous in {"hi", "mr"} else "hi"
    return previous


def safety(state: IntakeState):
    emergency = any(
        re.search(p, state["message"], re.IGNORECASE) for p in WARNING_PATTERNS
    )
    return {"is_emergency": emergency, "sources": [SOURCE] if emergency else []}


def intake(state: IntakeState):
    lang = state["language"] if state["language"] in QUESTIONS else "en"
    if state["is_emergency"]:
        return {
            "response": EMERGENCY[lang],
            "selected_agent": "clinical_safety",
            "awaiting": None,
        }
    if re.search(
        r"prescrib|diagnos|what medicine|which medicine|dosage|change.*dose|మందు ఇవ్వ|మందులు సూచించ|दवा लिख|खुराक बदल",
        state["message"],
        re.IGNORECASE,
    ):
        return {"response": REFUSAL[lang], "selected_agent": "clinical_safety"}
    if not state["consent"]:
        return {
            "response": {
                "en": "Please consent before sharing health information. You can still seek emergency help immediately.",
                "te": "ఆరోగ్య సమాచారం పంచుకునే ముందు మీ సమ్మతి ఇవ్వండి.",
                "hi": "स्वास्थ्य जानकारी साझा करने से पहले सहमति दें।",
            }[lang],
            "selected_agent": "supervisor",
        }
    facts = dict(state.get("facts", {}))
    awaiting = state.get("awaiting")
    if awaiting:
        facts[awaiting] = state[
            "message"
        ]  # patient-reported text only; no inferred history
    missing = [f for f in FIELDS if f not in facts]
    if missing:
        field = missing[0]
        response = QUESTIONS[lang][FIELDS.index(field)]
    else:
        field = None
        response = {
            "en": "Your patient-reported summary is ready for a clinician. This assistant cannot diagnose, prescribe, or confirm urgency. Please arrange professional assessment; seek immediate help if you feel seriously unwell.",
            "te": "మీరు తెలిపిన వివరాలు వైద్యుని సమీక్షకు సిద్ధంగా ఉన్నాయి. ఈ సహాయకుడు రోగ నిర్ధారణ లేదా మందుల సూచనలు చేయలేడు. వైద్యుని సంప్రదించండి.",
            "hi": "आपके बताए विवरण चिकित्सक की समीक्षा के लिए तैयार हैं। यह सहायक निदान या दवा नहीं दे सकता। कृपया चिकित्सक से संपर्क करें।",
        }[lang]
    if state["language"] not in QUESTIONS:
        response = (
            "This language is registered but conversation support is pending. English fallback: "
            + response
        )
    return {
        "facts": facts,
        "awaiting": field,
        "response": response,
        "selected_agent": "symptom_collection",
    }


builder = StateGraph(IntakeState)
builder.add_node("clinical_safety", safety)
builder.add_node("symptom_collection", intake)
builder.add_edge(START, "clinical_safety")
builder.add_edge("clinical_safety", "symptom_collection")
builder.add_edge("symptom_collection", END)
# State is restored and committed by the API in an encrypted SQL checkpoint with optimistic locking.
INTAKE_GRAPH = builder.compile()
