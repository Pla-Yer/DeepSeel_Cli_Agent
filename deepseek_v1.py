#增加了记录对话历史功能
import subprocess
import sys
import os
import json
from datetime import datetime
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv(override=True)

# 1. 初始化 DeepSeek 客户端 (兼容 OpenAI 格式)
client = OpenAI(
    api_key=os.getenv("DEEPSEEK_API_KEY"),
    base_url="https://api.deepseek.com"
)
MODEL = "deepseek-chat"

# 2. 定义 OpenAI 格式的 Tool
TOOLS = [{
    "type": "function",
    "function": {
        "name": "bash",
        "description": "Execute shell command. Use 'python deepseek_v1.py \"task\"' for subagents.",
        "parameters": {
            "type": "object",
            "properties": {"command": {"type": "string"}},
            "required": ["command"]
        }
    }
},

]

SYSTEM = f"You are a CLI agent at {os.getcwd()}. Solve problems using bash commands. If a task is complex, spawn a subagent: python {sys.argv[0]} 'task description'."


def save_conversation_log(full_history, initial_prompt, final_response, log_dir="logs"):
    """保存完整对话历史为JSON文件"""
    # 创建日志目录（如果不存在）
    os.makedirs(log_dir, exist_ok=True)

    # 生成日志文件名
    filename = f"conversation_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    filepath = os.path.join(log_dir, filename)

    # 将 ChatCompletionMessage 对象转换为可序列化的字典格式
    def serialize_message(msg):
        if hasattr(msg, 'model_dump'):
            # 如果是 OpenAI API 返回的对象，使用 model_dump 方法
            return msg.model_dump()
        elif hasattr(msg, '__dict__'):
            # 如果是普通对象，使用 __dict__ 获取属性
            return {k: v for k, v in msg.__dict__.items() if not k.startswith('_')}
        else:
            # 否则返回原始值
            return msg
    
    # 序列化整个历史记录
    serialized_history = []
    for item in full_history:
        if isinstance(item, dict):
            serialized_history.append(item)
        else:
            serialized_history.append(serialize_message(item))

    # 构建日志数据
    log_data = {
        "timestamp": datetime.now().isoformat(),
        "initial_prompt": initial_prompt,
        "final_response": final_response,
        "full_history": serialized_history,
        "model": MODEL,
        "session_info": {
            "working_directory": os.getcwd(),
            "script_name": sys.argv[0]
        }
    }

    # 写入JSON文件
    with open(filepath, 'w', encoding='utf-8') as f:
        json.dump(log_data, f, ensure_ascii=False, indent=2)

    print(f"Conversation logged to: {filepath}")
    return filepath


def chat(prompt, history=None):
    if history is None:
        history = []
        # 记录初始用户提示
        initial_history = [{"role": "user", "content": prompt}]
    else:
        initial_history = history + [{"role": "user", "content": prompt}]

    # 保存初始历史记录
    current_history = initial_history.copy()

    while True:
        # 3. 发送请求 (注意 OpenAI 格式的消息结构)
        response = client.chat.completions.create(
            model=MODEL,
            messages=[{"role": "system", "content": SYSTEM}] + current_history,
            tools=TOOLS
        )

        message = response.choices[0].message
        current_history.append(message)  # 记录 Assistant 的回应（包含 tool_calls）

        # 4. 检查是否需要执行工具
        if not message.tool_calls:
            # 保存完整的对话历史到JSON文件
            final_response = message.content or ""
            save_conversation_log(current_history, prompt, final_response)
            return final_response

        for tool_call in message.tool_calls:
            import json
            cmd = json.loads(tool_call.function.arguments).get("command")
            print(f"\033[33m$ {cmd}\033[0m")

            try:
                out = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=300)
                output = out.stdout + out.stderr
            except Exception as e:
                output = str(e)

            print(output or "(empty)")

            # 5. 将执行结果喂回
            tool_result_entry = {
                "role": "tool",
                "tool_call_id": tool_call.id,
                "content": output[:50000]
            }
            current_history.append(tool_result_entry)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        print(chat(sys.argv[1]))
    else:
        hist = []
        while True:
            try:
                query = input("\033[36m>> \033[0m")
                if query.lower() in ("q", "exit"): break
                print(chat(query, hist))
            except (EOFError, KeyboardInterrupt):
                break