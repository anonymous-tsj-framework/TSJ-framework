from boyue_wrapper import BoyueAPI
import config
from typing import List, Dict

FORMAT_INSTRUCTION = """
[Core Prohibitions]
1. Output only the words you would actually say out loud.
2. Strictly forbidden: any `*action*`, `(narrator)`, `[inner thought]` or emoji.
3. **Output only the spoken dialogue itself**.
"""

class SubjectAgent:

    def __init__(self):
        self.llm = BoyueAPI(model_version=config.SUBJECT_MODEL_VERSION)
        self.system_template = config.SUBJECT_SYS_PROMPT

    def reply(self, chat_history: List[Dict], memory_context: str = "") -> str:
        mem_text = memory_context if memory_context else "(No historical records)"

        system_content = self.system_template.format(
            relevant_memories=mem_text
        )
        final_system_content = f"{system_content}\n\n{FORMAT_INSTRUCTION}"

        messages = [{"role": "system", "content": final_system_content}]
        messages.extend(chat_history)

        try:
            response = self.llm.generate(messages, temperature=0.7)
            return response
        except Exception as e:
            return f"(AI disconnected) Error: {str(e)}"
