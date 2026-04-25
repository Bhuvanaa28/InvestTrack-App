import os
import json
from dotenv import load_dotenv
import asyncio
from google import genai
from analysis_tools import TOOL_REGISTRY

load_dotenv()
API_KEY = os.getenv("GEMINI_API_KEY")
client = genai.Client(api_key=API_KEY)

# Tool mapping for the agent
tools = TOOL_REGISTRY

# Load system prompt with relative path
PROMPT_PATH = os.path.join(os.path.dirname(__file__), 'prompt.md')
with open(PROMPT_PATH, encoding='utf-8') as f:
    system_prompt = f.read()

def parse_llm_response(response_text: str) -> list:
    """Parse the LLM's response, handling multiple JSON bodies (one per line or combined)"""
    text = response_text.strip()
    
    # Remove markdown code fences if present
    if text.startswith("```"):
        lines = text.split("\n")
        # Remove first and last lines (the fences)
        lines = lines[1:-1] if lines[-1].strip() == "```" else lines[1:]
        text = "\n".join(lines).strip()
        # Remove language identifier (e.g., "json")
        if text.startswith("json"):
            text = text[4:].strip()
    
    results = []
    decoder = json.JSONDecoder()
    pos = 0
    while pos < len(text):
        # Skip whitespace/junk to find the start of a JSON object
        while pos < len(text) and text[pos] not in '{[':
            pos += 1
        if pos >= len(text):
            break
            
        try:
            obj, pos = decoder.raw_decode(text, pos)
            results.append(obj)
        except json.JSONDecodeError:
            # If we can't decode, try to skip this '{' and find the next one
            pos += 1
            
    if not results:
        raise ValueError(f"Could not parse any JSON from LLM response: {text}")
    return results

async def run_agent(user_query: str, max_iterations: int = 5):
    print(f"\n{'='*60}")
    print(f"User: {user_query}")
    print(f"{'='*60}")
    
    # Build initial conversation
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_query},
    ]
    
    for iteration in range(max_iterations):
        print(f"\n--- Iteration {iteration + 1} ---")
        
        # Build the prompt from message history
        prompt = ""
        for msg in messages:
            if msg["role"] == "system":
                prompt += msg["content"] + "\n\n"
            elif msg["role"] == "user":
                prompt += f"User: {msg['content']}\n\n"
            elif msg["role"] == "assistant":
                prompt += f"Assistant: {msg['content']}\n\n"
            elif msg["role"] == "tool":
                prompt += f"Tool Result: {msg['content']}\n\n"
        
        # Call the LLM
        response = client.models.generate_content(
            model="gemini-3.1-flash-lite-preview", #gemini-2.5-flash-lite
            contents=prompt
        )
        response_text = response.text
        print(f"LLM Response: {response_text}")
        
        # Parse the response
        try:
            parsed_list = parse_llm_response(response_text)
        except (ValueError, json.JSONDecodeError) as e:
            print(f"Parse error: {e}")
            messages.append({"role": "assistant", "content": response_text})
            messages.append({"role": "user", "content": "Please respond with valid JSON only."})
            continue
        
        # Track if we handled any tool calls or final answers
        iteration_results = []
        final_answer = None

        for parsed in parsed_list:
            # Check if it's a final answer
            if "answer" in parsed:
                final_answer = parsed["answer"]
                break # Answer takes precedence
            
            # It's a tool call
            if "tool_name" in parsed:
                tool_name = parsed["tool_name"]
                tool_args = parsed.get("tool_arguments", {})
                
                print(f"Calling tool: {tool_name}({tool_args})")
                
                if tool_name not in tools:
                    result_str = json.dumps({"error": f"Unknown tool: {tool_name}"})
                else:
                    # Execute the tool (handle sync and async)
                    try:
                        tool_func = tools[tool_name]
                        if asyncio.iscoroutinefunction(tool_func):
                            tool_result = await tool_func(**tool_args)
                        else:
                            tool_result = tool_func(**tool_args)
                        
                        result_str = str(tool_result)
                    except Exception as e:
                        result_str = json.dumps({"error": str(e)})

                print(f"Tool Result: {result_str}")
                iteration_results.append(f"Tool {tool_name} result: {result_str}")

        if final_answer:
            print(f"\n{'='*60}")
            print(f"Agent Answer: {final_answer}")
            print(f"{'='*60}")
            return final_answer

        if iteration_results:
            # Add to conversation history
            messages.append({"role": "assistant", "content": response_text})
            combined_results = "\n".join(iteration_results)
            messages.append({"role": "tool", "content": combined_results})
        else:
            # If nothing was parsed correctly but no error was raised
            messages.append({"role": "assistant", "content": response_text})
            messages.append({"role": "user", "content": "I couldn't process that response. Please try again with a tool call or a final answer."})
    
    return "Max iterations reached. Agent could not complete the task."
