# Kịch bản demo Prentiq — 10 phút (điều hướng chính xác)

Chuẩn bị: `bash scripts/demo_healthcheck.sh` phải PASS trước khi demo.
Đăng nhập: `lan.tran` / `prentiq` tại http://127.0.0.1:8069 — vào thẳng
màn hình **Overview**. (Toàn bộ dữ liệu minh họa là giả lập.)

## 1. Overview (≈1 phút)

Đứng yên ở màn hình đầu tiên.

- Hàng **Production**: job trễ, job đến hạn trong 7 ngày, job chờ duyệt
  artwork, job đang mở.
- Hàng **Sales and Money**: báo giá đang mở, estimate chờ duyệt, giá trị đơn
  đang làm, margin thực tế và hao hụt tháng này so với tháng trước.
- **Attention Needed**: việc cần xử lý, nhóm theo người phải làm; job chưa có
  hạn giao cũng được nêu tên ở nhóm **No due date**.
- **Job Board**: job gần hạn nhất trước, rồi job vừa xong: JOB/26/0002
  (đang in) và JOB/26/0001 (hoàn thành).

Một câu: *"Toàn bộ nhà máy trên một màn hình — số liệu thật, không phải mockup."*

## 2. Estimate (≈2 phút)

**Sales ▸ Estimates ▸ EST/26/0003 (Aurora Travel Co)** → bấm
**Compute Options**.

- Tab **Options**: mỗi số lượng là một phương án — route, planned cost,
  đơn giá, tổng, **Markup (%)** (cộng trên giá thành), **Margin on Price
  (%)** (lãi trên giá bán), badge phương án đã chọn.
- Mở một dòng option → **Cost Buildup**: từng dòng chi phí (giấy gồm hao
  hụt, kẽm, công đoạn in setup/chạy máy) kèm đơn giá và **nguồn đơn giá**.

## 3. Excluded Routes (≈1 phút)

Cùng estimate → tab **Excluded Routes**.

- Máy in kỹ thuật số bị loại: khổ giấy 650×920 mm vượt giới hạn cấu hình
  của máy (hỗ trợ tối đa 330×488 mm), kèm các số lượng bị ảnh hưởng.

Một câu: *"Giới hạn máy móc là dữ liệu cấu hình — không phải logic viết
cứng trong code."*

## 4. Quotation + PDF (≈1,5 phút)

**Sales ▸ Quotations ▸ S00003 (Delta Logistics)** → menu ⚙ →
**Print ▸ Quotation / Order**.

- PDF thật: logo + địa chỉ An Phú Printworks, tiếng Việt một ngôn ngữ,
  mô tả quy cách (Chất liệu / Màu in / Gia công sau in / Số lượng), bảng
  **Phương án số lượng** với badge "Đã chọn", VAT 10% nhất quán từ dòng
  hàng đến tổng, footer số trang.

## 5. Print Job (≈2 phút)

Trên **Overview**, bấm thẻ **JOB/26/0001 — Mekong Foods Spring Catalogue**.
(Trong **Production ▸ Jobs**, danh sách mặc định chỉ hiện job đang mở: bỏ bộ
lọc **Open** để thấy job đã hoàn thành.)

- Danh tính job dẫn đầu: mã job + trạng thái **Completed**, tên sản phẩm,
  khách hàng, số lượng 5,000, hạn giao, người phụ trách.
- Tab **Materials**: giấy đã gồm hao hụt, đã tiêu hao đủ.
- Tab **Operations**: chuỗi công đoạn có ràng buộc thứ tự.
- Smart buttons: Order, Waste, Outsourced (PO ép kim), Delivery, Invoices.
- Chatter: job được tạo tự động từ báo giá S00001, artwork được duyệt.

Một câu: *"Xác nhận báo giá là hệ thống tự sinh toàn bộ job sản xuất."*

## 6. Job Cost (≈1,5 phút)

Cùng job → tab **Job Cost**.

- Khối kết quả 10 giây: doanh thu 60,000,000 ₫ · kế hoạch 46,155,690 ₫ ·
  thực tế 39,642,768 ₫ · **Favorable — 14.1% under plan** · driver lớn
  nhất: Printing / Machine · margin thực tế 33.9%.
- Bảng so sánh Planned / Actual / Variance theo từng nhóm chi phí;
  hao hụt tách riêng, không tính trùng.

## 7. Adaptability (≈1 phút)

**Configuration ▸ Production Resources** → mở capability của máy offset.

- Ràng buộc (khổ giấy, số màu) và rate card (setup, đơn giá chạy máy,
  hao hụt) đều là **dữ liệu**.

Một câu: *"Triển khai cho một nhà in khác chủ yếu là cấu hình máy móc,
đơn giá và chính sách — không phải viết lại phần mềm."*

## Nếu có thời gian (job thứ hai)

**Production ▸ Jobs ▸ JOB/26/0002** — job digital đang sản xuất: route
digital được chọn hoàn toàn do ràng buộc máy; work order đang chạy.

## Không nói / không hứa

- Không tuyên bố tuân thủ kế toán/hóa đơn điện tử Việt Nam.
- Không nói đơn giá demo là đơn giá thị trường (dữ liệu giả lập).
- Quy tắc tính giá sẽ được **hiệu chỉnh** theo báo giá lịch sử của khách.
