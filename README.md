# context-compactor

[![CI](https://github.com/rcortez056-spec/context-compactor/actions/workflows/ci.yml/badge.svg)](https://github.com/rcortez056-spec/context-compactor/actions/workflows/ci.yml)

Shrink a long AI chat history to a token budget, and check that the facts you care about are still in it.

Long agent conversations run into the context limit. The usual fix is to chop off the oldest messages, which quietly deletes the order number, the deadline or the rule the user stated in turn two. `context-compactor` cuts in a fixed order, never touches the messages you protect, and tells you which facts it lost.

**[Live demo](https://rcortez056-spec.github.io/context-compactor/)** (simulated, runs in your browser, made-up chat, no model and no network)

## 30-second quickstart

```bash
git clone https://github.com/rcortez056-spec/context-compactor.git
cd context-compactor
python3 -m context_compactor compact examples/support-agent-chat.json --budget 700 \
  --pin "closing that card" --check ORD-40117 --check '$189' --check "March 15" \
  --check dana.w@example.com --check 4417 --check "V6B 2W9" --check '$500' --check RF-7720
```

Python 3.11 or newer, standard library only. `pip install .` adds the `context-compactor` command.

```
context-compactor
  before: 4,024 tokens (34 messages)   budget: 700
  after:  489 tokens (7 messages)   fits: yes
  steps:
    dedupe     dropped 2 duplicate messages (-1,218 tokens)
    truncate   cut 3 long tool outputs (-1,709 tokens)
    summarize  replaced 26 old messages with one summary (-608 tokens)
  protected: 1 system, 4 recent, 1 pinned
  facts: kept 8 of 8
```

Squeeze it harder and the fact check tells you what that cost:

```
$ context-compactor compact examples/support-agent-chat.json --budget 450 --pin "closing that card" \
    --check ORD-40117 --check dana.w@example.com --check 4417 --check '$500'
  after:  441 tokens (7 messages)   fits: yes
  facts: kept 3 of 4
    LOST: dana.w@example.com
```

The command exits 0 when the history fits and every `--check` fact survived, 1 when it does not fit or a fact was lost, and 2 for bad input. That makes it usable as a test in CI for your own prompt-building code.

## How it works

Steps run in this order and stop as soon as the history fits the budget.

1. **Protect.** System messages, the last N messages (`--keep-last`, default 4), messages with `"pinned": true`, and messages matching a `--pin` pattern are never changed.
2. **Dedupe.** If the same message (same role, same text apart from spacing and case) appears more than once, the earlier copies are dropped and the latest one stays.
3. **Truncate.** Tool and function outputs longer than `--max-tool-chars` (default 600) lose their middle, keeping the start and the end.
4. **Summarize.** The remaining old messages are replaced by one summary message. Each sentence is scored (numbers, names, identifiers, emails, URLs, and words like "must", "never", "deadline"), repeated sentences are listed once, and the highest scoring ones are kept, best first, until the budget is full.

Every run returns a report: tokens before and after, what each step saved, the state of every message, and which `--check` facts were kept or lost.

## Use it as a library

```python
from context_compactor import compact

result = compact(messages, budget=2000, keep_last=4, pins=["deadline"], checks=["ORD-40117"])
result["messages"]   # the shorter history, same format as the input
result["report"]     # tokens, steps, per-message states, facts kept and lost
```

Messages are `{"role": ..., "content": "..."}` dicts. Extra keys such as `name` or `tool_call_id` are kept.

## Options

| Option | Default | Meaning |
| :-- | :-- | :-- |
| `--budget N` | required | token budget for the whole history |
| `--keep-last N` | 4 | always keep the last N messages |
| `--pin REGEX` | none | never compact messages matching this (repeatable, case-insensitive) |
| `--check TEXT` | none | a fact that must survive; exit 1 if it is lost (repeatable) |
| `--max-tool-chars N` | 600 | tool outputs longer than this are cut |
| `--summary-role ROLE` | system | role of the summary message |
| `--out FILE` | none | write the compacted messages as JSON |
| `--format text\|json` | text | what to print |

`context-compactor tokens chat.json` prints the estimated token count.

## Honest limits

- **Token counts are estimates.** One token per four characters, plus 4 per message. A real tokenizer will give different counts, sometimes by a lot, especially for code and non-English text. Leave headroom under your model's real limit.
- **The summary is extractive.** It keeps the highest scoring sentences. It does not write new text, so it can drop a fact stated in a plain sentence with no number, name or keyword, and lines that depended on their neighbours ("as I said above") lose their context. A model-written summary reads better and costs a model call. `--check` only verifies the strings you list.
- **Content must be plain text.** Messages with structured content blocks (images, OpenAI `tool_calls`, Anthropic `tool_use` blocks) are rejected with an error, not silently mangled.
- **Protected messages always win.** If the system prompt plus the last N messages are already over the budget, nothing else is cut and the report says `fits: NO`. Duplicate system prompts are not deduplicated.
- **Pin patterns use each language's regex flavor.** Python for the command and package, JavaScript for the demo. Simple patterns behave the same.
- **The browser demo is a port.** `docs/compactor.js` is a line-by-line port of the Python code. The tests run both on 400 random chats and fail on any difference, but they are two implementations.
- **The example chat is made up.** `examples/make_example.py` writes it: invented customer, order numbers and amounts.
- **Not tested on real production transcripts.** It was tested on the example chat, 300 random chats in the fuzz suite, and inputs up to 34,000 messages and 2 MB in one message.

## Tests

```bash
python3 -m unittest discover -s tests -t . -v
```

Unit tests for each step, CLI exit codes, a fuzz test over random chats (output always fits the budget unless protected messages alone are too big, protected messages are never changed), and the Python-versus-browser parity test (needs Node, skipped without it). CI runs everything on Python 3.11, 3.12 and 3.13.

## Files

| Path | What it is |
| :-- | :-- |
| `context_compactor/core.py` | the algorithm |
| `context_compactor/cli.py` | the command |
| `docs/index.html`, `docs/compactor.js` | the browser demo and its port of the algorithm |
| `examples/` | the made-up support chat and the script that writes it |
| `tests/` | the test suite |

## License

MIT. Copyright (c) 2026 Ramon Cortez.
