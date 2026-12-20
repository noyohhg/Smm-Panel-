# BEST SMM PANEL — Mini App + Reseller System (Phase 1 MVP)

এক সার্ভারেই সব: মেম্বার মিনি অ্যাপ, বট ওনার অ্যাডমিন প্যানেল, মাস্টার ওনার প্যানেল,
রিসেলার বট তৈরি, রিসেলার API, প্রোভাইডার সিংক। Python standard library only —
কোনো pip install লাগবে না। ডাটাবেস SQLite, প্রতিটা বটের ডাটা `botId` দিয়ে আলাদা।

## লোকালে চালানো
```bash
cd smm-panel
python3 server.py
# ব্রাউজারে খুলুন: http://localhost:8080
```
পোর্ট বদলাতে: `PORT=9000 python3 server.py`

উপরে **DEMO LOGIN** বার আছে — Member / Bot Owner / Master Owner বেছে নিলেই
সেই ভিউ দেখতে পারবেন। এটা শুধু টেস্টের জন্য; আসল বটে Telegram initData যাচাই হবে।

Demo ডাটা: মেইন বট (id 1), রিসেলার ডেমো বট (id 2), ডেমো মেম্বার ব্যালেন্স ৳500,
12টা ডেমো সার্ভিস, রিডিম কোড `WELCOME10` (৳10)।

## যা যা আছে (Phase 1)
- **মেম্বার মিনি অ্যাপ**: সবুজ গ্রেডিয়েন্ট হেডার, নিচে pill ট্যাব
  (ORDERS / REFER / HOME / FUNDS / SETTINGS), বাংলা UI, প্ল্যাটফর্ম ফিল্টার,
  ক্যাটাগরি/সার্ভিস সিলেক্ট, রেট/মিন-ম্যাক্স/গড় সময়, চার্জ হিসাব, অর্ডার,
  রেফার পেজ, বিকাশ/নগদ ফান্ড, রিডিম কোড, ব্যালেন্স ট্রান্সফার, সাপোর্ট টিকেট।
- **লোগো ম্যানেজার** ⭐: অ্যাডমিন প্যানেল → লোগো ম্যানেজার থেকে
  **প্যানেল লোগো, প্রতিটা ক্যাটাগরি/প্ল্যাটফর্ম লোগো, প্রতিটা সার্ভিসের লোগো**
  ইমেজ লিংক বসালেই সেট হয়ে যাবে। খালি রাখলে default আইকন দেখাবে।
- **অ্যাডমিন প্যানেল** (`/admin` বা `?view=admin`): গাঢ় ড্রয়ার মেনু, ড্যাশবোর্ড
  (লাভ/অর্ডার/ইউজার), সার্ভিস ম্যানেজার, প্রফিট মার্জিন % + প্রতি সার্ভিসে আলাদা দাম,
  ইউজার ম্যানেজ (ব্যালেন্স যোগ/কাটা, ব্যান), ডিপোজিট approve/reject,
  রিডিম কোড, ব্যানার, নোটিশ, রেফার সেটিংস, পেমেন্ট নাম্বার, থিম কালার, টিকেট রিপ্লাই।
- **Provider Sync**: অ্যাডমিন প্যানেলে প্রোভাইডারের API URL + Key বসিয়ে Sync
  চাপলেই standard SMM API v2 (`action=services`) থেকে সব সার্ভিস import/update হবে;
  প্রোভাইডার থেকে মুছে যাওয়া সার্ভিস off হয়ে যাবে। অর্ডার দিলে প্রোভাইডারে
  `action=add` যাবে (সেটআপ থাকলে)।
- **রিসেলার সিস্টেম**: মেম্বার Settings → রিসেলার API এক্সেস থেকে BotFather token
  দিলে (ফি ব্যালেন্স থেকে কাটবে) নতুন বট তৈরি হবে — সার্ভিস clone, আলাদা
  mini app লিংক `?bot=<id>`, webhook + মেনু বাটন automatic সেট (আসল token হলে)।
  Token সার্ভারে obfuscated/encrypted রাখা হয়, কখনো লগ হয় না।
- **রিসেলার API**: প্রতিটা মেম্বারের নিজের API URL + Key। `POST /api/v2`
  (`action=services|add|status|balance`) — standard SMM API আকারে।
- **মাস্টার ওনার**: সব বটের তালিকা, on/off, ডিলিট, মেয়াদ/রিনিউ (+৩০ দিন)।
- **Telegram webhook**: `POST /webhook/<botId>` — `/start` ওয়েলকাম (ছবি+বাটন+
  Open App, রেফারেল ট্র্যাকিং), `/admin` শুধু বট ওনারের জন্য।
- **টাকার নিরাপত্তা**: অর্ডারে ব্যালেন্স চেক+কাটা+অর্ডার এক transaction-এ;
  ডিপোজিট approve একবারই হয়; রিডিম/ট্রান্সফারও transactional।

## Environment Variables
| নাম | কাজ |
|---|---|
| `PORT` | সার্ভার পোর্ট (default 8080) |
| `PUBLIC_URL` | আসল ডোমেইন/লিংক, যেমন `https://panel.example.com` (webhook ও mini app লিংকের জন্য) |
| `SECRET_KEY` | token encryption-এর চাবি — production-এ অবশ্যই বদলাবেন |
| `MASTER_TG_ID` | মাস্টার ওনারের Telegram ID |
| `DB_PATH` | SQLite ফাইলের পথ (default `./data.db`) |

## Railway-তে Deploy
1. এই ফোল্ডারটা GitHub repo-তে তুলুন (data.db বাদে)।
2. Railway → New Project → Deploy from GitHub repo।
3. Variables-এ `PUBLIC_URL` (Railway দেওয়া ডোমেইন), `SECRET_KEY`, `MASTER_TG_ID` বসান।
4. ডাটা স্থায়ী রাখতে Volume যোগ করে mount path দিন, আর `DB_PATH=/data/data.db` সেট করুন।
5. BotFather-এ মেইন বটের মেনু বাটনে mini app URL বসান: `PUBLIC_URL/?bot=1`

## VPS-এ Deploy (Contabo ইত্যাদি)
```bash
sudo apt install -y python3
cd smm-panel
PUBLIC_URL=https://panel.example.com SECRET_KEY=... MASTER_TG_ID=... PORT=8080 python3 server.py
```
সামনে Nginx/Caddy দিয়ে HTTPS বসাবেন (Telegram mini app-এর জন্য HTTPS বাধ্যতামূলক)।

## Demo বনাম Real
- Demo: ডেমো লগইন, ডেমো সার্ভিস/ইউজার/ব্যালেন্স, পেমেন্ট নাম্বার placeholder।
- Real হতে হলে: আসল BotFather token দিয়ে রিসেলার/মেইন বট কানেক্ট,
  প্রোভাইডার API URL+Key সিংক, আসল বিকাশ/নগদ নাম্বার, `SECRET_KEY` বদল,
  HTTPS ডোমেইন।

## Phase 2-তে যা আসবে
অটো পেমেন্ট (SMS/Baniq), অর্ডার স্ট্যাটাস auto-check ও রিফান্ড/রিফিল,
লেভেল/VIP/XP আসল হিসাব, লিডারবোর্ড, ডেইলি বোনাস/লটারি, প্রিমিয়াম সাবস্ক্রিপশন,
ডলার এক্সচেঞ্জ, লাইভ স্ট্রিম সার্ভিস, ফোর্স জয়েন, অর্ডার/নিউজ চ্যানেল পোস্ট,
PostgreSQL (ইউজার অনেক বাড়লে), ডেমো লগইন বন্ধ করে শুধু Telegram auth।
