# Backup/restore/inspect of the Northside bot doc for chatbot hardening testing (usage: backup|restore|show)
import json, os, sys
from dotenv import load_dotenv
from pymongo import MongoClient
from bson import json_util
load_dotenv("/app/backend/.env")
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
PATH = "/tmp/northside_bot_backup.json"
cmd = sys.argv[1]
if cmd == "backup":
    d = db.bots.find_one({"public_id": "bot_KORfz9Qwe9HQdw"})
    open(PATH, "w").write(json_util.dumps(d))
    print("saved", d["_id"], d.get("site_url"), len(d.get("pages", [])), d.get("domains"), d.get("crawled_at"), d.get("crawl_error"))
elif cmd == "restore":
    d = json_util.loads(open(PATH).read())
    db.bots.replace_one({"_id": d["_id"]}, d)
    print("restored", d.get("site_url"), len(d.get("pages", [])))
elif cmd == "show":
    d = db.bots.find_one({"public_id": "bot_KORfz9Qwe9HQdw"})
    print(d.get("site_url"), [(p["url"], p.get("title")) for p in d.get("pages", [])], d.get("crawled_at"), d.get("crawl_error"), d.get("crawl_attempt_at"))
    cur = json_util.loads(open(PATH).read())
    print("IDENTICAL to backup:", json_util.dumps(cur, sort_keys=True) == json_util.dumps(d, sort_keys=True))
elif cmd == "convos":
    for c in db.conversations.find({"visitor_id": {"$regex": "^tscheck"}}):
        print(c["_id"], c.get("counted"), [(m["role"], m.get("attempts"), m.get("fallback"), m["text"]) for m in c["messages"]])
elif cmd == "cleanup":
    ids = [c["_id"] for c in db.conversations.find({"visitor_id": {"$regex": "^tscheck"}}, {"_id": 1})]
    print("deleted convos", db.conversations.delete_many({"_id": {"$in": ids}}).deleted_count,
          "leads", db.bot_leads.delete_many({"conversation_id": {"$in": [str(i) for i in ids]}}).deleted_count)
