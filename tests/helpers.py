import random

WORDS = (
    "refund order customer jacket warehouse deadline approve policy status ship "
    "return invoice account manager limit budget update ticket reply check card "
    "Dana Northwind Canada Friday March ORD-40117 CUS-8841 SKU-200 https://example.com/a "
    "file_name.py get_user() must never always decided because required remember caf\u00e9 na\u00efve \u65e5\u672c\u8a9e \U0001f600 a@b.co"
).split()


def msg(role, content, **extra):
    d = {"role": role, "content": content}
    d.update(extra)
    return d


def sentence(rng, n=None):
    n = n or rng.randint(3, 14)
    s = " ".join(rng.choice(WORDS) for _ in range(n))
    return s[0].upper() + s[1:] + rng.choice([".", ".", "?", "!"])


def random_chat(seed, max_messages=40):
    rng = random.Random(seed)
    chat = []
    if rng.random() < 0.7:
        chat.append(msg("system", sentence(rng)))
    for _ in range(rng.randint(0, max_messages)):
        role = rng.choice(["user", "assistant", "assistant", "tool", "user", "function"])
        parts = [sentence(rng) for _ in range(rng.randint(1, 6))]
        if role in ("tool", "function") and rng.random() < 0.5:
            parts = parts * rng.randint(5, 40)
        sep = rng.choice([" ", "\n", "  ", "\r\n"])
        content = sep.join(parts)
        if rng.random() < 0.05:
            content = ""
        extra = {"pinned": True} if rng.random() < 0.05 else {}
        chat.append(msg(role, content, **extra))
        if rng.random() < 0.08 and chat:
            chat.append(dict(chat[-1]))  # an exact repeat
    return chat


def random_options(seed):
    rng = random.Random(seed * 7919 + 13)
    return {
        "budget": rng.choice([30, 60, 120, 250, 500, 1000, 2000]),
        "keep_last": rng.choice([0, 1, 2, 4, 8]),
        "max_tool_chars": rng.choice([20, 60, 200, 600]),
        "pins": rng.choice([[], [], ["must"], ["ORD-[0-9]+"], ["deadline|policy"]]),
        "summary_role": rng.choice(["system", "user"]),
        "checks": rng.choice([[], ["ORD-40117"], ["Friday", "CUS-8841"]]),
    }
