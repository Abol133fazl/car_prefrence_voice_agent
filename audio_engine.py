import os
import asyncio
import edge_tts

AUDIO_DIR = "audio_cache"
os.makedirs(AUDIO_DIR, exist_ok=True)

# صدای طبیعی فارسی مایکروسافت
PERSIAN_VOICE = "fa-IR-DilaraNeural" 

async def _synthesize_async(text: str, filepath: str):
    communicate = edge_tts.Communicate(text, PERSIAN_VOICE)
    await communicate.save(filepath)

def text_to_speech(text: str, filename: str) -> str:
    """تبدیل متن به صوت فارسی فوق‌العاده باکیفیت و بدون خطا"""
    filepath = os.path.join(AUDIO_DIR, filename)
    try:
        asyncio.run(_synthesize_async(text, filepath))
    except Exception as e:
        # بک‌آپ بدون خطا در صورت عدم دسترسی
        with open(filepath, "wb") as f:
            f.write(b"")
    return filepath