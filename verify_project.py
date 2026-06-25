"""
项目验证脚本
检查项目结构是否完整
"""
import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent

required_files = [
    "src/app.py",
    "src/data/db.py",
    "src/services/qwen_generator.py",
    "src/visualization/graph.py",
    "requirements.txt",
    ".env",
    "README.md",
    "docs/01_产品功能说明书.md",
    "docs/02_运行测试文档.md",
    "docs/03_第二学时代码实现演示.md",
]

required_dirs = [
    "src",
    "src/data",
    "src/services",
    "src/visualization",
    "docs",
    "data",
    "outputs",
    "logs",
]

print("=" * 60)
print("项目结构验证")
print("=" * 60)

# 检查目录
print("\n检查目录:")
for dir_path in required_dirs:
    full_path = PROJECT_ROOT / dir_path
    if full_path.exists() and full_path.is_dir():
        print(f"  ✓ {dir_path}")
    else:
        print(f"  ✗ {dir_path} (缺失)")

# 检查文件
print("\n检查文件:")
for file_path in required_files:
    full_path = PROJECT_ROOT / file_path
    if full_path.exists() and full_path.is_file():
        size = full_path.stat().st_size
        print(f"  ✓ {file_path} ({size} bytes)")
    else:
        print(f"  ✗ {file_path} (缺失)")

print("\n" + "=" * 60)
print("验证完成!")
print("=" * 60)
