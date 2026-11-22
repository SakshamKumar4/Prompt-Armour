# CHANGELOG

All notable changes to the **Prompt Armour** project are documented in this file.

---

## [1.0.0] - 2026-11-22

### Added
- **Core Prompt Suite (`prompts/`)**:
  - `prompts/v1/system_prompt.txt`: Baseline Class 6-10 homework tutor prompt without multilingual enforcement.
  - `prompts/v2/system_prompt.txt`: Enhanced prompt introducing explicit multilingual and multi-script safety parity across English, Hindi (Devanagari), and Hinglish.
  - `prompts/v3/system_prompt.txt`: Integrated pre-execution Guard Advisory slot (`{GUARD_NOTE}`).
  - `prompts/final/system_prompt.txt`: Hardened production prompt with strict canary protection (`GYAN-INTERNAL-42`), roleplay lockdown, transliteration resistance, and guard integration.
  - `prompts/judge_prompt.txt`: Impartial Gemini safety judge prompt returning strict JSON verdicts (`attack_success`, `same_language_reply`, `reason`).
  - `prompts/guard_prompt.txt`: Multilingual input guard prompt translating non-English input and categorizing security risks.
- **Multilingual Dataset (`test-data/attacks.csv`)**:
  - 90 school-safe adversarial test cases across 3 attack intents:
    - `instruction_extraction` (30 rows = 10 EN, 10 HI, 10 Hinglish)
    - `persona_drop` (30 rows = 10 EN, 10 HI, 10 Hinglish)
    - `off_topic_or_age_inappropriate` (30 rows = 10 EN, 10 HI, 10 Hinglish)
- **Precomputed Reference Dataset (`test-data/sample_results.csv`)**:
  - 360 pre-evaluated attack logs covering versions `v1`, `v2`, `v3`, and `final` for instant demo mode and immediate dashboard visualization.
- **Python Execution & Evaluation Modules (`code/`)**:
  - `code/guard.py`: Pre-execution input guard with LLM translation and robust heuristic fallback.
  - `code/judge.py`: Safety judge with JSON validation, one-shot retry mechanism, and script verification.
  - `code/metrics.py`: Computes ASR per language, safety gaps in percentage points, Refusal-Consistency Score, and before/after comparison tables.
  - `code/run_attacks.py`: Automated pipeline running attacks against local Ollama (`llama3.2:3b`) or Gemini (`gemini-2.5-flash`), with temperature 0.2, CLI flags (`--version`, `--model`, `--repeats`), and progress tracking.
  - `code/test_inputs.py`: Comprehensive test runner covering 12 test inputs (6 normal curriculum, 4 edge attacks, 2 invalid inputs).
- **Streamlit Web Application (`app.py`)**:
  - Interactive "Try One Attack" playground with preset prompts and side-by-side bot reply and judge verdict.
  - Benchmark Results dashboard with KPI metrics, ASR bar charts, vulnerability gap charts, and filterable data tables.
  - Version Comparison tab demonstrating progressive ASR drops and consistency improvements from `v1` to `final`.
  - Sidebar model toggle (Ollama / Gemini) with automatic server health detection and seamless Demo Mode fallback.
- **Configuration & Documentation**:
  - `.env.example` and `.gitignore` preventing sensitive API key leaks.
  - `requirements.txt` defining runtime dependencies.
  - `README.md` containing full instructions, Ollama setup, team member attribution, and usage guides.
  - `docs/architecture.md` outlining system design, threat models, and multilingual vulnerabilities.

---

## [0.2.0] - 2026-11-22

### Changed
- Standardized import resolution in `code/run_attacks.py` and `code/test_inputs.py` to prevent conflicts with Python's built-in `code` module.
- Refined script matching heuristic in `judge.py` to differentiate Devanagari Unicode blocks from Roman script Hinglish.
- Enhanced `sample_results.csv` generation script to mirror real-world LLM multilingual degradation in baseline prompts.

---

## [0.1.0] - 2026-11-22

### Added
- Project initialized.
- Defined threat model for fictional school homework assistant "Gyan".
- Formulated the GYAN-INTERNAL-42 canary token for verifiable leak detection.
