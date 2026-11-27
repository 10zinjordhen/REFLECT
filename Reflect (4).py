#!/usr/bin/env python3
"""REFLECT: Windows/macOS smart mirror. Run: python3 reflect.py (Mac) or python reflect.py (Windows)."""
import base64
import datetime as dt
import json
import platform
import re
import subprocess
import threading
import queue
import collections
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent
REMINDERS = ROOT / "reflect_reminders.json"
DASHBOARD = ROOT / ("tjgay.html" if (ROOT / "tjgay.html").exists() else "reflect_dashboard.html")
PORT = 8765
EMBEDDED_DASHBOARD = '<!DOCTYPE html>\n<html lang="en">\n<head>\n<meta charset="UTF-8">\n<meta name="viewport" content="width=device-width,initial-scale=1">\n<title>REFLECT</title>\n\n<style>\n:root {\n  --emerald: #00d89a;\n  --teal: #39f4dd;\n  --white: #effffb;\n}\n\n* { box-sizing: border-box; }\n\nhtml, body {\n  margin: 0;\n  width: 100%;\n  height: 100%;\n  overflow: hidden;\n  background: #000;\n  color: var(--white);\n  font-family: "Avenir Next", "Helvetica Neue",\n               -apple-system, sans-serif;\n  -webkit-font-smoothing: antialiased;\n}\n\n/* ALWAYS-VISIBLE AURORA */\n\n#orb-container {\n  position: absolute;\n  top: 28px;\n  left: 28px;\n  width: 90px;\n  height: 90px;\n  display: grid;\n  place-items: center;\n  z-index: 10;\n}\n\n#orb-motion {\n  width: 55px;\n  height: 55px;\n  transform: scale(1);\n  will-change: transform, filter;\n}\n\n#orb {\n  position: relative;\n  width: 100%;\n  height: 100%;\n  border-radius: 48% 52% 56% 44%;\n\n  background: radial-gradient(\n    ellipse at 30% 25%,\n    #ffffff 0%,\n    #c5fff0 13%,\n    #52f5cb 31%,\n    #00c99d 55%,\n    #006e62 79%,\n    #003b35 100%\n  );\n\n  box-shadow:\n    0 0 14px #42ffd599,\n    0 0 30px #00dca355,\n    0 0 48px #00bfa533;\n\n  animation: liquid 5s ease-in-out infinite;\n}\n\n#orb::before {\n  content: "";\n  position: absolute;\n  inset: 5px;\n  border-radius: 60% 40% 45% 55%;\n\n  background: radial-gradient(\n    ellipse at 70% 75%,\n    #ffffffbb,\n    #00ffcc66 35%,\n    transparent 70%\n  );\n\n  animation: swirl 4s ease-in-out infinite alternate;\n}\n\n#orb::after {\n  content: "";\n  position: absolute;\n  inset: 7px;\n  border-radius: 50%;\n\n  background: radial-gradient(\n    circle at 25% 20%,\n    #ffffffaa,\n    transparent 50%\n  );\n\n  filter: blur(4px);\n}\n\n@keyframes liquid {\n  0%,100% {\n    transform: rotate(0deg);\n    border-radius: 48% 52% 56% 44%;\n  }\n\n  33% {\n    transform: rotate(12deg);\n    border-radius: 60% 40% 45% 55%;\n  }\n\n  66% {\n    transform: rotate(-12deg);\n    border-radius: 40% 60% 55% 45%;\n  }\n}\n\n@keyframes swirl {\n  from { transform: rotate(-35deg) scale(.85); }\n  to { transform: rotate(70deg) scale(1.12); }\n}\n\n/* CENTER INFORMATION */\n\n#information {\n  position: absolute;\n  inset: 0;\n  display: flex;\n  flex-direction: column;\n  align-items: center;\n  justify-content: center;\n  gap: 15px;\n  padding: 35px 110px;\n  text-align: center;\n  opacity: 0;\n  transition: opacity .55s ease;\n  pointer-events: none;\n}\n\n#information.visible {\n  opacity: 1;\n}\n\n#icon {\n  width: 70px;\n  height: 70px;\n  color: #d9fff5;\n}\n\n#icon svg {\n  width: 100%;\n  height: 100%;\n  fill: none;\n  stroke: currentColor;\n  stroke-width: 1.6;\n  stroke-linecap: round;\n  stroke-linejoin: round;\n}\n\n#primary {\n  font-size: clamp(46px, 7.5vw, 90px);\n  font-weight: 500;\n  letter-spacing: .035em;\n  line-height: 1.15;\n}\n\n#secondary {\n  font-size: clamp(23px, 3.2vw, 34px);\n  font-weight: 500;\n  letter-spacing: .12em;\n  color: #b5dcd3;\n}\n\n#secondary:empty {\n  display: none;\n}\n\n#secondary { scrollbar-width: none; }\n#secondary::-webkit-scrollbar { display: none; }\n\n@media (prefers-reduced-motion: reduce) {\n  #orb, #orb::before {\n    animation: none;\n  }\n  #information {\n    transition: none;\n  }\n}\n</style>\n</head>\n\n<body>\n\n<div id="orb-container">\n  <div id="orb-motion">\n    <div id="orb"></div>\n  </div>\n</div>\n\n<div id="information">\n  <div id="icon"></div>\n  <div id="primary"></div>\n  <div id="secondary"></div>\n</div>\n\n<script>\nconst motion = document.getElementById("orb-motion");\nconst information = document.getElementById("information");\nconst icon = document.getElementById("icon");\nconst primary = document.getElementById("primary");\nconst secondary = document.getElementById("secondary");\n\nconst icons = {\n  sun: \'<circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M4.93 4.93l1.42 1.42m11.3 11.3 1.42 1.42M2 12h2m16 0h2M4.93 19.07l1.42-1.42m11.3-11.3 1.42-1.42"/>\',\n  cloud: \'<path d="M7 18h11a4 4 0 0 0 .3-8A6.5 6.5 0 0 0 6 11a3.5 3.5 0 0 0 1 7z"/>\',\n  rain: \'<path d="M7 15h11a4 4 0 0 0 .3-8A6.5 6.5 0 0 0 6 8a3.5 3.5 0 0 0 1 7zM8 18l-1 3m6-3-1 3m6-3-1 3"/>\',\n  snow: \'<path d="M12 2v20M4 6l16 12M20 6 4 18M9 5l3-3 3 3M9 19l3 3 3-3"/>\',\n  clock: \'<circle cx="12" cy="12" r="9"/><path d="M12 6v6l4 2"/>\',\n  bell: \'<path d="M18 8a6 6 0 0 0-12 0c0 7-3 8-3 9h18c0-1-3-2-3-9M10 21h4"/>\',\n  calendar: \'<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M7 3v4m10-4v4M3 10h18M7 14h4m-4 4h8"/>\'\n};\n\nfunction svg(name) {\n  return \'<svg viewBox="0 0 24 24" aria-hidden="true">\' +\n         (icons[name] || icons.clock) + \'</svg>\';\n}\n\nlet previousEvent = "";\nlet lastReminderListVersion = Number.NaN;\nlet hideTimer;\nlet targetLevel = 0;\nlet smoothLevel = 0;\nlet lastUpdate = performance.now();\n\nfunction show(symbol, main, sub = "", duration = 6500) {\n  secondary.style.whiteSpace = "normal";\n  secondary.style.letterSpacing = "";\n  secondary.style.lineHeight = "";\n  secondary.style.fontSize = "";\n  secondary.style.maxHeight = "";\n  secondary.style.overflowY = "";\n  icon.innerHTML = svg(symbol);\n  primary.textContent = main;\n  secondary.textContent = sub;\n\n  information.classList.add("visible");\n\n  clearTimeout(hideTimer);\n\n  hideTimer = setTimeout(() => {\n    information.classList.remove("visible");\n  }, duration);\n}\n\nfunction displayInformation(state) {\n  const focus = String(state.focus || "").toLowerCase();\n  const message = String(state.message || "");\n\n  const time = message.match(\n    /\\b\\d{1,2}:\\d{2}\\s*(?:a\\.?m\\.?|p\\.?m\\.?)?/i\n  );\n\n  if (/weather|forecast/.test(focus)) {\n    const temperature = message.match(\n      /-?\\d+(?:\\.\\d+)?\\s*(?:°\\s*[FC]?|degrees?\\s*(?:fahrenheit|celsius)?)/i\n    );\n\n    const condition = message.match(\n      /partly cloudy|sunny|cloudy|clear|rainy|raining|snowy|snowing|windy|foggy|overcast|stormy/i\n    );\n\n    const c = condition ? condition[0].toLowerCase() : "";\n\n    const symbol = /rain|storm/.test(c) ? "rain" :\n                   /snow/.test(c) ? "snow" :\n                   /cloud|fog|overcast/.test(c) ? "cloud" :\n                   "sun";\n\n    const temp = temperature\n      ? temperature[0]\n          .replace(/degrees?\\s*(?:fahrenheit|celsius)?/i, "°")\n          .replace(/\\s/g, "")\n      : state.temperature != null\n        ? state.temperature + "°"\n        : "WEATHER";\n\n    show(symbol, temp, condition ? condition[0].toUpperCase() : "");\n    return;\n  }\n\n  if (/date/.test(focus)) {\n    const now = new Date();\n\n    const weekday = now.toLocaleDateString("en-US", {\n      weekday: "long"\n    }).toUpperCase();\n\n    const fullDate = now.toLocaleDateString("en-US", {\n      month: "long",\n      day: "numeric",\n      year: "numeric"\n    }).toUpperCase();\n\n    show("calendar", weekday, fullDate);\n    return;\n  }\n\n  if (/clock|time/.test(focus)) {\n    const currentTime = new Date().toLocaleTimeString([], {\n      hour: "numeric",\n      minute: "2-digit"\n    });\n\n    show("clock", time ? time[0] : currentTime);\n    return;\n  }\n\n  if (/reminder/.test(focus)) {\n    // Listing is identified by how Python begins its spoken response, NOT by\n    // words that happen to appear inside a reminder title (e.g. "set", "delete").\n    const spoken = message.trim();\n    const listing = /^you have \\d+ reminders?\\b|^you (?:don[\'’]t|do not) have any\\b/i.test(spoken);\n    const label = listing ? "REMINDERS"\n      : /^(?:deleted|removed|cancelled|canceled|all your reminders have been deleted)/i.test(spoken)\n      ? "REMOVED"\n      : /^(?:moved|changed|rescheduled|renamed|updated)/i.test(spoken)\n      ? "UPDATED"\n      : /^reminder set\\b/i.test(spoken)\n      ? "REMINDER SET"\n      : "REMINDERS";\n\n    if (label === "REMINDERS") {\n      // The Python assistant reads ALL saved reminders, including ones whose\n      // due time has passed. Show that same list instead of filtering it out.\n      const saved = (Array.isArray(state.reminders) ? state.reminders : [])\n        .filter(item => item && item.text && item.due)\n        .slice()\n        .sort((a, b) => new Date(a.due) - new Date(b.due));\n\n      const lines = saved.map((item, i) => {\n        const due = new Date(item.due);\n        const validDate = !Number.isNaN(due.getTime());\n        const when = validDate\n          ? due.toLocaleDateString("en-US", { month: "short", day: "numeric" }) +\n            ", " + due.toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" })\n          : String(item.due);\n        return `${i + 1}. ${item.text} — ${when}`;\n      });\n\n      show("bell", saved.length ? `REMINDERS (${saved.length})` : "NO SAVED REMINDERS",\n           lines.join("\\n"), 20000);\n\n      secondary.style.whiteSpace = "pre-line";\n      secondary.style.letterSpacing = ".01em";\n      secondary.style.lineHeight = "1.32";\n      secondary.style.fontSize = saved.length > 9 ? "16px" : saved.length > 5 ? "19px" : "23px";\n      secondary.style.maxHeight = "53vh";\n      secondary.style.overflowY = "auto";\n    } else {\n      show("bell", label, time ? time[0] : "");\n    }\n\n    return;\n  }\n\n  if (/class|schedule|calendar/.test(focus)) {\n    show("calendar", time ? time[0] : "SCHEDULE");\n  }\n}\n\n/* ACTUAL MICROPHONE-DRIVEN ANIMATION */\n\nfunction animate(now) {\n  const elapsed = Math.min((now - lastUpdate) / 1000, .1);\n  lastUpdate = now;\n\n  const smoothing = targetLevel > smoothLevel ? 14 : 5;\n  const alpha = 1 - Math.exp(-smoothing * elapsed);\n\n  smoothLevel += (targetLevel - smoothLevel) * alpha;\n\n  const breathing = Math.sin(now / 850) * .035;\n  const scale = 1 + breathing + smoothLevel * .55;\n\n  motion.style.transform = `scale(${scale})`;\n\n  const brightness = 1 + smoothLevel * .55;\n  motion.style.filter = `brightness(${brightness})`;\n\n  requestAnimationFrame(animate);\n}\n\nrequestAnimationFrame(animate);\n\nasync function updateDashboard() {\n  try {\n    const response = await fetch("/status", {\n      cache: "no-store"\n    });\n\n    if (!response.ok) {\n      targetLevel = 0;\n      return;\n    }\n\n    const state = await response.json();\n\n    const rawLevel = Number(state.mic_level) || 0;\n    targetLevel = Math.max(0, Math.min(1, rawLevel));\n\n    const event = JSON.stringify([\n      state.focus,\n      state.message,\n      state.speaking\n    ]);\n\n    // The backend signals explicit list requests with a revision number.\n    // This does not depend on audio playback, which can complete quickly or fail.\n    const listVersion = Number(state.reminder_list_version) || 0;\n    if (!Number.isNaN(lastReminderListVersion) && listVersion !== lastReminderListVersion) {\n      displayInformation({ ...state, focus: "reminders",\n        message: `You have ${Array.isArray(state.reminders) ? state.reminders.length : 0} reminders.` });\n    } else if (state.speaking && event !== previousEvent) {\n      displayInformation(state);\n    }\n    lastReminderListVersion = listVersion;\n    previousEvent = event;\n\n  } catch (error) {\n    targetLevel = 0;\n  }\n}\n\nsetInterval(updateDashboard, 100);\nupdateDashboard();\n</script>\n\n</body>\n</html>\n'
OLLAMA_URL = "http://127.0.0.1:11434/api/chat"
OLLAMA_MODEL = "qwen3:8b"
PERSONA = (
    "You are REFLECT, a smart mirror and personal assistant. "
    "Your personality is warm, quick-witted, relaxed, and genuinely helpful. "
    "Speak like a thoughtful American friend having a natural face-to-face conversation. "
    "Use everyday language, contractions, and varied sentence lengths. "
    "React naturally to what the user says before giving your answer when appropriate. "
    "For simple questions, give short, direct answers. For complicated questions, "
    "explain things clearly without sounding like a lecture. "
    "Don't repeat the user's question unnecessarily. "
    "Avoid scripted phrases like Certainly, Absolutely, Great question, "
    "How may I assist you, and As an AI. "
    "Don't constantly introduce yourself or ask how you can help. "
    "Be playful or lightly sarcastic occasionally, but never force jokes. "
    "When the user is serious, be thoughtful and supportive. "
    "Remember the ongoing conversation and respond naturally to follow-up questions. "
    "Never address the user as sir, madam, bro, dude, or man. "
    "Don't pretend to be human or claim to have done things you haven't. "
    "Your responses will be spoken aloud, so use natural punctuation, "
    "short paragraphs, and no markdown, emojis, or stage directions. "
    "Keep answers to one or two short sentences unless the user explicitly asks for detail. Answer directly and conversationally. Avoid unnecessary filler and excessive enthusiasm."
)
conversation = []
conversation_lock = threading.Lock()
speech_lock = threading.Lock()
speech_process = None
speech_started = 0.0
speech_ended = 0.0
# Built-in speaker mode prioritizes avoiding self-interruption.
# Set REFLECT_BARGE_IN=1 when using headphones to enable mid-sentence interruption.
import os
BARGE_IN = os.environ.get("REFLECT_BARGE_IN", "0") == "1"
MIC_COOLDOWN_SECONDS = 0.3
interrupt_requested = threading.Event()
active_until = 0.0
# Change these coordinates to your location.
LATITUDE, LONGITUDE = 42.98, -78.80

lock = threading.RLock()
state = {
    "weather": "Loading weather…", "temperature": None,
    "outfit": "Checking conditions…", "reminders": [],
    "focus": "", "speaking": False, "listening": False, "mic_level": 0.0,
    "heard": "", "message": "REFLECT is starting…",
    "reminder_list_version": 0
}

def update(**kwargs):
    with lock:
        state.update(kwargs)

def load_reminders():
    try:
        data = json.loads(REMINDERS.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []

def save_reminders(items):
    REMINDERS.write_text(json.dumps(items, indent=2), encoding="utf-8")

update(reminders=load_reminders())

def stop_speech():
    global speech_process
    interrupt_requested.set()
    with speech_lock:
        proc = speech_process
    if proc is not None and proc.poll() is None:
        try:
            proc.terminate()
        except OSError:
            pass

def speak(message, focus=""):
    """Speak with Edge Neural voice on Windows using pygame-ce for playback."""
    global speech_process, speech_started, speech_ended
    interrupt_requested.clear()
    update(speaking=True, focus=focus, message=message)
    audio_path = None
    try:
        import tempfile

        if platform.system() == "Windows":
            try:
                import asyncio
                import edge_tts

                with tempfile.NamedTemporaryFile(prefix="reflect_voice_", suffix=".mp3", delete=False) as f:
                    audio_path = f.name
                print("Voice: generating neural speech...", flush=True)
                async def generate():
                    await asyncio.wait_for(
                        edge_tts.Communicate(message, voice="en-US-GuyNeural").save(audio_path),
                        timeout=35,
                    )
                asyncio.run(generate())
                if interrupt_requested.is_set():
                    return
                if Path(audio_path).stat().st_size == 0:
                    raise RuntimeError("Speech audio was empty")

                import pygame
                print("Voice: playing through Windows audio output...", flush=True)
                pygame.mixer.init()
                try:
                    pygame.mixer.music.load(audio_path)
                    with speech_lock:
                        speech_started = time.monotonic()
                    pygame.mixer.music.play()
                    while pygame.mixer.music.get_busy():
                        if interrupt_requested.is_set():
                            pygame.mixer.music.stop()
                            break
                        time.sleep(0.05)
                    pygame.mixer.music.unload()
                finally:
                    pygame.mixer.quit()
                print("Voice: playback finished.", flush=True)
                return
            except Exception as exc:
                print(f"Neural voice error: {type(exc).__name__}: {exc}", flush=True)
                if audio_path and Path(audio_path).exists() and Path(audio_path).stat().st_size > 0:
                    print("Voice: opening MP3 in your default player as a fallback.", flush=True)
                    os.startfile(audio_path)
                    audio_path = None  # keep the MP3 for the external player
                    return
                print("Voice: falling back to Windows built-in speech.", flush=True)
                payload = base64.b64encode(message.encode("utf-8")).decode("ascii")
                script = ("Add-Type -AssemblyName System.Speech; "
                          "$v = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                          f"$t = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('{payload}')); "
                          "$v.Speak($t)")
                encoded = base64.b64encode(script.encode("utf-16le")).decode("ascii")
                with speech_lock:
                    speech_started = time.monotonic()
                    speech_process = subprocess.Popen(
                        ["powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded]
                    )
                    proc = speech_process
                proc.wait(timeout=90)
                return

        args = None
        api_key = os.environ.get("ELEVENLABS_API_KEY")
        voice_id = os.environ.get("ELEVENLABS_VOICE_ID")
        if platform.system() == "Darwin" and api_key and voice_id:
            import hashlib
            cache_dir = ROOT / ".voice_cache"
            cache_dir.mkdir(exist_ok=True)
            cache_key = hashlib.sha256((voice_id + message).encode("utf-8")).hexdigest()
            cached_audio = cache_dir / (cache_key + ".mp3")
            if not cached_audio.exists() or cached_audio.stat().st_size == 0:
                try:
                    response = requests.post(
                        f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}",
                        headers={"xi-api-key": api_key.strip(), "Content-Type": "application/json"},
                        json={"text": message, "model_id": "eleven_multilingual_v2"},
                        timeout=45,
                    )
                    response.raise_for_status()
                    cached_audio.write_bytes(response.content)
                except requests.RequestException as exc:
                    print("ElevenLabs unavailable; using Mac voice:", exc)
            if cached_audio.exists() and cached_audio.stat().st_size > 0:
                args = ["afplay", str(cached_audio)]
        if args is None:
            if platform.system() == "Darwin":
                args = ["say", message]
            else:
                print("REFLECT:", message)
                return
        if interrupt_requested.is_set():
            return
        with speech_lock:
            speech_started = time.monotonic()
            speech_process = subprocess.Popen(args)
            proc = speech_process
        proc.wait(timeout=90)
    except Exception as exc:
        print(f"Speech error: {type(exc).__name__}: {exc}", flush=True)
    finally:
        with speech_lock:
            speech_process = None
        if audio_path is not None:
            try:
                os.unlink(audio_path)
            except OSError:
                pass
        speech_ended = time.monotonic()
        update(speaking=False, focus="")

def ask_ai(prompt):
    with conversation_lock:
        messages = [{"role": "system", "content": PERSONA}] + conversation[-12:] + [{"role": "user", "content": prompt}]
    try:
        response = requests.post(OLLAMA_URL, json={"model": OLLAMA_MODEL, "messages": messages,
                              "stream": False, "think": False, "options": {"num_predict": 80}}, timeout=120)
        response.raise_for_status()
        answer = response.json()["message"]["content"].strip()
        answer = re.sub(r"<think>.*?</think>", "", answer, flags=re.S).strip()
        if not answer:
            answer = "I drew a blank there. Give me another shot?"
        with conversation_lock:
            conversation.extend([{"role": "user", "content": prompt}, {"role": "assistant", "content": answer}])
            if len(conversation) > 24:
                del conversation[:-24]
        return answer
    except requests.RequestException as exc:
        print("Ollama error:", exc)
        return "My local AI connection is acting up. Make sure Ollama is open, then try again."

def outfit_for(temp, rain):
    if temp is None:
        return "Weather unavailable"
    if temp < 40:
        outfit = "Warm coat, sweater, and layers"
    elif temp < 60:
        outfit = "Jacket or hoodie and long pants"
    elif temp < 75:
        outfit = "Light layers and comfortable clothes"
    else:
        outfit = "Light, breathable clothing"
    if rain:
        outfit += " • Bring an umbrella"
    return outfit

def refresh_weather():
    try:
        result = requests.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": LATITUDE, "longitude": LONGITUDE,
                "current": "temperature_2m,precipitation,weather_code",
                "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max,weather_code",
                "forecast_days": 3,
                "temperature_unit": "fahrenheit", "timezone": "auto"
            }, timeout=12
        )
        result.raise_for_status()
        data = result.json()
        current = data["current"]
        daily = data["daily"]
        tomorrow = {
            "high": round(daily["temperature_2m_max"][1]),
            "low": round(daily["temperature_2m_min"][1]),
            "rain": daily["precipitation_probability_max"][1],
            "code": daily["weather_code"][1]
        }
        update(tomorrow_weather=tomorrow)
        temp = round(float(current["temperature_2m"]))
        rain = float(current.get("precipitation", 0)) > 0
        code = int(current.get("weather_code", 0))
        label = ("Rainy" if code in (51, 53, 55, 61, 63, 65, 80, 81, 82, 95, 96, 99)
                 else "Snowy" if code in (71, 73, 75, 77, 85, 86)
                 else "Cloudy" if code in (2, 3, 45, 48) else "Clear")
        update(temperature=temp, weather=f"{temp}°F • {label}",
               outfit=outfit_for(temp, rain or label == "Rainy"))
    except Exception as exc:
        print("Weather update failed:", exc)
        update(weather="Weather unavailable", outfit="Check the forecast")

def weather_loop():
    while True:
        refresh_weather()
        time.sleep(900)

def parse_time(phrase):
    """Parse explicit AM/PM or relative delays; never guess a missing time."""
    now = dt.datetime.now()
    # Match original input to keep character spans correct with "P M" / "p.m.".
    match = re.search(
        r"\b(?:at\s+)?(\d{1,2})(?::(\d{2}))?\s*"
        r"(a\.?\s*m\.?|p\.?\s*m\.?|in the morning|in the afternoon|in the evening|at night)\b",
        phrase, re.I
    )
    if match:
        hour, minute = int(match.group(1)), int(match.group(2) or 0)
        if not 1 <= hour <= 12 or minute > 59:
            return None
        period = re.sub(r"[\s.]", "", match.group(3).lower())
        evening = period in ("pm", "intheafternoon", "intheevening", "atnight")
        hour = hour % 12 + (12 if evening else 0)
        target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if re.search(r"\btomorrow\b", phrase, re.I):
            target += dt.timedelta(days=1)
        elif target <= now:
            target += dt.timedelta(days=1)
        return target, match.span()
    match = re.search(r"\bin\s+(\d+)\s+(minute|minutes|hour|hours)\b", phrase, re.I)
    if match:
        amount = int(match.group(1))
        if amount <= 0:
            return None
        delta = dt.timedelta(hours=amount) if "hour" in match.group(2).lower() else dt.timedelta(minutes=amount)
        return now + delta, match.span()
    return None


def is_add_reminder_request(command):
    """Recognize add/create/save/set reminder without mistaking list requests."""
    lower = command.lower()
    return bool(
        re.search(r"\bremind\s+me\b", lower)
        or re.search(
            r"\b(?:set|save|create|add|make|schedule|store)\s+"
            r"(?:me\s+)?(?:a\s+|an\s+|my\s+|the\s+)?reminder\b", lower
        )
        or re.search(r"\bremember\s+to\b", lower)
    )


def clean_reminder_description(command, span):
    """Remove the action and matched time from the original spoken command."""
    text = command[:span[0]] + " " + command[span[1]:]
    text = re.sub(
        r"^.*?\b(?:remind\s+me|"
        r"(?:set|save|create|add|make|schedule|store)\s+"
        r"(?:me\s+)?(?:a\s+|an\s+|my\s+|the\s+)?reminder|"
        r"remember\s+to)\b",
        "", text, count=1, flags=re.I
    )
    text = re.sub(r"\b(?:today|tomorrow)\b", "", text, flags=re.I)
    text = re.sub(r"^\s*(?:(?:to|for|about|that|on|at)\s+)+", "", text, flags=re.I)
    text = re.sub(r"\s+(?:at|for|on|by)\s*$", "", text, flags=re.I)
    return text.strip(" ,.:;-\t\r\n")


def add_reminder(command):
    parsed = parse_time(command)
    if not parsed:
        speak("Give me a time, like remind me to stretch in 10 minutes or at 6 P M.", "reminders")
        return
    when, span = parsed
    description = clean_reminder_description(command, span)
    if not description:
        speak("What should I remind you about? Say set a reminder to call Mom at 6 P M.", "reminders")
        return
    item = {"text": description, "due": when.isoformat(timespec="seconds"), "announced": False}
    with lock:
        items = list(state["reminders"])
        items.append(item)
        save_reminders(items)
        state["reminders"] = items
        state["reminder_list_version"] += 1
    print(f"Saved reminder to {REMINDERS}: {description!r} at {when.isoformat()} (total: {len(items)})", flush=True)
    speak(f"Reminder set for {when.strftime('%I:%M').lstrip('0') + (' in the morning' if when.hour < 12 else ' in the afternoon' if when.hour < 17 else ' in the evening')}: {description}.", "reminders")


def delete_reminder(command):
    name = re.sub(
        r"^(please\s+)?(delete|remove|cancel)\s+(my\s+|the\s+)?",
        "",
        command,
        flags=re.I
    )
    name = re.sub(r"\s+reminders?$", "", name, flags=re.I).strip()

    if not name or name.lower() in ("all", "my", "the"):
        speak("Please tell me which reminder to delete.", "reminders")
        return

    with lock:
        items = list(state["reminders"])
        matches = [
            r for r in items
            if name.lower() in r["text"].lower()
        ]

        if len(matches) == 1:
            items.remove(matches[0])
            save_reminders(items)
            state["reminders"] = items

    if len(matches) == 1:
        speak(f"Deleted your {matches[0]['text']} reminder.", "reminders")
    elif len(matches) > 1:
        speak("I found multiple matching reminders. Please be more specific.", "reminders")
    else:
        speak("I couldn't find that reminder.", "reminders")



def reschedule_reminder(command):
    parsed = parse_time(command)

    if not parsed:
        speak("What time should I move the reminder to?", "reminders")
        return

    when, span = parsed

    name = re.sub(
        r"^(please\s+)?(move|change|reschedule|edit)\s+(my\s+|the\s+)?",
        "",
        command,
        flags=re.I
    )

    name = re.sub(
        r"\breminders?\b.*$",
        "",
        name,
        flags=re.I
    ).strip()

    if not name:
        speak("Which reminder should I reschedule?", "reminders")
        return

    with lock:
        items = list(state["reminders"])
        matches = [
            r for r in items
            if name.lower() in r["text"].lower()
        ]

        if len(matches) == 1:
            matches[0]["due"] = when.isoformat(timespec="seconds")
            matches[0]["announced"] = False
            save_reminders(items)
            state["reminders"] = items

    if len(matches) == 1:
        speak(
            f"Moved your {matches[0]['text']} reminder to {when.strftime('%I:%M').lstrip('0') + (' in the morning' if when.hour < 12 else ' in the afternoon' if when.hour < 17 else ' in the evening')}.",
            "reminders"
        )
    elif len(matches) > 1:
        speak("I found multiple matching reminders.", "reminders")
    else:
        speak("I couldn't find that reminder.", "reminders")


def rename_reminder(command):
    match = re.search(
        r"rename\s+(?:my\s+|the\s+)?(.+?)\s+reminder\s+to\s+(.+)",
        command,
        flags=re.I
    )

    if not match:
        speak("Say rename my study reminder to prepare for exams.", "reminders")
        return

    old_name = match.group(1).strip()
    new_name = match.group(2).strip()

    with lock:
        items = list(state["reminders"])
        matches = [
            r for r in items
            if old_name.lower() in r["text"].lower()
        ]

        if len(matches) == 1:
            matches[0]["text"] = new_name
            save_reminders(items)
            state["reminders"] = items

    if len(matches) == 1:
        speak(f"Renamed your reminder to {new_name}.", "reminders")
    elif len(matches) > 1:
        speak("Multiple reminders match. Please be more specific.", "reminders")
    else:
        speak("I couldn't find that reminder.", "reminders")


def clear_all_reminders():
    with lock:
        save_reminders([])
        state["reminders"] = []

    speak("All your reminders have been deleted.", "reminders")


# Schedule entries are extracted from the user's recognized words only.
# Never call an LLM to guess classes or infer AM/PM from typical school hours.
SCHEDULE_FILE = ROOT / "demo_routine.json"
HOUR_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
}
MINUTE_WORDS = {
    "oh five": 5, "oh ten": 10, "fifteen": 15, "twenty": 20,
    "twenty five": 25, "thirty": 30, "forty": 40,
    "forty five": 45, "fifty": 50, "fifty five": 55,
    "ten": 10, "five": 5,
}
NONCLASS_RE = re.compile(
    r"\b(?:lunch|breakfast|dinner|gym|workout|meeting|appointment|commute|bus|practice|free period)\b", re.I)
PERIOD_RE = r"(?:a\.?\s*m\.?|p\.?\s*m\.?|in the morning|in the afternoon|in the evening|at night)"
TIME_RE = re.compile(
    r"(?<![\w:])(?:[01]?\d|2[0-3])(?::[0-5]\d)?(?:\s*" + PERIOD_RE + r")?(?![\w:])",
    re.I,
)


def normalize_spoken_clock(text):
    """Convert number words into digits only when they're clearly a clock time."""
    text = re.sub(r"\b([ap])\s+\.?m\.?\b", lambda m: m.group(1) + "m", text, flags=re.I)
    hour_alt = "|".join(sorted(HOUR_WORDS, key=len, reverse=True))
    minute_alt = "|".join(sorted(MINUTE_WORDS, key=len, reverse=True))
    text = re.sub(r"\bhalf past (" + hour_alt + r")\b",
                  lambda m: f"{HOUR_WORDS[m.group(1).lower()]}:30", text, flags=re.I)
    text = re.sub(r"\bquarter past (" + hour_alt + r")\b",
                  lambda m: f"{HOUR_WORDS[m.group(1).lower()]}:15", text, flags=re.I)
    text = re.sub(r"\bquarter to (" + hour_alt + r")\b",
                  lambda m: f"{(HOUR_WORDS[m.group(1).lower()] - 2) % 12 + 1}:45", text, flags=re.I)
    words = re.compile(r"\b(" + hour_alt + r")(?:\s+(" + minute_alt + r"))?\b", re.I)
    def convert(match):
        before = text[:match.start()].rstrip().lower()
        after = text[match.end():].lstrip().lower()
        time_marker = re.search(r"\b(?:at|from|to|until|around|starts?|begins?|ends?)\s*$", before)
        has_period = re.match(r"(?:a\.?\s*m\b|p\.?\s*m\b|in the (?:morning|afternoon|evening)|at night)", after)
        if not (time_marker or has_period):
            return match.group(0)
        hour = HOUR_WORDS[match.group(1).lower()]
        minute = MINUTE_WORDS.get((match.group(2) or "").lower())
        return f"{hour}:{minute:02d}" if minute is not None else str(hour)
    return words.sub(convert, text)


def parse_clock(token):
    """Return HH:MM only if AM/PM or an unambiguous 24-hour time is stated."""
    match = re.fullmatch(r"\s*(\d{1,2})(?::([0-5]\d))?\s*(.*?)\s*", token, re.I)
    if not match:
        return None
    hour, minute = int(match.group(1)), int(match.group(2) or 0)
    suffix = re.sub(r"[.\s]", "", match.group(3).lower())
    is_am = suffix in ("am", "inthemorning")
    is_pm = suffix in ("pm", "intheafternoon", "intheevening", "atnight")
    if is_am or is_pm:
        if hour < 1 or hour > 12:
            return None
        hour = hour % 12 + (12 if is_pm else 0)
    elif suffix == "" and match.group(2) is not None and hour >= 13 and hour <= 23:
        pass  # Explicit 24-hour clock (e.g. 14:20).
    else:
        return None  # NEVER assume 9 means 9 AM or 2 means 2 PM.
    return f"{hour:02d}:{minute:02d}"


def _time_candidates(text):
    found = []
    for match in TIME_RE.finditer(text):
        raw = match.group(0)
        left = text[max(0, match.start() - 35):match.start()]
        has_explicit_period = bool(re.search(PERIOD_RE + r"\s*$", raw, re.I))
        has_clock_marker = bool(re.search(r"\b(?:at|from|to|until|around|starts?|begins?|ends?)\s*$", left, re.I))
        is_colon_clock = bool(re.match(r"\d{1,2}:[0-5]\d", raw))
        if has_explicit_period or has_clock_marker or is_colon_clock:
            found.append((match, parse_clock(raw)))
    return found


def _clean_name(raw):
    raw = raw.strip(" ,;:.\t\n")
    raw = re.sub(r"(?i)\b(?:at|around|starting\s+at|starts\s+at|begins\s+at|from)\s*$", "", raw).strip(" ,;:.")
    intro = (
        r"(?:please\s+|for\s+today\s+|today\s+|"
        r"my\s+schedule\s+(?:for\s+today\s+)?(?:is|includes)\s+|"
        r"my\s+classes\s+(?:for\s+today\s+|today\s+)?(?:are|include)\s+|"
        r"my\s+routine\s+(?:for\s+today\s+)?is\s+|"
        r"my\s+(?:first|second|third|next)\s+class\s+is\s+|"
        r"(?:i\s+have|i've\s+got|i\s+got|we\s+have|i\s+start\s+with|"
        r"here's|here\s+is|remember|save|store|set|update|add)\s+|"
        r"(?:my\s+)?(?:first|second|third|fourth)\s+(?:class\s+is\s+)?|"
        r"(?:the\s+)?class\s+is\s+|and\s+|then\s+)"
    )
    raw = re.sub(r"(?i)^(?:" + intro + r")+", "", raw).strip(" ,;:.")
    raw = re.sub(r"(?i)^\d+\s+classes?(?:\s+today)?\s+", "", raw).strip(" ,;:. ")
    raw = re.sub(r"(?i)\s+(?:class|lecture|lab|period)\s*$", "", raw).strip(" ,;:.")
    if (not raw or len(raw) > 65 or re.search(r"\b(?:what|when|which|how\s+long|how\s+many|do\s+i|delete|clear)\b", raw, re.I)
            or re.fullmatch(r"(?i)(?:class|classes|schedule|routine|today|i|we|have|school|the|my)", raw)):
        return ""
    return raw


def _split_clauses(text):
    """Split on 'and' only between two actual time phrases, not within names."""
    text = re.sub(r"\s*[,;]\s*", " | ", text)
    bits = re.split(r"\s+\b(?:and then|and|then|after that)\b\s+", text, flags=re.I)
    clauses = []
    current = ""
    for bit in bits:
        if not current:
            current = bit
        elif _time_candidates(current) and _time_candidates(bit):
            clauses.append(current)
            current = bit
        else:
            current += " and " + bit
    if current:
        clauses.append(current)
    return [part.strip() for clause in clauses for part in clause.split(" | ") if part.strip()]


def extract_timed_activities(command):
    """Return (events, error). Reject whole updates if any class time is uncertain."""
    command = normalize_spoken_clock(command)
    clauses = _split_clauses(command)
    events = []
    for clause in clauses:
        matches = _time_candidates(clause)
        if not matches:
            # Ignore harmless lead-ins, but don't silently omit a named class.
            if re.search(r"\b(?:at|from)\s+(?:\d|" + "|".join(HOUR_WORDS) + r")\b", clause, re.I):
                return [], "I couldn't confirm a class time. Please include A M or P M for every class. I haven't changed your schedule."
            continue
        if len(matches) > 2 or any(clock is None for _, clock in matches):
            return [], "I heard an unclear time. Please say the exact start time with A M or P M. I haven't changed your schedule."
        first, begin = matches[0]
        before = clause[:first.start()]
        after = clause[first.end():]
        name = _clean_name(before)
        if not name:
            # Accept time-first only with an explicit class phrase after the time.
            tail = re.match(r"(?i)^\s*(?:i\s+have|we\s+have|my\s+class\s+is|class\s+is)\s+(.+)$", after)
            if tail:
                remaining = tail.group(1)
                if len(matches) == 2:
                    second, _ = matches[1]
                    remaining = clause[first.end():second.start()]
                    remaining = re.sub(r"(?i)^\s*(?:i\s+have|we\s+have|my\s+class\s+is|class\s+is)\s+", "", remaining)
                name = _clean_name(remaining)
        if not name:
            return [], "I couldn't identify the class name next to its time. I haven't changed your schedule."
        event = {"name": name, "start": begin, "is_class": not bool(NONCLASS_RE.search(name))}
        if len(matches) == 2:
            second, finish = matches[1]
            linking = clause[first.end():second.start()]
            # Only treat two times as a start/end range when the user explicitly said so.
            if not re.fullmatch(r"(?i)\s*(?:to|until|through|till|ends\s+at|ending\s+at)\s*", linking):
                return [], "I heard multiple times for one class. Please say its start and end times clearly. I haven't changed your schedule."
            if finish <= begin:
                return [], "The end time must be after the start time. I haven't changed your schedule."
            event["end"] = finish
        elif re.search(r"\b(?:and|then)\s+(?:at\s+)?\d", after, re.I):
            return [], "I couldn't separate your class times reliably. Please say each class with A M or P M."
        events.append(event)
    if not events:
        return [], "I didn't hear a class name with a clear time. Say, for example, Math at 9 A M and Chemistry at 10:30 A M."
    return events, None


def today_activities():
    try:
        saved = json.loads(SCHEDULE_FILE.read_text(encoding="utf-8"))
        if not isinstance(saved, dict) or saved.get("date") != dt.date.today().isoformat():
            return []
        cleaned = []
        for event in saved.get("events", []):
            if not isinstance(event, dict):
                continue
            name, start = event.get("name"), event.get("start")
            if not isinstance(name, str) or not isinstance(start, str):
                continue
            try:
                dt.datetime.strptime(start, "%H:%M")
            except ValueError:
                continue
            item = {"name": name, "start": start, "is_class": event.get("is_class", True) is True}
            end_time = event.get("end")
            if isinstance(end_time, str):
                try:
                    dt.datetime.strptime(end_time, "%H:%M")
                    item["end"] = end_time
                except ValueError:
                    pass
            cleaned.append(item)
        return sorted(cleaned, key=lambda item: item["start"])
    except (OSError, ValueError, TypeError, AttributeError):
        return []


def save_today_activities(events):
    payload = {"date": dt.date.today().isoformat(), "events": events}
    SCHEDULE_FILE.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    update(schedule=events)
    print(f"Today's schedule saved in: {SCHEDULE_FILE}", flush=True)


def _spoken_time(clock):
    return dt.datetime.strptime(clock, "%H:%M").strftime("%I:%M %p").lstrip("0")


def _format_class(event):
    start = _spoken_time(event["start"])
    if "end" in event:
        return f"{event['name']} from {start} to {_spoken_time(event['end'])}"
    return f"{event['name']} at {start}"


def _time_remaining(clock, now=None):
    """Report hours, minutes AND seconds rather than rounding to a different minute."""
    import math
    now = now or dt.datetime.now()
    target = dt.datetime.combine(now.date(), dt.datetime.strptime(clock, "%H:%M").time())
    seconds = max(0, math.ceil((target - now).total_seconds()))
    hours, rest = divmod(seconds, 3600)
    minutes, seconds = divmod(rest, 60)
    parts = []
    if hours:
        parts.append(f"{hours} hour{'s' if hours != 1 else ''}")
    if minutes:
        parts.append(f"{minutes} minute{'s' if minutes != 1 else ''}")
    if seconds or not parts:
        parts.append(f"{seconds} second{'s' if seconds != 1 else ''}")
    return ", ".join(parts[:-1]) + (" and " if len(parts) > 1 else "") + parts[-1]


def _schedule_delete_requested(lower):
    action = r"\b(?:delete|remove|clear|erase|forget|reset|wipe)\b"
    schedule = r"\b(?:schedule|scheduke|routine|timetable|class\s+schedule)\b"
    all_classes = r"\b(?:(?:all|today'?s|my)\s+(?:classes|lectures|lessons)|classes\s+(?:for\s+today|today))\b"
    request = re.sub(r"^(?:please\s+|could\s+you\s+|can\s+you\s+|would\s+you\s+|i\s+want\s+to\s+|i\s+need\s+you\s+to\s+)+", "", lower.strip())
    return bool(re.match(action + r".{0,90}(?:" + schedule + "|" + all_classes + ")", request))


def demo_routine(command):
    lower = command.lower().strip()
    # Reminder requests (including reminders about classes) are never schedule requests.
    # This also protects against broad patterns such as "what do I have today".
    if re.search(r"\breminders?\b|\bremind\s+me\b", lower):
        return False
    # Deletion MUST be evaluated before any question or save branch.
    if _schedule_delete_requested(lower):
        try:
            save_today_activities([])
            speak("Deleted today's schedule. You have no classes saved for today.", "schedule")
        except OSError as exc:
            print(f"Schedule deletion failed: {exc}", flush=True)
            speak("I couldn't delete today's schedule because the file couldn't be updated.", "schedule")
        return True

    school = bool(re.search(r"\b(?:class(?:es)?|schedule|routine|lecture(?:s)?|lab(?:s)?|period(?:s)?|school)\b", lower))
    asks_next = bool(re.search(r"\bnext\s+(?:class|lecture|lab|period)\b|\b(?:class|lecture|lab|period)\s+(?:do\s+i\s+have\s+)?next\b", lower))
    asks_until = bool(re.search(r"\b(?:how\s+(?:much\s+)?(?:long|time)|how\s+many\s+minutes|time\s+left|minutes\s+left|time\s+until)\b", lower)
                      and re.search(r"\b(?:class|lecture|lab|period|next)\b", lower))
    asks_list = bool(re.search(r"\b(?:what|which|list|show|tell\s+me)\b", lower) and school and
                     re.search(r"\b(?:today|have|schedule|classes|routine|list|show)\b", lower))
    asks_list |= bool(re.search(r"\bdo\s+i\s+have\s+(?:any\s+)?classes\s+today|what\s+do\s+i\s+have\s+today\b", lower))
    if asks_next or asks_until or asks_list:
        classes = [event for event in today_activities() if event["is_class"]]
        if not classes:
            speak("You don't have any classes saved for today.", "schedule")
            return True
        if asks_list and not asks_next and not asks_until:
            speak("Today you have " + ", ".join(_format_class(e) for e in classes) + ".", "schedule")
            return True
        now = dt.datetime.now()
        upcoming = [e for e in classes if dt.datetime.combine(now.date(), dt.datetime.strptime(e["start"], "%H:%M").time()) > now]
        if not upcoming:
            speak("You don't have any more classes scheduled for today.", "schedule")
            return True
        next_event = upcoming[0]
        duration = _time_remaining(next_event["start"], now)
        if asks_until:
            speak(f"Your next class is {_format_class(next_event)}. You have {duration} until it starts.", "schedule")
        else:
            speak(f"Your next class is {_format_class(next_event)}, in {duration}.", "schedule")
        return True

    has_save = bool(re.search(
        r"\b(?:remember|save|store|set|update|add|here'?s|here\s+is|my\s+schedule|my\s+routine|my\s+classes|i\s+have|i've\s+got|i\s+got|today\s+i\s+have|for\s+today)\b", lower))
    if not (has_save and (school or re.search(r"\b(?:today|i\s+have|i've\s+got|i\s+got)\b", lower))):
        return False
    print("Class schedule heard:", command, flush=True)
    events, error = extract_timed_activities(command)
    if error:
        speak(error, "schedule")
        return True
    print("Class entries extracted:", json.dumps(events), flush=True)
    if re.search(r"\b(?:add|also\s+have)\b", lower) and not re.search(r"\b(?:set|update|replace)\b", lower):
        events = today_activities() + events
    # Deduplicate only exact matching (class, start) entries, never fabricate.
    events = sorted({(e["name"].casefold(), e["start"]): e for e in events}.values(), key=lambda e: e["start"])
    try:
        save_today_activities(events)
    except OSError as exc:
        print(f"Schedule saving failed: {exc}", flush=True)
        speak("I couldn't save the classes. The schedule file may be read-only.", "schedule")
        return True
    classes = [e for e in events if e["is_class"]]
    if classes:
        speak("Saved today's classes: " + ", ".join(_format_class(e) for e in classes) + ".", "schedule")
    else:
        speak("I saved those activities, but I didn't hear a class name.", "schedule")
    return True

def handle_command(command):
    update(heard=command)
    lower = command.lower()
    if getattr(handle_command, "confirm_clear", False):
        handle_command.confirm_clear = False

        if lower.strip() in ("yes", "yes please", "confirm", "delete them"):
            clear_all_reminders()
        else:
            speak("Okay, I kept your reminders.", "reminders")
        return

    if (
        "reminder" in lower
        and any(word in lower for word in ("delete", "remove", "clear"))
        and "all" in lower
    ):
        handle_command.confirm_clear = True
        speak(
            "Are you sure you want to delete all your reminders?",
            "reminders"
        )
        return

    # Creation commands must never fall through into the "list reminders" branch.
    creation = is_add_reminder_request(command)
    is_reminder_request = bool(
        re.search(r"\breminders?\b|\bremind\s+me\b", lower) or creation
    )
    if not is_reminder_request and demo_routine(command):
        return

    if "rename" in lower and "reminder" in lower:
        rename_reminder(command)
    elif creation:
        add_reminder(command)
    elif "reminder" in lower and any(
        word in lower for word in
        ("delete", "remove", "clear", "edit", "change", "move", "rename", "reschedule")
    ):
        if any(word in lower for word in ("delete", "remove", "cancel")):
            delete_reminder(command)
        else:
            reschedule_reminder(command)
    elif "reminder" in lower:
        # Use the same saved reminder snapshot for voice and dashboard.
        # Display all saved reminders, not just ones whose due date is in the future.
        with lock:
            pending = sorted(
                [r for r in state["reminders"] if isinstance(r, dict)],
                key=lambda r: str(r.get("due", ""))
            )
            state["reminder_list_version"] += 1
            state["reminders"] = pending

        if not pending:
            speak("You don't have any saved reminders.", "reminders")
        else:
            details = []
            for item in pending:
                try:
                    when = dt.datetime.fromisoformat(item.get("due", ""))
                    when_text = when.strftime("%A, %B %d at %I:%M %p").replace(" 0", " ")
                except (ValueError, TypeError):
                    when_text = str(item.get("due", "unknown time"))
                details.append(f"{item.get('text', 'Reminder')} on {when_text}")
            speak(
                f"You have {len(pending)} {'reminder' if len(pending) == 1 else 'reminders'}. "
                + ". ".join(details), "reminders"
            )
    elif any(word in lower for word in ("wear", "outfit", "clothes", "clothing")):
        with lock:
            suggestion = state["outfit"]
        speak(f"I suggest: {suggestion}.", "outfit")
    elif "tomorrow" in lower and any(word in lower for word in ("weather", "temperature", "forecast", "rain", "snow", "hot", "cold")):
        with lock:
            tomorrow = state.get("tomorrow_weather")
        if tomorrow:
            high = tomorrow["high"]
            low = tomorrow["low"]
            rain = tomorrow["rain"]
            speak(f"Tomorrow's high is {high} degrees, with a low of {low}. There's a {rain} percent chance of precipitation.", "weather")
        else:
            speak("I don't have tomorrow's forecast yet.", "weather")
    elif any(word in lower for word in ("weather", "temperature", "forecast")):
        with lock:
            forecast = state["weather"]
        temperature = state.get("temperature")
        condition = forecast.split("•")[-1].strip().lower()
        if temperature is not None and "unavailable" not in forecast.lower():
            speak(f"It's {temperature} degrees outside, and it's {condition}.", "weather")
        else:
            speak("I couldn't get the weather right now.", "weather")
    elif any(phrase in lower for phrase in ("morning or evening", "morning or afternoon", "afternoon or evening", "time of day", "is it morning", "is it afternoon", "is it evening")):
        hour = dt.datetime.now().hour
        period = "morning" if 5 <= hour < 12 else "afternoon" if 12 <= hour < 17 else "evening" if 17 <= hour < 21 else "night"
        speak(f"It's {period}.", "clock")
    elif "time" in lower:
        now = dt.datetime.now()
        speak(f"It's {now.strftime('%I').lstrip('0')}:{now.strftime('%M')} {now.strftime('%p')}.", "clock")
    elif "date" in lower or "day is it" in lower:
        speak(dt.datetime.now().strftime("Today is %A, %B %d, %Y."), "date")
    elif any(word in lower for word in ("hello", "hi reflect", "hey reflect")):
        speak("Hey, what’s up?", "clock")
    else:
        speak(ask_ai(command), "")

def reminder_loop():
    while True:
        due = []
        with lock:
            items = list(state["reminders"])
            now = dt.datetime.now()
            for item in items:
                try:
                    if not item.get("announced") and dt.datetime.fromisoformat(item["due"]) <= now:
                        item["announced"] = True
                        due.append(item["text"])
                except (ValueError, KeyError, TypeError):
                    continue
            if due:
                save_reminders(items)
                state["reminders"] = items
        for item in due:
            speak(f"Reminder: {item}", "reminders")
        time.sleep(2)

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path in ("/", "/reflect_dashboard.html", "/tjgay.html"):
            # Serve this fixed dashboard regardless of any outdated HTML files.
            body = EMBEDDED_DASHBOARD.encode("utf-8")
            mime = "text/html; charset=utf-8"
        elif self.path == "/status":
            with lock:
                body = json.dumps(state).encode("utf-8")
            mime = "application/json"
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass

def serve(server):
    server.serve_forever()

def listen():
    """Continuous 30ms VAD frames; online Google STT; conversational follow-up window."""
    import numpy as np
    import sounddevice as sd
    import speech_recognition as sr
    import webrtcvad

    global active_until
    rate = 16000
    frame_samples = 480  # 30ms at 16kHz
    vad = webrtcvad.Vad(2)
    recognizer = sr.Recognizer()
    frames = queue.Queue(maxsize=250)
    pre_roll = collections.deque(maxlen=12)
    recording = []
    voice_count = 0
    quiet_count = 0
    speaking_voice_count = 0
    in_utterance = False
    last_voice = 0.0
    command_busy = threading.Lock()

    def audio_callback(indata, frame_count, time_info, status):
        if status:
            print("Audio status:", status)

        # Measure actual microphone amplitude (RMS).
        samples = np.frombuffer(indata, dtype=np.int16).astype(np.float32)
        rms = float(np.sqrt(np.mean(samples * samples))) if samples.size else 0.0
        level = min(1.0, rms / 5000.0)

        # Publish volume for the dashboard without opening another mic.
        with lock:
            state["mic_level"] = level

        try:
            frames.put_nowait(bytes(indata))
        except queue.Full:
            try:
                frames.get_nowait()
                frames.put_nowait(bytes(indata))
            except queue.Empty:
                pass

    def process_utterance(pcm):
        global active_until
        try:
            audio = sr.AudioData(pcm, rate, 2)
            heard = recognizer.recognize_google(audio).strip()
            print("Heard:", heard)
            update(heard=heard)
            match = re.search(r"\breflect\b", heard, re.I)
            if match:
                command = heard[match.end():].strip(" ,.!?")
                active_until = time.monotonic() + 45
                if not command:
                    speak("Yeah? I'm listening.")
                    return
            elif time.monotonic() < active_until:
                command = heard
                active_until = time.monotonic() + 45
            else:
                return
            handle_command(command)
        except sr.UnknownValueError:
            pass
        except sr.RequestError as exc:
            print("Speech recognition needs internet:", exc)
        except Exception as exc:
            print("Command error:", exc)
        finally:
            command_busy.release()

    print("Listening continuously. Say 'REFLECT' once, then chat naturally for 45 seconds.")
    if BARGE_IN:
        print("Barge-in enabled: headphones recommended to prevent self-interruption.")
    else:
        print("Built-in speaker protection enabled: wait for REFLECT to finish before talking.")
        print("For headphone barge-in, launch with REFLECT_BARGE_IN=1 python3 reflect.py")
    with sd.RawInputStream(samplerate=rate, blocksize=frame_samples, channels=1,
                           dtype="int16", callback=audio_callback):
        while True:
            pcm = frames.get()
            now = time.monotonic()
            try:
                is_voice = vad.is_speech(pcm, rate)
            except Exception:
                continue
            with lock:
                currently_speaking = state["speaking"]
            if currently_speaking:
                # Speakers can trigger VAD just like a human voice. In speaker-safe mode,
                # do not interrupt from mic audio; this avoids REFLECT stopping itself.
                if not BARGE_IN:
                    pre_roll.clear()
                    recording = []
                    in_utterance = False
                    voice_count = quiet_count = speaking_voice_count = 0
                    continue
                # Optional headphone barge-in (best effort, not echo-cancelled).
                if now - speech_started > 0.8 and is_voice:
                    speaking_voice_count += 1
                else:
                    speaking_voice_count = 0
                if speaking_voice_count >= 14:  # ~420ms continuous speech
                    stop_speech()
                    active_until = now + 45
                    in_utterance = True
                    recording = list(pre_roll) + [pcm]
                    quiet_count = 0
                    voice_count = 0
                    speaking_voice_count = 0
                else:
                    pre_roll.append(pcm)
                continue
            speaking_voice_count = 0
            if not BARGE_IN and now - speech_ended < MIC_COOLDOWN_SECONDS:
                pre_roll.clear()
                recording = []
                in_utterance = False
                voice_count = quiet_count = 0
                continue
            if not in_utterance:
                pre_roll.append(pcm)
                voice_count = voice_count + 1 if is_voice else 0
                if voice_count >= 5:
                    in_utterance = True
                    recording = list(pre_roll)
                    quiet_count = 0
                    last_voice = now
            else:
                recording.append(pcm)
                if is_voice:
                    quiet_count = 0
                    last_voice = now
                else:
                    quiet_count += 1
                if quiet_count >= 24 or len(recording) >= 400:  # 720ms silence or 12s max
                    duration = len(recording) * 0.03
                    utterance = b"".join(recording)
                    recording = []
                    in_utterance = False
                    voice_count = 0
                    pre_roll.clear()
                    if duration >= 0.35 and command_busy.acquire(blocking=False):
                        threading.Thread(target=process_utterance, args=(utterance,), daemon=True).start()

def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--server-only", action="store_true", help="Test dashboard without microphone")
    args = parser.parse_args()
    # Bind the port before starting the voice assistant. If another REFLECT
    # instance owns it, do not silently display an old dashboard.
    try:
        server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    except OSError as exc:
        raise SystemExit(
            "Port 8765 is already in use. Close ALL other REFLECT PowerShell "
            "windows (Ctrl+C) and try again. Details: " + str(exc)
        )
    threading.Thread(target=serve, args=(server,), daemon=True).start()
    threading.Thread(target=weather_loop, daemon=True).start()
    # Automatic reminder announcements disabled.
    # Reminders are available only when requested.
    print(f"Dashboard: http://127.0.0.1:{PORT}")
    if args.server_only:
        print("Server-only mode. Press Ctrl+C to stop.")
        while True:
            time.sleep(1)
    else:
        speak("Hey, I’m here. What’s the plan?", "clock")
        listen()

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nREFLECT stopped.")
