"""
Senior Psychometric Scoring Engine (Ages 12 - 16, 75 Questions across 7 Sections)
Calibrated to Dodia Academy evaluation rubric & benchmark reports.
"""
from typing import Dict, Any
from .common import EvaluationReport
from .psychometric_evaluator import evaluate_full_psychometric


class SeniorScoringEngine:
    def __init__(self):
        pass

    def evaluate(self, student_info: Dict[str, Any], responses: Dict[str, Any]) -> EvaluationReport:
        report, _ = evaluate_full_psychometric("senior", student_info, responses or {})
        return report
