import json
import copy
import re
from typing import Dict, Any, List, Tuple
from boyue_wrapper import BoyueAPI
import config
import logging


class PsychologicalEngine:
    def __init__(self):
        self.llm = BoyueAPI(model_version=config.SYSTEM_MODEL_A0)
        self.state = self._initialize_state()
        self._refresh_derived_metrics()

    def _initialize_state(self) -> Dict:
        psych_state = copy.deepcopy(config.INITIAL_PSYCH_STATE)
        state = {
            "metadata": {
                "name": config.NAME,
                "age": config.AGE,
                "identity": config.IDENTITY,
                "current_goal": config.CURRENT_GOAL,
                "day": 1
            },
            "psychological_state": psych_state
        }
        return state

    def _refresh_derived_metrics(self):
        derived_values = config.calculate_derived_metrics(self.state["psychological_state"])

        if "derived" not in self.state["psychological_state"]:
            self.state["psychological_state"]["derived"] = {}

        self.state["psychological_state"]["derived"].update(derived_values)

    def _generate_variable_definitions_text(self) -> str:
        if not hasattr(config, "VARIABLE_DEFINITIONS") or not config.VARIABLE_DEFINITIONS:
            return "(No specific variable definitions)"

        text = ""
        for var, details in config.VARIABLE_DEFINITIONS.items():
            desc = details.get('desc', var)
            plus = details.get('+', 'increases')
            minus = details.get('-', 'decreases')
            text += f"- **{var}** ({desc}): High → {plus}; Low → {minus}.\n"
        return text

    def get_psych_summary_text(self) -> str:
        """
        Format the current psychological state as a prompt-ready list string.
        """
        lines = []
        p_state = self.state.get("psychological_state", {})

        for category, vars_dict in p_state.items():
            if isinstance(vars_dict, dict):
                lines.append(f"[{category}]")
                for k, v in vars_dict.items():
                    if isinstance(v, (int, float)):
                        lines.append(f"- {k}: {v:.2f}")
                    elif isinstance(v, bool):
                        lines.append(f"- {k}: {v}")

        return "\n".join(lines)

    def apply_updates(self, updates: Dict[str, float]):
        p_state = self.state["psychological_state"]

        if updates:
            updated_count = 0
            for var_name, delta in updates.items():
                found = False
                for category, vars_dict in p_state.items():
                    if isinstance(vars_dict, dict) and var_name in vars_dict:
                        current_val = vars_dict[var_name]
                        new_val = max(0.0, min(1.0, current_val + delta))
                        vars_dict[var_name] = round(new_val, 4)
                        found = True
                        updated_count += 1
                        break
                if not found:
                    logging.warning(f"[A0] Update ignored: Variable '{var_name}' not found in state.")

            if updated_count > 0:
                print(f"   [A0] Updated {updated_count} base variables.")

        self._refresh_derived_metrics()
        self.state["metadata"]["day"] += 1

    def generate_persona_description(self, current_scenario: str) -> str:
        """
        Generate character inner monologue (Phenomenological Description).
        """
        meta = self.state["metadata"]

        current_state_json = json.dumps(
            self.state["psychological_state"],
            indent=2,
            ensure_ascii=False
        )

        var_defs = self._generate_variable_definitions_text()

        sys_content = config.PERSONA_SYS_PROMPT.format(
            name=meta['name'],
            identity=meta['identity'],
            current_goal=meta['current_goal']
        )

        user_content = config.PERSONA_USE_PROMPT.format(
            state=current_state_json,
            variable_definitions=var_defs,
            name=meta['name']
        )

        messages = [
            {"role": "system", "content": sys_content},
            {"role": "user", "content": user_content}
        ]

        try:
            response = self.llm.generate(messages, temperature=0.7)
            return response
        except Exception as e:
            logging.error(f"[A0] Persona generation failed: {e}")
            return "(The character's mind is blank...)"

    def get_current_state(self) -> Dict:
        """
        Get the current state.
        """
        return copy.deepcopy(self.state)
