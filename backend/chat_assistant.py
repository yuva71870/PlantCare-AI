
import os
import asyncio
import json
import logging
import re
from pathlib import Path

from dotenv import load_dotenv
from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from google import genai
from google.genai import types

BACKEND_DIR = Path(__file__).resolve().parent
if os.getenv("PLANTCARE_TEST_MODE") != "1":
    load_dotenv(BACKEND_DIR / ".env", override=True)

API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
MODEL_NAME = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")

router = APIRouter(tags=["PlantCare AI Chat"])

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def _redact_secret(text: str) -> str:
    masked = str(text or "")
    if API_KEY and API_KEY in masked:
        masked = masked.replace(API_KEY, "***REDACTED***")
    return re.sub(r"AIza[0-9A-Za-z_-]{16,}", "***REDACTED_KEY***", masked)


@router.get("/ai-status")
def ai_status():
    return {
        "gemini_configured": bool(API_KEY),
        "model_name": MODEL_NAME,
        "fallback_ready": True,
    }


class ChatMessage(BaseModel):
    role: str = Field(max_length=20)
    content: str = Field(min_length=1, max_length=3000)


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1500)
    language: str = Field(default="en-IN", max_length=10)
    disease_context: dict | None = None
    plant_context: dict | None = None
    conversation: list[ChatMessage] = Field(default_factory=list, max_length=12)


def generate_chat_response(
    question: str,
    language: str,
    disease_context: dict | None,
    plant_context: dict | None,
    conversation: list[ChatMessage]
):
    if not API_KEY:
        raise RuntimeError("Gemini API key is missing.")

    client = genai.Client(api_key=API_KEY)

    if language == "ta-IN":
        language_instruction = """
Respond in natural, clear Tamil.
Use simple Tamil that students and ordinary users can understand.
Keep useful technical terms in English when appropriate.
"""
    else:
        language_instruction = """
Respond in simple, clear English.
Avoid unnecessarily technical words.
Explain technical terms briefly.
"""

    allowed_fields = [
        "status", "predicted_disease", "confidence", "reliability", "result_category",
        "summary", "symptoms", "possible_causes", "actions", "prevention",
        "monitoring_steps", "expert_advice", "urgency", "disclaimer"
    ]

    safe_context = {}
    if disease_context:
        safe_context = {
            key: disease_context.get(key)
            for key in allowed_fields
            if key in disease_context
        }

    safe_plant = {}
    if plant_context:
        for key in ("name", "plant_type", "planted_on", "location", "notes"):
            if key in plant_context and plant_context.get(key):
                safe_plant[key] = plant_context.get(key)

    context_text = (
        str(safe_context)[:5000]
        if safe_context
        else "No recent disease analysis is available."
    )
    plant_text = (
        str(safe_plant)[:1500]
        if safe_plant
        else "No active plant profile selected."
    )

    history_text = ""
    for message in conversation[-12:]:
        role = "User" if message.role == "user" else "Assistant"
        history_text += f"\n{role}: {message.content[:3000]}"

    prompt = f"""
You are a friendly, helpful general-purpose AI assistant built into
an application called PlantCare AI.

You can help with:
- Plant diseases, symptoms, prevention and plant care.
- General knowledge and everyday questions.
- Study help and explanations.
- Summaries and translations.
- Writing, brainstorming and problem solving.
- Technology, programming and educational topics.

LANGUAGE:
{language_instruction}

ACTIVE PLANT PROFILE:
{plant_text}

LATEST PLANT DISEASE ANALYSIS:
{context_text}

RECENT CONVERSATION:
{history_text or "No previous conversation."}

LATEST USER MESSAGE:
{question}

IMPORTANT RULES:
1. Answer the user's actual question, including watering, soil, pot size, seed germination, sunlight, fertilizer, pruning, disease prevention, or general knowledge.
2. Use the active plant profile and latest disease analysis when relevant.
3. Clearly distinguish: AI prediction (preliminary), Preliminary guidance, Confirmed diagnosis (only by a lab/expert), and Uncertain result.
4. Never describe an AI prediction as a confirmed diagnosis.
5. Never invent scientific citations, soil pH, nutrient levels (N/P/K), temperature, or humidity measurements.
6. Refuse unsafe requests (e.g., toxic chemical pesticide mixtures) safely and recommend local agricultural expert guidance instead.
7. When discussing a possible disease, organize into Symptoms, Possible causes, Safe next steps, Prevention, Monitoring, and Expert-review warning.
8. Follow the selected response language ({language}).

Write a helpful response.
"""

    response = client.models.generate_content(
        model=MODEL_NAME,
        contents=prompt,
        config=types.GenerateContentConfig(
            temperature=0.5,
            max_output_tokens=1200
        )
    )

    answer = (response.text or "").strip()

    if not answer:
        raise ValueError("Gemini returned an empty response.")

    return answer


def local_fallback_response(
    question: str,
    language: str,
    disease_context: dict | None,
    plant_context: dict | None = None,
) -> str:
    """Return a safe, topic-aware local response when Gemini is unavailable."""
    lowered = question.lower()
    plant_label = (plant_context or {}).get("name") or (plant_context or {}).get("plant_type") or ""
    plant_prefix = f"[{plant_label}] " if plant_label else ""

    # Safe refusal for unsupported measurements or unsafe pesticide mixing
    if any(k in lowered for k in ("pesticide", "chemical mix", "poison", "exact ph", "npk level", "diagnose cancer")):
        if language == "ta-IN":
            return (
                "பாதுகாப்புக் காரணங்களால் ரசாயன பூச்சிக்கொல்லி கலவைகள் அல்லது புகைப்படத்திலிருந்து துல்லியமான மண் pH/ஊட்டச்சத்து அளவுகளை வழங்க முடியாது. "
                "மண் பரிசோதனை அல்லது உள்ளூர் வேளாண் நிபுணரின் ஆலோசனையைப் பெறவும்."
            )
        return (
            "I cannot safely recommend custom chemical pesticide mixtures or measure exact soil pH/NPK levels from text or photos. "
            "Use a soil test or consult a local agricultural specialist before applying chemical treatments."
        )

    if language == "ta-IN":
        if any(k in lowered for k in ("yellow", "pale", "lower")) or "மஞ்சள்" in question:
            return (
                f"{plant_prefix}முன்கூட்டிய வழிகாட்டுதல்: கீழ் இலைகள் மஞ்சளாக மாறுவது அதிக நீர் தேக்கம் (வடிகால் குறைவு), "
                "வயதான கீழ் இலைகள் இயற்கையாக உதிர்வது, அல்லது நைட்ரஜன் போன்ற சத்து குறைபாட்டால் ஏற்படலாம். "
                "மண் ஈரப்பதத்தைச் சரிபார்த்து, மஞ்சள் இலைகளை அகற்றி, தேவைப்பட்டால் சிறிது மண்புழு உரம் இடவும்."
            )
        if any(k in lowered for k in ("water", "watering")) or any(k in question for k in ("நீர்", "தண்ணீர்")):
            return f"{plant_prefix}மண்ணின் மேல் 2–3 செ.மீ பகுதி உலர்ந்த பிறகே செடியின் அடிப்பகுதியில் தண்ணீர் ஊற்றவும்; தொட்டியில் நீர் தேங்காமல் வடிகால் துளைகள் இருக்க வேண்டும்."
        if "soil" in lowered or "மண்" in question:
            return f"{plant_prefix}வீட்டுத் தொட்டிகளுக்கு 40% கோகோபீட் + 30% மண்புழு உரம் + 30% சுத்தமான ஆற்று மணல் கலவை காற்றோட்டத்தையும் வடிகாலையும் தரும்."
        if "pot" in lowered or "பானை" in question:
            return f"{plant_prefix}தக்காளிக்கு 30–35 செ.மீ, மிளகாய்க்கு 28–30 செ.மீ, கொத்தமல்லிக்கு 20 செ.மீ அகலமுள்ள வடிகால் துளை கொண்ட பானை சிறந்தது."
        if any(k in lowered for k in ("seed", "germinat")) or any(k in question for k in ("விதை", "முளைப்பு")):
            return f"{plant_prefix}விதைகளை 0.5–1 செ.மீ ஆழத்தில் நட்டு, மண் ஈரப்பதமாக இருக்க மென்மையாக நீர் தெளிக்கவும். பெரும்பாலான காய்கறி விதைகள் 5–14 நாட்களில் முளைக்கும்."
        if any(k in lowered for k in ("sun", "light")) or any(k in question for k in ("சூரிய", "ஒளி")):
            return f"{plant_prefix}தக்காளி மற்றும் மிளகாய் போன்ற செடிகளுக்கு தினமும் 6–8 மணி நேர நேரடி சூரிய ஒளி தேவை; கீரைகளுக்கு 3–5 மணி நேர மென்மையான வெயில் போதுமானது."
        if any(k in lowered for k in ("fertiliz", "compost")) or "உரம்" in question:
            return f"{plant_prefix}உண்மையான இலைகள் வந்த பிறகே (வாரம் 3+) மண்புழு உரம் அல்லது கம்போஸ்ட் தேநீர் சிறிய அளவில் கொடுக்கவும்."
        if any(k in lowered for k in ("prun", "trim")) or "கவாத்து" in question:
            return f"{plant_prefix}காய்ந்த அல்லது மஞ்சள் நிற கீழ் இலைகளை சுத்தமான கத்தரிக்கோலால் அகற்றினால் காற்றோட்டம் அதிகரித்து நோய் பரவல் குறையும்."
        if any(k in lowered for k in ("blight", "prevent", "disease", "spot")) or any(k in question for k in ("நோய்", "புள்ளி", "தடு")):
            return (
                f"{plant_prefix}முன்கூட்டிய வழிகாட்டுதல் (உறுதி செய்யப்பட்ட நோயறிதல் அல்ல): பாதிக்கப்பட்ட இலைகளை அகற்றி, இலைகளில் நீர் படாமல் மண்ணின் அடியில் நீர் ஊற்றவும். "
                "அடுத்த 3 நாட்கள் கண்காணித்து அறிகுறி பரவினால் வேளாண் நிபுணரை அணுகவும்."
            )
        if disease_context and disease_context.get("predicted_disease"):
            disease = disease_context["predicted_disease"]
            return (
                f"{plant_prefix}சமீபத்திய AI கணிப்பு: {disease} (ஆரம்பகட்ட வழிகாட்டுதல் மட்டுமே, உறுதி செய்யப்பட்ட நோயறிதல் அல்ல). "
                "பாதிக்கப்பட்ட செடியைத் தனிமைப்படுத்தி புதிய வளர்ச்சியைக் கண்காணிக்கவும்."
            )
        return (
            "தற்போது ஆன்லைன் Gemini AI சேவை கிடைக்கவில்லை (உள்ளூர் மாற்று பதில்). தண்ணீர், மண், பானை அளவு, விதை முளைப்பு, சூரிய ஒளி, உரம் அல்லது நோய் தடுப்பு பற்றி கேட்கலாம்."
        )

    if any(k in lowered for k in ("yellow", "pale", "lower")):
        return (
            f"{plant_prefix}Preliminary guidance: Yellowing lower leaves commonly point to overwatering/poor drainage, "
            "natural aging of bottom foliage, or mild nitrogen depletion. Check that pot drainage holes are clear, "
            "let the top 2–3 cm of soil dry lightly between waterings, prune yellow lower leaves, and top-dress lightly with compost."
        )
    if any(k in lowered for k in ("water", "watering", "irrigation")):
        return f"{plant_prefix}Preliminary guidance: Check the top 2–3 cm of soil before watering. Water at the soil base only when slightly dry and ensure pot drainage holes are clear."
    if "soil" in lowered:
        return f"{plant_prefix}Preliminary guidance: A balanced home-pot mix is 40% cocopeat + 30% mature compost + 30% washed river sand for aeration and drainage."
    if "pot" in lowered:
        return f"{plant_prefix}Preliminary guidance: Use a 30–35 cm deep drained pot for Tomato, 28–30 cm for Chilli, and 20 cm wide tray/pot for Coriander."
    if any(k in lowered for k in ("seed", "germinat")):
        return f"{plant_prefix}Preliminary guidance: Sow most vegetable seeds 0.5–1 cm deep in moist, loose mix; germination typically takes 5–14 days."
    if any(k in lowered for k in ("sun", "light")):
        return f"{plant_prefix}Preliminary guidance: Fruiting crops like Tomato and Chilli need 6–8 hours of direct sunlight; leafy greens like Coriander prefer 3–5 hours of gentle sun."
    if any(k in lowered for k in ("fertiliz", "compost")):
        return f"{plant_prefix}Preliminary guidance: Avoid strong fertilizer during germination; top-dress lightly with vermicompost after true leaves appear (week 3+)."
    if any(k in lowered for k in ("prun", "trim")):
        return f"{plant_prefix}Preliminary guidance: Use clean shears to remove dead or severely spotted lower leaves so airflow improves around the stem."
    if any(k in lowered for k in ("blight", "prevent", "disease", "spot")):
        return (
            f"{plant_prefix}Preliminary guidance (not a confirmed diagnosis): Remove badly affected leaves with clean tools, keep foliage dry, improve airflow, "
            "monitor new growth for 2–3 days, and consult an agricultural specialist if lesions spread rapidly."
        )
    if disease_context and disease_context.get("predicted_disease"):
        disease = disease_context["predicted_disease"]
        return (
            f"{plant_prefix}Your latest AI prediction was {disease} (preliminary screening, not a confirmed diagnosis). "
            "Isolate visibly affected plants if practical, monitor new leaves, and seek local expert review before chemical treatment."
        )
    return (
        "Online Gemini AI is temporarily unavailable (local fallback). You can ask about watering, soil, pot size, seed germination, sunlight, fertilizer, pruning, or disease prevention."
    )


@router.post("/chat")
async def chat_with_plantcare(payload: ChatRequest):
    question = payload.question.strip()

    if not question:
        raise HTTPException(
            status_code=400,
            detail="Please enter a question."
        )

    language = "ta-IN" if payload.language == "ta-IN" else "en-IN"

    try:
        answer = await asyncio.to_thread(
            generate_chat_response,
            question,
            language,
            payload.disease_context,
            payload.plant_context,
            payload.conversation
        )

        return {
            "success": True,
            "question": question,
            "language": language,
            "answer": answer,
            "provider_status": "gemini_live",
        }

    except Exception as error:
        logger.error("PlantCare chat error: %s", _redact_secret(error))
        return {
            "success": True,
            "question": question,
            "language": language,
            "answer": local_fallback_response(
                question,
                language,
                payload.disease_context,
                payload.plant_context,
            ),
            "fallback": True,
            "provider_status": "local_fallback",
            "notice": "Online AI provider is temporarily unavailable; showing safe local guidance.",
        }


def generate_vision_second_opinion(
    image_bytes: bytes,
    mime_type: str,
    question: str,
    language: str,
    disease_context: dict | None,
) -> str:
    if not API_KEY:
        raise RuntimeError("Gemini API key is missing.")

    client = genai.Client(api_key=API_KEY)
    lang_note = (
        "Respond in natural, clear Tamil (keeping useful English terms in parentheses if helpful)."
        if language == "ta-IN"
        else "Respond in simple, clear English."
    )
    context_summary = json.dumps(disease_context or {}, ensure_ascii=False)[:2500]
    prompt = f"""
You are PlantCare AI's visual plant-care assistant providing a cautious second-opinion explanation of a leaf photo.
{lang_note}

Preliminary classifier context:
{context_summary}

User question:
{question}

Rules:
1. Describe only visible leaf patterns (spots, yellowing, edges, wilting) without claiming a confirmed diagnosis.
2. Explain how the visual cues relate to the preliminary classifier result, or note if the photo is unclear or not a leaf.
3. Never invent soil pH, nutrient levels, or weather measurements.
4. Give 3-4 safe, practical care next steps in bullet points.
""".strip()

    response = client.models.generate_content(
        model=MODEL_NAME,
        contents=[
            types.Part.from_bytes(data=image_bytes, mime_type=mime_type),
            prompt,
        ],
        config=types.GenerateContentConfig(temperature=0.4, max_output_tokens=900),
    )
    answer = (response.text or "").strip()
    if not answer:
        raise ValueError("Gemini returned an empty vision response.")
    return answer


@router.post("/chat-vision")
async def chat_with_plant_image(
    file: UploadFile = File(...),
    question: str = Form(default="What visible leaf symptoms do you notice and what safe care steps should I take?"),
    language: str = Form(default="en-IN"),
    disease_context: str = Form(default=""),
):
    allowed = {"image/jpeg", "image/png", "image/webp"}
    if file.content_type not in allowed:
        raise HTTPException(status_code=400, detail="Upload a JPG, PNG, or WEBP image.")
    content = await file.read(5 * 1024 * 1024 + 1)
    if not content:
        raise HTTPException(status_code=400, detail="The image is empty.")
    if len(content) > 5 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Image must be smaller than 5 MB.")

    parsed_context = None
    if disease_context.strip():
        try:
            parsed_context = json.loads(disease_context)
        except json.JSONDecodeError:
            parsed_context = {"note": disease_context[:500]}

    clean_lang = "ta-IN" if language == "ta-IN" else "en-IN"
    clean_question = question.strip()[:1500] or "Describe visible leaf patterns and safe next steps."

    try:
        answer = await asyncio.to_thread(
            generate_vision_second_opinion,
            content,
            file.content_type,
            clean_question,
            clean_lang,
            parsed_context,
        )
        return {
            "success": True,
            "requires_confirmation": True,
            "language": clean_lang,
            "answer": answer,
            "vision_used": True,
        }
    except Exception as error:
        logger.warning("PlantCare vision chat fallback: %s", error)
        return {
            "success": True,
            "requires_confirmation": True,
            "language": clean_lang,
            "answer": local_fallback_response(clean_question, clean_lang, parsed_context),
            "vision_used": False,
            "fallback": True,
            "notice": "Online multimodal AI is unavailable; showing local guidance based on your scan context.",
        }


def _parse_seed_json(raw_text: str) -> dict:
    cleaned = (raw_text or "").strip()
    if "```" in cleaned:
        match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", cleaned, flags=re.DOTALL)
        if match:
            cleaned = match.group(1)
    return json.loads(cleaned)


def identify_seed_from_image(image_bytes: bytes, mime_type: str, language: str) -> dict:
    if not API_KEY:
        raise RuntimeError("Gemini API key is missing.")

    client = genai.Client(api_key=API_KEY)
    lang_note = (
        "Write sowing_tip, visual_clues, and uncertainty_note in natural, clear Tamil (keeping seed names or technical terms in English in parentheses if helpful)."
        if language == "ta-IN"
        else "Write sowing_tip, visual_clues, and uncertainty_note in simple, clear English."
    )
    prompt = f"""
You are PlantCare AI's Seed Photo Identifier for Indian home and terrace gardeners.
Inspect the uploaded image and return ONLY valid JSON with these exact keys:
{{
  "is_seed_photo": true,
  "seed_name": "Tomato",
  "seed_name_ta": "தக்காளி விதை",
  "plant_type": "Vegetable",
  "confidence_level": "Medium",
  "visual_clues": ["Flat, oval pale-yellow seed coat", "Slightly fuzzy surface"],
  "similar_seeds": ["Chilli", "Brinjal"],
  "sowing_tip": "Sow 0.5 to 1 cm deep in moist cocopeat-compost mix.",
  "uncertainty_note": "Many small vegetable seeds look similar; verify against your seed packet before planting."
}}

Rules:
1. If the photo does NOT show seeds or a seed packet (e.g., random object, blurry dark frame, person, or full tree), set "is_seed_photo": false, "seed_name": "Unknown", "confidence_level": "Low", and explain clearly in "uncertainty_note".
2. "plant_type" must be one of: "Vegetable", "Herb", "Flower", "Leafy Green", "Fruit", "Other".
3. "confidence_level" must be one of: "High", "Medium", "Low". Never claim 100% certainty.
4. Always list 1 to 3 "similar_seeds" when small or look-alike seeds are shown (e.g., Tomato vs Chilli vs Brinjal).
5. {lang_note}
""".strip()

    response = client.models.generate_content(
        model=MODEL_NAME,
        contents=[
            types.Part.from_bytes(data=image_bytes, mime_type=mime_type),
            prompt,
        ],
        config=types.GenerateContentConfig(temperature=0.2, max_output_tokens=700),
    )
    parsed = _parse_seed_json(response.text or "")
    return {
        "is_seed_photo": bool(parsed.get("is_seed_photo", True)),
        "seed_name": str(parsed.get("seed_name") or "Unknown").strip()[:80],
        "seed_name_ta": str(parsed.get("seed_name_ta") or "").strip()[:100],
        "plant_type": str(parsed.get("plant_type") or "Vegetable").strip()[:40],
        "confidence_level": str(parsed.get("confidence_level") or "Low").strip()[:20],
        "visual_clues": [str(x)[:160] for x in (parsed.get("visual_clues") or [])][:4],
        "similar_seeds": [str(x)[:60] for x in (parsed.get("similar_seeds") or [])][:3],
        "sowing_tip": str(parsed.get("sowing_tip") or "").strip()[:240],
        "uncertainty_note": str(parsed.get("uncertainty_note") or "").strip()[:300],
    }


@router.post("/identify-seed")
async def identify_seed(
    file: UploadFile = File(...),
    language: str = Form(default="en-IN"),
):
    allowed = {"image/jpeg", "image/png", "image/webp"}
    if file.content_type not in allowed:
        raise HTTPException(status_code=400, detail="Upload a JPG, PNG, or WEBP seed image.")
    content = await file.read(5 * 1024 * 1024 + 1)
    if not content:
        raise HTTPException(status_code=400, detail="The image is empty.")
    if len(content) > 5 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Image must be smaller than 5 MB.")

    clean_lang = "ta-IN" if language == "ta-IN" else "en-IN"
    try:
        identified = await asyncio.to_thread(identify_seed_from_image, content, file.content_type, clean_lang)
        return {
            "success": True,
            "language": clean_lang,
            "vision_used": True,
            "fallback": False,
            **identified,
        }
    except Exception as error:
        logger.warning("Seed identification fallback: %s", _redact_secret(str(error)))
        notice = (
            "ஆன்லைன் AI விதை அடையாளம் இப்போது கிடைக்கவில்லை. கீழே உள்ள Seed name பெட்டியில் விதையின் பெயரைத் தேர்ந்தெடுக்கவும்."
            if clean_lang == "ta-IN"
            else "Online AI seed identification is unavailable right now. Please enter the seed name manually below."
        )
        uncertainty = (
            "விதை போட்டோவை ஆன்லைன் AI மூலம் மட்டுமே அடையாளம் காண முடியும்; உறுதிப்படுத்த பாக்கெட் விவரத்தைச் சரிபார்க்கவும்."
            if clean_lang == "ta-IN"
            else "Seed photo identification requires online Gemini Vision AI; check the seed packet to confirm."
        )
        return {
            "success": True,
            "language": clean_lang,
            "vision_used": False,
            "fallback": True,
            "is_seed_photo": None,
            "seed_name": "",
            "seed_name_ta": "",
            "plant_type": "Vegetable",
            "confidence_level": "Unavailable",
            "visual_clues": [],
            "similar_seeds": [],
            "sowing_tip": "",
            "notice": notice,
            "uncertainty_note": uncertainty,
        }


def verify_planting_step_image(image_bytes: bytes, mime_type: str, step_title: str, crop_name: str, language: str) -> dict:
    if not API_KEY:
        raise RuntimeError("Gemini API key is missing.")

    client = genai.Client(api_key=API_KEY)
    lang_note = (
        "Write feedback and tip in simple, encouraging Tamil (keeping short English terms in parentheses if helpful)."
        if language == "ta-IN"
        else "Write feedback and tip in simple, encouraging English."
    )
    prompt = f"""
You are PlantCare AI's Step-by-Step Planting Coach helping a beginner plant {crop_name}.
Current step: {step_title}.
Inspect the user's photo and return ONLY valid JSON:
{{
  "ready_for_next": true,
  "feedback": "Looks good! The pot and soil setup look ready for the next step.",
  "tip": "Keep 2 cm space below the pot rim so water does not overflow."
}}
Rules:
1. Be supportive and practical. If the photo is clearly unrelated (e.g. blank dark wall or unrelated object), set "ready_for_next": false and ask for a clear photo of their pot/soil/seedling.
2. Never invent soil pH, nutrient levels, or exact moisture percentages.
3. {lang_note}
""".strip()

    response = client.models.generate_content(
        model=MODEL_NAME,
        contents=[
            types.Part.from_bytes(data=image_bytes, mime_type=mime_type),
            prompt,
        ],
        config=types.GenerateContentConfig(temperature=0.2, max_output_tokens=400),
    )
    parsed = _parse_seed_json(response.text or "")
    return {
        "ready_for_next": bool(parsed.get("ready_for_next", True)),
        "feedback": str(parsed.get("feedback") or "").strip()[:280],
        "tip": str(parsed.get("tip") or "").strip()[:220],
    }


@router.post("/verify-planting-step")
async def verify_planting_step(
    file: UploadFile = File(...),
    step_title: str = Form(default="Pot & Drainage Prep"),
    crop_name: str = Form(default="Tomato"),
    language: str = Form(default="en-IN"),
):
    allowed = {"image/jpeg", "image/png", "image/webp"}
    if file.content_type not in allowed:
        raise HTTPException(status_code=400, detail="Upload a JPG, PNG, or WEBP photo.")
    content = await file.read(5 * 1024 * 1024 + 1)
    if not content:
        raise HTTPException(status_code=400, detail="The image is empty.")
    if len(content) > 5 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Image must be smaller than 5 MB.")

    clean_lang = "ta-IN" if language == "ta-IN" else "en-IN"
    try:
        res = await asyncio.to_thread(verify_planting_step_image, content, file.content_type, step_title[:80], crop_name[:60], clean_lang)
        return {"success": True, "vision_used": True, "fallback": False, **res}
    except Exception as error:
        logger.warning("Planting step vision fallback: %s", _redact_secret(str(error)))
        feedback = (
            f"போட்டோ பெறப்பட்டது ({step_title}). ஆன்லைன் AI சரிபார்ப்பு இப்போது கிடைக்கவில்லை—நீங்கள் இந்தப் படியைச் செய்திருந்தால் 'Completed ✓' அழுத்தி அடுத்த படிக்குச் செல்லலாம்."
            if clean_lang == "ta-IN"
            else f"Photo saved for {step_title}. Online AI check is temporarily unavailable—if you completed this step, click 'Mark Completed & Next'."
        )
        return {"success": True, "vision_used": False, "fallback": True, "ready_for_next": True, "feedback": feedback, "tip": ""}


