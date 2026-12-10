import json


def parse_output(content: str) -> dict:
    """Reject code fences, trailing text, duplicate keys, NaN and partial JSON."""
    def object_pairs(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"Duplicate JSON key: {key}")
            result[key] = value
        return result

    def reject_constant(value):
        raise ValueError(f"Non-finite JSON value: {value}")

    data = json.loads(content, object_pairs_hook=object_pairs, parse_constant=reject_constant)
    if not isinstance(data, dict):
        raise ValueError("Output must be one JSON object")
    return data
