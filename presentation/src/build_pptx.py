# Build the editable PPTX version of the Prentiq 10-minute deck.
# Run from the repository root:  python presentation/src/build_pptx.py
import os

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt

INK = RGBColor(0x16, 0x23, 0x3B)
MUTED = RGBColor(0x5B, 0x67, 0x79)
TEAL = RGBColor(0x0F, 0x9D, 0x9D)
TEAL_D = RGBColor(0x0B, 0x7D, 0x7D)
PANEL = RGBColor(0xF4, 0xF7, 0xF9)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
FAINT = RGBColor(0x9A, 0xA5, 0xB1)

prs = Presentation()
prs.slide_width = Inches(13.333)
prs.slide_height = Inches(7.5)
BLANK = prs.slide_layouts[6]


def slide():
    s = prs.slides.add_slide(BLANK)
    bar = s.shapes.add_shape(1, 0, 0, prs.slide_width, Inches(0.09))
    bar.fill.solid()
    bar.fill.fore_color.rgb = TEAL
    bar.line.fill.background()
    return s


def text(s, x, y, w, h, content, size, color=INK, bold=False,
         align=PP_ALIGN.LEFT):
    box = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = box.text_frame
    tf.word_wrap = True
    first = True
    for line in content.split("\n"):
        p = tf.paragraphs[0] if first else tf.add_paragraph()
        first = False
        p.alignment = align
        r = p.add_run()
        r.text = line
        r.font.size = Pt(size)
        r.font.bold = bold
        r.font.color.rgb = color
        r.font.name = "Segoe UI"
    return box


def bullets(s, x, y, w, items, size=15):
    box = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(4.5))
    tf = box.text_frame
    tf.word_wrap = True
    for i, item in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.space_after = Pt(10)
        r = p.add_run()
        r.text = "•  " + item
        r.font.size = Pt(size)
        r.font.color.rgb = INK
        r.font.name = "Segoe UI"


def keymsg(s, content, y=6.35):
    bar = s.shapes.add_shape(
        1, Inches(0.7), Inches(y), Inches(0.06), Inches(0.62))
    bar.fill.solid()
    bar.fill.fore_color.rgb = TEAL
    bar.line.fill.background()
    text(s, 0.9, y + 0.03, 11.6, 0.6, content, 14, MUTED)


def footer(s, n):
    text(s, 0.7, 7.08, 2, 0.3, "PRENTIQ", 10, TEAL_D, bold=True)
    text(s, 11.6, 7.08, 1.0, 0.3, "%d / 10" % n, 10, MUTED,
         align=PP_ALIGN.RIGHT)


def kicker(s, content):
    text(s, 0.7, 0.4, 8, 0.35, content.upper(), 12, TEAL_D, bold=True)


def h2(s, content):
    text(s, 0.7, 0.75, 11.9, 0.7, content, 26, INK, bold=True)


def shot(s, path, x, y, w=None):
    kw = {}
    if w:
        kw["width"] = Inches(w)
    return s.shapes.add_picture(path, Inches(x), Inches(y), **kw)


# 1 - Title
s = slide()
text(s, 0.7, 2.0, 4, 0.4, "PRENTIQ", 20, TEAL_D, bold=True)
text(s, 0.7, 2.5, 12, 1.6,
     "ERP/MIS cho doanh nghiệp in —\n"
     "từ báo giá đến lợi nhuận "
     "thực tế", 40, INK, bold=True)
text(s, 0.7, 4.5, 11, 0.8,
     "Nền tảng vận hành có thể cấu "
     "hình theo máy móc, quy trình và cách "
     "tính giá của từng doanh nghiệp.", 17, MUTED)
footer(s, 1)

# 2 - Lifecycle
s = slide()
kicker(s, "Một hệ thống, trọn vòng đời đơn in")
h2(s, "Từ yêu cầu khách hàng đến toàn bộ vòng đời đơn in")
chips = ["Yêu cầu (RFQ)", "Đặc tả sản phẩm",
         "Tính giá (Estimate)", "Báo giá", "Print Job",
         "Sản xuất", "Giao hàng · Hóa đơn",
         "Lãi/lỗ thực tế"]
hot = {2, 4, 7}
x, y = 0.7, 3.0
for i, c in enumerate(chips):
    w = 0.35 + 0.12 * len(c)
    if x + w > 12.9:
        x, y = 0.7, y + 0.85
    box = s.shapes.add_shape(1, Inches(x), Inches(y), Inches(w), Inches(0.55))
    box.fill.solid()
    box.fill.fore_color.rgb = TEAL if i in hot else PANEL
    box.line.color.rgb = TEAL if i in hot else RGBColor(0xD4, 0xDD, 0xE4)
    tf = box.text_frame
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = c
    r.font.size = Pt(14)
    r.font.bold = True
    r.font.name = "Segoe UI"
    r.font.color.rgb = WHITE if i in hot else INK
    x += w + 0.42
keymsg(s, "Một nguồn dữ liệu xuyên suốt từ "
          "sales tới xưởng và tài chính "
          "quản trị — không còn ghép Excel "
          "từ nhiều bộ phận.")
footer(s, 2)

# 3 - Overview
s = slide()
kicker(s, "Điều hành")
h2(s, "Toàn bộ hoạt động trên một màn hình")
shot(s, "docs/screenshots/overview.png", 0.7, 1.6, w=7.6)
bullets(s, 8.6, 1.8, 4.1, [
    "Báo giá đang mở & giá trị",
    "Job đang sản xuất, job trễ",
    "Margin kế hoạch vs thực tế",
    "Chi phí hao hụt",
    "Danh sách việc cần chú ý"])
keymsg(s, "Người quản lý biết ngay hôm nay "
          "nhà máy đang ở trạng thái "
          "nào — số liệu thật, cập "
          "nhật trực tiếp.")
footer(s, 3)

# 4 - WOW 1
s = slide()
kicker(s, "Điểm khác biệt 1")
h2(s, "Báo giá có thể giải thích được")
shot(s, "docs/screenshots/estimate-options.png", 0.7, 1.6, w=7.6)
bullets(s, 8.6, 1.8, 4.1, [
    "Mỗi số lượng là một phương "
    "án: route sản xuất, chi phí kế hoạch, "
    "đơn giá, margin",
    "Mở từng phương án: cost buildup chi "
    "tiết — giấy gồm hao hụt, kẽm, setup, "
    "chạy máy",
    "Mỗi dòng chi phí lưu đơn giá "
    "và nguồn đơn giá"])
keymsg(s, "Prentiq không chỉ lưu một con số "
          "báo giá — hệ thống giữ logic "
          "sản xuất và chi phí đứng sau "
          "từng phương án.")
footer(s, 4)

# 5 - WOW 2
s = slide()
kicker(s, "Điểm khác biệt 2")
h2(s, "Hệ thống biết vì sao một phương "
      "án sản xuất không khả thi")
shot(s, "docs/screenshots/excluded-routes.png", 0.7, 1.6, w=7.6)
bullets(s, 8.6, 1.8, 4.1, [
    "Máy in kỹ thuật số được "
    "đánh giá nhưng bị loại: khổ "
    "giấy 650×920 mm vượt giới hạn "
    "cấu hình của máy",
    "Lý do viết bằng ngôn ngữ nghiệp "
    "vụ, kèm giới hạn thật của máy"])
keymsg(s, "Máy móc và giới hạn kỹ "
          "thuật là dữ liệu cấu hình "
          "— không phải logic viết cứng "
          "trong phần mềm.")
footer(s, 5)

# 6 - Print Job
s = slide()
kicker(s, "Sản xuất")
h2(s, "Từ báo giá sang xưởng sản xuất "
      "— tự động")
shot(s, "docs/screenshots/print-job.png", 0.7, 1.6, w=7.6)
bullets(s, 8.6, 1.8, 4.1, [
    "JOB/26/0001 — Mekong Foods Spring Catalogue — Completed",
    "Vật tư (gồm hao hụt) & công đoạn "
    "có ràng buộc thứ tự",
    "Hạn giao, người phụ trách, duyệt artwork",
    "Hao hụt, gia công ngoài, giao hàng, hóa "
    "đơn — cùng một hồ sơ job"])
keymsg(s, "Xác nhận báo giá là hệ "
          "thống tự sinh toàn bộ job sản "
          "xuất — không nhập lại dữ "
          "liệu.")
footer(s, 6)

# 7 - WOW 3
s = slide()
kicker(s, "Điểm khác biệt 3")
h2(s, "Biết một job thực sự lời/lỗ "
      "ở đâu")
metrics = [("60,0 tr ₫", "Doanh thu"),
           ("46,16 tr ₫", "Chi phí kế hoạch"),
           ("39,64 tr ₫", "Chi phí thực tế"),
           ("33,9%", "Margin thực tế"),
           ("−14,1%", "Thấp hơn kế hoạch")]
for i, (v, label) in enumerate(metrics):
    x = 0.7 + i * 2.45
    card = s.shapes.add_shape(
        1, Inches(x), Inches(1.55), Inches(2.25), Inches(1.0))
    card.fill.solid()
    card.fill.fore_color.rgb = PANEL
    card.line.fill.background()
    tf = card.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = v
    r.font.size = Pt(20)
    r.font.bold = True
    r.font.name = "Segoe UI"
    r.font.color.rgb = TEAL_D if i >= 3 else INK
    p2 = tf.add_paragraph()
    p2.alignment = PP_ALIGN.CENTER
    r2 = p2.add_run()
    r2.text = label
    r2.font.size = Pt(11)
    r2.font.color.rgb = MUTED
    r2.font.name = "Segoe UI"
shot(s, "presentation/src/job-cost-result.png", 2.55, 2.85, w=8.2)
keymsg(s, "Sau sản xuất, Prentiq chỉ ra chênh "
          "lệch giữa kế hoạch và thực "
          "tế theo từng nhóm chi phí — "
          "vật tư, chạy máy, gia công, hao "
          "hụt.")
footer(s, 7)

# 8 - Configurability
s = slide()
kicker(s, "Khả năng thích ứng")
h2(s, "Không đóng khung theo một nhà in")
cards = [
    ("Nhóm sản phẩm & đặc tả",
     "Catalogue, tờ rơi, name card, bao bì… — "
     "trường thông tin theo từng nhóm."),
    ("Máy móc & giới hạn",
     "Khổ giấy, số màu, tốc độ "
     "— ràng buộc thật của từng máy."),
    ("Vật liệu & khổ giấy",
     "Danh mục giấy/vật tư với định "
     "lượng và khổ chuẩn của "
     "xưởng."),
    ("Công đoạn & năng lực",
     "In, cắt, cán, ép kim, đóng "
     "cuốn… — chạy trên máy nào "
     "hoặc vendor nào."),
    ("Rate card & hao hụt",
     "Đơn giá setup/chạy máy, tỷ lệ "
     "hao hụt, phí tối thiểu — theo chính "
     "sách doanh nghiệp."),
    ("Vendor & chính sách margin",
     "Gia công ngoài, đơn giá vendor, margin "
     "mục tiêu theo nhóm sản phẩm."),
]
for i, (t, d) in enumerate(cards):
    x = 0.7 + (i % 2) * 6.2
    y = 1.7 + (i // 2) * 1.45
    card = s.shapes.add_shape(
        1, Inches(x), Inches(y), Inches(5.9), Inches(1.25))
    card.fill.solid()
    card.fill.fore_color.rgb = PANEL
    card.line.fill.background()
    tf = card.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    r = p.add_run()
    r.text = t
    r.font.size = Pt(14)
    r.font.bold = True
    r.font.color.rgb = TEAL_D
    r.font.name = "Segoe UI"
    p2 = tf.add_paragraph()
    r2 = p2.add_run()
    r2.text = d
    r2.font.size = Pt(11.5)
    r2.font.color.rgb = MUTED
    r2.font.name = "Segoe UI"
keymsg(s, "Mỗi doanh nghiệp in vận hành khác "
          "nhau — Prentiq giữ engine chung và đưa "
          "khác biệt vào cấu hình & chính "
          "sách ở mức phù hợp.")
footer(s, 8)

# 9 - Deployment
s = slide()
kicker(s, "Triển khai")
h2(s, "Cách đưa vào doanh nghiệp thực "
      "tế")
steps = [
    ("1  Discovery",
     "Khảo sát quy trình hiện tại, file Excel "
     "tính giá, báo giá lịch sử kèm "
     "cách tính."),
    ("2  Calibration",
     "Nhập máy móc, đơn giá, danh "
     "mục giấy, tỷ lệ hao hụt, chính "
     "sách margin — đối chiếu với "
     "báo giá thật."),
    ("3  Adaptation",
     "Điều chỉnh workflow, tích hợp, yêu "
     "cầu kế toán/hóa đơn theo "
     "đặc thù doanh nghiệp."),
    ("4  Parallel Run → Cutover",
     "Chạy song song trên đơn hàng "
     "thật, xác nhận số liệu rồi "
     "mới chuyển hẳn."),
]
for i, (t, d) in enumerate(steps):
    x = 0.7 + i * 3.1
    card = s.shapes.add_shape(
        1, Inches(x), Inches(1.9), Inches(2.9), Inches(2.9))
    card.fill.solid()
    card.fill.fore_color.rgb = PANEL
    card.line.fill.background()
    tf = card.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    r = p.add_run()
    r.text = t
    r.font.size = Pt(15)
    r.font.bold = True
    r.font.color.rgb = TEAL_D
    r.font.name = "Segoe UI"
    p2 = tf.add_paragraph()
    r2 = p2.add_run()
    r2.text = d
    r2.font.size = Pt(11.5)
    r2.font.color.rgb = MUTED
    r2.font.name = "Segoe UI"
keymsg(s, "Không bắt đầu từ màn "
          "hình trắng — nền tảng đã "
          "vận hành trọn vòng đời; "
          "phần việc là hiệu chỉnh theo doanh "
          "nghiệp của bạn.")
footer(s, 9)

# 10 - Close
s = slide()
text(s, 0.7, 1.9, 11.9, 1.4,
     "Nền tảng đã có. Phần tiếp "
     "theo là mô hình vận hành của "
     "doanh nghiệp bạn.", 30, INK, bold=True)
text(s, 0.7, 3.6, 12, 0.5,
     "Demo Prentiq   →   Mapping quy trình   →   "
     "Calibration   →   Pilot", 18, TEAL_D, bold=True)
text(s, 0.7, 4.4, 11.5, 0.6,
     "Buổi demo trực tiếp 30 phút: đi "
     "trọn một đơn hàng từ báo "
     "giá đến lãi/lỗ thực tế "
     "trên hệ thống đang chạy.", 15, MUTED)
text(s, 0.7, 6.6, 12, 0.4,
     "Dữ liệu, đơn giá và doanh "
     "nghiệp trong bản minh họa là giả "
     "lập. Quy tắc giá, kế toán và quy "
     "trình sẽ được hiệu chỉnh "
     "theo dữ liệu thực tế của đơn "
     "vị triển khai.", 9, FAINT)
footer(s, 10)

prs.save("presentation/Prentiq_Gioi_Thieu_10_Phut_VI.pptx")
size = os.path.getsize("presentation/Prentiq_Gioi_Thieu_10_Phut_VI.pptx")
print("pptx saved: %d KB" % (size // 1024))
