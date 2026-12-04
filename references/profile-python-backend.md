# প্রোফাইল: Python Backend / CLI

Python ব্যাকএন্ড, API সার্ভার, অটোমেশন বা CLI প্রজেক্টের নিয়ম ও back pressure চেক।

---

## ১. Native Checks (Layer A)

প্রজেক্টে থাকা টুল দিয়ে চালাও (অনুমতি ছাড়া নতুন টুল ইনস্টল নয়; না থাকলে NOT VERIFIED):
- **লিন্টার:** `python -m ruff check .`
- **টাইপ চেক:** `python -m pyright` বা `python -m mypy .`
- **টেস্ট:** `python -m pytest` (বা `python -m unittest discover`)
- **Layer C:** CLI হলে আসল ইনপুটে একবার চালাও; API হলে লোকাল সার্ভার চালিয়ে `curl` দিয়ে status code ও body দেখো।

## ২. Anti-Slop ও এরর-ইন্টিগ্রিটি নিয়ম

1. **এরর লুকানো নিষিদ্ধ:**
   - `except:` (bare), `except Exception: pass`, বা broad except থেকে `None`, `0`, `[]`, `{}` ফেরত দেওয়া নয়। নির্দিষ্ট exception ধরো, অথবা re-raise করো, অথবা স্পষ্ট error ফেরত দাও।
   - `warnings.filterwarnings("ignore")` নিষিদ্ধ।
2. **Windows ও UTF-8:**
   - টেক্সট মোডের প্রতিটি `open(...)`, `Path.read_text()`, `Path.write_text()`-এ `encoding="utf-8"` (বাইনারি মোড ছাড়া)।
   - কমান্ডে `PYTHONUTF8=1`; পাথের জন্য `pathlib.Path`। বাংলা টেক্সটে round-trip টেস্ট।
3. **নিরাপত্তা:**
   - SQL-এ f-string, `+` বা `.format` নয়; প্যারামিটারাইজড কুয়েরি।
   - শেলে `shell=True` ও স্ট্রিং জোড়া নয়; আর্গুমেন্ট লিস্ট।
   - সিক্রেট কোডে, লগে বা commit-এ নয়; environment variable। `.env` git-ignore করো, `.env.example` রাখো।
4. **জটিলতা:** ফাংশন ≤ 60 লাইন, nesting ≤ 4। পুরোনো লম্বা ফাংশনে ছোট এডিট হলে গেট WARN দেয়; রিফ্যাক্টর আলাদা টাস্কে।
5. **Suppression:** `# noqa: <code> -- <কারণ, ৩+ শব্দ>` ও `# type: ignore[<code>] -- <কারণ>`। blanket `# noqa` বা `# type: ignore` গেট FAIL করে।

## ৩. গেট যা নিজে ধরে

`ERROR_MASKING`, `PYTHON_MISSING_UTF8_ENCODING`, `SQL_INJECTION`, `SHELL_INJECTION`, `SECRET_LEAK`, `POSSIBLE_SECRET`, `ENV_FILE`, `FUNCTION_TOO_LONG`, `DEEP_NESTING`, `SUPPRESSION_WITHOUT_REASON`, `TEST_WEAKENING`, `TEST_NO_ASSERTION`, `TEST_DELETED`, `CONFIG_CHANGE`, `COMMENT_BLOAT`, `WORKAROUND_HACK`।

## ৪. মেশিন রিভিউ চেকলিস্ট

- [ ] প্রতিটি নতুন আচরণের টেস্ট আছে, শুধু happy path নয় (খালি ইনপুট, ভুল ইনপুট, বড় ইনপুট)।
- [ ] এরর মেসেজ ব্যবহারকারীকে কী করতে হবে বলে।
- [ ] বাইরের কল (HTTP, DB) timeout ও সীমিত retry সহ।
- [ ] লগে সিক্রেট বা ব্যক্তিগত তথ্য নেই।
