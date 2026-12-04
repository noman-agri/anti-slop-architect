# প্রোফাইল: Data Understanding, EDA ও Hypothesis (research mode)

গবেষণা, পেপার, FAOSTAT-ধরনের secondary data বিশ্লেষণ ও notebook কাজের নিয়ম। এখানে TDD-এর জায়গায় data assertion ও pre-registration।

---

## ১. ক্রম

1. **প্রশ্ন:** কী জানতে চাই এবং কোন সিদ্ধান্তে কাজে লাগবে।
2. **Data understanding** (`current-spec.md`-এ data card):
   - উৎস, ভার্সন বা ডাউনলোডের তারিখ, লাইসেন্স, ফাইল hash।
   - এক সারি মানে কী (দেশ-বছর, প্লট-মৌসুম); primary key ইউনিক কি না।
   - প্রতিটি কলাম: অর্থ, ইউনিট, টাইপ, বৈধ সীমা।
   - Missing: কলামভিত্তিক হার ও প্যাটার্ন। Missing আর 0 আলাদা; উৎসের flag (যেমন FAOSTAT-এর estimated বা imputed) আলাদা কলামে রাখো।
   - ডুপ্লিকেট, অসম্ভব মান, সময়ের কভারেজ, ক্যাটাগরির বানান।
   - প্রতিটি filter, merge বা drop-এর আগে ও পরে row count লগ।
3. **EDA:** distribution, সম্পর্ক, গ্রুপ তুলনা। চার্ট ফাইল হিসেবে সেভ করো। Outlier: নিয়ম লিখে flag করো, কারণ ছাড়া মুছবে না, মুছলে with/without দুই ফলই দেখাও।
4. **Hypothesis তৈরি:** EDA-তে পাওয়া প্যাটার্ন hypothesis, ফল নয়।
5. **Pre-registration** (confirmatory ডেটা দেখার আগে, `current-spec.md`-এ): hypothesis, টেস্ট, alpha, effect size, correction পদ্ধতি, বাদ দেওয়ার নিয়ম।
6. **Confirmation:** আলাদা ডেটায় (আগে সরিয়ে রাখা অংশ, নতুন বছর); না পারলে সব টেস্টের পূর্ণ তালিকাসহ ফলকে "exploratory" লেবেল দাও।
7. **রিপোর্ট:** effect size ও confidence interval, p-value, মোট কয়টি টেস্ট চালানো হয়েছে, assumption চেক, সীমাবদ্ধতা। Correlation মানেই causation নয়।

## ২. টেস্ট বাছাই

- একই ইউনিটের আগে/পরে (paired) → `ttest_rel` বা `wilcoxon`। আলাদা গ্রুপ → `ttest_ind(equal_var=False)` (Welch) বা Mann-Whitney।
- Assumption: residual plot বা QQ plot; ছোট নমুনায় nonparametric বিকল্প।
- একাধিক টেস্ট → Holm বা Benjamini-Hochberg (`statsmodels.stats.multitest.multipletests`)।
- Panel বা time series (দেশ-বছর): সারিগুলো স্বাধীন নয়। Autocorrelation দেখো; fixed/mixed effects বা clustered standard error।
- P-hacking নিষিদ্ধ: ফল দেখে ডেটা বাদ, টেস্ট বদলানো, বা p < 0.05 না হওয়া পর্যন্ত ডেটা যোগ।

## ৩. প্রথম (RED) টেস্ট

- Data assertion টেস্ট: key ইউনিক, ইউনিট ও সীমা, প্রত্যাশিত row count, প্রত্যাশিত দেশ ও বছর।
- Pre-registered বিশ্লেষণ স্ক্রিপ্ট আগে লেখো; ডেটা যোগ করার আগে সেটা ফেইল করে বা খালি ফল দেয়।

## ৪. গেট যা নিজে ধরে

`STATS_NO_MULTIPLE_TEST_CORRECTION` (লুপে বারবার টেস্ট, correction নেই), `STATS_P_HACKING` (p-value দেখে লুপ), `STATS_UNPAIRED_TEST` (before/after ডেটায় unpaired টেস্ট), `DATA_COERCE_TO_ZERO`, `DATA_MERGE_UNVALIDATED`, `DATA_FILL_ZERO` (WARN), `DATA_DROPNA_ALL` (WARN), `ERROR_MASKING` (warning চাপা)। Notebook সেল চেক হয় (`file.ipynb#cellN:line`)।

সীমা: ম্যাজিক নম্বর দিয়ে outlier ছাঁটা, ভুল টেস্ট বাছাই, causal দাবি, panel ডেটায় স্বাধীনতা ধরে নেওয়া গেট ধরে না।

## ৫. মেশিন রিভিউ চেকলিস্ট

- [ ] Data card পূর্ণ; ইউনিট ও missing বনাম 0 স্পষ্ট।
- [ ] প্রতিটি filter বা merge-এ row count আছে।
- [ ] Hypothesis ও টেস্ট ফল দেখার আগে লেখা (pre-registration তারিখসহ)।
- [ ] চালানো সব টেস্টের সংখ্যা ও correction রিপোর্টে।
- [ ] Effect size ও CI আছে, শুধু p-value নয়।
- [ ] দাবির ভাষা ডেটার ক্ষমতার সাথে মেলে (association বনাম causation)।
