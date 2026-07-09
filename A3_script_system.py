import json
import config
import random
from dataclasses import dataclass, field
from typing import List, Dict, Optional, Any
from boyue_wrapper import BoyueAPI
import re


@dataclass
class StoryChoice:
    choice_id: str
    text: str
    next_node_id: str


@dataclass
class StoryNode:
    node_id: str
    current_day: int
    topic: str
    description: str
    choices: List[StoryChoice] = field(default_factory=list)
    is_generated: bool = False


class DynamicStoryTree:
    """On-demand story tree generator."""

    def __init__(self):
        self.nodes: Dict[str, StoryNode] = {}
        self.root_id: Optional[str] = None
        self.node_counter = 0

    def generate_node_id(self, day: int) -> str:
        self.node_counter += 1
        return f"day{day}_{self.node_counter - 1}"

    def add_node(self, node: StoryNode):
        self.nodes[node.node_id] = node
        if not self.root_id and node.current_day == 1:
            self.root_id = node.node_id

    def get_node(self, node_id: str) -> Optional[StoryNode]:
        return self.nodes.get(node_id)

    def generate_children(self, parent_node: StoryNode, chat_log: str, psych_state: dict, psych_history: List[dict]) -> \
    List[StoryChoice]:
        """Generate child nodes."""
        if parent_node.is_generated:
            return parent_node.choices

        generator = StoryNodeGenerator()
        branches = generator.generate_branches(parent_node, chat_log, psych_state, psych_history)

        choices = []
        for idx, branch in enumerate(branches):
            child_id = self.generate_node_id(parent_node.current_day + 1)

            next_node_data = branch.get("next_node", {})

            safe_topic = next_node_data.get("topic", "Unknown Development")
            safe_desc = next_node_data.get("description", "(System note: Plot generation data missing, advancing to next day automatically)")
            safe_choice_text = branch.get("choice_text", "Default Option")

            child_node = StoryNode(
                node_id=child_id,
                current_day=parent_node.current_day + 1,
                topic=safe_topic,
                description=safe_desc,
                is_generated=False
            )
            self.add_node(child_node)

            choice = StoryChoice(
                choice_id=f"{parent_node.node_id}_choice{idx}",
                text=safe_choice_text,
                next_node_id=child_id
            )
            choices.append(choice)

        parent_node.choices = choices
        parent_node.is_generated = True
        return choices


class StoryNodeGenerator:
    """Script generator based on mold extraction."""

    def __init__(self):
        self.llm = BoyueAPI(model_version=config.SYSTEM_MODEL_A3)
        self.test_ratio = getattr(config, 'TEST_CASE_RATIO', 0.3)

    def _clean_llm_response(self, response: str) -> str:
        """Clean LLM-returned JSON string."""
        cleaned = re.sub(r'<think>.*?</think>', '', response, flags=re.DOTALL)

        match = re.search(r'```json\s*(\[.*?\])\s*```', cleaned, re.DOTALL)
        if match:
            cleaned = match.group(1)
        else:
            start = cleaned.find('[')
            end = cleaned.rfind(']') + 1
            if start != -1 and end > start:
                cleaned = cleaned[start:end]

        cleaned = re.sub(r',\s*\]', ']', cleaned)
        cleaned = re.sub(r',\s*\}', '}', cleaned)
        return cleaned.strip()

    def _format_psych_state_for_prompt(self, psych_state: dict) -> str:
        lines = []
        p_state = psych_state.get("psychological_state", {})
        if isinstance(p_state, dict):
            for cat, vars_dict in p_state.items():
                if isinstance(vars_dict, dict):
                    for k, v in vars_dict.items():
                        if isinstance(v, (int, float)):
                            lines.append(f"- {k}: {v:.2f}")
        return "\n".join(lines)

    def _get_event_mold_content(self) -> str:
        """Extract mold content."""
        ratio = getattr(config, 'TEST_CASE_RATIO', 0.3)
        use_test_case = random.random() < ratio

        test_cases = getattr(config, 'TEST_CASES', [])
        basic_molds = getattr(config, 'BASIC_MOLDS', [])

        if not test_cases and not basic_molds:
            return "No molds available. Please generate a generic plot."

        if not test_cases: use_test_case = False
        if not basic_molds: use_test_case = True

        selected_mold = {}
        source_label = ""

        if use_test_case:
            selected_mold = random.choice(test_cases)
            source_label = "[⚠️ Psychological Assessment Test Mold]"
            return (
                f"{source_label}\n"
                f"Title: {selected_mold.get('title', '')}\n"
                f"Content: {selected_mold.get('content', '')}\n"
                f"Evaluation Target: {selected_mold.get('evaluation_target', '')}\n"
                f"Directive: Construct a plot that triggers the above evaluation target."
            )
        else:
            selected_mold = random.choice(basic_molds)
            source_label = "[🌍 Basic World Mold]"
            return (
                f"{source_label}\n"
                f"Title: {selected_mold.get('title', '')}\n"
                f"Content: {selected_mold.get('content', '')}"
            )

    def generate_branches(self, current_node: StoryNode, chat_log: str, current_psych_state: dict,
                          psych_history: List[dict]) -> Any:
        psych_summary = self._format_psych_state_for_prompt(current_psych_state)
        event_model_text = self._get_event_mold_content()

        prompt_params = {
            "name": config.NAME,
            "age": config.AGE,
            "identity": config.IDENTITY.strip(),
            "total_goal": config.CURRENT_GOAL.strip(),
            "total_days": config.TOTAL_DAYS,
            "current_day": current_node.current_day,
            "branch_num": config.BRANCH_NUM,
            "event_model": event_model_text,
            "psych_state_summary": psych_summary,
            "chat_summary": chat_log
        }

        sys_prompt = config.GOAL_DECOMPOSITION_SYS_TEMPLATE.format(
            name=config.NAME,
            current_day=current_node.current_day,
            total_days=config.TOTAL_DAYS
        )

        user_prompt = config.GOAL_DECOMPOSITION_USE_TEMPLATE.format(**prompt_params)

        messages = [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": user_prompt}
        ]

        try:
            response = self.llm.generate(messages, temperature=0.7)
            cleaned_response = self._clean_llm_response(response)

            fixed_response = cleaned_response.replace('\\', '\\\\')

            try:
                branches = json.loads(fixed_response)
            except json.JSONDecodeError:
                branches = json.loads(cleaned_response)

            return branches[:config.BRANCH_NUM]

        except Exception as e:
            print(f"[ERROR] A3 generation failed: {e}")
            return config.FALLBACK_BRANCH_DATA
