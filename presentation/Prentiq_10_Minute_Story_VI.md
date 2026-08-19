# Prentiq — Kịch bản trình bày 10 phút (tiếng Việt)

Dùng kèm bộ slide `Prentiq_Gioi_Thieu_10_Phut_VI.pdf` (10 slide).
Nếu demo trực tiếp thay vì chiếu slide, dùng điều hướng chính xác trong
[`docs/DEMO_10_MINUTES_VI.md`](../docs/DEMO_10_MINUTES_VI.md).

**Nguyên tắc:** nói về vận hành và tiền — không nói về công nghệ nền.
Nếu khách hỏi nền tảng kỹ thuật, trả lời sau buổi demo (tài liệu kỹ
thuật có đầy đủ).

---

## Slide 1 — Mở đầu (45 giây)

> "Bên em đã có sẵn một reference ERP/MIS dành cho vận hành doanh
> nghiệp in. Em muốn demo nhanh cho chị một vòng: từ lúc nhận yêu cầu
> khách hàng, tính giá, đưa job xuống sản xuất, cho tới lúc biết chính
> xác job đó lời/lỗ thế nào."

> "Điểm quan trọng nhất: đây không phải ý tưởng hay mockup — hệ thống
> đang chạy trọn vòng đời, và được thiết kế để hiệu chỉnh theo máy móc,
> quy trình và cách tính giá của từng doanh nghiệp."

## Slide 2 — Vòng đời đơn in (45 giây)

> "Toàn bộ vòng đời một đơn in nằm trong một hệ thống: yêu cầu khách
> hàng → đặc tả sản phẩm → tính giá → báo giá → job sản xuất → giao
> hàng, hóa đơn → và cuối cùng là lãi/lỗ thực tế của từng job."

> "Nghĩa là sales, xưởng và tài chính quản trị nhìn cùng một nguồn dữ
> liệu — không còn mỗi bộ phận một file Excel."

## Slide 3 — Màn hình điều hành (60 giây)

> "Đây là màn hình người quản lý thấy mỗi sáng: bao nhiêu báo giá đang
> mở và trị giá bao nhiêu, bao nhiêu job đang chạy, job nào trễ, margin
> kế hoạch với margin thực tế, và chi phí hao hụt."

> "Phần 'Attention Needed' là hệ thống tự nêu việc cần xử lý — báo giá
> khách chưa trả lời, estimate chờ duyệt, job sắp đến hạn."

> "Không cần ghép Excel từ nhiều bộ phận để biết hôm nay nhà máy đang
> ở trạng thái nào."

## Slide 4 — Báo giá giải thích được (90 giây) — ĐIỂM NHẤN 1

> "Đây là phần em muốn chị xem kỹ nhất. Khi tính giá, hệ thống không
> trả về một con số — nó trả về các **phương án**: cùng một sản phẩm ở
> 2.000, 5.000, 10.000 bản, mỗi phương án có route sản xuất, chi phí kế
> hoạch, đơn giá và margin."

> "Mở một phương án ra là thấy cost buildup từng dòng: giấy đã gồm hao
> hụt, kẽm, công setup, giờ chạy máy — và mỗi dòng lưu cả đơn giá lẫn
> **nguồn** của đơn giá đó."

> "Tức là 6 tháng sau nhìn lại một báo giá, vẫn trả lời được câu hỏi
> 'con số này ở đâu ra' — kể cả khi rate card đã thay đổi."

## Slide 5 — Vì sao một phương án không khả thi (60 giây) — ĐIỂM NHẤN 2

> "Hệ thống còn cho biết những phương án nó đã xét nhưng **loại**. Ví dụ
> ở đây: máy in kỹ thuật số bị loại vì khổ giấy 650×920 vượt giới hạn
> cấu hình của máy — hệ thống ghi rõ máy này hỗ trợ tối đa khổ nào."

> "Điều đó có nghĩa là giới hạn máy móc là **dữ liệu cấu hình**. Khi
> chị thêm máy mới hoặc đổi khổ giấy, không ai phải sửa phần mềm —
> chỉ cập nhật cấu hình."

## Slide 6 — Từ báo giá sang xưởng (90 giây)

> "Khi khách chốt và báo giá được xác nhận, hệ thống **tự sinh toàn bộ
> job sản xuất**: JOB/26/0001 ở đây — vật tư đã gồm hao hụt, chuỗi công
> đoạn đúng thứ tự, đơn gia công ngoài cho phần ép kim, và cổng duyệt
> artwork trước khi cho chạy máy."

> "Trên hồ sơ job có đủ: khách hàng, số lượng, hạn giao, người phụ
> trách, trạng thái — và các nút đi thẳng tới đơn hàng, hao hụt, giao
> hàng, hóa đơn. Không ai phải nhập lại dữ liệu từ báo giá sang xưởng."

## Slide 7 — Lãi/lỗ thực tế (90 giây) — ĐIỂM NHẤN 3

> "Đây là phần tài chính quản trị quan tâm nhất. Job này doanh thu 60
> triệu, chi phí kế hoạch 46,16 triệu — nhưng chi phí **thực tế** chỉ
> 39,64 triệu: thấp hơn kế hoạch 14,1%, margin thực tế 33,9%."

> "Quan trọng hơn con số tổng: hệ thống chỉ ra chênh lệch nằm ở **nhóm
> chi phí nào** — ở job này là công đoạn in/chạy máy. Vật tư, chạy máy,
> gia công ngoài, hao hụt — từng nhóm có kế hoạch, thực tế và chênh
> lệch riêng, hao hụt tách bạch không tính trùng."

> "Tức là sau mỗi job, chị biết chính xác mình lời/lỗ ở đâu — không
> phải đợi cuối quý."

## Slide 8 — Khả năng thích ứng (60 giây)

> "Mỗi doanh nghiệp in vận hành khác nhau — máy khác, khổ giấy khác,
> cách tính hao hụt khác, chính sách margin khác. Prentiq giữ engine
> chung, còn những khác biệt đó nằm ở cấu hình: nhóm sản phẩm, máy móc,
> vật liệu, công đoạn, rate card, vendor, chính sách margin."

> "Em không nói mọi thứ đều chỉ là cấu hình — có những yêu cầu đặc thù
> sẽ cần phát triển thêm. Nhưng phần lõi báo giá – sản xuất – giá thành
> thì đã chạy, và khác biệt của từng nhà in được đưa vào đúng tầng."

## Slide 9 — Cách triển khai (60 giây)

> "Triển khai thực tế đi theo bốn bước. Một: **Discovery** — em khảo
> sát cách bên chị đang báo giá, file Excel, báo giá cũ kèm cách tính.
> Hai: **Calibration** — nhập máy móc, đơn giá, hao hụt, margin và đối
> chiếu kết quả hệ thống với báo giá thật của bên chị. Ba:
> **Adaptation** — chỉnh workflow, tích hợp, yêu cầu kế toán. Bốn:
> **chạy song song** trên đơn hàng thật rồi mới chuyển hẳn."

> "Điểm mấu chốt: chúng ta không bắt đầu xây ERP từ số 0 — chúng ta map
> một hệ thống đang chạy vào cách doanh nghiệp của chị vận hành."

## Slide 10 — Chốt (30 giây)

> "Bước tiếp theo hợp lý nhất là một buổi demo trực tiếp khoảng 30
> phút: em đi trọn một đơn hàng từ báo giá đến lãi/lỗ thực tế trên hệ
> thống đang chạy, bằng dữ liệu gần với sản phẩm của bên chị. Sau đó
> nếu thấy phù hợp, mình bắt đầu bước khảo sát."

---

## 5 câu hỏi tự nhiên sau demo

1. Hiện bên chị báo giá bằng hệ thống hay Excel?
2. Nhóm sản phẩm nào chiếm nhiều doanh thu/job nhất?
3. Bên chị đang có những máy chính nào và tính machine cost thế nào?
4. Các công đoạn nào thường outsource?
5. Sau khi job hoàn thành, hiện tại bên chị có biết chính xác planned
   margin vs actual margin không?

(Đây là câu hỏi gợi mở — khảo sát đầy đủ diễn ra ở buổi Discovery,
theo [`docs/CLIENT_DISCOVERY.md`](../docs/CLIENT_DISCOVERY.md).)

## Không tuyên bố

- Không nói "tuân thủ kế toán/hóa đơn điện tử Việt Nam" (chưa kiểm định).
- Không nói "phù hợp mọi nhà in / mọi công nghệ in".
- Không nói đơn giá demo là đơn giá thị trường — toàn bộ dữ liệu minh
  họa là giả lập.
- Dùng đúng định vị: *sản phẩm tham chiếu, cấu hình được, chạy trọn
  vòng đời, sẵn sàng cho khảo sát và hiệu chỉnh theo doanh nghiệp.*
