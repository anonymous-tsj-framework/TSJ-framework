import json
import os
from datetime import datetime


class SimulationLogger:
    def __init__(self, log_dir="logs"):
        if not os.path.exists(log_dir):
            os.makedirs(log_dir)

        self.timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.log_file = os.path.join(log_dir, f"sim_log_{self.timestamp}.txt")
        self.json_file = os.path.join(log_dir, f"sim_data_{self.timestamp}.json")

        self.structured_data = {
            "metadata": {
                "timestamp": self.timestamp,
                "model_version": ""
            },
            "initial_state": {},
            "daily_logs": [],
            "final_state": {}
        }

        print(f"📄 Log file created: {self.log_file}")

    def log(self, content, level="INFO"):
        timestamp = datetime.now().strftime("%H:%M:%S")
        formatted_msg = f"[{timestamp}] [{level}] {content}"

        print(formatted_msg)

        with open(self.log_file, "a", encoding="utf-8") as f:
            f.write(formatted_msg + "\n")

    def separator(self, title=""):
        msg = f"\n{'=' * 20} {title} {'=' * 20}"
        print(msg)
        with open(self.log_file, "a", encoding="utf-8") as f:
            f.write(msg + "\n")

    def log_json(self, title, data):
        json_str = json.dumps(data, indent=2, ensure_ascii=False)
        msg = f"\n📦 {title}:\n{json_str}\n"
        self.log(msg, level="DATA")

    def record_daily_event(self, day, event_type, data):
        while len(self.structured_data["daily_logs"]) < day:
            self.structured_data["daily_logs"].append({"day": len(self.structured_data["daily_logs"]) + 1})

        current_day_log = self.structured_data["daily_logs"][day - 1]
        current_day_log[event_type] = data

    def save_structured_data(self):
        with open(self.json_file, "w", encoding="utf-8") as f:
            json.dump(self.structured_data, f, indent=2, ensure_ascii=False)
        self.log(f"💾 Structured data saved to: {self.json_file}")
