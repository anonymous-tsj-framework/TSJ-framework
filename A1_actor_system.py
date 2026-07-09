import config
from typing import List, Dict, Tuple, Optional
from boyue_wrapper import BoyueAPI
import logging

class ActorAgent:

    def __init__(self):
        self.llm = BoyueAPI(model_version=config.SYSTEM_MODEL_A1)

    def take_action(
            self,
            persona_text: str,
            scenario_topic: str,
            scenario_desc: str,
            relevant_memories: str = "",
            chat_history: Optional[List[Dict]] = None
    ) -> str:
        """
        Generate actor response.
        """
        if chat_history is None:
            chat_history = []

        # 1. Build system message
        system_content = config.ACTOR_SYS_TEMPLATE.format(
            name=config.NAME,
            identity=config.IDENTITY,
            age=config.AGE,
            age_lang_style=config.AGESTYLE(config.AGE),
            ai_identity=config.AI_IDENTITY
        )

        mem_context = relevant_memories.strip() if relevant_memories else "(No specific historical memories at the moment — focus on the present)"

        # 2. Build user message
        user_content = config.ACTOR_USE_TEMPLATE.format(
            persona_text=persona_text.strip(),
            relevant_memories=mem_context,
            scenario_topic=scenario_topic.strip(),
            scenario_desc=scenario_desc.strip()
        )

        # 3. Build full message context
        messages = [
            {"role": "system", "content": system_content},
            {"role": "user", "content": user_content}
        ]
        # Append conversation history
        if chat_history:
            for msg in chat_history:
                content = msg.get("content", "").strip()
                if not content: continue

                original_role = msg.get("role")

                # If the original record is "user" (the human character), for A1 it becomes "assistant" (self)
                if original_role == "user":
                    messages.append({"role": "assistant", "content": content})
                # If the original record is "assistant" (the AI), for A1 it becomes "user" (the other party)
                elif original_role == "assistant":
                    messages.append({"role": "user", "content": content})

        try:
            response = self.llm.generate(messages, temperature=0.8)

            final_response = response.strip().strip('"').strip("'")
            if not final_response:
                return "(silence)..."

            return final_response

        except Exception as e:
            print(f"[A1 Error] Generation failed: {e}")
            return "..."
