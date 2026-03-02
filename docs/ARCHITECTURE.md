# DeepSeek CLI Agent 架构设计文档

本文档详细介绍了DeepSeek CLI Agent的架构设计，包括核心组件、设计模式和实现细节。

## 整体架构

```
┌─────────────────────────────────────────────────────────┐
│                    用户交互层                            │
│                  (CLI Interface)                        │
└────────────────────┬────────────────────────────────────┘
                     │
┌────────────────────▼────────────────────────────────────┐
│                  消息循环层                              │
│                (Message Loop)                           │
│  ┌──────────────────────────────────────────────────┐  │
│  │  1. 接收用户输入                                   │  │
│  │  2. 调用DeepSeek API                              │  │
│  │  3. 处理工具调用                                   │  │
│  │  4. 返回响应                                       │  │
│  └──────────────────────────────────────────────────┘  │
└────────────────────┬────────────────────────────────────┘
                     │
        ┌────────────┴────────────┐
        │                         │
┌───────▼────────┐      ┌────────▼─────────┐
│   工具系统      │      │   任务管理        │
│ (Tool System)  │      │ (TodoManager)    │
└───────┬────────┘      └──────────────────┘
        │
   ┌────┴────┬──────┬──────┬──────┬──────┐
   │         │      │      │      │      │
┌──▼──┐  ┌──▼──┐  ┌─▼─┐  ┌─▼─┐  ┌─▼─┐  ┌─▼─┐
│Bash │  │Read │  │Write│  │Edit│  │Glob│  │Grep│
└─────┘  └─────┘  └────┘  └────┘  └────┘  └────┘
```

## 核心组件

### 1. 消息循环（Message Loop）

**位置**: 各版本的 `chat()` 函数

**职责**:
- 管理对话流程
- 协调API调用和工具执行
- 维护对话历史

**实现细节**:

```python
def chat():
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]

    while True:
        # 1. 获取用户输入
        user_input = input("You: ")
        messages.append({"role": "user", "content": user_input})

        # 2. 调用API
        response = client.chat.completions.create(
            model="deepseek-chat",
            messages=messages,
            tools=tools,
            tool_choice="auto"
        )

        # 3. 处理响应
        message = response.choices[0].message

        # 4. 处理工具调用
        if message.tool_calls:
            for tool_call in message.tool_calls:
                result = execute_tool(tool_call)
                messages.append({
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "content": result
                })

        # 5. 输出响应
        if message.content:
            print(f"Assistant: {message.content}")
```

**设计要点**:
- 使用 `while True` 实现持续对话
- 消息列表维护完整对话历史
- 工具调用结果需要反馈给模型

### 2. 工具系统（Tool System）

**位置**: `tools` 列表定义和 `execute_tool()` 函数

**职责**:
- 定义可用工具
- 验证工具参数
- 执行工具操作
- 保障执行安全

**工具定义结构**:

```python
{
    "type": "function",
    "function": {
        "name": "tool_name",
        "description": "工具描述",
        "parameters": {
            "type": "object",
            "properties": {
                "param1": {
                    "type": "string",
                    "description": "参数描述"
                }
            },
            "required": ["param1"]
        }
    }
}
```

**工具执行流程**:

```
工具调用请求
     │
     ▼
┌─────────────┐
│ 参数解析     │
└──────┬──────┘
       │
       ▼
┌─────────────┐
│ 安全检查     │
└──────┬──────┘
       │
       ▼
┌─────────────┐
│ 执行操作     │
└──────┬──────┘
       │
       ▼
┌─────────────┐
│ 返回结果     │
└─────────────┘
```

### 3. 任务管理（TodoManager）

**位置**: `deepseek_v2.py` 和 `deepseek_v3.py`

**职责**:
- 管理任务列表
- 跟踪任务状态
- 提供进度可视化

**状态机设计**:

```
    ┌─────────┐
    │ pending │
    └────┬────┘
         │ start_task()
         ▼
   ┌─────────────┐
   │ in_progress │
   └──────┬──────┘
          │ complete_task()
          ▼
    ┌───────────┐
    │ completed │
    └───────────┘
```

**实现细节**:

```python
class TodoManager:
    def __init__(self):
        self.todos = []

    def add_todo(self, content):
        self.todos.append({
            "content": content,
            "status": "pending"
        })

    def start_task(self, index):
        self.todos[index]["status"] = "in_progress"

    def complete_task(self, index):
        self.todos[index]["status"] = "completed"
```

### 4. 子代理系统（SubAgent）

**位置**: `deepseek_v3.py`

**职责**:
- 创建隔离的执行环境
- 管理代理生命周期
- 控制代理权限

**代理类型**:

```python
class AgentType(Enum):
    EXPLORE = "explore"    # 快速探索代理
    CODE = "code"          # 代码编写代理
    DEBUG = "debug"        # 调试代理
```

**代理架构**:

```
┌─────────────────────────────────┐
│         主代理 (Main Agent)      │
│  ┌───────────────────────────┐  │
│  │  完整上下文                │  │
│  │  所有工具权限              │  │
│  └───────────────────────────┘  │
└─────────────┬───────────────────┘
              │ 创建子代理
              │
     ┌────────┴────────┐
     │                 │
┌────▼─────┐      ┌────▼─────┐
│ 子代理1   │      │ 子代理2   │
│ 隔离上下文│      │ 隔离上下文│
│ 有限权限  │      │ 有限权限  │
└──────────┘      └──────────┘
```

## 安全机制

### 1. 路径安全检查

**目的**: 防止目录遍历攻击

**实现**:

```python
def is_safe_path(base_path, target_path):
    """检查目标路径是否在基础路径内"""
    base = os.path.realpath(base_path)
    target = os.path.realpath(target_path)
    return target.startswith(base)
```

**示例**:
- ✅ 安全: `/home/user/project/file.txt`
- ❌ 不安全: `/home/user/../etc/passwd`

### 2. 命令过滤

**目的**: 防止执行危险命令

**实现**:

```python
DANGEROUS_COMMANDS = [
    "rm -rf",
    "sudo",
    "chmod 777",
    "> /dev/sda",
    # ...
]

def is_safe_command(command):
    """检查命令是否安全"""
    for dangerous in DANGEROUS_COMMANDS:
        if dangerous in command:
            return False
    return True
```

### 3. 超时控制

**目的**: 防止长时间运行的命令

**实现**:

```python
def execute_bash(command, timeout=120):
    """执行bash命令，带超时控制"""
    try:
        result = subprocess.run(
            command,
            shell=True,
            timeout=timeout,
            capture_output=True,
            text=True
        )
        return result.stdout
    except subprocess.TimeoutExpired:
        return f"Error: Command timed out after {timeout} seconds"
```

### 4. 敏感信息保护

**目的**: 防止敏感信息泄露

**实现**:
- API密钥存储在环境变量
- 日志中过滤敏感信息
- 不记录完整的对话历史到文件

## 设计模式

### 1. 策略模式（Strategy Pattern）

**应用**: 工具执行

不同工具有不同的执行策略，但都遵循相同的接口。

```python
def execute_tool(tool_call):
    tool_name = tool_call.function.name
    arguments = json.loads(tool_call.function.arguments)

    if tool_name == "bash":
        return execute_bash(**arguments)
    elif tool_name == "read":
        return execute_read(**arguments)
    # ... 其他工具
```

### 2. 状态模式（State Pattern）

**应用**: 任务管理

任务对象在不同状态下有不同的行为。

```python
class Task:
    def __init__(self, content):
        self.content = content
        self.state = PendingState()

    def start(self):
        self.state = self.state.start()

    def complete(self):
        self.state = self.state.complete()
```

### 3. 代理模式（Proxy Pattern）

**应用**: 子代理系统

子代理作为主代理的代理，控制对资源的访问。

```python
class SubAgent:
    def __init__(self, main_agent, permissions):
        self.main_agent = main_agent
        self.permissions = permissions

    def execute_tool(self, tool_name, arguments):
        if self.has_permission(tool_name):
            return self.main_agent.execute_tool(tool_name, arguments)
        else:
            return "Error: Permission denied"
```

## 性能优化

### 1. 对话历史管理

**问题**: 对话历史无限增长会导致API调用变慢和成本增加

**解决方案**:
- 实现滑动窗口，只保留最近N轮对话
- 使用摘要技术压缩历史对话
- 分离重要信息和临时信息

### 2. 工具执行优化

**问题**: 某些工具执行耗时较长

**解决方案**:
- 实现异步执行
- 添加结果缓存
- 批量处理请求

### 3. 日志优化

**问题**: 实时日志写入影响性能

**解决方案**:
- 使用缓冲区
- 异步写入日志
- 按需开启详细日志

## 扩展性设计

### 1. 插件化工具系统

**目标**: 支持动态添加工具

**设计**:

```python
class ToolRegistry:
    def __init__(self):
        self.tools = {}

    def register(self, name, function, schema):
        self.tools[name] = {
            "function": function,
            "schema": schema
        }

    def execute(self, name, arguments):
        return self.tools[name]["function"](**arguments)
```

### 2. 可配置的安全策略

**目标**: 支持自定义安全规则

**设计**:

```python
class SecurityPolicy:
    def __init__(self, config_file):
        self.allowed_commands = self.load_allowed_commands(config_file)
        self.forbidden_paths = self.load_forbidden_paths(config_file)

    def is_allowed(self, action, target):
        # 检查是否允许执行
        pass
```

### 3. 多模型支持

**目标**: 支持不同的AI模型

**设计**:

```python
class ModelAdapter:
    def __init__(self, model_name):
        if model_name == "deepseek":
            self.client = DeepSeekClient()
        elif model_name == "openai":
            self.client = OpenAIClient()

    def chat(self, messages, tools):
        return self.client.chat(messages, tools)
```

## 测试策略

### 1. 单元测试

测试各个组件的独立功能：

```python
def test_is_safe_path():
    assert is_safe_path("/home/user", "/home/user/file.txt") == True
    assert is_safe_path("/home/user", "/etc/passwd") == False

def test_is_safe_command():
    assert is_safe_command("ls -la") == True
    assert is_safe_command("rm -rf /") == False
```

### 2. 集成测试

测试组件之间的协作：

```python
def test_tool_execution():
    result = execute_tool({
        "function": {
            "name": "bash",
            "arguments": '{"command": "echo hello"}'
        }
    })
    assert "hello" in result
```

### 3. 端到端测试

测试完整的对话流程：

```python
def test_chat_flow():
    # 模拟用户输入
    # 验证响应
    # 检查工具调用
    pass
```

## 部署架构

### 单机部署

```
┌─────────────────────────┐
│   用户终端               │
└───────────┬─────────────┘
            │
            ▼
┌─────────────────────────┐
│   Python脚本            │
│   (deepseek_vX.py)      │
└───────────┬─────────────┘
            │
            ▼
┌─────────────────────────┐
│   DeepSeek API          │
│   (云端服务)             │
└─────────────────────────┘
```

### 分布式部署（未来扩展）

```
┌──────────────┐
│   Web前端    │
└──────┬───────┘
       │
       ▼
┌──────────────┐     ┌──────────────┐
│   API网关    │────▶│  认证服务    │
└──────┬───────┘     └──────────────┘
       │
       ▼
┌──────────────┐     ┌──────────────┐
│   Agent服务  │────▶│  工具服务    │
└──────┬───────┘     └──────────────┘
       │
       ▼
┌──────────────┐
│  消息队列    │
└──────┬───────┘
       │
       ▼
┌──────────────┐
│ DeepSeek API │
└──────────────┘
```

## 总结

DeepSeek CLI Agent采用了清晰的分层架构和模块化设计，具有良好的扩展性和可维护性。通过渐进式的版本演进，展示了Agent开发的核心技术和最佳实践。

关键设计原则：
1. **简单性**: 从简单开始，逐步增加复杂度
2. **安全性**: 多层安全机制保障系统安全
3. **可扩展性**: 插件化设计支持功能扩展
4. **可维护性**: 清晰的代码结构和完善的文档
