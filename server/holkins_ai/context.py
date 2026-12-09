"""Bound model input without deleting the stored conversation or task memory."""
import json
from functools import lru_cache

import tiktoken

# Application budgets, deliberately much smaller than the model's context window.
# Output is separately capped at 3,000 tokens by Settings: at most 25,000 total.
INPUT_TOKENS = 16_000
REPAIR_TOKENS = 6_000
INPUT_BYTES = 65_536
REPAIR_BYTES = 24_576


@lru_cache(maxsize=1)
def encoding():
    # Docker preloads this vocabulary at build time; serving needs no download.
    return tiktoken.get_encoding("o200k_base")


def serialized(payload):
    return json.dumps(payload, ensure_ascii=False)


def input_tokens(payload):
    # Includes messages AND JSON schema, plus chat-wrapper headroom. This is a
    # workload estimate (especially for non-OpenAI routes), not billed usage.
    return len(encoding().encode(serialized(payload), disallowed_special=())) + 512


def fits(payload, *, repair=False):
    return (len(serialized(payload).encode()) <= INPUT_BYTES + (REPAIR_BYTES if repair else 0)
            and input_tokens(payload) <= INPUT_TOKENS + (REPAIR_TOKENS if repair else 0))


def compact(payload):
    """Drop oldest exchanges; keep prefix, task, draft and latest user intact."""
    messages = payload["messages"]
    while not fits(payload):
        # The first three messages hold instructions, task memory and draft.
        # Start the retained history at a user turn, never an orphaned reply.
        next_user = next((i for i in range(4, len(messages))
                          if messages[i]["role"] == "user"), None)
        if next_user is None:
            return False
        del messages[3:next_user]
    return True
