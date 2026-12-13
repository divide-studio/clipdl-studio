"""Windows-native Codex JSON tasks; no WSL or Studio service dependency."""
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path


def executable():
    configured = os.environ.get('CLIPDOWNLOADER_CODEX', '')
    candidate = configured or shutil.which('codex.exe')
    if not candidate and os.name == 'nt':
        # Explorer shortcuts need not inherit the Codex desktop app's PATH.
        try:
            package = subprocess.run(
                ['powershell.exe', '-NoProfile', '-NonInteractive', '-Command',
                 ('[Console]::OutputEncoding=[Text.Encoding]::UTF8; '
                 '(Get-AppxPackage -Name OpenAI.Codex | Select-Object -First 1).InstallLocation')],
                capture_output=True, text=True, encoding='utf-8', timeout=10, check=False,
                creationflags=subprocess.CREATE_NO_WINDOW)
            if package.returncode == 0 and package.stdout.strip():
                candidate = Path(package.stdout.strip()) / 'app' / 'resources' / 'codex.exe'
        except (OSError, subprocess.TimeoutExpired):
            pass
    if not candidate or not Path(candidate).is_file():
        raise ValueError('Windows版Codexをインストールしてログインしてください。必要ならCLIPDOWNLOADER_CODEXで実行ファイルを指定してください。')
    if Path(candidate).suffix.lower() != '.exe':
        raise ValueError('Windows版のcodex.exeを指定してください。')
    return str(Path(candidate).absolute())


def run_json(prompt):
    with tempfile.TemporaryDirectory(prefix='clip-codex-') as work:
        try:
            result = subprocess.run([executable(), 'exec', '--skip-git-repo-check', '--sandbox',
                                     'read-only', '--ephemeral', '--json', '-'],
                                    input=prompt, capture_output=True, check=False, cwd=work,
                                    text=True, encoding='utf-8', errors='replace', timeout=240,
                                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
        except subprocess.TimeoutExpired as error:
            raise ValueError('Codexが時間切れです。対象を減らして再実行してください。') from error
    if result.returncode:
        raise ValueError('Windows版Codexを実行できません。Windows側のログイン状態を確認してください。')
    messages = []
    for line in result.stdout.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        item = event.get('item', {})
        if event.get('type') == 'item.completed' and item.get('type') == 'agent_message':
            messages.append(item.get('text', ''))
    try:
        return json.loads(messages[-1])
    except (ValueError, IndexError) as error:
        raise ValueError('CodexのJSON結果を確認できませんでした。') from error
