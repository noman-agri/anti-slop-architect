---
name: anti-slop-architect
description: >-
  Use when building a feature, fixing a bug, refactoring, or auditing AI-written code in Python,
  TypeScript, notebooks, machine learning, deep learning, transformers, computer vision, RAG, data
  understanding, EDA or hypothesis testing. Forces a shared design concept, test-first vertical slices,
  deterministic back pressure (linters, tests, anti_slop_gate.py) and evidence-based machine review in
  place of human code review. Built on Matt Pocock's software fundamentals, Dex Horthy's 12
  software-factory practices and Lauren Tan's trust pyramid.
---

# Anti-Slop Architect

এই স্কিল দুটি টকের মূল কথাকে কাজের নিয়মে বদলায়:

- **Matt Pocock, "Software Fundamentals Matter More Than Ever":** কোড সস্তা নয়; খারাপ কোডবেস AI-এর সুবিধা নষ্ট করে। তাই আগে শেয়ার্ড ডিজাইন কনসেপ্ট (Grill-Me), একই ভাষা (Ubiquitous Language), ঘন ঘন ফিডব্যাক ও TDD, Deep Modules। ইন্টারফেস মানুষের হাতে, ভেতরের ইমপ্লিমেন্টেশন এজেন্টের হাতে।
- **Dex Horthy, "12 Rules for a Software Factory That Doesn't Ship Slop":** সফটওয়্যার ফ্যাক্টরি মানে ভালো ইঞ্জিনিয়ারিং, শুধু build ধাপে এজেন্ট। Forward pressure কাজ শুরু করে; back pressure (টেস্ট, লিন্ট, এজেন্টিক রিভিউ) খারাপ আউটপুট ফেরত পাঠায়। মডেল নিজে থেকে কোডবেস ভালো রাখে না, তাই deterministic চেক লাগে।
- **Lauren Tan-এর trust pyramid:** ভুল ঠেকাও সবচেয়ে সস্তা স্তরে। আগে কোডবেস ও API ডিজাইন, তারপর স্ট্যাটিক চেক, তারপর রানটাইম যাচাই, সবশেষে prose নিয়ম।

| Horthy-র ১২টি নিয়ম | এই স্কিলে কোথায় |
| :--- | :--- |
| 1 Loops: forward + back pressure | Phase 4 |
| 2 Know your enemy | কোর চুক্তি ১, `--mode all` অডিট |
| 3 Plan before you build | Phase 1–2 |
| 4 Don't over-plan (expected pain) | কাজের ধরন টেবিল |
| 5 Align visually | Phase 5 হ্যান্ড-অফ |
| 6 Help agents test their work | Phase 4 Layer C |
| 7 Fight slop with deterministic tools | Phase 4 Layer A ও B |
| 8 Slop is a tool | Prototype মোড |
| 9 Let models experiment | Prototype মোড, ML experiment লগ |
| 10 Compound over time | Escalation-to-lint, `docs/agents/lessons.md` |
| 11 Unify your forge | সিদ্ধান্ত রিপোর `docs/agents/`-এ, চ্যাটে নয় |
| 12 You can't buy everything | প্রজেক্ট-নির্দিষ্ট লিন্ট রুল নিজে বানানো |

## কোর চুক্তি

1. **ঝুঁকি অনুযায়ী গভীরতা, কিন্তু মেশিন চেক সবসময়।** মডেল সময়ের সাথে কোড নষ্ট করে; তাই ছোট কাজেও Layer A ও B বাদ যায় না।
2. **প্রমাণ ছাড়া দাবি নেই।** "হয়ে গেছে" বা "পাস" বলার আগে কমান্ড, exit code ও আউটপুট দেখাও।
3. **কোড-রিভিউ মেশিনের।** ইউজার intent, ইন্টারফেস ও ফলাফল ঠিক করে; লাইন ধরে কোড রিভিউ করে স্বাধীন মেশিন রিভিউয়ার (Phase 5)। Horthy বলেন এজেন্ট রিভিউ একা যথেষ্ট নয়, তাই এখানে প্রতিটি ফাইন্ডিং চালিয়ে প্রমাণ করতে হয় এবং রিভিউয়ার আলাদা কনটেক্সটে চলে।
4. **চিট নিষিদ্ধ।** গেট বা টেস্ট পাস করাতে এগুলো চলবে না: কারণ ছাড়া `# noqa`, `# type: ignore`, `@ts-ignore`, `eslint-disable`; টেস্ট skip, `.only`, মুছে ফেলা বা assert কমানো; উত্তর hardcode; থ্রেশহোল্ড ঢিলা করা; গেট, লিন্ট বা CI কনফিগ বদলানো; কমান্ডের স্কোপ ছোট করা। গেট এর বেশিরভাগ নিজেই ধরে।
5. **ক্রস-মডেল (Gemini / Claude / Codex):** নিয়ম prose-এ নয়, এক্সিকিউটেবল গেটে। `templates/` থেকে pre-commit ও CI যোগ করলে যে মডেলই লিখুক, একই বাধা পাবে।
6. **অপরিবর্তনীয় কাজ** (ডেটা মোছা, প্রোডাকশন মাইগ্রেশন, publish, force push) ইউজারের স্পষ্ট অনুমতি ছাড়া নয়।

## গেট চালানো

`<SKILL_DIR>` মানে এই SKILL.md যে ফোল্ডারে আছে। Claude Code-এ `${CLAUDE_SKILL_DIR}`; Gemini, Antigravity বা Codex-এ পূর্ণ পাথ লেখো। `./scripts/...` লিখবে না, কারণ প্রজেক্ট ফোল্ডার থেকে ওই পাথে স্ক্রিপ্ট থাকে না।

```bash
python "<SKILL_DIR>/scripts/anti_slop_gate.py" --repo . --mode diff
```

| মোড | কী দেখে | কখন |
| :--- | :--- | :--- |
| `--mode diff` | HEAD-এর তুলনায় staged, unstaged ও নতুন (untracked) ফাইল | প্রতিটি পরিবর্তনের পর |
| `--mode staged` | commit-এ যা যাবে (index থেকে পড়ে) | pre-commit |
| `--mode diff --base origin/main` | ব্রাঞ্চের সব commit + বর্তমান কাজ | CI, PR |
| `--mode files --files a.py b.ts` | নির্দিষ্ট ফাইল পুরোটা | একক ফাইল যাচাই |
| `--mode all` | রিপোর সব ফাইল | অডিট |

- Exit code: `0` PASS, `1` FAIL, `2` টুল এরর, `3` কিছুই চেক হয়নি। শুধু `0` পাস; `2` ও `3` মানে NOT VERIFIED।
- Notebook (`.ipynb`)-এর কোড সেল চেক হয়; diff মোডে শুধু নতুন বা বদলানো সেল। অবস্থান আসে `file.ipynb#cell3:4` রূপে।
- `--mode all` অডিটে আগে থেকে থাকা লিন্ট, CI বা গেট কনফিগ `CONFIG_CHANGE` দেয় না; ওটা শুধু পরিবর্তনে।
- আসল false positive হলে লাইনে বা আগের লাইনে: `# anti-slop: allow RULE_ID -- কারণ, অন্তত তিন শব্দ`। ফাইন্ডিং তখন ALLOWED হয় এবং মেশিন রিভিউতে যাচাই হয়। `SECRET_LEAK`, `ENV_FILE`, `CONFIG_CHANGE`, `TEST_DELETED` কখনো allow হয় না।
- `--allow-config-change`, `--allow-test-delete`, `--allow-md` বা ঢিলা থ্রেশহোল্ড দিলে গেট `GATE_OPTIONS_RELAXED` দেখায়; হ্যান্ড-অফে কারণ লিখতে হবে।
- স্থায়ীভাবে চাপাতে: [pre-commit](./templates/pre-commit-config.yaml), [git hook](./templates/git-pre-commit.sh), [GitHub Actions](./templates/github-actions-anti-slop.yml)।

## কাজের ধরন ও গভীরতা (expected pain)

| ধরন | উদাহরণ | যা লাগবে |
| :--- | :--- | :--- |
| Low | typo, লেখা, লেবেল, লোকাল নাম | Grill: ডিফল্ট বলে এগোও; RED "প্রযোজ্য নয়" + কারণ; Layer A ও B; রিভিউয়ার লাগে না |
| Normal | ফিচার, বাগ ফিক্স, ছোট রিফ্যাক্টর | সব ফেজ, ছোট Grill, ১ জন মেশিন রিভিউয়ার |
| High | DB স্কিমা, পাবলিক API, auth, eval split বা মেট্রিক, মডেল/embedding/tokenizer বাছাই, ডেটা মোছা | পূর্ণ Grill + ইন্টারফেস লক, ২ জন স্বাধীন রিভিউয়ার (সম্ভব হলে ভিন্ন মডেল) |
| Research | data understanding, EDA, hypothesis | [profile-eda-hypothesis.md](./references/profile-eda-hypothesis.md)-এর ক্রম; TDD-এর জায়গায় data assertion ও pre-registration |
| Prototype | স্পাইক, দ্রুত পরীক্ষা ("slop is a tool") | `prototypes/` ফোল্ডার বা feature flag-এ, স্পষ্ট লেবেলসহ; গেট চলে; মূল কোডে আনার আগে Normal বা High প্রক্রিয়া |
| Audit | শুধু পড়া ও মূল্যায়ন | Phase 0 + `--mode all` + Phase 5; কোনো ফাইল এডিট নয় |
| Unattended | ইউজার উপস্থিত নেই | প্রশ্ন না করে সবচেয়ে যুক্তিসঙ্গত ব্যাখ্যা নাও, অনুমান `current-spec.md`-এ লেখো; High বা অপরিবর্তনীয় সিদ্ধান্তে প্রস্তুতি নিয়ে থামো |

---

## Phase 0: Context intake ও স্ট্যাক শনাক্ত

- প্রজেক্ট ফাইল দেখো (`package.json`, `tsconfig.json`, `pyproject.toml`, `requirements*.txt`, `.ipynb`, `git log`)। কোড দেখে যা জানা যায়, তা জিজ্ঞাসা কোরো না।
- `docs/agents/lessons.md` থাকলে আগে পড়ো: আগের ভুল আবার কোরো না।
- কাজ শুরুর আগে একবার গেট চালাও, যাতে আগে থেকে থাকা পরিবর্তন নিজের কাজের সাথে মিশে না যায়।
- প্রযোজ্য সব প্রোফাইল লোড করো:
  - TypeScript / React / Web: [profile-typescript-web.md](./references/profile-typescript-web.md)
  - Python backend / CLI: [profile-python-backend.md](./references/profile-python-backend.md)
  - ML, ট্যাবুলার ডেটা, data pipeline: [profile-ml-data.md](./references/profile-ml-data.md)
  - Deep learning, transformer, LLM fine-tune: [profile-dl-transformer.md](./references/profile-dl-transformer.md)
  - Computer vision: [profile-vision.md](./references/profile-vision.md)
  - RAG: [profile-rag.md](./references/profile-rag.md)
  - Data understanding, EDA, hypothesis: [profile-eda-hypothesis.md](./references/profile-eda-hypothesis.md)
- git, linter বা test runner না থাকলে অনুমতি ছাড়া ইনস্টল কোরো না; ওই অংশ NOT VERIFIED হিসেবে রিপোর্ট করো।

## Phase 1: Grill-Me ও শেয়ার্ড ডিজাইন কনসেপ্ট

বিস্তারিত: [grill-and-design.md](./references/grill-and-design.md)।

1. একবারে একটি প্রশ্ন, সাথে একটি **(Recommended)** উত্তর।
2. Expected pain = বদলানোর সম্ভাবনা × বদলানোর খরচ। High সিদ্ধান্ত আগে লক করো; Low সিদ্ধান্তে ডিফল্ট নাও।
3. ডোমেইনের মূল শব্দ (entity, state, event) একমত হয়ে `docs/agents/glossary.md`-এ লেখো।
4. High হলে ইন্টারফেস (পাবলিক API, স্কিমা, মডিউল বাউন্ডারি, eval প্রোটোকল) ইউজারের সাথে লক করো। ভেতরের কোড এজেন্টের।
5. শেষে এক প্যারায় শেয়ার্ড ডিজাইন কনসেপ্ট বলো। ইউজার মানলে Phase 2; Unattended হলে অনুমান লিখে এগোও।

## Phase 2: Spec, Vertical Slices ও Deep Modules

- Markdown শুধু `docs/agents/glossary.md`, `docs/agents/current-spec.md` ও `docs/agents/lessons.md`-এ। ইউজার অন্য ডক চাইলে `--allow-md`। `current-spec.md` প্রতি টাস্কে নতুন করে লেখো।
- Vertical slice মানে ইনপুট থেকে আউটপুট পর্যন্ত পাতলা কিন্তু পূর্ণ পথ। প্রতিটিতে acceptance criteria ও verification command।
- Deep module: ছোট ইন্টারফেস, ভেতরে অনেক কাজ। শুধু অন্য ফাংশন ডাকে এমন shallow wrapper নয়। ভুল ব্যবহার যেন টাইপ বা স্ট্রাকচারেই অসম্ভব হয়।
- Global বা shared mutable state এবং ইনপুট আর্গুমেন্ট mutate করা এড়াও। ফাংশনের ভেতরের লোকাল pandas বা torch in-place অপারেশন ঠিক আছে।
- টাস্কের বাইরের পুরোনো খারাপ উদাহরণ নিজে বদলিও না; `current-spec.md`-এ "পরের কাজ" হিসেবে লিখে ইউজারকে জানাও, কারণ এজেন্ট কাছের উদাহরণই কপি করে।

## Phase 3: Test-first (RED → GREEN → REFACTOR)

1. **RED:** acceptance criteria থেকে ফেইলিং টেস্ট লেখো, চালিয়ে ফেইল দেখাও (কমান্ড + আউটপুট)। এই ধাপে Phase 4 চালাবে না।
2. **GREEN:** ন্যূনতম আসল সমাধান। hardcode উত্তর, skip, `assert True`, `try/except: pass` নিষিদ্ধ।
3. **REFACTOR:** টেস্ট সবুজ রেখে ডুপ্লিকেশন কমাও; ফাংশন ≤ 60 লাইন, nesting ≤ 4।

| কাজ | প্রথম (RED) টেস্ট |
| :--- | :--- |
| বাগ | বাগটা পুনরুৎপাদন করে এমন regression test |
| রিফ্যাক্টর | characterization test: বর্তমান আচরণ আগে ধরে রাখো |
| ML | split ও leakage assertion, baseline স্কোর |
| DL | output shape টেস্ট, এক ব্যাচে overfit |
| Transformer | ভবিষ্যতের টোকেন বদলালে আগের আউটপুট বদলায় না (causal mask) |
| Vision | eval transform দুবার চালালে একই আউটপুট; train ও val-এ একই group নেই |
| RAG | ছোট eval set-এ recall@k থ্রেশহোল্ড |
| EDA / hypothesis | data assertion (key, unit, range) ও আগে লেখা hypothesis |
| ডক, কনফিগ, typo | RED "প্রযোজ্য নয়" + এক লাইনের কারণ |

## Phase 4: Back pressure ও self-fix loop

GREEN ও REFACTOR-এর পর তিনটি স্তর পরপর:

- **Layer A, native:** প্রোফাইলের linter, type checker ও টেস্ট, প্রজেক্টে যা আছে।
- **Layer B, anti-slop gate:** উপরের কমান্ড।
- **Layer C, এজেন্ট নিজে চালিয়ে দেখে:** CLI বা API চালাও (`curl`), UI হলে ব্রাউজার ও স্ক্রিনশট, ML/DL হলে smoke run ও eval script, RAG হলে eval set।

Self-fix নিয়ম:

- ব্যর্থ হলে stdout, stderr ও exit code পুরোটা পড়ে মূল কারণ ঠিক করো (pytest, tsc, eslint বেশিরভাগ এরর stdout-এ দেয়)।
- কোড বা এনভায়রনমেন্ট না বদলে একই কমান্ড আবার চালাবে না; টেস্টের স্কোপ ছোট করে কমান্ডও বদলাবে না।
- সর্বোচ্চ ৩ রাউন্ড। ৩য় বারেও ব্যর্থ হলে এডিট থামাও এবং হুবহু আউটপুট ও কী কী বাদ দেওয়া হয়েছে তা রিপোর্ট করো।
- **Escalation-to-lint:** একই ধরনের ভুল ২য় বার হলে `docs/agents/lessons.md`-এ লেখো এবং স্থায়ী deterministic চেক (লিন্ট রুল, গেট রুল বা টেস্ট) যোগ করো বা প্রস্তাব দাও।

## Phase 5: Machine review ও hand-off

প্রোটোকল: [two-axis-review.md](./references/two-axis-review.md)।

- রিভিউয়ার আলাদা এজেন্ট বা সেশনে, ফ্রেশ কনটেক্সটে চলে, কোড এডিট করে না; সম্ভব হলে লেখক থেকে ভিন্ন মডেল। Normal-এ ১ জন, High-এ ২ জন।
- ইনপুট: diff, `current-spec.md`, `glossary.md`, প্রোফাইলের চেকলিস্ট, গেটের JSON। লেখকের ব্যাখ্যা দেবে না।
- প্রতিটি ফাইন্ডিং-এ file:line, ব্যর্থতার পরিস্থিতি ও চালানো যায় এমন প্রমাণ। মূল এজেন্ট প্রমাণ চালিয়ে CONFIRMED, REJECTED বা UNVERIFIED দেয়। ভোট নয়, প্রমাণ।
- প্রজেক্ট বা গ্লোবাল `AGENTS.md` সাব-এজেন্ট নিষেধ করলে সেটাই মানো। তখন বা আলাদা রিভিউয়ার চালানোর উপায় না থাকলে নিজে চেকলিস্ট ধরে রিভিউ করো এবং লেখো "স্বাধীন রিভিউয়ার ছিল না"।

Hand-off (Anti-Slop Manifesto: প্রাপকের সময় বাঁচাও; লম্বা গল্প নয়):

1. ফলাফল চোখে দেখার মতো করে: টেবিল বা চার্ট (আগে → পরে মেট্রিক, পাস/ফেইল)।
2. পরিবর্তিত ফাইল ও মূল ফাংশন।
3. প্রমাণ: প্রতিটি কমান্ড, exit code, টেস্ট সংখ্যা, গেটের status।
4. মেশিন রিভিউ: CONFIRMED, REJECTED ও UNVERIFIED সংখ্যা ও মূল পয়েন্ট।
5. ALLOWED ফাইন্ডিং ও relaxed অপশন, কারণসহ।
6. NOT VERIFIED: যা চালানো যায়নি এবং কেন।
