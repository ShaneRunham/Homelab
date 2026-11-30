"""Media v2 (2026-11-30, Shane). #📸・media is for photos and videos; talk happens in each post's thread.

A message with a photo/video upload, or a clip link (TikTok, YouTube, Twitch clips, Medal, Streamable, Outplayed,
Instagram, Kick), gets a public thread named from its caption ("Night run on the R1 · Jdot") or what it is
("🎬 Video · Jdot"), with a "💬 Talk about this post here" first line. Uploads with no caption from the same person
within BURST seconds are one set (a photo dump): no second thread. A caption or clip link always gets its own.
GIFs (picker links, stickers) are allowed but get no thread. Anything else is chat: deleted, with a note that goes
after 10 s pointing to the threads and #main-chat. A reply to a post typed in the channel is moved into that post's
thread (webhook, same name and avatar); a reply to an older post without a thread opens one first.
No state file: a thread made from a message has the message's id. Only new messages count; nothing old is touched.
Off unless MEDIA=on. The bot needs in #📸・media: Manage Messages, Manage Webhooks, Create Public Threads,
Send Messages in Threads.
"""
from __future__ import annotations

import logging
import os
import re
import time
from urllib.parse import urlparse

import discord

CHANNEL, CHAT = "media", "main-chat"
HOOK, BURST = "DPGS Media", 120
CLIPS = ("tiktok.com", "youtube.com", "youtu.be", "medal.tv", "streamable.com", "outplayed.tv", "instagram.com",
         "kick.com")
GIFS = ("klipy.com", "tenor.com", "giphy.com")
log = logging.getLogger("inspect-bot.media")


def enabled() -> bool:  # read when used: bot.py loads .env after importing this module
    return os.environ.get("MEDIA", "off") == "on"


def host(url: str) -> str:
    h = urlparse(url).netloc.lower().split(":")[0]
    for p in ("www.", "m.", "vm.", "vt.", "clips."):
        h = h.removeprefix(p)
    return h


def is_clip(url: str) -> bool:
    h, path = host(url), urlparse(url).path.lower()
    if h == "twitch.tv":  # clips only, not "I'm live" stream links
        return urlparse(url).netloc.lower().startswith("clips.") or "/clip/" in path
    if h == "kick.com":
        return "/clips/" in path or "clip=" in urlparse(url).query
    return any(h == c or h.endswith("." + c) for c in CLIPS)


def kind(content: str, attachments: list, stickers: bool = False) -> str:
    """"photo" / "video" / "clip" (gets a thread), "gif" (allowed, no thread) or "chat" (removed)."""
    types = [(a.content_type or "") for a in attachments]
    if any(t.startswith("video") for t in types):
        return "video"
    if any(t.startswith("image") for t in types):
        return "photo"
    urls = re.findall(r"https?://\S+", content or "")
    if any(is_clip(u) for u in urls):
        return "clip"
    if stickers or (urls and all(any(host(u) == g or host(u).endswith("." + g) for g in GIFS) for u in urls)):
        return "gif"
    return "chat"


STARTER = "💬 Talk about this post here."


def caption(content: str) -> str:
    """The first line with words left after links, mentions, custom emoji and markdown are taken out."""
    for line in (content or "").splitlines():
        s = re.sub(r"<a?:\w+:\d+>|<[@#&!]+\d+>|https?://\S+", "", line)
        s = re.sub(r"\s+", " ", re.sub(r"[*_~`|>#]", "", s)).strip(" -•·:")
        if s:
            return s
    return ""


def grouped(what: str, content: str, since_last: float) -> bool:
    """Part of a photo dump: an upload with no caption soon after the same person's last post."""
    return what in ("photo", "video") and not caption(content) and since_last < BURST


def thread_name(content: str, what: str, author: str) -> str:
    """The caption, else "🎬 Video"; then " · author"."""
    text = caption(content) or {"photo": "📸 Photo", "video": "🎬 Video", "clip": "🎬 Clip"}[what]
    author = re.sub(r"\s*\(@[^)]*\)\s*$", "", author) or author  # "Jdot (@Jscott12230)" -> "Jdot"
    tail = f" · {author}"
    room = 100 - len(tail)
    if len(text) > room:
        text = text[:room - 1].rstrip(" ,") + "…"
    return text + tail


def chat_note(member: discord.Member, chat) -> str:
    where = chat.mention if chat else "#main-chat"
    return (f"{member.mention} 📸 Photos and videos only here. Talk about a post in its thread, or in {where}.\n"
            "-# This note goes in 10 seconds.")


def names(content: str, message) -> str:
    """Mentions as plain names, so a caption like "PROD BY @❄️" keeps the name in the thread title."""
    for u in getattr(message, "mentions", []):
        content = re.sub(rf"<@!?{u.id}>", u.display_name, content)
    for r in getattr(message, "role_mentions", []):
        content = content.replace(f"<@&{r.id}>", r.name)
    return content


def parts(message: discord.Message):
    """Content and attachments, including a forwarded message's."""
    snaps = getattr(message, "message_snapshots", None) or []
    content = names("\n".join([message.content or ""] + [s.content or "" for s in snaps]), message)
    files = list(message.attachments) + [a for s in snaps for a in s.attachments]
    return content, files, bool(message.stickers or any(getattr(s, "stickers", None) for s in snaps))


class Media:
    def __init__(self, bot: discord.Client):
        self.bot = bot
        self.last: dict[int, float] = {}  # member id -> when their last threaded post was (for BURST)
        self.hooks: dict[int, discord.Webhook] = {}

    @staticmethod
    def channel(g: discord.Guild, suffix: str):
        return next((c for c in g.text_channels if c.name.endswith("・" + suffix) or c.name == suffix), None)

    @staticmethod
    def is_media(ch) -> bool:
        return isinstance(ch, discord.TextChannel) and (ch.name.endswith("・" + CHANNEL) or ch.name == CHANNEL)

    async def hook(self, ch: discord.TextChannel) -> discord.Webhook:
        if ch.id not in self.hooks:
            found = next((h for h in await ch.webhooks() if h.name == HOOK and h.user == self.bot.user), None)
            self.hooks[ch.id] = found or await ch.create_webhook(name=HOOK, reason="Media: move replies into threads")
        return self.hooks[ch.id]

    async def on_message(self, message: discord.Message):
        if not enabled() or message.author.bot or message.webhook_id or not self.is_media(message.channel):
            return
        if message.type not in (discord.MessageType.default, discord.MessageType.reply):
            return
        if not isinstance(message.author, discord.Member):
            return
        try:
            content, files, stickers = parts(message)
            what = kind(content, files, stickers)
            ref = message.reference.message_id if message.reference and message.type == discord.MessageType.reply else None
            if what == "chat" and ref and await self.move_reply(message, ref):
                return
            if what == "chat":
                await self.remove_chat(message)
            elif what != "gif":
                await self.new_post(message, content, what)
        except Exception:
            log.exception("media: message %s failed", message.id)

    async def new_post(self, message: discord.Message, content: str, what: str):
        m, now = message.author, time.time()
        dump = grouped(what, content, now - self.last.get(m.id, 0))
        self.last[m.id] = now  # a dump keeps its window open
        if dump:
            return
        name = thread_name(content, what, m.display_name)
        thread = await message.create_thread(name=name, auto_archive_duration=4320, reason="Media post")
        await thread.send(STARTER)
        log.info("media: %s posted %s", m.display_name, name)

    async def move_reply(self, message: discord.Message, ref: int) -> bool:
        """Into the replied-to post's thread (opened now for an older post). False if it isn't a media post."""
        g, ch = message.guild, message.channel
        thread = g.get_thread(ref)
        if not thread:
            try:
                thread = await self.bot.fetch_channel(ref)
            except discord.HTTPException:  # no thread on it yet
                try:
                    target = await ch.fetch_message(ref)
                except discord.NotFound:
                    return False
                content, files, stickers = parts(target)
                what = kind(content, files, stickers)
                if what in ("chat", "gif") or target.author.bot:
                    return False
                thread = await target.create_thread(name=thread_name(content, what, target.author.display_name),
                                                    auto_archive_duration=4320, reason="Media post (reply)")
        hook = await self.hook(ch)
        files = [await a.to_file() for a in message.attachments[:10]]
        await hook.send(f"{message.content[:1900]}\n-# moved from the channel".strip(), thread=thread, files=files,
                        username=message.author.display_name[:80], avatar_url=message.author.display_avatar.url,
                        allowed_mentions=discord.AllowedMentions.none())
        await thread.add_user(message.author)
        await message.delete()
        return True

    async def remove_chat(self, message: discord.Message):
        await message.delete()
        await message.channel.send(chat_note(message.author, self.channel(message.guild, CHAT)), delete_after=10,
                                   allowed_mentions=discord.AllowedMentions(users=[message.author]))
        log.info("media: removed chat from %s", message.author.display_name)
