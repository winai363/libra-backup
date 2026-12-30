
## 2026-07-10 — Distribution Monitor Dashboard

- บุ๋ยถามสถานะแผน Libra และขอ dashboard monitor; ตรวจ state จริงก่อนสร้าง:
  - แผน active = `Depth Loop — 5 เล่มฮีโร่ · เดือนนี้ทดลองช่องทางฟรีล้วน`, checkpoint `2026-07-31`
  - เงินจริง MTD จาก `/root/kdp/sales-sync-state.json` = `$6.77`; orders/downloads = `60`; KENP = `159`
  - Hero books: LIVE 5/5, KDP Select 5/5, A+ submitted 5/5
  - Pinterest manual progress = 2/4 done; เหลือ `adhd-workbook-german-adults`, `easy-taxes-self-employed-spain`
  - Category health ok, blocker 0, warning 26; KDP queue 0
- เพิ่ม monitor ใหม่:
  - API: `/api/distribution/monitor` (ผ่าน nginx คือ `/libra/api/distribution/monitor`)
  - HTML: `/distribution/monitor` (ผ่าน nginx คือ `/libra/distribution/monitor`)
- แก้ `distribution_report.py`:
  - `build_monitor(report, overview=None, category_health=None)` คำนวณ score/status/blockers/health/recommendation
  - `render_monitor_html(monitor)` แสดงหน้าอ่านครั้งเดียว: plan score, เงินจริง, orders/downloads, KENP, checkpoint, hero setup, Pinterest, blockers, system health, promo calendar
  - Blocker logic ตั้งใจนับเฉพาะสิ่งที่หยุดแผน hero distribution จริง; old `quality_failed` drafts ไม่ใช่ blocker ของแผนเดือน ก.ค.
- แก้ `app.py` เพิ่ม route monitor ทั้ง JSON และ HTML
- เพิ่ม tests ใน `tests/test_distribution_report.py`; RED fail ก่อนแก้เพราะยังไม่มี functions, GREEN ผ่านหลังแก้
- Verify:
  - `PYTHONPATH=. pytest tests/test_distribution_report.py tests/test_profit_tracker.py tests/test_feedback_loop.py tests/test_kdp_publish_confirmation.py -q` = 16 passed
  - `python3 -m py_compile app.py distribution_report.py tests/test_distribution_report.py` ผ่าน
  - restart `libra.service` แล้ว active
  - public `/libra/api/distribution/monitor` คืน `status=on_track`, `score=92`, `blockers.count=0`
  - public `/libra/distribution/monitor` มี `Libra Monitor`, `On track`, `$6.77`, `2/4 done`, `รอ checkpoint ก่อนซื้อ paid promo`

## 2026-07-10 — Actual vs Plan + KDP Auto Manager Agent

- บุ๋ยขอ Actual vs Plan แบบ bar chart และให้วาง role CFO/COO/CMO/KDP Strategist เพื่อคุม Libra KDP เป็นระบบ auto
- เพิ่ม target รอบเรียนรู้ถึง checkpoint `2026-07-31` ใน `distribution_report.py`:
  - Revenue royalties `$25.00`
  - Orders/downloads `120`
  - KENP `500`
  - Free downloads `100`
  - Pinterest `4/4`
  - Blockers `0`
- เพิ่ม `monitor["actual_vs_plan"]`:
  - `metrics` สำหรับ bar chart: Revenue, Orders/downloads, KENP, Free downloads, Hero LIVE, KDP Select, A+ submitted, Pinterest, Blockers
  - `roles` สำหรับ CFO/COO/CMO/KDP Strategist พร้อม status/verdict/target
- เพิ่ม `monitor["kdp_agent"]`:
  - name = `Libra KDP Auto Manager`
  - mode = `auto_advisor`
  - authority = read/diagnose/set targets/recommend only; no paid spend or KDP mutation without guard/approval
  - next actions ล่าสุด: อย่าเพิ่งซื้อ paid promo, เร่ง Pinterest ที่เหลือ, หลังแต่ละ free promo ให้เทียบ downloads/KENP/reviews/royalties กับ target
- ปรับ `/distribution/monitor` ให้แสดง:
  - Actual vs Plan bar chart
  - KDP Auto Manager Agent
  - CFO / COO / CMO / KDP Strategist role cards
- เพิ่ม endpoint `/api/kdp-agent` (public path `/libra/api/kdp-agent`) เพื่อดู agent state แยก
- เพิ่ม `scripts/kdp_auto_manager.py` เขียน `data/kdp-agent-state.json` แบบ read-only
- ตั้ง cron system-level ทุกวัน 10:05 หลัง distribution report:
  - `cd /root/libra && /usr/bin/python3 scripts/kdp_auto_manager.py >> /root/libra/logs/kdp-agent.log 2>&1`
- เพิ่ม `data/kdp-agent-state.json` เข้า `.gitignore` เพื่อไม่ให้ runtime state ทำ repo dirty ทุกวัน
- Verify:
  - RED tests fail ก่อนแก้เพราะไม่มี Actual vs Plan/agent/bar chart
  - `PYTHONPATH=. pytest tests/test_distribution_report.py tests/test_profit_tracker.py tests/test_feedback_loop.py tests/test_kdp_publish_confirmation.py -q` = 16 passed
  - `python3 -m py_compile app.py distribution_report.py tests/test_distribution_report.py scripts/kdp_auto_manager.py` ผ่าน
  - `python3 scripts/kdp_auto_manager.py` เขียน state สำเร็จ: `status=on_track score=92 blockers=0`
  - restart `libra.service` แล้ว active
  - public monitor มี `Actual vs Plan`, `bar-fill`, `$25.00`, CFO/COO/CMO/KDP Strategist และ `อย่าเพิ่งซื้อ paid promo`
  - public `/libra/api/kdp-agent` คืน JSON agent state

## 2026-07-10 — KDP Auto Manager daily operating loop

- บุ๋ยสั่ง “ต่อ” หลังเพิ่ม Actual vs Plan และ KDP Auto Manager
- เพิ่ม `action_queue` และ `decision_gates` ให้ `monitor["kdp_agent"]`:
  - CMO: `เร่ง Pinterest ที่เหลือให้ครบ 4/4`, due `ก่อน 2026-07-15`, status `due_now`
  - KDP Strategist: สรุปผลหลัง free promo windows, status `scheduled`
  - Paid promo gate = `closed` จนกว่าจะมี proof หลัง promo windows หรือถึง checkpoint
  - Amazon Ads gate = `closed` จนกว่า royalties/KENP/review signal ชี้ buyer intent จริง
  - Scale content gate = `open` สำหรับงานฟรี/manual ที่ไม่มี spend risk
- เพิ่ม `kdp_agent_digest(state)` ใน `distribution_report.py` เพื่อสร้างข้อความ Telegram digest จาก agent state
- ปรับ `scripts/kdp_auto_manager.py`:
  - เพิ่ม `--send`
  - เมื่อใส่ `--send` จะส่ง Telegram digest ด้วย `send_telegram()`
  - ยังเป็น read-only: ไม่ซื้อ paid promo, ไม่เปลี่ยนราคา, ไม่ publish, ไม่ mutate KDP
- อัปเดต cron system-level เป็น:
  - `5 10 * * * cd /root/libra && /usr/bin/python3 scripts/kdp_auto_manager.py --send >> /root/libra/logs/kdp-agent.log 2>&1`
- ปรับหน้า `/distribution/monitor` ให้แสดง `Action Queue` และ `Decision Gates`
- Verify:
  - RED tests fail ก่อนแก้เพราะไม่มี queue/gates/digest
  - `PYTHONPATH=. pytest tests/test_distribution_report.py tests/test_profit_tracker.py tests/test_feedback_loop.py tests/test_kdp_publish_confirmation.py -q` = 17 passed
  - `python3 -m py_compile app.py distribution_report.py tests/test_distribution_report.py scripts/kdp_auto_manager.py` ผ่าน
  - `python3 scripts/kdp_auto_manager.py --send` ได้ `sent=True`
  - restart `libra.service` แล้ว active
  - public monitor มี `Action Queue`, `Decision Gates`, `Paid promo gate`, `Amazon Ads gate`
  - public `/libra/api/kdp-agent` คืน `CMO due_now Paid promo gate closed`

## 2026-07-10 — Auto Free Growth Engine

- บุ๋ยขอให้ agent ตัดสินใจปล่อยฟรีหรือโพสต์ฟรีได้ก่อนสิ้นเดือนโดยใช้ข้อมูลจริง เพื่อ maximize revenue ใน timeline จำกัด
- ตรวจ official KDP rules แล้ว:
  - Free Book Promotion ใช้ได้สูงสุด 5 วันต่อ KDP Select 90-day term
  - ต้อง schedule ล่วงหน้าอย่างน้อย 1 วัน
  - ระหว่าง free promotion ไม่มี royalty
  - ในหนึ่ง term ใช้ Free Promo หรือ Countdown ได้อย่างใดอย่างหนึ่ง
- เพิ่ม `build_free_growth_engine(report, actual_vs_plan, blockers)` ใน `distribution_report.py`
  - blockers มี → hold
  - มี promo active/ใกล้เริ่มใน 5 วัน หรือ Pinterest/manual distribution ยังไม่ครบ → decision `free_post`
  - ไม่มี promo ใกล้เริ่ม + revenue/free-download progress behind + มีวันถึง checkpoint + มี hero LIVE/Select ไม่มี free_promo → decision `free_promo`
- เพิ่ม `free_growth_engine` เข้า `kdp_agent`
- ปรับ monitor HTML ให้แสดง `Free Growth Engine` ตาราง action/channel/reason/auto execute
- ปรับ digest ให้รวม Free Growth Engine decisions
- ปรับ `scripts/kdp_auto_manager.py`:
  - เพิ่ม `--execute-free-actions`
  - decision `free_post` จะบันทึก action log และส่งผ่าน digest/Telegram/reminder path
  - decision `free_promo` จะเรียก `scripts/free_promo_auto.py --force --only <slug> --start <tomorrow> --days <n>` เมื่อ guard เปิด
  - เขียน action log ที่ `data/kdp-agent-actions.jsonl`
- เพิ่ม `data/kdp-agent-actions.jsonl` เข้า `.gitignore`
- อัปเดต cron เป็น:
  - `5 10 * * * cd /root/libra && /usr/bin/python3 scripts/kdp_auto_manager.py --send --execute-free-actions >> /root/libra/logs/kdp-agent.log 2>&1`
- Verify:
  - RED tests fail ก่อนแก้เพราะไม่มี `free_growth_engine` และ `build_free_growth_engine`
  - `PYTHONPATH=. pytest tests/test_distribution_report.py tests/test_profit_tracker.py tests/test_feedback_loop.py tests/test_kdp_publish_confirmation.py -q` = 18 passed
  - `python3 -m py_compile app.py distribution_report.py tests/test_distribution_report.py scripts/kdp_auto_manager.py` ผ่าน
  - `python3 scripts/kdp_auto_manager.py --execute-free-actions` executed=1, action=`free_post`
  - `python3 scripts/kdp_auto_manager.py --send --execute-free-actions` sent=True, executed=1
  - restart `libra.service` active
  - public `/libra/api/kdp-agent` คืน `free_post True Pinterest/Reddit`
  - public `/libra/distribution/monitor` มี `Free Growth Engine`, `free_post`, `Auto execute`
- สถานะ decision ล่าสุด: ยังไม่ schedule free promo ใหม่ เพราะมี promo ใกล้เริ่ม 15 ก.ค. และ Pinterest/manual distribution ยังไม่ครบ; agent เลือก auto free_post เป็น action ที่เหมาะสุดตอนนี้

## 2026-07-10 — Pinterest completed 4/4 after Claude for Chrome posting

- บุ๋ยแจ้งว่าโพสต์ Pinterest เสร็จแล้วจาก Claude for Chrome
- อัปเดต `data/manual-task-state.json`:
  - completed เพิ่ม `adhd-workbook-german-adults`
  - completed เพิ่ม `easy-taxes-self-employed-spain`
  - last_updated = `2026-07-10`
  - note ระบุว่าเป็น user report จากการโพสต์ผ่าน Claude for Chrome
- Regenerate report/agent:
  - `python3 scripts/libra_distribution_report.py`
  - `python3 scripts/kdp_auto_manager.py`
- Verify:
  - `PYTHONPATH=. pytest tests/test_distribution_report.py tests/test_profit_tracker.py tests/test_feedback_loop.py tests/test_kdp_publish_confirmation.py -q` = 18 passed
  - `python3 -m py_compile distribution_report.py scripts/kdp_auto_manager.py scripts/libra_distribution_report.py` ผ่าน
  - restart `libra.service` แล้ว active
  - public `/libra/api/distribution/monitor` คืน score `100`, Pinterest `4/4 done`, CMO `on_plan`, blockers `0`
  - public `/libra/api/kdp-agent` คืน CMO `on_plan`, free_growth action `free_post`

## 2026-07-10 — Auto AI growth loop activated

- บุ๋ยอนุมัติให้เริ่มระบบ auto AI เพื่อเร่งยอด
- ตรวจ cron จริง:
  - 09:50 distribution report sends Telegram
  - 10:05 KDP Auto Manager runs `--send --execute-free-actions`
  - 11:05 free promo auto runs
  - 20:00 Reddit promo reminder runs
- Manual trigger ทันที:
  - `python3 scripts/kdp_auto_manager.py --send --execute-free-actions`
  - output: `kdp_auto_manager status=on_track score=100 blockers=0 send=True sent=True execute_free=True executed=1`
- Current free growth decision = `free_post True Pinterest/Reddit`
- No paid spend, no Amazon Ads, no unsafe KDP mutation. Free promo scheduling remains guarded and will only call `free_promo_auto.py` if data says no near promo + progress behind + eligible hero remains.
- Public `/libra/api/distribution/monitor` ล่าสุด: score `100`, Pinterest `4/4 done`, blockers `0`, free_growth `free_post True`
- Action log wrote latest runtime row to `data/kdp-agent-actions.jsonl`



## 2026-07-08 — Libra Distribution Dashboard + daily Telegram automation

- บุ๋ย approve ให้ทำตามแผน 100% automation เท่าที่ทำได้ และเตรียมส่วนที่ต้องทำผ่าน Claude for Chrome. เพิ่ม `distribution_report.py` เป็น source กลางของรายงาน distribution: แยกเงินจริง KDP royalties ออกจาก orders/free downloads ชัดเจน, อ่าน hero books, free promo windows, LovelyBooks flags, Reddit schedule, และสร้าง today actions.
- เพิ่มหน้าเว็บ/ไฟล์ให้ดูเอง: `/distribution` ใน Libra service, API `/api/distribution`, JSON `/root/libra/data/distribution-report.json`, HTML ดาวน์โหลดได้ที่ `/root/downloads/libra-distribution-dashboard.html`. หน้า HTML แสดงเงินจริง MTD, orders/downloads, free downloads เฉพาะ promo windows, KENP, LovelyBooks status, งานวันนี้ และกฎตัดสิน.
- เพิ่ม field กันสับสนใน `/api/dashboard/overview`: `real_mtd_royalties_usd`, `mtd_orders_all_types`, `mtd_kenp`, `money_warning`. ห้ามใช้ `revenue_30d_usd` เป็นเงินจริง เพราะยังเป็น estimate จาก units/free downloads; เงินจริงตอนนี้จาก state/log = `$2.06`, tracked orders/downloads = `32`, KENP = `25`.
- Automation: เพิ่ม `scripts/libra_distribution_report.py`; รันแล้วสร้าง report + Claude for Chrome guide ที่ `/root/downloads/kdp-pins/CLAUDE-CHROME-POSTING-GUIDE.md`; ส่ง Telegram ทดสอบสำเร็จ. ตั้ง cron system-level ทุกวัน `09:50` หลัง sales sync/promo report: `cd /root/libra && /usr/bin/python3 scripts/libra_distribution_report.py --send >> /root/libra/logs/distribution-report.log 2>&1`.
- Claude for Chrome handoff: guide สั่งให้โพสต์พินจาก `downloads/kdp-pins` เท่านั้น (ไม่ใช่ Etsy `pinterest-batch2`), วันละ 2-3 พิน, ใช้ caption จาก `CAPTIONS.txt`, ใส่ลิงก์ Amazon ให้ตรงเล่ม; LovelyBooks 25-26 ก.ค. ให้ตอบใน Leserunde และชวนโหลดฟรีจาก Amazon ห้ามส่งไฟล์เอง.
- Deploy/verify: `pytest tests/test_distribution_report.py tests/test_profit_tracker.py tests/test_feedback_loop.py tests/test_kdp_publish_confirmation.py -q` = 13 passed; `py_compile` ผ่าน; restart `libra.service` แล้ว active; curl `/distribution` HTTP 200 และ `/api/distribution` คืน `lovelybooks=ready`, `mtd_royalties_usd=2.06`, `mtd_kenp=25`. Telegram daily report ส่งจริงแล้ว 1 ครั้ง.
- ต่อรอบบุ๋ยบอกให้ล้างไฟล์ค้าง: ตรวจแล้ว `scripts/retry_set_price_adhd.sh` ไม่ใช่ขยะ แต่เป็น automation จำเป็นเพราะ `adhd-self-help-adults-es` ยังราคา `$5.99` และ cron 15:00 ต้อง retry จนกว่าจะลดเป็น `$2.99` โดยไม่ทำให้ royalty เหลือ 35%; commit แล้วพร้อม `bui_reminders.py` ที่แก้ path Pinterest เป็น `downloads/kdp-pins` และ handoff ล่าสุด. Verify `bash -n`, `py_compile`, targeted pytest ผ่าน; cron ยืนยันมี retry price / reminders / distribution report ครบ.

## 2026-07-08 — correction: อัปเดต LovelyBooks ใน strategy timeline + ระวัง dashboard revenue estimate

- บุ๋ยทักว่าข้อมูล LovelyBooks ในคำตอบยังเก่า ทั้งที่สำนักพิมพ์/ทีม LovelyBooks ตอบกลับมาแล้ว. ตรวจใหม่จาก actual source: `/root/lovelybooks/book_indexed.flag` = หน้านักเขียน WK Bui ขึ้นแล้ว, `/root/lovelybooks/leserunde_tool.flag` = `Aktion starten`, และ `/root/lovelybooks/shots/published.png` ถูกสร้าง 7 ก.ค. 16:12 แปลว่า Leserunde ohne Verlosung publish แล้ว.
- Root cause ของคำตอบเก่า: `/root/libra/data/strategy_timeline.json` ยังมี event stale ว่า "สมัคร LovelyBooks 12 ก.ค." และ `/root/memory.md` ยังบอก "รอทีมตอบ 13-15 ก.ค."; dashboard `/api/strategy` จึงพาให้สรุปผิดถ้าไม่เปิด lovelybooks flags/logs. แก้แล้ว: timeline เป็น done วันที่ 7 ก.ค. และ action ของบุ๋ยเปลี่ยนเป็นตอบคอมเมนต์/ชวนโหลดฟรี 25-26 ก.ค.; root memory อัปเดตว่าไม่รอตอบแล้ว.
- อ่าน Libra ใหม่ทั้งระบบ: `/api/strategy` summary = 41 live ebooks, 4 paperbacks submitted/live, MTD royalties $2.06, lifetime $4.12; roster actual ล่าสุด `/root/kdp/bookshelf-roster.json` fetched 14:07 = LIVE 45, orphan 0, duplicate 0. LovelyBooks ไม่ใช่งานค้างสมัครแล้ว.
- ระวังตัวเลข dashboard/profit: `/api/profit/portfolio` ยังแสดง estimated revenue 30d $71.12 เพราะคำนวณจาก units/free downloads บางส่วนเหมือน paid; source of truth เงินจริงต้องยึด `kdp_sales_sync` log `royalties=2.0638560641 USD` วันที่ 8 ก.ค. อย่ารายงาน $71.12 เป็นเงินจริง.

## 2026-07-08 — verify state + archive 3 junk drafts + commit FX fix (commit e3af667)

**บุ๋ยสั่ง "ลุยตามคำแนะนำ แต่เช็คให้ชัวร์ก่อน" → verify แล้วลงมือ:**
- **ตัวเลขยอดขายอ่านให้ถูก:** `kdp_sales_sync` log จะพิมพ์ `digitalOrders=115` แต่นั่นคือตัวนับ overview widget (คละแจกฟรี/ทุกตลาด) **ไม่ใช่เงิน**. เงินจริง = `totalRoyalties` = **$2.06 MTD ก.ค.**. per-title จริงมีแค่ 3 เล่ม (17+13+2 orders). อย่ารายงาน 115 เป็นยอดขาย.
- **Archive 3 DRAFT strays** ด้วย `kdp_unpublish.py` (อัปเดต TARGETS ให้ตรง roster ปัจจุบัน, action=archive ทุกตัว เพราะ draft ไม่มีปุ่ม Unpublish): Advanced Python orphan (B0H365SW7S) + italian dup (B0H3FJNK8Z) + mocktails dup (B0H38QFT5Z). ตัวจริง LIVE เก็บครบ. verify: roster ใหม่ DRAFT=0 orphan=0 dup=0, LIVE ยัง 41.
- **Commit FX fix ที่ค้าง** ใน `kdp_sales_sync.py` (session ก่อน 7ก.ค. เพิ่ม `FX_TO_USD`/`_to_usd` แต่ไม่ได้ commit) — กันรายได้ non-USD ถูกบันทึกเป็น $0 ใน winner_signals/profit_tracker.
- **🐛 แก้บั๊ก roster false-alarm (commit 03e2501):** "4 เล่ม UNPUBLISHED" **เป็นข้อมูลผิด** — badge จริงบน KDP คือ "Live With unpublished changes" (เล่มยัง LIVE ขายอยู่ แค่มี draft edit ค้างไม่ submit). `classify_status` เช็ค `"unpublish" in t` ก่อน `"live"` เลยตีผิด. แก้ให้เช็ค "live" ก่อน → roster ตอนนี้ LIVE 45, UNPUBLISHED 0, backfill live_status กลับถูก. **บทเรียน: อย่าเชื่อ label ที่ derive มา ตรวจ badge ดิบก่อน.**
- **⚠️ ค้าง (low prio):** 4 เล่มนั้นมี "unpublished changes" (Continue setup) = edit ค้างไม่ submit บน KDP — live version ขายปกติ ไม่กระทบรายได้ แต่ควรเคลียร์ (submit หรือ discard). น่าจะตกค้างจาก cover-v2 reupload 3ก.ค. ที่ save draft แต่ไม่ publish.
- **(ข) toolkit paid vs free:** digitalOrders ใน dashboard **รวมยอดแจกฟรี** (126 orders แต่ royalty รวม $2.28 = $0.018/order เป็นไปไม่ได้ถ้า paid หมด). toolkit $2.99@70%=~$1.98/เล่ม, royalty=$1.98 → **ขายจริง ~1 เล่ม**, ที่เหลือ ~16 = แจกฟรี. เดือนนี้ทั้งพอร์ตขายจริง ≈ 1 เล่ม + KENP 71 หน้า. endpoint promotions/freePromo ไม่มี (คืน HTML).
- **✅ security:** เพิ่ม `data/ebrolis_session.json` + `data/.lovely-profile/` เข้า .gitignore แล้ว (commit 8d2929d).

## 2026-07-08 (บ่าย) — เคลียร์ "unpublished changes" 4 เล่ม + full context review + แผน distribution

**เคลียร์ draft edit ค้าง (ผลจริง 1/4 — อย่ารายงานเกิน):** ใช้ `kdp_finish_publish.py <slug> [price]` (ไปหน้า pricing กด Publish ส่ง draft ค้าง).
- ✅ `deducciones-fiscales-autonomos-espana-2026` — republish สำเร็จ ขึ้น "Updates in review" (เล่มนี้เคยติด Passkey error ตอน submit)
- ❌ อีก 3 เล่ม (sleep-dutch, ai-productivity-homeoffice-de, cozy-romantasy) — ติด validation ในหน้า pricing ("Please complete this" 2 จุด = KDP Select/territory rights/ราคา primary market ไม่ stick ผ่าน automation React form). เล่มยัง LIVE ขายปกติ = cosmetic → **หยุด ไม่ไล่แก้บนเล่มที่ขายอยู่** (ค่า cosmetic ต่ำ เสี่ยงสูง + เดือนนี้ตั้งใจแตะน้อย)
- **🐛 แก้ 2 บั๊กใน kdp_finish_publish (commit ล่าสุด):** (1) hardcode ราคา $2.99 → เพิ่ม arg `[price]` (homeoffice-de=$4.99 เกือบโดนลดราคา!); (2) เช็ค error ด้วย exact text `"Please fix the highlighted error"` แต่จริงเป็น `"...error(s) to continue"` → match ไม่เจอ = **รายงาน SUCCESS ปลอม**. แก้เป็น substring. **บทเรียน: tool บอก success ต้องดูภาพจริงยืนยัน (เคยเชื่อ log แล้วผิด).**
- **ต้นตอ 3 เล่มที่เคลียร์ไม่ได้ = KDP "preorder was cancelled" state** (diagnostic 5 รอบ) → error 2 จุดไม่ผูกฟิลด์มาตรฐาน (ราคา/royalty/territory ครบหมด). ทำ auto ไม่คุ้ม/เสี่ยงบนเล่มที่ขายอยู่ → **หยุด รายงานบุ๋ย** (แก้มือ 2 นาที/เล่ม ถ้าอยากเรียบ). อย่าเสียเวลาไล่แก้อีกถ้าไม่มีคำสั่ง.

**8ก.ค. — 30-Day Turnaround (จาก Antigravity) เริ่ม auto: review-link + free-book posts:**
- **Verdict แผน 4 ข้อ:** #1 สุมไฟฟรี ✅ทำ · #2 ลิงก์รีวิวท้ายเล่ม ✅ROI สูงสุด (แก้ URL→per-marketplace) · #3 KENP page-flip ⚠️ข้าม (รายได้จิ๋ว+Amazon จับ manipulation+ต้องเล่มใหม่) · #4 A+ ไส้ใน ✅รอ A+ รอบแรกเคลียร์ ~14ก.ค.
- **#2 สร้าง `scripts/add_review_link.py`** — inject ลิงก์ create-review **per-marketplace + localized CTA** (EN→.com, ES→.es, DE→.de ฯลฯ; ลิงก์ .com ตายสำหรับ 88% แคตตาล็อก) ลงหลัง heading รีวิวใน ebook.md + rebuild EPUB. **ทำ+verify แล้ว 10 เล่ม** (ฮีโร่ ES/DE + อังกฤษ) local — ลิงก์ฝังใน EPUB จริง. ⚠️ **ASIN รู้หลัง publish → tool นี้ต้องรัน post-publish** (template แก้ไม่ได้เพราะ write time ยังไม่มี ASIN).
- **🔴 Re-upload ติด blocker:** `kdp_upload.py <slug> --update` (arg: slug ก่อน flag) → `require_quality_gate` เช็ค **paperback PDF content (หน้า/ตัวอักษร) เสมอ** แม้อัปแค่ ebook; easy-taxes มี paperback.pdf พัง (1หน้า/0char) เลยบล็อก. **ยังไม่ re-upload เล่มไหนขึ้น KDP** (live ไม่โดนแตะ). Proper fix (follow-up): ให้ `validate_book` ข้าม paperback CONTENT checks เมื่อ require_pdf=False หรือ regen paperback PDFs. **อย่า hack gate รีบๆ.** revert การแก้ gate ที่ไม่สำเร็จแล้ว.
- **#1 `/root/downloads/kdp-freebook-posts.md`** — โพสต์ r/FreeEBOOKS+FB สำหรับเล่มอังกฤษที่ฟรีอยู่: freelance-designers (ถึง10ก.ค.), workflows-professionals (ถึง9ก.ค.), anxiety-men-40 (9-11). **งานบุ๋ยโพสต์เอง** (server IP โดนบล็อก).

**8ก.ค. — Pinterest workflow: บุ๋ยเลือกใช้ Claude for Chrome (client-side) โพสต์พิน KDP:**
- กฎ "Pinterest อัพมือเท่านั้น" = ห้าม **server automation** (session ใหม่+IP บอท = แบน). แต่ **Claude for Chrome (รันในเบราว์เซอร์บุ๋ยที่ login จริง) OK** — เสี่ยงต่ำ. ผม (server) สั่ง Chrome บุ๋ยไม่ได้ = เตรียม prompt ให้บุ๋ยวางเอง.
- ⚠️ พินหนังสือ KDP จริงอยู่ `/root/downloads/kdp-pins/` (15 พิน 5 เล่ม + CAPTIONS.txt) — **ไม่ใช่** `pinterest-batch2` (นั่น Etsy!). เตรียม `kdp-pins/PIN-QUEUE-claude-chrome.md` (2 รอบ: workbook วันนี้ / focus พรุ่งนี้). ลิงก์: workbook=B0H6VB1SDX, focus=B0H6V4RNJ2.
- ทางถาวร auto จริง = Pinterest API (ยังติด "Trial access pending" — เช็คว่าปลดล็อกยังถ้าบุ๋ยอยากให้ผมทำเองทั้งหมด).

**8ก.ค. (เย็น) — Option 1: ตั้งวันแจกฟรีเล่มฮีโร่คู่ตัวขยายฟรี (บุ๋ยเลือก):**
- แผน free-only เดิม = "holding pattern": เล่มฮีโร่ 4 เล่ม status `Planned-HOLD` (รอ paid stack ที่เลื่อนไป checkpoint) → ก.ค. ไม่มีข้อมูลเล่มฮีโร่. บุ๋ยเลือกจับคู่กับตัวขยาย**ฟรี**ที่มี.
- **เพิ่ม `--start/--days/--force` ใน `free_promo_auto.py`** (เดิมตั้งได้แค่ "พรุ่งนี้+3วัน"); datepicker รองรับวันอนาคต/ข้ามเดือนอยู่แล้ว. `--force`+`--only` ข้าม auto-filter (has_sales/min-age) สำหรับ manual scheduling เจตนา (safety check ในฟอร์มยังทำงาน). commit แล้ว.
- **ตั้งจริง verify แล้ว (ไม่ผูกเงิน):** workbook-es (adhd-adults-workbook-es) 15-19ก.ค. + focus-es (adhd-adults-focus-work-relationships-es) 22-26ก.ค. คู่ Pinterest; german (adhd-workbook-german-adults, เหลือ 2 วัน) 25-26ก.ค. คู่ LovelyBooks Leserunde. เก็บ promo เก่า german ไว้ใน `free_promo_history`.
- **taxes (easy-taxes) ไม่ตั้ง** — ไม่มีตัวขยายฟรี (ไม่ใช่ ADHD/ไม่มี LovelyBooks) + มียอดขายแล้ว; รอบุ๋ยทำ tax Pinterest pins หรือรอ checkpoint.
- ⚠️ **บุ๋ยต้องอัพ Pinterest batch2 ให้พินชี้ workbook-es โผล่ ~15-19ก.ค. และ focus-es ~22-26ก.ค.** (นี่คือตัวขยาย ถ้าไม่มีพิน = ฟรีเดี่ยว 2-7 โหลด). LovelyBooks 25-26 auto (watcher เตือนแล้ว).

**บุ๋ยสั่ง "ทำทุกข้อ" (ก/ข/ค/ง) — ผลจริง:**
- **(ก) เครื่องวัด:** ✅ Telegram watcher LovelyBooks (`/root/lovelybooks/check_book_indexed.py`+`check_leserunde_tool.py`) เดิมชี้ loom/.env (token 401 ตาย) → ชี้ `/root/libra/.env` (bot=Bui_libra_bot ใช้ได้) + var `TELEGRAM_CHAT_ID`; test ping เข้าแล้ว. royalty 35% ADHD lead ยังล็อค (2วันหลัง promo) — gate+cron retry จัดการ, flag ไว้. A+ 40 submitted 3ก.ค. เช็คจริง ~14ก.ค.
- **(ค) artifact แผน:** Artifact tool ถูกปิด (don't-ask mode) → เซฟ HTML ที่ `/root/downloads/libra-distribution-plan.html` (เปิดผ่าน FileBrowser). ครบ: สถานะจริง/รากปัญหา 3ชั้น+โครงสร้าง/แผน A+B/คำถามพอร์ต/กฎห้ามข้าม.
- **(ง) คำถามพอร์ต:** digital product ทั้งหมด (BuiBook ฿0/Etsy 0/KDP ~$4) ตัน distribution เหมือนกัน; ตัวทำเงินจริง=Shopee VDO เกาะไวรัล FB (สินค้า+ผู้ชมที่เดียวกัน). เสนอบุ๋ยคิด: ลงทุน distribution ให้ KDP (ES/DE) หรือถือ passive แล้วโยกโฟกัส — ตัดสินที่ checkpoint. **ยังไม่ทำเอง.**

## 2026-07-05 — รับช่วงต่อ lock ค้าง: feedback loop + cover title depth + paperback prep

- บุ๋ยให้ Codex ปลด lock เก่าของ Claude แล้วรับงาน `/root/libra` ต่อเอง; abort เฉพาะ coordination lock ไม่ล้าง diff.
- แก้ `feedback_loop.py` ให้ metric จาก KDP ที่เป็น `n/a`/blank/`None` ไม่ทำให้ analyze/record snapshot crash; `feedback_loop.py --all` ผ่านกับข้อมูลจริง.
- แก้ `cover_generator._fit()` กัน title ล้นลึกเกิน max_lines: เมื่อฟอนต์ถึงขั้นต่ำแล้วยังยาว จะ truncate บรรทัดสุดท้ายด้วย ellipsis แทนปล่อย block ชนส่วนอื่น.
- เพิ่ม CLI usage guard ใน `scripts/kdp_paperback_upload.py` เพื่อไม่ crash เมื่อรันผิดแบบไม่ใส่ slug.
- เพิ่ม test เฉพาะ `tests/test_feedback_loop.py` และ `tests/test_cover_generator.py`; verify `py_compile` ผ่าน, pytest ชุดสำคัญ 23 passed.

## 2026-07-03 (บ่าย) — A+ ครบ 40/40 + ปกใหม่ขึ้น KDP + Free Promo อัตโนมัติ ✅

**A+ Content ครบ 40/40 เล่ม** — บั๊กที่แก้ระหว่างทาง (จำไว้ ทุกตัวมี pattern ใช้ซ้ำ):
1. `_is_signin` เช็คเฉพาะ URL path — query หลัง login มีคำ "signin" ทำ false-fail ที่ kdp.amazon.com (ec5d521)
2. Add Image modal: คลิกปุ่มยืนยันไล่จาก**ตัวท้าย**ที่ visible (ตัวแรก = ปุ่ม Add ของ module picker ที่ซ่อนอยู่) + fail-loud ถ้า modal ไม่ปิด (7202933)
3. **HTML entity หลุด** (`l&#x27;ansia`) ใน bullets → html.unescape บังคับ (3de3610)
4. **คำเคลมสุขภาพโดน A+ filter**: "These keywords violate our community guidelines: prevenire" → `_CLAIM_WORDS` regex กรอง prevent/cure/treat/heal/remedy/diagnose ทุกภาษา EU ออกจาก bullets (29171b9)
5. ASIN เคย applied จากรอบ fail → modal "Override existing content?" ต้องกด Override
- Diagnostics ถาวร: validation fail → กด Fix content + dump invalid elements อัตโนมัติ
- 5 เล่ม submitted ก่อนแก้ entity (dutch/fr/it) — ถ้า Amazon reject ตอน moderation ให้ regen assets + resubmit (ตัว batch ข้าม status=submitted ต้องลบ stamp ก่อน)

**Cover v2 ขึ้น KDP:** regen 40/40 (variant hash = slug+title กันเล่มชื่อคล้ายโคลนกัน; ใช้ actual_live_title 4 เล่มที่เคยถูก rename) → `reupload_covers.py` (โหมด --cover แตะแค่ไฟล์ปก ไม่โดน SEO/tag) ทยอยอัป 31 เล่มก่อน อีก 9 เล่มรอ A+ เสร็จแล้วค่อยตาม

**Free Promo อัตโนมัติ (บุ๋ยอนุมัติ):** `scripts/free_promo_auto.py` + cron 11:05 — เกณฑ์: LIVE≥7วัน + Enrolled + ไม่มียอด + ยังไม่เคยโปรในเทอม → ตั้งแจกฟรี 3 วัน (เริ่มพรุ่งนี้), 3 เล่ม/วัน, stamp listing.json free_promo, แจ้ง Telegram. เล่มแรกสำเร็จจริง: adhd-workbook-german-adults 4-6 ก.ค. "Success! Your promotion was added"
- UI gotchas หน้า promotion-manager: radio default = Countdown Deal ต้องติ๊ก Free Book Promotion ก่อน; ช่องวันที่**พิมพ์ไม่ได้** (jQuery datepicker + เดือน/ปีเป็น dropdown) ต้องคลิกวันใน `#ui-datepicker-div`; end-date disabled จน start ถูกเลือก; ปุ่ม Save = `span.a-button#promotion-manager-freebook-save-changes` + `input.a-button-input` ข้างใน (ไม่ใช่ <button>), enabled = ไม่มี class a-button-disabled

## 2026-07-03 — ปิด 3 งานที่บุ๋ยอนุมัติ: Select ครบ + subtitle ครบ + A+ Content full-auto (commit 4384e82) ✅

จาก audit เมื่อวาน บุ๋ยสั่ง "1. Go 2. Go 3. Go with full auto 4. (Ads) ยังก่อน":
1. **KDP Select 39/39 เล่ม LIVE** — `scripts/kdp_enroll_batch.py` (4 เล่มติดชื่อ listing ไม่ตรงชื่อจริงบน KDP → scrape ชื่อจริงมาใช้ + เก็บ `actual_live_title` ใน listing.json; ⚠️ 4 เล่มนี้ (adhd-adults-focus…, ai-side-hustles…, prompt-engineering-remote…, ai-powered-productivity…) ถ้า reupload metadata จะ RENAME เล่มจริง — ต้องเช็คก่อน)
2. **Subtitle ใหม่ 12 เล่ม** (title+subtitle <200) — reupload ครบทุกเล่ม LIVE รวม micro-wellness-remote-parents-de ที่เคยติด In Review
3. **A+ Content full-auto** — ระบบใหม่ 3 ไฟล์: `aplus_assets.py` (แบนเนอร์ 970x600: ปก+headline ภาษาถิ่น+bullets จาก description), `aplus_upload.py` (Playwright ครบ 6 stage: login ต่างตลาดผ่าน .env+TOTP → สร้าง content → อัปรูปด้วย composed DragEvents ทะลุ shadow DOM → ASIN typeahead (พิมพ์ช้าๆ ให้ dropdown เด้ง→คลิก suggestion→ติ๊ก checkbox→Apply content) → submit มี **modal ยืนยันซ้อน ต้องคลิก "Submit for approval" ตัวที่ 2**), `scripts/aplus_batch.py` (idempotent, ข้ามเล่มที่ aplus.status=submitted)
   - Gotchas: draft A+ ไม่ persist ถ้าไม่ Save/Submit (navigate ทิ้ง = หาย, ไม่มีขยะซ้ำ); cookies ต่างตลาดเก็บที่ `kdp_session_aplus.json` (gitignored, ห้ามเขียนทับ kdp_session.json หลัก); status หลัง submit = "Submitted → Awaiting approval" (Amazon รีวิว ≤7 วันทำการ)
   - **cron ใหม่ 10:40 ทุกวัน**: assets --all-live + batch → เล่มใหม่ที่ขึ้น LIVE ได้ A+ อัตโนมัติ
   - POC easy-taxes-self-employed-spain + sober-mocktails-de (ตลาด DE) submit สำเร็จ verify จาก screenshot แล้ว; batch ที่เหลือ 37 เล่มรัน background (log: logs/aplus_batch_20260703.log)
4. Amazon Ads = HOLD ตามคำสั่งบุ๋ย รอดูผล 1-3

**Cover redesign v2 (commit 262dac7+7aa277b) — งานที่บุ๋ยสั่งเพิ่ม เสร็จแล้ว:**
วิจัยตลาด (agent: Kindlepreneur 20k study, cookbook Top-50 data 84% พื้นสว่าง/46% hero เดียว, Greenleaf/Miblart 2026, ปกขายดีจริง ES/DE/FR) → เข้ารหัสลง cover_generator.py:
- calm: พาสเทลซีด→สีอิ่มเข้ม 6 variant (teal/terracotta/sage/indigo/plum/ochre) + title ขาวหนา + ป้าย WORKBOOK/CUADERNO/CAHIER อัตโนมัติ (จับคำใน title)
- authority (ภาษีสเปน): สีทึบสถาบัน + accent เหลือง + **ป้ายปี 2026** (ดึงปีออกจาก title มาเป็น badge) + strap หลายภาษา (_guess_lang จาก title)
- seniors: ขาว + ตัวดำใหญ่มาก + แถบแดง (สไตล์ Stiftung Warentest) + strap SCHRITT FÜR SCHRITT
- photo/food: กลับหัวเลย์เอาต์ — ชื่อใหญ่บนแผงครีม + รูป hero เดียวล่าง (prompt บังคับ 1 subject พื้นสว่าง)
- subtitle บนปกตัดเหลือ ≤95 ตัวอักษร (_short_sub), แม็กซ์ 2 บรรทัด
- **แก้บั๊ก detect_genre**: title หนัก 3×, tie-break หมวดเฉพาะชนะหมวดกว้าง, เพิ่มคำ wellness ภาษาถิ่น (anxiété/ansiedad/slaap/schlaf), เอา format words (workbook/journal) ออกจาก creative — เคยทำ TDAH→business, sleep→food, senior→tech
- ผล: ปกใหม่ใช้กับ**เล่มใหม่อัตโนมัติ**; ปกเก่า 39 เล่มยังไม่ regen **รอบุ๋ยสั่ง** (มี regen_covers.py+reupload_covers.py พร้อม); รายงาน+เทียบก่อน-หลัง: /root/downloads/cover-redesign/รายงานปกใหม่-3กค2026.html
- Gotcha ที่เจอ: kdp.amazon.com signin แบบ recognized-account (ไม่มีช่อง email) + URL หลัง login มีคำ signin ใน query → _is_signin เช็คเฉพาะ path (commit ec5d521)

## 2026-07-02 — Audit ระบบเทียบมาตรฐาน KDP 2026 + แก้ 6 จุด (commit e8c31e6) 🔍

บุ๋ยสั่งตรวจว่า Libra สร้าง KDP ได้มาตรฐาน + เลือกหัวข้อขายได้ + SEO/กลยุทธ์ตรงหลัก 2026 ไหม. รีเสิร์ชกฎ 2026 จากแหล่ง official แล้วเทียบทั้งระบบ.

**ผ่านอยู่แล้ว:** AI disclosure ติ๊กถูกต้อง, cap 1 เล่ม/วัน (<3 ของ Amazon), keyword sanitizer ครบคำต้องห้าม, description HTML ใช้ tag ที่ KDP รองรับ, category ใช้ tree จริง 2,419 leaves + resolver, ราคา ebook clamp $2.99-9.99 (70%), learning loop ขายจริง→topic_scout ทำงาน, ADHD series ผูก series id + เข้า Select ครบ 3 เล่ม. Paperback ไม่เคยอัปขาย (PDF ใช้เป็นด่าน QA เท่านั้น) เลยไม่โดนกฎ royalty ใหม่ มิ.ย. 2025.

**แก้วันนี้ (root cause ขาย≈0 = ด่านวัดแค่ "ช่องว่าง" ไม่เคยวัด "มีคนซื้อจริง"):**
1. `market_intelligence.py` — demand rubric อิง BSR จริง (16-20=มี 3+ เล่มเทียบเคียง BSR<100k; ตลาดเล็กใช้เกณฑ์ครึ่งเดียว) + **DEMAND_MIN=8 hard gate ตัวที่ 3** (เดิมมีแค่ competition/lang_sat → เจอ blue ocean ที่ไม่มีปลา)
2. `topic_scout._opportunity_score` — บวกคะแนน expected_monthly_royalty (cap $50 → +10 แต้ม) ตามกฎ unit economics ของบุ๋ย
3. `auto-generate.sh` — **ปิด ungated fallback**: scout หา GO topic ไม่ได้ = ข้ามวัน (แจ้ง Telegram) ไม่ปล่อย writer เลือกหัวข้อเองแบบไร้ด่าน (ที่มาของเล่มเจนเนอริกอย่าง Advanced Python orphan) + retry writer ต้องส่ง $TOPIC_ARG เดิม
4. `metadata_polish.sanitize_keywords` — ลิมิต 50 ต่อ keyword นับเป็น **UTF-8 ไบต์** (ตัวมี accent = 2 ไบต์; เกิน = Amazon เมินทั้งช่อง) ตัดที่ word boundary
5. `quality_gate` — warning ใหม่ 2 ตัว: title+subtitle รวม >200 ตัวอักษร, keyword >50 ไบต์
6. Prompt writer + seo_optimizer — เพิ่มกฎ title+subtitle<200 รวม และ keyword ~45 ตัวอักษรสำหรับภาษามี accent

**แก้ข้อมูลจริง:** เขียน keyword ที่เกินไบต์ใหม่เป็นวลีสั้นธรรมชาติ 11 เล่ม (listing.json) → reupload metadata สำเร็จ **9/9 เล่ม LIVE** (ทดสอบ 1 + batch 8; อีก 2 เล่มไม่ LIVE ไฟล์แก้รอไว้แล้ว). เคลียร์ blocker ค้าง localized_taxonomy (senior-smartphone-french ขึ้น LIVE แล้ว 14:15, health ok blockers=0).

**ค้าง/ข้อเสนอต่อบุ๋ย:** (1) หนังสือ ~36 เล่ม LIVE ไม่ได้เข้า KDP Select เลย = ปิดประตู KU เอง — ควรเข้า Select 90 วันแรก (เล่มไม่ได้ขายที่อื่น exclusivity ไม่มีต้นทุน) มี kdp_enroll_v2.py พร้อม รอบุ๋ยอนุมัติ; (2) title+subtitle >200 ตัวอักษร 12 เล่ม LIVE — แก้ต้องเขียน subtitle ใหม่ (LLM) รออนุมัติ; (3) A+ Content ยังไม่ทำ (+5-12% conversion, ฟรี); (4) Amazon Ads ควรลองเฉพาะเล่มที่ขายแล้ว (easy-taxes-self-employed-spain) ~$5/วัน — ติดเพดาน ฿300/วัน ต้องบุ๋ยตัดสิน.

## 2026-07-02 — แก้เล่มภาษาอื่นล้มอัป KDP (localized categories → "Save and Continue" timeout) 🐞

**อาการ:** senior-smartphone-french (Guide Facile du Smartphone pour Seniors) fail อัป 2 รอบ (02:32, 06:32) — `Locator.click Timeout waiting for get_by_text("Save and Continue")` + category_health BLOCKER `localized_taxonomy`.
**สาเหตุ (root):** `gpt_fallback_writer.py` step3_write_listing (บรรทัด ~438) สั่ง GPT ทำ category paths "in the target language/marketplace" → เล่มฝรั่งเศสได้หมวดฝรั่งเศส ("Informatique et Internet > Outils et références", "Vie pratique > Guides pour seniors"). **KDP category picker เป็นอังกฤษล้วน** → uploader คลิกหมวดไม่เจอ → ค้างจนหมดเวลา. `category_resolver` แก้ไม่ได้ (จับคู่ leaf อังกฤษเท่านั้น; ฝรั่งเศส score<min → fallback คืนค่าเดิม). เล่มนี้ไม่มี seo-analysis.json = seo ไม่ adopt หมวดใหม่.
**แก้ (A) เล่มนี้:** set หมวดอังกฤษจริง 3 ตัว (Computers & Technology > Hardware > Mobile Devices / Tech Culture & Computer Literacy > General / > Reference — ทั้งหมดเป็น leaf จริงใน kdp_category_tree.json), clear kdp_error, status=ready. category_health_manager PASS (blockers 0, language_findings ว่าง, warnings 27→25).
**แก้ (B) กันซ้ำ:** `gpt_fallback_writer.py:438` เปลี่ยน prompt → บังคับ category paths **IN ENGLISH** (Amazon browse names) แม้เล่มเป็นภาษาอื่น ตรงกับ `_categories_rule` ใน seo_optimizer.py:90.
**ค้าง:** queue.txt ยังมี senior-smartphone-french; process_kdp_queue.sh (cron 02:30/06:30) จะอัปใหม่อัตโนมัติด้วยหมวดที่แก้ (daily new-title cap วันนี้ยังว่าง). เช็ค queue_log.txt ว่าขึ้น LIVE.

## 2026-07-01 — แก้ Libra ไม่โพส KDP (คิวว่าง + เล่มตกด่านลิงก์อ้างอิง)
**อาการ:** วันนี้ไม่มีเล่มขึ้น KDP. **สาเหตุ:** ระบบไม่ได้พัง — cron ครบ แต่ (1) queue.txt ว่าง (เล่ม 30 มิ.ย. ขึ้นสำเร็จหมดแล้ว) และ (2) เล่มที่ auto-generate สร้างตี 1 (guia-completa-modelo-130-autonomos-espana-2026) ตกด่าน quality_gate: "Only 7 valid reference URLs found; minimum is 8" — repair_links ตัด dead link (factuchat.es 404 = reference #2) ออก 1 อัน เหลือ 7/8 เลยไม่เข้าคิว.
**แก้ (A):** แทน reference #2 ด้วย https://www.declarando.es/modelo-130 (ทดสอบ 200 ด้วยวิธีเดียวกับ gate) → rebuild EPUB (pandoc cmd เดียวกับ repair_links._rebuild_epub) + force regen PDF (ลบ paperback.pdf เก่าก่อน ไม่งั้น API ตอบ "already exists") → quality_gate PASS → reset status=ready → เข้า queue.txt → รัน process_kdp_queue.sh → **Published สำเร็จ (kdp_book_id AHPMN3H21KVF8, $2.99)**.
**แก้ (B) กันซ้ำ:** gpt_fallback_writer.py ให้ research 12-15 sources + ใส่ references ≥10 (buffer เผื่อ dead-link โดนตัด) — ไม่ไปลด MIN_REFERENCES=8 ที่ gate. commit cebfcf9 push backup แล้ว.
**Orphan ai-workflow-planner-pt (จบแล้ว):** เคย status=ready ตั้งแต่ 12 มิ.ย. ไม่เคยเข้าคิวเพราะไม่มี PDF paperback. ตรวจแล้ว PDF สร้างได้/ลิงก์ครบ/QA เนื้อหาผ่าน **แต่ AI editorial board ตีตก** (factual_reliability 6<7, citation_quality 6<7, originality 7<8 — สถิติลอยไม่มีแหล่ง + ชื่อ tool อาจแต่งขึ้น). บุ๋ยสั่งทิ้ง → ตั้ง status=archived + archived_reason (ไม่ลบไฟล์). ไม่ force publish/ไม่โกงด่าน editorial.

## 2026-07-01 — หยุด libra_kdp_sales_post (บุ๋ยสั่ง) ⛔
Codex สร้าง scripts/libra_kdp_sales_post.py (commit 7d754f5) โพสต์โปรโมตหนังสือ KDP แบบ organic ลงเพจ FB "AI ใช้จริง" (page 1167163833140098) ผ่านระบบ Loom + cron จ/พ/ศ 15:10 + daily 15:05 promo-window. **บุ๋ยสั่งหยุด** — เหตุผล: เอาโพสต์หนังสือสเปน (ADHD) ไปแปะเพจ AI ไทย = คนละกลุ่มเป้าหมาย ฟีดไม่โฟกัส. ลบ cron ทั้ง 2 ตัวแล้ว (สคริปต์ยังอยู่ ไม่ลบ). โพสต์เก่าที่ลงไป 1 โพสต์ (18:33 น. 1 ก.ค.) ยังค้างบนเพจ. **อย่าเปิด cron นี้กลับโดยไม่ถามบุ๋ย.**
# 2026-07-11 — 90-Day Profit Agent activated

- Activated verified SQLite business ledger, immutable KDP snapshots, cost inventory, Profit A/B, title-specific experiments, persisted no-spend policy, audited actions/retries/manual completion, and 30/60/90 checkpoints.
- Production baseline: KDP royalties `$7.63`, 256 all-type orders/downloads, 361 KENP; attributed top titles `$6.85`, disclosed gap `$0.78`; verified known direct costs `$7.40`; preliminary Profit A `$0.23`, but cost inventory is incomplete so positive contribution is not yet proven.
- Three zero-cost experiments: `adhd-self-help-adults-es` metadata, `ai-augmented-productivity-toolkit` free promo, `acuarela-para-principiantes-guia-paso-a-paso` category. All are `manual_required` pending external before/after evidence; no KDP mutation was claimed or performed by the new controller.
- Daily profit agent cron is 10:15. Conflicting KDP writers paused for the 90-day mode: upload queue, A+, free-promo auto, ADHD price retry, and legacy KDP auto manager; new-title generation remains paused.
- Verification: final review approved; main full suite `142 passed`; production dry-run read-only regression covered; `libra.service` active; profit API/page HTTP 200; session files 600.
- Follow-up 11:48: scheduled remaining 2 KDP Select free-promo days for `ai-augmented-productivity-toolkit` on 2026-07-12..13. Audited action attempt 2 as executed; experiment 2 now cooldown until 2026-07-25. ADHD title-change and watercolor invalid-category actions remain manual_required and must be redesigned, not blindly submitted.
- Handoff bug/data cleanup: `book-one` and `free-book` missing cost_inventory rows are test contamination caused by first two `tests/test_profit_tracker.py` tests not monkeypatching `LEDGER_FILE`; fix tests then delete rows. Three real legacy uploaded titles still lack cost reports: `ai-productivity-workflows-professionals`, `anxiety-workbook-young-women-de`, `cozy-historical-romantasy-german`.

# 2026-07-11 (บ่าย) — Claude รับช่วง: เคลียร์งานค้าง handoff ครบ 4 ข้อ

**1. Test contamination fixed:** เทสต์ 2 ตัวแรกใน `tests/test_profit_tracker.py` patch แค่ `KDP_DIR` ไม่ patch `LEDGER_FILE` → รันเทสต์ทีไรเขียน `book-one`/`free-book` ลง production ledger. เพิ่ม monkeypatch แล้ว + ลบ 2 แถวปลอมออกจาก `cost_inventory` แล้วรันเทสต์ซ้ำยืนยันไม่งอกกลับ. ตารางอื่น (direct_costs, cost_report_versions, snapshots) ตรวจแล้วไม่มี contamination.

**2. ระบบ cost estimate (สถานะใหม่ `estimated`):** 3 เล่ม legacy (`ai-productivity-workflows-professionals`, `anxiety-workbook-young-women-de`, `cozy-historical-romantasy-german`) ไม่มี cost-report.json จริงและกู้ไม่ได้ (สร้างก่อนมีระบบ log ต้นทุน) →
- สร้าง `cost-estimate.json` ในโฟลเดอร์เล่ม ($0.50/เล่ม = ceiling เหนือ max จริง $0.4523 จาก 51 เล่มที่มี log, mean $0.1752)
- `ingest_uploaded_title_costs` รองรับ fallback: cost-report=verified, cost-estimate=`estimated` (นับเป็นต้นทุนใน contribution แต่**ไม่มีวัน**เป็น verified / ไม่ทำให้ cost_complete หรือ positive_contribution_proven เป็นจริง)
- กัน double-count: ถ้าเล่มได้ cost-report จริงทีหลัง estimate จะถูก supersede อัตโนมัติ (ทั้ง ingest status และ portfolio_financials)
- แก้ `title_contribution` + `profit_agent.title_financial_boundary` ให้ estimated ≠ cost_complete
- **ตัวเลขจริงหลัง ingest:** 42 เล่ม = 39 verified + 3 estimated + 0 missing; costs $7.40→$8.90; contribution +$0.23→**−$1.27** (ตัวเลขซื่อสัตย์ขึ้น — เดิม underreport เพราะ 3 เล่มนับต้นทุน $0)

**3. ปิด 2 experiments ที่ไม่ปลอดภัย (audit trail ครบ):**
- Exp 1 (adhd-self-help-adults-es เปลี่ยน title) → `inconclusive` ไม่เปิดใหม่: title ใหม่ไม่ตรงปก/เนื้อหา + เป็นเล่มทำเงินอันดับ 1 ห้ามเสี่ยงช่วง 90 วัน
- Exp 3 (acuarela หมวด "Watercolor Painting") → `inconclusive`: หมวดไม่มีจริงใน KDP tree (audit 27มิ.ย. 2,419 leaves)
- **Exp 4 ใหม่ (cycle 2 acuarela):** category_update → `Crafts, Hobbies & Home > Crafts & Hobbies > Painting` (leaf จริง, แทนหมวดที่ fit น้อยสุด "Instruction & Reference > Color") — daily run แรกเดินเป็น `ready` แล้ว รอ executor/manual execution พร้อม before/after evidence
- ทั้งสองปิดผ่าน UPDATE + `record_action_result` internal_transition (ตาม pattern run_daily) + เพิ่ม comment เตือนที่ `APPROVED_EXPERIMENTS` กันคนหยิบค่า unsafe ไป seed ใหม่

**4. Verify:** full suite **144 passed** (142 เดิม + 2 เทสต์ใหม่เรื่อง estimate), daily agent live run ปกติ, restart libra.service แล้ว /profit ตอบ 200. Gate `cost_completeness` ตอนนี้ **closed** (เพราะ 3 เล่ม estimated) — ถูกต้องตามหลัก อย่าพยายาม "แก้" gate นี้ด้วยการ mark verified; ทางเดียวที่เปิดได้คือมี cost report จริง.

**เหลือให้มนุษย์/รอบหน้า:** Exp 4 category change ต้อง execute บน KDP UI + บันทึก evidence ผ่าน `scripts/libra_profit_agent_daily.py --complete-action <key> --evidence-json ...`; Free promo 12-13 ก.ค. รอวัดผล; Exp 2 evaluate หลัง 25 ก.ค.

# 2026-07-11 (เย็น) — Auto-Executor: ปิดลูป 90-Day Profit Agent เป็น full-auto

**บุ๋ยสั่ง: "ให้ทำเป็น auto ทั้งหมด แต่ทำด้วยความระมัดระวังและตรวจเชค"**

**สร้าง `scripts/kdp_action_executor.py`** — executor สำหรับ run_daily(executor=...) ทำให้ experiment actions execute เองบน KDP:
- **Safety gates (pure function, มีเทสต์):** category ต้องมีจริงใน tree ที่ audit แล้ว, replaces ต้องอยู่บน listing, title change = ปฏิเสธถาวร, paid = ปฏิเสธ, kind ที่ไม่รองรับ → คง manual_required
- **Real-state verification:** อ่าน chips จริงก่อนแก้ (before), verify ที่ระดับ modal (chips + ตัวนับ "N out of 3 placements") **ก่อน** Save and Continue — mismatch = ทิ้งหน้าโดยไม่เซฟ, เช็ค validation error ("error(s) to continue") ทุกจังหวะ, publish แล้วต้องเห็นคำยืนยัน
- **Budget:** mutation สูงสุด 1 ครั้ง/รอบ + Telegram ทุกผล (executed/failed/skip)
- **free_promo:** delegate ไป free_promo_auto.schedule_one (verify "Scheduled" ในตัว)
- Wire แล้ว: cron 10:15 = `--send --execute-actions`

**บทเรียนจากการ execute จริง (สำคัญมากสำหรับงานหน้า):**
1. **Signin redirect มี "title-setup" ใน query param** — เช็ค URL ต้องดู path เท่านั้น (urlsplit().path)
2. **ปุ่ม Cancel ของ modal**: `button:has-text("Cancel")` จับ dialog "unsaved-changes" ที่ซ่อนอยู่ → ต้อง JS click เฉพาะปุ่ม visible
3. **Live state ≠ listing.json**: acuarela บน KDP จริงมีแค่ 1 หมวดตื้น (ร่องรอยบั๊ก 1/3 เก่า) ทั้งที่ listing อ้าง 3 — before evidence ต้องอ่านจากจอจริง
4. **หมวดที่ leaf เป็น stop-word ("General") drive ไม่ได้** — matcher ใน kdp_categories ตัดคำ general ทิ้ง → "Painting > General" เลือกไม่ได้ ห้ามใช้เป็น target
5. **Placement ใต้ parent เดียวกันรวมเป็น accordion แถวเดียว** — chips 2 แถว แต่ placements=3 คือปกติ; verify ต้องยึดตัวนับ placements + parent coverage
6. **Attempt limit = 3** ต่อ action; ถ้าหมด → experiment ค้าง failed; ทางกู้ = ปิด inconclusive + เปิด cycle ใหม่ (ทำแล้ว 2 ครั้งวันนี้: exp 4 → exp 5)

**ผลจริง:** exp 5 (cycle 3) executed + verified สำเร็จ — acuarela เปลี่ยนจาก 1 หมวดตื้นเป็น 3 leaf เต็ม (Crafts&Hobbies>Painting + Instruction&Reference>Study&Teaching + >Color), republish แล้ว มี screenshot ยืนยัน "Congratulations...submitted" ที่ `logs/action-shots/`, ราคาคงเดิม $4.49, cooldown ถึง **14 ก.ค.** แล้ว evaluate อัตโนมัติ. Suite **154 passed**. Service healthy.

**ขอบเขตที่ยังไม่ auto (ตั้งใจ):** การ*เสนอ* experiment ใหม่ (ค่า proposed) ยังต้องมนุษย์/AI session คิด — gates กันค่าเลว แต่การออกแบบ hypothesis ที่ดีต้องใช้วิจารณญาณ; นโยบาย 90 วัน (ห้าม paid, พัก generation) คงเดิม.

# 2026-07-11 (ค่ำ) — Experiment Proposer: ระบบคิด experiment ใหม่เอง (ปิด gap สุดท้ายของ full-auto)

**บุ๋ยสั่ง: "การคิด experiment ใหม่ ให้ AI คิดภายใต้ skill และกรอบที่เรา setup ไว้ — ทำได้ auto"**

**สร้าง `scripts/experiment_proposer.py`** — deterministic proposer (ไม่ใช้ LLM เดาค่า — นั่นคือต้นเหตุค่าอันตรายเดิม):
- **แหล่งข้อเสนอ:** (1) category_update จาก listing ที่มี path ไม่อยู่ใน tree จริง — ค่าที่เสนอต้องเป็น structural relative + overlap กับ title/keywords ≥2 คำแบบ non-generic (2) free_promo สำหรับเล่ม Enrolled ที่ไม่เคยโปรโม
- **หลักการสำคัญ: ไม่มั่นใจ = ข้าม ไม่เดา** — คัด "Prostate Health"/"PTSD"/"Computer Mathematics" ที่ token หลอก (คำ generic: health, stress, computer) ออกด้วย GENERIC_TOKENS blocklist + คิดจาก title/keywords เท่านั้น (ไม่ใช่หมวดตัวเอง)
- Path มี "Kindle eBooks >" prefix = recording artifact ไม่ใช่ปัญหาจริง — ไม่เปลืองสล็อต; ทุก target ที่เหลือของเล่มต้อง drivable (ไม่งั้น executor abort เปล่าๆ)
- ทุกข้อเสนอผ่าน validate_action **ตัวเดียวกับ executor** ก่อนสร้าง + กันเสนอค่าซ้ำที่เคยลอง (already_tried) + ปิด experiment ที่ fail ครบ 3/3 อัตโนมัติ (close_exhausted_failures)
- **Caps:** สร้างใหม่ ≤1/วัน, active รวม ≤3 — คิวปัจจุบัน: ฟรีโปรโม 11 เล่ม (หมวด 0 เพราะเคสที่เหลือต้องใช้วิจารณญาณ → คงไว้ให้คน)
- Wire ใน daily main() หลัง run_daily (เฉพาะโหมด --execute-actions), พังไม่ทำ daily ล่ม

**🐛 บั๊กใหญ่ที่เจอ+แก้:** run_daily เดิมประมวลผลเฉพาะ slug ใน APPROVED_EXPERIMENTS → experiment ที่ proposer สร้าง**จะค้าง planned ตลอดกาล**. แก้: เพิ่ม `load_all_experiments()` ใน profit_agent แล้วให้ daily โหลดทุกแถวจาก DB + regression test. (เทสต์ capacity เดิมต้องปรับ scope เพราะ registry ใหม่เห็นทุกแถว)

**ผลจริง:** proposer สร้าง exp 6 (ai-creative-workbook-italian ฟรีโปรโม 2 วัน) → daily รอบถัดมาขยับเป็น ready แล้ว; พรุ่งนี้ 10:15 executor ตั้งโปรโมจริง. Suite **162 passed**. Service healthy.

**Lifecycle เต็มตอนนี้ (ไม่มีมือคนใน loop):** proposer เสนอ (จากข้อมูลจริง+gate) → daily ขยับ → executor ทำบน KDP + verify ผลจริง → cooldown → evaluate → ปิด won/lost/inconclusive → proposer เติมคิวถัดไป → Telegram รายงานทุกจุด. งานที่จงใจเหลือให้คน: เคสหมวดที่ semantic กำกวม (ระบบ skip ให้เอง) + นโยบาย 90 วัน.

# 2026-07-11 (ค่ำ 2) — KPI bar Actual vs Plan บนหน้า /profit

บุ๋ยขอ KPI bar actual vs plan บนแดชบอร์ด /profit. เพิ่ม `_profit_kpi_plan()` ใน app.py + section ใหม่ใน templates/profit.html:
- **แหล่ง plan เดียว ไม่ซ้ำซ้อน:** import `DEFAULT_PLAN_TARGETS` + `_metric` จาก distribution_report (เป้ารอบเรียนรู้ที่บุ๋ยอนุมัติ 10 ก.ค.: $25 / 120 orders / 500 KENP ถึง checkpoint 31 ก.ค. จาก strategy_timeline.json)
- **Actuals จาก verified ledger เท่านั้น** (ตามปรัชญาหน้านี้) + แถบที่ 4 = Profit A vs break-even $0
- 4 แถบ ณ ตอนนี้: Royalties $7.63/$25 (31% early เหลือง), Orders 256/120 (100% on_plan เขียว), KENP 361/500 (72% watch เหลือง), Profit A −$1.27/$0 (behind แดง)
- เทสต์ใหม่ใน test_profit_api.py; suite **163 passed**; screenshot ยืนยันหน้าจริงสวยครบ

# 2026-07-11 (ค่ำ 3) — KPI bar เพิ่ม filter รายวัน/รายเดือน/90 วัน + ยุบแผนเหลือชุดเดียว

บุ๋ยขอ filter daily/month แล้วสั่งเพิ่ม: ชุดเป้ารอบเรียนรู้เดิม (ถึง 31 ก.ค.) ถูกแทนด้วยระบบ 90 วันแล้ว ให้ปรับไม่ให้ซ้ำซ้อน →
- **แผนเหลือชุดเดียว = รอบ 90 วัน (11 ก.ค. → 9 ต.ค. อ่านจาก policy_modes จริง):** `DEFAULT_PLAN_TARGETS` ใน distribution_report เปลี่ยนเป็นยอดทั้งรอบ $75 / 360 orders / 1,500 KENP / 300 free downloads (= pace เดือนละ $25/120/500 เดิม ×3) + `strategy_timeline.json` checkpoint → 2026-10-09 (กระทบ /distribution/monitor ด้วย = สอดคล้องกันทั้งระบบ)
- **หน้า /profit KPI มี toggle 3 มุมมอง:** รายวัน (delta snapshot วันต่อวัน vs เป้า/90) · รายเดือน (MTD vs เป้า/3) · 90 วัน (ยอดสะสมทั้งรอบ vs เป้าเต็ม)
- รายวัน: Profit A วัน = รายได้วัน − ต้นทุน manual ที่เกิดวันนั้น (ไม่นับ ingest cost report เก่า) ; วันแรกไม่มี snapshot ก่อนหน้า → delta = ยอดสะสม (label บอกชัด)
- ⚠️ checkpoint 31 ก.ค. ในฐานะ "วันตัดสิน ADHD ads" ยังอยู่ (cron checkpoint_20260731.py แยกเรื่องกัน ไม่ได้แตะ)
- Suite **164 passed**; QA screenshot ครบ 3 มุมมอง; toggle กดจริงบนหน้า

# 2026-07-11 (เย็น 4) — 🔴 acuarela ถูก KDP reject "disappointing customer experience" + gate กันซ้ำ

**เกิดอะไร:** เล่ม acuarela-para-principiantes (ASIN B0H6TCJ7CQ, LIVE, ขายจริง 20 orders/$0.68) — auto-executor exp5/cycle3 **republish เพื่อเปลี่ยนหมวด** วันนี้ 12:33 → ทุก republish = ส่งกลับเข้า Amazon content review → 16:37 Amazon reject "won't be accepting... might result in a disappointing customer experience."

**Root cause 2 ชั้น:**
1. **Trigger:** executor เอาเล่ม LIVE ที่ทำเงินอยู่ไป republish เพื่องานสวยงาม (หมวด) — เปิดช่องให้ review 2026 (เข้มขึ้น) reject ทิ้งทั้งเล่ม
2. **Content:** paperback 55 หน้า **0 รูปในเนื้อ** (epub มีแค่ปก) — หนังสือสอนวาดสีน้ำ (visual skill) ที่ไม่มีภาพสาธิตเลย = ตรงนิยาม disappointing ของ Amazon. สแกนแล้ว **40/40 เล่ม LIVE เป็น text-only ≤1 รูป** — นิช visual (สีน้ำ/vocab เด็ก/คู่มือสมาร์ทโฟน) เสี่ยง reject สูงถ้าโดน re-review

**แก้กันซ้ำ (โค้ด):** `scripts/kdp_action_executor.py` validate_action — category_update บนเล่ม `live_status==LIVE` = **refused** (category experiment รันเฉพาะเล่ม DRAFT). proposer ใช้ gate ตัวเดียวกัน (บรรทัด 241) → กันทั้งเสนอ+execute. +2 tests. Suite **166 passed**. ไม่ต้อง restart (cron อ่านไฟล์สด).

**รอบุ๋ยตัดสิน:** (a) ปล่อยเล่ม acuarela ตาย/unpublish — แนะนำ (ROI $0.68 ไม่คุ้ม rebuild) (b) reply "error" — ไม่ช่วยจริง (c) ทำภาพสอน step-by-step ใหม่แล้ว resubmit — เฉพาะถ้าบุ๋ยอยากได้ niche สีน้ำ. กฎใหม่: นิช visual ต้องมีภาพก่อน publish

# 2026-07-11 (ค่ำ 5) — รีวิวรอบสอง acuarela rejection: ยืนยันข้อเท็จจริง + อุดรู gate

ตรวจซ้ำตามคำสั่งบุ๋ย: (1) **ยืนยัน** email = ebook republish จริง — paperback 4 เล่มที่เคยส่งไม่มี acuarela; timeline 12:33 republish → 16:37 reject สอดคล้อง (2) **หน้า Amazon B0H6TCJ7CQ = HTTP 404** — เล่มหลุดจากร้านจริง (3) 🔴 **block ครั้งที่ 2 ของบัญชี** — ครั้งแรกคือ high-protein-meal-plan-french (BLOCKED, นิช diet) → account health = ข้อพิจารณาหลัก ห้าม appeal มั่ว/resubmit เดิมๆ (4) **อุดรู gate**: เกณฑ์ LIVE อย่างเดียวมีรู 3 เล่ม (asin มีแต่ live_status None/UNKNOWN/BLOCKED) → เปลี่ยนเป็น **refuse ถ้ามี asin** (เคย publish = ห้าม auto-republish) เทสต์ครอบ 3 เคส. Suite 166 passed.

**นัยยะที่แจ้งบุ๋ยแล้ว:** เลน category experiment ของ 90-day agent = ปิดโดยปริยาย (ทุกเล่มมี ASIN, generation หยุด) เหลือเลน free_promo; งานค้างที่ต้อง republish (subtitle 12 เล่ม, cover regen 39 เล่ม) = ควรพับ/ทำเฉพาะจำเป็น เพราะทุก republish คือทอยลูกเต๋า review (ปก 3ก.ค. เคยผ่าน แต่วันนี้พิสูจน์ว่าไม่การันตี)

# 2026-07-11 (ค่ำ 6) — Execute คำตัดสินบุ๋ย (acuarela ปล่อยตาย) + เดินหน้าเป้า 90 วัน

**บุ๋ยอนุมัติ: ปล่อย acuarela ตาย ห้าม appeal/resubmit, พับงาน republish, ปกป้องบัญชี.** ทำแล้ว:
1. ปิด exp 5 (acuarela cycle:3, cooldown) ใน DB = inconclusive + reason block/404 (closed_by claude-acuarela-block-cleanup) — กัน evaluate 14 ก.ค. บนเล่มตาย
2. listing.json acuarela → live_status=BLOCKED + key `blocked` บันทึกเหตุ+คำตัดสิน (roster 08:45 พรุ่งนี้จะ verify ซ้ำ)
3. เช็คแล้ว Reddit schedule + Pinterest pins ไม่มี acuarela — ไม่มีระบบไหนโปรโมทลิงก์ตาย
4. **จอง Free Promo easy-taxes (Declaración de la Renta) 29 ก.ค.-2 ส.ค. สำเร็จ** — ปฏิทิน stacked promo ที่บุ๋ยอนุมัติ 5 ก.ค. ครบ 4/4 เล่มฮีโร่แล้ว (15-19 workbook-es, 22-26 focus-es, 25-26 German, 29-2 taxes). ใช้ `free_promo_auto.py --only --force --start --days` (dry-run ก่อน, screenshot "Success! Your promotion was added" ยืนยัน). ⚠️ memory เก่าที่ว่า free_promo_auto รันทันทีเมื่อ import = outdated — ตอนนี้มี main guard + args แล้ว
5. สร้าง **`/root/libra/CLAUDE.md`** กฎถาวร: ห้าม republish เล่มมี ASIN, บัญชีมี 2 blocks, เลนปลอดภัย 4 เลน, นิช visual ต้องมีภาพ

**เสนอบุ๋ย (รอตัดสิน): เพิ่มเลน price experiment** แทนเลน category ที่ปิด — ปลอดภัย (หน้า pricing ไม่ trigger review), ใช้ set_price.py ที่มี safety gate อยู่แล้ว, gate: band $2.99-9.99 + 70% plan + ห้ามช่วงโปรโม + ≤1 mutation/รอบ

# 2026-07-11 (ดึก) — เลน Price Experiment (บุ๋ยอนุมัติ "เอา") — แทนเลน category ที่ปิด

**สร้างเลนทดลองราคาครบวงจร (ปลอดภัย — หน้า pricing ไม่ trigger content review):**
- **Executor** (`kdp_action_executor.py`): kind ใหม่ `price_update` — validate_price_action: band $2.99-9.99 เท่านั้น, LIVE เท่านั้น, no-op refuse, โปรโมคลุมวันนี้ refuse (royalty lock 35%); `_execute_price` delegate ไป `set_price.py` (มี 35%-abort gate + publish confirmation ในตัว) + verify listing.price เปลี่ยนจริง
- **Cooldown**: evaluation_kind "price" = 14 วันแบบ commercial (แก้ 3 จุด: profit_agent + daily ×2)
- **Proposer**: `price_candidate` — LIVE + maxKENP≥50 จาก feedback-history + royalties≤$1 + ราคา>2.99 → เสนอ $2.99; ราคาอ่านจาก listing.price → fallback recommended_price_usd (ไฟล์เดียวกับที่ kdp_upload ใช้ตั้งตอนแรก); **ห้ามคร่อมโปรโม 14 วัน** (one variable per window); + gather ข้าม live_status=BLOCKED ทุก kind (กันเสนองานให้เล่มตาย)
- ลำดับคิว: category(ตาย) > free_promo (review engine ก.ค.) > price
- **ผลจริง**: เล่มแรกที่เข้าเกณฑ์ = adhd-workbook-german-adults (KENP 51, $6.99) แต่ถูกเลื่อนถูกต้องเพราะโปรโมฮีโร่ 25-26 ก.ค. อยู่ในหน้าต่างวัดผล → จะโผล่ในคิวอัตโนมัติ ~27 ก.ค.
- เทสต์เก่า test_unknown_kinds_stay_manual เคยใช้ price_update เป็นตัวอย่าง unsupported → เปลี่ยนเป็น cover_update
- Suite **169 passed**; executor smoke: acuarela actions เก่าโดน ASIN gate refuse ครบ, exp6 (โปรโมอิตาลี) ready สำหรับ 10:15 พรุ่งนี้; CLAUDE.md อัปเดตเลนใหม่แล้ว

## 12 ก.ค. 2026 — Signal-sufficiency gate (distribution-starved) ใน proposer
บุ๋ยถามว่าข้อมูล KDP รายวัน (sync 09:15 อ่าน This-Month cumulative ผ่าน Playwright session, ไม่ใช่ API ทางการ) พอให้ agent บริหารทันไหม. สรุปร่วมกัน: **ความถี่ข้อมูลไม่ใช่ปัญหา** (หน้าต่างตัดสินใจ = 14 วัน/สัปดาห์ อยู่แล้ว) — ปัญหาจริงคือ **volume น้อยจนเป็น noise** ($7.71 royalty จริง/เดือน, 3/44 เล่มมี order ขยับ) → คอขวด = distribution ไม่ใช่ราคา.
**ฝัง logic นี้ลง `scripts/experiment_proposer.py`:**
- `_title_traffic(history)` = max(mtd_orders) + max(mtd_kenp)/PAGES_PER_BORROW(300) = eyeballs proxy (นับ free download/borrow ด้วย เพราะเป็น "traffic" ที่ต้องมีพอถึงจะวัด conversion ได้)
- `price_candidate` เพิ่ม gate: traffic < `MIN_TRAFFIC_FOR_PRICE_TEST=10` → return None (distribution-starved = visibility problem ไม่ใช่ price → ไม่เปลือง slot จูน noise). **free_promo ยังผ่าน** (มันคือคันโยก traffic)
- `distribution_starved_titles()` + Telegram รายวัน "N เล่ม distribution-starved" + คีย์ `distribution_starved`/`_slugs` ใน run_proposer output
- ผลจริง: 3 เล่ม traffic จริง (acuarela 20.5, adhd-es 23.1, ai-toolkit 17.0) ผ่าน; **36 เล่ม LIVE ถูกตีธง starved**
- scope = proposer เท่านั้น (เลนอัตโนมัติที่อาจ spawn noise experiment); APPROVED_EXPERIMENTS seeds (adhd/ai-toolkit) มี traffic ผ่านอยู่แล้ว ไม่แตะ
- เทสต์: อัปเดต test_price_candidate (read_history ต้องมี mtd_orders) + เพิ่มเคส "starved" (KENP≥50 แต่ traffic ต่ำ → None). **47 passed** (proposer+profit_agent_daily+profit_agent)
- ค่า floor 10 = heuristic noise-floor ปรับได้ (คอมเมนต์ไว้แล้ว)

## 14 ก.ค. 2026 — Audit สมองกลบริหาร (profit agent) โดย Claude: พบ deadlock เลน free_promo
- **🔴 exp 6+7 (free_promo อิตาลี 2 เล่ม) ค้าง `ready` ตั้งแต่ 11/13 ก.ค. ไม่เคยถูก execute** (agent_actions ไม่มีแถว execution เลย, log 12-14 ก.ค. ยืนยัน 3 รอบ)
- **Root cause:** `libra_profit_agent_daily.py:255-258` — status `ready` ต้องผ่าน `_title_attribution_complete` = ASIN ต้องมีแถวใน `kdp_title_attribution` ของ snapshot ล่าสุด. แต่ KDP overview รายงาน per-title เฉพาะเล่มที่มียอดขยับ → เล่มยอดศูนย์ (เป้าหมายของเลน free_promo พอดี) ไม่มีวันมีแถว → **deadlock ถาวรโดยโครงสร้าง**. ยังไม่แก้ (แตะ gate ต้องบุ๋ยอนุมัติ)
- **ผลรวม 3 เลนของ agent ตอนนี้:** category = ปิด (ASIN gate หลัง acuarela), free_promo = deadlock ข้างบน, price = ไม่มีเล่มผ่าน traffic≥10 ที่อยู่นอกหน้าต่างโปรโม → agent รันทุกวัน+ส่ง Telegram แต่ **ไม่มี mutation ใดเกิดขึ้นได้เลย**
- **ข้อมูลสำคัญจาก 17 free promo ที่จบแล้ว (ก.ค.):** รวม 35 downloads; 13/17 เล่ม = 0 downloads. เล่มที่ได้: acuarela 19, remote-workers 9, ai-productivity-es 5, adhd-es 2. → **naked free promo (ไม่มีตัวขยาย traffic ภายนอก) ≈ ตาย** และเปลืองโควตา 5 วันฟรี/เทอม
- **KPI 90 วันบน /profit นับเกิน:** มุมมอง "90 วัน" ใช้ snapshot This-Month cumulative ($10.00) ซึ่งรวมเงิน 1-10 ก.ค. ($7.63 ก่อนเริ่มรอบ 11 ก.ค.) — ควรหัก baseline เดือนแรก
- ตัวเลขจริง 14 ก.ค.: MTD royalties $10.00 / orders(ทุกชนิด) 291 / KENP 405; contribution +$1.10 (costs $8.90, 3 เล่ม estimated → cost gate closed ถูกต้อง); starved 36/40 เล่ม
- ปฏิทินฮีโร่จองครบจริง: workbook-es 15-19, focus-es 22-26, german 25-26 (คู่ LovelyBooks), taxes 29 ก.ค.-2 ส.ค.

## 14 ก.ค. 2026 (ดึก) — บุ๋ยอนุมัติ "ทำตามคำแนะนำได้เลย" → แก้ครบ 3 จุด + เจอโปรโมผี exp6

**1. แก้ deadlock attribution gate (ครบวงจร):**
- `kdp_sales_sync.py`: ledger snapshot บันทึกรายเล่มจาก **merged monthly baseline** แทน widget top-N รายวัน (`merged_title_rows`; merge เก็บ currency ด้วย) — เล่มที่เคยโผล่แล้วหลุด widget (เช่น acuarela $0.68) ไม่หายจากบัญชีอีก → unattributed remainder ลดจาก $1.51 เหลือ ~$0.86
- `profit_agent.py` `title_financial_boundary`: เล่มไม่มีแถวรายเดือน = ศูนย์ **เมื่อ remainder ของ snapshot เดือนนั้น ≤ `ATTRIBUTION_ABSENT_ZERO_BOUND_USD` ($2.00)**; เพิ่มฟิลด์ `attribution_bound_usd` บันทึกความไม่แน่นอน (เหตุผลตัวเลข: widget=topEarningTitles top-N เท่านั้น; KENP หางยาวนอก widget ≈ $1.5 ปัจจุบัน)
- `libra_profit_agent_daily.py` `_title_attribution_complete`: กติกาเดียวกัน + branch ready→execute จะ **refresh baseline flags** ที่ snapshot เดิม (baseline เก่าแช่ complete=False จะทำ evaluation inconclusive ตลอดกาล)
**2. กติกา pairing:** `validate_action` refuse free_promo ที่ไม่มีคู่ใน `data/promo_pairings.json`/`reddit_promo_schedule.json`; `_execute_free_promo` เติมคิวเตือน Reddit อัตโนมัติหลัง schedule สำเร็จ (เลือกวันแรกในหน้าต่างที่ยังว่าง). proposer ใช้ validate ตัวเดียวกัน → ไม่มี naked promo เข้าคิวได้อีก
**3. KPI /profit:** `_profit_kpi_plan` มุมมอง "ทั้งรอบ" หัก snapshot แรกสุด (entry meter-reading $7.63/256o/361p) → ตอนนี้แสดง **$2.37** จริงของรอบ. restart libra.service แล้ว
**4. รันจริงพิสูจน์:** exp6 หลุดจาก ready → executor เปิด KDP จริง → **abort เพราะ title ไม่ตรง** → สอบต่อพบ (a) listing.json title เก่าผิดจากเล่มจริง (b) **เล่มนี้เคยแจกฟรี 4-6 ก.ค. แบบไม่มีบันทึกใน listing** (โปรโมผี = หลักฐาน naked-promo เพิ่มอีกตัว) → backfill listing (title จริง + free_promo Complete 4-6 ก.ค.) + **ปิด exp6 = inconclusive** (audited: hypothesis void, กันแจกซ้ำเปลืองโควตา 2/5 วันที่เหลือ)
- exp7 (postpartum-anxiety-it) ตรวจหน้า KDP แล้ว **สะอาด ไม่เคยโปรโม + title ตรง** → คงไว้, จะ execute พรุ่งนี้ 10:15 (budget 1 mutation/รอบ) → โปรโม 16-17 + คิว Reddit 17 ก.ค. อัตโนมัติ
- เทสต์: แก้ 4 ตัวที่ encode พฤติกรรมเก่า + เพิ่ม 9 ตัวใหม่ (deadlock regression, pairing refuse/accept, merged rows, boundary bound, KPI window) → **178 passed**
- Registry หลังปิด exp6: active 2 (exp2 cooldown ประเมิน ~25 ก.ค., exp7) — slot ว่าง 1 จะไม่ถูกเติมจนกว่ามีเล่ม paired (by design)
- ⚠️ บทเรียน: **listing.json เชื่อไม่ได้เรื่องประวัติโปรโม** — เช็ค promotion-manager จริงก่อนเสมอ (เขียนลง CLAUDE.md แล้ว)
## 2026-07-18 — Profit-Pace Agent deployed

- Added `profit_pace.py`: 110% internal stretch target (`$82.50` vs approved `$75`), elapsed pace, variance, recovery/critical/ahead modes, real 7/14-day run rates, required daily revenue, and Day-90 projection.
- Added evidence-based portfolio allocation (`70% exploit / 20% explore / 10% archive`) and winner fast lane. Live state: exploit 5, explore 4, archive 31; winner watch = `ai-workflows-accountants-pt`, `beginner-watercolor-spanish`.
- Fixed pace accounting across KDP calendar-month resets and excluded snapshots before the persisted 90-day mode start. Stale data produces `insufficient_data`.
- Tightened free-promo distribution: proposer and executor require an external `post_url` or `post_id`; pairing declarations and `reminded_at` are not publication evidence.
- Blocked/non-LIVE titles are excluded from allocation and opportunities. No paid spend, new-title generation, or published-ASIN metadata/category safety gate was weakened.
- Production after deploy: verified royalties `$12.59`, contribution Profit A `$3.69`, mode revenue `$4.96`, pace `recovery`, variance `-$0.87`, required stretch pace `$0.93/day`, projected Day-90 `$62.82` at current 7-day run rate.
- Verification: `188 passed`, py_compile passed, `libra.service` active, production API verified.
## 2026-07-18 — Permanent autonomous-management rule

- Bui confirmed: automate anything Libra can do with high confidence and directly verifiable evidence; never guess.
- `executed` requires a verified external result such as KDP/API response, before/after state change, report/transaction, or external `post_url`/`post_id`.
- Reminder/digest/queue/click/process success alone is not proof. Stale, incomplete, OTP/CAPTCHA/login-blocked, or unverifiable work must stop as `manual_required`/`insufficient_data` and notify Bui.
- Account-safety, no-paid, experiment-cap, and no-republish rules always override automation.
- For workflows without a reliable API, Bui requires Claude-for-Chrome-style browser automation: inspect the live page, act, wait, and verify the live after-state. Record page/URL, before, after, confirmation, and screenshot when needed; a click alone is never success.
## 2026-07-18 — Browser-native price evidence

- Upgraded the active `price_update` lane so `scripts/set_price.py` returns evidence read from the live KDP browser session: pricing URL, input value before the edit, target value, publish confirmation text/URL, timestamp, and post-confirmation screenshot.
- `scripts/kdp_action_executor.py` now builds `verified_state_change` from that browser evidence instead of reading `listing.json` as proof. Missing confirmation URL/evidence fails the action.
- Kept the existing CLI and boolean caller contract backward compatible. No live price mutation was triggered during this change.
- Verification: `189 passed`; py_compile and diff check passed.
## 2026-07-22 — Risk-aware Recovery Agent หลัง KDP ถอดหมวด 3 เล่ม

- KDP ส่ง category quality notice และถอดหมวดที่ไม่เกี่ยวข้องจาก 3 ASIN โดยหนังสือยังขายต่อ: `B0H5C6PCBL / AI & Semantics`, `B0H6H2D17K / Career Counseling eBooks`, `B0H4KT12GV / Business Intelligence Software`.
- Root cause ของ false green: `category_health_manager.py` เดิมตรวจ taxonomy/language และกฎเฉพาะบางคำ แต่ไม่มี registry ของ KDP notices จึงรายงาน `ok` ทั้งที่ KDP พบ semantic mismatch.
- เพิ่ม `data/kdp_metadata_incidents.json`; category health แสดง `metadata_risk`, active incidents และ blacklist หมวดที่ KDP ถอด พร้อม Telegram เมื่อ signature เปลี่ยน. Production report เปลี่ยนจาก `ok` เป็น `metadata_risk`, blockers=0, warnings=26.
- เพิ่ม revenue-stall signal: 3 วันล่าสุด royalties โตเพียง `$0.15` (< `$0.25`) จึง `active=true`. Profit agent เพิ่ม `metadata_safety=closed` และปิดเฉพาะ category/metadata mutation; observation/evaluation/organic lanes ยังทำงาน.
- ไม่แก้ listing LIVE และไม่เรียก `--execute-actions`. Production pace วันที่ 22 ก.ค. = critical, actual mode revenue `$6.17`, projected 90-day `$49.73` เทียบเป้า `$75`.
- Verification: focused red/green ผ่าน; full `PYTHONPATH=. pytest -q` = `194 passed`; runtime category health + profit state ยืนยัน signal จริง.

## 2026-08-01 — Reddit post easy-taxes ถูก mod ลบ (ตรวจพบระหว่างเก็บหลักฐาน pairing)
- บุ๋ยโพสต์เล่มภาษีสเปนลง r/FreeEBOOKS จริง 29 ก.ค. 13:11 UTC (u/WK_Bui_Books, post id 1v9vtd5) แต่ถูก mod/automod ลบ — ยืนยัน 3 ชั้นผ่าน Reddit RSS (user feed + post feed = "[removed]", ไม่อยู่ใน sub new feed 100 โพสต์) 1 view/0 comment หลัง 2 วัน
- บันทึกใน data/reddit_promo_schedule.json เป็น attempted_post_url + post_result=removed_by_moderator — **จงใจไม่ใส่ post_url** เพื่อไม่ให้ pairing gate นับ distribution ที่ไม่มี traffic จริง (commit 8a120c9)
- โพสต์เก่า 8 ก.ค. (ai-prompts-freelance-designers, id 1uqr7lk) ยังมองเห็นสาธารณะ → บันทึก post_url เป็นหลักฐาน valid ย้อนหลัง
- เทคนิคเวิร์กอราวด์: Reddit บล็อก IP เซิร์ฟเวอร์ (403 ทุกหน้า HTML/JSON) แต่ **RSS (.rss) เข้าได้** — ใช้ /user/<name>/submitted.rss, /comments/<id>/.rss, /r/<sub>/new/.rss (ระวัง 429 ให้เว้นจังหวะ)
- ค้างตัดสินใจ: โปรโม easy-taxes จบ 2 ส.ค. — ท่อ traffic รอบนี้ตายแล้ว; แนวทางเสนอบุ๋ย = เช็ค inbox Reddit หาข้อความ mod / message mods ขอ approve; สาเหตุน่าจะ karma ต่ำ (1) + บัญชีอายุ 26 วัน

## 2026-08-22 — TOTAL KDP FREEZE บังคับใช้ในโค้ดจริง + เลน staging แยกขาด (claude รับช่วงจาก codex)
- เดิม freeze เป็นแค่ข้อความใน CLAUDE.md — ตอนนี้เป็น `kdp_freeze.py` ที่รันได้: `assert_kdp_mutation_allowed()` raise เสมอ, ไม่มี env override/force/วันหมดอายุ (มีเทสต์ AST ยืนยันว่าโมดูล import แค่ `dataclasses`)
- ปิดประตูครบ: Python mutator 16 ตัว (upload/cover/metadata/content/finish_publish + aplus_upload, aplus_resume_submit, set_price, free_promo_auto.schedule_one, kdp_unpublish, kdp_live_replace, kdp_fix_book, kdp_fix_publish, kdp_paperback_upload, kdp_enroll_v2, author_photo_upload, author_url_retry); HTTP 423 (approve-kdp / request-approval / status=ready, archived ยังผ่าน); `process_kdp_queue.sh` exit 73 ก่อนอ่านคิว; `watchdog.sh` เลิกตั้ง status=ready → `staged_freeze` + `publish_blocked`
- `validate_action` = ด่าน freeze ก่อน แล้วค่อยเรียก `validate_action_rules` (กฎ category/ASIN, price band, promo pairing ยังมีเทสต์ครบ ไม่ได้ถูกลบ)
- เทสต์เดิมที่พฤติกรรมเข้าไม่ถึงแล้วถูก mark skip พร้อมเหตุผล (queue rotation 6 ตัว, experiment proposer 2 ตัว) — ไม่ได้ลบทิ้ง เพื่อเป็นสเปกถ้าปลด freeze ในอนาคต
- เลน staging ใหม่: `staging_pipeline.prepare_pilot()` + `scripts/prepare_kdp_pilot.py` + สเปกตายตัว `data/pilots/senior-smartphone-fr.json` — เขียนเฉพาะใต้ `/root/kdp-staging/`, snapshot `queue.txt`+live tree ก่อน/หลัง ถ้าเปลี่ยน = `StagingBoundaryError`, จบที่ `staged_quality_passed` + manifest
- `validate_book(..., root=, require_visuals=True)` ใหม่: นิช visual ต้องมีภาพ ≥12 + `image-provenance.json` ครบทุกรูป (ห้ามมี personal data, ต้องมี alt text, ไฟล์ต้องอยู่ใน images/ เท่านั้น)
- `review_book(slug, root=)`, `build_paperback_pdf(slug, root=)`, `step4_create_files(..., output_root=)`, `write_book_from_topic(topic, output_root=, preparation_only=True)` — ทั้งหมดรับ root ชัดเจน ไม่เดา KDP_DIR; เขียนลง live root = โดน freeze guard
- run_dry_run ของ writer เดิม fail เมื่อมี cron libra ใดๆ ทำงาน → เปลี่ยนเป็นเช็คเฉพาะ cron ที่มิวเทตได้ (auto-generate / process_kdp_queue / kdp_upload / kdp_finish_publish) เพื่อให้ cron read-only (sales sync/roster/session) ไม่ทำ staging ล้มโดยไม่มีเหตุผล
- **ยังไม่ได้รันสร้างหนังสือจริง** — รันแค่ `--dry-run` (PASS, ไม่เขียนไฟล์เลย, /root/kdp-staging ยังไม่มี). `--execute` = เผา API จริง ต้องรอบุ๋ยสั่ง
- ยืนยัน: cron `auto-generate.sh` + `process_kdp_queue.sh` ยัง PAUSED (ไม่แตะ crontab); ไม่มี KDP/Playwright/Telegram action เกิดขึ้นระหว่างทำงานนี้
- Verification: `pytest tests/ -q` = 620 passed / 8 skipped / **2 failed ที่พังอยู่ก่อนแล้ว** (test_profit_api::test_primary_dashboard_exposes_verified_royalties, test_libra_profit_agent_daily::test_bounded_attribution_gap — ยืนยันด้วย git stash ว่าไม่ได้เกิดจากงานนี้ ยังไม่ได้แก้)

## 2026-08-22 (บ่าย) — วัด demand จากยอดขายจริงครั้งแรก: `demand_analysis.py`
- บุ๋ยสั่ง: สินค้าใหม่ต้องมาจากการวิเคราะห์ยอดขายจริง ไม่ใช่หัวข้อที่เดาเอา + การตลาดต้องปลอดภัยไม่เสี่ยงบล็อก
- สร้าง `demand_analysis.py` (deterministic 100% ไม่เรียก LLM — มีเทสต์ห้าม import openai/httpx) อ่าน `kdp_title_attribution` + `listing.json` จริง
- **กับดักที่เจอ**: KDP snapshot เป็นยอดสะสม month-to-date — โค้ดเดิมถ้าบวกรายวันจะได้ $325 แทนที่จะเป็น $25.58 (เฟ้อ ~13 เท่า) ต้องใช้ MAX ต่อ (asin, month) แล้วค่อยบวกข้ามเดือน
- **กับดักที่ 2**: จัดกลุ่มตาม Amazon category ไม่ได้ เพราะชื่อหมวดเป็นภาษาท้องถิ่นต่อ marketplace ("Informatique et Internet", "Negocios y dinero", "本") → คลัสเตอร์แตกเป็น 29 ก้อนไร้ความหมาย. แก้ด้วย THEME_RULES (keyword ต่อ slug ประกาศชัดในโค้ด + บันทึกว่า match คำไหน ตรวจย้อนได้)
- ผลจริง: $25.58 / 63 เล่ม, 31 จาก 38 LIVE ได้ $0; anxiety 12 เล่ม=$0, ภาษีสเปน 8 เล่ม=$0, ai_productivity 20 เล่ม=$5.51; ธีมที่มีสัญญาณ art_craft/adhd/senior_tech/kids_language (n เล็กทั้งหมด)
- **ข้อค้นพบที่สำคัญที่สุด**: `hub_events` = 0 แถว → ไม่เคยมีคลิกจากช่องทางเราเลย ⇒ ยอด $0 อาจแปลว่า "ไม่มีคนเห็น" ไม่ใช่ "ไม่มี demand". ผลิตเล่มใหม่โดยไม่แก้ distribution = ทำซ้ำความผิดเดิม
- **ข้อค้นพบที่ 2**: ทุกเล่มมีภาพ 0 รูป รวมเล่มสอนวาดสีน้ำที่โดนบล็อก → ตรงกับเหตุผล disappointing customer experience
- `product_opportunities()` จัดอันดับด้วย **รายได้ต่อเล่ม LIVE** ไม่ใช่รายได้รวม (ไม่งั้น ai_productivity 20 เล่มจะดูดีทั้งที่ $0.50/เล่ม); ตัดธีมที่หลักฐานมาจากเล่ม blocked ล้วน และตัด diet/meal-plan ถาวร
- ยังไม่ได้ตัดสินใจ: ธีมสินค้าใหม่ / ปลายทางขาย (KDP บัญชีเดิม = เสี่ยงบล็อกครั้งที่ 5 ปิดบัญชี vs Payhip = ปลอดภัย) / ช่องทางการตลาดที่ audience ตรงภาษา — รอบุ๋ยตัดสิน

## 2026-08-22 (เย็น) — ปั้นเล่มแรกที่มีภาพจริงสำเร็จใน staging: aquarelle-botanique-debutants-fr
- บุ๋ยสั่ง: ทำตามข้อเสนอ (เชื่อมระบบภาพ + ปั้นเล่มจริงใน staging), ใช้มาตรฐานคุณภาพ/ขั้นตอนอัปโหลดที่เคยกำหนด, เลือกนิชที่คุ้มที่สุดเอง
- **นิชที่เลือก: aquarelle botanique ภาษาฝรั่งเศส** — เหตุผลจากข้อมูล: art_craft = ธีมเดียวที่ทำเงิน 2 เดือนติด ($5.70, 162 KENP) × ตลาด FR = ตลาดที่ทำเงินสูงสุดเดือน ส.ค. ($5.06) และ **ไม่มีเล่ม art/craft ภาษาฝรั่งเศสในบัญชีเลย**
- ⛔ **ห้ามทำสีน้ำภาษาสเปนเพิ่ม**: `acuarela-para-principiantes-guia-paso-a-paso` (BLOCKED) กับ `beginner-watercolor-spanish` (LIVE) **ใช้ชื่อเรื่องเดียวกันเป๊ะ** = duplicate content ในบัญชีเดียว น่าจะเป็นเหตุผลจริงที่เล่มหนึ่งโดนตีตก
- **รากปัญหา "ทุกเล่มไม่มีภาพ" เจอแล้ว 2 ชั้น**: (1) `step2c_generate_images` เป็น dead code ไม่มีใครเรียก (2) `kdp-writing-guidelines.md` เขียนไว้เองว่า "Do not insert image tags" → ขัดกับกฎนิช visual ใน CLAUDE.md. แก้ guidelines แล้วให้ visual niche = บังคับมีภาพ + ระบุ provenance ต่อ source_kind + ต้อง disclose AI ตอนอัปโหลด
- โมดูลใหม่ `illustrations.py`: วางแผนภาพจาก **หัวข้อจริงในต้นฉบับ** (LLM เลือกได้เฉพาะ heading ที่มีจริง, validate ปฏิเสธหัวข้อที่ไม่มี/back matter), เรนเดอร์ด้วย gpt-image-1, แทรกภาพในหัวข้อของตัวเอง, เขียน image-provenance.json. **ภาพพลาด 1 รูป = abort ทั้งชุด** (ห้ามปล่อยเล่มมีรูโหว่เงียบ ๆ)
- `quality_gate` รองรับ provenance 4 แบบ: ai_generated (model/prompt/generated_at), screenshot (device/os/app), photo, licensed_stock
- **บั๊กที่เจอระหว่าง QA**: `category_resolver` เลือกหมวดมั่วเมื่อคะแนนเสมอ — หนังสือสีน้ำได้หมวด "Art > Techniques > **Basketry** (จักสาน)" เพราะ Basketry/Beadwork/Quillwork/Composition ได้ 7.17 เท่ากันหมด (แมตช์แค่ parent path). แก้แล้ว: เสมอ = ปฏิเสธ คงหมวดที่เสนอไว้เดิม ดีกว่าเดา
- **บั๊กลำดับ**: seo_optimizer เดิมรัน**หลัง** editorial ทั้งที่ editorial ให้คะแนน seo_quality → คะแนน SEO ถูกตัดสินบน keywords ที่ยังไม่ปรับเสมอ (รอบแรกได้ 7/8 ตก). แก้เป็น SEO ก่อน + เขียน `editorial-review.json` ให้ quality_gate อ่านเจอ
- โหมดใหม่ `--finalize`: รันด่านซ้ำบนเล่มที่ staged แล้ว ไม่เขียนใหม่ (เขียนเล่มแพงกว่ามาก) — รอบสองผ่าน `staged_quality_passed`
- **ผล QA เปิดดูของจริง**: 11,488 คำ / 73 หน้า / ภาพ 12 รูปอยู่ในหน้าที่ถูกต้องพร้อม caption ฝรั่งเศส / EPUB มี 13 ภาพ / ปกเป็นภาพวาดสีน้ำจริงไม่ใช่ gradient / references 13 รายการมี URL / editorial 8 ทุกมิติ ไม่มี critical issue / fact checks supported
- ต้นทุนที่บันทึกได้ $0.14 (editorial+seo) — ยังไม่รวมค่าเขียน+ภาพ 12 รูป (~$0.5-1) เพราะ writer ไม่ได้เซฟ cost report ในสาย staging; แก้แล้วให้เซฟ (เล่มถัดไปจะครบ)
- **ยังไม่แตะ KDP เลย**: /root/kdp ยังมี 78 โฟลเดอร์เท่าเดิม ไม่มี queue.txt ไม่มี Playwright ไม่มี freeze ถูกปลด

## 2026-08-22 (คืน) — บุ๋ยอนุมัติอัปโหลดเล่มแรกหลัง freeze: aquarelle-botanique-debutants-fr
- บุ๋ยตรวจเล่มใน staging แล้วสั่ง "ทำปกตามมาตรฐาน + โพส KDP ตามรอบเวลาได้เลย" (คำยืนยันใหม่หลังผมเตือนความเสี่ยงบล็อกครั้งที่ 5 ไปแล้ว 2 รอบ)
- ปก: ตรวจแล้วเป็นไปตามมาตรฐาน v2 อยู่แล้ว — `detect_genre` = `creative` → template illustration-led (ภาพวาดสีน้ำ + ชื่อโซนบน), `_thumbnail_ok` = True (อ่านออกที่ 160px), 2 ฟอนต์, ไม่มี drop-shadow/ป้ายปี
- **วิธีปลด freeze ที่ใช้ (สำคัญ)**: ไม่ได้ปิด freeze ทั้งระบบ แต่เพิ่ม `APPROVED_UPLOADS = {slug: เหตุผล}` + `NEW_TITLE_ACTIONS` ใน `kdp_freeze.py` แล้วส่ง `slug` เข้า `assert_kdp_mutation_allowed(action, slug)` ทุกจุด ⇒ เล่มที่อนุมัติขึ้นชั้นได้ แต่ **38 เล่มเดิมยัง republish/เปลี่ยนราคา/แก้ metadata/เปลี่ยนปกไม่ได้เลย** (มีเทสต์ยืนยันด้วยชื่อ slug จริง)
- เทสต์กันพลาด: `test_no_live_catalogue_slug_is_ever_on_the_approved_list` อ่าน /root/kdp จริง ถ้าเผลอใส่ slug ที่มี ASIN ลง APPROVED_UPLOADS จะ fail ทันที
- เชลล์คิว: guard เปลี่ยนจาก "raise เสมอ" เป็น "มี APPROVED_UPLOADS ไหม" (ด่านต่อ slug อยู่ใน kdp_upload.py อีกชั้น); เทสต์ยืนยันว่า policy ปลอมใน PYTHONPATH แทรกไม่ได้
- คิว: `queue.txt` = 1 slug, cron เปิดที่ **09:00 + 13:00** (ย้ายจาก 02:30/06:30 เพราะ `kdp_session_ensure` รัน 08:30 — รอบเดิมจะใช้ session อายุ 18-22 ชม. แล้วล้ม)
- เล่มถูกคัดลอกจาก staging → `/root/kdp/aquarelle-botanique-debutants-fr` (staging ยังอยู่เป็นต้นฉบับ), status=ready, ใส่ `ai_content_disclosure={'text':'ai_assisted','images':'ai_generated'}` + marketplace=amazon.fr, หมวดแก้ Basketry ออกแล้ว
- `python3 quality_gate.py <slug> --require-pdf --require-editorial` = **PASS** บนสำเนาจริง
- ⚠️ **TODO หลังเล่มขึ้น LIVE**: ลบ slug ออกจาก APPROVED_UPLOADS + ปิด cron คิวกลับ + รอดูผล 2-4 สัปดาห์ก่อนเล่มถัดไป (ไม่มี auto-unlock)

## 2026-08-22 (ดึก) — เลน Payhip/Stripe เสร็จครบ 10/10 tasks (test mode)
- ติดตั้ง `stripe==15.5.1` ด้วย `pip install --break-system-packages` (เครื่องนี้ใช้ system dist-packages ทั้งหมด ไม่มี venv) + pin ใน requirements.txt
- **กับดัก SDK ที่เสียเวลาที่สุด**: `stripe.WebhookSignature.verify_header()` ฟอร์แมต payload ด้วย `%s` — ถ้าส่ง **bytes** เข้าไปมันจะเซ็น `repr` (`b'{...}'`) ไม่ใช่ body จริง → ลายเซ็นไม่มีวันตรง **ต้อง `.decode('utf-8')` ก่อนเสมอ**
- กับดักที่ 2: `construct_event()` คืน StripeObject ที่ไม่ใช่ dict (`.get()` พัง) → ใช้ `verify_header` ตรวจลายเซ็น แล้ว `json.loads(raw)` เอง ทุกอย่างเป็น dict ธรรมดา ตรวจสอบง่าย
- กับดักที่ 3: ลำดับ error ต้องเป็น **signature ก่อน freshness** — ถ้าเช็ค stale ก่อน ลายเซ็นปลอมที่ใส่ `t=1` จะถูกรายงานเป็น "stale" ทั้งที่มันคือของปลอม
- โมดูลใหม่: `stripe_webhook.py` · `commerce_reconciliation.py` · `commerce_reporting.py` · `commerce_growth.py` · `scripts/libra_commerce_reconcile.py` + routes ใน app.py + runbook `docs/runbooks/libra-commerce-test-mode.md`
- **ตรรกะเงินที่บังคับด้วยเทสต์**: Payhip paid = `payment_pending` รายได้ 0 เสมอ · Stripe verified ที่ตรง id+จำนวน+สกุล = `paid_verified` · จำนวนไม่ตรง = `reconciliation_failed` + incident · refund ย้อนรายได้เฉพาะ `succeeded` · terminal refund เปลี่ยนใจไม่ได้ (เปิด incident แทน) · refund > gross ปฏิเสธ · `balance.available` = สังเกตเฉยๆ ห้ามสร้าง fee/payout item · payout = settlement ค้างที่ `pending_reconciliation` เพราะยังไม่มีแหล่ง balance-transaction ที่ได้อนุญาต · dispute = `manual_required`
- ค่าที่ไม่รู้ = `None` + flag `*_complete: false` **ห้ามใส่ 0** (0 ทำให้กำไรดูดีเกินจริง); สกุลเงินไม่รวมกันเด็ดขาด ไม่มี `converted_total`
- `commerce_growth.py` เป็น pure function `paid_spend_minor: 0` ทุกเส้นทาง; incident เรื่องเงินตัดหน้าทุกกฎการเติบโต
- tracking: `make_tracking_token(..., destination_kind, allowed_hosts)` — allowlist แยกต่อ kind, ปฏิเสธ userinfo (`https://payhip.com@evil.example`) และ fragment; **ยังไม่แปะ click_id ต่อท้าย URL** จนกว่าจะพิสูจน์ว่ามันรอดผ่าน checkout จริง; attribution = `unknown` ไม่ใช่ 0
- Verification: `pytest tests/ -q` = **785 passed / 8 skipped / 2 failed ที่พังอยู่ก่อนแล้ว**; ไม่มีการติดต่อ Payhip/Stripe จริงเลย ไม่มีการลงทะเบียน webhook ไม่มี cron ใหม่
- สถานะ: `implemented_test_mode` — ขั้นต่อไปเป็นงานมือของบุ๋ย (สร้างสินค้าใน Payhip, KYC+บัญชีธนาคาร Stripe, เชื่อม Payhip↔Stripe, ลงทะเบียน webhook, ใส่ secret ใน .env) แล้วค่อยทำธุรกรรมทดสอบ 1 รายการ

## 2026-08-22 (ดึกมาก) — Payhip "ออโต้ 100%" เท่าที่แพลตฟอร์มอนุญาต + เจอว่า hub ลิงก์ตายมาตลอด
- บุ๋ยสั่ง "ทำ payhip ออโต้ 100%" — ตรวจข้อเท็จจริงก่อน: **Payhip API มีแค่ coupons + license keys** (payhip.com/api-reference 22 ส.ค.) ไม่มี create product / webhook / sales list → ใช้ Playwright เหมือน KDP; Stripe รองรับไทย; KYC/2FA/OAuth connect ต้องคนทำครั้งเดียว
- **ด่านใหม่ที่สำคัญที่สุด**: `payhip_catalog.guard_book_for_payhip` ปฏิเสธเล่มที่ `kdp_select.status=Enrolled` — ขาย EPUB นอก Amazon ทั้งที่อยู่ใน KU = ผิด exclusivity = เสี่ยงบัญชีอีก; เล่มเก่า 39/64 อยู่ใน Select ห้ามเอาไป Payhip; เล่ม aquarelle ใหม่ไม่ได้ enroll (uploader ไม่ enroll; kdp_enroll_v2 ถูก freeze) → ขายได้
- ไฟล์ใหม่: `payhip_catalog.py` (guard/bundle/spec/record) · `payhip_admin.py` (Playwright: session 0600, SELECTORS dict เดียว, `--inspect` dump ฟอร์มจริง, before/after evidence, click ไม่ใช่ผล) · `stripe_admin.py` (ตรวจ sk_test_ + acct, webhook endpoint idempotent, เขียน secret ลง .env ไม่พิมพ์) · `scripts/payhip_publish.py` (orchestrator) · `scripts/commerce_setup_check.py` (readiness wizard) · `scripts/commerce_daily_report.py`
- `/growth/products/{slug}` หน้าสินค้าพร้อมลิงก์ติดตามไป Payhip (payhip_outbound + click_id, attribution=unknown); `/growth/out` รับ allowlist ต่อ kind
- cron ใหม่: reconcile ออฟไลน์ทุก 30 นาที + digest Telegram 09:35 (เงียบถ้าไม่มีอะไร)
- .env: seed เองได้เฉพาะ `LIBRA_COMMERCE_MODE=test`, `PAYHIP_ALLOWED_HOSTS`, `PAYHIP_WEBHOOK_TOKEN_TEST` (generated), `LIBRA_GROWTH_TRACKING_SECRET` (generated)
- ⚠️ **ค้นพบ**: `LIBRA_GROWTH_TRACKING_SECRET` ไม่เคยอยู่ใน environment ของ libra.service (unit ไม่มี EnvironmentFile, app ไม่ export) → หน้า `/growth/books/*` บน production คืน **503 มาตลอด** = ลิงก์ Content Hub ที่เคยโพสต์ "ตาย" ⇒ hub_events=0 ส่วนหนึ่งเพราะลิงก์ใช้ไม่ได้ ไม่ใช่แค่ไม่มีคนคลิก. แก้แล้ว: app.py export จาก .env ไป os.environ (setdefault) + restart → หน้า book คืน 200 แล้ว
- dry-run จริง: `payhip_publish.py --slug aquarelle-botanique-debutants-fr --price-minor 1290 --currency EUR --dry-run` → bundle 40.9MB (PDF+EPUB+LISEZ-MOI) ที่ data/payhip-bundles/ (gitignored)
- Verification: `pytest tests/ -q` = 816 passed / 8 skipped / 2 failed เดิม; libra.service restart แล้ว active; ยังไม่ติดต่อ Payhip/Stripe จริง (ไม่มีบัญชี)
- เหลือของบุ๋ย 3 ข้อ (ทำครั้งเดียว): สมัคร Payhip → สมัคร Stripe+KYC+ธนาคาร → กด Connect Stripe ใน Payhip แล้วใส่ค่าใน .env ตาม `scripts/commerce_setup_check.py`; จากนั้น `--inspect` ยืนยัน selectors ก่อน `--execute` ครั้งแรก

## 2026-08-22 (ดึกสุด) — Payhip login ติด reCAPTCHA → เปลี่ยนเป็น human-handoff
- บุ๋ยสมัคร Payhip แล้ว ส่ง credential มาในแชท → เก็บลง `.env` (chmod 600) ด้วย write_env_value ไม่พิมพ์ออกจอ
- หน้า login จริง = `/auth/login` (ไม่ใช่ /login → 404), ช่องอีเมล `input[name='login']` (#email_affil), password `#password_f`, ปุ่ม "Log in", มี reCAPTCHA v3 + fallback v2; แก้ SELECTORS แล้ว (probe: `manual_probes/probe_payhip_login_form.py`)
- **ผล login จริง**: Payhip บังคับ "I'm not a robot" checkbox (หน้าเขียนว่า "exceeding reCAPTCHA Enterprise free quota") — บราวเซอร์ทุกตัวบนเซิร์ฟเวอร์นี้ (Playwright/MCP) IP เดียวกัน ติดเหมือนกัน; **ไม่หลบ CAPTCHA** (กฎบ้าน + ToS + เสี่ยงบัญชีใหม่โดนแบน) → driver raise `captcha_manual_required`
- ทางที่ใช้: `scripts/payhip_upload_pack.py` สร้างโฟลเดอร์ `/root/downloads/payhip-<slug>/` (zip ลูกค้า 40.9MB, cover, product-text.txt, CHECKLIST-TH.txt, webhook URL) → บุ๋ยอัปโหลดเอง ~5 นาที/เล่ม → ส่ง URL `payhip.com/b/xxxx` กลับ → `scripts/payhip_record_product.py --slug --url` **เปิดหน้าสาธารณะตรวจว่ามีชื่อเล่มจริงก่อนบันทึก** (หลักฐาน ไม่ใช่แค่ลิงก์ที่แปะมา) → หน้า /growth/products/<slug> ขึ้นเอง
- ส่วนที่ยังออโต้ 100%: bundle/สเปก/ด่าน KDP Select, Stripe webhook (API), รับเงิน/กระทบยอด/รายงาน/ตัดสินใจ, หน้าสินค้า+tracking. ส่วนที่ต้องคนครั้งเดียวต่อเล่ม: กดอัปโหลดใน Payhip (เพราะ CAPTCHA)
- ทางเลือกถ้าบุ๋ยอยากออโต้เต็ม: ล็อกอินบนเครื่องตัวเองแล้วส่ง cookie session มา (ยังไม่ได้ทดสอบว่า Payhip ยอมรับ session ข้าม IP) — ไม่ได้ทำ
- ⚠️ แจ้งบุ๋ย: อย่าส่งรหัสผ่านในแชทอีก ให้พิมพ์ใส่ .env เองหรือบอกให้ผมสร้าง prompt รับแบบไม่แสดง; รหัสที่ส่งมาควรเปลี่ยนหลังตั้งค่าเสร็จ

## 2026-08-22 (ปิดท้าย) — Payhip + Stripe เชื่อมจริงแล้ว (test mode) ท่อทดสอบผ่าน
- บุ๋ยทำครบ: สมัคร Payhip · สมัคร Stripe + KYC + บัญชีกรุงไทย (THB) · Connect Stripe ใน Payhip · วาง webhook URL + ติ๊ก paid/refunded
- Stripe account จริง: `acct_1U76cEJUy2UX3wWt` (livemode=false); webhook endpoint `we_1U77OaJUy2UX3wWtGoHpBS8J` **สร้างอัตโนมัติโดย `scripts/commerce_setup_check.py --stripe`** พร้อม 8 events; signing secret เขียนลง .env เอง
- ปรับ setup check: ดึง `acct_…` จากคีย์เอง บุ๋ยจึง copy ค่าเดียว (`STRIPE_SECRET_KEY_TEST`)
- Radar = **Lite (ฟรี)** ตามที่แนะนำ; statement descriptor เดิม "LIBRA WINAI" แนะนำเปลี่ยนเป็นชื่อที่ลูกค้าจำได้ (กัน chargeback) — ยังไม่ยืนยันว่าบุ๋ยเปลี่ยนหรือยัง
- **ทดสอบท่อจริงผ่าน public URL**: signed event → `200 {"status":"accepted"}` เก็บลง ledger เป็น `verified` / `pending_reconciliation` (`no_matching_order` = ถูกต้อง เพราะยังไม่มี Payhip order) · forged signature → `400 signature_invalid` ⇒ nginx → app → ตรวจลายเซ็น → inbox ทำงานครบ (ลบ event ทดสอบออกแล้ว)
- `commerce_setup_check.py` = **ready: True** ทุกข้อ
- ⚠️ บุ๋ยส่ง secret key มาในแชท (test key) — ควร roll คีย์นี้ใน Stripe หลังใช้งานจริงเริ่ม และห้ามส่ง live key แบบเดียวกันเด็ดขาด
- เหลือขั้นเดียว: อัปโหลดสินค้าใน Payhip ด้วยชุดที่เตรียมไว้ `/root/downloads/payhip-aquarelle-botanique-debutants-fr/` แล้วส่ง URL `payhip.com/b/xxxx` กลับมา → `scripts/payhip_record_product.py` + เติม `PAYHIP_PRODUCT_IDS_TEST` (ตอนนี้ placeholder `pending-first-product`)

## 2026-08-22 (จบวัน) — สินค้าแรกขึ้นขายจริงบน Payhip: payhip.com/b/GDRi5
- บุ๋ยอัปโหลดสินค้าเองผ่าน Claude in Chrome (ส่วนขยายในบราวเซอร์บุ๋ย — ผ่าน CAPTCHA เพราะล็อกอินอยู่แล้ว); ผมส่ง prompt สำเร็จรูปให้วางในแผง Claude ด้านขวา
- `scripts/payhip_record_product.py` **เปิดหน้าสาธารณะตรวจจริง** → `title_found: true` (646KB HTML มีชื่อ "Aquarelle Botanique pour Début…") จึงบันทึก `commerce_products` เป็น live · €12.90
- `PAYHIP_PRODUCT_IDS_TEST` เปลี่ยนจาก placeholder เป็น `GDRi5,aquarelle-botanique-debutants-fr` (ต้องมี ไม่งั้น webhook Payhip จะปฏิเสธด้วย unknown_product)
- **ทดสอบครบวงจรจริง**: หน้า `/libra/growth/products/aquarelle-botanique-debutants-fr` → 200 · คลิกลิงก์ติดตาม → 307 ไป payhip.com/b/GDRi5 · บันทึก `payhip_outbound` + click_id 32 หลัก + `attribution_status: unknown` (ลบ event ทดสอบออกแล้ว hub_events=0)
- สถานะ: `commerce_setup_check` = ready True ทุกข้อ; pytest 820 passed / 8 skipped / 2 failed เดิม
- ⚠️ ยังไม่ได้ทำ **controlled test purchase** (ซื้อจริงด้วยบัตรทดสอบ Stripe 4242…) — เป็นด่านสุดท้ายก่อนขายจริงตาม runbook; ต้องพิสูจน์ delivery → Payhip event → Stripe match → refund → payout
- ⚠️ Payhip อาจใช้ Stripe test mode ไม่ได้ (Payhip ใช้ live checkout ของตัวเอง) — ต้องตรวจว่าจะทดสอบยังไงโดยไม่เสียเงินจริง ก่อนแนะนำบุ๋ยซื้อทดสอบ

## 2026-08-22 (ค่ำ) — เปิด LIVE MODE ตามคำสั่งบุ๋ย + เตรียมทดสอบซื้อจริง
- **ผลตรวจที่ทำให้ต้องเปิด live**: Payhip **ไม่มี test/sandbox mode เลย** (เอกสาร + หน้าเว็บจริงไม่มีร่องรอย) ทุกการซื้อคือเงินจริง ⇒ webhook test-mode ที่ตั้งไว้จะไม่มีวันได้รับ event จากการขายจริง (Stripe แยก test/live เด็ดขาด)
- Stripe account จริง `acct_1U76cEJUy2UX3wWt`: charges_enabled ✓ payouts_enabled ✓ details_submitted ✓ · TH/THB · capabilities: card_payments, **promptpay_payments**, transfers
- **สิ่งที่แก้ให้รองรับ live** (TDD ทุกจุด): `settings.py` อ่านคีย์ตามโหมด (`*_TEST`/`*_LIVE`) + `expect_livemode` · `stripe_webhook` ตรวจ `livemode` ต้องตรงโหมด **ทั้งสองทาง** (test event ตอน live ก็ถูกปฏิเสธ) และ `mode` ที่บันทึกมาจาก event ไม่ใช่ config · `payhip_webhook` mode ตามคอนฟิก แต่ยัง `unverified` เสมอ · ledger รับทั้ง 2 โหมด ปฏิเสธโหมดแปลก · reporting รายงานโหมดที่อยู่ใน ledger จริง (มีทั้งคู่ = `mixed`) · reconcile CLI ต้องระบุ `--mode` ชัดเจน · `verify_account(mode=…)` ประกาศโหมดชัด ไม่เดาจากคีย์
- **Payhip coupon API ใช้ได้**: `scripts/payhip_coupon.py` — กับดัก 2 อัน (1) Cloudflare 403 error 1010 ถ้าไม่มี browser User-Agent (2) API เป็น **form-encoded** ไม่ใช่ JSON (ส่ง JSON = `required_parameters` ทุกช่องหาย)
- สร้างโค้ด **TESTRUN95** (ลด 95%, จำกัด 1 ครั้ง, ผูก GDRi5) เรียบร้อย → ซื้อทดสอบ ~€0.65 (~25฿)
- seed live config ฝั่ง Payhip แล้ว: `PAYHIP_PRODUCT_IDS_LIVE`, `PAYHIP_WEBHOOK_TOKEN_LIVE` (URL ใหม่ ต้องเปลี่ยนใน Payhip Developer tab)
- ⛔ **ยังขาดอย่างเดียว**: `STRIPE_SECRET_KEY_LIVE` (`sk_live_…`) — บุ๋ยต้องใส่ .env เอง ห้ามส่งผ่านแชท; หลังใส่แล้วรัน `scripts/commerce_setup_check.py --stripe` จะสร้าง live webhook + เขียน `STRIPE_WEBHOOK_SECRET_LIVE` ให้เอง
- pytest 837 passed / 8 skipped / 2 failed เดิม

## 2026-08-22 (ค่ำ-2) — LIVE MODE ทำงานจริงแล้ว + วิธีจัดการ sk_live ที่ปลอดภัย
- บุ๋ยส่ง `sk_live_` มาในแชท (เตือนแล้วแต่ส่งมา) → ใช้ทำงานให้จบทันที แล้ว **ลบออกจาก .env** เพราะ **runtime ไม่ต้องใช้ secret key เลย** — ระบบแค่ verify ลายเซ็นด้วย `STRIPE_WEBHOOK_SECRET_LIVE` + เทียบ `STRIPE_EXPECTED_ACCOUNT_LIVE` ⇒ secret key มีไว้ตอน setup ครั้งเดียวเท่านั้น **บอกบุ๋ยให้ roll key ทิ้งได้เลย**
- ปรับ `commerce_setup_check` ให้ readiness ขึ้นกับ webhook secret + account id (ไม่ใช่ secret key) → เก็บ key ไว้ในเครื่องนานๆ ไม่มีเหตุผล
- live webhook endpoint: `we_1U79DAJUy2UX3wWtniapHPTz` (8 events) · account `acct_1U76cEJUy2UX3wWt`
- **บั๊ก SDK ที่เจอ**: `stripe.Account.retrieve()` ไม่มี field `livemode` (มันเป็นคุณสมบัติของ request ไม่ใช่ของ account) → `verify_account` เดิม fail `mode_mismatch` ตอน live. แก้: ถ้า livemode เป็น None ให้ยึด prefix ของคีย์ (`sk_live_`/`sk_test_`) เป็นตัวชี้ขาด
- **บั๊กจริงที่เกือบทำยอดขายหาย**: `_apply_stripe_payment` ฮาร์ดโค้ด `event["mode"] != "test"` → live payment จะค้าง `unverified_payment_event` ตลอดกาล = ขายได้จริงแต่ยอดไม่ขึ้น **แก้แล้ว** + เทสต์ live payment/refund
- **พิสูจน์ท่อ live จริงผ่าน public URL**: live signed → `200 accepted` เก็บเป็น `mode=live, verified` · test-mode event → `403 wrong_mode` · ลายเซ็นปลอม → `400 signature_invalid` (ล้าง ledger หลังทดสอบแล้ว events=0 incidents=0)
- `.env` ตอนนี้: `LIBRA_COMMERCE_MODE=live`, มี `*_LIVE` ครบ, **ไม่มี** `STRIPE_SECRET_KEY_LIVE`
- ⚠️ ค้าง: บุ๋ยต้องเปลี่ยน webhook URL ใน Payhip เป็นโทเคน LIVE (`PAYHIP_WEBHOOK_TOKEN_LIVE`) ไม่งั้น event จาก Payhip จะโดนปฏิเสธ 404
- pytest 840 passed / 8 skipped / 2 failed เดิม

## 2026-08-22 (ค่ำ-3) — ⛔ พบข้อจำกัดถาวร: Payhip (GB) + Stripe ไทย เก็บค่าคอมไม่ได้
- หน้าจ่ายเงินจริงขึ้นเตือน: **"Stripe doesn't currently support application fees for platforms in GB with connected accounts in TH"**
- ตรวจแล้ว: Stripe Connect **ไม่รองรับ application fee ข้ามคู่ประเทศ GB↔TH** (Payhip เป็นบริษัทอังกฤษ, บัญชีเราไทย) — Payhip ใช้ application fee เก็บค่าคอม 5% (แผนฟรี) จึงหักไม่ได้
- ไม่ใช่บั๊กชั่วคราวและแก้ฝั่งเราไม่ได้ — เป็นข้อจำกัดระดับ Stripe/ประเทศ
- **ทางเลือกที่ตรวจแล้ว**:
  1. **PayPal ใน Payhip** — Payhip รองรับ PayPal + อีก 1 processor พร้อมกัน; PayPal เก็บค่าคอมของ Payhip ได้คนละกลไก (ไม่ใช้ application fee) ⇒ น่าจะใช้ได้ **แต่ยังไม่ได้ทดสอบจริง** และเราไม่มีบัญชี PayPal ธุรกิจ
  2. **อัปเป็น Payhip Pro $99/เดือน (0% fee)** — ถ้าไม่มีค่าคอมก็ไม่ต้องใช้ application fee (สมมติฐาน ยังไม่ยืนยัน) แต่ $99/ด. = ~3,600฿ ไม่คุ้มเลยเมื่อยอดขายยัง $0
  3. **ขายตรงด้วย Stripe Payment Links ของเราเอง** — ไม่ผ่านตัวกลาง ไม่มี application fee, เงินเข้าบัญชีเราตรง, เสียแค่ค่าธรรมเนียม Stripe; ต้องทำระบบส่งไฟล์เอง (เรามี webhook + ledger อยู่แล้ว ต่อเพิ่มไม่มาก)
  4. Gumroad / Lemon Squeezy (merchant of record) — ต้องตรวจว่ารองรับผู้ขายไทยไหม
- **ยังไม่ได้ซื้อทดสอบ** — หยุดบุ๋ยไว้ก่อนกด Buy Now; คูปอง TESTRUN95 ยังไม่ถูกใช้ (คำนวณถูก €12.90→€0.64)
- Payhip pricing: ฟรี 5% · Plus $29/ด. 2% · Pro $99/ด. 0%

## 2026-08-22 (ค่ำ-4) — ตัดสินใจย้ายไป Lemon Squeezy (merchant of record)
- ตัดทางเลือกทีละอัน: PayPal ไทยใช้ไม่ได้แล้ว (บุ๋ยยืนยัน) · Payhip Pro $99/ด. ไม่คุ้มเมื่อยอด $25/6สัปดาห์ · Xendit ใน Payhip เน้นผู้ซื้อ SEA ไม่เหมาะลูกค้าฝรั่งเศส
- **บุ๋ยเปิดหน้า docs ให้แล้ว: Lemon Squeezy รองรับผู้ขายไทย ✓** (เว็บเขาบล็อก 403 ทุก path จากเซิร์ฟเวอร์เรา — ต้องให้บุ๋ยเปิดดูแทน)
- เหตุผลที่ MoR สำคัญ ไม่ใช่แค่เรื่องค่าคอม: **ขายอีบุ๊คให้ผู้บริโภค EU ต้องเก็บ+นำส่ง VAT ตั้งแต่ยูโรแรก ไม่มีขั้นต่ำ** — ที่ผ่านมา Amazon เป็นผู้ขายตามกฎหมายจึงจัดการให้ ถ้าขายตรงเองภาระตกที่บุ๋ย; Lemon Squeezy เป็น MoR = รับผิดชอบ VAT แทนทั้งหมด
- ค่าธรรมเนียมเทียบที่ €12.90: LS 5%+$0.50 ≈ €1.11 (รวม payment processing + VAT compliance) vs Payhip+Stripe ≈ €1.40 (ยังต้องจัดการ VAT เอง) ⇒ LS ถูกกว่าและปลอดภัยกว่า
- **LS มี test mode จริง** (ต่างจาก Payhip) → ทดสอบครบวงจรได้โดยไม่เสียเงิน
- webhook LS: header `X-Signature` = HMAC-SHA256 hex ของ raw body ด้วย signing secret; payload มี `meta.event_name`, `meta.test_mode`, `meta.custom_data`, `data.attributes` (identifier UUID, subtotal, tax, total, total_usd, currency, status/status_formatted, user_email, first_order_item)
- Stripe ซื้อ Lemon Squeezy ปี 2024 → กำลังรวมเป็น Stripe Managed Payments
- **ที่ต้องเขียนใหม่**: `lemonsqueezy_webhook.py` + catalog adapter (~20% ของงาน); **ที่ใช้ต่อได้ทั้งหมด**: commerce_ledger, reconciliation, reporting, growth, routes, CLI (~80%)
- Payhip: ไม่ลบทิ้ง เก็บสินค้า GDRi5 ไว้ก่อน (ยังไม่มีใครซื้อ) — คูปอง TESTRUN95 ยังไม่ถูกใช้

## 2026-08-22 (กลางคืน) — ต่อ Lemon Squeezy สำเร็จ ท่อทำงานจริงแล้ว
- ร้าน **WKBUI** `wkbui.lemonsqueezy.com` · store id **457485** · สกุล THB · ประเทศ TH · user winai363@gmail.com
- **LS มี API เต็มรูปแบบ** (ต่างจาก Payhip): auth ผ่าน Bearer + header `Accept/Content-Type: application/vnd.api+json`; ตั้ง webhook เองผ่าน API ได้ → **ไม่ต้องใช้บราวเซอร์เลย** (แก้ปัญหา CAPTCHA ที่เจอกับ Payhip)
- สร้าง webhook **128617** ผ่าน API: events `order_created, order_refunded, subscription_*` → `/libra/api/webhooks/lemonsqueezy`; signing secret สุ่มเองเก็บใน `.env` (`LEMONSQUEEZY_WEBHOOK_SECRET`, `LEMONSQUEEZY_STORE_ID`)
- **โมเดลความจริงต่างจาก Payhip/Stripe**: LS เป็น merchant of record = เป็นผู้ขายตามกฎหมายเอง ⇒ order ที่เซ็นลายเซ็นถูกต้อง **คือ** หลักฐานเงิน ไม่มี processor ที่สองให้จับคู่ ⇒ ลายเซ็นคือด่านเดียว (HMAC-SHA256 hex ของ raw body ใน header `X-Signature`)
- **กฎภาษีที่ใส่ไว้**: `tax_minor` ที่ LS เก็บและนำส่งแทนเรา **ไม่ใช่รายได้เรา** → บันทึก gross เป็นยอดหักภาษีแล้ว และแสดง `tax_minor` แยกใน totals (เพิ่มคอลัมน์ `tax_minor` ใน commerce_orders)
- refund ใช้ id เดียว `refund:<order_id>` → replay ไม่สร้างซ้ำ; `meta.test_mode` กำหนด mode ของ event เอง (config ไม่ทับ)
- ไฟล์ใหม่: `lemonsqueezy_webhook.py` + route `/api/webhooks/lemonsqueezy` + fixtures + เทสต์ 17 ตัว
- **พิสูจน์ผ่าน public URL จริง**: signed → 200 accepted → order `paid_verified` 50000 THB slug ถูกต้อง · ลายเซ็นปลอม → 400 · ไม่มีลายเซ็น → 400 (ล้าง ledger แล้ว)
- pytest 861 passed / 8 skipped / 2 failed เดิม
- ⚠️ ค้าง: **identity verification ใน LS ยัง Action Required** (ต้องคน) — ยังรับเงินจริงไม่ได้จนกว่าจะผ่าน แต่ test mode ใช้ได้เลย; ยังไม่ได้สร้างสินค้าใน LS

## 2026-08-22 (ดึก) — ✅ ทดสอบขายครบวงจรผ่านหมด (Lemon Squeezy test mode, ฟรี)
- **ซื้อทดสอบสำเร็จ**: order `3f61d376…` → webhook เข้า → `verified` → `paid_verified` → slug จับคู่ถูกอัตโนมัติจาก `custom_data` ที่ฝังใน checkout ที่สร้างผ่าน API
- **บุ๋ยยืนยันได้รับอีเมล + ไฟล์แล้ว** ⇒ ฝั่งส่งมอบสินค้าใช้ได้จริง
- ⚠️ **ตัวเลขที่ต้องรู้**: ตั้งราคา ฿490.00 แต่ order จริง = **฿490.11** — LS คิดเงินภายในเป็น USD (rate 0.0306463) แล้วแปลงกลับ ⇒ ปัดเศษ 2 ทาง. ระบบเราบันทึกตรงกับ LS ทุกหลัก **ไม่ใช่บั๊ก** และตอน refund คืนได้สูงสุด ฿490.10 (LS หักเศษ)
- **ทดสอบคืนเงินผ่าน API สำเร็จ**: `POST /v1/orders/{id}/refund` → order เป็น `refunded` · refund row เดียว `refund:<order_id>` · summary: gross 49011 / refunded 49011 / **net 0** / incidents 0 · Telegram digest แสดงถูกต้อง
- **บั๊กที่เจอ+แก้ 2 จุด**: (1) `record_product` ไม่อัปเดตคอลัมน์ `provider` ตอนย้าย storefront → ยอดขาย LS จะถูกนับเป็น Payhip (2) หน้า `/growth/products/` ฮาร์ดโค้ด `destination_kind="payhip"` → 500 เมื่อย้ายไป LS. แก้ให้ CTA ตามผู้ให้บริการจริงของสินค้า + เพิ่ม `lemonsqueezy` เข้า allowlist (เฉพาะ `wkbui.lemonsqueezy.com` โดเมนเดียว — subdomain อื่น = ร้านคนอื่น ปฏิเสธ)
- หน้าขายจริง: `/libra/growth/products/aquarelle-botanique-debutants-fr` → ปุ่ม "Acheter — 490.00 THB" → 307 ไป LS checkout · บันทึก `lemonsqueezy_outbound` + click_id · **ไม่โชว์ URL ปลายทางในหน้า** (ผ่านลิงก์ติดตามเท่านั้น)
- ล้าง ledger ทั้งหมดแล้ว (events/orders/refunds/incidents = 0) พร้อมรับของจริง
- pytest 868 passed / 8 skipped / 2 failed เดิม
- ⏳ ค้างอย่างเดียว: **identity verification = In Review** ที่ LS → พอผ่านแล้วกด Store activation ถึงรับเงินจริงได้

## 2026-08-22 (บ่าย-เย็น) — ✅ หนังสือขึ้น KDP สำเร็จ + แก้บั๊กหมวดหมู่ที่บล็อกมาทั้งวัน
- **อัปโหลดล้มเหลว 2 รอบ (09:00, 13:00)** ก่อนหน้านี้: `0 categories matched — cancelled` แล้วค้างพยายามคลิก "Leatherwork & Hidework" 30 วิ → timeout → exit 1 (คิว RETAINED ไม่หาย ไม่มีผลเสียกับบัญชี)
- **รากของบั๊ก**: `"general"` อยู่ใน `_STOP` ของ `kdp_categories.py` ⇒ `_tokens("General")` = set ว่าง ⇒ (ก) `_path_segments` **ตัด segment ท้ายทิ้ง** ("Art > Painting > General" เหลือ "Art > Painting") (ข) leaf_tokens fallback เป็น {painting} ⇒ checkbox ที่ชื่อ "General" ตรงหน้าได้คะแนน 0 ⇒ ทั้ง 3 หมวดตก ⇒ cancel ⇒ modal ค้างบังปุ่มอื่น
- **แก้**: เพิ่ม `_leaf_tokens()` (ไม่ตัด stopword — ชื่อ leaf คือชื่อหมวดจริง) · `_path_segments` ตัด prefix เฉพาะด้านหน้า เก็บ segment ท้ายเสมอ · `_score(..., leaf=True)` ใช้ leaf tokens ทั้งสองฝั่ง · เทสต์ใหม่ 13 ตัว
- **บั๊กที่ 2**: หมวด `Arts & Photography > Art > Techniques` **ไม่ใช่ leaf** (เป็น branch ที่มี Basketry/Beadwork ใต้มัน) → ไม่มี checkbox ให้ติ๊ก. เปลี่ยนเป็น `Instruction & Reference > Study & Teaching` (leaf จริง) + เพิ่มเทสต์ที่ตรวจว่าทุกหมวดของเล่มที่รออัปเป็น leaf จริงในทรี
- **ผลอัปโหลดจริง**: `✅ Published successfully!` · **kdp_book_id A2HGRQ4KXYKLSA** · 3 หมวดติดครบ (match 1.00 ทั้งหมด) · AI disclosure ตั้งถูก (text: entire work / images: AI-generated / translations: none) · royalty 70% · ราคาตั้งแล้ว · status=uploaded
- **ปิดข้อยกเว้นทันทีตามกฎ**: `APPROVED_UPLOADS = {}` (ว่างแล้ว) + cron คิว PAUSED กลับ ⇒ freeze กลับมาปิดสนิท ไม่มี auto-unlock เล่มถัดไป
- เทสต์ freeze ปรับให้ทำงานกับ allowlist ว่าง (ใช้ fixture ชั่วคราวแทน) + เพิ่ม `test_nothing_is_authorised_by_default`
- ⏳ รอ Amazon review (ปกติ 24-72 ชม.) → ได้ ASIN แล้วเล่มจะขึ้นร้าน

## 2026-08-22 (ค่ำ) — 🔴 Amazon บล็อกเล่ม aquarelle = บล็อกครั้งที่ 5 ของบัญชี → ปิดเลนเล่มใหม่ถาวร
- อีเมล KDP 19:52: `Aquarelle Botanique pour Débutants ... (ID: 67406856)` → "we won't be accepting your submission for publication because the book(s) might result in a disappointing customer experience" (ข้อความเดียวกับบล็อก 4 ครั้งก่อนเป๊ะ)
- **นี่คือหลักฐานชี้ขาด**: เล่มนี้แก้ทุกอย่างที่เคยสงสัยว่าเป็นสาเหตุแล้ว — ภาพสาธิต 12 รูปในหน้าที่ถูกต้อง, editorial 8/8 ทุกมิติ, fact check supported, อ้างอิง 13 รายการมี URL, ปกมาตรฐาน v2, หมวด leaf ถูกทั้ง 3, ไม่ซ้ำเล่มเดิมในบัญชี, นิชเลือกจากยอดขายจริง → **ยังโดนภายใน ~4 ชม.หลังอัปโหลด** ⇒ ตัวแปรที่เหลือคือ **AI disclosure (text: entire work) + ประวัติบัญชี 4 บล็อก** ไม่ใช่คุณภาพเนื้อหา
- สรุปเชิงกลยุทธ์: **KDP เลนเล่มใหม่ = ตายถาวรสำหรับบัญชีนี้** ไม่ใช่ปัญหาที่แก้ได้ด้วยการทำเล่มให้ดีขึ้น ทดลองซ้ำ = จ่ายค่า API + เพิ่มความเสี่ยงปิดบัญชี ~38 เล่มที่เหลือ
- **ไม่ appeal ไม่ reply ไม่ resubmit** ตามกฎถาวร (ทำไปแล้ว 0 action ฝั่ง Amazon)
- state ที่เช็คแล้วหลังรู้ผล (ไม่มีอะไรจะยิงซ้ำ): `APPROVED_UPLOADS = {}` · `/root/kdp/queue.txt` ว่าง · cron คิว 09:00/13:00 PAUSED ทั้งคู่ · cron ที่เหลือของ Libra เป็น read-only/bookkeeping
- bookkeeping: `/root/kdp/aquarelle-botanique-debutants-fr/listing.json` → `live_status=BLOCKED` + `blocked{date,reason,decision,note}`; `CLAUDE.md` → block count 4→5 + เปลี่ยนหัวข้อข้อยกเว้นเป็นผล FAIL + ห้ามเสนอเล่มใหม่อีก
- ✅ ทางออกที่เหลือของเล่มนี้ (งานไม่เสียเปล่า): EPUB/PDF พร้อมขาย ไม่ได้ enroll KDP Select → เอาขึ้น Lemon Squeezy ได้ทันทีโดยไม่ผิด exclusivity — รอบุ๋ยสั่ง

## 2026-08-24 (เย็น) — Lemon Squeezy ยังไม่อนุมัติร้าน: ทำไฟล์ตัวอย่างสาธารณะ + ร่างอีเมลตอบ
- บุ๋ยส่งภาพอีเมล LS (22 ส.ค.) "Your application has been received" — เขาขอ **ตัวอย่างสินค้า/วิดีโอเดโม + URL ธุรกิจ** เพื่อเร่งอนุมัติร้าน; ตราบใดที่ยังไม่อนุมัติ = รับเงินจริงไม่ได้ (test mode ใช้ได้ไปแล้ว)
- ตรวจสถานะจริงผ่าน LS API: store **457485 WKBUI** (TH/THB, plan free, total_sales 0) · product **1307967** `published` ฿490 · variant 2045626 **pending** · ไฟล์ส่งมอบ 2 ไฟล์ (epub 19.6MB + pdf 19.4MB) `published` — ฝั่งเราพร้อมหมด เหลือแค่รีวิวของ LS
- **ทำไฟล์ตัวอย่างฟรี 16 หน้า**: `gs -dFirstPage=1 -dLastPage=16 -dPDFSETTINGS=/ebook` → `/root/kdp/aquarelle-botanique-debutants-fr/sample.pdf` (150KB, มีภาพสาธิต 4 รูป)
- **route สาธารณะใหม่** `GET /growth/products/{slug}/sample.pdf` (app.py) — เสิร์ฟเฉพาะ slug ที่เป็นสินค้า `live` จริงในแค็ตตาล็อก (กันอ่านโฟลเดอร์หนังสือมั่ว) + ลิงก์ "Lire un extrait (PDF)" โผล่บนหน้าขายเมื่อมีไฟล์เท่านั้น (placeholder `{{SAMPLE}}` ใน `templates/hub_book.html`; หน้า `/growth/books/{slug}` ต้องส่ง `SAMPLE: ""` ด้วย ไม่งั้น render_hub_page โยน KeyError = 500)
- TDD: 5 เทสต์ใหม่ใน `tests/test_product_hub_page.py` (RED ก่อน) · เทสต์รวม **886 passed / 8 skipped / 2 failed เดิม**
- ตรวจของจริงหลัง restart: หน้าขาย 200 + มีลิงก์ตัวอย่าง · `…/sample.pdf` = 200 `application/pdf` 149,896 ไบต์
- **ร่างอีเมลตอบ LS**: `/root/downloads/lemonsqueezy-reply.txt` — บุ๋ยต้องกด Reply เอง (คอนเนคเตอร์ Gmail ถูกปิดสิทธิ์ในเซสชันนี้ ส่งแทนไม่ได้) · ในร่างมีข้อ 7 บอกตรงๆ ว่าใช้ AI ช่วยผลิต (แนะนำให้คงไว้ — โกหกผู้ให้บริการรับเงิน = เสี่ยงปิดร้าน/ยึดยอดทีหลัง)

### เพิ่มเติม 24 ส.ค. (18:45) — ✅ ตอบอีเมล Lemon Squeezy ไปแล้ว (ส่งจริงจากกล่อง winai363@gmail.com)
- บุ๋ยเปิดสิทธิ์ Gmail connector ให้ (ต้องรันคำสั่งเองด้วย `!` — **AI แก้ `~/.claude/settings.json` เองไม่ได้ ระบบบล็อก**)
- พบว่า LS ตอบกลับมาแล้วเมื่อ 24 ส.ค. 11:06 UTC (18:06 ไทย) โดย Suhasini: ขอ **ไฟล์ PDF/EPUB ฉบับเต็ม + ราคา** เพื่อตรวจว่าสินค้าตรงนโยบาย ⇒ คำขอเปลี่ยนจากเดิม (ตัวอย่าง+URL) ร่างเก่าใน `/root/downloads/lemonsqueezy-reply.txt` จึงใช้ไม่ตรงแล้ว
- ไฟล์ใหญ่ 20MB/ไฟล์ แนบอีเมลไม่ได้ (Gmail cap 25MB รวม) → ทำ **ลิงก์รีวิวลับ** แทน: `/var/www/ls-review/043a5ac685265e95273c39cca2ca79f2/` + บล็อก nginx `location /ls-review/` (alias, `autoindex off`) — ตรวจจริง: PDF/EPUB/ตัวอย่าง = 200 ครบ 3 ไฟล์, เปิดดูรายชื่อไฟล์ = 403
- ตอบไปในเธรดเดิม (message `1a03393f019e5c3c`, thread `1a0286e9e4cbfaa5`): ลิงก์ 3 ไฟล์ + ราคา ฿490 ครั้งเดียว + ยืนยันว่าไม่มี subscription/ของส่งจริง + ลิงก์ร้าน/หน้าขาย + บอกตรงๆ ว่าใช้ AI ช่วยผลิตแล้วตรวจแก้เอง + เสนอส่งเป็นไฟล์แนบถ้าเขาต้องการ
- 🧹 **ต้องลบทิ้งเมื่อร้านอนุมัติแล้ว**: โฟลเดอร์ `/var/www/ls-review/` + บล็อก `location /ls-review/` ใน `/etc/nginx/sites-enabled/newton` (ลิงก์นี้แจกหนังสือเต็มเล่มฟรีให้คนที่รู้ URL)

### เพิ่มเติม 24 ส.ค. (19:10) — ตัวเฝ้าสถานะร้าน Lemon Squeezy (cron 30 นาที → Telegram)
- `scripts/lemonsqueezy_watch.py` ดึงจาก LS API แล้วเทียบ fingerprint 5 ค่า: plan/ยอดขาย/รายได้ของร้าน · status ของสินค้า · status ของ variant → เปลี่ยนเมื่อไหร่ยิง Telegram บอก "ก่อน → หลัง" พร้อมเตือนให้ลบลิงก์รีวิว
- **กฎในตัวสคริปต์**: ถ้าส่ง Telegram ไม่สำเร็จ **ห้ามบันทึก state ใหม่** (ไม่งั้นการเปลี่ยนแปลงครั้งเดียวที่รอจะหายไปเงียบๆ) · API ล่มแจ้งเตือนครั้งเดียวตอนพลาดครบ 3 ครั้งติด ไม่สแปม · ไม่เดาว่า field ไหน = "อนุมัติแล้ว" รายงานตามจริง
- Telegram ใช้ `HQ_BOT_TOKEN`+`HQ_CHAT_ID` จาก `/root/loom/.env` (TELEGRAM_BOT_TOKEN ยัง revoke อยู่) — ทดสอบส่งจริงแล้วเข้า ✅
- cron: `*/30 * * * * /usr/bin/python3 /root/libra/scripts/lemonsqueezy_watch.py >> /root/libra/logs/ls-watch.log` (ต้องใช้ path เต็ม — cron cwd = /root ไม่ใช่ /root/libra)
- เทสต์ 7 ตัวใน `tests/test_lemonsqueezy_watch.py`; รวมทั้งชุด 893 passed / 2 failed เดิม
- ⚠️ **ตัวนี้เฝ้า "สถานะร้าน" ไม่ได้เฝ้า "อีเมลตอบกลับ"** — Gmail connector ใช้ได้เฉพาะในเซสชันแชท (cron เรียกไม่ได้) ถ้าจะเฝ้าอีเมลจริงต้องมี app password ของ winai363@gmail.com แล้วต่อ IMAP

### เพิ่มเติม 24 ส.ค. (19:15) — ตัวเฝ้าอีเมลตอบกลับผ่าน IMAP (cron 10 นาที → Telegram)
- `scripts/mail_watch.py` + cron `*/10` — อ่านกล่อง Gmail ตรงผ่าน IMAP (imap.gmail.com) เพราะ **Gmail connector ใช้ได้เฉพาะในเซสชันแชท cron เรียกไม่ได้**
- คอนฟิก `/root/.config/mail-watch/imap.env` (chmod 600): `IMAP_USER` · `IMAP_APP_PASSWORD` (⛔ ว่างอยู่ รอบุ๋ยใส่เอง ห้ามส่งผ่านแชท) · `WATCH_SENDERS=lemonsqueezy` (เพิ่มผู้ส่งอื่นได้ คั่นจุลภาค) — ยังไม่ใส่รหัส = สคริปต์ออก exit 2 พร้อมข้อความบอก ไม่พังเงียบ
- พฤติกรรม: รอบแรกจำ UID ล่าสุดเฉยๆ ไม่ยิงเมลเก่าย้อนหลัง · เมลใหม่จากผู้ส่งที่เฝ้า → Telegram (ผู้ส่ง/เรื่อง/เนื้อความ 500 ตัวอักษรแรก ตัดส่วน quote ทิ้ง) · เมลอื่นเลื่อน cursor เงียบๆ · **ส่ง Telegram ไม่สำเร็จ = ไม่เลื่อน cursor** (รอบหน้ายิงซ้ำ) · อ่านกล่องไม่ได้ 3 ครั้งติดเตือนครั้งเดียว
- กับดักที่กันไว้ในโค้ด: Gmail ตอบ `UID n:*` ด้วยเมลล่าสุดเสมอแม้ไม่มีของใหม่ → ต้องกรอง `uid <= last_uid` ทิ้งเอง ไม่งั้นเตือนซ้ำทุก 10 นาที
- เทสต์ 10 ตัว `tests/test_mail_watch.py`

### แก้ 24 ส.ค. (19:25) — ⭐ cron เรียก Gmail connector ได้จริง (ที่บอกว่าไม่ได้ = ผิด) → ไม่ต้องใช้ App password
- ทดสอบตรงๆ: `claude -p "..." --allowedTools mcp__claude_ai_Gmail__search_threads --output-format json` รันจาก shell ปกติ **อ่านกล่องจดหมายได้** ⇒ ข้อความในเอกสารที่ว่า connector ของ claude.ai "อาจไม่มีใน headless/cron" ไม่เป็นจริงบนเครื่องนี้
- ตัวที่ใช้จริงตอนนี้: **`scripts/mail_watch_connector.py`** + cron `*/20` — ให้โมเดลอ่านเมลอย่างเดียว (คืน JSON array) ส่วนการตัดสินว่าอันไหนใหม่/ควรเตือน อยู่ในสคริปต์ทั้งหมด ไม่ปล่อยให้โมเดลตัดสิน
- กันซ้ำ/กันหาย: id ที่เคยเตือนแล้วเก็บใน `data/mail-watch-connector-state.json` (200 ล่าสุด) · เมลที่เราส่งเอง (winai363@) ไม่นับ · รอบแรกจำเฉยๆ ไม่ยิงย้อนหลัง · **ส่ง Telegram ไม่สำเร็จ = ไม่ mark ว่าเห็นแล้ว** · claude/เน็ตล่ม 3 ครั้งติดเตือนครั้งเดียว
- ทดสอบจริงครบวง: dry-run อ่านได้ 10 เมล → baseline → ลบ id อีเมลของ Suhasini ออกแล้วรันใหม่ → **Telegram เข้าจริง** → id กลับเข้า seen (ไม่เตือนซ้ำ)
- `scripts/mail_watch.py` (IMAP) **เก็บไว้เป็นตัวสำรอง ไม่มี cron** — ใช้เมื่อ connector มีปัญหา ต้องเติม App password ใน `/root/.config/mail-watch/imap.env` ก่อน
- ⚠️ เจอ cron ของโปรเจกต์อื่นที่น่าจะพัง (ไม่ได้แก้ ไม่ใช่งานนี้): `5 8 * * * /usr/bin/python3 watch.py digest >> /root/toeic-sale/data/watch.log` — ไม่มี `cd /root/toeic-sale` นำหน้า จะรันจาก /root แล้วหาไฟล์ไม่เจอ

### แก้ 26 ส.ค. (20:xx) — สลับออกจาก Claude connector เพราะติด weekly limit → กลับมาใช้ IMAP
- Telegram เตือน `อ่านกล่องอีเมลไม่ได้ 3 ครั้งติด: claude exited 1` เพราะ cron `scripts/mail_watch_connector.py` เรียก Claude CLI แล้วติด weekly limit (`resets Aug 29, 8am Asia/Bangkok`)
- GPT API แทนตรงๆ ไม่ได้ เพราะ GPT API ไม่มีสิทธิ์อ่าน Gmail connector; ถ้าไม่มี Gmail API/IMAP credential เพิ่ม โมเดลช่วยได้แค่สรุป/แปลงข้อความหลังจากมีอีเมลแล้ว
- สลับ crontab แล้ว:
  - disabled: `*/20 * * * * /usr/bin/python3 /root/libra/scripts/mail_watch_connector.py ...`
  - active: `*/10 * * * * /usr/bin/python3 /root/libra/scripts/mail_watch.py >> /root/libra/logs/mail-watch.log 2>&1  # libra-mail-watch-imap`
- บุ๋ยให้ Gmail App Password แล้ว; ใส่ใน `/root/.config/mail-watch/imap.env` แบบไม่พิมพ์ secret ออกมา. `scripts/mail_watch.py --check` login ผ่านกับ `winai363@gmail.com`
- กับดักรอบแรก: `last_uid=0` ทำให้ `mail_watch.py` อ่าน inbox ตั้งแต่เมลแรกและช้ามาก; หยุดรอบนั้นแล้วตั้ง baseline จาก UID ล่าสุดโดยตรง (`last_uid=6064`) เพื่อไม่ยิงเมลเก่าย้อนหลัง
- เทสต์: `pytest tests/test_mail_watch.py tests/test_mail_watch_connector.py -q` ผ่าน 21 ตัว; หลังตั้ง baseline รัน `scripts/mail_watch.py` สำเร็จ ไม่มี error

## 2026-09-07 — ปิดงานรื้อระบบตรวจคุณภาพและรายงานภายใน
- ยืนยันสิทธิ์ ai-work ว่างก่อนเริ่ม. ปิดงานค้าง editorial/visual/catalogue; ผูกผลreviewกับhashต้นฉบับก่อนเรียกโมเดล, ตรวจคะแนน/คำตัดสิน/URLซ้ำ, fictionอาศัยประเภทที่ประกาศ. ไม่เชื่อ passedเก่าหรือเติมhashให้ผลเก่าย้อนหลัง
- ตรวจ64เล่ม: LIVE38 BLOCKED5 UNKNOWN21 ตามไฟล์ท้องถิ่น. ทุกเล่มมีข้อแก้หรือหลักฐานขาด; 60เล่มขาดhashผลreview ไม่ใช่ข้อพิสูจน์ว่าเนื้อหาทั้ง64เล่มผิด. เทียบhash1359ไฟล์ก่อนหลังไม่เปลี่ยน
- Smartphone FRไม่มีภาพเนื้อใน; aquarelle FR12ภาพแต่ภาพในบทสาธิต2/12. แก้ข้อสรุปเก่า22ส.ค.: ยังไม่ทราบสาเหตุบล็อก ไม่ถือว่าAI disclosure/ประวัติบัญชีเป็นเหตุที่พิสูจน์แล้ว
- Dashboard/APIใช้freezeจริง ซ่อนแผนกรกฎาคม/โปรโม/วันส่งใหม่/experimentที่ยกเลิก; วันที่ยอดตรงprofitAPI. Regression2ข้อfailก่อนแก้ Full985ผ่าน8skip และfreeze/dashboard48ผ่านหลังปรับข้อความบล็อกเป็น5
- Restartlibraแล้วactive; browserdesktop/mobileไม่มีJSerror/overflow. แผนเก่าซ่อนและKDPFROZENชัด. ตรวจโค้ดแยก2รอบไม่พบmaterialbug
- รายงาน /root/downloads/libra-audit-2026-09-07-final/; สรุป docs/libra-rebuild-completion-2026-09-07.md. ไม่แก้ต้นฉบับ/ไม่ยิงKDP/ไม่เปิดcronผลิต/ไม่ใช้APIโมเดลเสียเงินทดสอบ
- KDP TOTAL FREEZEคงเดิม. งานระบบภายในจบ แต่การแก้เนื้อหา/ตรวจภาษา-ความจริง-สิทธิ์รายเล่มยังไม่ได้ทำ และเป้ารายได้ใหม่ยังไม่ระบุ

## 2026-09-12 (รอบห้า) — เตรียมเปิดใช้ organic ให้ครบ ยังไม่เปิด (รอ Pinterest verify)
- ทำเฉพาะงานก่อนเปิดใช้: ไม่เผยแพร่ ไม่เปิด RSS ไม่แตะ KDP ไม่สร้างเล่ม ไม่เพิ่มช่องทาง ไม่เปลี่ยนกลยุทธ์. หลังทำเสร็จ production ยังเหมือนเดิมทุกจุด: `feed.xml` 404 · หน้าบทความ 404 · `posting_authorization` authorized=false · ไม่มี `data/growth_articles` · draft 10 ไฟล์ qa_approved=false ทั้งหมด · experiment active=false
- ทางเข้าเดียวของการเปิดใช้: `scripts/activate_organic_experiment.py` (preflight / authorize / approve-next / feed-check / record-publication / status / day0). `day0` ต้องมีวรรค confirm เป๊ะ; preflight ไม่ผ่าน = ไม่เขียนอะไร; `day0` ไม่เริ่มนาฬิกา — `active:true` เกิดที่ `record-publication` ที่ต้องมี url https + หลักฐาน
- ด่านที่เขียนเป็นเทสต์แล้ว (26 ตัว `tests/test_activate_organic_experiment.py`): วรรค confirm ผิด · เล่มไม่ LIVE · 2 บทความเลนเดียวกันวันเดียว · ข้ามลำดับ · เลนหมด · url ไม่ใช่ https · หลักฐานว่าง · เล่มนอกการทดลอง · ฟีดไม่ใช่ RSS 2.0
- `tests/test_organic_activation_plan.py` (26 ตัว) ตรวจแผนจริงกับ catalogue จริง + จำลองฟีดวันต่อวัน 0–14 จากสำเนาใน tmp: RSS 2.0 · ≤5 รายการ · เฉพาะ campaign ของ Pinterest · guid นิ่ง/ไม่ซ้ำ · ไม่มีรายการอนาคต · ลิงก์/รูปอยู่โดเมนเรา · draft ไม่หลุด · เลน LinkedIn ไม่ถูก pin · หลังวัน 5 ฟีดนิ่งที่ 5 บทความใหม่สุด
- จำลองเพิ่มผ่าน TestClient (1167 checks, scratchpad): ปิดช่อง=404 · เปิดช่อง=200 application/rss+xml 5 รายการ · ทุกหน้าบทความ 200 และ token CTA แกะได้ตรง ASIN+campaign ของเล่มนั้น ⇒ เปิดใช้ไม่ต้องแก้โค้ดและไม่ต้อง restart (auth/campaign/บทความอ่านใหม่ทุก request)
- กำหนดการ: Pinterest 6 บทความ offset 0-5 (สลับ ADHD ES / bilingual) · LinkedIn 3 บทความ offset 0,7,14 · `published_at` = เวลาที่อนุมัติจริง ห้ามตั้งล่วงหน้า (ฟีดทิ้งรายการอนาคต)
- บอร์ด Pinterest: 1 ฟีด = 1 บอร์ด ⇒ แนะนำ 2 บอร์ด (A `Organización en casa · rutinas TDAH` ต่อฟีด, B `Bilingual kids at home`) แล้วบุ๋ยย้าย 3 Pin ของ bilingual ไป B ด้วยมือ. แยกฟีดต่อ campaign = แก้โค้ด = ติด FREEZE
- ไม่ต้องเพิ่ม cron/ฟีเจอร์สำหรับ day 7/14/30: `organic_experiment_report.py` คำนวณ window จาก publication แรกเอง และ cron 09:55 มีอยู่แล้ว (เงียบตอน inactive)
- คู่มือ `docs/day0-activation-runbook-2026-09-12.md` (รวม diff authorization ที่เตรียมไว้แต่ยังไม่ apply + ขั้นตอนฝั่งบุ๋ย 8 ข้อ). เทสต์ทั้งโปรเจกต์ 1206 ผ่าน 8 skip
- ค้างที่บุ๋ยเท่านั้น: business account + กด Verify claim `/libra/growth` (meta `p:domain_verify` ที่บุ๋ยส่งมาอยู่บนหน้านั้นแล้ว ตรวจ 12ก.ย. ยังเสิร์ฟอยู่ ⇒ ไม่ต้องแก้โค้ด) · สร้างบอร์ด · พูดวรรคเปิดใช้ · ต่อ RSS ใน Pinterest · ส่ง URL Pin แรก · โพสต์ LinkedIn เอง

### เปิดใช้จริง 12 ก.ย. 2026 13:18 (+07) — บุ๋ยพูดวรรคเปิดใช้ หลัง Pinterest verified
- รัน `scripts/activate_organic_experiment.py day0 --owner Bui` สำเร็จ: `pinterest-rss` authorized=true by Bui at 2026-09-12T06:18:12Z · อนุมัติ 2 บทความแรก (`adhd-lista-dos-columnas-es` เลน Pinterest, `contabil-o-que-nunca-colar-na-ia` เลน LinkedIn) · ย้ายเข้า `data/growth_articles` เหลือ draft 8 ไฟล์
- ตรวจจริงหลังเปิด: `/libra/growth/feed.xml` = 200 application/rss+xml RSS 2.0 มี 1 รายการ (guid `libra-adhd-lista-dos-columnas-es`, รูป = cover ของเล่มเอง) · หน้าบทความทั้งสอง 200 · `bilingual-kitchen-word-walk` ยัง 404 (ยังไม่ถึงคิว) · บทความ LinkedIn ไม่อยู่ในฟีด
- แกะ token CTA จากหน้าเว็บจริงโดยไม่กดลิงก์ (กด = เกิด hub_event): ADHD → B0H6VB1SDX campaign pin-adhd-es · PT → B0H3WY9M22 campaign li-contab-pt ตรงทั้งคู่
- ⛔ นาฬิกายังไม่เริ่ม: `organic_experiment.json` active=false publications=0 — รอ URL Pin แรกจากบุ๋ย แล้วรัน `record-publication`
- คิวถัดไป: `approve-next --lane pinterest-rss` วันละ 1 (13-17 ก.ย.) · `approve-next --lane owner-post` วันที่ +7 และ +14

### 12 ก.ย. 2026 — บุ๋ยต่อ RSS ใน Pinterest เองสำเร็จ (ยังไม่มี Pin)
- บุ๋ยรายงาน: Settings → Bulk create Pins → Auto-publish แสดง URL ฟีดของเราแล้ว ปุ่ม "Connect RSS Feed" กลายเป็นสถานะเชื่อมแล้ว + "Add another" ⇒ ทางเข้าที่ถูกต้องคือ **Settings** ไม่ใช่เมนูโปรไฟล์/Business Hub (แก้ที่เคยเขียนผิดในคู่มือ)
- สถานะฝั่งเรา ตรวจแล้วตรงกับที่บุ๋ยแจ้ง: claim ต่อแล้ว · authorized=true · feed.xml 200 มี 1 รายการ · ยังไม่มี Pin · active=false · publications=0
- ⛔ ยังไม่บันทึก publication และยังไม่เริ่มนาฬิกา — รอ URL Pin จริงจากบุ๋ย (Pinterest ดึงฟีดภายใน 24 ชม. เก่าสุดก่อน)
- ⛔ `<PASTE PIN URL>` ที่ถูกส่งมาก่อนหน้าเป็น placeholder ไม่ใช่ URL — ไม่บันทึกอะไรเลย

### 12 ก.ย. 2026 — บุ๋ยอนุมัติตารางอนุมัติอัตโนมัติ 5 วัน (เลน Pinterest เท่านั้น)
- cron: `0 9 13-17 9 * cd /root/libra && /usr/bin/python3 scripts/scheduled_pinterest_approval.py >> logs/pinterest-approval.log 2>&1  # libra-pinterest-5day-20260913` (เครื่อง TZ = +07 ⇒ 09:00 เวลาไทย 13-17 ก.ย.)
- ตัวห่อบาง ๆ รอบ `approve_next(lane="pinterest-rss")` เพิ่มแค่ 3 อย่าง: หน้าต่างวันที่ตายตัว 13-17 ก.ย. 2026 (นอกช่วง = no-op ⇒ ปีหน้าไม่ยิงซ้ำ ไม่ใช้ท่า cron ลบตัวเองที่เคยพัง) · flock กันรันซ้อน (ซ้อน = ปฏิเสธ ไม่เข้าคิว) · พยายามอนุมัติครั้งเดียวต่อรอบ ⇒ วันที่ล้มไม่ถูกชดเชยภายหลัง
- ด่านเดิมทั้งหมดยังบังคับ: qa · เล่มต้อง LIVE · campaign ที่ประกาศ · ลำดับ · 1 บทความ/เลน/วัน · published_at ห้ามอนาคต. เลน LinkedIn ไม่แตะ ไม่สร้างคอนเทนต์ใหม่ ไม่ยุ่ง KDP
- ล้มเหลว = log + Telegram เตือน (ผ่าน `organic_experiment_report.send_telegram`) exit 1 ไม่ทำอะไรชดเชย
- เทสต์ใหม่ 14 ตัว `tests/test_scheduled_pinterest_approval.py` (autouse fixture ปิดการยิง Telegram จริง)
- ⚠️ รอบทดสอบรอบแรกก่อนใส่ fixture นั้น เทสต์ที่เดินเส้น refused เรียก `send_telegram` จริง 2 ครั้ง → อาจมีข้อความ "⚠️ Libra Pinterest schedule 2026-09-12: no article approved — …" เข้า Telegram บุ๋ย ไม่มีผลกับข้อมูล/การเผยแพร่ใด ๆ
- แก้เทสต์ที่ล็อกสถานะเก่า 3 ตัวให้เป็นค่าคงที่ที่จริงทั้งก่อน/หลังเปิดใช้: แผนอ่านทั้ง draft + ที่เสิร์ฟแล้ว · `test_the_shipped_authorization_file_...` เปลี่ยนเป็นตรวจกฎ fail-closed (เปิดต้องมี by+at) แทนการยืนยันว่าปิดอยู่
- แก้เอกสารเส้นทาง UI ให้ตรงของจริง: **Settings → Create Pins in bulk → Auto-publish → Connect RSS feed** (เดสก์ท็อปเท่านั้น) ทั้ง runbook, activation-readiness, pinterest-rss-workflow

### 12 ก.ย. 2026 (รอบหก) — ออโต้ไพลอต + Day 0 เริ่มเองจริง
- **Day 0 = 2026-09-12T13:45:50+07** เริ่มอัตโนมัติ หน้าต่าง 12ก.ย.-12ต.ค. · ไม่ได้ใช้ URL Pin จากบุ๋ยเลย
- หลักฐานที่ใช้ = nginx log ของเราเอง: `Domain Verifier` เปิด /libra/growth · `Pinterestbot` ดึง feed.xml 3 ครั้ง · `Pinterestbot` ไต่หน้าบทความ 13:45:39 · `Pinterest/0.2` ดึงรูปปก 13:45:50 (ทั้งคู่หลังเผยแพร่ 13:18) = Pinterest สร้าง Pin จากฟีดแล้ว
- ⛔ `pin_url: null` + `evidence_type: pinterest_render_logs` + `url_kind` บอกชัดว่า url ที่เก็บคือหน้าบทความของเรา ไม่ใช่หน้า Pin — **ห้ามเขียนว่าเราเปิดหน้า Pin** ไม่มีทางรู้ URL Pin ถ้าไม่ใช้ Pinterest API + OAuth
- ของใหม่: `scripts/pinterest_evidence.py` (อ่าน log อย่างเดียว ไม่เก็บ IP ไม่ล็อกอิน ไม่ scrape) · `scripts/organic_autopilot.py` (verify+Day0 · safety pause · feed health · mailbox nag · checkpoint 7/14/30 · `--status`)
- cron ใหม่ `7 * * * * organic_autopilot.py --all  # libra-organic-autopilot` (รายชั่วโมง) — รันจริงแล้ว 1 ครั้ง เริ่ม Day 0 + ส่ง Telegram 2 ฉบับ (Day 0, ขอตั้งค่า iCloud)
- pause เล่มเสี่ยง: roster → `data/organic_pauses.json` → `approve_next` ปฏิเสธ (ลำดับตรวจใหม่: live → paused → 1 ต่อวัน) · ⛔ ไม่แตะ KDP · ปล่อยคืนเองเมื่อ shelf กลับ LIVE
- Day 30 STOP-CHANNEL = เขียน `authorized:false` เท่านั้น + บันทึก `decisions[]` · verdict อื่นไม่ทำอะไรกับช่องทาง · ไม่มีอะไรแตะหนังสือ
- Telegram: คีย์กันซ้ำต่อเหตุการณ์ · step ล้มต้องครบ 3 รอบติดถึงเตือน · ฟีดกลับมาปกติจะรีเซ็ตคีย์เพื่อเตือนได้อีกครั้ง
- เทสต์ใหม่ 49 ตัว (`test_pinterest_evidence.py` 14 · `test_organic_autopilot.py` 35) ทั้งชุด 1269 ผ่าน 8 skip
- ⛔ ยังไม่ทำข้อ 7 (เครื่องผลิตคอนเทนต์) และข้อ 8 (research เล่มใหม่) — ติด FREEZE + เงื่อนไขบุ๋ยเอง "หลัง day 30 และต้อง CONTINUE" · ถ้าเปิดตอนนี้ = เปลี่ยนของที่กำลังวัดกลางหน้าต่าง
- งานที่ยังเป็นของบุ๋ย: โพสต์ LinkedIn วัน 7/14 (บุ๋ยห้ามออโต้เอง) · ย้าย 3 Pin bilingual ไปบอร์ด B · ตั้งค่า iCloud/forward · ทุกอย่างที่ย้อนไม่ได้บน KDP

### 12 ก.ย. 2026 (รอบเจ็ด) — autonomy นิยามใหม่: ROUTINE 11/11, งานประจำบุ๋ย = 0
- บุ๋ยสั่งตัดสองงานประจำทิ้งแทนที่จะเขียนออโต้เพิ่ม: LinkedIn ออกจากการทดลอง (hold, คอนเทนต์ PT เก็บครบ) · เลิกให้ย้าย Pin ข้ามบอร์ด
- โค้ดที่เพิ่มน้อยที่สุด: `lanes_on_hold` ใน experiment file + ด่านใน `approve_next` · day-30 branches (phase2_unlocked / iteration_plan / ไม่ขยาย / ปิดช่อง) · `--status` รายงาน ROUTINE_AUTONOMY + ONE_TIME_SETUP_PENDING + EXCEPTION_GATES
- ตรวจจริง: `--status` → routine 11/11 · owner_executed [] · lanes_on_hold ["owner-post"] · day_zero 2026-09-12T13:45:50+07 · `approve-next --lane owner-post` ปฏิเสธด้วยเหตุผล hold
- เทสต์รวม 1274 ผ่าน 8 skip (เพิ่ม 5 ตัว: lane hold, day30 CONTINUE/ITERATE/INCONCLUSIVE, status)
- ⛔ ไม่เพิ่ม browser automation / Pinterest API / OAuth / LinkedIn / KDP automation และไม่สร้างเครื่องผลิตคอนเทนต์ก่อน day 30

## 2026-09-13 — สืบแจ้งเตือน "หมวดถูกถอด" 3 ASIN (อ่านอย่างเดียว ไม่แตะ KDP)
- ไม่ใช่ drift ใหม่: ทั้ง 3 รายการคือ KDP category quality notice 22 ก.ค. (`data/kdp_metadata_incidents.json`) = KDP_REVIEW_ACTION · หมวดทั้งสามยังอยู่ใน KDP tree (ไม่ใช่ taxonomy change) · listing.json ไม่มีหมวดที่ถูกถอด
- สาเหตุที่เตือนซ้ำ: `maybe_notify` สร้าง signature เป็น tuple แต่ state อ่านกลับจาก JSON เป็น list ⇒ ไม่เคยเท่ากัน ⇒ ส่งซ้ำทุกรอบ + `warning_count` ขยับก็ส่งซ้ำ · แก้ commit 372c175 (list + ตัด warning_count + strip ของ state เก่า) · เทสต์ 3 ตัว · จำลองกับ state จริง = 0 แจ้งเตือน
- สถานะ: B0H5C6PCBL / B0H4KT12GV LIVE (roster 13ก.ย. 08:45 + amazon.it/.de 200 มี KU) · B0H6H2D17K BLOCKED ตั้งแต่ 2 ส.ค. (404) — ไม่ใช่เรื่องใหม่ ไม่เกี่ยวกับหมวด · ทั้งสามไม่อยู่ในการทดลอง organic
- incident คง `resolved:false` — อ่านตำแหน่งหมวดจริงจาก KDP ไม่ได้ จึงไม่ปรับ observed state · หลักฐาน `data/metadata_drift_checks/2026-09-13.json`
- เทสต์รวม 1276 ผ่าน 1 ล้ม: `test_organic_activation_plan::test_anything_already_served...` เทียบ ISO string ต่าง timezone แบบข้อความ (บทความ 09:00+07 จาก cron อนุมัติวันนี้) = บั๊กของเทสต์ ไม่ใช่บทความอนาคต · แก้แล้ว (เทียบเป็น datetime มี timezone) · เทสต์รวม 1277 ผ่าน · ไฟล์ production/Day 0 ไม่เปลี่ยน (sha256 ตรง)

## 2026-11-19 — ปิดงาน Libra emergency revenue rescue
- Search Console เปลี่ยนจาก checkpoint ครั้งเดียวเป็น rolling 28 วัน หน่วงข้อมูล final 3 วันและเก็บรายสัปดาห์ต่อเนื่อง; provider error/non-final คงเป็น UNKNOWN และไม่ทับหลักฐานดีเดิม. Production readback 20 ต.ค.–16 พ.ย. = 1 impression, 0 click, average position 2; search surface 15 requests, Amazon outbound 0. KDP พ.ย. ณ 19 พ.ย. = USD0.77, gap ถึง USD20 = USD19.23. cron เดิม 10:15 ทุกวันยังอยู่.
- Retail readiness 4 เล่ม: TDAH ES `B0H6VB1SDX` = PASS; watercolor ES = HOLD (promise match + rights); AI productivity = UNKNOWN (promise match + claims + rights); senior smartphone FR = HOLD (promise match). ตรวจหน้า Amazon/KDP roster/ราคา/ตัวเลือก Sponsored Products แบบอ่านอย่างเดียวแล้ว.
- Amazon Sponsored Products pilot เลือก TDAH ES หนึ่ง ASIN แผนจำกัด USD2/วัน, ขาดทุนรวมไม่เกิน USD10, สูงสุด 14 วัน. สถานะ `BLOCKED_WITH_EVIDENCE` จึง **ไม่ได้เปิดแคมเปญ**: ขาด timezone บัญชี, exact create/pause write capability, spend watcher, bid ที่พิสูจน์ได้ และ owner approval ต่อ exact plan. Read campaign capability ผ่านแล้ว. TOTAL KDP FREEZE คงเดิม.
- เพิ่ม fail-closed pilot gate + fresh snapshot/readback/idempotency/rollback controls. แก้ชื่อโมดูลชน CLI และแก้ `organic_autopilot.run_checkpoints` ให้ใช้ path ชุดเดียวกับ test/production; ไม่เปลี่ยน logic ทางธุรกิจ.
- Verification: focused Amazon 87 passed; full suite 1,441 passed, 8 skipped, 1 deprecation warning. Commits: `e42980e`, `d90fc97`, `aaa89d9`, `9df0177`, `a5da4e2`. หลักฐานหลัก: `data/retail_readiness_latest.json`, `data/amazon_ads_pilot_latest.json`, `data/search_console_checkpoint_state.json`.

## 2026-11-19 12:30 (Claude) — Amazon Ads pilot: ปิด blocker ที่อ่านได้เอง
- อ่านบัญชี Amazon Ads แบบอ่านอย่างเดียวด้วย `kdp_session.json` (Playwright headless): timezone = `America/Los_Angeles` (Dashboard graphql) · billing สหรัฐ Active ยอด USD0 · ไม่มีแคมเปญ.
- เปิดตัวสร้าง Sponsored Products โดยไม่กด Save as Draft/Launch ใส่ ASIN `B0H6VB1SDX`: bid แนะนำ (auto targeting) USD0.38 ช่วง 0.30–0.46. คีย์เวิร์ดที่ Amazon แนะนำสำหรับเล่มนี้บน Amazon.com ไม่ตรงเรื่อง (free books, anxiety, dementia) impression share 0.
- เข้าตัวสร้าง: campaigns page → ปุ่ม Create campaign → modal → Sponsored Products → `/cb/sp?entityId=...` (URL `/cm/sp/campaigns/new` ให้ 404).
- gate ยัง `BLOCKED_WITH_EVIDENCE` เหลือ 5 ข้อ: create/pause write capability · spend watcher · bid_usd · owner approval ต่อ exact plan. ไม่ได้สร้าง draft หรือแคมเปญ.
- เศรษฐศาสตร์: ราคา USD2.99 ค่าลิขสิทธิ์ราว USD2.04/เล่ม (70%) · ที่ CPC 0.38 ต้องได้ conversion ≥18.6% ถึงเท่าทุน · งบ USD10 ≈ 26–33 คลิก · pilot นี้ปิด gap USD19 ไม่ได้ เป็นการซื้อข้อมูล.

## 20 ธ.ค. 2026 ~18:00 — ตัวอ่าน Search Console ของ books.keenpeak.net
- บุ๋ย "ทำให้ที" → `scripts/libra_search_console.mjs` (อ่านอย่างเดียว · ใช้กุญแจ service account เดียวกับ engpeak.net ซึ่งเป็น siteOwner ของ `https://books.keenpeak.net/` อยู่แล้ว) · cron 09:47 `# owner:libra-search-console-20261220` · ผล `data/search_console.json` + `data/gsc_history/` + หน้าอ่าน `/root/downloads/libra-search-queries.html` · log `logs/search-console.log` · commit `de48d2e`
- รันครั้งแรก: 22 พ.ย.–19 ธ.ค. คลิก 0 เห็น 0 (OBSERVED_ZERO) · หน้าสัญชาติ/สีน้ำเพิ่งเผยแพร่ 20 ธ.ค. 13:26 ยังไม่อยู่ในช่วงนี้ · อ่านผลจริงราว 3 ม.ค. 2027

## 21 ธ.ค. 2026 — แบรนด์ Libra ใน schema + llms.txt (brand mention / citation / ranking)
- บุ๋ยสั่งให้ SEO/GEO ของ EngPeak และ Libra มี brand mention, brand citation, brand ranking ครบขึ้น (ฝั่ง Libra ทำโดย fork ของ session หลัก)
- `public_brand.py` = ข้อเท็จจริงแบรนด์ชุดเดียว: Organization "Libra" (`…/libra/guides/#org`, alternateName "Libra Guides") · Person "WK Bui" (`#wk-bui`, ผู้เขียนตาม listing.json ทุกเล่ม) · WebSite (`#site`) · Book ต่อเล่ม (`#book-<slug>`, ASIN, ลิงก์ Amazon, ราคาจาก roster เมื่อมี) · ⛔ ไม่ใส่ logo/sameAs/foundingDate/หน้าผู้เขียนจนกว่าจะยืนยันได้ · เล่มที่ listing ระบุผู้เขียนอื่นไม่ได้ @id ของ WK Bui
- หน้า index: JSON-LD @graph + ส่วน "Acerca de Libra" (`#acerca` บนหน้าเดิม ไม่สร้าง URL ใหม่) มีประโยคนิยามแบรนด์ + รายชื่อเล่มพร้อมลิงก์ Amazon ผ่าน `/libra/growth/out/` (ติดป้าย campaign เดิม) · หน้า topic: CollectionPage + Book + BreadcrumbList · หน้าบทความในคู่มือ: Article author/publisher = #org, about = Book, Breadcrumb, og:site_name, ลิงก์ "Acerca de Libra" · บทความที่ไม่อยู่ในคู่มือ (Pin เล่มที่พัก) คง Article แบบเดิม ไม่ลิงก์เข้าคู่มือ
- `https://books.keenpeak.net/llms.txt` (route `/llms.txt` + nginx `location = /llms.txt` · สำรอง vhost เดิม `/root/backups/libra-brand-20261221/`)
- ข้อความสเปนใหม่ 3 ประโยค (นิยามแบรนด์ · หัวข้อ "Libros de WK Bui en Amazon" · ประโยคความเป็นอิสระใน llms.txt) = SEMANTIC_QA_UNCERTAIN (AI เขียน ไม่มีเจ้าของภาษาอ่าน)
- ⚠ เทสต์ `tests/test_organic_activation_plan.py` 43 ตัว error `KeyError: 'channel'` ก่อนงานนี้แล้ว (บทความที่เสิร์ฟอยู่บางไฟล์ไม่มีคีย์ channel) ไม่เกี่ยวกับงานนี้ ยังไม่แก้

## 25 ธ.ค. 2026 — SEO debug (เจ้าของ "Debug และ improve performance seo/geo/aeo engpeak และ libra")
- แก้และขึ้นเว็บ (`4655abd` + commit dateModified ของหน้าคู่มือ): HEAD ตอบ 200 บน `/guides/*`, `/growth/articles/*`, `/sitemap.xml`, `/llms.txt` ผ่าน middleware `security_headers` (ตั้ง `scope["libra_head"]` แล้ว `_record_search_view` ข้าม) · `article_modified_at` คืนวันเผยแพร่เมื่อไม่มีวันแก้ · `latest_modified_at` ให้วันของหน้าคู่มือ · sitemap lastmod 25/25 · root 301 · twitter:card · เทสต์ `tests/test_public_head_and_dates_20261225.py`
- ดัชนี Google 25 ธ.ค.: 9/25 เก็บ · 16 Crawled-not-indexed (รวมหน้ารวมคู่มือและบันทึก TDAH 11 ชิ้น) · Search Console 28 วัน แสดง 0
- 26 ธ.ค. เจ้าของให้ผู้เชี่ยวชาญตอบแทน (ห้ามเดา เป้าไม่เปลี่ยน) · คำตัดสิน `/root/downloads/LIBRA-SEO-EXPERT-DECISION-20261226.md`: ไม่รวมบันทึก TDAH (เป็นหน้าปลายทางของพิน Pinterest: 134 เปิด 30 คลิก Amazon ตั้งแต่ 12 ก.ย. · ความยาว/ลิงก์ภายในไม่ต่างจากชิ้นที่ถูกเก็บ · สถานะดัชนีอ่านก่อนแก้ 25 ธ.ค.) · หน้ารวมคู่มือ = รอ (ไม่มีวลี ≥100 ที่หน้านี้ตอบได้) · อ่านซ้ำ 30 ธ.ค. (จดสถานะ) และ 17 ม.ค. 2027 (ตัดสิน) · เปิดเรื่องรวมใหม่เมื่อ `rutinas-tdah-adultos` แสดง ≥50 ครั้ง/28 วัน และมีวลี ≥100 ที่บันทึกตอบได้ · แก้ข้อมูลเดิม: TDAH ถูกเก็บ 3 ชิ้น (ไม่ใช่ 4) · เนื้อบันทึก 1,571–1,915 ตัวอักษร · ข้อสังเกต: "regla de los 2 minutos" 170 ครั้ง/เดือน บันทึก `adhd-primeros-dos-minutos-es` ยังไม่ใช้วลีนี้ (เสนอชื่อหน้ารายชิ้นให้เจ้าของ) · ผลวัด `data/search_demand/es-exact-expert-decision-20261226.json`

## 26 ธ.ค. 2026 — คลิกไป Amazon เป็นบอททั้งหมด · แก้การนับ · แผนที่คันโยก

เจ้าของ: "สนใจทั้งหมดที่ทำให้ libra โตตามเป้า" (เงื่อนไขเดิม: ห้ามเดา เป้าไม่เปลี่ยน) · แผนที่คันโยก `/root/downloads/LIBRA-GROWTH-LEVERS-20261226.md`

- วัดจริง: คลิกไป Amazon 139 ครั้ง (18–25 ธ.ค.) เป็นบอททั้งหมด (ตัวไต่ลิงก์ใช้ user agent ของ Firefox/Chrome ธรรมดา มี referer · 5–12 คลิกใน 2 วินาที · ตัวตรวจของ Google ที่ไม่มีคำว่า bot) · ไม่มีคลิกเลยช่วง 12 ก.ย.–18 ธ.ค. · ยอดเปิดหน้าก็ปนบอทแบบเดียวกัน ยังแยกไม่ได้
- ธ.ค. $9.01 มาจากเล่มนอกรายการเฝ้าทั้งหมด (สีน้ำสเปน $4.78 · เด็กสองภาษา $2.16 · AI prompt ฝรั่งเศส $0.89 · TDAH Enfoque $0.50) · 6 เล่มในรายการเฝ้า = $0
- แก้แล้ว: `/growth/out/` นับคลิกเฉพาะคำขอที่มี `Sec-Fetch-User: ?1` (`content_hub.is_user_activated_navigation`) · เพิ่ม marker ตัวตรวจ Google · จดค่า header (ไม่มี IP/user agent) ลง journal ทั้งคลิกและเปิดหน้า เพื่อตัดสินกฎของยอดเปิดหน้า 17 ม.ค. · `kdp_goal_report.py` แสดงเล่มนอกรายการเฝ้าที่มีรายได้ · เทสต์ 1,486 ผ่าน
- ⚠ ตัวเลขคลิกก่อน 26 ธ.ค. ใช้ตัดสินอะไรไม่ได้ · เบราว์เซอร์เก่ากว่า Safari 16.4 ไม่ส่ง header นี้ จึงไม่ถูกนับ · nginx ไม่ส่ง IP ให้แอป กฎแบบนับความถี่ต่อเครื่องจึงทำไม่ได้โดยไม่แก้ nginx
- ยังไม่ทำ: เก็บ log nginx เกิน 14 วัน (logrotate เป็นของใช้ร่วม)
- รอเจ้าของ (คำแนะนำผู้เชี่ยวชาญในวงเล็บ): เริ่มเล่มใหม่ก่อน 19 ม.ค. (รอ) · สีน้ำสเปนเป็นหัวข้อถัดไป (หลักฐานไม่พอ: ค้น 6,600/เดือน แต่ 2 ใน 5 บล็อกเป็นเล่มสีน้ำ) · เปิด Pinterest คืน (ไม่) · Amazon Ads (ไม่) · แก้หน้าขายเล่ม Live (ไม่) · ชื่อหน้า "regla de los 2 minutos" (170/เดือน · เสนอแล้ว รอคำตอบ)
- นัดอ่าน: 30 ธ.ค. · 17 ม.ค. (ดัชนี + กฎคลิก) · 19 ม.ค. (ยอดเล่มสัญชาติและ TDAH mujeres)
- 26 ธ.ค. เจ้าของ "ทำตามผู้เชี่ยวชาญ": ข้อ 1–5 = ไม่ทำอะไรจนอ่านผล 19 ม.ค. (ไม่เริ่มเล่มใหม่ · ยังไม่ตัดสินสีน้ำ · Pinterest ปิดต่อ · ไม่ยิง Amazon Ads · ไม่แก้เล่ม Live) · แก้ชื่อหน้า `adhd-primeros-dos-minutos-es` เป็น "La regla de los 2 minutos con TDAH: cómo empezar una tarea aburrida" (170 ครั้ง/เดือน · URL พิน เนื้อหา ไม่เปลี่ยน · สำเนา `/root/backups/libra-title-2min-20261226/` · ภาษาสเปนยังไม่มีเจ้าของภาษาอ่าน) · อ่านผลหน้านี้แยกจากอีก 10 ชิ้นใน 17 ม.ค.

## 27 ธ.ค. 2026 — หน้าคู่มือเล่มสีน้ำ: เติมเนื้อหาจากเล่ม + FAQ + วันที่ (เจ้าของ "เอาข้อมูลนี้มาปรับ SEO/GEO ให้ดีขึ้นด่วน")
- เหตุ [วัด 27 ธ.ค.]: ธ.ค. $10.92 · เล่มสีน้ำสเปน B0H4FMMP8P = $6.69 (3 ออเดอร์) เป็นเล่มเดียวที่ขายต่อเนื่อง · หน้าคู่มือของเล่มนี้ Google เก็บแล้วแต่มีเนื้อหา ~150 คำ · Search Console 28 วัน แสดง 2 คลิก 0
- ทำ (`caa94ab` · push แล้ว · restart libra 10:10): หน้าคู่มือรับช่องเสริมต่อเล่มใน `data/search_portfolio.json` = `guide_sections` [{heading,text,items}] · `faq` [{q,a}] + `faq_title` · `guide_updated_at` (ต้องไม่เป็นเวลาอนาคต ไม่งั้นถูกทิ้ง) → แสดงก่อนรายการบันทึก · FAQPage ใน JSON-LD · บรรทัด "Actualizado el …" ตรงกับ dateModified และ lastmod ของ sitemap (`organic_search.topic_modified_at`) · เทสต์ `tests/test_guide_topic_sections_20261227.py` · ทั้งชุด 1,491 ผ่าน
- หน้า `/libra/guides/acuarela-principiantes`: ชื่อใหม่ "Acuarela para principiantes: libro, técnicas y ejercicios" (คำที่วัด: libro acuarela 6,600 · acuarela para principiantes 1,300) · เนื้อหา 635 คำ: วัสดุ (บท 2) · 7+5 เทคนิค (บท 5–6) · แผน 4 สัปดาห์ (บท 12) · เล่มมีอะไร · คำถาม 5 ข้อ (บท 11) · ผู้ตรวจแยก (AI ไม่ใช่เจ้าของภาษา) PASS + แก้ตามข้อเสนอ 4 ข้อ `/root/downloads/LIBRA-ACUARELA-GUIDE-REVIEW-20261227.md` · คะแนนตัววัด GEO ของหน้า 71 → 83
- ⚠ portfolio ถูกอ่านสดทุกคำขอ: แก้ title/description ในไฟล์ = ขึ้นเว็บทันทีโดยไม่ restart (ครั้งนี้ชื่อใหม่ขึ้นก่อนผลตรวจ ~5 นาที) → ครั้งหน้าตรวจข้อความก่อนเขียนลงไฟล์จริง
- ไม่ทำ (ไม่มีหลักฐาน): ลิงก์ไม่มี/มี `/` ท้ายตอบ 404 (`/libra/guides`, `/libra/guides/<x>/`) แต่ log 14 วันไม่มีคนจริงเข้าทางนั้น และต้องแก้ nginx · ไม่แตะบันทึก TDAH และหน้ารวม (คำตัดสิน 26 ธ.ค.) · ไม่แตะ KDP
- เสนอเจ้าของ ยังไม่ทำ: ทำแบบเดียวกันกับหน้าคู่มืออีก 4 หน้าหลังอ่านผลหน้านี้ 17 ม.ค. · หน้าสำหรับเล่มที่มีรายได้แต่ไม่มีหน้า (เด็กสองภาษา · AI prompt ฝรั่งเศส · TDAH Enfoque) ต้องวัดปริมาณค้นและเจ้าของอนุมัติรายหน้า
- อ่านผล 17 ม.ค. 2027 พร้อมนัดเดิม: แสดง/คลิกของหน้านี้และคำค้นที่มี "acuarela"
- 27 ธ.ค. ~10:25: ขอ Google เก็บหน้า `/libra/guides/acuarela-principiantes` ใหม่ผ่าน Chrome ของเจ้าของ = "ขอการจัดทำดัชนีแล้ว" (เข้าคิว) · ห้ามส่ง URL นี้ซ้ำ · หน้า overview ของ Search Console แสดง "จัดทำดัชนี 3 / ไม่ได้จัดทำ 16" (กราฟช้ากว่าการอ่านราย URL)
- 27 ธ.ค. ~10:35 เจ้าของ "ตัดสินแทนฉันที" (2 ข้อ) → ตัดสินจากตัวเลข: ① หน้าคู่มืออีก 4 หน้า = **รอ** อ่านผลหน้าสีน้ำ 17 ม.ค. ก่อน (4 เล่มนั้น ธ.ค. $0 · ถ้าแก้พร้อมกันจะแยกไม่ได้ว่าอะไรได้ผล · ทำต่อเมื่อหน้าสีน้ำได้แสดง ≥20 ครั้ง) ② หน้าใหม่ของเล่มที่ขายได้แต่ไม่มีหน้า = **ไม่ทำทั้งสามเล่ม**: เด็กสองภาษา (วลีซื้อ 10–40 ครั้ง/เดือน ไม่ถึงเกณฑ์ 100) · TDAH Enfoque ($0.50 · หัวข้อซ้ำกับหน้า rutinas-tdah-adultos ที่ 28 วันแสดง 0) · AI prompt ฝรั่งเศส (วัด 27 ธ.ค. `data/search_demand/fr-prompt-engineering-20261227.json`: "prompt engineering" 8,100 · "comment utiliser chatgpt" 1,900 แต่วลีหาหนังสือ "livre prompt engineering" 10 · "livre chatgpt" 40 · เว็บเป็นภาษาสเปนทั้งเว็บ · เล่มได้ 1 ออเดอร์ $0.89) · เปิดเรื่องเล่ม AI ฝรั่งเศสใหม่เมื่อเล่มนี้ได้ ≥3 ออเดอร์ในเดือนเดียว

## 30 ธ.ค. 2026 — ตรวจจุดบอดเทียบเป้า (เจ้าของ "ตรวจสอบจุดบอด libra และจุดปรับปรุงเพื่อให้เป็นไปตามเป้า")
- แก้แล้ว: `kdp_sales_sync.py` เคยนับเฉพาะ `digitalOrders` ยอดปกกระดาษ (`printOrders`) ไม่ถูกนับในจำนวนออเดอร์ (ค่าลิขสิทธิ์รวมไม่ผิด) ตอนนี้บวกทั้งสองและพิมพ์ใน log · ธ.ค. `printOrders` = 0 · กล่องยอดรายเล่มของ KDP ไม่แยกรูปแบบเล่ม
- อันดับค้นบน Amazon เม็กซิโก (Kindle, ไม่ล็อกอิน): สีน้ำ B0H4FMMP8P อันดับ 1 "acuarela para principiantes" และ 2 "libro acuarela para principiantes" แต่ ธ.ค. ได้ 3 ออเดอร์ $6.66 (อันดับขาย 27,668) · TDAH Cuaderno อันดับ 2 "tdah adultos cuaderno de ejercicios" อันดับขาย 122,798 มี 2 รีวิว คู่แข่งอันดับ 1 B0F11H9NQY อันดับขาย 5,439 มี 52 รีวิว
- เล่มสอบสัญชาติ Kindle: ไม่อยู่ใน 48 ผลแรกของ "128 preguntas ciudadania 2026" เจออันดับ 1 เมื่อค้นชื่อเต็มเท่านั้น ไม่มีอันดับขาย · ฉบับปกกระดาษตัดสินจากเครื่องนี้ไม่ได้ เพราะ Amazon.com มองว่าส่งไปสิงคโปร์
- Google (URL Inspection 25 หน้า): เก็บ 8 · อ่านแล้วไม่เก็บ 17 (24–26 ธ.ค. เก็บ 9) · หน้าคู่มือสีน้ำถูกอ่านซ้ำ 27 ธ.ค. หลังเติมเนื้อหา ยังไม่เก็บ · 28 วัน แสดง 2 คลิก 0
- เจ้าของอนุมัติ 30 ธ.ค. ("เพิ่ม" · กฎเต็มใน CLAUDE.md): คัดหัวข้อเล่มใหม่ด้วยอันดับขายจริงของคู่แข่งบน Amazon คู่กับปริมาณค้น Google
- เทสต์รอบแรกล้ม 7 ข้อครั้งเดียว ไม่ทราบสาเหตุ รันซ้ำ 4 รอบและชุดเต็ม (1,492 ข้อ) ผ่าน

## 30 ธ.ค. 2026 ค่ำ — หาหัวข้อเล่มถัดไปตามเกณฑ์ใหม่ (เจ้าของ "หาหัวข้อ"): ยังไม่มีหัวข้อที่ผ่าน
- ข้อมูล `data/search_demand/amazon-print-topics-*` · `amazon-kindle-mx-topics-*` · `es-<หัวข้อ>-20261230.json` · รอบแรกของ GED / calígrafía / ejercicios mentales / examen de manejo ถูกเขียนทับในไฟล์ แต่ได้ 0 เล่มแม้ใช้ตัวอ่านที่หลวมกว่า
- ปกกระดาษอเมริกา (ต้องได้ 3): สอบสัญชาติ 1 (B0GP6XT73D #42,603 · 36 รีวิว) · อังกฤษสำหรับผู้ใหญ่พูดสเปน 1 (B0HK7LD2W3 #41,607 · 5 รีวิว · ปริมาณค้นรวมหลังตัดซ้ำ 5,830) · verbos, GED, calígrafía, ejercicios mentales, examen de manejo = 0
- Kindle เม็กซิโก: TDAH adultos 1 (B0GMHXPZ1F #7,003 · 26 รีวิว) แต่มีอีก 5 เล่มรีวิว 1–48 ที่ #13,419–15,661 = ใกล้เส้นที่สุด · finanzas 1 · Excel 1 · IA 1 · อื่น ๆ 0
- แก้ข้อมูลที่บอกเจ้าของก่อนหน้า: B0GYWG83Z4 มี 67 รีวิวบนหน้าเล่ม (47 เป็นเลขบนการ์ดผลค้น) จึงไม่เข้าเกณฑ์
- ข้อเสนอ: ไม่เริ่มเล่มใหม่ วัด TDAH ซ้ำ 19 ม.ค. พร้อมยอดเล่ม TDAH ผู้หญิง
