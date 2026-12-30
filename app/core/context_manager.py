from app.llm.structured_output import dumps


def estimate_input_tokens(body):
    # Use UTF-8 bytes as a conservative estimate for byte-based tokenizers.
    return len(dumps(body).encode()) + 64


def batches(items, size):
    for offset in range(0, len(items), size):
        yield items[offset:offset + size]
