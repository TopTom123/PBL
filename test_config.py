"""
项目配置测试脚本
"""
import os
import sys
from pathlib import Path

# 添加src到路径
sys.path.insert(0, str(Path(__file__).parent / "src"))

print("=" * 60)
print("项目配置测试")
print("=" * 60)

# 1. 检查.env文件
env_file = Path(__file__).parent / ".env"
if env_file.exists():
    print("\n✓ .env文件存在")
    content = env_file.read_text(encoding="utf-8")
    if "LLM_API_KEY" in content or "DASHSCOPE_API_KEY" in content:
        print("✓ API Key已配置")
    else:
        print("✗ API Key未配置")
else:
    print("\n✗ .env文件不存在")

# 2. 检查依赖
print("\n检查依赖:")
dependencies = ["dash", "pyvis", "openai", "dotenv"]
for dep in dependencies:
    try:
        __import__(dep.replace("dotenv", "dotenv"))
        print(f"  ✓ {dep}")
    except ImportError:
        print(f"  ✗ {dep} (未安装)")

# 3. 检查项目结构
print("\n检查项目结构:")
required_files = [
    "src/app.py",
    "src/data/db.py",
    "src/services/qwen_generator.py",
    "src/visualization/graph.py",
]
for file in required_files:
    file_path = Path(__file__).parent / file
    if file_path.exists():
        print(f"  ✓ {file}")
    else:
        print(f"  ✗ {file}")

# 4. 检查端口配置
print("\n端口配置:")
app_file = Path(__file__).parent / "src/app.py"
if app_file.exists():
    content = app_file.read_text(encoding="utf-8")
    if "8051" in content:
        print("  ✓ 端口已修改为8051")
    else:
        print("  ✗ 端口未修改")

print("\n" + "=" * 60)
print("测试完成!")
print("=" * 60)
print("\n运行说明:")
print("1. 确保已安装依赖: python -m pip install -r requirements.txt")
print("2. 运行应用: python src/app.py")
print("3. 访问: http://127.0.0.1:8051")
