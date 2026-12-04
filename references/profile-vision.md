# প্রোফাইল: Computer Vision

ছবি classification, detection, segmentation (যেমন পাতার রোগ, ফসল, ড্রোন ছবি)। ট্রেনিং লুপের নিয়ম [profile-dl-transformer.md](./profile-dl-transformer.md)-এ।

---

## ১. Native Checks ও Smoke Run

- `python -m ruff check .`, `python -m pytest`।
- ৮–১৬টি ছবিতে পুরো pipeline (load → transform → model → metric) একবার।

## ২. ডেটা ও Split

- **Group leakage নেই:** একই গাছ বা পাতা, প্লট, মাঠ, রোগী, ভিডিওর ফ্রেম, একই দিনের ড্রোন ফ্লাইট train আর val/test দুদিকে যাবে না। `GroupKFold` বা `GroupShuffleSplit` দিয়ে group ধরে split করো।
- প্রায়-ডুপ্লিকেট ছবি (perceptual hash) split-এর আগে খোঁজো।
- Class imbalance থাকলে per-class মেট্রিক ও confusion matrix।

## ৩. Transform

- Augmentation শুধু train-এ। Val/test-এ deterministic resize, center-crop, normalize। TTA ইচ্ছাকৃত হলে `tta_` নামে আলাদা রাখো।
- Normalization: pretrained weights-এর mean/std (যেমন ImageNet) বা train থেকে হিসাব।
- রঙ: `cv2.imread` BGR দেয় → `cv2.cvtColor(img, cv2.COLOR_BGR2RGB)`; PIL RGB দেয়। Tensor `CHW`; মান 0–1 নাকি 0–255, assert করো।
- Detection/segmentation: geometric augmentation লেবেলেও (box, mask) প্রয়োগ; box ফরম্যাট (`xyxy` বা `xywh`) স্পষ্ট।

## ৪. চোখে দেখে যাচাই (align visually)

লেবেলসহ train ও val-এর একটি grid ছবি ফাইল হিসেবে সেভ করো এবং হ্যান্ড-অফে দেখাও। ভুল লেবেল, উল্টো রঙ বা ভুল crop দ্রুত ধরা পড়ে।

## ৫. প্রথম (RED) টেস্ট

- Eval transform একই ছবিতে দুবার চালালে হুবহু একই tensor।
- `set(train_groups) & set(val_groups) == set()`।
- Model input shape, dtype ও মানের সীমা।

## ৬. গেট যা নিজে ধরে

`VISION_RANDOM_AUG_IN_EVAL` (val/test/eval নামের transform-এ random augmentation), `VISION_BGR_ORDER` (RGB রূপান্তর ছাড়া `cv2.imread`), `DATA_RANDOM_SPLIT` (WARN)।

সীমা: group leakage, ভুল normalization, লেবেল-augmentation অমিল গেট ধরে না; উপরের টেস্ট ও মেশিন রিভিউ লাগবে।

## ৭. মেশিন রিভিউ চেকলিস্ট

- [ ] Split group ধরে; train ও val-এ একই উৎস নেই।
- [ ] Eval transform deterministic।
- [ ] রঙের ক্রম ও normalization pretrained মডেলের সাথে মেলে।
- [ ] Per-class মেট্রিক রিপোর্ট হয়েছে।
- [ ] Augmented ছবির grid দেখে লেবেল ঠিক আছে।
