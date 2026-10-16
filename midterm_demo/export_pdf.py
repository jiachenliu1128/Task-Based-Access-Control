"""Package the validated slide previews into a classroom-ready PDF."""

from pathlib import Path

from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas


root = Path(__file__).resolve().parent
preview = root / ".build"
output = root / "output" / "CS562_midterm_lightning_talk_v10.pdf"
output.parent.mkdir(exist_ok=True)

# 把已生成的七张幻灯片图片按顺序放进同一个 16:9 PDF，供课堂展示。
# 这里只处理展示文件，不运行 Agent 实验，也不改动实验数据。
page_width, page_height = 960, 540
pdf = canvas.Canvas(str(output), pagesize=(page_width, page_height))
for number in range(1, 8):
    image = preview / f"slide-{number:02d}.png"
    if not image.exists():
        raise FileNotFoundError(image)
    pdf.drawImage(ImageReader(str(image)), 0, 0, width=page_width,
                  height=page_height, preserveAspectRatio=True, mask="auto")
    pdf.showPage()
pdf.save()
print(output)
