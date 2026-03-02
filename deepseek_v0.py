import subprocess
import sys
import os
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
        "description": "Execute shell command. Use 'python v0_bash_agent.py \"task\"' for subagents.",
        "parameters": {
            "type": "object",
            "properties": {"command": {"type": "string"}},
            "required": ["command"]
        }
    }
}]

SYSTEM = f"You are a CLI agent at {os.getcwd()}. Solve problems using bash commands. If a task is complex, spawn a subagent: python {sys.argv[0]} 'task description'."


def chat(prompt, history=None):
    if history is None: history = []
    history.append({"role": "user", "content": prompt})

    while True:
        # 3. 发送请求 (注意 OpenAI 格式的消息结构)
        response = client.chat.completions.create(
            model=MODEL,
            messages=[{"role": "system", "content": SYSTEM}] + history,
            tools=TOOLS
        )

        message = response.choices[0].message
        history.append(message)  # 记录 Assistant 的回应（包含 tool_calls）

        # 4. 检查是否需要执行工具
        if not message.tool_calls:
            return message.content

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
            history.append({
                "role": "tool",
                "tool_call_id": tool_call.id,
                "content": output[:50000]
            })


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