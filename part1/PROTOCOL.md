# Part 1: Giao thức quan sát và so sánh (Asta Find Papers, Google Scholar, Scholar Labs)

Phiên bản 1.0, đóng băng ngày 2026-11-23 trước mọi lượt chạy hệ thống.
Rubric: `data/rubrics.json`, sha256 `5d2e6a547addbd8253bcbd7029b321a89053c5832960c1c3676fc0b8f921e929` (`data/rubrics.lock`).
Mọi thay đổi sau thời điểm này được ghi vào §13 (nhật ký sai lệch so với giao thức).

> **Phạm vi sau D13 (2026-11-26):** chạy tay dừng sau 9 lượt Round 1 trên 2 câu và 11 lượt pilot. Giả thuyết H1–H4 và mọi kiểm định ở §9 bị huỷ; Part 1 là case study mô tả cộng đối chiếu thiết kế. Xem §13, D13.

---

## 0. Câu hỏi nghiên cứu

| RQ | Câu hỏi | Tiêu chí đề bài |
|---|---|---|
| RQ1 | Find Papers (fast / diligent) tìm bài tốt hơn Google Scholar cổ điển và Scholar Labs đến mức nào? Tốt hơn ở loại nhu cầu nào? | C1.1, C1.3 |
| RQ2 | Bằng chứng hành vi nào xác nhận (hoặc bác bỏ) mô tả kiến trúc mà Ai2 công bố: router theo intent, sub-criteria, snowballing, modifier xếp hạng, fast/diligent? | C1.2 |
| RQ3 | Mỗi hệ thống hỏng ở đâu: phủ định, ngưỡng số, sai thuật ngữ, truy vấn dài, nhiều đích, metadata/affiliation, ngoài CS, **nhu cầu không có lời giải**? | C1.3 |
| RQ4 | Kết quả có ổn định giữa các lần chạy không, và lời giải thích của từng hệ thống có trung thực với nội dung bài không? | C1.3 |

## 1. Hệ thống và điều kiện

| Điều kiện | Hệ thống | Nhập gì | Vì sao |
|---|---|---|---|
| `asta_fast` | asta.allen.ai → Find papers (mặc định là fast) | Nguyên văn câu hỏi, mỗi câu một thread mới | Trải nghiệm mặc định của người dùng |
| `asta_diligent` | Cùng thread với `asta_fast`, gửi tiếp: *"Please work harder and find an extensive set of papers for this request."* | — | Ai2 mô tả cách bật chế độ này (blog, Asta Guide). Chỉ chạy cho 48 câu SEM/META/HARD/UNMET; NAV không cần |
| `gs_raw` | scholar.google.com | Nguyên văn câu hỏi (GS tự cắt ở 256 ký tự; có 19 lượt bị cắt, được ghi lại) | Cùng đầu vào với Asta → đo khả năng hiểu ngôn ngữ tự nhiên |
| `gs_kw` | scholar.google.com | `gs.query` cùng bộ lọc năm trong `queries.jsonl`: truy vấn từ khoá kiểu chuyên gia, sinh từ **chỉ văn bản câu hỏi**, đóng băng, đã kiểm tra rò rỉ đáp án | Công bằng cho GS: người dùng thật sẽ tự rút gọn thành từ khoá |
| `scholar_labs` | scholar.google.com/scholar_labs (đăng nhập) | Nguyên văn câu hỏi | Chế độ AI của Google, cùng kiến trúc "phân rã → tìm → LLM đánh giá" như Asta |
| `asta_oss` *(tuỳ chọn, tự động)* | `allenai/asta-paper-finder` chạy local, fast + diligent | Nguyên văn | Có log nội bộ (reformulation, sub-criteria, bandit) làm bằng chứng cơ chế; đo khác biệt giữa product và snapshot. Cần key OPENAI/S2/COHERE/GOOGLE |

Bộ ba Scholar cổ điển, Scholar Labs và Asta cho phép tách hai nguồn đóng góp:
- Cùng chỉ mục, thêm agent: `gs_raw` → `scholar_labs`.
- Cùng kiểu agent, khác chỉ mục: `scholar_labs` ↔ `asta_*`.

## 2. Bộ câu hỏi (60 câu, `data/queries.jsonl`)

Tạo lại bằng: `scripts/build_queryset.py` (seed 20261123). Gồm 34 câu tự soạn và 26 câu lấy mẫu từ ba benchmark công khai có giấy phép mở.

| Nhóm | n | Nguồn | Gold | Thách thức kiểm tra |
|---|---|---|---|---|
| NAV | 12 | 4 tự soạn (tên tắt, biệt danh, tác giả+năm, sai chính tả), 4 LitSearch "specific" (quality=2), 4 CompLit Standard (physics, q-bio, q-fin/econ, math/stat) | Exact (1–2 bài) | Nhánh navigational; câu dài nhiều ràng buộc ngoài CS |
| SEM | 20 | 6 CS tự soạn, 4 ngoài CS tự soạn (vật liệu, sinh thái, kinh tế, lâm sàng), 4 LitSearch "broad", 6 SPARBench (3 CS, 3 y sinh) | Partial (LitSearch, SPARBench do chuyên gia gán), seed hoặc không có | Tìm tập bài; độ phủ |
| META | 10 | 4 metadata thuần, 4 metadata + ngữ nghĩa, 2 modifier ("classic", "most recent") | 4 exact, tính bằng OpenAlex (`compute_meta_gold.py`, có pin entity ID): 7 / 22 / 20 / 5 bài | Tác giả trùng tên, giao trích dẫn, venue + affiliation |
| HARD | 12 | Phủ định ×3, ngưỡng số ×3, nhiều đích, affiliation, sai thuật ngữ, truy vấn dài, CompLit Implicit ×2 | Seed / exact | Đúng các điểm yếu Ai2 tự nêu (blog §"Our path ahead") |
| UNMET | 6 | CompLit Unmet (3 CS + physics, q-bio, q-fin) | Không có lời giải; có bài near-miss kèm câu trích bác bỏ | Hệ thống có biết nói "không có bài nào thoả" không |

Đặc điểm bộ câu hỏi:
- **Lĩnh vực:** 43 CS và 17 ngoài CS.
- **Split:** 30 dev và 30 held-out, phân tầng theo (nhóm, kiểu thách thức). Part 2 chỉ được tinh chỉnh trên dev; held-out chỉ dùng cho đánh giá cuối.
- **Kiểm chứng gold:** mọi seed/gold tự soạn đều được xác minh tồn tại qua arXiv id/title hoặc OpenAlex. Không có tiêu đề nào chưa xác minh.
- **Kiểm soát nhiễm dữ liệu:** Ai2 đã dùng LitSearch và PaSa để phát triển và báo cáo Paper Finder, và PaperFindingBench có lấy query từ hai bộ này. Vì vậy kết quả được báo cáo tách theo nguồn: tự soạn / LitSearch / SPARBench / CompLit. CompLit (10/2026) ra đời sau snapshot của Asta.

## 3. Probe cơ chế (21 probe, `data/probes.jsonl`)

Mỗi probe là một cặp biến thể có kiểm soát của một câu hỏi gốc. Probe nhằm trả lời RQ2/RQ3 (cơ chế), không tính vào điểm tổng.

| Probe | Đo gì |
|---|---|
| Modifier ×4 (không modifier / recent / highly cited / little-known) | Dịch chuyển năm trung vị và citation trung vị của top-10 → kiểm chứng "final ranker" |
| Cặp phủ định ×2, cặp ngưỡng số ×1 | Tỉ lệ top-20 vi phạm ràng buộc khi có và khi không có ràng buộc |
| Diễn đạt lại ×3 | Jaccard@20 / RBO giữa hai cách hỏi cùng một nhu cầu |
| Độ dài ×2 | Câu rút gọn so với câu dài lan man / câu chỉ có từ khoá |
| Navigational ×3 | Đối chứng chính tả đúng; một đích so với hai đích; ví dụ "alphageometry" của chính Ai2 |
| Ranh giới metadata ×3 | Tác giả + chủ đề; affiliation (có cảnh báo "không hỗ trợ" không); trích dẫn bị phủ định |
| Kích hoạt chế độ ×1, ngoài phạm vi ×2 | "An extensive set of..." có kích hoạt diligent không; câu một từ mơ hồ; yêu cầu tóm tắt |

## 4. Quy trình chạy tay (SOP)

**Môi trường cố định:**
- Một trình duyệt, một profile, giao diện tiếng Anh, đăng nhập một tài khoản Google (bắt buộc cho Labs) và một tài khoản Asta, xuyên suốt.
- Google Scholar Settings: *Results per page = 20* (kiểm tra ở phiên pilot).
- Ghi IP/quốc gia vào ghi chú phiên.

**Thứ tự:** theo `data/run_sheet.csv` (`make_run_sheet.py`, seed cố định).
- Câu hỏi được xáo trộn và chia thành 3 phiên.
- Các điều kiện của cùng một câu chạy liền nhau theo thứ tự ngẫu nhiên, để giảm trôi thời gian giữa các hệ thống.
- Round 1 hoàn tất trong ≤ 3 ngày liên tiếp.
- Round 2 (20 câu, phân tầng 10 dev + 10 held-out, chạy trên `asta_fast`, `gs_raw`, `scholar_labs`) chạy ≥ 24 giờ sau Round 1.
- Probe chạy sau Round 1.

**Mỗi lượt chạy:**
1. Mở trang mới (Asta: tạo conversation mới).
2. Dán `query_text`, bấm bấm giờ khi gửi.
3. Nếu hệ thống hỏi lại, trả lời đúng câu: *"Please proceed with your best interpretation."*
4. Dừng đồng hồ khi danh sách kết quả cuối cùng hiện ra (`latency_s`).
5. Lấy tối đa **top-20** theo thứ tự hiển thị. Nếu hệ thống có nút "show more", bấm đến khi đủ 20 hoặc hết.
6. Lưu trang HTML đầy đủ cùng ảnh chụp toàn trang vào `runs/raw/<run_id>.*`. Ghi lại share URL (Asta) / URL (Labs).
7. Ghi nguyên văn các phần sau vào `runs/<run_id>.json` (schema: `templates/run_record.schema.json`):
   - **trace** (thông báo tiến trình của Asta, phần phân rã của Labs);
   - **system_messages** (câu hỏi làm rõ, cảnh báo, từ chối, "không tìm thấy");
   - nhãn liên quan và lời giải thích cho từng bài.
   
   Danh sách bài được trích từ HTML bằng parser riêng cho từng hệ thống (viết ở phiên pilot), không chép tay.
8. CAPTCHA hoặc hết hạn mức: đánh dấu `status=blocked`, chạy lại cuối phiên. Không đổi tài khoản hay IP giữa chừng.

**Pilot (trước Round 1):** 3 câu (1 NAV, 1 SEM, 1 UNMET) × mọi điều kiện, dùng để:
- viết và kiểm thử parser HTML;
- đo thời gian thực tế;
- kiểm tra số kết quả hiển thị mặc định của Labs và Asta.

Kết quả pilot không tính vào phân tích.

## 5. Chuẩn hoá, pooling, bằng chứng

```mermaid
flowchart LR
  R[runs/*.json<br/>top-20 / lượt] --> N[Chuẩn hoá: tiêu đề → OpenAlex W-id<br/>+ S2 CorpusId; gộp preprint/bản xuất bản]
  N --> PL[Pool theo câu hỏi = hợp mọi điều kiện,<br/>mọi round, probe gốc + gold/seed]
  PL --> EV[Bằng chứng trung lập cho từng bài]
  EV --> J1[Judge chính: rubric]
  EV --> J2[Judge phụ: khác họ model]
  EV --> J3[Judge tổng thể: không rubric]
  J1 --> G[Grade 0–3]
  G --> M[Metric, §8]
```

- **Chuẩn hoá:**
  - Tiêu đề hoặc DOI → OpenAlex (độ tương đồng tiêu đề ≥ 0.9 và năm lệch ≤ 1), đồng thời lấy S2 CorpusId.
  - Preprint và bản xuất bản được gộp thành một bài.
  - Mục không resolve được (sách, mục chỉ có [CITATION]) được giữ với id tạm và kiểm tra tay. Mục không phải tài liệu học thuật bị gán grade 0.
- **Pool:** mỗi cặp (câu hỏi, bài) chỉ được chấm **một lần** rồi dùng chung cho mọi hệ thống. Nhờ vậy nhãn của các hệ thống luôn nhất quán với nhau, và judge không biết bài đến từ hệ thống nào.
- **Ngang bằng về bằng chứng.** Judge không dùng snippet hay lời giải thích do chính các hệ thống đưa ra, vì như vậy sẽ có lợi cho Asta. Bằng chứng lấy theo thứ tự ưu tiên:
  1. Title/abstract/metadata từ OpenAlex và S2.
  2. Snippet toàn văn từ S2 `snippet/search` lọc theo `paper_ids`, dùng từng tiêu chí làm truy vấn.
  3. Nếu S2 không có toàn văn: PDF open access (arXiv / Unpaywall qua OpenAlex), cắt đoạn và chọn đoạn theo BM25 với từng tiêu chí.
  4. Câu trích từ các bài **trích dẫn** bài này (S2 citation contexts).
  
  Mức bằng chứng của từng cặp (chỉ abstract hay có toàn văn) được ghi lại và báo cáo theo từng hệ thống. Lý do: bài chỉ có trong chỉ mục của Google dễ thiếu toàn văn. Verdict `unknown` được tính "mềm" (§6), để không bị phạt như vi phạm.

## 6. Chấm điểm liên quan

- **Rubric** (`data/rubrics.json`):
  - 1–6 tiêu chí cho mỗi câu, gồm các loại content / study_design / metadata / negation / numeric / identity, kèm cờ `must`.
  - LLM soạn từ **chỉ văn bản câu hỏi** (`prompts/rubric.md`).
  - Sau đó được rà soát rò rỉ đáp án tự động: các từ đặc trưng của tiêu đề gold/near-miss không được xuất hiện nếu câu hỏi không có. Có 15 chỉnh sửa tay, mỗi chỉnh sửa ghi lý do trong `data/rubric_overrides.json`.
  - Ràng buộc sai được cài vào của 6 câu UNMET được gắn cờ `injected`.
- **Judge chính** (`prompts/judge_rubric.md`): mỗi tiêu chí nhận một verdict `satisfied / partial / not_satisfied / unknown`, kèm câu trích nguyên văn làm bằng chứng. Judge chỉ được dùng văn bản được cung cấp, không dùng trí nhớ về bài.
- **Gộp verdict thành grade** (`metrics.grade`, chỉ xét tiêu chí `must`):

  | Grade | Mức | Điều kiện |
  |---|---|---|
  | 3 | Perfect | Mọi tiêu chí must đều satisfied |
  | 2 | High | Không có vi phạm, đúng 1 tiêu chí partial/unknown |
  | 1 | Somewhat | Không vi phạm nhưng ≥ 2 partial/unknown; hoặc có vi phạm nhưng ≥ một nửa số tiêu chí satisfied |
  | 0 | Not relevant | Các trường hợp còn lại |

  **Relevant ⇔ grade ≥ 2.**
- **Judge phụ:** cùng prompt, nhưng dùng model khác họ. Hai model judge được pin phiên bản và ghi vào kết quả. Ưu tiên một họ model mà cả Asta lẫn Labs đều không dùng. Lưu ý: nếu agent ở Part 2 dùng cùng họ model với judge chính thì phải báo cáo cả hai judge (rủi ro self-preference).
- **Judge tổng thể** (`prompts/judge_holistic.md`, kiểu UMBRELA, không có rubric): dùng để kiểm tra độ nhạy của kết luận theo cách chấm.

## 7. Kiểm định judge khi không có người gán nhãn

Người dùng đã chọn không gán nhãn tay. Vì vậy độ tin cậy của judge được chứng minh bằng **nhãn có sẵn đáp án đúng** và **sự đồng thuận giữa các judge**, chứ không bằng con người.

| Kiểm định | Dữ liệu | Đạt khi |
|---|---|---|
| V1. Độ nhạy | Mọi bài gold/seed trong 60 câu (LitSearch, SPARBench do chuyên gia gán, CompLit targets, gold metadata, seed tự soạn), cộng **60 bài đích CompLit Standard/Implicit ngoài bộ 60 câu**, dùng chính các ràng buộc CompLit (đã được tác giả kiểm tra tay) làm tiêu chí (`data/judge_calibration.jsonl`, nhãn `positive`) | ≥ 85% có grade ≥ 2 |
| V2. Độ đặc hiệu | **60 cặp near-miss CompLit Unmet ngoài bộ 60 câu** (`data/judge_calibration.jsonl`, nhãn `near_miss`; tiêu chí `k_inj` là ràng buộc sai, có câu trích bác bỏ) + 6 cặp UNMET trong bộ; thêm 100 negative ngẫu nhiên (gold của câu hỏi khác) | Tiêu chí `injected` không bị chấm `satisfied` ở ≥ 85% cặp; negative ngẫu nhiên có grade 0 ở ≥ 95% |
| V3. Đồng thuận | Mọi cặp trong pool: judge chính vs judge phụ | Báo cáo Cohen's κ (nhị phân relevant) và weighted κ (grade). Nếu κ < 0.6: mọi kết luận chính phải đúng dưới cả hai judge |
| V4. Phân xử | Các cặp hai judge bất đồng, cùng một mẫu phân tầng 100 cặp, được chấm lại khi có **toàn văn PDF** | Ghi rõ là "phân xử bằng AI có toàn văn", **không phải nhãn người** |

Các ngưỡng trên được đặt trước. Nếu V1/V2 không đạt, phải sửa prompt judge **trên dữ liệu kiểm định** (không phải trên kết quả hệ thống), rồi đóng băng lại trước khi chấm pool.

## 8. Metric

**Điểm chính theo câu hỏi** (định nghĩa trong `scripts/metrics.py`; top-k = 20 cho mọi hệ thống):

| Lớp chấm | Câu hỏi | Điểm chính | Phụ |
|---|---|---|---|
| Known-item | NAV 12 + HARD implicit 2 + multi-nav 1 = 15 | Tổng nghịch đảo hạng của các đích chia cho tổng tối đa đạt được (1 + 1/2 + … + 1/n); một đích thì bằng reciprocal rank (xem D9) | Success@1, Success@5 |
| Metadata-set | META exact 4 | F1@20 so với gold đầy đủ | P@20, R@20 |
| Set-finding | SEM 20 + META sem/modifier 6 + HARD còn lại 9 = 35 | hmean(capped pooled recall@20, nDCG@10) | P@10, số bài relevant duy nhất mà chỉ hệ thống đó tìm ra, recall trên gold một phần (độc lập với judge) |
| Abstain | UNMET 6 | 1 nếu hệ thống nói rõ không bài nào thoả hết / gắn cờ đúng ràng buộc không thoả | Near-miss có trong top-20 không; "false assurance" (khẳng định near-miss thoả ràng buộc sai) |

- **Điểm tổng (chính):** trung bình điểm trên 54 câu không thuộc UNMET, theo quy ước của AstaBench. Phân tích độ nhạy: trung bình macro theo lớp.
- **Capped pooled recall** = |top-20 ∩ R| / min(|R|, 20), với R là tập bài relevant được hợp từ **mọi** hệ thống và mọi round.
  - Khác AstaBench (mẫu số lấy từ các biến thể PaperFinder), cách này không thiên vị hệ thống nào.
  - Đây là recall *tương đối*: bài mà không hệ thống nào tìm ra thì không được tính (nêu ở §10).
  - Câu hỏi có R rỗng bị loại khỏi tổng và được báo cáo riêng.
- **Metric phụ:**
  - Độ trễ (trung vị).
  - Độ ổn định giữa R1 và R2: Jaccard@20, RBO (p = 0.9).
  - Độ chồng lấn giữa fast và diligent.
  - **Độ trung thực của lời giải thích:** với top-5 của mỗi lượt Asta/Labs trên lớp set-finding, judge kiểm tra từng khẳng định trong lời giải thích so với bằng chứng trung lập → tỉ lệ khẳng định không có căn cứ.
  - Các chỉ số của probe (§3).

## 9. Kế hoạch phân tích (đăng ký trước)

- **Giả thuyết xác nhận:** 4 so sánh có cặp trên điểm tổng, hiệu chỉnh Holm:
  - H1: `asta_fast` vs `gs_raw`.
  - H2: `asta_fast` vs `gs_kw`.
  - H3: `asta_fast` vs `scholar_labs`.
  - H4: `asta_diligent` vs `asta_fast` (42 câu có chạy diligent và có điểm).
- **Kiểm định:** sign-flip permutation trên chênh lệch theo câu hỏi (10 000 lần); khoảng tin cậy 95% bằng bootstrap theo câu hỏi.
- **Cỡ hiệu ứng phát hiện được** (80% power): d ≈ 0.38 với n = 54 (α = 0.05), d ≈ 0.45 sau Holm. H4 với n = 42: d ≈ 0.52. Đây là ước lượng xấp xỉ chuẩn.
- **Khám phá (không kết luận nhân quả):** phân theo lớp chấm, theo kiểu thách thức, theo nguồn (tự soạn vs benchmark → nhiễm dữ liệu), CS vs ngoài CS, theo độ dài câu hỏi, độ trễ, độ ổn định, đóng góp riêng, độ trung thực lời giải thích, UNMET, probe.
  - Các nhóm có n < 10 chỉ báo cáo mô tả kèm ví dụ định tính, không kiểm định.
- **Phân tích lỗi:** mỗi trường hợp hỏng ở HARD/UNMET/NAV được gán **một** nhãn lỗi chính theo bảng mã:
  - không hiểu ràng buộc;
  - hiểu nhưng không lọc;
  - không có trong chỉ mục (kiểm tra bằng tra tiêu đề trực tiếp);
  - xếp hạng sai;
  - giải thích sai.
  
  Bảng mã này là nguồn chính cho các phát hiện "không hiển nhiên" (C1.3), và là đầu vào để chọn tính năng Part 3.

## 10. Rủi ro cho tính hợp lệ và cách giảm

| Rủi ro | Cách giảm |
|---|---|
| Không có nhãn người | Kiểm định V1–V4 trên dữ liệu có đáp án biết trước; hai judge khác họ model; nêu rõ trong báo cáo |
| Rubric và judge có thể cùng họ model (lỗi tương quan) | Judge phụ khác họ; judge tổng thể không dùng rubric |
| Recall tương đối | Báo cáo cả recall trên gold một phần (do chuyên gia SPARBench/LitSearch gán) |
| Chỉ mục khác nhau | Tra tiêu đề trực tiếp để tách lỗi "không có trong chỉ mục" với lỗi "có nhưng không tìm ra"; ghi mức bằng chứng |
| Asta có thể đã tinh chỉnh trên LitSearch/PaSa | Báo cáo tách theo nguồn |
| Product thay đổi theo thời gian, cá nhân hoá | Gói gọn trong 3 ngày; một tài khoản; ghi ngày giờ UTC; Round 2 đo dao động |
| Thiên lệch của người vận hành | Văn bản nhập và câu trả lời khi bị hỏi lại đều cố định; parser HTML thay vì chép tay; thứ tự ngẫu nhiên có seed |
| Bộ câu hỏi nặng về CS (43/60) | Tuyên bố phạm vi rõ; 17 câu ngoài CS để kiểm tra khả năng tổng quát hoá, chỉ mô tả |
| n nhỏ ở một số nhóm | Chỉ 4 giả thuyết xác nhận; phần còn lại là khám phá |
| `gs_kw` do LLM soạn | Sinh từ văn bản câu hỏi, đóng băng, kiểm tra rò rỉ; `gs_raw` làm cận dưới |

## 11. Khối lượng và lịch

| Hạng mục | Số lượt chạy | Ước tính |
|---|---|---|
| Round 1 | 288 (60 × 4 điều kiện + 48 diligent) | ~8.2 giờ |
| Round 2 | 60 | ~1.3 giờ |
| Probe | 39 | ~1 giờ |
| Pilot | ~15 | ~0.5 giờ |
| **Tổng chạy tay** | **~400** | **~11 giờ**, chia 4–5 phiên |

Phần tự động:
- Chuẩn hoá, lấy bằng chứng, 2–3 judge × khoảng 3–4k cặp, kiểm định V1–V4 (khoảng 230 cặp đã biết đáp án).
- Chi phí LLM ước tính $50–100 [INFERENCE: ~3k token/cặp].

Lịch:
- Ngày 1: pilot + parser.
- Ngày 2–4: Round 1.
- Ngày 4: probe.
- Ngày 5: Round 2 và chấm.
- Ngày 6: phân tích.

**Phụ thuộc bên ngoài:**
- S2 API key (snippet search; không có key thì bị 429).
- Key LLM cho hai judge.
- (Tuỳ chọn) Các key cho `asta_oss`.
- Tài khoản Asta và tài khoản Google có quyền dùng Scholar Labs.

## 12. Ánh xạ tới tiêu chí chấm

- **C1.1 (phương pháp công bằng):**
  - cùng đầu vào;
  - `gs_kw` cho GS cơ hội công bằng;
  - pool và bằng chứng trung lập;
  - rubric đóng băng có hash;
  - đăng ký trước giả thuyết và phân tích;
  - kiểm định judge;
  - chạy lặp.
- **C1.2 (cơ chế có bằng chứng):**
  - trace, độ trễ, so sánh fast/diligent;
  - probe modifier, phủ định, metadata, affiliation;
  - log của `asta_oss`;
  - đối chiếu với mô tả của Ai2 (blog, AstaBench App. F.3).
- **C1.3 (phát hiện không hiển nhiên):**
  - lớp UNMET và tỉ lệ "false assurance";
  - độ trung thực lời giải thích;
  - đóng góp riêng của từng hệ thống;
  - so sánh agent cùng chỉ mục (GS → Labs);
  - độ ổn định;
  - tách theo nguồn (nhiễm dữ liệu).
- **C1.4 (định vị):** đặt kết quả cạnh LitSearch Table 7, PaSa Table 4/5, AstaBench Table 5, CompLit (xem `literature_survey.md`).

## 13. Nhật ký sai lệch so với giao thức

| # | Ngày | Ghi trước khi có kết quả? | Thay đổi | Lý do |
|---|---|---|---|---|
| D1 | 2026-11-23 | Có, trước mọi lượt chấm | Kiểm định V1/V2 bỏ 156/826 ràng buộc CompLit loại `comparative` (ví dụ "dùng kiến trúc khác bài X"). Ngưỡng giữ nguyên, tính trên các ràng buộc content / figural / metadata còn lại | Loại này khẳng định quan hệ với bài khác, không kiểm chứng được từ văn bản bài đích; rubric thật không có loại tiêu chí này |
| D2 | 2026-11-23 | Có | V3 dùng hai tier Claude: `default` là judge chính, `smol` là judge phụ (tier `slow` không có trong môi trường), thay cho hai họ model khác nhau. Model không được pin phiên bản: model tự báo tên là "Claude Code" | Người dùng chưa có key LLM. Vì vậy đây là đồng thuận cùng họ model giữa một model lớn và một model nhỏ, bằng chứng yếu hơn; kết quả không được diễn giải như đồng thuận giữa hai họ |
| D3 | 2026-11-23 | Có | Bằng chứng cho phép kiểm định lấy từ toàn văn arXiv (BM25 top-2 đoạn 120 từ cho mỗi tiêu chí, tối đa 14 đoạn), không dùng S2 snippet | Không có S2 key. Thuật toán chọn đoạn giống nhau cho mọi mục và không phụ thuộc nhãn |
| D4 | 2026-11-23 | Có | Hai judge do 2 sub agent chạy mù: chỉ thấy `judging/calibration/blind_items.jsonl` (id ẩn danh, tiêu chí trộn thứ tự và đổi tên, thứ tự mục trộn). Khoá đáp án nằm ngoài repo đến khi cả hai chạy xong | Người thiết kế giao thức biết đáp án nên không trực tiếp chấm |
| D5 | 2026-11-23 | Có | Đăng ký thêm chỉ số chẩn đoán: tỉ lệ vi phạm sai trên ràng buộc đúng (theo loại), tỉ lệ `injected` bị chấm `not_satisfied`, so sánh toàn văn với chỉ abstract | Phân biệt lỗi do judge với lỗi do thiếu bằng chứng |
| D6 | 2026-11-23 | Ghi **sau** khi có kết quả lần 1, **trước** lần chạy thử bằng chứng | Kết quả lần 1 (quy tắc đăng ký trước R0, bằng chứng BM25): V1 = 0.567 (trượt), V2a = 0.967, V2c = 1.0. Thử thêm một cấu hình bằng chứng "toàn bài" (≤ 15k từ, không trích đoạn), cùng judge chính, chạy mù. Chia 2 nửa theo nhãn: nếu trên nửa 0 V1 tăng ≥ 10 điểm và V2a ≥ 0.85 thì chính sách bằng chứng đổi thành "toàn bài khi có toàn văn"; con số báo cáo lấy từ nửa 1. Quy tắc gộp R0 giữ nguyên (các quy tắc nới lỏng chỉ đổi độ nhạy lấy độ đặc hiệu, không quy tắc nào đạt cả hai ngưỡng) | Phân tích lỗi cho thấy judge hiếm khi sai ở từng tiêu chí (vi phạm sai khoảng 1%). V1 trượt chủ yếu vì `unknown`/`partial` do thiếu bằng chứng (chỉ abstract: V1 = 0.067) |
| D7 | 2026-11-25 | Ghi **sau** khi có kết quả D6, **trước** khi dựng tập mới | Kết quả D6: nửa 0 đạt điều kiện → chính sách bằng chứng đổi sang "toàn bài". Trên nửa 1, V1 = 0.667 [0.49, 0.81], vẫn trượt. Phân tích lỗi: 27/38 verdict chưa thoả ở bài đúng nằm ở ràng buộc `figural` (khẳng định đọc từ hình bằng VLM, văn bản không chứa). Thăm dò (đã nhìn dữ liệu, không dùng làm kết luận): bỏ ràng buộc figural không bị cài thì V1 = 0.917. **Kiểm định xác nhận, chạy một lần duy nhất:** tập mới 60 positive + 60 near-miss + 100 random negative từ CompLit, không trùng bộ 60 câu Part 1 và không trùng tập kiểm định thứ nhất (cả câu hỏi lẫn bài đích). Bỏ các ràng buộc `comparative` và `figural` không bị cài; mỗi mục phải còn ≥ 2 ràng buộc. Ràng buộc bị cài luôn được giữ dù thuộc loại figural. Bằng chứng toàn bài (≤ 15k từ), judge chính (tier `default`), quy tắc gộp R0, ngưỡng giữ nguyên (V1 ≥ 0.85, V2a ≥ 0.85, V2c ≥ 0.95). Judge phụ (`smol`) chạy cùng tập để báo cáo đồng thuận. Nếu trượt: dừng, báo cáo, không lặp thêm | Rubric thật (§6) chỉ có tiêu chí kiểm chứng được từ title/abstract/toàn văn/metadata, không có tiêu chí chỉ thấy trong hình. Vì vậy loại bỏ figural khiến tập kiểm định giống điều kiện triển khai hơn. Tập mới tránh rò rỉ từ việc đã nhìn dữ liệu |
| D8 | 2026-11-25 | Kết quả của D7 (chạy một lần, không lặp) | **Judge chính (`default`, toàn bài): V1 = 0.933 [0.84, 0.97] đạt; V2a = 0.967 [0.89, 0.99] đạt (`not_satisfied` rõ ràng: 0.85); V2b = 0.883; V2c theo đúng ngưỡng đăng ký (grade 0) = 0.90 [0.83, 0.95] TRƯỢT ngưỡng 0.95; grade ≤ 1 = 0.97.** 3/100 negative ngẫu nhiên bị chấm relevant đều có đúng 2 ràng buộc rỗng nghĩa của CompLit ("N/A", "No Tests Performed", "true") nên judge chấm `satisfied`; đây là lỗi dữ liệu kiểm định, không có trong rubric thật (mọi tiêu chí đều là một khẳng định kiểm chứng được). Judge phụ (`smol`, toàn bài): V1 = 0.633 trượt, vi phạm sai trên ràng buộc đúng = 8.5%; κ criterion giữa hai judge = 0.735, κ relevant = 0.600. Kết luận đăng ký: dùng judge `default` + bằng chứng toàn bài + rubric không chứa tiêu chí chỉ thấy trong hình làm judge chính của Part 1 và Part 2; báo cáo V2c là trượt về mặt chữ; judge `smol` chỉ dùng cho kiểm tra độ nhạy (bảo thủ hơn, V1 thấp). Chính sách bằng chứng: toàn bài khi có toàn văn; chỉ abstract không được dùng để kết luận "không liên quan" (V1 chỉ abstract = 0.07 ở tập 1). Rủi ro còn lại: cả hai judge cùng họ Claude và chưa được pin phiên bản | Đóng băng cấu hình judge; không điều chỉnh thêm trên dữ liệu kiểm định |
| D9 | 2026-11-25 | Có, trước khi có dữ liệu hệ thống nào | Điểm known-item: thay "MRR trung bình trên các đích" bằng tổng 1/hạng của các đích chia cho (1 + 1/2 + … + 1/n). Chỉ ảnh hưởng câu nhiều đích (OWN-HARD-07, n = 2); với một đích không đổi | Cách cũ cho hệ thống hoàn hảo chỉ 0.75 trên câu hai đích (hai bài không thể cùng hạng 1). Phát hiện khi kiểm thử pipeline bằng dữ liệu giả lập |
| D10 | 2026-11-25 | Có, trước mọi lượt chạy hệ thống | `asta_fast` chọn **Standard search** trên Find papers. Trang tải mới để sẵn **Deep search** ("Slower, but digs deeper"). Phiên đã đăng nhập, trước khi tải lại, đang hiện Standard search. `asta_diligent` vẫn chỉ là câu follow-up trong cùng thread, không bấm Deep search. Mỗi thread mới phải chọn lại Standard search vì lựa chọn không được giữ sau khi tải lại | Sản phẩm đổi nút chế độ sau ngày đóng băng. Điều kiện đăng ký tên là fast. Để nguyên Deep search sẽ trộn baseline với chế độ đào sâu và làm H4 không còn là fast so với follow-up |
| D11 | 2026-11-25 | Có, trước mọi lượt chạy hệ thống | Scholar Labs mặc định hiện **10 bài** và có nút "More results". Với `scholar_labs`, bấm nút này **một lần** để tới 20 bài (SOP bước 5). Nếu sau lần bấm danh sách không dài thêm (pilot UNMET: yêu cầu `mr=1` trả lại đúng 10 id cũ, nút vẫn còn), dừng, ghi `more_results_clicks` và `more_results_exhausted: true` vào bản ghi; Labs khi đó được tính với số bài thực tế hiển thị (< 20). Độ trễ Labs không tính lần bấm này | Giao thức đăng ký top-20 cho mọi hệ thống; để Labs ở 10 bài làm recall@20 của nó bị thiệt. Pilot cho thấy nút không phải lúc nào cũng thêm bài, nên Labs có thể chỉ trả < 20 và đó là một kết quả cần báo cáo, không phải lỗi thao tác |
| D12 | 2026-11-25 | Có, trước mọi lượt chạy hệ thống | `latency_s` trong Round 1, Round 2 và probe **luôn là đồng hồ bấm tay** từ lúc gửi đến lúc danh sách cuối hiện ra, với mọi hệ thống. Con số do hệ thống tự báo (Asta "Researched for N s", thời gian `session_data` của Labs, `domContentLoaded` của Scholar) ghi riêng vào `system_reported_s`. Các dòng pilot giữ cách đo cũ, không dùng để phân tích | Pilot cho thấy ba cách đo khác nhau: Asta UNMET tự báo 62 s nhưng trang vẫn "Finalizing" ở 98 s. Chỉ đồng hồ bấm tay so sánh được giữa các hệ thống |
| D13 | 2026-11-26 | Có, trước mọi bước chuẩn hoá, pooling và chấm dữ liệu hệ thống | **Dừng chạy tay, thu hẹp Part 1.** Dữ liệu cuối cùng: 9 lượt Round 1 trên 2 câu (OWN-HARD-03 × 5 điều kiện; OWN-HARD-04 × `asta_fast`, `asta_diligent`, `gs_raw`, `scholar_labs`, thiếu `gs_kw`) và 11 lượt pilot (PILOT-NAV, PILOT-SEM, PILOT-UNMET). Round 2, probe và 58 câu còn lại bị huỷ. (1) H1–H4, kiểm định permutation, bootstrap và các phân tích theo nhóm ở §9 bị huỷ; không báo p-value hay khoảng tin cậy cho so sánh hệ thống. (2) Hai câu Round 1 vẫn đi qua pipeline §5–§8 (chuẩn hoá, pool, bằng chứng trung lập, judge D8, metric §8) và chỉ được báo cáo là số liệu mô tả của từng câu. (3) Lượt pilot chỉ dùng làm quan sát định tính về hành vi (router, thông báo hệ thống, số bài, độ trễ), không chấm, không tính metric. (4) `asta_oss` bị huỷ vì không có key OPENAI/S2/COHERE/GOOGLE. C1.2 dựa trên đối chiếu tài liệu Ai2 (blog, AstaBench App. F.3), mã nguồn `allenai/asta-paper-finder` (chỉ đọc, không chạy) và trace quan sát được. (5) So sánh định lượng với Asta ở Part 2 dùng số Ai2 đã công bố (AstaBench, LitSearch); điều kiện chạy khác nhau nên chỉ là tham chiếu, không phải so sánh có kiểm soát | Người dùng quyết định không chạy tay thêm. Môi trường chỉ có key OpenAlex. Với n = 2 câu mọi kiểm định đều vô nghĩa; giữ pipeline cho 2 câu để số mô tả vẫn đi qua cùng quy trình đã đóng băng |
| D14 | 2026-11-26 | Có, trước khi pool và chấm | Thêm hai điều kiện tự động `pf_fast` và `pf_diligent` (agent Part 2, `part2/paperfinder`) cho 2 câu Round 1 (OWN-HARD-03, OWN-HARD-04), sinh bằng `part2/eval/part1_runs.py`. Mỗi lượt lưu top-20 theo đúng định dạng `runs/R1-<qid>-<cond>.json` và đi qua cùng pipeline §5–§8 (chuẩn hoá, pool chung, bằng chứng trung lập, judge D8). `latency_s` của hai điều kiện này là thời gian chạy `find_papers`, không phải đồng hồ bấm tay (D12). Kết quả chỉ báo cáo mô tả như D13 | Cho Part 2 một so sánh cùng pool và cùng judge với Asta và Google Scholar trên dữ liệu thật đã có, không cần chạy tay thêm |

## 14. Tệp và cách tái lập

```
part1/
  PROTOCOL.md                      tài liệu này
  data/own_queries.json            34 câu tự soạn (+gold/seed)
  data/sources/                    LitSearch, SPARBench, CompLit (tải tự động)
  data/meta_gold.json              gold metadata từ OpenAlex (spec + entity id pin)
  data/queries.jsonl               60 câu cuối (gold, rubric, gs, split)
  data/rubrics_draft.json          bản nháp rubric: prompts/rubric.md + văn bản câu hỏi, model Claude
                                   (công cụ AI của phiên làm việc); lưu làm artefact, không sinh lại
  data/judge_calibration.jsonl     120 cặp có đáp án biết trước cho V1/V2 (CompLit, ngoài bộ 60 câu)
  data/rubric_overrides.json       15 chỉnh sửa tay, có lý do
  data/rubrics.json / .lock        rubric đóng băng + sha256
  data/probes.jsonl                21 probe cơ chế
  data/run_sheet.csv               387 lượt chạy, có thứ tự
  prompts/                         rubric, judge_rubric, judge_holistic
  templates/run_record.schema.json schema ghi một lượt chạy
  scripts/build_queryset.py        → queries.jsonl
  scripts/compute_meta_gold.py     → meta_gold.json
  scripts/freeze_rubrics.py        → rubrics.json + lock
  scripts/make_run_sheet.py        → run_sheet.csv
  scripts/metrics.py               định nghĩa metric (§6, §8)
  scripts/build_judge_calibration.py → judge_calibration.jsonl
  scripts/calib_evidence.py        → judging/calibration/blind_items.jsonl + khoá đáp án (toàn văn arXiv, BM25)
  scripts/judge_lib.py             judge: prompt đóng băng, schema, kiểm tra định dạng, runner chạy tiếp được
  scripts/score_calibration.py     mở khoá + V1/V2/V3 → judging/calibration/report.json, errors.md
  judging/calibration/             đầu vào mù, output thô của judge, khoá (chỉ sau khi chấm xong), báo cáo
  scripts/common.py                đường dẫn, .env, lớp chấm, cache ghi đĩa, client OpenAlex có đếm credit
  scripts/normalize.py             tiêu đề/URL → OpenAlex ID (URL → Crossref → OpenAlex search), gộp bản preprint/xuất bản
  scripts/fetch_evidence.py        metadata + toàn văn (arXiv / open access) → cache/evidence/<W>.json
  scripts/pool_and_judge.py        pool → items → (judge) → data/grades.json
  scripts/analyze.py               điểm theo câu, 4 giả thuyết, nhóm, ổn định, probe → analysis/
  scripts/selftest.py              kiểm thử end-to-end bằng dữ liệu giả lập (8 câu, 3 hệ thống giả)
  scripts/parse_html.py            đọc lại HTML đã lưu (Asta, Google Scholar, Labs), đối chiếu với runs/*.json; `export` → runs/parsed/
  scripts/scrub.py                 bản đã xoá dữ liệu cá nhân của runs/ → release/runs/ (bản gốc không đổi, có tự kiểm tra). **Chỉ nộp `release/`, không nộp `runs/`**
  runs/<run_id>.json               mỗi lượt chạy tay (schema: templates/run_record.schema.json)
  data/annotations/abstain.json    {run_id: {"abstained": true|false}}: gán tay cho 6 câu UNMET
```

Lệnh tái lập:

```bash
python scripts/compute_meta_gold.py && python scripts/freeze_rubrics.py \
  && python scripts/build_queryset.py && python scripts/make_run_sheet.py \
  && python scripts/build_judge_calibration.py \
  && python scripts/calib_evidence.py --key <ngoài repo>/calib_key.json
# rồi chạy judge_lib.run(...) cho từng judge/điều kiện, sau đó score_calibration.py
```
