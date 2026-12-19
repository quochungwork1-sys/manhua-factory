"""Apply an explicit user theme only at the start of an unrendered video."""
import copy

def apply_theme(timeline,theme):
    result=copy.deepcopy(timeline)
    result['caption']={**result.get('caption',{}),**theme}
    return result
