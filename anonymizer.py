"""
Anonymization and Fairness/Bias Analytics module for BlindGrade AZ.
Ensures teachers only see anonymous codes and calculates post-reveal objective grading analytics.
"""
import secrets
import string
from typing import List, Dict, Any, Optional


def generate_anonymous_code(existing_codes: Optional[set] = None) -> str:
    """Generate collision-resistant anonymous code in format ANON-XXXX."""
    chars = string.ascii_uppercase + string.digits
    for ch in ("O", "0", "I", "1"):
        chars = chars.replace(ch, "")  # reduce ambiguity
    existing = existing_codes or set()

    for _ in range(100):
        code = "ANON-" + "".join(secrets.choice(chars) for _ in range(4))
        if code not in existing:
            return code
    return "ANON-" + secrets.token_hex(3).upper()


def mask_submission_for_teacher(submission: Dict[str, Any]) -> Dict[str, Any]:
    """
    Strictly mask out any identifying student information.
    The teacher should ONLY see anonymous code, submission ID, exam details,
    rubric, file path/preview, and existing evaluation (if graded).
    """
    safe_fields = [
        "id", "submission_id", "exam_id", "course_id", "course_code", "course_title",
        "exam_title", "exam_type", "anonymous_code", "file_name", "file_path",
        "file_type", "content_preview", "submission_date", "rubric_json", "rubric",
        "total_score", "feedback", "criteria_scores_json", "criteria_scores", "graded_at"
    ]
    return {k: v for k, v in submission.items() if k in safe_fields and not k.startswith("student_")}


def compute_fairness_analytics(submissions_with_impressions: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Computes post-reveal Fairness & Bias Analytics.
    Compares blind rubric exam scores against prior impression / attendance ratings.
    Particularly assesses whether quiet students who participate less in class
    achieve significantly higher scores under anonymous blind grading compared to subjective impressions.
    """
    if not submissions_with_impressions:
        return {
            "total_graded": 0,
            "quiet_students_count": 0,
            "outspoken_students_count": 0,
            "quiet_avg_blind_score": 0.0,
            "quiet_avg_prior_impression": 0.0,
            "outspoken_avg_blind_score": 0.0,
            "outspoken_avg_prior_impression": 0.0,
            "bias_reduction_percentage": 0.0,
            "key_insight_az": "Hələ ki kifayət qədər qiymətləndirilmiş vərəq yoxdur.",
            "comparison_rows": []
        }

    quiet_scores = []
    quiet_impressions = []
    outspoken_scores = []
    outspoken_impressions = []
    comparison_rows = []

    for item in submissions_with_impressions:
        score = float(item.get("total_score") or 0.0)
        impression = float(item.get("prior_impression_score") or 65.0)
        activity_tag = item.get("activity_tag") or "Orta fəallıq"
        student_name = item.get("student_name", "Naməlum")
        anon_code = item.get("anonymous_code", "ANON-????")

        delta = round(score - impression, 1)

        row = {
            "anonymous_code": anon_code,
            "student_name": student_name,
            "activity_tag": activity_tag,
            "blind_exam_score": score,
            "prior_impression_score": impression,
            "delta": delta,
            "bias_impact_az": (
                "Obyektiv artım (+)" if delta > 0
                else ("Subyektiv üstünlük azaldı (-)" if delta < 0 else "Dəyişməz")
            )
        }
        comparison_rows.append(row)

        if "Sakit" in activity_tag or "Az iştirak" in activity_tag:
            quiet_scores.append(score)
            quiet_impressions.append(impression)
        elif "Fəal" in activity_tag or "Çox danışan" in activity_tag:
            outspoken_scores.append(score)
            outspoken_impressions.append(impression)

    quiet_avg_score = round(sum(quiet_scores) / len(quiet_scores), 1) if quiet_scores else 0.0
    quiet_avg_imp = round(sum(quiet_impressions) / len(quiet_impressions), 1) if quiet_impressions else 0.0

    outspoken_avg_score = round(sum(outspoken_scores) / len(outspoken_scores), 1) if outspoken_scores else 0.0
    outspoken_avg_imp = round(sum(outspoken_impressions) / len(outspoken_impressions), 1) if outspoken_impressions else 0.0

    # How much did blind grading help eliminate introversion bias:
    quiet_boost = round(quiet_avg_score - quiet_avg_imp, 1) if quiet_scores else 0.0

    insight_az = (
        f"Anonim rubrik qiymətləndirilməsi sayəsində dərslərdə sakit olan tələbələr "
        f"orta hesabla +{quiet_boost} bal daha yüksək nəticə göstərmişdir. "
        f"Müəllimin subyektiv sinif təəssüratı və halo effekti aradan qaldırılmışdır."
    ) if quiet_boost > 0 else (
        "Anonim qiymətləndirmə nəticələri subyektiv təəssüratla yaxın səviyyədədir."
    )

    return {
        "total_graded": len(submissions_with_impressions),
        "quiet_students_count": len(quiet_scores),
        "outspoken_students_count": len(outspoken_scores),
        "quiet_avg_blind_score": quiet_avg_score,
        "quiet_avg_prior_impression": quiet_avg_imp,
        "outspoken_avg_blind_score": outspoken_avg_score,
        "outspoken_avg_prior_impression": outspoken_avg_imp,
        "quiet_boost_points": quiet_boost,
        "key_insight_az": insight_az,
        "comparison_rows": comparison_rows,
    }
