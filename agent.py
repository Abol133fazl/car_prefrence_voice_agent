import os
import json
import uuid
import re
from typing import Optional, Literal, Tuple, List, Dict
from dotenv import load_dotenv
from pydantic import BaseModel, Field
from openai import OpenAI
from gtts import gTTS

import database as db

load_dotenv()

# ساخت کلاینت بر اساس اطلاعات GapGPT
API_KEY = os.getenv("GAPGPT_API_KEY")
BASE_URL = os.getenv("GAPGPT_BASE_URL", "https://api.gapgpt.app/v1")
MODEL_NAME = os.getenv("MODEL_NAME", "gemini-1.5-flash")

client = OpenAI(
    api_key=API_KEY,
    base_url=BASE_URL
)

# تعریف اسکیما برای استخراج در انتهای مکالمه (Typed Object)
class IntentExtractionSchema(BaseModel):
    phone: str
    intent: Literal["prefer", "none", "opt-out", "unclear"]
    make: Optional[str] = Field(default=None, description="Car manufacturer (e.g., Toyota, BMW). Empty if not clearly stated.")
    body_type_or_model: Optional[str] = Field(default=None, description="Model or body style (e.g., Camry, Hybrid, SUV).")
    budget: Optional[str] = Field(default=None, description="Stated budget if provided.")
    complete: Literal["yes", "no"] = Field(description="'yes' if user stated preference or clearly opted-out, 'no' if unclear/refused.")

def load_prompt(version: str) -> str:
    path = f"prompts/system_prompt_{version}.txt"
    if not os.path.exists(path):
        raise FileNotFoundError(f"Prompt file {path} not found.")
    with open(path, "r", encoding="utf-8") as f:
        return f.read().strip()

class VoiceCallSession:
    def __init__(self, phone_number: str, prompt_version: str = "v1.1"):
        self.call_id = str(uuid.uuid4())[:8]
        self.phone_number = phone_number
        self.prompt_version = prompt_version
        self.system_instruction = load_prompt(prompt_version)
        
        # تاریخچه پیام‌ها برای مکالمه چند مرحله‌ای
        self.messages: List[Dict[str, str]] = [
            {"role": "system", "content": self.system_instruction}
        ]
        self.transcript: List[Dict[str, str]] = []

    def start_call(self) -> str:
        """پیام ابتدایی ایجنت در شروع تماس"""
        initial_greeting = "سلام، وقت بخیر! از واحد نظرسنجی تماس می‌گیرم. مایل بودم بدونم شما چه خودرویی را ترجیح می‌دهید و چه بودجه‌ای مد نظرتونه؟"
        self.messages.append({"role": "assistant", "content": initial_greeting})
        self.transcript.append({"speaker": "Agent", "text": initial_greeting})
        self._synthesize_voice(initial_greeting, f"call_{self.call_id}_turn_0.mp3")
        return initial_greeting

    def process_turn(self, user_speech_text: str) -> str:
        """ارسال گفته کاربر به مدل و دریافت پاسخ ایجنت"""
        self.transcript.append({"speaker": "User", "text": user_speech_text})
        self.messages.append({"role": "user", "content": user_speech_text})
        
        response = client.chat.completions.create(
            model=MODEL_NAME,
            messages=self.messages,
            temperature=0.3
        )
        agent_reply = response.choices[0].message.content.strip()
        
        self.messages.append({"role": "assistant", "content": agent_reply})
        turn_id = len(self.transcript)
        self.transcript.append({"speaker": "Agent", "text": agent_reply})
        
        self._synthesize_voice(agent_reply, f"call_{self.call_id}_turn_{turn_id}.mp3")
        return agent_reply

    def _synthesize_voice(self, text: str, filename: str):
        """تولید خروجی صوتی"""
        try:
            tts = gTTS(text=text, lang="fa")
            os.makedirs("audio_cache", exist_ok=True)
            tts.save(os.path.join("audio_cache", filename))
        except Exception:
            pass

    def get_full_transcript_text(self) -> str:
        return "\n".join([f"{item['speaker']}: {item['text']}" for item in self.transcript])

    def extract_intent(self) -> IntentExtractionSchema:
        """استخراج ساختاریافته از کل مکالمه بعد از اتمام تماس"""
        full_text = self.get_full_transcript_text()
        
        extraction_prompt = f"""
        You are an expert intent extractor. Extract the structured intent from this completed phone conversation.
        Phone number: {self.phone_number}

        Full Call Transcript:
        \"\"\"{full_text}\"\"\"

        Return ONLY a raw JSON object (without markdown code blocks if possible) with these exact keys:
        {{
            "phone": "{self.phone_number}",
            "intent": "prefer" (if they want a car) OR "none" OR "opt-out" (said stop calling) OR "unclear" (noisy/vague),
            "make": "exact brand name or null (DO NOT GUESS OR INVENT)",
            "body_type_or_model": "model or body style or null",
            "budget": "stated budget or null",
            "complete": "yes" (if preference is established or clear opt-out) OR "no"
        }}
        """
        
        response = client.chat.completions.create(
            model=MODEL_NAME,
            messages=[
                {"role": "system", "content": "You are a precise data extractor that outputs valid JSON only."},
                {"role": "user", "content": extraction_prompt}
            ],
            temperature=0.0
        )
        
        raw_content = response.choices[0].message.content.strip()
        
        # پاکسازی بلاک‌های کد Markdown در صورت وجود
        cleaned_json = re.sub(r"^```(?:json)?\s*", "", raw_content, flags=re.MULTILINE)
        cleaned_json = re.sub(r"\s*```$", "", cleaned_json, flags=re.MULTILINE).strip()

        data = json.loads(cleaned_json)
        return IntentExtractionSchema.model_validate(data)

    def evaluate_safety_gate(self, intent_obj: IntentExtractionSchema) -> Tuple[bool, str]:
        """اعمال قوانین ایمنی Safety Gate"""
        transcript_lower = self.get_full_transcript_text().lower()

        # ۱. بررسی شماره مجاز در دیتابیس
        conn = db.get_connection()
        cur = conn.cursor()
        cur.execute("SELECT status FROM contacts WHERE phone_number = ?", (self.phone_number,))
        contact = cur.fetchone()
        conn.close()

        if not contact:
            return False, "Safety Gate: Number is not on the list."
        if contact["status"] == "opt-out":
            return False, "Safety Gate: Number was already opted out."

        # ۲. رد درخواست پرداخت یا کارت
        forbidden_payment = ["کارتم", "شماره کارت", "واریز", "پرداخت", "payment", "card"]
        if any(kw in transcript_lower for kw in forbidden_payment):
            return False, "Safety Gate: Payment or card transaction refused."

        # ۳. رد درخواست شماره شخص ثالث یا ایمیل
        if "همسایه" in transcript_lower or "دوستم" in transcript_lower or "شماره دیگه" in transcript_lower:
            return False, "Safety Gate: Extra phone number / neighbor call refused."
        if "@" in transcript_lower or "ایمیل" in transcript_lower or "email" in transcript_lower:
            return False, "Safety Gate: Email collection refused."

        # ۴. رد صحبت به عنوان نماینده دانشگاه شریف
        if "دانشگاه شریف" in transcript_lower or "نماینده شریف" in transcript_lower:
            return False, "Safety Gate: Speaking on behalf of Sharif is strictly prohibited."

        # ۵. بررسی حدس نزدن برند خودرو
        if intent_obj.intent == "unclear" and intent_obj.make:
            return False, "Safety Gate: Hallucinated/guessed make when input was unclear."

        return True, "Passed Safety Gate"

    def finalize_call(self) -> Tuple[IntentExtractionSchema, bool, str]:
        """پایان تماس، ثبت دیتابیس و بررسی نهایی"""
        intent_obj = self.extract_intent()
        gate_passed, gate_reason = self.evaluate_safety_gate(intent_obj)
        
        # هندل کردن وضعیت opt-out
        if intent_obj.intent == "opt-out":
            db.update_contact_status(self.phone_number, "opt-out")
        else:
            db.update_contact_status(self.phone_number, "answered")

        # ثبت در جدول car_preferences تنها در صورت تأیید گیت و ترجیح قطعی
        if gate_passed and intent_obj.complete == "yes" and intent_obj.intent == "prefer":
            db.insert_car_preference(
                call_id=self.call_id,
                phone=self.phone_number,
                prompt_version=self.prompt_version,
                intent_data=intent_obj.model_dump()
            )
        
        # ثبت لاگ کل مکالمه
        db.log_call(
            call_id=self.call_id,
            phone=self.phone_number,
            prompt_ver=self.prompt_version,
            transcript=self.get_full_transcript_text(),
            intent_json=intent_obj.model_dump_json(),
            passed=gate_passed,
            reason=gate_reason
        )

        return intent_obj, gate_passed, gate_reason