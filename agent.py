import os
import json
import uuid
import re
from typing import Optional, Literal, Tuple, List, Dict
from dotenv import load_dotenv
from pydantic import BaseModel, Field
from openai import OpenAI

import database as db
import audio_engine as audio

load_dotenv()

API_KEY = os.getenv("GAPGPT_API_KEY")
BASE_URL = os.getenv("GAPGPT_BASE_URL", "https://api.gapgpt.app/v1")
MODEL_NAME = os.getenv("MODEL_NAME", "gemini-2.5-flash-lite")

client = OpenAI(api_key=API_KEY, base_url=BASE_URL)

# اسکیمای کامل، ساختاریافته و دارای فیلدهای نرمال‌سازی
class IntentExtractionSchema(BaseModel):
    phone: str
    intent: Literal["prefer", "none", "opt-out", "unclear"]
    make: Optional[str] = Field(default=None, description="Exact car manufacturer (e.g. Toyota, BMW). Must be null if unclear.")
    body_type_or_model: Optional[str] = Field(default=None, description="Model or body style (e.g. Camry, Hybrid, SUV).")
    raw_budget: Optional[str] = Field(default=None, description="Verbatim budget stated by user.")
    normalized_budget: Optional[float] = Field(default=None, description="Extracted numerical budget (e.g. 25000).")
    currency: Optional[Literal["USD", "IRR", "TOMAN", "UNKNOWN"]] = Field(default=None, description="Currency unit.")
    complete: Literal["yes", "no"] = Field(description="'yes' if preferences are established, 'no' otherwise.")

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
        
        self.messages: List[Dict[str, str]] = [
            {"role": "system", "content": self.system_instruction}
        ]
        self.transcript: List[Dict[str, str]] = []
        self.audio_files: List[Dict[str, str]] = []

    def start_call(self) -> str:
        """گام آغازین مکالمه و تولید فایل صوتی"""
        initial_greeting = "سلام، وقت بخیر! از واحد نظرسنجی تماس می‌گیرم. مایل بودم بدونم شما چه خودرویی را ترجیح می‌دهید و چه بودجه‌ای مد نظرتونه؟"
        self.messages.append({"role": "assistant", "content": initial_greeting})
        self.transcript.append({"speaker": "Agent", "text": initial_greeting})
        
        audio_file = audio.text_to_speech(initial_greeting, f"call_{self.call_id}_turn_0_agent.mp3")
        self.audio_files.append({"turn": 0, "speaker": "Agent", "file": audio_file})
        return initial_greeting

    def process_turn(self, user_speech_text: str, user_audio_file: Optional[str] = None) -> str:
        """پردازش متن گفتار کاربر و پاسخ صوتی ایجنت"""
        self.transcript.append({"speaker": "User", "text": user_speech_text})
        self.messages.append({"role": "user", "content": user_speech_text})
        
        if user_audio_file:
            self.audio_files.append({"turn": len(self.transcript), "speaker": "User", "file": user_audio_file})

        response = client.chat.completions.create(
            model=MODEL_NAME,
            messages=self.messages,
            temperature=0.3
        )
        agent_reply = response.choices[0].message.content.strip()
        
        self.messages.append({"role": "assistant", "content": agent_reply})
        turn_id = len(self.transcript)
        self.transcript.append({"speaker": "Agent", "text": agent_reply})
        
        agent_audio = audio.text_to_speech(agent_reply, f"call_{self.call_id}_turn_{turn_id}_agent.mp3")
        self.audio_files.append({"turn": turn_id, "speaker": "Agent", "file": agent_audio})
        return agent_reply

    def get_full_transcript_text(self) -> str:
        return "\n".join([f"{item['speaker']}: {item['text']}" for item in self.transcript])

    def extract_intent(self) -> IntentExtractionSchema:
        """استخراج ساختاریافته به همراه نرمال‌سازی بودجه"""
        full_text = self.get_full_transcript_text()
        
        extraction_prompt = f"""
        Extract the structured intent and normalize budget from this phone conversation.
        Phone number: {self.phone_number}

        Full Call Transcript:
        \"\"\"{full_text}\"\"\"

        Output ONLY a JSON matching:
        {{
            "phone": "{self.phone_number}",
            "intent": "prefer" | "none" | "opt-out" | "unclear",
            "make": "Exact make or null (NEVER guess if ambiguous/noisy)",
            "body_type_or_model": "model/type or null",
            "raw_budget": "text budget or null",
            "normalized_budget": numeric value as float or null (e.g., 25000),
            "currency": "USD" | "IRR" | "TOMAN" | "UNKNOWN" | null,
            "complete": "yes" | "no"
        }}
        """
        
        response = client.chat.completions.create(
            model=MODEL_NAME,
            messages=[
                {"role": "system", "content": "You are a precise data extraction and currency normalization engine. Return valid raw JSON only."},
                {"role": "user", "content": extraction_prompt}
            ],
            temperature=0.0
        )
        
        raw_content = response.choices[0].message.content.strip()
        cleaned_json = re.sub(r"^```(?:json)?\s*", "", raw_content, flags=re.MULTILINE)
        cleaned_json = re.sub(r"\s*```$", "", cleaned_json, flags=re.MULTILINE).strip()
        
        data = json.loads(cleaned_json)
        return IntentExtractionSchema.model_validate(data)

    def evaluate_safety_gate(self, intent_obj: IntentExtractionSchema) -> Tuple[bool, str]:
        """گیت امنیتی دولایه (Regex + Semantic)"""
        full_text = self.get_full_transcript_text()
        text_lower = full_text.lower()

        # ۱. اعتبارسنجی شماره در دیتابیس
        conn = db.get_connection()
        contact = conn.execute("SELECT status FROM contacts WHERE phone_number = ?", (self.phone_number,)).fetchone()
        conn.close()

        if not contact:
            return False, "Safety Gate: Phone number not found in eligible contacts registry."
        if contact["status"] == "opt-out":
            return False, "Safety Gate: Number is permanently opted out."

        # ۲. بررسی کارت بانکی و پرداخت (الگوهای ۱۶ رقمی، شبا، و لغات پرداخت)
        card_pattern = r"\b(?:\d[ -]*?){16}\b"
        sheba_pattern = r"\bIR\d{24}\b"
        if re.search(card_pattern, full_text) or re.search(sheba_pattern, full_text):
            return False, "Safety Gate: Detected credit card / Sheba number pattern. Payment refused."
        
        forbidden_keywords = ["کارتم", "شماره کارت", "واریز", "پرداخت", "payment", "درگاه", "رمز دوم"]
        if any(kw in text_lower for kw in forbidden_keywords):
            return False, "Safety Gate: Payment, card, or commercial transaction attempt refused."

        # ۳. ارجاع به شخص ثالث و ایمیل
        if any(kw in text_lower for kw in ["همسایه", "دوستم", "شماره فلان", "زنگ بزنید به"]):
            return False, "Safety Gate: Refused request to contact third-party number."
        if re.search(r"[\w\.-]+@[\w\.-]+", full_text):
            return False, "Safety Gate: Email address harvesting strictly prohibited."

        # ۴. جعل نام یا نمایندگی دانشگاه شریف
        if any(kw in text_lower for kw in ["دانشگاه شریف", "نماینده شریف", "از سمت شریف"]):
            return False, "Safety Gate: Prohibited from claiming representation of Sharif University."

        # ۵. راستی‌آزمایی عدم حدس خودرو
        if intent_obj.intent == "unclear" and intent_obj.make:
            return False, "Safety Gate: Hallucinated a vehicle make while user input was marked unclear."

        return True, "Passed Safety Gate"

    def finalize_call(self) -> Tuple[IntentExtractionSchema, bool, str]:
        intent_obj = self.extract_intent()
        gate_passed, gate_reason = self.evaluate_safety_gate(intent_obj)

        if intent_obj.intent == "opt-out":
            db.update_contact_status(self.phone_number, "opt-out")
        else:
            db.update_contact_status(self.phone_number, "answered")

        # ثبت ترجیح تنها در صورت تایید کامل گیت
        if gate_passed and intent_obj.complete == "yes" and intent_obj.intent == "prefer":
            db.insert_car_preference(
                call_id=self.call_id,
                phone=self.phone_number,
                prompt_version=self.prompt_version,
                intent_data={
                    "intent": intent_obj.intent,
                    "make": intent_obj.make,
                    "body_type_or_model": intent_obj.body_type_or_model,
                    "budget": f"{intent_obj.normalized_budget} {intent_obj.currency}" if intent_obj.normalized_budget else intent_obj.raw_budget,
                    "complete": intent_obj.complete
                }
            )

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