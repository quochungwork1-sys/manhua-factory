"""Speech segmentation and repeatable pause choices; independent of TTS/network."""
import re
import secrets

SPEED = 1.15
SAMPLE_RATE = 48000
EDGE_SAMPLES = 1680

def fragments(text):
    text = ' '.join(text.split())
    result = []
    start = 0
    for match in re.finditer(r'(?<!\.)\.(?!\.)["”’]*', text):
        result.append((text[start:match.end()].strip(), True))
        start = match.end()
    if text[start:].strip():
        result.append((text[start:].strip(), False))
    return result

def pause_seconds(ledger, key):
    value = ledger.get(key)
    if not isinstance(value, (int, float)) or not .35 <= value <= .45:
        value = secrets.randbelow(101) / 1000 + .35
        ledger[key] = value
    return value

def padding_samples(seconds):
    # Trimmed fragments retain 35 ms at each edge, shortened by SPEED.
    return max(0, round(seconds * SAMPLE_RATE) - 2 * round(EDGE_SAMPLES / SPEED))
