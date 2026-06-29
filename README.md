# X Tweet Auditor 🔍

一个用 Python 脚本自动审计和清洗 X (Twitter) 推文历史的工具集。

支持按关键词扫描政治敏感、人身攻击、成人内容、垃圾营销等风险推文，生成可点击的删除链接列表，帮助你快速清理账号历史包袱。

## 功能

- **多轮递进式扫描**：从核心高危词到边缘模糊词，层层递进
- **智能误报过滤**：通过上下文正则排除正常用语（如"重口味"在美食语境）
- **NSFW 专项排查**：针对成人/软色情内容的独立扫描模块
- **Shadowban 友好**：清理后配合检测工具验证账号健康度
- **数据分析**：内置账号数据分析脚本，输出互动偏好、主题分布、活跃时间线等

## 快速开始

### 1. 导出你的推文数据

从 X 后台导出你的全量推文存档（JSON 格式），放到项目目录下。

### 2. 安装依赖

```bash
pip install python-dotenv
```

### 3. 配置环境变量

复制 `.env.example` 为 `.env`，填入你的 API Keys：

```bash
cp .env.example .env
```

### 4. 运行扫描

```bash
# 第一轮：核心高危词扫描
python risk_audit.py

# 第二轮：扩展词典深度扫描
python risk_audit_v3.py

# 第三轮：NSFW 专项扫描
python risk_audit_nsfw.py

# 账号数据分析
python analyze_account.py
```

每次扫描会生成一个 Markdown 文件，包含匹配到的推文预览和可点击的删除链接。

## 项目结构

```
├── risk_audit.py          # 第一轮核心扫描
├── risk_audit_v3.py       # 第二轮深度扫描（扩展词典 + 误报过滤）
├── risk_audit_nsfw.py     # NSFW 专项扫描
├── analyze_account.py     # 账号数据分析（类型/主题/时间线）
├── x_delete.py            # X API 批量删除（需要有效的 API Keys）
├── .env.example           # 环境变量模板
└── README.md
```

## 实战效果

作者用此工具审计了 **14,132 条**推文历史：
- 第一轮扫出 **80 条**高危内容
- 第二轮扫出 **193 条**边缘内容
- 第三轮扫出 **73 条** NSFW 内容
- 清理后 Shadowban 检测**四项全绿** ✅

## License

MIT
