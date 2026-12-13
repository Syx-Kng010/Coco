import math
import re
import unicodedata


def percentile(values, quantile):
    if not values:
        return None
    data = sorted(values)
    position = (len(data) - 1) * quantile
    low, high = math.floor(position), math.ceil(position)
    return data[low] + (data[high] - data[low]) * (position - low)


def word_error_rate(reference: str, hypothesis: str) -> float:
    def words(value):
        value = unicodedata.normalize("NFC", value.lower())
        return re.findall(r"\w+", value)
    ref, hyp = words(reference), words(hypothesis)
    previous = list(range(len(hyp) + 1))
    for i, word in enumerate(ref, 1):
        row = [i]
        for j, candidate in enumerate(hyp, 1):
            row.append(min(row[-1] + 1, previous[j] + 1,
                           previous[j - 1] + (word != candidate)))
        previous = row
    return previous[-1] / max(1, len(ref))


def summarize(rows):
    def rate(key, group=None):
        selected = [r for r in rows if group is None or r["group"] == group]
        return sum(bool(r.get(key)) for r in selected) / len(selected) if selected else None
    completed = [r["latency_ms"] for r in rows if r.get("json_valid")]
    all_times = [r["latency_ms"] for r in rows]
    resources = [r["resources"] for r in rows]
    speed = [r["decode_tokens_per_second"] for r in rows if r.get("decode_tokens_per_second") is not None]
    audio_rows = [r for r in rows if "stt_wer" in r]
    return {"count": len(rows), "json_validity": rate("json_valid"),
            "schema_validity": rate("schema_valid"), "business_validity": rate("business_valid"),
            "intent_accuracy": rate("intent_correct"), "exact_command_accuracy": rate("command_correct"),
            "task_accuracy": rate("task_correct"), "direction_accuracy": rate("task_correct", "direction"),
            "unsupported_rejection": rate("task_correct", "unsupported"),
            "latency_ms": {"p50": percentile(all_times, .5), "p95": percentile(all_times, .95)},
            "valid_json_latency_ms": {"p50": percentile(completed, .5), "p95": percentile(completed, .95)},
            "sampled_peak_rss_mib": max((r["sampled_peak_rss_mib"] for r in resources), default=None),
            "decode_tokens_per_second_p50": percentile(speed, .5),
            "errors": sum(bool(r.get("error")) for r in rows),
            "audio": {"count": len(audio_rows),
                      "mean_wer": sum(r["stt_wer"] for r in audio_rows) / len(audio_rows) if audio_rows else None,
                      "stt_latency_ms_p50": percentile([r["node_timings_ms"]["input"] for r in audio_rows], .5)},
            "goals": {"llm_p95_under_1s": bool(all_times) and percentile(all_times, .95) <= 1000}}
