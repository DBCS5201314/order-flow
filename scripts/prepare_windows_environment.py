"""Bootstrap may run under free-threaded Python; select a regular build runtime."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
if __package__:
    from .check_build_environment import errors_for
else:
    from check_build_environment import errors_for


def probe(command):
    script = Path(__file__).with_name('check_build_environment.py')
    completed = subprocess.run([*command,str(script),'--describe'],capture_output=True,
                               text=True,check=True,timeout=20)
    return json.loads(completed.stdout)


def choose_candidate(commands,inspect=probe):
    reasons = []
    for command in commands:
        try:
            info = inspect(command)
            errors = errors_for(info)
            if not errors:
                return command
            reasons.append(' '.join(command)+': '+'; '.join(errors))
        except (OSError,ValueError,subprocess.SubprocessError) as exc:
            reasons.append(' '.join(command)+': unavailable ('+type(exc).__name__+')')
    raise RuntimeError('No regular Windows AMD64 CPython 3.11-3.14 was found.\n'
                       'Install the regular Windows 64-bit Python, without selecting free-threaded binaries.\n'
                       +'\n'.join(reasons))


def candidates():
    commands = []
    location = os.environ.get('pythonLocation')
    if location:
        commands.append([str(Path(location)/'python.exe')])
    launcher = shutil.which('py')
    if launcher:
        # Explicit version tags avoid py -3 preferring a free-threaded install.
        commands.extend([[launcher,'-'+version] for version in ('3.14','3.13','3.12','3.11')])
    python = shutil.which('python')
    if python:
        commands.append([python])
    commands.append([sys.executable])
    return commands


def main():
    if sys.platform != 'win32':
        raise SystemExit('Run this bootstrap on Windows.')
    root = Path(__file__).resolve().parents[1]
    environment = root/'.venv'
    executable = environment/'Scripts/python.exe'
    if executable.exists():
        errors = errors_for(probe([str(executable)]))
        if errors:
            raise SystemExit('\n'.join(errors)+'\nExisting .venv was preserved. Rename it, then rerun the build to create a regular environment.')
        return
    selected = choose_candidate(candidates())
    print('Selected regular interpreter:',subprocess.list2cmdline(selected))
    subprocess.run([*selected,'-m','venv',str(environment)],check=True)
    errors = errors_for(probe([str(executable)]))
    if errors:
        raise SystemExit('\n'.join(errors))


if __name__ == '__main__':
    main()
