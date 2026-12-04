# প্রোফাইল: ML (ট্যাবুলার) ও Data Pipeline

ট্যাবুলার মেশিন লার্নিং, Kaggle-ধরনের কম্পিটিশন ও data pipeline-এর নিয়ম। ডেটা বোঝা, EDA ও hypothesis-এর জন্য [profile-eda-hypothesis.md](./profile-eda-hypothesis.md)-ও লোড করো।

---

## ১. Native Checks (Layer A) ও Smoke Run (Layer C)

- `python -m ruff check .`, `python -m pytest` (প্রজেক্টে যা আছে)।
- Smoke run: ছোট sample-এ পুরো pipeline একবার (load → features → fit → predict), শেষে row count ও কলাম assert।

## ২. Split ও Leakage (High expected pain; Grill-এ লক)

- **Split কৌশল আগে ঠিক করো:** random, stratified, group (একই কৃষক, প্লট, জেলা, রোগী একদিকে) বা time-based (ভবিষ্যৎ দিয়ে অতীত প্রেডিক্ট নয়)।
- **সব preprocessing pipeline-এর ভেতরে:** imputer, scaler, encoder, target encoding, SMOTE, feature selection sklearn `Pipeline` বা `ColumnTransformer`-এ, যাতে CV-র প্রতি fold-এ শুধু train অংশে `fit` হয়।
- **Validation বা test ডেটায় কখনো `fit` বা `fit_transform` নয়;** শুধু fit-করা অবজেক্ট দিয়ে `transform`। ব্যতিক্রম: ইচ্ছাকৃত calibration বা early stopping-এ validation ব্যবহার, `current-spec.md`-এ লেখা থাকলে।
- **Test set একবারই, একদম শেষে।** মডেল, হাইপারপ্যারামিটার, threshold বাছাই validation বা CV দিয়ে।
- **Feature leakage:** id কলাম, target থেকে বানানো কলাম, ফলাফলের পরের তথ্য (post-outcome তারিখ) বাদ।
- **Seed:** `train_test_split`, `KFold(shuffle=True)`, মডেল: সবখানে নির্দিষ্ট `random_state`।

## ৩. Row ও Key Invariant

প্রতিটি `merge`, `join`, `filter` বা drop-এর আগে-পরে:
1. **Row count** লগ ও assert (উদ্দেশ্য ছাড়া বদলানো নিষেধ)।
2. **Key:** `merge(..., validate="one_to_one" | "many_to_one")`; `df[pk].is_unique`।
3. **No blowup / no corrupt values:** অনিচ্ছাকৃত many-to-many গুণ হয়নি; `inf` বা অপ্রত্যাশিত `NaN` ঢোকেনি।

## ৪. সৎ মেট্রিক

- মেট্রিক আগে ঠিক করো (imbalance থাকলে accuracy নয়; ROC-AUC, PR-AUC, F1, MAE ইত্যাদি)।
- Baseline (DummyClassifier/DummyRegressor বা সরল মডেল) এর সাথে তুলনা।
- একই CV ও মেট্রিকে `Baseline → New (exact delta)` ও fold standard deviation। পার্থক্য std-র ভেতরে হলে লেখো "প্রমাণিত উন্নতি নয়"।
- Train স্কোরকে চূড়ান্ত বলা নিষিদ্ধ; প্রতিটি সংখ্যার পাশে train / validation / test লেবেল।
- Provenance: ডেটা সোর্স, ভার্সন বা তারিখ, ফাইল hash; মেট্রিক কখনো অনুমান বা বানিয়ে নয়।

## ৫. Experiment লগ (let models experiment)

প্রতিটি run-এর config, seed, data hash, CV স্কিম ও মেট্রিক লগ করো (প্রজেক্টে থাকা টুল, যেমন CSV, MLflow)। হারানো run-ও রাখো; শুধু ভালোটা দেখানো নিষেধ।

## ৬. গেট যা নিজে ধরে

`ML_POTENTIAL_LEAKAGE` (test/holdout-এ fit; validation-এ preprocessing fit), `ML_FIT_BEFORE_SPLIT`, `ML_MISSING_SEED`, `DATA_MERGE_UNVALIDATED`, `DATA_COERCE_TO_ZERO`, `DATA_FILL_ZERO` (WARN), `DATA_DROPNA_ALL` (WARN), `ERROR_MASKING`, `PYTHON_MISSING_UTF8_ENCODING`। Notebook সেলও চেক হয়।

সীমা: ফাংশনের ভেতরে লুকানো leakage, target-derived feature, ভুল split কৌশল গেট ধরে না।

## ৭. মেশিন রিভিউ চেকলিস্ট

- [ ] Split কৌশল ডেটার গঠনের সাথে মেলে (group/time দরকার হলে random নয়)।
- [ ] কোনো feature-এ id, target বা ভবিষ্যতের তথ্য নেই।
- [ ] Preprocessing pipeline-এর ভেতরে; CV fold-এর বাইরে fit নেই।
- [ ] Threshold বা হাইপারপ্যারামিটার test set দেখে বাছা হয়নি।
- [ ] Baseline আছে; delta ও fold std রিপোর্ট হয়েছে।
- [ ] প্রতিটি merge-এ validate ও row count assert।
