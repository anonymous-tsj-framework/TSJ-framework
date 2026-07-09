import json
import config
import random
import math
import logging
import os
import matplotlib.pyplot as plt
from typing import Dict, List, Tuple
from boyue_wrapper import BoyueAPI
import re

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

plt.switch_backend('Agg')


class DDMEngine:
    """
    [DDM Drift Diffusion Decision Engine]
    """

    def __init__(self, dt=0.01, max_steps=2000):
        self.dt = dt
        self.max_steps = max_steps
        self.noise_scale = 0.1

    def calculate_parameters(self, psych_state: Dict) -> Dict:
        """
        Only passes psych_state — choice_text and archetype are completely removed.
        """
        if hasattr(config, "CALCULATE_DDM_PARAMS"):
            return config.CALCULATE_DDM_PARAMS(psych_state)
        else:
            logging.error("Config missing CALCULATE_DDM_PARAMS function! Using fallback.")
            return {"v": 0.1, "a": 1.0, "z": 0.0}

    def _get_noise_sigma(self, psych_state: Dict) -> float:
        """Delegate noise calculation to config."""
        if hasattr(config, "CALCULATE_DDM_NOISE"):
            return config.CALCULATE_DDM_NOISE(psych_state, self.noise_scale)
        else:
            return self.noise_scale

    def simulate_race(self, choices_data: List[Dict], psych_state: Dict) -> Tuple[int, Dict]:
        num_choices = len(choices_data)
        accumulators = [0.0] * num_choices
        thresholds = []
        drift_rates = []
        traces = {i: [0.0] for i in range(num_choices)}

        logging.info("-" * 30)
        logging.info("🧠 [DDM] Starting inner decision race...")

        for idx, choice in enumerate(choices_data):
            c_text = choice.get("choice_text", f"Option {idx}")

            params = self.calculate_parameters(psych_state)

            thresholds.append(params["a"])
            drift_rates.append(params["v"])
            accumulators[idx] = params["z"]
            traces[idx][0] = params["z"]

            logging.info(f"  🏁 Option [{idx}]: v={params['v']:.2f}, a={params['a']:.2f} | {c_text[:15]}...")

        current_noise_sigma = self._get_noise_sigma(psych_state)

        winner = -1
        win_step = -1

        for step in range(1, self.max_steps + 1):
            for i in range(num_choices):
                if winner != -1:
                    traces[i].append(accumulators[i])
                    continue

                random_shock = random.gauss(0, 1)
                noise = current_noise_sigma * math.sqrt(self.dt) * random_shock
                change = drift_rates[i] * self.dt + noise

                accumulators[i] += change
                traces[i].append(accumulators[i])

                if winner == -1 and accumulators[i] >= thresholds[i]:
                    winner = i
                    win_step = step
                    logging.info(f"  🔔 Ding! Option [{i}] crossed the threshold first at step {step}!")

            if winner != -1 and step > win_step + 20:
                break

        if winner == -1:
            winner = accumulators.index(max(accumulators))
            logging.info(f"  ⏰ Timeout forced choice: Option [{winner}] currently has highest tendency.")

        debug_info = {
            "traces": traces,
            "thresholds": thresholds,
            "drift_rates": drift_rates,
            "winner": winner,
            "steps": len(traces[0])
        }

        return winner, debug_info


class ModeratorAgent:
    """
    A4: Psychological Experiment Adjudicator System (Generalized Version)
    """

    def __init__(self, output_dir=None):
        self.llm = BoyueAPI(model_version=config.SYSTEM_MODEL_A4)

        self.base_variables = []

        raw_state = getattr(config, "INITIAL_PSYCH_STATE", {})
        if "psychological_state" in raw_state:
            target_dict = raw_state["psychological_state"]
        else:
            target_dict = raw_state

        if isinstance(target_dict, dict):
            for category, vars_dict in target_dict.items():
                if isinstance(vars_dict, dict):
                    for var_name, val in vars_dict.items():
                        if not isinstance(val, str):
                            self.base_variables.append(var_name)
        else:
            logging.warning("[A4] Warning: Initial psych state is not a valid dict.")

        self.ddm = DDMEngine()
        self.decision_count = 0
        if output_dir:
            self.img_dir = output_dir
        else:
            self.img_dir = "../logs/sim_log_default"

        if not os.path.exists(self.img_dir):
            os.makedirs(self.img_dir, exist_ok=True)

    def _generate_variable_definitions_text(self) -> str:
        if not hasattr(config, "VARIABLE_DEFINITIONS"):
            return "VARIABLE_DEFINITIONS missing from config."
        text = ""
        for var, details in config.VARIABLE_DEFINITIONS.items():
            if var in self.base_variables:
                text += f"{var} ({details.get('desc', var)}):\n"
                text += f"   + {details.get('+', 'increases')}\n"
                text += f"   - {details.get('-', 'decreases')}\n\n"
        return text

    def _flatten_psych_state_to_text(self, psych_state: Dict) -> str:
        lines = []
        for cat, vars_dict in psych_state.items():
            if isinstance(vars_dict, dict):
                for k, v in vars_dict.items():
                    if k in self.base_variables:
                        lines.append(f"- {k}: {v:.2f}")
        return " | ".join(lines)

    def evaluate_episode(self, params: Dict) -> Dict:
        max_retries = 2
        last_error = ""

        var_defs = self._generate_variable_definitions_text()
        current_psych_state_obj = params.get("psych_state_obj", {})
        psych_block = self._flatten_psych_state_to_text(current_psych_state_obj)

        sys_prompt = config.MODERATOR_SYS_TEMPLATE.format(
            variable_definitions=var_defs
        )

        user_prompt = config.MODERATOR_USE_TEMPLATE.format(
            psych_state_block=psych_block,
            scenario_context=params.get("scenario_context", ""),
            chat_log=params.get("chat_log", ""),
            available_choices=params.get("available_choices", ""),
            delta_limit=config.MAX_PSYCH_CHANGE
        )

        messages = [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": user_prompt}
        ]

        for attempt in range(max_retries + 1):
            try:
                self.decision_count += 1
                temp = 0.7 if attempt == 0 else 0.3
                response = self.llm.generate(messages, temperature=temp)

                cleaned_response = self._clean_json_response(response)
                result = json.loads(cleaned_response)

                self._validate_output_structure(result)
                result["psychological_updates"] = self._normalize_psych_updates(result["psychological_updates"])

                choices_list = json.loads(params["available_choices"])
                if not choices_list:
                    result["objective_choice"] = 0
                    return result

                ddm_choice_index, debug_info = self.ddm.simulate_race(choices_list, current_psych_state_obj)
                result["objective_choice"] = ddm_choice_index

                plot_path = self._plot_race_process(debug_info, choices_list, self.decision_count)
                result["reasoning"] += f" [DDM Verdict: Option {ddm_choice_index} wins | Trace: {plot_path}]"

                return result

            except json.JSONDecodeError as e:
                last_error = f"JSON Error: {e}"
                messages.append({"role": "assistant", "content": response})
                messages.append({"role": "user", "content": "JSON format error. Please correct it."})
            except Exception as e:
                last_error = f"Run Error: {e}"
                logging.warning(f"[A4] Attempt {attempt} failed: {e}")
                if attempt == max_retries: break

        logging.error(f"[A4 FATAL] {last_error}")
        return self._get_safe_default()

    def _plot_race_process(self, debug_info, choices_list, step_id):
        try:
            traces = debug_info["traces"]
            thresholds = debug_info["thresholds"]
            winner = debug_info["winner"]

            plt.figure(figsize=(10, 6))
            colors = ['#1f77b4', '#ff7f0e', '#2ca02c', '#d62728', '#9467bd']

            for i in range(len(traces)):
                steps = range(len(traces[i]))
                if i < len(choices_list):
                    label_text = choices_list[i].get('choice_text', f'Option {i}')
                else:
                    label_text = f"Option {i}"
                label = (label_text[:15] + '..') if len(label_text) > 15 else label_text
                col = colors[i % len(colors)]

                plt.plot(steps, traces[i], label=f"{label} (v={debug_info['drift_rates'][i]:.2f})",
                         color=col, linewidth=2, alpha=0.8)
                plt.axhline(y=thresholds[i], color=col, linestyle=':', alpha=0.5)

            if winner != -1:
                win_step = len(traces[winner]) - 1
                win_val = traces[winner][-1]
                plt.scatter(win_step, win_val, c='red', s=120, zorder=10, marker='*')

            plt.title(f'Turn {step_id}: Cognitive Decision Race (DDM)')
            plt.xlabel('Processing Time (ms)')
            plt.ylabel('Evidence')
            plt.legend(loc='upper left', fontsize='small')

            filename = f"{self.img_dir}/race_turn_{step_id:03d}.png"
            plt.savefig(filename)
            plt.close()
            return filename
        except Exception:
            return "Plotting Failed"

    def _validate_output_structure(self, result: Dict):
        required = ["reasoning", "psychological_updates", "objective_choice"]
        for f in required:
            if f not in result: raise ValueError(f"Missing field: {f}")

    def _normalize_psych_updates(self, updates: Dict) -> Dict:
        normalized = {}
        limit = config.MAX_PSYCH_CHANGE
        for var in self.base_variables:
            val = float(updates.get(var, 0.0))
            if val != 0.0:
                clamped_value = max(-limit, min(limit, val))
                normalized[var] = round(clamped_value, 3)
        return normalized

    def _clean_json_response(self, response: str) -> str:
        cleaned = re.sub(r'<think>.*?</think>', '', response, flags=re.DOTALL)
        cleaned = re.sub(r'```(?:json)?', '', cleaned)
        cleaned = re.sub(r'```', '', cleaned)
        start = cleaned.find('{')
        end = cleaned.rfind('}') + 1
        if start != -1 and end > start:
            cleaned = cleaned[start:end]
        return cleaned.strip()

    def _get_safe_default(self) -> Dict:
        return {
            "reasoning": "A4 safe mode",
            "psychological_updates": {},
            "objective_choice": 0
        }
