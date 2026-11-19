# Runs the Mo Studio questions against a fresh crawl of mozeid.com. No database writes, no usage.
import asyncio
import json
import sys

sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv
load_dotenv("/app/backend/.env")
import chatbot

QS = ["how much do you charge for a website?", "what is your latest project you did?", "Do you build wedding websites and how much are they?",
      "What services do you offer?", "How long does a website take?", "Can I see a demo before I pay?", "Do you work with businesses outside Dallas?",
      "Do you have a blog?", "Can you make my website into an iPhone app?", "What's your refund policy?", "Who is the founder?",
      "Show me some of your past work", "How do I book a call?", "Do you offer hosting and what does it cost per month?"]


async def main():
    pages = await chatbot.crawl("mozeid.com")
    print("PAGES", len(pages))
    for p in pages:
        print("  ", p.url, "|", p.title[:60])
    res = []
    for q in QS:
        out = await chatbot.bot_answer("Robin", "Mo Studio", "Friendly", pages, [], [], q, "Claude Sonnet 5.5", q)
        res.append({"q": q, **out})
        print(f"\nQ: {q}\nA: {out['reply']}\n   attempts={out['attempts']} fallback={out['fallback']} contradiction={chatbot.contradicts(out['reply'])} leak={chatbot.leaked(out['reply'])}")
    json.dump(res, open("/app/test_reports/chatbot_mozeid_eval.json", "w"), indent=1)


asyncio.run(main())
