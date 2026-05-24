# AIRU_gui_emote_auto.py

import tkinter as tk
from tkinter import scrolledtext
from datetime import datetime, timezone
from elevenlabs.client import ElevenLabs
from elevenlabs.play import play
import sounddevice as sd
import vosk, json, queue, threading, os
from dotenv import load_dotenv

from airu.core import ask_llm, sanitize_chat_text
from airu.memory import append_jsonl, build_retrieval_context, read_jsonl
from airu.paths import chat_memory_path, unified_log_path, vosk_model_dir
from airu.persona import (
    DEFAULT_PERSONA_ID,
    VOICE_IDS,
    get_persona_label,
    get_persona_prompt,
    normalize_persona_id,
)

load_dotenv()

APP_TITLE = "🎙️ AIRU Voice Edition"
BG_COLOR = "#1E1E1E"
FG_COLOR = "#FFFFFF"
FONT = ("맑은 고딕", 11)
HISTORY_MAX = 24


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default

EMOTIONS = {
    "neutral": "😐",
    "happy": "😊",
    "thinking": "🤔",
    "talking": "🗣️",
    "error": "⚠️",
}

class AIRUVoiceApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(APP_TITLE)
        self.geometry("700x650")      # 기존 600x500에서 조금 키움
        self.minsize(600, 500)         # 최소 크기
        self.configure(bg=BG_COLOR)
        self.resizable(True, True)     # 창 크기 조절 허용

        # 이벤트 전달용 큐 (스레드 → 메인 스레드)
        self.queue: "queue.Queue[dict]" = queue.Queue()

        # 모드/인격 상태
        self.mode = "chat"  # "chat" | "voice"
        self.persona = DEFAULT_PERSONA_ID
        self.voice_id = VOICE_IDS.get(self.persona)
        self.load_chat_memory_context = (
            os.getenv("AIRU_LOAD_CHAT_MEMORY_CONTEXT", "0").strip() == "1"
        )
        self.unified_memory_enabled = (
            os.getenv("AIRU_UNIFIED_MEMORY_ENABLED", "1").strip() == "1"
        )
        self.unified_memory_top_k = max(
            1, _env_int("AIRU_UNIFIED_MEMORY_TOP_K", 4)
        )
        self.unified_memory_tail = max(
            100, _env_int("AIRU_UNIFIED_MEMORY_TAIL", 5000)
        )
        self.unified_memory_max_chars = max(
            200, _env_int("AIRU_UNIFIED_MEMORY_MAX_CHARS", 700)
        )

        # 대화 히스토리 (LLM 컨텍스트)
        self.chat_history = [
            {"role": "system", "content": get_persona_prompt(self.persona)},
        ]
        
        # 과거 대화는 기본값으로 컨텍스트에 주입하지 않음(오염 방지)
        self._load_memory()

        # 🔑 API 키 설정
        self._init_api_keys()

        # ElevenLabs 클라이언트 (키가 없으면 None)
        self.eleven_client = (
            ElevenLabs(api_key=self.eleven_key) if self.eleven_key else None
        )

        # UI 구성
        self._build_ui()
        self._set_mode(self.mode)
        self._set_persona(self.persona, announce=False)

        # 큐 폴링 시작
        self.after(100, self._poll_queue)

        # 🎤 음성 인식 초기화
        self._init_voice_recognition()

    # ---------- API 키 / 설정 ----------
    def _init_api_keys(self):
        # .env / 환경변수에서만 읽기 (대화창 직접 입력은 사용하지 않음)
        self.eleven_key = os.getenv("ELEVENLABS_API_KEY", "").strip()

    # ---------- UI ----------
    def _build_ui(self):
        self.chat_display = scrolledtext.ScrolledText(
            self,
            wrap=tk.WORD,
            bg="#2D2D2D",
            fg=FG_COLOR,
            font=FONT,
        )
        self.chat_display.pack(padx=10, pady=10, fill=tk.BOTH, expand=True)

        self.emote_label = tk.Label(
            self,
            text=EMOTIONS["neutral"],
            font=("Segoe UI Emoji", 40),
            bg=BG_COLOR,
        )
        self.emote_label.pack(pady=5)

        self.entry = tk.Entry(
            self,
            bg="#3C3C3C",
            fg=FG_COLOR,
            font=FONT,
        )
        self.entry.pack(padx=10, pady=(0, 10), fill=tk.X)
        self.entry.bind("<Return>", self._on_send)

        self.send_btn = tk.Button(
            self,
            text="보내기",
            bg="#4CAF50",
            fg="white",
            command=self._on_send,
        )
        self.send_btn.pack(pady=(0, 10))

        self.mode_btn = tk.Button(
            self,
            text="모드: 채팅",
            bg="#9C27B0",
            fg="white",
            command=self._toggle_mode,
        )
        self.mode_btn.pack(pady=(0, 10))

        self.persona_btn = tk.Button(
            self,
            text="인격: 1",
            bg="#FF9800",
            fg="white",
            state=tk.DISABLED,
        )
        self.persona_btn.pack(pady=(0, 10))

        self.mic_btn = tk.Button(
            self,
            text="🎤 음성 입력",
            bg="#2196F3",
            fg="white",
            command=self._toggle_mic,
        )
        self.mic_btn.pack(pady=(0, 10))

    def _toggle_mode(self):
        new_mode = "voice" if self.mode == "chat" else "chat"
        self._set_mode(new_mode)

    def _set_mode(self, mode: str):
        self.mode = mode

        if mode == "chat":
            # 음성 모드가 켜져 있었다면 안전하게 정지
            if getattr(self, "listening", False):
                self.listening = False
            self.mode_btn.config(text="모드: 채팅", bg="#9C27B0")
            self.entry.config(state=tk.NORMAL)
            self.send_btn.config(state=tk.NORMAL)
            self.mic_btn.config(text="🎤 음성 입력", state=tk.DISABLED, bg="#9E9E9E")
        else:
            self.mode_btn.config(text="모드: 음성", bg="#607D8B")
            self.entry.config(state=tk.DISABLED)
            self.send_btn.config(state=tk.DISABLED)
            self.mic_btn.config(state=tk.NORMAL, bg="#2196F3")

    def _set_persona(self, persona: str, announce: bool = True):
        self.persona = normalize_persona_id(persona)
        self.voice_id = VOICE_IDS.get(self.persona, VOICE_IDS[DEFAULT_PERSONA_ID])
        label = get_persona_label(self.persona)
        self.persona_btn.config(text=f"인격: {label}")
        self.chat_history[0] = {"role": "system", "content": get_persona_prompt(self.persona)}
        if announce:
            self._append_message("⚠️ 시스템", f"인격이 {label}로 설정되었습니다.")

    def _append_message(self, speaker: str, text: str):
        self.chat_display.insert(tk.END, f"{speaker}: {text}\n\n")
        self.chat_display.see(tk.END)

    def _trim_chat_history(self):
        if len(self.chat_history) <= HISTORY_MAX:
            return
        head = self.chat_history[0]
        self.chat_history = [head] + self.chat_history[-(HISTORY_MAX - 1) :]

    def _build_prompt_messages(self):
        # 최근 세션 히스토리만 사용해 컨텍스트 폭발/오염을 막는다.
        return list(self.chat_history)

    # ---------- 텍스트 입력 ----------
    def _on_send(self, event=None):
        if self.mode != "chat":
            self._append_message("⚠️ 시스템", "현재는 채팅 모드가 아닙니다.")
            return

        text = self.entry.get().strip()
        text = sanitize_chat_text(text)
        if not text:
            return

        self.entry.delete(0, tk.END)
        self._append_message("🧑‍💻 Player", text) 

        # 히스토리에 한 번만 추가 + 메모리 저장
        self.chat_history.append({"role": "user", "content": text})
        self._trim_chat_history()
        self._append_memory({"role": "user", "content": text, "source": "gui"})
        self._append_unified_log("user", text, source="gui")

        # LLM 비동기 호출
        threading.Thread(target=self._ask_airu, args=(text,), daemon=True).start()

    # ---------- LLM 호출 ----------
    def _ask_airu(self, prompt: str):
        try:
            # UI는 큐를 통해 변경
            self.queue.put({"type": "emotion", "value": "thinking"})

            prompt_messages = self._build_prompt_messages()
            unified_context = self._build_unified_context(prompt)
            if unified_context:
                prompt_messages.append(
                    {
                        "role": "system",
                        "content": (
                            "아래는 과거 통합 로그에서 검색한 참고 기억입니다. "
                            "필요한 부분만 반영하고, 확실하지 않으면 단정하지 마세요.\n\n"
                            + unified_context
                        ),
                    }
                )
            reply = ask_llm(prompt_messages, self.persona)

            # 아르 응답도 한 번만 히스토리에 추가 + 메모리 저장
            self.chat_history.append({"role": "assistant", "content": reply})
            self._trim_chat_history()
            self._append_memory({"role": "assistant", "content": reply, "source": "assistant"})
            self._append_unified_log("assistant", reply, source="gui")

            # 메인 스레드에 "대답 나왔음" 이벤트 전달
            self.queue.put({"type": "assistant_reply", "text": reply})
        except Exception as e:
            self.queue.put({"type": "error", "text": f"[오류] {e}"})

    # ---------- 큐 폴링 (메인 스레드) ----------
    def _poll_queue(self):
        while True:
            try:
                event = self.queue.get_nowait()
            except queue.Empty:
                break

            etype = event.get("type")

            if etype == "assistant_reply":
                msg = event["text"]
                self.emote_label.config(text=EMOTIONS["talking"])
                self._append_message("🤖 아르", msg)

                # 음성 재생은 별도 스레드에서
                if self.mode == "voice":
                    threading.Thread(target=self._speak, args=(msg,), daemon=True).start()

                # 잠시 후 행복 이모지로 변경
                self.after(2000, lambda: self.emote_label.config(text=EMOTIONS["happy"]))

            elif etype == "recognized_text":
                if self.mode != "voice":
                    continue
                text = event["text"]
                text = sanitize_chat_text(text)
                if not text:
                    continue
                self._append_message("🎙️ 인식됨", text)
                text_to_send = text
                self.chat_history.append({"role": "user", "content": text_to_send})
                self._trim_chat_history()
                self._append_memory(
                    {"role": "user", "content": text_to_send, "source": "mic"}
                )
                self._append_unified_log("user", text_to_send, source="mic")
                threading.Thread(
                    target=self._ask_airu, args=(text_to_send,), daemon=True
                ).start()

            elif etype == "emotion":
                emo = event.get("value", "neutral")
                self.emote_label.config(text=EMOTIONS.get(emo, EMOTIONS["neutral"]))

            elif etype == "error":
                self.emote_label.config(text=EMOTIONS["error"])
                self._append_message("⚠️ 시스템", event["text"])

        self.after(100, self._poll_queue)

    # ---------- TTS ----------
    def _speak(self, text: str):
        if self.mode != "voice":
            return
        # ElevenLabs 키/클라이언트가 없으면 음성 출력 생략
        if not self.eleven_client:
            self.queue.put(
                {
                    "type": "error",
                    "text": "ElevenLabs API 키가 설정되지 않아 음성 출력이 비활성화되었습니다.",
                }
            )
            return

        try:
            audio = self.eleven_client.text_to_speech.convert(
                text=text,
                voice_id=self.voice_id,  # 아르 보이스
                model_id="eleven_multilingual_v2",
                output_format="mp3_44100_128",
            )
            play(audio)
        except Exception as e:
            self.queue.put({"type": "error", "text": f"TTS 오류: {e}"})

    # ---------- 음성 인식 ----------
    def _init_voice_recognition(self):
        model_path = str(vosk_model_dir())

        # 1) 폴더 존재 여부 확인
        if not os.path.isdir(model_path):
            self.queue.put(
                {
                    "type": "error",
                    "text": f"Vosk 모델 폴더를 찾을 수 없습니다: {model_path}",
                }
            )
            self.model = None
            self.recognizer = None
            self.listening = False
            return

        # 2) 모델 로딩 시도
        try:
            self.model = vosk.Model(model_path)
        except Exception as e:
            # 실패하면 앱이 죽지 않도록 에러만 띄우고 음성인식은 비활성화
            self.queue.put(
                {
                    "type": "error",
                    "text": f"Vosk 모델 초기화 실패: {e}\n경로: {model_path}",
                }
            )
            self.model = None
            self.recognizer = None
            self.listening = False
            return

        # 3) 정상 로딩된 경우에만 recognizer 초기화
        self.recognizer = vosk.KaldiRecognizer(self.model, 16000)
        self.audio_queue: "queue.Queue[bytes]" = queue.Queue()
        self.listening = False

    def _toggle_mic(self):
        if self.mode != "voice":
            self._append_message("⚠️ 시스템", "현재는 음성 모드가 아닙니다.")
            return

        if not getattr(self, "recognizer", None):
            self._append_message("⚠️ 시스템", "Vosk 모델이 초기화되지 않았습니다.")
            return

        if not self.listening:
            self.listening = True
            self.mic_btn.config(text="🛑 음성 정지", bg="#F44336")
            threading.Thread(target=self._listen_microphone, daemon=True).start()
        else:
            self.listening = False
            self.mic_btn.config(text="🎤 음성 입력", bg="#2196F3")

    def _listen_microphone(self):
        
        def callback(indata, frames, time, status):
            # 콜백에서 에러 표시
            if status:
                self.queue.put(
                    {
                        "type": "error",
                        "text": f"마이크 상태 오류: {status}",
                    }
                )
            if self.listening:
                self.audio_queue.put(bytes(indata))

        try:
            # 기본 입력장치(-1)를 사용. 나중에 필요하면 device=숫자 로 바꿀 수 있음.
            with sd.RawInputStream(
                samplerate=16000,
                blocksize=8000,
                dtype="int16",
                channels=1,
                callback=callback,
            ):
                while self.listening:
                    data = self.audio_queue.get()
                    if self.recognizer.AcceptWaveform(data):
                        result = json.loads(self.recognizer.Result())
                        text = result.get("text", "").strip()
                        if text:
                            # 채팅창에 찍고 LLM으로 보내도록 큐에 전달
                            self.queue.put(
                                {"type": "recognized_text", "text": text}
                            )
        except Exception as e:
            # 장치 오류를 UI에 표시하고 버튼을 원래 상태로 되돌림
            self.queue.put(
                {
                    "type": "error",
                    "text": f"마이크 장치 오류: {e}",
                }
            )
            self.listening = False
            self.after(
                0,
                lambda: self.mic_btn.config(text="🎤 음성 입력", bg="#2196F3"),
            )

    # ---------- 대화 메모리 저장/불러오기 ----------
    def _memory_path(self):
        return str(chat_memory_path())

    def _unified_memory_path(self):
        return str(unified_log_path())

    def _build_unified_context(self, query: str) -> str:
        if not self.unified_memory_enabled:
            return ""
        try:
            return build_retrieval_context(
                self._unified_memory_path(),
                query=query,
                top_k=self.unified_memory_top_k,
                tail=self.unified_memory_tail,
                max_chars=self.unified_memory_max_chars,
                exclude_text=query,
            )
        except Exception as e:
            print("통합 메모리 검색 오류:", e)
            return ""

    def _append_unified_log(self, role: str, content: str, source: str):
        if not content:
            return
        payload = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "role": role,
            "content": content,
            "author_id": None,
            "author_name": "AIRU_GUI" if role == "assistant" else "AIRU_USER",
            "guild_id": None,
            "channel_id": "gui",
            "message_id": None,
            "persona_id": self.persona,
            "source": source,
        }
        try:
            append_jsonl(self._unified_memory_path(), payload)
        except Exception as e:
            print("통합 로그 저장 오류:", e)

    def _load_memory(self, max_messages: int = 40):
        """이전 대화 기록 일부를 불러와 chat_history 뒤에 붙인다."""
        if not self.load_chat_memory_context:
            return

        path = self._memory_path()
        try:
            for msg in read_jsonl(path, limit=max_messages):
                # 과거 assistant 응답 재주입은 오염 위험이 커서 로드하지 않음
                if msg.get("role") != "user":
                    continue
                cleaned = sanitize_chat_text(msg.get("content", ""))
                if not cleaned:
                    continue
                self.chat_history.append({"role": "user", "content": cleaned})
            self._trim_chat_history()
        except Exception as e:
            # 로그만 남기고 무시
            print("메모리 로드 오류:", e)

    def _append_memory(self, message: dict):
        """한 개의 메시지를 메모리 파일에 추가한다."""
        path = self._memory_path()
        try:
            append_jsonl(path, message)
        except Exception as e:
            print("메모리 저장 오류:", e)


if __name__ == "__main__":
    app = AIRUVoiceApp()
    app.mainloop()
