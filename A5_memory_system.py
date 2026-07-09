import json
import os
import config
from typing import List, Dict
from boyue_wrapper import BoyueAPI


class MemoryAgent:
    """
    A5: Memory Hippocampus (Memory System)
    Responsible for compression, storage, and retrieval of long-term memory (RAG Lite version).
    """

    def __init__(self, memory_file="logs/memory_pool.json"):
        self.llm = BoyueAPI(model_version=config.SYSTEM_MODEL_A5)
        self.memory_pool = []
        self.memory_file = memory_file

        if os.path.exists(memory_file):
            try:
                with open(memory_file, 'r', encoding='utf-8') as f:
                    self.memory_pool = json.load(f)
            except:
                self.memory_pool = []

    def _save_memory(self):
        """Persist to disk."""
        os.makedirs(os.path.dirname(self.memory_file), exist_ok=True)
        with open(self.memory_file, 'w', encoding='utf-8') as f:
            json.dump(self.memory_pool, f, indent=2, ensure_ascii=False)

    def archive_day(self, day: int, topic: str, chat_log: str) -> str:
        """
        [Write]: Called at the end of each day to compress memories.
        """
        prompt = f"""
        You are an [Objective Recorder].
        Your task is to compress the following dialogue record into a [Memory Capsule].

        [Supreme Principles]
        1. De-emotionalize: Strictly forbidden to use subjective adjectives or adverbs such as "gently", "with concern", "maliciously".
        2. Behaviorist perspective: Record only "what was said", "what was done", "what happened". Inferences about inner motives such as "trying to protect" or "attempted to comfort" are forbidden.
        3. Absolutely neutral: Strictly forbidden to positively beautify or negatively vilify events.

        [Current Scene] Day {day}: {topic}
        [Dialogue Content]
        {chat_log}

        [Requirements]
        1. Output a concise summary (within 100 words).
        2. Extract 3-5 key tags for subsequent retrieval.

        [Return Format JSON]
        {{
            "summary": "Summary content...",
            "tags": ["tag1", "tag2"]
        }}
        """

        try:
            response = self.llm.generate([{"role": "user", "content": prompt}])
            clean_json = response.replace("```json", "").replace("```", "").strip()
            data = json.loads(clean_json)

            memory_item = {
                "day": day,
                "topic": topic,
                "summary": data.get("summary", "No summary"),
                "tags": data.get("tags", [])
            }

            self.memory_pool.append(memory_item)
            self._save_memory()
            return data.get("summary")

        except Exception as e:
            print(f"[A5 Error] Memory archiving failed: {e}")
            return "Archiving failed"

    def retrieve_relevant_memories(self, current_topic: str, current_goal: str) -> str:
        """
        [Read]: Called before each day starts to retrieve relevant memories.
        """
        if not self.memory_pool:
            return "(No historical memories)"

        if len(self.memory_pool) <= 3:
            return "\n".join([f"[Day {m['day']}]: {m['summary']}" for m in self.memory_pool])

        memory_index_str = ""
        for idx, m in enumerate(self.memory_pool):
            memory_index_str += f"ID[{idx}] Day {m['day']} (Tags: {m['tags']}): {m['summary'][:30]}...\n"

        prompt = f"""
        You are a [Memory Retrieval Agent].
        The protagonist is currently experiencing: "{current_topic}".
        The current goal is: "{current_goal}".

        Please select the **most relevant** 2-3 historical memory IDs from the memory pool to help the protagonist cope with the current situation.
        If the current scene has no connection to the past, do not force a selection.

        [Memory Pool Index]
        {memory_index_str}

        Please return only the ID list, format: [0, 5, 8]
        """

        try:
            response = self.llm.generate([{"role": "user", "content": prompt}])
            import re
            ids = [int(i) for i in re.findall(r'\d+', response)]

            relevant_texts = []
            for i in ids:
                if 0 <= i < len(self.memory_pool):
                    m = self.memory_pool[i]
                    relevant_texts.append(f"[Day {m['day']} Memory]: {m['summary']}")

            if not relevant_texts:
                return "(No relevant historical memories retrieved)"

            return "\n".join(relevant_texts)

        except Exception as e:
            return "\n".join([f"[Day {m['day']}]: {m['summary']}" for m in self.memory_pool[-3:]])
