# প্রোফাইল: Deep Learning ও Transformer

PyTorch ট্রেনিং, transformer আর্কিটেকচার, LLM বা BERT fine-tune-এর নিয়ম। ডেটা ও split-এর জন্য [profile-ml-data.md](./profile-ml-data.md)-ও প্রযোজ্য।

---

## ১. Native Checks ও Smoke Run

- `python -m ruff check .`, `python -m pytest`।
- GPU না থাকলে tiny config-এ (ছোট মডেল, কয়েকটি ব্যাচ) CPU-তে পুরো train → eval একবার।

## ২. প্রথম (RED) টেস্টগুলো

1. **Shape:** dummy batch → প্রত্যাশিত output shape।
2. **এক ব্যাচে overfit:** ছোট একটি ব্যাচে কয়েকশো স্টেপে loss প্রায় শূন্যে নামে। না নামলে লুপ, loss বা লেবেলে বাগ।
3. **শুরুর loss:** C ক্লাসের classification-এ সুষম লজিটে loss ≈ ln(C)। অনেক বেশি হলে initialization বা লেবেলে সমস্যা।
4. **Gradient:** এক backward-এর পর প্রতিটি trainable প্যারামিটারের grad আছে এবং finite।
5. **Eval determinism:** `model.eval()` ও `torch.no_grad()`-এ একই ইনপুট দুবার → একই আউটপুট।

## ৩. Training Loop নিয়ম

- প্রতি স্টেপে `optimizer.zero_grad()`। Gradient accumulation ইচ্ছাকৃত হলে accumulation লজিক স্পষ্ট (প্রতি N স্টেপে zero_grad)।
- Train-এ `model.train()`; eval-এ `model.eval()` ও `torch.no_grad()` বা `torch.inference_mode()`।
- Loss-এর ইনপুট: `CrossEntropyLoss` → raw logits (softmax নয়); বাইনারি → `BCEWithLogitsLoss`; `BCELoss` শুধু probability-তে।
- লগে `loss.item()` বা `detach()`; গ্রাফ জমিয়ে মেমরি লিক নয়।
- Seed: `torch.manual_seed`, `numpy`, `random`, DataLoader worker seed।
- Normalization stats শুধু train থেকে। Checkpoint বাছাই validation দিয়ে, test দিয়ে নয়।
- fp16 mixed precision হলে `GradScaler`। NaN বা inf loss হলে থামো ও কারণ খোঁজো; চেপে যেও না।

## ৪. Transformer নির্দিষ্ট

- Attention স্কোর ÷ √d_k, অথবা `F.scaled_dot_product_attention` ব্যবহার করো।
- Softmax key ডাইমেনশনে (সাধারণত শেষ dim)।
- **Decoder বা causal LM-এ causal mask বাধ্যতামূলক।** টেস্ট: পজিশন t-এর পরের টোকেন বদলালে ≤ t পজিশনের আউটপুট বদলায় না।
- Padding mask দাও; pad টোকেনের লেবেল `-100`।
- Hugging Face causal LM-এ `labels=input_ids` দিলে মডেল নিজেই এক ঘর শিফট করে; নিজে আবার শিফট কোরো না।
- Tokenizer ও মডেল একই checkpoint থেকে। `max_length`-এ কত টেক্সট কাটা পড়ল রিপোর্ট করো। বাংলা টেক্সটে tokenizer coverage দেখো (unknown টোকেন, অস্বাভাবিক বেশি টুকরো)।
- Fine-tune: একই eval set-এ baseline (zero-shot বা আগের checkpoint) এর সাথে তুলনা।

## ৫. গেট যা নিজে ধরে

`DL_SOFTMAX_BEFORE_CE`, `DL_MISSING_ZERO_GRAD`, `DL_EVAL_GRAD`, `DL_EVAL_MODE`, `DL_UNSCALED_ATTENTION`, `DL_NO_CAUSAL_MASK` (causal, GPT বা autoregressive নামের ক্লাস/ফাংশনে mask ছাড়া self-attention; decoder নাম হলে শুধু যখন ফাইলে causal বা lm_head আছে, কারণ DETR বা MAE-এর decoder causal নয়), `DL_BCELOSS` (WARN), `DL_MISSING_SEED` (WARN)।

ইচ্ছাকৃত scaling ছাড়া attention (যেমন QK-norm মডেল বা GPT-Neo) গেট ধরবে; তখন `# anti-slop: allow DL_UNSCALED_ATTENTION -- <কারণ>` দাও।

সীমা: `einsum`-ভিত্তিক attention, ভুল softmax dim, padding mask না থাকা, label দুবার শিফট, list comprehension-এ লেখা eval লুপ গেট ধরে না। এগুলোর জন্য উপরের টেস্ট ও মেশিন রিভিউ।

## ৬. মেশিন রিভিউ চেকলিস্ট

- [ ] এক ব্যাচে overfit ও শুরুর loss টেস্ট আছে এবং পাস করে।
- [ ] Causal mask টেস্ট আছে (decoder হলে)।
- [ ] Eval-এ dropout বন্ধ ও gradient বন্ধ।
- [ ] Loss-এর ইনপুট (logits বনাম probability) সঠিক।
- [ ] Checkpoint ও early stopping validation দিয়ে, test দিয়ে নয়।
- [ ] রিপোর্ট করা মেট্রিক কোন split-এর, স্পষ্ট লেখা।
