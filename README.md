# DeepSeek CLI Agent 学习仓库

> 一个渐进式开发的AI命令行智能代理工具集，用于学习和理解Agent开发的核心概念

## 项目简介

本项目展示了如何从零开始构建一个功能完整的AI Agent，通过4个渐进式版本（v0-v3），逐步引入对话历史、任务管理、工具系统和子代理机制等核心特性。适合想要学习Agent开发的开发者参考学习。

## 版本概览

| 版本 | 文件 | 代码行数 | 核心特性 | 学习重点 |
|------|------|---------|---------|---------|
| v0 | `deepseek_v0.py` | 84行 | 基础bash工具执行 | Agent基础架构 |
| v1 | `deepseek_v1.py` | 150行 | JSON格式对话历史 | 上下文管理 |
| v2 | `deepseek_v2.py` | 601行 | 任务管理+多工具 | 工具系统设计 |
| v3 | `deepseek_v3.py` | 869行 | 子代理机制 | 高级架构模式 |

## 核心功能

### 工具系统
- **Bash**: 命令行工具执行
- **Read**: 文件读取
- **Write**: 文件写入
- **Edit**: 文件编辑
- **Glob**: 文件模式匹配
- **Grep**: 内容搜索

### 安全机制
- 路径安全检查（防止目录遍历攻击）
- 危险命令过滤（rm -rf、sudo等）
- 命令执行超时控制
- 敏感信息保护

### 任务管理
- Todo列表管理
- 任务状态跟踪（pending/in_progress/completed）
- 实时进度展示

### 子代理系统（v3）
- 隔离的上下文环境
- 权限分级控制
- 专门的代理类型（Explore、Code等）

## 快速开始

### 1. 环境准备

```bash
# 克隆仓库
git clone https://github.com/Pla-Yer/DeepSeel_Cli_Agent.git
cd DeepSeel_Cli_Agent

# 安装依赖
pip install -r requirements.txt
```

### 2. 配置API密钥

```bash
# 复制配置模板
cp .env.example .env

# 编辑.env文件，填入你的DeepSeek API密钥
# DEEPSEEK_API_KEY=your_api_key_here
```

### 3. 运行示例

```bash
# 运行基础版本
python deepseek_v0.py

# 运行带历史记录版本
python deepseek_v1.py

# 运行带任务管理版本
python deepseek_v2.py

# 运行完整版本（含子代理）
python deepseek_v3.py
```

## 学习路径

### 初学者路径
1. 阅读 [版本演进文档](docs/VERSION_EVOLUTION.md)
2. 从 `deepseek_v0.py` 开始，理解基础架构
3. 学习 `deepseek_v1.py` 的对话历史管理
4. 研究 `deepseek_v2.py` 的工具系统设计
5. 探索 `deepseek_v3.py` 的子代理机制

### 进阶路径
1. 阅读 [架构设计文档](docs/ARCHITECTURE.md)
2. 参考 [学习指南](docs/LEARNING_GUIDE.md) 进行实践
3. 尝试扩展新的工具
4. 实现自己的Agent类型

## 项目结构

```
DeepSeel_Cli_Agent/
├── deepseek_v0.py          # 基础版本
├── deepseek_v1.py          # 对话历史版本
├── deepseek_v2.py          # 任务管理版本
├── deepseek_v3.py          # 子代理版本
├── requirements.txt        # 依赖列表
├── .env.example           # 配置模板
├── .gitignore             # Git忽略文件
├── README.md              # 项目说明
└── docs/
    ├── LEARNING_GUIDE.md  # 学习指南
    ├── ARCHITECTURE.md    # 架构设计
    └── VERSION_EVOLUTION.md # 版本演进
```

## 技术栈

- **语言**: Python 3.7+
- **API**: DeepSeek API (兼容OpenAI格式)
- **核心依赖**:
  - `openai`: API客户端
  - `python-dotenv`: 环境变量管理
  - `json_repair`: JSON修复工具

## 核心概念

### Agent基础架构
- 消息循环（Message Loop）
- 工具调用（Tool Calling）
- 上下文管理（Context Management）

### 工具系统
- 工具定义（Tool Definition）
- 参数验证（Parameter Validation）
- 执行安全（Execution Safety）

### 任务管理
- 状态机（State Machine）
- 进度跟踪（Progress Tracking）
- 事件驱动（Event-Driven）

### 子代理模式
- 上下文隔离（Context Isolation）
- 权限控制（Permission Control）
- 类型系统（Type System）

## 安全最佳实践

本项目实现了多层安全机制：

1. **路径安全**: 所有文件操作都经过路径验证
2. **命令过滤**: 危险命令被自动拦截
3. **超时控制**: 防止长时间运行的命令
4. **敏感信息保护**: API密钥等敏感信息不被记录

## 贡献指南

欢迎提交Issue和Pull Request！

### 开发建议
- 遵循渐进式开发原则
- 保持代码简洁易懂
- 添加必要的注释
- 更新相关文档

## 许可证

MIT License

## 联系方式

如有问题或建议，欢迎通过Issue联系。

## 致谢

感谢DeepSeek提供的优秀API服务，使得本项目得以实现。
