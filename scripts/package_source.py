"""Create a compact, buildable source archive without accumulated history."""
import argparse
import hashlib
from pathlib import Path
import re
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
DIRECTORIES = {'app','assets','design','examples','scripts','tests','LICENSES','.github'}
ROOT_FILES = {'.gitattributes','LICENSE','main.py','pyproject.toml','OrderFlow.spec','.gitignore',
              'requirements.txt','requirements-dev.txt','requirements-lock.txt'}
EVIDENCE = {'README.md','VALIDATION.json','test-results.xml'}
EXCLUDE = {'__pycache__','.pytest_cache','.venv','.git','build','dist','.mypy_cache','.ruff_cache'}
REQUIRED = {'LICENSE','main.py','OrderFlow.spec','requirements-lock.txt','scripts/build_windows.cmd',
            'scripts/build_windows.py','scripts/make_icon.py','design/icons/order-flow-master.png',
            'assets/order-flow/SKILL.md','assets/order-flow-en/SKILL.md',
            'assets/icons/order-flow.ico','assets/tutorials/tutorial.en.ofd',
            'assets/tutorials/tutorial.zh_CN.ofd','assets/translations/en.json',
            'THIRD_PARTY_NOTICES.md','reports/VALIDATION.json','reports/test-results.xml'}


def included(relative):
    if any(part in EXCLUDE for part in relative.parts) or relative.suffix in {'.pyc','.pyo','.tmp'}:
        return False
    if relative.parts[0]=='reports':
        return len(relative.parts)==2 and relative.name in EVIDENCE
    if len(relative.parts)==1:
        return relative.name in ROOT_FILES or relative.suffix=='.md'
    return relative.parts[0] in DIRECTORIES


def package(output):
    files=sorted(p for p in ROOT.rglob('*') if p.is_file() and not p.is_symlink() and included(p.relative_to(ROOT)))
    names={p.relative_to(ROOT).as_posix() for p in files}
    missing=REQUIRED-names
    if missing:raise RuntimeError('Missing source inputs: '+', '.join(sorted(missing)))
    output=output.resolve();output.parent.mkdir(parents=True,exist_ok=True)
    with ZipFile(output,'w',ZIP_DEFLATED,compresslevel=9) as archive:
        for path in files:archive.write(path,'OrderFlow/'+path.relative_to(ROOT).as_posix())
    with ZipFile(output) as archive:
        if archive.testzip() is not None:raise RuntimeError('Source archive integrity failed')
        for path in files:
            if archive.read('OrderFlow/'+path.relative_to(ROOT).as_posix())!=path.read_bytes():
                raise RuntimeError('Source changed during packaging: '+str(path))
    digest=hashlib.sha256(output.read_bytes()).hexdigest()
    output.with_suffix(output.suffix+'.sha256').write_text(digest+'  '+output.name+'\n',encoding='ascii')
    print(f'{output}\n{len(files)} files; {output.stat().st_size:,} bytes\nSHA256 {digest}')


if __name__=='__main__':
    version=re.search(r'^version\s*=\s*"([^"]+)"',(ROOT/'pyproject.toml').read_text(encoding='utf-8'),re.M).group(1)
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,default=ROOT.parent/f'OrderFlow-{version}-source-clean.zip')
    package(parser.parse_args().output)
