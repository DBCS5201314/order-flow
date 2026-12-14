"""Diagnose the interpreter separately from dependency download failures."""
import json
import struct
import sys
import sysconfig


def runtime_info():
    return dict(version=list(sys.version_info[:2]), python=sys.version,
                implementation=sys.implementation.name, bits=struct.calcsize('P')*8,
                platform=sys.platform, wheel_platform=sysconfig.get_platform(),
                free_threaded=bool(sysconfig.get_config_var('Py_GIL_DISABLED')),
                executable=sys.executable)


def errors_for(info):
    errors = []
    if info['implementation'] != 'cpython':
        errors.append('Use standard CPython; this build is not configured for another implementation.')
    if not (3,11) <= tuple(info['version']) < (3,15):
        errors.append('Use Python 3.11, 3.12, 3.13 or 3.14. Python 3.15+ is not supported by these locked dependencies.')
    if info['platform'] != 'win32':
        errors.append('The Windows EXE must be built on Windows.')
    if info['bits'] != 64:
        errors.append('Use the Windows x86-64 (AMD64) Python installer, not the 32-bit installer.')
    if info['platform'] == 'win32' and info['wheel_platform'].lower().replace('_','-') != 'win-amd64':
        errors.append('Use x86-64 (AMD64) Python, not native ARM64 Python, for this x64 release.')
    if info['free_threaded']:
        errors.append('Python free-threaded (3.13t / 3.14t) is incompatible with the locked PySide6 abi3 wheels. Use regular Python 3.11-3.14 x86-64.')
    return errors


def check_environment():
    info = runtime_info()
    print(json.dumps(info,ensure_ascii=True,indent=2))
    errors = errors_for(info)
    if errors:
        for message in errors:
            print('ERROR:',message)
        raise SystemExit(1)
    print('Interpreter check passed: regular CPython on Windows AMD64.')
    return info


if __name__ == '__main__':
    if '--describe' in sys.argv:
        print(json.dumps(runtime_info(),ensure_ascii=True))
    else:
        check_environment()
