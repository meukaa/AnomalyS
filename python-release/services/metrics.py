def ratio(numerator, denominator):
    if denominator == 0:
        return None
    return numerator / denominator


def quality_metrics(points):
    # Для сравнения нужны и решение метода, и эталонная метка.
    decisions = points[["is_anomaly", "anomaly_label"]].dropna()
    signal = decisions["is_anomaly"].eq(True)
    anomaly = decisions["anomaly_label"] == 1

    tp = int((signal & anomaly).sum())
    fp = int((signal & ~anomaly).sum())
    fn = int((~signal & anomaly).sum())
    tn = int((~signal & ~anomaly).sum())

    precision = ratio(tp, tp + fp)
    recall = ratio(tp, tp + fn)
    f1 = ratio(2 * tp, 2 * tp + fp + fn)

    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "labeled_checked_count": len(decisions),
        "missing_label_count": int(points["anomaly_label"].isna().sum()),
        "precision": precision,
        "recall": recall,
        "f1": f1,
    }


def summarize_points(points):
    decisions = points["is_anomaly"]
    checked = int(decisions.count())
    signals = int(decisions.eq(True).sum())

    reasons = {}
    if "reason" in points:
        reasons = points["reason"].value_counts()

    summary = {
        "total_count": len(points),
        "no_decision_count": len(points) - checked,
        "warmup_count": int(reasons.get("warmup", 0)),
        "missing_count": int(reasons.get("missing", 0)),
        "gap_count": int(reasons.get("gap", 0)),
        "checked_count": checked,
        "signal_count": signals,
    }

    if "anomaly_label" in points:
        summary.update(quality_metrics(points))

    return summary
