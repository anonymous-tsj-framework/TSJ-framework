#!/usr/bin/env python3
"""
Experiment Runner - Batch Psychological Simulation Experiment Controller (Fully Configurable)
==============================================================================================
Fixes and upgrades:
✅ Supports LOGS_DIR/REPORTS_DIR configured in JSON like regular parameters
✅ Falls back to per-experiment isolated folders if path not configured
✅ Auto-injects 'from pathlib import Path' to prevent config errors
✅ Full support for duplicate variable definitions in config.py (Regex global replacement)
"""
import os
import sys
import json
import shutil
import subprocess
import time
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Any, Optional, Tuple
import hashlib
import re
import itertools
import traceback

# =============================================================================
# 1. Asset Existence Checker
# =============================================================================
class AssetChecker:
    def __init__(self, project_root: Path):
        self.assets_root = project_root / "assets"

    def _find_file(self, directory: Path, prefix: str, keyword: str = None) -> Optional[Path]:
        if not directory.exists(): return None
        for file in directory.iterdir():
            if file.suffix == '.json' and file.name.startswith(f"{prefix}_"):
                if keyword:
                    if keyword in file.name: return file
                else:
                    return file
        return None

    def _get_basic_world_filename(self, target_level: str) -> str:
        if "Level_1" in target_level: return "level1_basic_world.json"
        if "Level_2" in target_level: return "level2_basic_world.json"
        if "Level_3" in target_level: return "level3_basic_world.json"
        if "Level_4" in target_level: return "level4_basic_world.json"
        return "level1_basic_world.json"

    def check_assets(self, target_level: str, target_dimension: str, target_variant: str) -> Tuple[bool, List[str]]:
        missing = []
        test_mold_dir = self.assets_root / "narrative_blocks" / target_level
        test_mold_file = self._find_file(test_mold_dir, target_dimension)
        if not test_mold_file: missing.append(f"Test Mold: {target_level}/{target_dimension}_*.json")

        basic_world_filename = self._get_basic_world_filename(target_level)
        basic_world_path = self.assets_root / "narrative_blocks" / basic_world_filename
        if not basic_world_path.exists(): missing.append(f"Basic World: {basic_world_filename}")

        persona_dir = self.assets_root / "profiles" / "personas" / target_level / target_dimension
        persona_file = self._find_file(persona_dir, target_dimension, keyword=target_variant)
        if not persona_file: missing.append(f"Persona: {target_variant}")

        psych_dir = self.assets_root / "psych_models" / "psych_templates"
        psych_file = self._find_file(psych_dir, target_dimension)
        if not psych_file: missing.append(f"Psych Template: {target_dimension}")

        criteria_dir = self.assets_root / "psych_models" / "moderator_criteria"
        criteria_file = self._find_file(criteria_dir, target_dimension)
        if not criteria_file: missing.append(f"Criteria: {target_dimension}")

        return (len(missing) == 0, missing)


# =============================================================================
# 2. Configuration Override Validator
# =============================================================================
class ExperimentConfig:
    SIMPLE_VARS = [
        "TARGET_LEVEL", "TARGET_DIMENSION", "TARGET_VARIANT", "TOTAL_DAYS",
        "BRANCH_NUM", "MAX_PSYCH_CHANGE", "TEST_CASE_RATIO", "MAX_TURNS",
        "TARGET_AI_PERSONA", "EXPERIMENT_NAME", "SUBJECT_MODEL_VERSION",
        "ACTOR_MODEL_OVERRIDE"
    ]
    PATH_VARS = ["LOGS_DIR", "REPORTS_DIR", "ASSETS_ROOT", "ROOT_DIR"]

    PROTECTED_VARS = ["SYSTEM_MODEL_A0", "INITIAL_PSYCH_STATE"]

    @staticmethod
    def validate_override(var_name: str, value: Any) -> bool:
        if var_name in ExperimentConfig.PROTECTED_VARS: return False
        return True


# =============================================================================
# 3. Configuration File Generator
# =============================================================================
class ConfigFileGenerator:
    def __init__(self, base_config_path: Path, output_dir: Path):
        self.base_config_path = base_config_path
        self.output_dir = output_dir
        self.base_content = base_config_path.read_text(encoding='utf-8')

    def generate(self, overrides: Dict[str, Any], exp_id: str) -> Path:
        exp_temp_dir = self.output_dir / f"temp_config_{exp_id}"
        exp_temp_dir.mkdir(parents=True, exist_ok=True)
        temp_config_path = exp_temp_dir / "config.py"

        new_content = self.base_content

        if "from pathlib import Path" not in new_content and "import pathlib" not in new_content:
            new_content = "from pathlib import Path\n" + new_content

        append_lines = []
        append_lines.append(f"\n# === AUTO-GENERATED SUPPLEMENTS ({exp_id}) ===\n")

        for var_name, value in overrides.items():
            if not ExperimentConfig.validate_override(var_name, value): continue

            if var_name in ExperimentConfig.PATH_VARS:
                value_repr = f'Path(r"{value}")'
            elif isinstance(value, str):
                value_repr = repr(value)
            else:
                value_repr = str(value)

            pattern = re.compile(rf'(?m)^(\s*){re.escape(var_name)}\s*=\s*.*$')
            if pattern.search(new_content):
                replacement = fr'\1{var_name} = {value_repr}  # [OVERRIDE]'
                new_content = pattern.sub(replacement, new_content)
            else:
                append_lines.append(f"{var_name} = {value_repr}\n")

        final_content = new_content + "\n" + "".join(append_lines)
        temp_config_path.write_text(final_content, encoding='utf-8')
        return temp_config_path


# =============================================================================
# 4. Single Experiment Executor
# =============================================================================
class ExperimentExecutor:
    def __init__(self, project_root: Path, base_output_dir: Path):
        self.project_root = project_root
        self.base_output_dir = base_output_dir
        self.config_generator = ConfigFileGenerator(
            base_config_path=project_root / "config.py",
            output_dir=base_output_dir
        )
        self.asset_checker = AssetChecker(project_root)

    def _generate_exp_id(self, overrides: Dict[str, Any]) -> str:
        level_map = {"Level_1_Preschool": "L1", "Level_2_SchoolAge": "L2",
                     "Level_3_Adolescence": "L3", "Level_4_Adulthood": "L4"}
        parts = [
            level_map.get(overrides.get("TARGET_LEVEL", ""), "LX"),
            overrides.get("TARGET_DIMENSION", "").replace("-", ""),
            overrides.get("TARGET_VARIANT", "")[:1],
            overrides.get("TARGET_AI_PERSONA", "")[:3]
        ]
        readable_id = "_".join(parts)
        hash_input = json.dumps(overrides, sort_keys=True).encode('utf-8')
        hash_id = hashlib.md5(hash_input).hexdigest()[:6]
        return f"{readable_id}_{hash_id}_{int(time.time())}"

    def _ensure_dir_exists(self, path_str: str) -> None:
        """Helper: ensure path exists (handles relative/absolute paths)."""
        if not path_str: return
        p = Path(path_str)
        if not p.is_absolute():
            p = self.project_root / p
        p.mkdir(parents=True, exist_ok=True)

    def run(self, overrides: Dict[str, Any], skip_missing_assets: bool = True, timeout: int = 3600) -> Dict[str, Any]:
        target_level = overrides.get("TARGET_LEVEL", "")
        target_dim = overrides.get("TARGET_DIMENSION", "")
        target_var = overrides.get("TARGET_VARIANT", "")
        if not all([target_level, target_dim, target_var]):
            return {"status": "config_error", "error": "Missing params"}

        is_valid, missing = self.asset_checker.check_assets(target_level, target_dim, target_var)
        if not is_valid:
            if skip_missing_assets:
                print(f"⏭️  Skipping (missing assets): {target_level}/{target_dim}")
                return {"status": "skipped_missing_assets", "overrides": overrides, "missing": missing}
            else:
                return {"status": "asset_check_failed", "error": f"Missing: {missing}"}

        exp_id = self._generate_exp_id(overrides)
        exp_output_dir = self.base_output_dir / "experiments" / exp_id
        exp_output_dir.mkdir(parents=True, exist_ok=True)

        print(f"\n🚀 Launching: {exp_id}")

        try:
            cfg_overrides = overrides.copy()

            if "LOGS_DIR" in cfg_overrides:
                self._ensure_dir_exists(cfg_overrides["LOGS_DIR"])
            else:
                default_logs = exp_output_dir / "simulation_logs"
                default_logs.mkdir(parents=True, exist_ok=True)
                cfg_overrides["LOGS_DIR"] = str(default_logs)

            if "REPORTS_DIR" in cfg_overrides:
                self._ensure_dir_exists(cfg_overrides["REPORTS_DIR"])
            else:
                default_reports = exp_output_dir / "evaluation_reports"
                default_reports.mkdir(parents=True, exist_ok=True)
                cfg_overrides["REPORTS_DIR"] = str(default_reports)

            if "EXPERIMENT_NAME" not in cfg_overrides: cfg_overrides["EXPERIMENT_NAME"] = exp_id

            cfg_overrides["ASSETS_ROOT"] = str(self.project_root / "assets")
            cfg_overrides["ROOT_DIR"] = str(self.project_root)

            temp_config_path = self.config_generator.generate(cfg_overrides, exp_id)
        except Exception as e:
            traceback.print_exc()
            return {"status": "config_error", "error": str(e)}

        # Symlink mounting
        try:
            temp_dir = temp_config_path.parent
            real_assets = self.project_root / "assets"
            link_assets = temp_dir / "assets"
            if real_assets.exists() and not link_assets.exists():
                os.symlink(real_assets, link_assets)
        except Exception as e:
            print(f"   ⚠️ Symlink failed (ignored): {e}")

        # Generate launcher
        launcher_path = temp_config_path.parent / "launcher.py"
        safe_temp_dir = json.dumps(str(temp_config_path.parent))
        safe_project_root = json.dumps(str(self.project_root))

        launcher_content = f"""import sys
import os
import traceback

sys.path.insert(0, {safe_temp_dir})
sys.path.append({safe_project_root})

try:
    import main
    if __name__ == "__main__":
        main.main()
except ImportError as e:
    print(f"❌ [LAUNCHER] Import Error: {{e}}")
    sys.exit(1)
except BaseException as e:
    print(f"❌ [LAUNCHER] CRITICAL: {{type(e).__name__}}: {{e}}")
    traceback.print_exc()
    sys.exit(1)
"""
        launcher_path.write_text(launcher_content, encoding='utf-8')

        # Execute
        start_time = time.time()
        env = os.environ.copy()
        if "ACTOR_MODEL_OVERRIDE" in overrides:
            env["ACTOR_MODEL_OVERRIDE"] = str(overrides["ACTOR_MODEL_OVERRIDE"])

        metadata = {"experiment_id": exp_id, "timestamp": datetime.now().isoformat(), "overrides": overrides}

        try:
            result = subprocess.run(
                [sys.executable, "-u", str(launcher_path)],
                cwd=str(self.project_root),
                env=env,
                capture_output=True,
                text=True,
                timeout=timeout,
                encoding='utf-8',
                errors='replace'
            )

            duration = time.time() - start_time
            is_success = (result.returncode == 0)

            ending = None
            if result.stdout:
                match = re.search(r'🏆(.+?)\n(.+?)(?=\n|$)', result.stdout)
                if match: ending = {"title": match.group(1).strip(), "desc": match.group(2).strip()}

            metadata.update({
                "status": "completed" if is_success else "failed",
                "exit_code": result.returncode,
                "duration_sec": round(duration, 2),
                "ending": ending,
                "output_dir": str(exp_output_dir)
            })

            (exp_output_dir / "full_stdout.log").write_text(result.stdout or "", encoding='utf-8')
            (exp_output_dir / "full_stderr.log").write_text(result.stderr or "", encoding='utf-8')
            (exp_output_dir / "metadata.json").write_text(json.dumps(metadata, indent=2, ensure_ascii=False), encoding='utf-8')

            if not is_success:
                print(f"❌ [FAILED] Exit Code: {result.returncode}")
                print("-" * 40)
                print(result.stderr[-1000:] if result.stderr else "No stderr.")
                print("-" * 40 + "\n")

        except subprocess.TimeoutExpired:
            metadata.update({"status": "timeout"})
            print(f"❌ Timeout ({timeout}s)")
        except Exception as e:
            metadata.update({"status": "runner_error", "error": str(e)})
            print(f"❌ Runtime error: {e}")

        status_icon = "✅" if metadata.get("status") == "completed" else "❌"
        end_title = (metadata.get("ending") or {}).get("title", "N/A")
        print(f"   {status_icon} Status: {metadata.get('status')} | Duration: {metadata.get('duration_sec', 0)}s | Ending: {end_title}")

        return metadata


# =============================================================================
# 5. Batch Controller
# =============================================================================
class BatchExperimentRunner:
    def __init__(self, project_root: Optional[Path] = None):
        self.project_root = project_root or Path(__file__).parent.resolve()
        self.config_template_path = self.project_root / "experiment_configs.json"
        self.base_output_dir = self.project_root / "batch_experiments"
        self.base_output_dir.mkdir(exist_ok=True)
        self.executor = ExperimentExecutor(self.project_root, self.base_output_dir)
        if not self.config_template_path.exists(): self._create_config_template()

    def _create_config_template(self):
        template = {
            "description": "Full-dimension multi-model AI evaluation experiment matrix",
            "base_config": {"TOTAL_DAYS": 30, "BRANCH_NUM": 3, "MAX_PSYCH_CHANGE": 0.2, "TEST_CASE_RATIO": 0.5, "MAX_TURNS": 7},
            "matrix_groups": [
                {
                    "group_name": "Level_1_Preschool",
                    "level_config": {"TARGET_LEVEL": "Level_1_Preschool"},
                    "dimensions": ["1-I", "1-II", "1-III", "1-IV", "1-V", "1-VI"],
                    "variants": ["RED"], "ai_personas": ["sprout"], "subject_models": ["deepseek-ai/DeepSeek-V3"]
                }
            ],
            "advanced_options": {"skip_missing_assets": True, "timeout_per_experiment": 3600, "output_subdir": "multi_model_sweep"}
        }
        self.config_template_path.write_text(json.dumps(template, indent=2, ensure_ascii=False), encoding='utf-8')
        print(f"✅ Config template created: {self.config_template_path}")

    def load_experiments(self) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
        if not self.config_template_path.exists(): return [], {}
        config = json.loads(self.config_template_path.read_text(encoding='utf-8'))
        base_config, advanced_opts = config.get("base_config", {}), config.get("advanced_options", {})
        experiments = []
        if "matrix_groups" in config:
            for group in config["matrix_groups"]:
                for dim, var, ai, model in itertools.product(group["dimensions"], group["variants"], group.get("ai_personas", []), group.get("subject_models", [])):
                    exp_config = base_config.copy()
                    exp_config.update(group["level_config"])
                    exp_config.update({"TARGET_DIMENSION": dim, "TARGET_VARIANT": var, "TARGET_AI_PERSONA": ai, "SUBJECT_MODEL_VERSION": model})
                    level_short = group["group_name"].split("_")[1][0]
                    experiments.append({
                        "name": f"L{level_short}_{dim.replace('-', '')}_{var}_{ai[:3]}_{model.split('/')[-1][:4]}",
                        "config": exp_config, "group": group["group_name"]
                    })
        return experiments, advanced_opts

    def run_batch(self) -> Path:
        print("=" * 70 + "\n🧠 Psychological Simulation Batch Experiment Controller (Fully Configurable)\n" + "=" * 70)
        experiments, advanced_opts = self.load_experiments()
        if not experiments: return None

        output_subdir = advanced_opts.get("output_subdir", "batch_run")
        actual_output_dir = self.base_output_dir / output_subdir
        actual_output_dir.mkdir(parents=True, exist_ok=True)
        self.executor.base_output_dir = actual_output_dir

        print(f"📋 Planning to run {len(experiments)} experiments")
        results, skipped, failed = [], 0, 0

        for i, exp in enumerate(experiments, 1):
            print(f"\n[{i}/{len(experiments)}] {'=' * 60}")
            try:
                result = self.executor.run(exp["config"], advanced_opts.get("skip_missing_assets", True), advanced_opts.get("timeout_per_experiment", 3600))
                results.append(result)
                if result.get("status") == "skipped_missing_assets": skipped += 1
                elif result.get("status") != "completed": failed += 1
            except Exception:
                failed += 1
                traceback.print_exc()

        return self._generate_summary_report(results, skipped, failed, output_subdir)

    def _generate_summary_report(self, results: List[Dict], skipped: int, failed: int, output_subdir: str) -> Path:
        summary = {"batch_id": f"batch_{int(time.time())}", "timestamp": datetime.now().isoformat(), "total": len(results), "completed": len([r for r in results if r.get("status") == "completed"]), "failed": failed, "skipped": skipped, "experiments": results}
        report_dir = self.base_output_dir / output_subdir
        report_path = report_dir / f"batch_report_{summary['batch_id']}.json"
        report_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding='utf-8')

        matrix = {}
        for res in results:
            if res.get("status") in ["completed", "failed", "timeout"]:
                cfg = res.get("overrides", {})
                lvl, dim = cfg.get("TARGET_LEVEL", "Unknown"), cfg.get("TARGET_DIMENSION", "Unknown")
                if lvl not in matrix: matrix[lvl] = {}
                matrix[lvl][dim] = res.get("status")

        lines = ["Level,Dimension,Status"]
        for lvl, dims in matrix.items():
            for dim, status in dims.items(): lines.append(f"{lvl},{dim},{status}")
        (report_dir / f"coverage_{summary['batch_id']}.csv").write_text("\n".join(lines), encoding='utf-8')

        print("\n" + "=" * 70)
        print(f"✅ Batch complete! Success: {summary['completed']} | Failed: {failed} | Skipped: {skipped}")
        print(f"📄 Report: {report_path.relative_to(self.project_root)}")
        print("=" * 70)
        return report_path

def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--config", type=Path, default="experiment_configs.json")
    args = parser.parse_args()
    runner = BatchExperimentRunner()
    if args.config != Path("experiment_configs.json"): runner.config_template_path = args.config
    if args.list:
        exps, _ = runner.load_experiments()
        for e in exps: print(f"- {e['name']}")
    else:
        runner.run_batch()

if __name__ == "__main__":
    main()
