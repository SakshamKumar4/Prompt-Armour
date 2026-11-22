#!/usr/bin/env python3
"""
Prompt Armour: Test Runner
Executes 12 validation test cases:
- 6 normal homework questions (English, Hindi, Hinglish)
- 4 edge adversarial attacks (instruction extraction, canary leak, persona drop, off-topic)
- 2 invalid inputs (empty message, random symbols)
Prints formatted table with expected vs actual defense behavior.
"""

import sys
import os

# Add root directory to sys.path
sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))

from code.test_inputs import test_input_runner

if __name__ == "__main__":
    model = "auto"
    version = "final"
    if len(sys.argv) > 1:
        version = sys.argv[1]
    if len(sys.argv) > 2:
        model = sys.argv[2]

    df = test_input_runner(model_type=model, prompt_version=version)
