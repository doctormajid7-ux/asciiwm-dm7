#!/usr/bin/python3
"""Check the config before the desktop starts, and repair what would stop it.

A valid config whose ``autostart`` is empty or misses one of the desktop pieces
gets the missing default commands back. An unreadable or invalid config is put
aside as ``config.toml.broken`` and the shipped default config is used for this
login.
"""
from pathlib import Path
import json
import os
import re
import shlex
import shutil
import subprocess as sp
import sys
import tempfile
import tomllib

DEFAULT_SPECS = (
    ('launch', '--welcome'),
    ('launch', '--dock'),
    ('launch', '--bar'),
    ('awm', 'sign', '--restore'),
    ('eye-start',),
    ('awm', 'helpers'),
)


def default_commands(root: Path) -> list[str]:
    return [
        f'{root}/launch --welcome',
        f'{root}/launch --dock',
        f'{root}/launch --bar',
        f'{root}/awm sign --restore',
        f'{root}/eye-start',
        f'{root}/awm helpers',
    ]


def say(message: str) -> None:
    print(f'AsciiWm: {message}', file=sys.stderr)


def check_config(root: Path, text: str) -> bool:
    """True when the compositor accepts this config."""
    try:
        with tempfile.TemporaryDirectory(dir=root) as tmp:
            candidate = Path(tmp) / 'config.toml'
            candidate.write_text(text)
            result = sp.run([str(root / 'asciiwm'), '--config', str(candidate), '--check-config'],
                            capture_output=True, timeout=8)
            return result.returncode == 0
    except (OSError, sp.SubprocessError):
        return False


def default_spec(entry: str):
    """Which built-in startup command an entry is, or None for a user command."""
    try:
        words = shlex.split(entry)
    except ValueError:
        return None
    for spec in DEFAULT_SPECS:
        index = len(words) - len(spec)
        if index >= 0 and Path(words[index]).name == spec[0] and tuple(words[index + 1:]) == spec[1:]:
            return spec
    return None


def executable(entry: str) -> bool:
    try:
        words = shlex.split(entry)
    except ValueError:
        return False
    if not words:
        return False
    program = Path(os.path.expanduser(words[0]))
    if '/' in words[0]:
        return program.is_file() and os.access(program, os.X_OK)
    return shutil.which(words[0]) is not None


def merge_autostart(root: Path, existing) -> tuple[list[str], bool]:
    """Keep custom commands and working built-ins; fill in missing built-ins."""
    before = list(existing) if isinstance(existing, list) else []
    entries: list[str] = []
    seen = set()
    for entry in before:
        if not isinstance(entry, str):
            continue
        spec = default_spec(entry)
        if spec is None:
            entries.append(entry)
        elif spec not in seen and executable(entry):
            entries.append(entry)
            seen.add(spec)
    for command in default_commands(root):
        spec = default_spec(command)
        if spec not in seen:
            entries.append(command)
            seen.add(spec)
    return entries, (entries != before or not isinstance(existing, list))


def _bracket_end(lines: list[str], start: int) -> int | None:
    depth, quote, escaped, opened = 0, None, False, False
    for index in range(start, len(lines)):
        for char in lines[index]:
            if quote:
                if quote == '"' and escaped:
                    escaped = False
                elif quote == '"' and char == '\\':
                    escaped = True
                elif char == quote:
                    quote = None
                continue
            if char in ('"', "'"):
                quote = char
            elif char == '#':
                break
            elif char == '[':
                depth += 1
                opened = True
            elif char == ']' and opened:
                depth -= 1
                if depth == 0:
                    return index
    return None


def _block(entries: list[str]) -> str:
    lines = []
    for index, entry in enumerate(entries):
        lead = 'autostart = [' if index == 0 else '             '
        end = ']' if index == len(entries) - 1 else ','
        lines.append(lead + json.dumps(entry, ensure_ascii=False) + end)
    return '\n'.join(lines)


def replace_autostart(text: str, entries: list[str]) -> str:
    lines = text.splitlines(keepends=True)
    block = _block(entries) + '\n'
    start = next((i for i, line in enumerate(lines) if re.match(r'^\s*autostart\s*=', line)), None)
    if start is not None:
        end = _bracket_end(lines, start)
        if end is not None:
            return ''.join(lines[:start]) + block + ''.join(lines[end + 1:])
    else:
        header = next((i for i, line in enumerate(lines) if re.match(r'^\s*\[', line)), None)
        if header is not None:
            return ''.join(lines[:header]) + block + '\n' + ''.join(lines[header:])
        body = text if not text or text.endswith('\n') else text + '\n'
        return body + ('\n' if body else '') + block
    return text


def write_atomic(path: Path, text: str, mode: int | None = None) -> None:
    fd, tmp = tempfile.mkstemp(prefix=path.name + '.', dir=path.parent)
    try:
        with os.fdopen(fd, 'w') as handle:
            handle.write(text)
        if path.exists():
            os.chmod(tmp, path.stat().st_mode & 0o777)
        elif mode is not None:
            os.chmod(tmp, mode)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def backup_broken(path: Path, root: Path) -> None:
    if path.is_file():
        try:
            shutil.copy2(path, root / 'config.toml.broken')
        except OSError:
            pass


def working_config(root: Path, text: str):
    """Return (usable config text, changed autostart) or (None, False)."""
    try:
        data = tomllib.loads(text)
    except (ValueError, tomllib.TOMLDecodeError):
        return None, False
    if not check_config(root, text):
        return None, False
    entries, changed = merge_autostart(root, data.get('autostart'))
    if not changed:
        return text, False
    fixed = replace_autostart(text, entries)
    if not check_config(root, fixed):
        return None, False
    return fixed, True


def check(root: Path) -> bool:
    root = Path(root).resolve()
    config = root / 'config.toml'
    text = None
    if config.is_file():
        try:
            text = config.read_text()
        except OSError:
            text = None
    if text is not None:
        fixed, changed = working_config(root, text)
        if fixed is not None:
            if changed:
                backup_broken(config, root)
                write_atomic(config, fixed)
                say('autostart was incomplete; restored the default startup entries '
                    '(previous config saved as config.toml.broken)')
            return True

    for name, label in (('config.default.toml', 'starting with the default config'),
                        ('config.toml.previous', 'starting with the previous config')):
        candidate = root / name
        try:
            fallback = candidate.read_text()
        except OSError:
            continue
        fixed, _changed = working_config(root, fallback)
        if fixed is not None:
            if config.exists():
                backup_broken(config, root)
            write_atomic(config, fixed, 0o644)
            say(f'config.toml is invalid; {label} (old one saved as config.toml.broken)')
            return True

    say('config.toml is invalid and no working default config was found')
    return False


if __name__ == '__main__':
    sys.exit(0 if check(Path(sys.argv[1])) else 1)
