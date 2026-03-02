# DeepSeek CLI Agent v3 (Subagents + Todo + History Log) - English Prompt Only
import subprocess
import sys
import os
import json
import time
from pathlib import Path
from datetime import datetime

from json_repair import repair_json
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv(override=True)

# 1. Basic Configuration
WORKDIR = Path.cwd()
client = OpenAI(
    api_key=os.getenv("DEEPSEEK_API_KEY"),
    base_url="https://api.deepseek.com"
)
MODEL = "deepseek-chat"


# =============================================================================
# Agent Type Registry - The core of subagent mechanism
# =============================================================================

AGENT_TYPES = {
    # Explore: Read-only agent for searching and analyzing
    # Cannot modify files - safe for broad exploration
    "explore": {
        "description": "Read-only agent for exploring code, finding files, searching",
        "tools": ["bash", "read_file"],  # No write access
        "prompt": "You are an exploration agent. Search and analyze, but never modify files. Return a concise summary.",
    },

    # Code: Full-powered agent for implementation
    # Has all tools - use for actual coding work
    "code": {
        "description": "Full agent for implementing features and fixing bugs",
        "tools": "*",  # All tools
        "prompt": "You are a coding agent. Implement the requested changes efficiently.",
    },

    # Plan: Analysis agent for design work
    # Read-only, focused on producing plans and strategies
    "plan": {
        "description": "Planning agent for designing implementation strategies",
        "tools": ["bash", "read_file"],  # Read-only
        "prompt": "You are a planning agent. Analyze the codebase and output a numbered implementation plan. Do NOT make changes.",
    },
}


def get_agent_descriptions() -> str:
    """Generate agent type descriptions for the Task tool."""
    return "\n".join(
        f"- {name}: {cfg['description']}"
        for name, cfg in AGENT_TYPES.items()
    )


# 2. TodoManager - Core Task Management
class TodoManager:
    """Manages structured task list with enforced constraints for focus"""

    def __init__(self):
        self.items = []

    def update(self, items: list) -> str:
        """Validate and update todo list, return formatted rendered result"""
        validated = []
        in_progress_count = 0

        for i, item in enumerate(items):
            # Extract and validate fields
            content = str(item.get("content", "")).strip()
            status = str(item.get("status", "pending")).lower()
            active_form = str(item.get("activeForm", "")).strip()

            # Basic validation
            if not content:
                raise ValueError(f"Item {i}: Task content cannot be empty")
            if status not in ("pending", "in_progress", "completed"):
                raise ValueError(f"Item {i}: Invalid status '{status}' (only pending/in_progress/completed allowed)")
            if not active_form:
                raise ValueError(f"Item {i}: activeForm cannot be empty (e.g. 'Reading files')")

            if status == "in_progress":
                in_progress_count += 1

            validated.append({
                "content": content,
                "status": status,
                "activeForm": active_form
            })

        # Enforce hard constraints
        if len(validated) > 20:
            raise ValueError("Maximum 20 todo items allowed")
        if in_progress_count > 1:
            raise ValueError("Only one task can be in_progress at a time")

        self.items = validated
        return self.render()

    def render(self) -> str:
        """Render todo list to human-readable text format"""
        if not self.items:
            return "No todo items."

        lines = []
        for item in self.items:
            if item["status"] == "completed":
                lines.append(f"[x] {item['content']}")
            elif item["status"] == "in_progress":
                lines.append(f"[>] {item['content']} <- {item['activeForm']}")
            else:
                lines.append(f"[ ] {item['content']}")

        completed = sum(1 for t in self.items if t["status"] == "completed")
        lines.append(f"\n({completed}/{len(self.items)} tasks completed)")

        return "\n".join(lines)


# Global Todo Instance & Counter
TODO = TodoManager()
rounds_without_todo = 0

# 3. System Prompt - English Only (Core Agent Logic)
SYSTEM = f"""You are a professional CLI coding agent running in the {WORKDIR} directory.
Workflow: Plan tasks -> Execute with tools -> Update Todos -> Report progress.

You can spawn subagents for complex subtasks:
{get_agent_descriptions()}

Core Rules:
1. Use the TodoWrite tool for ALL multi-step tasks to track progress
2. Mark tasks as in_progress before execution, completed when finished
3. Prefer tool execution over plain text explanations - act, don't just describe
4. Use Task tool for subtasks that need focused exploration or implementation
5. Update the Todo list after every operation to keep status visible
6. Summarize all changes made after completing all tasks
7. All tool outputs and responses must be in English
8. Strictly follow tool parameter schemas for all function calls
9. IMPORTANT: When using write_file, ensure the 'content' string is properly escaped for JSON. For long code blocks, use standard newline characters (\\n) and ensure the string is never left unterminated."""



# 4. Tool Reminders - English Only
INITIAL_REMINDER = "<reminder>For multi-step tasks, use the TodoWrite tool to plan and track progress.</reminder>"
NAG_REMINDER = "<reminder>More than 10 rounds without Todo update. Please refresh the task status immediately.</reminder>"

# 5. Base Tool Definitions (OpenAI Format - English Descriptions)
BASE_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "bash",
            "description": "Execute shell commands for system operations (run programs, install dependencies, file ops)",
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {
                        "type": "string",
                        "description": "Shell command to execute (e.g. 'pip install requests', 'ls -l')"
                    }
                },
                "required": ["command"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read file contents from the workspace, support line limit for large files",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Relative/absolute file path (e.g. 'src/main.py')"
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Max number of lines to read (optional, for large files)"
                    }
                },
                "required": ["path"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "Write content to a file (overwrites existing content if file exists)",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Relative/absolute file path (e.g. 'src/config.py')"
                    },
                    "content": {
                        "type": "string",
                        "description": "Complete content to write to the file"
                    }
                },
                "required": ["path", "content"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "edit_file",
            "description": "Replace exact text in a file (only replaces the first occurrence)",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Relative/absolute file path (e.g. 'src/main.py')"
                    },
                    "old_text": {
                        "type": "string",
                        "description": "Exact original text to replace in the file"
                    },
                    "new_text": {
                        "type": "string",
                        "description": "New text to replace the original text with"
                    }
                },
                "required": ["path", "old_text", "new_text"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "TodoWrite",
            "description": "Update the task list (replaces entire existing list). Use for planning and tracking multi-step task progress.",
            "parameters": {
                "type": "object",
                "properties": {
                    "items": {
                        "type": "array",
                        "description": "Complete list of todo items (replaces all existing todos)",
                        "items": {
                            "type": "object",
                            "properties": {
                                "content": {
                                    "type": "string",
                                    "description": "Clear and concise task description (e.g. 'Install Python dependencies')"
                                },
                                "status": {
                                    "type": "string",
                                    "enum": ["pending", "in_progress", "completed"],
                                    "description": "Current task status"
                                },
                                "activeForm": {
                                    "type": "string",
                                    "description": "Present tense action description (e.g. 'Installing Python dependencies', 'Writing test cases')"
                                }
                            },
                            "required": ["content", "status", "activeForm"]
                        }
                    }
                },
                "required": ["items"]
            }
        }
    }
]

# 6. Task Tool - The core addition in v3
TASK_TOOL = {
    "type": "function",
    "function": {
        "name": "Task",
        "description": f"""Spawn a subagent for a focused subtask.

Subagents run in ISOLATED context - they don't see parent's history.
Use this to keep the main conversation clean.

Agent types:
{get_agent_descriptions()}

Example uses:
- Task(explore): "Find all files using the auth module"
- Task(plan): "Design a migration strategy for the database"
- Task(code): "Implement the user registration form"
""",
        "parameters": {
            "type": "object",
            "properties": {
                "description": {
                    "type": "string",
                    "description": "Short task name (3-5 words) for progress display"
                },
                "prompt": {
                    "type": "string",
                    "description": "Detailed instructions for the subagent"
                },
                "agent_type": {
                    "type": "string",
                    "enum": list(AGENT_TYPES.keys()),
                    "description": "Type of agent to spawn"
                },
            },
            "required": ["description", "prompt", "agent_type"],
        },
    }
}

# Main agent gets all tools including Task
ALL_TOOLS = BASE_TOOLS + [TASK_TOOL]


def get_tools_for_agent(agent_type: str) -> list:
    """
    Filter tools based on agent type.

    Each agent type has a whitelist of allowed tools.
    '*' means all tools (but subagents don't get Task to prevent infinite recursion).
    """
    allowed = AGENT_TYPES.get(agent_type, {}).get("tools", "*")

    if allowed == "*":
        return BASE_TOOLS  # All base tools, but NOT Task (no recursion in demo)

    return [t for t in BASE_TOOLS if t["function"]["name"] in allowed]


# 7. Tool Execution Functions
def safe_path(p: str) -> Path:
    """Ensure path is within workspace to prevent path traversal attacks"""
    path = (WORKDIR / p).resolve()
    if not path.is_relative_to(WORKDIR):
        raise ValueError(f"Path escapes workspace: {p}")
    return path


def run_bash(cmd: str) -> str:
    """Execute bash command with safety checks and timeout"""
    # Block dangerous commands
    dangerous = ["rm -rf /", "sudo", "shutdown", "reboot", "rm -rf *", "mkfs", "fdisk"]
    if any(d in cmd for d in dangerous):
        return "Error: Dangerous command blocked for security"

    try:
        result = subprocess.run(
            cmd, shell=True, cwd=WORKDIR,
            capture_output=True, text=True, timeout=300
        )
        output = (result.stdout + result.stderr).strip()
        return output[:50000] if output else "(no output)"
    except subprocess.TimeoutExpired:
        return "Error: Command timed out (5 minute limit)"
    except Exception as e:
        return f"Error: {str(e)}"


def run_read_file(path: str, limit: int = None) -> str:
    """Read file contents with optional line limit"""
    try:
        text = safe_path(path).read_text(encoding='utf-8')
        lines = text.splitlines()
        if limit and limit < len(lines):
            lines = lines[:limit] + [f"... ({len(lines) - limit} more lines)"]
        return "\n".join(lines)[:50000]
    except Exception as e:
        return f"Error: {str(e)}"


def run_write_file(path: str, content: str) -> str:
    """Write content to file (create parent dirs if needed)"""
    try:
        fp = safe_path(path)
        fp.parent.mkdir(parents=True, exist_ok=True)
        fp.write_text(content, encoding='utf-8')
        return f"Success: Wrote {len(content.encode('utf-8'))} bytes to {path}"
    except UnicodeEncodeError:
        # Handle encoding issues when writing
        try:
            fp = safe_path(path)
            fp.parent.mkdir(parents=True, exist_ok=True)
            # Normalize the content to handle problematic characters
            normalized_content = content.encode('utf-8', errors='replace').decode('utf-8')
            fp.write_text(normalized_content, encoding='utf-8')
            return f"Success: Wrote {len(normalized_content.encode('utf-8'))} bytes to {path} (with character normalization)"
        except Exception as e:
            return f"Error: {str(e)}"
    except Exception as e:
        return f"Error: {str(e)}"


def run_edit_file(path: str, old_text: str, new_text: str) -> str:
    """Replace exact text in file (first occurrence only)"""
    try:
        fp = safe_path(path)
        # Read with encoding fallback
        try:
            content = fp.read_text(encoding='utf-8')
        except UnicodeDecodeError:
            # Try common encodings as fallback
            for encoding in ['gbk', 'latin-1', 'cp1252']:
                try:
                    content = fp.read_text(encoding=encoding)
                    break
                except UnicodeDecodeError:
                    continue
            else:
                # If all encodings fail, read as binary and decode with errors='replace'
                content = fp.read_bytes().decode('utf-8', errors='replace')
        
        if old_text not in content:
            return f"Error: Exact text not found in {path}"
        new_content = content.replace(old_text, new_text, 1)
        
        # Write with encoding handling
        try:
            fp.write_text(new_content, encoding='utf-8')
        except UnicodeEncodeError:
            # Normalize content for writing
            normalized_content = new_content.encode('utf-8', errors='replace').decode('utf-8')
            fp.write_text(normalized_content, encoding='utf-8')
            return f"Success: Edited {path} (replaced text with character normalization)"
        
        return f"Success: Edited {path} (replaced text)"
    except Exception as e:
        return f"Error: {str(e)}"


def run_todo_write(items: list) -> str:
    """Update todo list with validation"""
    try:
        return TODO.update(items)
    except Exception as e:
        return f"Error: {str(e)}"


def run_task(description: str, prompt: str, agent_type: str) -> str:
    """
    Execute a subagent task with isolated context.

    This is the core of the subagent mechanism:

    1. Create isolated message history (KEY: no parent context!)
    2. Use agent-specific system prompt
    3. Filter available tools based on agent type
    4. Run the same query loop as main agent
    5. Return ONLY the final text (not intermediate details)

    The parent agent sees just the summary, keeping its context clean.

    Progress Display:
    ----------------
    While running, we show:
      [explore] find auth files ... 5 tools, 3.2s

    This gives visibility without polluting the main conversation.
    """
    if agent_type not in AGENT_TYPES:
        return f"Error: Unknown agent type '{agent_type}'"

    config = AGENT_TYPES[agent_type]

    # Agent-specific system prompt
    sub_system = f"""You are a {agent_type} subagent at {WORKDIR}.

{config["prompt"]}

Complete the task and return a clear, concise summary."""

    # Filtered tools for this agent type
    sub_tools = get_tools_for_agent(agent_type)
    
    # Convert from OpenAI format to the format expected by the subagent
    converted_tools = []
    for tool in sub_tools:
        converted_tools.append({
            "type": "function",
            "function": tool["function"]
        })

    # ISOLATED message history - this is the key!
    # The subagent starts fresh, doesn't see parent's conversation
    sub_messages = [{"role": "user", "content": prompt}]

    # Progress tracking
    print(f"  [{agent_type}] {description}")
    start = time.time()
    tool_count = 0

    # Log subagent creation
    if logger:
        logger.log_event("subagent_start", {
            "agent_type": agent_type,
            "description": description,
            "prompt": prompt,
            "start_time": start
        })

    # Run the same agent loop (silently - don't print to main chat)
    while True:
        response = client.chat.completions.create(
            model=MODEL,
            messages=[{"role": "system", "content": sub_system}] + sub_messages,
            tools=converted_tools,
            tool_choice="auto",
            max_tokens=4096 * 2
        )

        message = response.choices[0].message
        
        if not message.tool_calls:
            break

        tool_calls = message.tool_calls
        results = []

        for tc in tool_calls:
            tool_count += 1
            # Get the function name and arguments from the tool call
            tool_name = tc.function.name
            args = json.loads(tc.function.arguments)
            
            output = execute_tool_direct(tool_name, args)
            results.append({
                "role": "tool",
                "tool_call_id": tc.id,
                "content": output
            })

            # Update progress line (in-place)
            elapsed = time.time() - start
            sys.stdout.write(
                f"\r  [{agent_type}] {description} ... {tool_count} tools, {elapsed:.1f}s"
            )
            sys.stdout.flush()

            # Log subagent tool execution
            if logger:
                logger.log_event("subagent_tool_execution", {
                    "agent_type": agent_type,
                    "tool_name": tool_name,
                    "arguments": args,
                    "result": output,
                    "tool_index": tool_count
                })

        sub_messages.append(message)
        sub_messages.extend(results)

    # Final progress update
    elapsed = time.time() - start
    sys.stdout.write(
        f"\r  [{agent_type}] {description} - done ({tool_count} tools, {elapsed:.1f}s)\n"
    )

    # Log subagent completion
    if logger:
        logger.log_event("subagent_complete", {
            "agent_type": agent_type,
            "description": description,
            "tool_count": tool_count,
            "duration": elapsed,
            "final_content": message.content or "(no text returned)"
        })

    # Extract and return only the final text
    # This is what the parent agent sees - a clean summary
    return message.content or "(subagent returned no text)"


def execute_tool_direct(tool_name: str, args: dict) -> str:
    """Direct tool execution for subagents"""
    # Execute corresponding tool
    if tool_name == "bash":
        result = run_bash(args["command"])
    elif tool_name == "read_file":
        result = run_read_file(args["path"], args.get("limit"))
    elif tool_name == "write_file":
        result = run_write_file(args["path"], args["content"])
    elif tool_name == "edit_file":
        result = run_edit_file(args["path"], args["old_text"], args["new_text"])
    elif tool_name == "TodoWrite":
        result = run_todo_write(args["items"])
    else:
        result = f"Error: Unknown tool - {tool_name}"

    return result


def execute_tool(tool_call) -> str:
    """Dispatch tool calls to corresponding functions"""
    global rounds_without_todo
    tool_name = tool_call.function.name

    # Safely parse the arguments with error handling
    try:
        args = json.loads(tool_call.function.arguments)
    except json.JSONDecodeError:
        try:
            repaired_json = repair_json(tool_call.function.arguments)
            args = json.loads(repaired_json)
            print("\033[33m[Fixed] JSON arguments repaired automatically.\033[0m")
        except Exception as e:
            print(f"\033[31mJSON Parse Error: {str(e)}\033[0m")
            print(f"\033[31mProblematic arguments: {tool_call.function.arguments[:200]}...\033[0m")
            result = f"Error: Failed to parse tool arguments due to invalid JSON format. Details: {str(e)}"

            # Log the error in real-time
            if logger:
                logger.log_event("tool_execution_error", {
                    "tool_name": tool_name,
                    "arguments": tool_call.function.arguments,
                    "error": result
                })

            return result

    print(f"\033[33m> Executing Tool: {tool_name}\033[0m")

    # Execute corresponding tool
    if tool_name == "bash":
        result = run_bash(args["command"])
    elif tool_name == "read_file":
        result = run_read_file(args["path"], args.get("limit"))
    elif tool_name == "write_file":
        result = run_write_file(args["path"], args["content"])
    elif tool_name == "edit_file":
        result = run_edit_file(args["path"], args["old_text"], args["new_text"])
    elif tool_name == "TodoWrite":
        result = run_todo_write(args["items"])
        rounds_without_todo = 0  # Reset counter on todo update
    elif tool_name == "Task":
        result = run_task(args["description"], args["prompt"], args["agent_type"])
        rounds_without_todo = 0  # Reset counter on task completion
    else:
        result = f"Error: Unknown tool - {tool_name}"

    # Show preview of output
    preview = result[:300] + "..." if len(result) > 300 else result
    print(f"\033[36mTool Output Preview:\033[0m {preview}")

    # Increment counter if no todo update
    if tool_name != "TodoWrite":
        rounds_without_todo += 1

    # Log tool execution in real-time
    if logger:
        logger.log_event("tool_execution", {
            "tool_name": tool_name,
            "arguments": args,
            "result": result
        })

    return result


# 8. Conversation History Log (Real-time updates)
class RealTimeLogger:
    """Handles real-time logging of conversation events"""
    
    def __init__(self, initial_prompt, log_dir="logs"):
        self.log_dir = Path(log_dir)
        self.log_dir.mkdir(exist_ok=True)
        
        # Generate unique log filename
        self.filename = f"conversation_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        self.filepath = self.log_dir / self.filename
        
        # Initialize log file with basic metadata
        self.initial_timestamp = datetime.now().isoformat()
        self.initial_prompt = initial_prompt
        
        # Create initial log structure
        self._write_initial_log()
    
    def _serialize_message(self, msg):
        """Serialize OpenAI objects and custom data"""
        if hasattr(msg, 'model_dump'):
            return msg.model_dump()
        elif isinstance(msg, dict):
            return msg
        elif hasattr(msg, '__dict__'):
            return {k: v for k, v in msg.__dict__.items() if not k.startswith('_')}
        else:
            return str(msg)
    
    def _write_initial_log(self):
        """Write initial log structure"""
        log_data = {
            "initial_timestamp": self.initial_timestamp,
            "initial_prompt": self.initial_prompt,
            "model_used": MODEL,
            "session_info": {
                "working_directory": str(WORKDIR),
                "script_name": sys.argv[0],
                "python_version": sys.version
            },
            "conversation_events": []
        }
        
        with open(self.filepath, 'w', encoding='utf-8') as f:
            json.dump(log_data, f, ensure_ascii=False, indent=2)
    
    def log_event(self, event_type, data):
        """Log a conversation event in real-time"""
        # Read current log data
        with open(self.filepath, 'r', encoding='utf-8') as f:
            log_data = json.load(f)
        
        # Add new event
        event = {
            "event_type": event_type,
            "timestamp": datetime.now().isoformat(),
            "data": data
        }
        
        log_data["conversation_events"].append(event)
        log_data["last_updated"] = datetime.now().isoformat()
        
        # Update session info with latest round count
        log_data["session_info"]["rounds_without_todo"] = rounds_without_todo
        log_data["session_info"]["current_todo_list"] = TODO.render()
        
        # Write back to file
        with open(self.filepath, 'w', encoding='utf-8') as f:
            json.dump(log_data, f, ensure_ascii=False, indent=2)
    
    def finalize_log(self, final_response):
        """Finalize log with conclusion data"""
        # Read current log data
        with open(self.filepath, 'r', encoding='utf-8') as f:
            log_data = json.load(f)
        
        # Add finalization data
        log_data["final_response"] = final_response
        log_data["final_timestamp"] = datetime.now().isoformat()
        log_data["total_events"] = len(log_data["conversation_events"])
        
        # Write back to file
        with open(self.filepath, 'w', encoding='utf-8') as f:
            json.dump(log_data, f, ensure_ascii=False, indent=2)
        
        print(f"\033[32mConversation log finalized: {self.filepath}\033[0m")


# Global logger instance
logger = None

# 9. Core Chat Loop
def chat(prompt, history=None):
    global rounds_without_todo, logger

    if history is None:
        history = []
        # Add initial reminder for first conversation
        history.append({"role": "user", "content": f"{INITIAL_REMINDER}\n{prompt}"})
    else:
        history.append({"role": "user", "content": prompt})

    current_history = history.copy()
    final_response = ""
    
    # Initialize real-time logger
    logger = RealTimeLogger(prompt)
    
    # Log initial user prompt
    logger.log_event("user_input", {"content": f"{INITIAL_REMINDER}\n{prompt}" if history == [] else prompt})

    while True:
        # Add nag reminder if no todo update for too long
        content_check = []
        for h in current_history:
            if isinstance(h, dict):
                content_check.append(h.get("content", ""))
            elif hasattr(h, 'content'):
                content_check.append(h.content or "")
        if rounds_without_todo > 10 and NAG_REMINDER not in content_check:
            current_history.append({"role": "user", "content": NAG_REMINDER})
            
            # Log nag reminder
            if logger:
                logger.log_event("system_reminder", {"content": NAG_REMINDER})

        # Send request to DeepSeek API
        response = client.chat.completions.create(
            model=MODEL,
            messages=[{"role": "system", "content": SYSTEM}] + current_history,
            tools=ALL_TOOLS,
            tool_choice="auto",
            max_tokens=4096*2
        )

        message = response.choices[0].message
        current_history.append(message)
        
        # Log agent's response
        if logger:
            logger.log_event("agent_response", {
                "content": message.content,
                "tool_calls": [tc.model_dump() for tc in message.tool_calls] if message.tool_calls else []
            })

        # No tool calls = conversation finished
        if not message.tool_calls:
            final_response = message.content or "Task execution completed successfully"
            # Finalize conversation history
            logger.finalize_log(final_response)
            return final_response

        # Execute all tool calls
        tool_results = []
        for tool_call in message.tool_calls:
            tool_result = execute_tool(tool_call)
            # Build tool result entry for conversation history
            tool_result_entry = {
                "role": "tool",
                "tool_call_id": tool_call.id,
                "content": tool_result[:50000]
            }
            tool_results.append(tool_result_entry)

        # Add tool results back to conversation history
        current_history.extend(tool_results)


# 10. Main Entry Point
if __name__ == "__main__":
    # CLI Header (English)
    print(f"\033[1mDeepSeek CLI Agent v3 (Subagents + Todo + History Log)\033[0m")
    print(f"Working Directory: {WORKDIR}")
    print(f"Model: {MODEL}")
    print(f"Available Agent Types: {', '.join(AGENT_TYPES.keys())}")
    print("Type 'q', 'exit' or 'quit' to exit the program\n")

    hist = []
    if len(sys.argv) > 1:
        # Command line mode: python agent.py "your task here"
        query = " ".join(sys.argv[1:])
        response = chat(query, hist)
        print(f"\n\033[1mAgent Response:\033[0m {response}")
    else:
        # Interactive mode
        while True:
            try:
                query = input("\033[36m>> \033[0m")
                if query.lower() in ("q", "exit", "quit"):
                    print("\nExiting agent...")
                    break
                if not query.strip():
                    continue
                # Run chat loop
                response = chat(query, hist)
                # Print final agent response
                print(f"\n\033[1mAgent Response:\033[0m {response}\n")
            except (EOFError, KeyboardInterrupt):
                print("\nExiting agent (interrupted by user)...")
                break
            except Exception as e:
                print(f"\033[31mError: {str(e)}\033[0m")