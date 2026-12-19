"""Writes examples/support-agent-chat.json: a made-up support-agent conversation.

Everything in it is invented: the customer, the order numbers, the amounts.
It exists so the tool and the demo have a realistic long history to shrink.
Run it again to regenerate the file (the output is deterministic).
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))


def order_dump(n):
    rows = []
    for i in range(n):
        rows.append({
            "order_id": "ORD-%05d" % (40100 + i),
            "sku": "SKU-%03d" % (200 + i % 17),
            "qty": 1 + i % 3,
            "status": ["shipped", "delivered", "pending"][i % 3],
            "warehouse": "WH-%d" % (1 + i % 4),
        })
    return json.dumps({"customer": "CUS-8841", "orders": rows}, indent=1)


def build():
    m = []
    add = lambda role, content, **kw: m.append(dict(role=role, content=content, **kw))

    add("system", "You are the support agent for Northwind Outfitters. Never refund more than $500 "
                  "without manager approval. Always confirm the order number before acting.")
    add("user", "Hi, I'm Dana Whitfield, customer CUS-8841. My jacket from order ORD-40117 arrived "
                "with a broken zipper. I want a refund.")
    add("assistant", "Sorry about the zipper, Dana. Let me pull up your orders.")
    add("tool", order_dump(40), name="lookup_orders")
    add("assistant", "Found it. ORD-40117 was delivered on March 4 and the jacket cost $189. "
                     "Do you want a refund or a replacement?")
    add("user", "Refund please. Also I need it processed before the 15th because I'm closing that card.")
    add("assistant", "Understood, refund before March 15. Let me check the policy.")
    add("tool", "POLICY_TEXT: " + ("Refunds on defective items are allowed within 60 days. " * 30),
        name="get_policy")
    add("assistant", "You're inside the 60 day window, so this qualifies.")
    add("user", "Great. How long will it take to show up?")
    add("assistant", "Usually 3 to 5 business days after we issue it.")
    add("user", "How long will it take to show up?")
    add("assistant", "Usually 3 to 5 business days after we issue it.")
    add("user", "Ok. Also do you ship to Canada? My sister wants the same jacket.")
    add("assistant", "Yes, we ship to Canada. Delivery is 7 to 10 business days and duties are paid by the buyer.")
    add("user", "Fine. Her postal code is V6B 2W9 if you need it later.")
    add("assistant", "Noted. Back to your refund: I will issue $189 to the original card ending 4417.")
    add("tool", order_dump(40), name="lookup_orders")
    add("user", "Wait, I also got a pair of gloves in ORD-40122 that don't fit. Can you refund those too? "
                "They were $64.")
    add("assistant", "Yes. Together that is $253, under the $500 limit, so no manager approval is needed.")
    add("user", "Perfect. One more thing: please email the receipt to dana.w@example.com, not my old address.")
    add("assistant", "Done, the receipt will go to dana.w@example.com.")
    add("tool", "AUDIT_LOG: " + ("event=refund_check ok=true; " * 80), name="audit")
    add("user", "Thanks. Can you also tell me the status of ORD-40131?")
    add("assistant", "ORD-40131 is pending in warehouse WH-3 and should ship Friday.")
    add("user", "Ok. Go ahead and issue both refunds now.")
    add("assistant", "Issuing the $189 and $64 refunds now.")
    add("tool", '{"refund_id": "RF-7720", "amount": 189.00, "status": "ok"}', name="issue_refund")
    add("tool", '{"refund_id": "RF-7721", "amount": 64.00, "status": "ok"}', name="issue_refund")
    add("assistant", "Both refunds are issued: RF-7720 for $189 and RF-7721 for $64. "
                     "They will arrive by March 11.")
    add("user", "Awesome. Is there anything I need to do with the broken jacket?")
    add("assistant", "No, you can keep it or recycle it. We do not need it back.")
    add("user", "Thanks, that's all.")
    add("assistant", "You're welcome, Dana. Anything else I can help with today?")
    return m


def embed(chat):
    """Put the chat into docs/index.html so the demo also works opened from disk."""
    path = os.path.join(HERE, "..", "docs", "index.html")
    with open(path, encoding="utf-8") as fh:
        html = fh.read()
    start = html.index("<!--EXAMPLE-->")
    end = html.index("<!--/EXAMPLE-->")
    data = json.dumps(chat, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    block = '<!--EXAMPLE-->\n<script type="application/json" id="example">%s</script>\n' % data
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(html[:start] + block + html[end:])
    print("embedded in", os.path.normpath(path))


if __name__ == "__main__":
    chat = build()
    out = os.path.join(HERE, "support-agent-chat.json")
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(chat, fh, indent=1)
        fh.write("\n")
    print("wrote", out)
    embed(chat)
