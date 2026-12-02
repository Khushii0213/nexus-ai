"""Retrieve bounded conversation context and an extractive digest for older turns."""

from sqlalchemy import select
from . import store as s


def history_for(chat_id):
    recent = s.rows(
        select(s.messages.c.role, s.messages.c.content)
        .where(s.messages.c.chat == chat_id)
        .order_by(s.messages.c.created.desc())
        .limit(64)
    )
    if not recent:
        return []
    latest = list(reversed(recent[:16]))
    for row in latest:
        row["content"] = row["content"][:3000]
    if len(recent) > 16:
        earlier = [
            m["content"].splitlines()[0][:160]
            for m in reversed(recent[16:])
            if m["role"] == "user" and m["content"].strip()
        ]
        if earlier:
            latest.insert(
                0,
                {
                    "role": "user",
                    "content": "Earlier requests in this conversation (extractive summary):\n"
                    + "\n".join(earlier[-12:]),
                },
            )
    return latest
