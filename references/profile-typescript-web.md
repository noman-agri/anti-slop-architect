# প্রোফাইল: TypeScript / React / Web

TypeScript, React বা ওয়েব ফ্রন্টএন্ড/ফুল-স্ট্যাক প্রজেক্টের নিয়ম ও back pressure চেক।

---

## ১. Native Checks (Layer A)

প্রজেক্টের প্যাকেজ ম্যানেজার অনুযায়ী (যা কনফিগার করা আছে):
- **টাইপ চেক:** `npx tsc --noEmit`
- **লিন্টার:** `npx eslint .` (বা `npm run lint`)
- **টেস্ট:** `npx vitest run` / `npm test`
- **বিল্ড:** `npm run build`

## ২. Anti-Slop ও আর্কিটেকচার নিয়ম

1. **`any` নয়:** নতুন কোডে `: any`, `as any`, `<any>` নিষিদ্ধ। অজানা ডেটায় `unknown` + type guard বা schema validation (যেমন zod)।
2. **`useEffect` সীমানা:** প্রোডাক্ট কম্পোনেন্টে সরাসরি `useEffect` এড়াও; ডেটা ফেচিং বা স্টেট সিঙ্ক কাস্টম হুক বা ফ্রেমওয়ার্ক primitive-এ (`hook`/`framework`/`primitive` নামের ফাইলে)।
3. **লেয়ার বাউন্ডারি:** `client/` (বা `renderer/`) আর `server/` (বা `main/`)-এর মধ্যে সরাসরি import নিষিদ্ধ; শেয়ার্ড টাইপ শুধু `shared/`-এ।
4. **এরর লুকানো নয়:** খালি `catch {}` (ভেতরে শুধু কমেন্ট থাকলেও), `.catch(() => {})`, `setTimeout(..., 0)` দিয়ে রেন্ডার ঠিক করা নিষিদ্ধ।
5. **Suppression:** `// @ts-expect-error -- <কারণ, ৩+ শব্দ>`; `// eslint-disable-next-line <rule> -- <কারণ>`। blanket `eslint-disable` বা কারণ ছাড়া `@ts-ignore` গেট FAIL করে।
6. **টেস্ট:** `it.only`, `describe.skip`, `xit` নিষিদ্ধ; টেস্ট ফাইলে `expect` কমানো যাবে না।
7. **ক্লায়েন্ট-সাইড সিক্রেট নিষিদ্ধ:** স্ট্যাটিক বিল্ডে (`VITE_*`, `NEXT_PUBLIC_*`) প্রাইভেট API key নয়; সার্ভার বা প্রক্সি এন্ডপয়েন্ট ব্যবহার করো।

## ৩. রানটাইম ও UI যাচাই (Layer C; Horthy: agents test their own work)

- লোকাল ডেভ সার্ভার বা প্রিভিউ চালিয়ে ব্রাউজার, Playwright বা স্ক্রিনশট দিয়ে আসল রেন্ডার, কনসোল এরর ও নেটওয়ার্ক স্ট্যাটাস দেখো।
- বড় অ্যাপে কোন ইউজার ফ্লো কীভাবে যাচাই করতে হয়, তার ছোট **Feature Map** `docs/agents/current-spec.md`-এ রাখো।
- হ্যান্ড-অফে আগে ও পরের স্ক্রিনশট দাও (align visually)।

## ৪. গেট যা নিজে ধরে

`TS_EXPLICIT_ANY`, `TS_RAW_USE_EFFECT` (WARN), `ERROR_MASKING`, `WORKAROUND_HACK`, `LAYER_BOUNDARY`, `SUPPRESSION_WITHOUT_REASON`, `TEST_WEAKENING`, `SECRET_LEAK`, `CONFIG_CHANGE` (tsconfig, eslint, biome, package.json-এর lint/test স্ক্রিপ্ট)।

## ৫. মেশিন রিভিউ চেকলিস্ট

- [ ] লোডিং, খালি ও এরর অবস্থা UI-তে আছে।
- [ ] অ্যাক্সেসিবিলিটি: বাটনে লেবেল, কীবোর্ডে চলে।
- [ ] স্ক্রিনশট বা Playwright রান দিয়ে প্রধান ফ্লো যাচাই হয়েছে।
- [ ] কোনো প্রাইভেট key ক্লায়েন্ট বান্ডলে নেই।
