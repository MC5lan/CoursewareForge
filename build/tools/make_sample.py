import sys
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN

prs = Presentation()
prs.slide_width = Inches(13.333)
prs.slide_height = Inches(7.5)
blank = prs.slide_layouts[6]

def add_slide(title, lines, bg=None):
    s = prs.slides.add_slide(blank)
    if bg:
        f = s.background.fill
        f.solid()
        f.fore_color.rgb = bg
    tb = s.shapes.add_textbox(Inches(0.8), Inches(0.6), Inches(11.7), Inches(1.2))
    p = tb.text_frame.paragraphs[0]
    p.text = title
    p.font.size = Pt(40)
    p.font.bold = True
    p.font.color.rgb = RGBColor(0x1F, 0x3A, 0x5F)
    body = s.shapes.add_textbox(Inches(0.9), Inches(2.0), Inches(11.5), Inches(4.6))
    tf = body.text_frame
    tf.word_wrap = True
    for i, ln in enumerate(lines):
        para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        para.text = ln
        para.font.size = Pt(24)
        para.font.color.rgb = RGBColor(0x33, 0x33, 0x33)
        para.space_after = Pt(14)
    return s

add_slide("第 1 课  光合作用的原理", [
    "一、光合作用的发现历程",
    "二、光反应与暗反应",
    "三、影响光合作用的因素",
    "四、课堂练习",
], RGBColor(0xE8, 0xF4, 0xFD))

add_slide("一、光合作用的发现历程", [
    "1771 年  普里斯特利：蜡烛与小白鼠实验",
    "1779 年  英格豪斯：需要光照才能更新空气",
    "1845 年  梅耶：光能转化为化学能",
    "1864 年  萨克斯：叶片遮光实验证明产生淀粉",
    "1939 年  鲁宾和卡门：同位素标记证明氧气来自水",
])

s3 = add_slide("二、光反应与暗反应", [
    "光反应：类囊体薄膜，水的光解，产生 ATP 和 [H]",
    "暗反应：叶绿体基质，CO₂ 固定与还原",
    "两者通过 ATP 与 [H] 相联系",
])
# 插入一张纯色矩形与圆形，测试图形渲染
from pptx.enum.shapes import MSO_SHAPE
sh = s3.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(1.0), Inches(6.2), Inches(3.0), Inches(0.9))
sh.fill.solid()
sh.fill.fore_color.rgb = RGBColor(0x2E, 0x86, 0xAB)
sh.text_frame.paragraphs[0].text = "光合作用总反应式"
sh.text_frame.paragraphs[0].font.size = Pt(18)
sh.text_frame.paragraphs[0].alignment = PP_ALIGN.CENTER

s4 = add_slide("三、影响光合作用的因素", [
    "光照强度：随光强增加先升后趋于饱和",
    "CO₂ 浓度：与光强共同限制光合速率",
    "温度：影响酶活性，最适温度约 25 ℃",
    "矿质元素：Mg 是叶绿素的重要组成成分",
])
tbl = s4.shapes.add_table(3, 3, Inches(1.0), Inches(5.6), Inches(8.0), Inches(1.4)).table
data = [["因素", "影响", "典型值"], ["光照强度", "正相关", "> 800 lx"],
        ["温度", "最适 25℃", "10~35℃"]]
for r, row in enumerate(data):
    for c, val in enumerate(row):
        cell = tbl.cell(r, c)
        cell.text = val
        cell.text_frame.paragraphs[0].font.size = Pt(14)

add_slide("四、课堂练习", [
    "1. 光合作用释放的氧气来自（  ）",
    "   A. 二氧化碳   B. 水   C. 有机物   D. 空气",
    "2. 暗反应的场所是（  ）",
    "   A. 类囊体薄膜   B. 叶绿体基质   C. 细胞质基质",
    "3. 简述光反应与暗反应的联系。",
])

out = sys.argv[1] if len(sys.argv) > 1 else "sample.pptx"
prs.save(out)
print("saved", out, len(prs.slides.__iter__.__self__._sldIdLst), "slides")
