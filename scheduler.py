import time
import schedule
from datetime import datetime
import database as db
from agent import VoiceCallSession

def run_daily_calling_job():
    print(f"\n[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Starting Daily Car-Preference Job...")
    
    eligible_contacts = db.get_eligible_contacts()
    if not eligible_contacts:
        print("No eligible contacts found for today.")
        return

    print(f"Found {len(eligible_contacts)} eligible contacts.")
    
    for contact in eligible_contacts:
        phone = contact["phone_number"]
        print(f"\n--- Initiating Call to {phone} ---")
        session = VoiceCallSession(phone_number=phone, prompt_version="v1.1")
        
        # شبیه‌سازی شروع مکالمه
        greeting = session.start_call()
        print(f"Agent: {greeting}")
        
        # پاسخ تستی شبیه‌سازی شده
        user_turn = "من دنبال یه تویوتا کمری هیبرید زیر ۲۰ هزار دلار هستم."
        print(f"User: {user_turn}")
        reply = session.process_turn(user_turn)
        print(f"Agent: {reply}")
        
        # بستن و ثبت تماس
        intent, gate_passed, reason = session.finalize_call()
        print(f"Call Finished. Gate Passed: {gate_passed} ({reason})")
        print(f"Intent Extracted: {intent.model_dump_json()}")

def start_scheduler():
    db.init_db()
    # جاب روزانه هر روز ساعت ۱۰:۰۰ صبح
    schedule.every().day.at("10:00").do(run_daily_calling_job)
    print("Scheduler running. (Press Ctrl+C to exit)")
    
    # اجرای تستی اولیه در شروع
    run_daily_calling_job()
    
    while True:
        schedule.run_pending()
        time.sleep(1)

if __name__ == "__main__":
    start_scheduler()