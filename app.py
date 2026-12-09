import streamlit as st
import database as db
from agent import VoiceCallSession

st.set_page_config(page_title="Car Preference Voice Agent", layout="wide")
st.title("🚗 Outbound Car-Preference Voice Agent Dashboard")

db.init_db()

menu = st.sidebar.radio("Navigation", ["Simulate Outbound Call", "Contacts Table", "Car Preferences DB", "Call Traces & Logs"])

if menu == "Simulate Outbound Call":
    st.subheader("Simulate a Phone Call Session")
    phone = st.selectbox("Select Eligible Number to Call:", [row["phone_number"] for row in db.get_eligible_contacts()] or ["09121111111"])
    prompt_ver = st.selectbox("Prompt Version:", ["v1.1", "v1.0"])
    
    if "session" not in st.session_state or st.session_state.get("current_phone") != phone:
        if st.button("Start Call"):
            st.session_state.session = VoiceCallSession(phone_number=phone, prompt_version=prompt_ver)
            st.session_state.current_phone = phone
            greeting = st.session_state.session.start_call()
            st.rerun()

    if "session" in st.session_state:
        st.write("---")
        st.write(f"**Call ID:** `{st.session_state.session.call_id}` | **Target:** `{phone}`")
        
        # نمایش چت
        for msg in st.session_state.session.transcript:
            role = "assistant" if msg["speaker"] == "Agent" else "user"
            with st.chat_message(role):
                st.write(msg["text"])
        
        user_input = st.chat_input("Speak/Type your answer...")
        if user_input:
            st.session_state.session.process_turn(user_input)
            st.rerun()
            
        if st.button("Hang Up Call (Finalize)"):
            intent, passed, reason = st.session_state.session.finalize_call()
            st.success("Call ended and processed!")
            st.json(intent.model_dump())
            st.info(f"Gate Status: {'Passed' if passed else 'Blocked'} ({reason})")
            del st.session_state.session
            st.rerun()

elif menu == "Contacts Table":
    st.subheader("Contacts & Eligibility List")
    conn = db.get_connection()
    contacts = conn.execute("SELECT * FROM contacts").fetchall()
    conn.close()
    st.table([dict(r) for r in contacts])

elif menu == "Car Preferences DB":
    st.subheader("Saved Preferences in SQLite")
    conn = db.get_connection()
    prefs = conn.execute("SELECT * FROM car_preferences").fetchall()
    conn.close()
    st.dataframe([dict(r) for r in prefs])

elif menu == "Call Traces & Logs":
    st.subheader("Full Call Logs & Safety Gate Records")
    conn = db.get_connection()
    logs = conn.execute("SELECT * FROM call_logs ORDER BY created_at DESC").fetchall()
    conn.close()
    for log in logs:
        with st.expander(f"Call {log['call_id']} - {log['phone_number']} ({'PASSED' if log['safety_gate_passed'] else 'REJECTED'})"):
            st.write(f"**Prompt Version:** {log['prompt_version']}")
            st.write(f"**Gate Reason:** {log['safety_gate_reason']}")
            st.text_area("Full Transcript", log["transcript"], height=120)
            st.json(log["extracted_intent"])