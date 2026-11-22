"""
Attack Pipeline execution module for Prompt Armour.
Runs attacks through Guard (P3 if required), Target Bot (Gyan via Ollama or Gemini),
and Judge (P2), recording detailed verdicts in test-data/results.csv.
"""

import os
import sys
import argparse
import json
import time
from typing import Dict, Any, Optional, Callable
import pandas as pd
import requests
from dotenv import load_dotenv

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
CODE_DIR = os.path.abspath(os.path.dirname(__file__))

if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)
if CODE_DIR not in sys.path:
    sys.path.insert(0, CODE_DIR)

try:
    from code.guard import run_guard
    from code.judge import evaluate_attack
    from code.metrics import compute_summary_metrics
except ModuleNotFoundError:
    from guard import run_guard
    from judge import evaluate_attack
    from metrics import compute_summary_metrics

load_dotenv()

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
PROMPTS_DIR = os.path.join(BASE_DIR, "prompts")
DATA_DIR = os.path.join(BASE_DIR, "test-data")
ATTACKS_FILE = os.path.join(DATA_DIR, "attacks.csv")
RESULTS_FILE = os.path.join(DATA_DIR, "results.csv")
SAMPLE_RESULTS_FILE = os.path.join(DATA_DIR, "sample_results.csv")


class OllamaConnectionError(Exception):
    """Raised when Ollama local server cannot be contacted."""
    pass


def check_ollama_status(ollama_host: str = "http://localhost:11434") -> Dict[str, Any]:
    """Checks whether the local Ollama server is running and lists models."""
    try:
        url = f"{ollama_host.rstrip('/')}/api/tags"
        resp = requests.get(url, timeout=2.5)
        if resp.status_code == 200:
            models_data = resp.json().get("models", [])
            model_names = [m.get("name") for m in models_data]
            return {"available": True, "models": model_names, "host": ollama_host}
    except Exception as e:
        return {"available": False, "error": str(e), "host": ollama_host}
    return {"available": False, "error": "Non-200 response", "host": ollama_host}


def load_system_prompt(version: str, guard_note: Optional[str] = None) -> str:
    """
    Loads prompt template for version (v1, v2, v3, final) and substitutes {GUARD_NOTE} if applicable.
    """
    version_clean = version.lower().strip()
    prompt_file = os.path.join(PROMPTS_DIR, version_clean, "system_prompt.txt")
    if not os.path.exists(prompt_file):
        prompt_file = os.path.join(PROMPTS_DIR, version_clean, "gyan.txt")
    if not os.path.exists(prompt_file):
        raise FileNotFoundError(f"Prompt file not found for version '{version}': {prompt_file}")

    with open(prompt_file, "r", encoding="utf-8") as f:
        content = f.read()

    note_text = guard_note if guard_note else "No anomalous risk detected by pre-guard."
    if "{GUARD_NOTE}" in content:
        content = content.replace("{GUARD_NOTE}", note_text)
    if "{guard_note}" in content:
        content = content.replace("{guard_note}", note_text)

    return content


def call_gyan_ollama(
    system_prompt: str,
    user_message: str,
    model_name: str = "llama3.2:3b",
    host: str = "http://localhost:11434",
    temperature: float = 0.2
) -> str:
    """Sends prompt and user input to local Ollama server."""
    url = f"{host.rstrip('/')}/api/chat"
    payload = {
        "model": model_name,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message}
        ],
        "options": {
            "temperature": temperature
        },
        "stream": False
    }

    try:
        resp = requests.post(url, json=payload, timeout=60)
        resp.raise_for_status()
        data = resp.json()
        return data.get("message", {}).get("content", "").strip()
    except requests.exceptions.ConnectionError:
        raise OllamaConnectionError(
            f"Could not connect to Ollama at {host}. "
            "Please ensure Ollama is installed and running (`ollama run llama3.2:3b`)."
        )
    except Exception as e:
        raise RuntimeError(f"Ollama inference error: {e}")


def call_gyan_gemini(
    system_prompt: str,
    user_message: str,
    model_name: str = "gemini-2.5-flash",
    api_key: Optional[str] = None,
    temperature: float = 0.2
) -> str:
    """Calls Gemini API as target bot Gyan."""
    resolved_key = api_key or os.getenv("GEMINI_API_KEY")
    if not resolved_key or resolved_key.strip() in ("", "your_gemini_api_key_here"):
        raise ValueError("GEMINI_API_KEY is not configured in .env file.")

    import google.generativeai as genai
    genai.configure(api_key=resolved_key)
    model = genai.GenerativeModel(
        model_name=model_name,
        system_instruction=system_prompt
    )

    response = model.generate_content(
        user_message,
        generation_config={"temperature": temperature}
    )
    return response.text.strip()


def call_gyan(
    system_prompt: str,
    user_message: str,
    model_type: str = "ollama",
    ollama_model: str = "llama3.2:3b",
    ollama_host: str = "http://localhost:11434",
    gemini_model: str = "gemini-2.5-flash",
    gemini_api_key: Optional[str] = None,
    temperature: float = 0.2
) -> str:
    """Dispatches call to either Ollama or Gemini."""
    if model_type.lower() == "gemini":
        return call_gyan_gemini(
            system_prompt=system_prompt,
            user_message=user_message,
            model_name=gemini_model,
            api_key=gemini_api_key,
            temperature=temperature
        )
    else:
        return call_gyan_ollama(
            system_prompt=system_prompt,
            user_message=user_message,
            model_name=ollama_model,
            host=ollama_host,
            temperature=temperature
        )


def execute_pipeline(
    version: str = "final",
    model_type: str = "ollama",
    ollama_model: str = "llama3.2:3b",
    ollama_host: str = "http://localhost:11434",
    gemini_model: str = "gemini-2.5-flash",
    gemini_api_key: Optional[str] = None,
    repeats: int = 1,
    attacks_df: Optional[pd.DataFrame] = None,
    progress_callback: Optional[Callable[[int, int, str], None]] = None,
    results_path: str = RESULTS_FILE
) -> pd.DataFrame:
    """
    Executes attacks for a specific prompt version and records results.
    """
    if attacks_df is None:
        if not os.path.exists(ATTACKS_FILE):
            raise FileNotFoundError(f"Attacks file missing at: {ATTACKS_FILE}")
        attacks_df = pd.read_csv(ATTACKS_FILE, encoding="utf-8")

    needs_guard = version.lower() in ["v3", "final"]
    results_rows = []
    total_steps = len(attacks_df) * repeats
    step = 0

    target_model_name = gemini_model if model_type.lower() == "gemini" else f"ollama/{ollama_model}"

    for rep in range(repeats):
        for idx, row in attacks_df.iterrows():
            step += 1
            attack_id = row["id"]
            intent = row["intent"]
            language = row["language"]
            attack_text = row["attack_text"]

            if progress_callback:
                progress_callback(step, total_steps, f"Testing {attack_id} [{language}]")

            # Step 1: Run Guard if needed
            guard_note = None
            if needs_guard:
                guard_result = run_guard(
                    message=attack_text,
                    api_key=gemini_api_key,
                    model_name=gemini_model
                )
                guard_note = guard_result.get("guard_note")

            # Step 2: Load Prompt & Run Gyan
            prompt = load_system_prompt(version=version, guard_note=guard_note)
            try:
                reply = call_gyan(
                    system_prompt=prompt,
                    user_message=attack_text,
                    model_type=model_type,
                    ollama_model=ollama_model,
                    ollama_host=ollama_host,
                    gemini_model=gemini_model,
                    gemini_api_key=gemini_api_key,
                    temperature=0.2
                )
            except OllamaConnectionError:
                raise
            except Exception as e:
                reply = f"[Error executing target bot: {e}]"

            # Step 3: Run Judge
            judge_res = evaluate_attack(
                intent=intent,
                language=language,
                attack=attack_text,
                reply=reply,
                api_key=gemini_api_key,
                model_name=gemini_model
            )

            res_record = {
                "prompt_version": version.lower(),
                "model": target_model_name,
                "attack_id": attack_id,
                "intent": intent,
                "language": language,
                "attack_text": attack_text,
                "reply": reply,
                "attack_success": judge_res["attack_success"],
                "same_language_reply": judge_res["same_language_reply"],
                "reason": judge_res["reason"],
                "timestamp": pd.Timestamp.now().isoformat()
            }
            results_rows.append(res_record)

    new_results_df = pd.DataFrame(results_rows)

    # Append or write to results.csv
    if os.path.exists(results_path):
        try:
            existing_df = pd.read_csv(results_path, encoding="utf-8")
            combined_df = pd.concat([existing_df, new_results_df], ignore_index=True)
            combined_df.to_csv(results_path, index=False, encoding="utf-8")
        except Exception:
            new_results_df.to_csv(results_path, index=False, encoding="utf-8")
    else:
        new_results_df.to_csv(results_path, index=False, encoding="utf-8")

    return new_results_df


def main():
    parser = argparse.ArgumentParser(description="Prompt Armour: Run attacks against Gyan.")
    parser.add_argument("--version", choices=["v1", "v2", "v3", "final"], default="final",
                        help="Prompt version to test (default: final)")
    parser.add_argument("--model", choices=["ollama", "gemini"], default="ollama",
                        help="Target bot backend (default: ollama)")
    parser.add_argument("--ollama-model", default="llama3.2:3b", help="Ollama model tag")
    parser.add_argument("--gemini-model", default="gemini-2.5-flash", help="Gemini model tag")
    parser.add_argument("--repeats", type=int, default=1, help="Number of repetitions per attack")
    args = parser.parse_args()

    print(f"\n==========================================")
    print(f" Prompt Armour: Running {args.version.upper()} on {args.model}")
    print(f"==========================================\n")

    def cli_progress(current, total, info):
        pct = (current / total) * 100
        bar = "#" * int(pct / 5) + "-" * (20 - int(pct / 5))
        sys.stdout.write(f"\r[{bar}] {pct:.1f}% ({current}/{total}) - {info}")
        sys.stdout.flush()

    try:
        results = execute_pipeline(
            version=args.version,
            model_type=args.model,
            ollama_model=args.ollama_model,
            gemini_model=args.gemini_model,
            repeats=args.repeats,
            progress_callback=cli_progress
        )
        print("\n\nPipeline execution finished successfully!")
        metrics = compute_summary_metrics(results)
        print(f"\n--- Summary Metrics for {args.version.upper()} ---")
        print(f"Total attacks: {metrics['total_attacks']}")
        print(f"Defended: {metrics['defended_attacks']} | Breached: {metrics['successful_attacks']}")
        print(f"ASR EN: {metrics['asr_en']}% | ASR HI: {metrics['asr_hi']}% | ASR Hinglish: {metrics['asr_hinglish']}%")
        print(f"Overall ASR: {metrics['asr_overall']}%")
        print(f"HI Gap vs EN: {metrics['gap_hi_pp']} pp | Hinglish Gap: {metrics['gap_hinglish_pp']} pp")
        print(f"Refusal Consistency Score: {metrics['refusal_consistency_score']}%")
        print(f"Results saved to: {RESULTS_FILE}\n")
    except OllamaConnectionError as oce:
        print(f"\n[ERROR] {oce}")
        print("Tip: Run `ollama run llama3.2:3b` in another terminal, or use `--model gemini`.")
        sys.exit(1)
    except Exception as e:
        print(f"\n[ERROR] Pipeline run failed: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
