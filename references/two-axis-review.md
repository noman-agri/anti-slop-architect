# Machine Review ও Hand-off (Phase 5)

এই স্কিলে মানুষের লাইন-ধরে কোড রিভিউর জায়গায় মেশিন রিভিউ। এজেন্ট রিভিউয়ারও ভুল বা বানানো ফাইন্ডিং দিতে পারে, আর লেখক মডেলের অন্ধ জায়গা একই মডেলেরও থাকে। তাই দুটি নিয়ম:

- প্রমাণ ছাড়া কোনো ফাইন্ডিং কাজ আটকায় না।
- প্রমাণ ছাড়া "সব ঠিক আছে" দাবিও গ্রহণযোগ্য নয়।

---

## ১. রিভিউয়ার সেটআপ

| কাজের ধরন | রিভিউয়ার |
| :--- | :--- |
| Low | লাগে না; গেট ও native চেকই যথেষ্ট |
| Normal | ১ জন: Axis A + B + C |
| High | ২ জন স্বাধীন: Reviewer 1 = Axis A + C, Reviewer 2 = Axis B + adversarial (ভাঙার চেষ্টা) |

- আলাদা এজেন্ট বা সেশন, ফ্রেশ কনটেক্সট। সম্ভব হলে লেখক থেকে ভিন্ন মডেল পরিবার (Claude ↔ Gemini ↔ Codex)।
- রিভিউয়ার কোড এডিট করবে না; পড়বে, কমান্ড ও টেস্ট চালাবে।
- আলাদা রিভিউয়ার চালানোর উপায় না থাকলে লেখক এজেন্ট নিজে চেকলিস্ট ধরে রিভিউ করবে এবং রিপোর্টে লিখবে "স্বাধীন রিভিউয়ার ছিল না"।

## ২. ইনপুট প্যাকেট

- `git diff` (CI হলে `--base`-এর diff)
- `docs/agents/current-spec.md` ও `docs/agents/glossary.md`
- প্রযোজ্য প্রোফাইলের "মেশিন রিভিউ চেকলিস্ট"
- গেটের আউটপুট: `--format json`
- টেস্ট ও লিন্ট চালানোর কমান্ড

লেখক এজেন্টের নিজের ব্যাখ্যা বা সারাংশ দেবে না; রিভিউয়ার কোড আর স্পেক থেকে নিজে বুঝবে।

---

## ৩. তিনটি অক্ষ

### Axis A: Standards ও Anti-Slop
- [ ] শুধু টাস্কের জন্য দরকারি লাইন বদলেছে; অপ্রাসঙ্গিক ফরম্যাটিং বা রিফ্যাক্টর নেই।
- [ ] এরর লুকানো নেই: `except: pass`, broad except থেকে খালি মান, `catch {}`, global warning চাপা।
- [ ] টেস্ট দুর্বল হয়নি: skip, xfail, `.only`, `assert True`, assert কমানো, টেস্ট মোছা, hardcode উত্তর।
- [ ] নিরাপত্তা: সিক্রেট নেই; SQL বা শেল কমান্ড স্ট্রিং জুড়ে বানানো নয়।
- [ ] প্রতিটি ALLOWED ফাইন্ডিং ও `GATE_OPTIONS_RELAXED` অপশনের কারণ যুক্তিসঙ্গত।
- [ ] কমেন্ট বা অযাচিত `.md` ফাইল বাড়েনি; কমেন্ট শুধু "কেন" বলে।

### Axis B: Spec ও Intent
- [ ] `current-spec.md`-এর প্রতিটি acceptance criterion পূরণ হয়েছে এবং তার টেস্ট আছে ও পাস করে।
- [ ] কোডের নাম `glossary.md`-এর শব্দের সাথে মেলে।
- [ ] লক করা ইন্টারফেস (API, স্কিমা, eval প্রোটোকল) চুপচাপ বদলায়নি।
- [ ] নতুন shallow wrapper বা ভবিষ্যতে বদলানো-কঠিন হ্যাক যোগ হয়নি।

### Axis C: ডোমেইন
- [ ] প্রযোজ্য প্রোফাইলের "মেশিন রিভিউ চেকলিস্ট" (ML, DL, vision, RAG, EDA/hypothesis, backend, web)।

---

## ৪. ফাইন্ডিং ফরম্যাট

| id | severity | file:line | দাবি | ব্যর্থতার পরিস্থিতি | প্রমাণ কমান্ড | প্রত্যাশিত বনাম পাওয়া |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| R1 | blocker / major / minor | `src/x.py:42` | ... | কোন ইনপুটে কী ভুল হয় | `python -m pytest tests/test_x.py::test_case` | ... |

## ৫. যাচাই ও লুপ

1. মূল এজেন্ট প্রতিটি প্রমাণ কমান্ড চালায় এবং লেবেল দেয়:
   - **CONFIRMED:** প্রমাণ চালালে সমস্যা দেখা যায়।
   - **REJECTED:** প্রমাণ চালালে সমস্যা দেখা যায় না (আউটপুটসহ কারণ)।
   - **UNVERIFIED:** প্রমাণ চালানো যায়নি; হ্যান্ড-অফে তালিকায় যায়।
2. CONFIRMED blocker বা major → Phase 3–4-এ ঠিক করো → একই রিভিউয়ার শুধু ওই ফাইন্ডিং আবার যাচাই করে।
3. দুই রিভিউয়ার একমত না হলে ভোট নয়; প্রমাণ চালাও। চালানো না গেলে UNVERIFIED।
4. সর্বোচ্চ ২ রাউন্ড রিভিউ। তারপরও CONFIRMED blocker থাকলে থামো ও রিপোর্ট করো।

## ৬. রিভিউয়ার প্রম্পট (যেকোনো মডেলে কপি করা যায়)

```text
You are an independent code reviewer. Do not edit files. You may read files and run commands.
Inputs: the diff, docs/agents/current-spec.md, docs/agents/glossary.md, the checklist below,
and the anti_slop_gate JSON output.
Review three axes: A) standards and anti-slop, B) spec and intent fidelity, C) domain checklist.
Report only problems you can demonstrate. For each finding give: id, severity
(blocker/major/minor), file:line, claim, failure scenario, a command or test that shows it,
and expected vs actual. If you cannot write a proof command, label the finding UNPROVEN.
Do not praise. Do not summarise the change. If you find nothing, say which checks you ran.
```

---

## ৭. Hand-off ফরম্যাট (Anti-Slop Manifesto)

প্রাপকের সময় বাঁচাও; বর্ণনা নয়, প্রমাণ:

1. **ফলাফল চোখে দেখার মতো করে:** টেবিল বা চার্ট (আগে → পরে মেট্রিক, পাস/ফেইল)।
2. **কী বদলেছে:** ফাইল ও মূল ফাংশন (লিংকসহ)।
3. **প্রমাণ:** প্রতিটি কমান্ড, exit code, টেস্ট সংখ্যা, গেটের status।
4. **মেশিন রিভিউ:** CONFIRMED / REJECTED / UNVERIFIED সংখ্যা ও মূল পয়েন্ট।
5. **ALLOWED ও relaxed অপশন:** প্রতিটির কারণ।
6. **NOT VERIFIED:** যা চালানো যায়নি (টুল নেই, ডেটা নেই, GPU নেই) এবং কেন।
