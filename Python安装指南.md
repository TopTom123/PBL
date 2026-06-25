# Python安装和配置指南

## 问题诊断
你的系统没有安装真正的Python，WindowsApps里的python.exe只是Microsoft Store的占位符。

## 解决方案

### 方案1：通过Microsoft Store安装（推荐新手）
1. 在PowerShell中输入：`python`
2. 会弹出Microsoft Store
3. 搜索"Python 3.12"或"Python 3.11"
4. 点击"获取"安装
5. 安装完成后重启PowerShell

### 方案2：从官网下载安装（推荐）
1. 打开浏览器访问：https://www.python.org/downloads/
2. 下载Windows版本（推荐Python 3.11或3.12）
3. **重要**：安装时勾选"Add Python to PATH"
4. 点击"Install Now"
5. 安装完成后重启PowerShell

### 方案3：使用Miniconda（推荐开发者）
1. 下载Miniconda：https://docs.conda.io/en/latest/miniconda.html
2. 安装时选择"Add to PATH"
3. 安装完成后打开"Anaconda Prompt"

## 验证安装
安装完成后，打开新的PowerShell窗口，输入：
```powershell
python --version
```
应该显示类似：`Python 3.11.x`

## 安装项目依赖
Python安装完成后，运行：
```powershell
cd "C:\Users\Asus\Downloads\文档\pbl - 副本\王硕Ai协同开发"
python -m pip install -r requirements.txt
python src/app.py
```

## 访问应用
浏览器打开：http://127.0.0.1:8051

## 快速检查清单
- [ ] Python已安装（python --version有输出）
- [ ] 依赖已安装（pip install无错误）
- [ ] 应用已启动（显示Running on http://127.0.0.1:8051）
- [ ] 浏览器可访问

## 常见问题
Q: 安装后python命令还是不可用？
A: 重启PowerShell或电脑，确保PATH环境变量生效

Q: pip install很慢？
A: 使用国内镜像：
   python -m pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple

Q: 端口8051被占用？
A: 修改.env文件中的PORT值，或使用其他端口
