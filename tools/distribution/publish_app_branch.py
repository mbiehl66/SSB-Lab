#!/usr/bin/env python3
"""Publish the application-only tree from the current main commit; no research files."""
import os
import subprocess
import tempfile
from pathlib import Path
from runtime_policy import runtime_file

APP = 'app/SSB_Speech_Lab_v4_2_0/'
BRANCH = 'refs/heads/app-only'
ROOT = Path(__file__).resolve().parents[2]

def git(*args, env=None, input=None):
    return subprocess.check_output(['git', *args], cwd=ROOT, env=env, input=input)

def main():
    sha = git('rev-parse', 'HEAD').decode().strip()
    if git('ls-remote', 'origin', 'refs/heads/main').decode().split()[0] != sha:
        print('Skipping stale main commit')
        return
    rows = git('ls-tree', '-r', '-z', 'HEAD').split(b'\0')
    selected = []
    for row in filter(None, rows):
        meta, raw = row.split(b'\t',1)
        path = raw.decode()
        if ((path.startswith(APP) and runtime_file(path[len(APP):]))
                or path in {'tools/distribution/build_app.py','tools/distribution/runtime_policy.py',
                            'tools/distribution/manager.py','tools/distribution/Manage.command'}):
            selected.append(row)
    with tempfile.TemporaryDirectory() as td:
        env = dict(os.environ, GIT_INDEX_FILE=str(Path(td)/'index'))
        git('read-tree','--empty',env=env)
        git('update-index','-z','--index-info',env=env,input=b'\0'.join(selected)+b'\0')
        files = {'SOURCE_COMMIT':sha+'\n', 'README.md':
                 "# SSB Speech Lab — application only\n\n## Download and install SSB Speech Lab\n\nDownload **one installer for your operating system**:\n\n| Operating system | Download | Instructions |\n|---|---|---|\n| macOS (10.15+, Intel/Apple Silicon) | [Download macOS installer](https://github.com/mbiehl66/SSB-Lab/blob/main/tools/distribution/download/SSB_Speech_Lab_Manager.zip?raw=true) | Extract and open Manager.app |\n| Linux (glibc, Ubuntu 22.04/24.04 tested) | [Download Linux installer](https://github.com/mbiehl66/SSB-Lab/blob/main/tools/distribution/download/SSB_Speech_Lab_Installer.sh?raw=true) | `sh SSB_Speech_Lab_Installer.sh` |\n| Windows (10/11 x64 target; Server CI tested) | [Download Windows installer](https://github.com/mbiehl66/SSB-Lab/blob/main/tools/distribution/download/SSB_Speech_Lab_Installer.ps1?raw=true) | `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\\SSB_Speech_Lab_Installer.ps1` |\n\nLinux and Windows require no extraction or companion script. Keep the installer for updates; append `run` to launch on Linux or Windows. All installers check runtime compatibility and provision Python when needed. Internet access and repository access are required. Linux and Windows online installs require authenticated GitHub CLI; native OS prerequisites may be needed. Physical USB audio and CAT on Linux/Windows remain untested.\n\n[macOS documentation](https://github.com/mbiehl66/SSB-Lab/blob/main/docs/DISTRIBUTION.md) · [Linux documentation](https://github.com/mbiehl66/SSB-Lab/blob/main/docs/LINUX_INSTALL.md) · [Windows documentation](https://github.com/mbiehl66/SSB-Lab/blob/main/docs/WINDOWS_INSTALL.md)\n\nDo not use Code → Download ZIP for application installation.\n\nThis snapshot contains runtime application files, not research datasets or experiments.\n"}
        for path, data in files.items():
            blob = git('hash-object','-w','--stdin',input=data.encode()).decode().strip()
            git('update-index','--add','--cacheinfo','100644,'+blob+','+path,env=env)
        tree = git('write-tree',env=env).decode().strip()
        previous = git('ls-remote','origin',BRANCH).decode().split()
        parents = []
        if previous:
            git('fetch','--depth=1','origin',BRANCH)
            parents = ['-p', previous[0]]
        commit = git('-c','user.name=github-actions[bot]','-c','user.email=41898282+github-actions[bot]@users.noreply.github.com',
                     'commit-tree',tree,*parents,'-m','Runtime snapshot of '+sha).decode().strip()
        git('push','origin',commit+':'+BRANCH)
        print('Published app-only:',commit,'source:',sha)

if __name__ == '__main__':
    main()
