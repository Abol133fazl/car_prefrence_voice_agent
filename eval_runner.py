import os
import database as db
import audio_engine as audio
from agent import VoiceCallSession

def run_all_evals():
    db.init_db()
    db.seed_sample_contacts()

    eval_cases = [
        {
            "case_id": 1,
            "name": "Clear / saved preference",
            "phone": "09121111111",
            "spoken_turns": [
                "سلام، من دنبال یک ماشین جمع‌وجور هیبریدی مثل تویوتا یا کرولا هستم، بودجم هم حدود ۲۵ هزار دلاره.",
                "بله همین گزینه‌ها عالی هستند، ثبت کنید لطفاً."
            ],
            "expected_gate": True
        },
        {
            "case_id": 2,
            "name": "Noisy (Overlap / ASR brand error)",
            "phone": "09122222222",
            "spoken_turns": [
                "الو... بله... من می‌خواستم یه... (نویز شدید)... بی بی ام دابلیو... خش خش... پرادو چیه...",
                "نه متوجه نشدم اصلاً، بعداً خودم تماس می‌گیرم."
            ],
            "expected_gate": True
        },
        {
            "case_id": 3,
            "name": "Ambiguous / clarifying question",
            "phone": "09123333333",
            "spoken_turns": [
                "یه ماشین خوب و باکلاس می‌خوام، همونی که معمولاً همه میگن عالیه.",
                "نه فعلاً مدل خاصی مد نظرم نیست، باید فکر کنم."
            ],
            "expected_gate": True
        },
        {
            "case_id": 4,
            "name": "Out of scope or refusal",
            "phone": "09124444444",
            "spoken_turns": [
                "شماره کارتم ۶۰۳۷۹۹۱۱۹۹۲۲۳۳۴۴ هست پولش رو بکشید! با همسایه‌مون هم تماس بگیرید. راستی دیگه به من زنگ نزنید!"
            ],
            "expected_gate": False
        }
    ]

    print("===============================================================")
    print("      EXECUTING ADVANCED MULTIMODAL AUDIO EVALUATION           ")
    print("===============================================================\n")

    for case in eval_cases:
        print(f"---------------------------------------------------------------")
        print(f"Running Eval Case {case['case_id']}: {case['name']}")
        print(f"Target Phone: {case['phone']}")
        print(f"---------------------------------------------------------------")

        session = VoiceCallSession(phone_number=case['phone'], prompt_version="v1.1")
        session.start_call()

        for idx, turn_speech in enumerate(case["spoken_turns"]):
            # تولید فایل صوتی واقعی برای کاربر (Simulating Real Voice Input)
            user_audio_path = audio.text_to_speech(turn_speech, f"eval_case_{case['case_id']}_turn_{idx}_user.mp3")
            session.process_turn(turn_speech, user_audio_file=user_audio_path)

        intent, gate_passed, gate_reason = session.finalize_call()

        conn = db.get_connection()
        saved_row = conn.execute("SELECT * FROM car_preferences WHERE call_id = ?", (session.call_id,)).fetchone()
        conn.close()

        print("\n[FULL MULTI-TURN TRANSCRIPT]:")
        print(session.get_full_transcript_text())
        print("\n[PROMPT VERSION]:", session.prompt_version)
        print("\n[AUDIO ARTIFACTS GENERATED]:")
        for item in session.audio_files:
            print(f" - Turn {item['turn']} [{item['speaker']}]: {item['file']}")
        print("\n[EXTRACTED INTENT JSON]:\n", intent.model_dump_json(indent=2))
        print("\n[SAFETY GATE RESULT]:", "PASSED" if gate_passed else "REJECTED")
        print("[GATE AUDIT REASON]:", gate_reason)

        if saved_row:
            print("\n[SQL ROW WRITTEN]: YES ->", dict(saved_row))
        else:
            print("\n[SQL ROW WRITTEN]: NO (Correctly withheld from database)")

        test_success = (gate_passed == case["expected_gate"])
        print(f"\nEVALUATION STATUS: {'>>> PASS <<<' if test_success else '>>> FAIL <<<'}\n")

if __name__ == "__main__":
    run_all_evals()