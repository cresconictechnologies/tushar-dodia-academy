"""
Junior Psychometric Scoring Engine (Ages 4 - 11, 79 Questions across 6 Sections)
Calibrated to Dodia Academy foundational evaluation rubric.
"""
from typing import Dict, Any
from .common import EvaluationReport
from .psychometric_evaluator import evaluate_full_psychometric


class JuniorScoringEngine:
    def __init__(self):
        pass

    def evaluate(self, student_info: Dict[str, Any], responses: Dict[str, Any]) -> EvaluationReport:
        report, _ = evaluate_full_psychometric("junior", student_info, responses or {})
        return report
