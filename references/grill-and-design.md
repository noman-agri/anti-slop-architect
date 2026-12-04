# Grill-Me ও আর্কিটেকচার ডিজাইন প্রটোকল (Phase 1 ও 2)

Matt Pocock-এর মতে AI ভুল জিনিস বানালে সেটা বেশিরভাগ সময় requirements বোঝার ব্যর্থতা। তাই কোড বা প্ল্যানের আগে এজেন্ট ইউজারকে প্রশ্ন করে একটি **শেয়ার্ড ডিজাইন কনসেপ্ট** দাঁড় করায়। Dex Horthy-র expected pain ঠিক করে কতটা গভীরে প্রশ্ন করতে হবে।

---

## ১. Grill-Me ইন্টারভিউ নিয়ম

1. **আগে কোডবেস দেখো:** ফাইল, কনফিগ বা git history থেকে যা জানা যায়, তা জিজ্ঞাসা করবে না।
2. **একবারে একটি প্রশ্ন:** ৫–১০টি প্রশ্নের তালিকা নয়। ডিসিশন ট্রির বর্তমান শাখার সবচেয়ে গুরুত্বপূর্ণ প্রশ্ন আগে, সাথে একটি **(Recommended)** উত্তর ও এক লাইনের কারণ।
3. **নির্ভরতা:** একটি সিদ্ধান্ত পরেরটাকে বদলালে (ডেটা স্কিমা → API → UI; split → মেট্রিক → মডেল) আগে উপরেরটা লক করো।
4. **থামার শর্ত:** সব High শাখা লক, Medium শাখায় সিদ্ধান্ত বা ডিফল্ট আছে। তখন এক প্যারায় শেয়ার্ড ডিজাইন কনসেপ্ট বলো।
5. **Unattended:** প্রশ্ন না করে Recommended উত্তর নাও, প্রতিটি অনুমান `current-spec.md`-এর "অনুমান" অংশে লেখো। High ও অপরিবর্তনীয় সিদ্ধান্তে থামো।

---

## ২. Expected Pain ম্যাট্রিক্স

Expected Pain = সিদ্ধান্ত বদলানোর সম্ভাবনা × বদলানোর কষ্ট

| পরিবর্তনের ধরন | Expected Pain | করণীয় |
| :--- | :--- | :--- |
| ডেটাবেস স্কিমা, মাইগ্রেশন, পাবলিক API, auth, ডেটা মোছা | **High** | পূর্ণ Grill, ইন্টারফেস ইউজারের সাথে লক |
| ML: split কৌশল, CV, মূল মেট্রিক, target সংজ্ঞা, test set ব্যবহারের নিয়ম | **High** | পূর্ণ Grill; `current-spec.md`-এ লিখে লক |
| DL/RAG: base model, tokenizer, embedding model, chunking, eval set | **High** | পূর্ণ Grill; বদলালে index বা মডেল আবার বানাতে হয় |
| Hypothesis: প্রশ্ন, টেস্ট, alpha, correction পদ্ধতি | **High** | ফল দেখার আগে pre-register |
| মডিউল বাউন্ডারি, ডিরেক্টরি স্ট্রাকচার, error-handling নীতি | **Medium** | ছোট Grill; লিন্ট বা import-boundary রুলে লক |
| বাটনের রঙ, লেখা, লোকাল ভ্যারিয়েবল নাম, চার্টের রঙ | **Low** | আলোচনা ছাড়া ডিফল্ট নিয়ে এগোও |

---

## ৩. Allowlisted ডকুমেন্ট

গেট শুধু এই নতুন Markdown ফাইলগুলো মেনে নেয়: `docs/agents/glossary.md`, `docs/agents/current-spec.md`, `docs/agents/lessons.md`, রুটের `README.md` ও `SKILL.md`। ইউজার অন্য ডক চাইলে `--allow-md <path>` দাও।

### `docs/agents/glossary.md` (Ubiquitous Language)

```markdown
# Domain Glossary

| ডোমেইন শব্দ | সুনির্দিষ্ট অর্থ | কোডে প্রতীক বা টাইপ | নিষিদ্ধ সমার্থক শব্দ |
| :--- | :--- | :--- | :--- |
| যেমন: `Order` | পেমেন্ট-নিশ্চিত অর্ডার | `ConfirmedOrder` | `Cart`, `Booking` |
```

### `docs/agents/current-spec.md` (Vertical Slices ও Acceptance)

```markdown
# Current Spec: <সংক্ষিপ্ত শিরোনাম>

- **লক্ষ্য:** ...
- **লক্ষ্যের বাইরে:** ...
- **কাজের ধরন:** Low / Normal / High / Research / Prototype
- **লক করা সিদ্ধান্ত (expected pain সহ):** ...
- **অনুমান (Unattended হলে):** ...

## Vertical Slices
1. **Slice 1:** <ইনপুট → লজিক → আউটপুট>
   - **Acceptance Criteria:** ...
   - **RED টেস্ট:** ...

## Verification Commands
- Lint / typecheck: `...`
- Tests: `...`
- Anti-Slop Gate: `python "<SKILL_DIR>/scripts/anti_slop_gate.py" --repo . --mode diff`

## পরের কাজ (স্কোপের বাইরে পাওয়া সমস্যা)
- ...
```

### `docs/agents/lessons.md` (compound over time)

```markdown
| তারিখ | ভুল | কতবার | স্থায়ী চেক |
| :--- | :--- | :--- | :--- |
| 2026-12-05 | merge-এর পর সারি বেড়ে গিয়েছিল | 2 | গেট: DATA_MERGE_UNVALIDATED |
```

---

## ৪. Deep Modules ও ভুল-প্রতিরোধী API

- মডিউল শুধু অন্য ফাংশন পাস-থ্রু করলে (shallow wrapper) একত্র করো।
- ভুল ব্যবহার টাইপ বা স্ট্রাকচারেই অসম্ভব করো: raw `string` আইডির বদলে টাইপড আইডি, স্পষ্ট enum, validated config object।
- ডিরেক্টরির নামে কনটেক্সট রাখো (`client/`, `server/`, `shared/`, `domain/`; ML-এ `data/`, `features/`, `models/`, `eval/`)।
- ইন্টারফেস বদল (ফাংশন সিগনেচার, স্কিমা, CLI ফ্ল্যাগ) `glossary.md` ও `current-spec.md`-এ লেখো, যাতে পরের এজেন্ট একই ভাষা পায়।
