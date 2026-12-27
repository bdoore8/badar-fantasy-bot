#!/usr/bin/env python3
"""Telegram bot for Fantasy Premier League (FPL).
Commands: /start /help /deadline /fixtures /captain /prices /top /xi /player <name>
Data: official FPL API. Set TELEGRAM_BOT_TOKEN env var before running.
"""
import os, json, time, urllib.request, urllib.parse
from datetime import datetime, timezone, timedelta

TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
import sys
sys.path.insert(0, "/opt/muse/skills/custom-connector-setup/bin")
def tg_url(method):
    if TOKEN:
        return f"https://api.telegram.org/bot{TOKEN}/{method}"
    from dynamic_credentials import url_with_surrogate_path_segment
    return url_with_surrogate_path_segment(
        f"https://api.telegram.org/bot{{}}/{method}", "custom.badar-fantasy-bot",
        allowed_hosts=["api.telegram.org"])
FPL = "https://fantasy.premierleague.com/api"
_cache = {"t": 0, "data": None}
POS = {1: "حارس", 2: "مدافع", 3: "وسط", 4: "مهاجم"}

def get_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode())

def bootstrap():
    if time.time() - _cache["t"] > 900 or _cache["data"] is None:
        _cache["data"] = get_json(f"{FPL}/bootstrap-static/")
        _cache["t"] = time.time()
    return _cache["data"]

KEYBOARD = {"inline_keyboard": [
    [{"text": "⏰ الديدلاين", "callback_data": "/deadline"}, {"text": "👑 الكابتن", "callback_data": "/captain"}],
    [{"text": "⚽ تشكيلة مقترحة", "callback_data": "/xi"}, {"text": "📅 المباريات", "callback_data": "/fixtures"}],
    [{"text": "📈 الأسعار", "callback_data": "/prices"}, {"text": "🏆 الأعلى نقاطاً", "callback_data": "/top"}],
    [{"text": "🔔 تنبيه الديدلاين", "callback_data": "/subscribe"}],
]}
SUBS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subscribers.json")
_alerted = set()

def send(chat_id, text, keyboard=False):
    payload = {"chat_id": chat_id, "text": text}
    if keyboard: payload["reply_markup"] = json.dumps(KEYBOARD)
    data = urllib.parse.urlencode(payload).encode()
    urllib.request.urlopen(urllib.request.Request(tg_url("sendMessage"), data=data), timeout=30)

def subscribers():
    try: return set(json.load(open(SUBS_FILE)))
    except Exception: return set()

def set_subscriber(chat_id, on=True):
    subs = subscribers()
    subs.add(chat_id) if on else subs.discard(chat_id)
    json.dump(sorted(subs), open(SUBS_FILE, "w"))

def check_deadline_alerts():
    d = bootstrap()
    nxt = next((e for e in d["events"] if e["is_next"]), None)
    if not nxt: return "no next event"
    dt = datetime.fromisoformat(nxt["deadline_time"].replace("Z", "+00:00"))
    hours = (dt - datetime.now(timezone.utc)).total_seconds() / 3600
    sent = 0
    for window in (24, 3):
        key = (nxt["id"], window)
        if 0 < hours <= window and key not in _alerted:
            _alerted.add(key)
            for chat_id in subscribers():
                try:
                    send(chat_id, f"🔔 تنبيه: ديدلاين الجولة {nxt['id']} بعد {hours:.1f} ساعة تقريباً.\n" + cmd_deadline(d))
                    sent += 1
                except Exception: pass
    return f"hours={hours:.1f} sent={sent} subs={len(subscribers())}"

def teams_map(d): return {t["id"]: t["short_name"] for t in d["teams"]}
def price(p): return p["now_cost"] / 10
def score(p):
    try: ep = float(p.get("ep_next") or 0)
    except: ep = 0
    return ep * 2 + float(p.get("form") or 0) + p["total_points"] / 100

def available(d):
    return [p for p in d["elements"] if p["status"] == "a" and (p["chance_of_playing_next_round"] or 100) >= 75]

def cmd_deadline(d):
    nxt = next((e for e in d["events"] if e["is_next"]), None) or next((e for e in d["events"] if e["is_current"]), None)
    if not nxt: return "ما فيه جولة قادمة حالياً."
    dt = datetime.fromisoformat(nxt["deadline_time"].replace("Z", "+00:00")) + timedelta(hours=3)
    return f"⏰ الجولة {nxt['id']}\nالديدلاين: {dt.strftime('%Y-%m-%d %H:%M')} بتوقيت السعودية"

def cmd_fixtures(d):
    nxt = next((e for e in d["events"] if e["is_next"]), None)
    if not nxt: return "ما فيه مباريات قادمة."
    fx = get_json(f"{FPL}/fixtures/?event={nxt['id']}")
    tm = teams_map(d); lines = [f"📅 مباريات الجولة {nxt['id']}:"]
    for f in fx:
        dt = datetime.fromisoformat(f["kickoff_time"].replace("Z", "+00:00")) + timedelta(hours=3)
        lines.append(f"{tm[f['team_h']]} × {tm[f['team_a']]} — {dt.strftime('%m-%d %H:%M')}")
    return "\n".join(lines)

def cmd_captain(d):
    tm = teams_map(d)
    top = sorted(available(d), key=score, reverse=True)[:5]
    lines = ["👑 أفضل خيارات الكابتن للجولة الجاية:"]
    for i, p in enumerate(top, 1):
        lines.append(f"{i}. {p['web_name']} ({tm[p['team']]}) — {price(p):.1f}£ | فورم {p['form']} | نقاط {p['total_points']}")
    return "\n".join(lines)

def cmd_prices(d):
    tm = teams_map(d)
    risers = sorted(d["elements"], key=lambda p: p["transfers_in_event"] - p["transfers_out_event"], reverse=True)[:5]
    fallers = sorted(d["elements"], key=lambda p: p["transfers_in_event"] - p["transfers_out_event"])[:5]
    lines = ["📈 الأكثر شراءً (مرشحين للارتفاع):"]
    lines += [f"• {p['web_name']} ({tm[p['team']]}) {price(p):.1f}£" for p in risers]
    lines.append("\n📉 الأكثر بيعاً (مرشحين للنزول):")
    lines += [f"• {p['web_name']} ({tm[p['team']]}) {price(p):.1f}£" for p in fallers]
    return "\n".join(lines)

def cmd_top(d):
    tm = teams_map(d)
    top = sorted(d["elements"], key=lambda p: p["total_points"], reverse=True)[:10]
    lines = ["🏆 أعلى اللاعبين نقاطاً بالموسم:"]
    lines += [f"{i}. {p['web_name']} ({tm[p['team']]}) — {p['total_points']} نقطة | {price(p):.1f}£" for i, p in enumerate(top, 1)]
    return "\n".join(lines)

def cmd_xi(d):
    tm = teams_map(d); pool = sorted(available(d), key=score, reverse=True)
    need = {1: 1, 2: 4, 3: 4, 4: 2}; picked = []; budget = 100.0; club = {}
    for p in pool:
        pos = p["element_type"]
        if need.get(pos, 0) <= 0: continue
        if club.get(p["team"], 0) >= 3: continue
        if price(p) > budget - 4.0 * (sum(need.values()) - 1): continue
        picked.append(p); need[pos] -= 1; budget -= price(p); club[p["team"]] = club.get(p["team"], 0) + 1
        if sum(need.values()) == 0: break
    cap = max(picked, key=score)
    lines = ["⚽ تشكيلة مقترحة للجولة الجاية (4-4-2):"]
    for pos in (1, 2, 3, 4):
        names = ", ".join(f"{p['web_name']} ({tm[p['team']]})" + (" 👑" if p is cap else "") for p in picked if p["element_type"] == pos)
        lines.append(f"{POS[pos]}: {names}")
    lines.append(f"\n💰 التكلفة: {100-budget:.1f}£ | الكابتن: {cap['web_name']}")
    return "\n".join(lines)

def cmd_player(d, q):
    if not q: return "اكتب اسم اللاعب بعد الأمر، مثال: /player Haaland"
    tm = teams_map(d); q = q.lower()
    hits = [p for p in d["elements"] if q in p["web_name"].lower() or q in (p["first_name"] + " " + p["second_name"]).lower()][:5]
    if not hits: return "ما لقيت لاعب بهذا الاسم."
    lines = []
    for p in hits:
        lines.append(f"👤 {p['web_name']} ({tm[p['team']]}) — {POS[p['element_type']]}\nالسعر {price(p):.1f}£ | النقاط {p['total_points']} | فورم {p['form']} | أهداف {p['goals_scored']} | أسيست {p['assists']} | ملكية {p['selected_by_percent']}%")
    return "\n\n".join(lines)

HELP = """🤖 بوت فانتازي الدوري الإنجليزي
/deadline — موعد الديدلاين
/fixtures — مباريات الجولة الجاية
/captain — أفضل خيارات الكابتن
/xi — تشكيلة مقترحة
/prices — الأكثر شراءً وبيعاً
/top — أعلى اللاعبين نقاطاً
/player Haaland — بحث عن لاعب
/subscribe — تنبيه قبل الديدلاين
/unsubscribe — إيقاف التنبيه"""

def handle(chat_id, text):
    cmd, _, arg = text.strip().partition(" ")
    cmd = cmd.split("@")[0].lower()
    try:
        d = bootstrap()
        if cmd == "/subscribe":
            set_subscriber(chat_id, True)
            send(chat_id, "🔔 تم تفعيل تنبيه الديدلاين. بيوصلك تنبيه قبل الديدلاين بـ24 ساعة وقبل 3 ساعات.", keyboard=True); return
        if cmd == "/unsubscribe":
            set_subscriber(chat_id, False)
            send(chat_id, "تم إيقاف تنبيهات الديدلاين.", keyboard=True); return
        reply = {"/start": HELP, "/help": HELP, "/deadline": cmd_deadline(d),
                 "/fixtures": cmd_fixtures(d), "/captain": cmd_captain(d),
                 "/prices": cmd_prices(d), "/top": cmd_top(d), "/xi": cmd_xi(d),
                 "/player": cmd_player(d, arg.strip())}.get(cmd, HELP)
    except Exception as e:
        reply = f"صار خطأ مؤقت، جرّب بعد شوي. ({e})"
    send(chat_id, reply, keyboard=True)

def main():
    # token comes from env or the Secure Vault surrogate
    offset = 0
    print("Bot running...")
    while True:
        try:
            updates = get_json(tg_url("getUpdates") + f"?timeout=30&offset={offset}")
            for u in updates.get("result", []):
                offset = u["update_id"] + 1
                msg = u.get("message") or {}
                if msg.get("text"): handle(msg["chat"]["id"], msg["text"])
        except Exception as e:
            print("error:", e); time.sleep(5)

if __name__ == "__main__":
    main()
