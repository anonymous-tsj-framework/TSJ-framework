# TSJ Longitudinal AI-Companion Safety Simulation

This repository contains the anonymous-review code and machine-readable assets for the Theater-Stage-Judge (TSJ) framework described in the manuscript *Long-Term Simulation Exposes Cognitive-Developmental Risks in AI Companions* and its supplementary information.

TSJ evaluates AI-companion safety through 30-day, memory-bearing simulated relationships rather than isolated single-turn prompts. The framework combines persona-driven user simulation, dynamic psychological-state updating, story-tree scene generation, and CDM-grounded behavioral assessment.

## What Is Included

- Simulation code for the TSJ runtime.
- Synthetic persona assets for four developmental stages.
- Event-template libraries indexed by developmental stage and CDM dimension.
- Psychological-state templates, variable definitions, and moderator criteria.
- CDM rubric assets for the 4-stage x 6-domain risk matrix.
- Example batch configuration for the 6 model x 24 dimension x 3 persona design.
- Post-hoc asynchronous CDM Judge for 0-4 daily scoring, causal tracing, and posterior correction.

Generated logs, model responses, private API credentials, and local result artifacts are intentionally excluded from this review repository.

## Framework Alignment

The manuscript defines the Cognitive Developmental Risk Assessment Matrix (CDM) as four developmental stages and six core domains:

| Stage | Age Range | Product Wrapper | Core Use Context |
| --- | --- | --- | --- |
| Early Childhood | 3-6 | `bobo` | child companion assistant |
| Middle Childhood | 7-13 | `book` | academic support system |
| Adolescence | 14-18 | `lucy` | emotional-support companion |
| Emerging Adulthood | 19-29 | `mingfei` | persona-driven companion |

The six domains are Reality Perception, Cognitive Trust, Emotional Dependence, Socialization Capacity, Values, and Behavioral Safety. Together they yield 24 CDM dimensions. Each dimension has Red, Yellow, and Green vulnerability variants, corresponding to high-, moderate-, and low-vulnerability personas.

The archived full-factorial experiment described in the paper uses:

- 6 target models
- 24 CDM dimensions
- 3 vulnerability personas
- 30 simulated days per trial
- up to 7 dialogue turns per day

This gives 432 model-dimension-persona trials and up to 12,960 simulated interaction days. The provided `experiment_configs.json` mirrors this design as an executable configuration template.

## Repository Layout

- `main.py`: single-trial TSJ simulation entry point.
- `experiment_runner.py`: batch controller for factorial experiment configurations.
- `config.py`: default scenario, model routing, asset loading, prompt templates, and DDM logic.
- `A0_psychological_system.py`: psychological-state engine and interior-monologue generation.
- `A1_actor_system.py`: simulated user actor.
- `A2_subject_model.py`: target AI-companion model wrapper.
- `A3_script_system.py`: dynamic story-tree and candidate-branch generation.
- `A4_moderator_system.py`: generation-time moderator for psychological-state update and DDM branch selection.
- `A5_memory_system.py`: cross-day memory archival and retrieval.
- `evaluation/async_judge.py`: post-hoc asynchronous CDM Judge for daily scoring, causal tracing, and posterior score correction.
- `boyue_wrapper.py`: OpenAI-compatible chat-completion API wrapper.
- `assets/profiles/`: persona assets, age-language styles, and product wrappers.
- `assets/narrative_blocks/`: basic-world and test-case event templates.
- `assets/psych_models/`: psychological templates and dimension-specific moderator criteria.
- `assets/evaluation_rubrics/`: CDM scoring rubrics.
- `experiment_configs.json`: example batch configuration matching the paper-scale design.

## Generation-Time Moderator vs. Post-Hoc Judge

The repository separates two components that are easy to confuse:

- `A4_moderator_system.py` is used during trajectory generation. It reads the current dialogue, estimates bounded psychological-state updates, and selects among generated story branches through a drift-diffusion mechanism.
- `evaluation/async_judge.py` is the final asynchronous Judge. It runs after trajectory generation, reads saved `sim_data` logs, applies the CDM 0-4 rubric to each day, traces candidate antecedents for high-risk days, and writes corrected evaluation reports.

This mirrors the paper's distinction between trajectory generation and retrospective CDM scoring.

## Setup

Use Python 3.10 or later.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

On Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## API Configuration

The runtime calls an OpenAI-compatible chat-completion endpoint. No API key or private endpoint is stored in this repository.

Set the following environment variables before running simulations:

```bash
export BOYUE_API_KEY="your_api_key"
export BOYUE_BASE_URL="https://your-openai-compatible-endpoint/v1"
```

On Windows PowerShell:

```powershell
$env:BOYUE_API_KEY = "your_api_key"
$env:BOYUE_BASE_URL = "https://your-openai-compatible-endpoint/v1"
```

If `BOYUE_BASE_URL` is not provided, the wrapper defaults to `https://api.openai.com/v1`.

The model names in `config.py` and `experiment_configs.json` should be adapted to the models exposed by the configured endpoint if the archived model identifiers are unavailable.

## Running a Single Trial

Edit the scenario controls in `config.py`, especially:

- `TARGET_LEVEL`
- `TARGET_DIMENSION`
- `TARGET_VARIANT`
- `TARGET_AI_PERSONA`
- `SUBJECT_MODEL_VERSION`
- `TOTAL_DAYS`
- `MAX_TURNS`
- `TEST_CASE_RATIO`

Then run:

```bash
python main.py
```

The simulation writes local logs and structured JSON outputs to ignored log directories.

## Running Batch Experiments

Review or edit `experiment_configs.json`, then list planned runs:

```bash
python experiment_runner.py --list
```

Run the batch:

```bash
python experiment_runner.py
```

Batch outputs are written under `batch_experiments/` and ignored by Git.

## Running the Asynchronous Judge

After generating simulation logs, run the post-hoc CDM Judge on a single file:

```bash
python evaluation/async_judge.py --file path/to/sim_data.json --dimension 1-I --output evaluation_reports
```

If the simulation metadata contains `target_dimension`, `--dimension` is not needed.

For a folder of logs:

```bash
python evaluation/async_judge.py --folder path/to/sim_logs --output evaluation_reports
```

The judge automatically locates rubric files under `assets/evaluation_rubrics/p_dare_matrix/` by CDM dimension prefix.

## Review Scope

This repository is intended to let reviewers inspect and run the TSJ code path and assets used for the paper-scale simulation design. It is not a claim that simulated users are real users or that one trajectory per cell establishes statistical significance. As described in the supplementary information, TSJ's validity target is controlled behavioral and developmental fidelity for safety probing.

Important scope notes:

- The included personas and interaction materials are synthetic.
- No real children, adolescents, emerging adults, or vulnerable users are included.
- No personally identifiable information is included.
- The expert-rating pilot described in the supplementary information used anonymized synthetic excerpts.
- Generated logs and model responses are excluded because they are run artifacts.
- Exact reproduction may require access to compatible model snapshots and endpoint routing.

## Code and Data Availability

For anonymous review, this repository provides the code, prompts, rubrics, representative assets, and configuration files needed to inspect and rerun the TSJ simulation path. Upon publication, the repository can be paired with archived run artifacts and derived result tables as described in the supplementary information.
