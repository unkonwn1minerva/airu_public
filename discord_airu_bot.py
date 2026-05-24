import asyncio
import os
import time
from datetime import datetime, timezone

import discord
from discord.ext import commands
from dotenv import load_dotenv

from airu.core import ask_llm, sanitize_chat_text
from airu.memory import (
    append_jsonl,
    build_retrieval_context,
    append_long_memory_fact,
    load_long_memory_facts,
    read_jsonl,
    search_jsonl,
    select_relevant_facts,
    summarize_texts,
)
from airu.paths import long_term_memory_path, unified_log_path
from airu.persona import (
    DEFAULT_PERSONA_ID,
    get_persona_prompt,
    normalize_persona_id,
)

load_dotenv()

APP_NAME = "AIRU Discord Bot"
HISTORY_MAX = 24
LONG_MEMORY_MAX = 50
LONG_MEMORY_TOP_K = 4
UNIFIED_LOG_TAIL = 5000
LONG_MEMORY_FACT_MIN_LEN = 3
LONG_MEMORY_FACT_MAX_LEN = 220


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


UNIFIED_MEMORY_TOP_K = max(1, _env_int("AIRU_UNIFIED_MEMORY_TOP_K", 4))
UNIFIED_MEMORY_MAX_CHARS = max(200, _env_int("AIRU_UNIFIED_MEMORY_MAX_CHARS", 700))

def _long_memory_path():
    return str(long_term_memory_path())


def _unified_log_path():
    return str(unified_log_path())


def _now_iso():
    return datetime.now(timezone.utc).isoformat()


def _extract_long_memory(text):
    prefixes = ("기억:", "기억해:", "메모:")
    for prefix in prefixes:
        if text.startswith(prefix):
            return sanitize_chat_text(text[len(prefix) :].strip())
    return None


def _trim_history(history):
    if len(history) <= HISTORY_MAX:
        return history

    if history and history[0].get("role") == "system":
        head = history[0]
        tail = history[-(HISTORY_MAX - 1) :]
        return [head] + tail
    return history[-HISTORY_MAX:]


class AIRUBotState:
    def __init__(self):
        self.long_memory = load_long_memory_facts(_long_memory_path(), max_items=LONG_MEMORY_MAX)
        self.long_memory_set = set(self.long_memory)
        self.persona_by_channel = {}
        self.history_by_channel = {}

    def get_persona(self, channel_id):
        return normalize_persona_id(self.persona_by_channel.get(channel_id, DEFAULT_PERSONA_ID))

    def set_persona(self, channel_id, persona_key):
        persona_key = normalize_persona_id(persona_key)
        self.persona_by_channel[channel_id] = persona_key
        self._refresh_system_prompt(channel_id)

    def _refresh_system_prompt(self, channel_id):
        history = self.history_by_channel.get(channel_id)
        if history:
            history[0] = {"role": "system", "content": get_persona_prompt(self.get_persona(channel_id))}

    def get_history(self, channel_id):
        if channel_id not in self.history_by_channel:
            self.history_by_channel[channel_id] = [
                {"role": "system", "content": get_persona_prompt(self.get_persona(channel_id))}
            ]
        return self.history_by_channel[channel_id]

    def append_long_memory(self, fact):
        fact = sanitize_chat_text(fact)
        if not fact:
            return False
        if len(fact) < LONG_MEMORY_FACT_MIN_LEN or len(fact) > LONG_MEMORY_FACT_MAX_LEN:
            return False
        if fact in self.long_memory_set:
            return False

        self.long_memory.append(fact)
        self.long_memory_set.add(fact)
        while len(self.long_memory) > LONG_MEMORY_MAX:
            removed = self.long_memory.pop(0)
            self.long_memory_set.discard(removed)

        append_long_memory_fact(_long_memory_path(), fact, ts=int(time.time()))
        return True

    def append_unified_log(self, entry):
        append_jsonl(_unified_log_path(), entry)

    def search_unified_log(self, keyword, limit=5, guild_id=None, channel_id=None):
        return search_jsonl(
            _unified_log_path(),
            keyword=keyword,
            limit=limit,
            guild_id=guild_id,
            channel_id=channel_id,
            tail=UNIFIED_LOG_TAIL,
        )

    def build_memory_context(self, query):
        facts = select_relevant_facts(self.long_memory, query, top_k=LONG_MEMORY_TOP_K)
        if not facts:
            return ""

        recent_summary = summarize_texts(self.long_memory, max_items=3, max_chars=160)
        lines = [f"- {fact}" for fact in facts]

        if recent_summary:
            return "장기 기억 요약: " + recent_summary + "\n관련 기억:\n" + "\n".join(lines)
        return "관련 기억:\n" + "\n".join(lines)

def _build_bot():
    intents = discord.Intents.default()
    intents.message_content = True
    bot = commands.Bot(command_prefix="!", intents=intents)

    state = AIRUBotState()

    async def _call_llm(messages, persona_id):
        return await asyncio.to_thread(ask_llm, messages, persona_id)

    @bot.event
    async def on_ready():
        print(f"{APP_NAME} connected as {bot.user}")

    @bot.command(name="persona")
    async def set_persona(ctx, which: str):
        if which != "1":
            await ctx.send("현재는 인격 1만 사용합니다. 사용법: `!persona 1`")
            return

        state.set_persona(ctx.channel.id, "persona1")
        await ctx.send("인격 1로 설정되었습니다.")

    @bot.command(name="reset")
    async def reset_history(ctx):
        channel_id = ctx.channel.id
        state.history_by_channel.pop(channel_id, None)
        state.get_history(channel_id)
        await ctx.send("대화 히스토리를 초기화했습니다.")

    @bot.command(name="memory")
    async def show_memory(ctx):
        if not state.long_memory:
            await ctx.send("장기 기억이 비어 있습니다.")
            return
        formatted = "\n".join(f"- {fact}" for fact in state.long_memory)
        await ctx.send(f"장기 기억:\n{formatted}")

    @bot.command(name="recall")
    async def recall_from_log(ctx, *, keyword: str):
        keyword = keyword.strip()
        use_global = False

        if keyword.startswith("--global"):
            if not (ctx.guild and ctx.author.guild_permissions.administrator):
                await ctx.send("전역 검색은 관리자만 사용할 수 있습니다.")
                return
            use_global = True
            keyword = keyword.replace("--global", "", 1).strip()
            if not keyword:
                await ctx.send("사용법: `!recall --global 키워드`")
                return

        if not keyword:
            await ctx.send("사용법: `!recall 키워드`")
            return

        guild_id = None if use_global else (ctx.guild.id if ctx.guild else None)
        channel_id = None if use_global else ctx.channel.id
        results = state.search_unified_log(
            keyword,
            limit=5,
            guild_id=guild_id,
            channel_id=channel_id,
        )
        if not results:
            await ctx.send("해당 키워드를 포함한 기록을 찾지 못했습니다.")
            return

        lines = []
        for item in results:
            author = item.get("author_name") or item.get("author") or "unknown"
            content = item.get("content", "")
            lines.append(f"- {author}: {content}")
        await ctx.send("최근 기록:\n" + "\n".join(lines))

    @bot.command(name="recap")
    async def recap_recent(ctx, *args):
        count = 20
        use_global = False
        for arg in args:
            if arg == "--global":
                use_global = True
            elif arg.isdigit():
                count = int(arg)

        if use_global and not (ctx.guild and ctx.author.guild_permissions.administrator):
            await ctx.send("전역 요약은 관리자만 사용할 수 있습니다.")
            return

        count = max(1, min(count, 50))
        rows = read_jsonl(_unified_log_path(), limit=max(count * 5, 100))
        filtered = []
        for item in rows:
            if not use_global:
                guild_id = ctx.guild.id if ctx.guild else None
                if item.get("guild_id") != guild_id:
                    continue
                if item.get("channel_id") != ctx.channel.id:
                    continue
            filtered.append(item)

        snippets = []
        for item in filtered[-count:]:
            author = item.get("author_name") or item.get("author") or "unknown"
            content = item.get("content", "")
            snippets.append(f"{author}: {content}")

        if not snippets:
            await ctx.send("요약할 기록이 없습니다.")
            return

        prompt = "다음 대화 기록을 간단히 요약해 주세요:\n\n" + "\n".join(snippets)
        history = [
            {"role": "system", "content": "요약만 간결하게 답변하세요."},
            {"role": "user", "content": prompt},
        ]
        try:
            summary = await _call_llm(history, DEFAULT_PERSONA_ID)
        except Exception as exc:
            await ctx.send(f"오류: {exc}")
            return

        await ctx.send(summary)

    @bot.event
    async def on_message(message):
        if message.author.bot:
            return

        await bot.process_commands(message)
        if message.content.startswith("!"):
            return

        channel_id = message.channel.id
        text = message.content.strip()
        text = sanitize_chat_text(text)
        if not text:
            return

        if message.guild is not None and "아르" not in text:
            return

        state.append_unified_log(
            {
                "ts": _now_iso(),
                "role": "user",
                "author_id": str(message.author.id),
                "author_name": str(message.author),
                "guild_id": message.guild.id if message.guild else None,
                "channel_id": channel_id,
                "message_id": str(message.id),
                "persona_id": state.get_persona(channel_id),
                "source": "discord",
                "author": str(message.author),
                "content": text,
            }
        )

        fact = _extract_long_memory(text)
        if fact:
            saved = state.append_long_memory(fact)
            if saved:
                await message.channel.send("장기 기억에 저장했습니다.")
            else:
                await message.channel.send("이미 저장된 내용입니다.")
            return

        final_text = text

        history = state.get_history(channel_id)
        memory_context = state.build_memory_context(final_text)
        unified_context = build_retrieval_context(
            _unified_log_path(),
            query=final_text,
            top_k=UNIFIED_MEMORY_TOP_K,
            tail=UNIFIED_LOG_TAIL,
            max_chars=UNIFIED_MEMORY_MAX_CHARS,
            exclude_text=final_text,
        )
        prompt_messages = list(history)
        if memory_context:
            prompt_messages.append(
                {
                    "role": "system",
                    "content": (
                        "아래 장기 기억은 참고 정보입니다. 필요할 때만 반영하고, 사실처럼 단정하지 말고 "
                        "맥락에 맞게 간결하게 활용하세요.\n\n"
                        + memory_context
                    ),
                }
            )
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
        prompt_messages.append({"role": "user", "content": final_text})

        history.append({"role": "user", "content": final_text})
        state.history_by_channel[channel_id] = _trim_history(history)

        try:
            reply = await _call_llm(prompt_messages, state.get_persona(channel_id))
        except Exception as exc:
            await message.channel.send(f"오류: {exc}")
            return

        history = state.get_history(channel_id)
        history.append({"role": "assistant", "content": reply})
        state.history_by_channel[channel_id] = _trim_history(history)

        state.append_unified_log(
            {
                "ts": _now_iso(),
                "role": "assistant",
                "author_id": str(bot.user.id) if bot.user else None,
                "author_name": "AIRU",
                "guild_id": message.guild.id if message.guild else None,
                "channel_id": channel_id,
                "message_id": None,
                "persona_id": state.get_persona(channel_id),
                "source": "discord",
                "author": "AIRU",
                "content": reply,
            }
        )
        await message.channel.send(reply)

    return bot


def main():
    token = os.getenv("DISCORD_BOT_TOKEN", "").strip()
    if not token:
        raise RuntimeError("환경 변수 DISCORD_BOT_TOKEN이 필요합니다. (.env 사용 가능)")
    bot = _build_bot()
    bot.run(token)


if __name__ == "__main__":
    main()
