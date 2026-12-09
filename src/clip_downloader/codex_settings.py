"""App-local settings for Codex Japanese checks."""
import re

DEFAULT_MODEL = 'gpt-6.1-sol'
DEFAULT_EFFORT = 'medium'
EFFORTS = ('low', 'medium', 'high', 'xhigh')


def review_options(model=DEFAULT_MODEL, reasoning_effort=DEFAULT_EFFORT):
    if not isinstance(model, str) or not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9._/-]{0,99}', model):
        raise ValueError('Codexモデル名を確認してください。')
    if reasoning_effort not in EFFORTS:
        raise ValueError('推論の強さを選択してください。')
    return {'model': model, 'reasoning_effort': reasoning_effort}
