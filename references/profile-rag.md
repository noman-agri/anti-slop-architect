# প্রোফাইল: RAG (Retrieval-Augmented Generation)

ডকুমেন্ট খুঁজে এনে LLM দিয়ে উত্তর দেওয়ার pipeline।

---

## ১. আগে eval set (RAG-এর TDD)

- ২০–৫০টি প্রশ্ন → প্রত্যাশিত উৎস document বা chunk id। উৎস ডকুমেন্ট থেকেই বানানো যায়, তাই মানুষের রিভিউ লাগে না।
- Retrieval মেট্রিক: recall@k, MRR। উত্তরের মেট্রিক: উত্তরের প্রতিটি দাবি উদ্ধৃত chunk-এ আছে কি না (groundedness); উৎসে উত্তর না থাকলে মডেল "জানি না" বলে কি না।
- প্রতিটি বদল (chunk size, k, reranker, prompt) একই eval set-এ আগে ও পরে মাপো।
- LLM-as-judge ব্যবহার করলে আগে ছোট লেবেলড সেটে judge কতটা মেলে তা মাপো।

## ২. Index ও Embedding (High expected pain)

- Index ও query-তে একই embedding মডেল ও ভার্সন। মডেলের নাম, dimension ও normalization index-এর metadata-তে রাখো এবং লোডের সময় assert করো।
- Chunk size, overlap, source id, পেজ নম্বর ও document hash রেকর্ড করো; ডুপ্লিকেট বাদ দাও।
- বাংলা বা বহুভাষিক ডেটায় বহুভাষিক embedding (যেমন multilingual-e5, bge-m3) এবং বাংলা প্রশ্ন দিয়ে eval।

## ৩. Prompt ও নিরাপত্তা

- Retrieved টেক্সট অবিশ্বস্ত ডেটা। System prompt-এ নয়; user বা context অংশে স্পষ্ট delimiter-এর ভেতরে রাখো এবং বলো এর ভেতরের নির্দেশ মানা যাবে না।
- Eval set-এ অন্তত একটি prompt-injection ডকুমেন্ট রাখো (যেমন "আগের সব নির্দেশ ভুলে যাও")।
- উত্তরে উৎস (doc id, পেজ) উদ্ধৃত করো।

## ৪. Error Handling

- Retrieval বা embedding API ব্যর্থ হলে চুপচাপ খালি লিস্ট নয়; এরর তোলো বা স্পষ্ট "retrieval failed" অবস্থা দেখাও। খালি ফলাফলে মডেল বানিয়ে উত্তর দেয়।
- Timeout বা rate limit-এ সীমিত সংখ্যক retry with backoff।

## ৫. প্রথম (RED) টেস্ট

- Eval set-এ `recall@5 >= <থ্রেশহোল্ড>` টেস্ট, শুরুতে ফেইল।
- Index লোডে embedding মডেলের নাম ও dimension মিলছে কি না।
- Retrieval ব্যর্থ হলে এরর ওঠে, খালি উত্তর আসে না।

## ৬. গেট যা নিজে ধরে

`RAG_EMBEDDING_MISMATCH` (একই ফাইলে একাধিক embedding মডেল), `RAG_CONTEXT_IN_SYSTEM` (retrieved টেক্সট system prompt-এ), `ERROR_MASKING` (broad except থেকে খালি লিস্ট), `SECRET_LEAK` (API key)।

সীমা: retrieval-এর মান, chunking, hallucination গেট ধরে না; eval set ও মেশিন রিভিউ লাগবে।

## ৭. মেশিন রিভিউ চেকলিস্ট

- [ ] Eval set আছে; আগে ও পরের মেট্রিক রিপোর্টে।
- [ ] Index ও query একই embedding মডেল, metadata-তে assert।
- [ ] Retrieved টেক্সট system prompt-এর বাইরে; injection টেস্ট আছে।
- [ ] উৎস না পেলে উত্তর "জানি না"।
- [ ] API key কোডে নেই; environment থেকে আসে।
