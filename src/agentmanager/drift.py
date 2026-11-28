from .models import AuditRecord, ValidationStatus


def evaluate_drift(audit: AuditRecord, validation_status: ValidationStatus = "NOT_RUN") -> dict:
    # 机器可以确定地发现文件越界，但不能仅凭文件路径确定业务意图错误。跨模块改动可能是合理实现，单文件改动也可能完全改变业务语义。
    violations = sorted(path for path, matched in audit.glob_matches.items() if not matched)
    top_levels = {path.split("/", 1)[0] if "/" in path else "(root)" for path in audit.changed_files}
    extensions = {path.rsplit(".", 1)[-1].lower() if "." in path.rsplit("/", 1)[-1] else "(none)" for path in audit.changed_files}
    structural = len(top_levels) > 1 or len(extensions) > 1
    return {
        "scope_drift": bool(violations),
        "scope_violation_files": violations,
        "validation_status": validation_status,
        "structural_drift": structural,
        "confidence": "heuristic" if structural else None,
        "intent_review_required": structural,
    }
