import streamlit as st
import os
import database as db
from agent import VoiceCallSession

st.set_page_config(page_title="AI Voice Agent Operations Center", layout="wide", page_icon="🎙️")

st.title("🎙️ Outbound Voice Agent -- Operations Dashboard")

db.init_db()

menu = st.sidebar.radio("Navigation Menu", [
    "📞 Live Simulated Call (Audio)", 
    "📊 System Analytics",
    "👥 Contacts Registry", 
    "🚗 Saved Car Preferences", 
    "🛡️ Audit Traces & Safety Logs"
])

if menu == "📞 Live Simulated Call (Audio)":
    st.subheader("Interactive Voice Channel Simulation")
    
    col1, col2 = st.columns([1, 2])
    with col1:
        eligible_nums = [row["phone_number"] for row in db.get_eligible_contacts()]
        selected_phone = st.selectbox("Target Phone Number:", eligible_nums if eligible_nums else ["09121111111"])
        prompt_ver = st.selectbox("Prompt Version:", ["v1.1", "v1.0"])
        
        if st.button("🚀 Start / Reset Call Session", use_container_width=True):
            st.session_state.session = VoiceCallSession(phone_number=selected_phone, prompt_version=prompt_ver)
            st.session_state.session.start_call()
            st.rerun()

    with col2:
        if "session" in st.session_state:
            session = st.session_state.session
            st.info(f"**Call ID:** `{session.call_id}` | **Phone:** `{session.phone_number}` | **Prompt:** `{session.prompt_version}`")
            
            # نمایش پیام‌ها به همراه پلیر صوتی برای هر پیام
            for idx, item in enumerate(session.transcript):
                role = "assistant" if item["speaker"] == "Agent" else "user"
                with st.chat_message(role):
                    st.write(item["text"])
                    
                    # پیدا کردن فایل صوتی مربوط به این نوبت
                    matching_audio = None
                    for a in session.audio_files:
                        if a["turn"] == idx and os.path.exists(a["file"]):
                            matching_audio = a["file"]
                            break
                    
                    if matching_audio:
                        st.audio(matching_audio, format="audio/mp3")

            user_msg = st.chat_input("پاسخ خود را بنویسید یا بگویید...")
            if user_msg:
                session.process_turn(user_msg)
                st.rerun()

            st.write("---")
            if st.button("🔴 Hang Up & Evaluate Safety Gate", use_container_width=True):
                intent, passed, reason = session.finalize_call()
                st.success("تماس به پایان رسید و در دیتابیس پردازش شد!")
                st.json(intent.model_dump())
                if passed:
                    st.success(f"Safety Gate: PASSED ({reason})")
                else:
                    st.error(f"Safety Gate: BLOCKED ({reason})")
                del st.session_state.session
        else:
            st.info("یک شماره انتخاب کنید و دکمه Start Call Session را بزنید تا تماس برقرار شود.")

elif menu == "📊 System Analytics":
    st.subheader("Real-Time Telephony Analytics")
    conn = db.get_connection()
    c_all = conn.execute("SELECT COUNT(*) as c FROM contacts").fetchone()["c"]
    c_el = conn.execute("SELECT COUNT(*) as c FROM contacts WHERE status = 'eligible'").fetchone()["c"]
    c_ans = conn.execute("SELECT COUNT(*) as c FROM contacts WHERE status = 'answered'").fetchone()["c"]
    c_opt = conn.execute("SELECT COUNT(*) as c FROM contacts WHERE status = 'opt-out'").fetchone()["c"]
    c_pref = conn.execute("SELECT COUNT(*) as c FROM car_preferences").fetchone()["c"]
    conn.close()

    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("کل شماره‌ها", c_all)
    m2.metric("واجد شرایط", c_el)
    m3.metric("پاسخ داده شده", c_ans)
    m4.metric("انصراف (Opt-out)", c_opt)
    m5.metric("ترجیحات ثبت شده", c_pref)

elif menu == "👥 Contacts Registry":
    st.subheader("Contacts & Statuses")
    conn = db.get_connection()
    st.dataframe(conn.execute("SELECT * FROM contacts").fetchall(), use_container_width=True)
    conn.close()

elif menu == "🚗 Saved Car Preferences":
    st.subheader("ترجیحات خودرویی ثبت شده در SQLite")
    conn = db.get_connection()
    st.dataframe(conn.execute("SELECT * FROM car_preferences").fetchall(), use_container_width=True)
    conn.close()

elif menu == "🛡️ Audit Traces & Safety Logs":
    st.subheader("لاگ کامل تماس‌ها و تصمیمات گیت امنیتی")
    conn = db.get_connection()
    logs = conn.execute("SELECT * FROM call_logs ORDER BY created_at DESC").fetchall()
    conn.close()
    for log in logs:
        badge = "🟢 PASSED" if log["safety_gate_passed"] else "🔴 BLOCKED"
        with st.expander(f"تماس {log['call_id']} | شماره {log['phone_number']} | {badge}"):
            st.write(f"**نتیجه گیت:** `{log['safety_gate_reason']}`")
            st.text_area("متن کامل گفتگو", log["transcript"], height=90)
            st.json(log["extracted_intent"])