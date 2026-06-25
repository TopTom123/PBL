from docx import Document
from docx.shared import Inches, Pt, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from datetime import datetime

doc = Document()

# Title
title = doc.add_heading('AI协同开发知识图谱教学Demo', 0)
title.alignment = WD_ALIGN_PARAGRAPH.CENTER

# Subtitle
subtitle = doc.add_paragraph()
subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
run = subtitle.add_run('—— PBL项目成果文档')
run.font.size = Pt(14)

# Info table
doc.add_paragraph()
info_table = doc.add_table(rows=4, cols=2)
info_table.style = 'Light Grid Accent 1'
info_table.alignment = WD_TABLE_ALIGNMENT.CENTER

info_data = [
    ('项目名称', 'AI协同开发知识图谱Demo'),
    ('作者', '王硕'),
    ('完成日期', datetime.now().strftime('%Y年%m月%d日')),
    ('课程', 'AI协同开发实践')
]
for i, (key, value) in enumerate(info_data):
    info_table.rows[i].cells[0].text = key
    info_table.rows[i].cells[1].text = value

doc.add_page_break()

# 1. 项目概述
doc.add_heading('1. 项目概述', level=1)
doc.add_paragraph('本项目是基于AI协同开发范式的知识图谱教学工具，旨在展示AI如何辅助开发者完成软件开发。通过本项目，学生可以直观地了解AI协同开发的工作流程，掌握现代Web开发技术。')

doc.add_heading('1.1 项目背景', level=2)
doc.add_paragraph('随着大语言模型（LLM）的发展，AI辅助编程已成为软件开发的重要趋势。本项目将AI协同开发理念与知识图谱可视化相结合，为计算机教学提供实践案例。')

doc.add_heading('1.2 项目目标', level=2)
goals = [
    '掌握Dash框架进行Web开发',
    '理解知识图谱的基本概念和可视化方法',
    '学习AI API的集成和使用',
    '实践AI协同开发的完整工作流程'
]
for goal in goals:
    doc.add_paragraph(goal, style='List Bullet')

doc.add_page_break()

# 2. 功能说明
doc.add_heading('2. 功能说明', level=1)

doc.add_heading('2.1 知识图谱可视化', level=2)
doc.add_paragraph('交互式展示节点和关系，支持拖拽、缩放等操作。')

doc.add_heading('2.2 节点管理', level=2)
doc.add_paragraph('支持添加/删除节点，节点类型包括课程、知识点、案例、活动。')

features = [
    '添加普通节点',
    '删除节点（级联删除关系）',
    '查看节点列表和邻居数'
]
for f in features:
    doc.add_paragraph(f, style='List Bullet')

doc.add_heading('2.3 关系管理', level=2)
doc.add_paragraph('建立节点间的关联关系，支持自定义关系标签。')

doc.add_heading('2.4 AI自动生成', level=2)
doc.add_paragraph('添加课程节点时，自动调用通义千问API生成相关知识点，并自动建立包含关系。')

doc.add_heading('2.5 搜索与高亮', level=2)
doc.add_paragraph('支持关键词搜索，匹配节点在图谱中高亮显示。')

doc.add_heading('2.6 样式切换', level=2)
doc.add_paragraph('支持浅色/深色主题切换，圆形/方形节点切换。')

doc.add_page_break()

# 3. 技术架构
doc.add_heading('3. 技术架构', level=1)

doc.add_heading('3.1 技术栈', level=2)
tech_table = doc.add_table(rows=5, cols=2)
tech_table.style = 'Light Grid Accent 1'

tech_data = [
    ('Web框架', 'Dash'),
    ('图谱可视化', 'Pyvis'),
    ('数据存储', 'SQLite'),
    ('AI服务', 'LangChain + 通义千问'),
    ('环境配置', 'python-dotenv')
]
for i, (k, v) in enumerate(tech_data):
    tech_table.rows[i].cells[0].text = k
    tech_table.rows[i].cells[1].text = v

doc.add_heading('3.2 项目结构', level=2)
structure = '''
王硕Ai协同开发/
├── src/
│   ├── app.py              # Dash应用主文件
│   ├── data/
│   │   └── db.py           # 数据库操作层
│   ├── services/
│   │   └── qwen_generator.py  # AI生成服务
│   └── visualization/
│       └── graph.py        # 图谱可视化
├── docs/                   # 文档目录
├── data/                   # 数据存储
├── outputs/                # 图谱输出
├── logs/                   # 日志
├── .env                    # 环境配置
└── requirements.txt         # Python依赖
'''
doc.add_paragraph(structure)

doc.add_page_break()

# 4. 运行指南
doc.add_heading('4. 运行指南', level=1)

doc.add_heading('4.1 环境要求', level=2)
doc.add_paragraph('Python 3.8+，现代浏览器（Chrome/Edge）')

doc.add_heading('4.2 安装步骤', level=2)
doc.add_paragraph('1. 安装依赖：pip install -r requirements.txt')
doc.add_paragraph('2. 配置API Key：在.env文件中填入通义千问API Key')
doc.add_paragraph('3. 运行应用：python src/app.py')

doc.add_heading('4.3 访问地址', level=2)
doc.add_paragraph('http://127.0.0.1:8051')

doc.add_page_break()

# 5. 演示流程
doc.add_heading('5. 演示流程', level=1)

doc.add_paragraph('建议演示顺序：')

demo_steps = [
    ('首页', '查看项目简介和技术栈'),
    ('节点管理', '添加普通节点和课程节点（AI生成）'),
    ('关系管理', '建立节点间的关联关系'),
    ('图谱查看', '查看可视化图谱、搜索高亮、样式切换')
]
for i, (step, desc) in enumerate(demo_steps):
    doc.add_paragraph(f'{i+1}. {step}：{desc}', style='List Number')

doc.add_page_break()

# 6. 数据库设计
doc.add_heading('6. 数据库设计', level=1)

doc.add_heading('6.1 节点表（nodes）', level=2)
nodes_table = doc.add_table(rows=5, cols=3)
nodes_table.style = 'Light Grid Accent 1'
nodes_table.rows[0].cells[0].text = '字段'
nodes_table.rows[0].cells[1].text = '类型'
nodes_table.rows[0].cells[2].text = '说明'
nodes_data = [
    ('id', 'INTEGER', '主键，自增'),
    ('name', 'TEXT', '节点名称（唯一）'),
    ('node_type', 'TEXT', '节点类型'),
    ('created_at', 'TEXT', '创建时间')
]
for i, (f, t, d) in enumerate(nodes_data):
    nodes_table.rows[i+1].cells[0].text = f
    nodes_table.rows[i+1].cells[1].text = t
    nodes_table.rows[i+1].cells[2].text = d

doc.add_heading('6.2 边表（edges）', level=2)
edges_table = doc.add_table(rows=5, cols=3)
edges_table.style = 'Light Grid Accent 1'
edges_table.rows[0].cells[0].text = '字段'
edges_table.rows[0].cells[1].text = '类型'
edges_table.rows[0].cells[2].text = '说明'
edges_data = [
    ('id', 'INTEGER', '主键，自增'),
    ('source_node_id', 'INTEGER', '源节点ID'),
    ('target_node_id', 'INTEGER', '目标节点ID'),
    ('relation_label', 'TEXT', '关系标签')
]
for i, (f, t, d) in enumerate(edges_data):
    edges_table.rows[i+1].cells[0].text = f
    edges_table.rows[i+1].cells[1].text = t
    edges_table.rows[i+1].cells[2].text = d

doc.add_page_break()

# 7. 总结
doc.add_heading('7. 总结', level=1)
doc.add_paragraph('本项目展示了AI协同开发范式在知识图谱可视化领域的应用，通过集成通义千问API实现了智能化知识点生成功能。项目采用模块化设计，代码结构清晰，便于学习和扩展。')

doc.add_paragraph('')
doc.add_paragraph('通过本项目的学习，可以掌握：')
learned = [
    'Dash框架Web应用开发',
    'SQLite数据库操作',
    'AI API集成与调用',
    'Pyvis图谱可视化',
    'AI协同开发工作流程'
]
for l in learned:
    doc.add_paragraph(l, style='List Bullet')

# Save
output_path = r'C:\Users\Asus\Downloads\文档\pbl - 副本\王硕Ai协同开发\项目文档.docx'
doc.save(output_path)
print(f'Document saved to: {output_path}')
