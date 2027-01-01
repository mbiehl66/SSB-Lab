#!/usr/bin/env python3
"""Publish the application-only tree of a main commit; no research files.

app-test follows main. app-only holds the approved release.
"""
import argparse
import os
import subprocess
import tempfile
from pathlib import Path
from runtime_policy import runtime_file

APP = 'app/SSB_Speech_Lab_v4_2_0/'
ROOT = Path(__file__).resolve().parents[2]

def git(*args, env=None, input=None):
    return subprocess.check_output(['git', *args], cwd=ROOT, env=env, input=input)

def main():
    p = argparse.ArgumentParser()
    p.add_argument('branch', choices=['app-test', 'app-only'])
    p.add_argument('--commit', default='HEAD')
    args = p.parse_args()
    branch = 'refs/heads/' + args.branch
    sha = git('rev-parse', args.commit + '^{commit}').decode().strip()
    if args.branch == 'app-test' and git('ls-remote', 'origin', 'refs/heads/main').decode().split()[0] != sha:
        print('Skipping stale main commit')
        return
    rows = git('ls-tree', '-r', '-z', sha).split(b'\0')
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
        readme = git('show', sha + ':README.md').decode()
        readme = readme.replace('# SSB Speech Lab\n', '# SSB Speech Lab — application only\n', 1)
        readme += '\nThis branch contains the application runtime only. Research files remain on main.\n'
        files = {'SOURCE_COMMIT': sha+'\n', 'README.md': readme}
        for path, data in files.items():
            blob = git('hash-object','-w','--stdin',input=data.encode()).decode().strip()
            git('update-index','--add','--cacheinfo','100644,'+blob+','+path,env=env)
        tree = git('write-tree',env=env).decode().strip()
        previous = git('ls-remote','origin',branch).decode().split()
        parents = []
        if previous:
            git('fetch','--depth=1','origin',branch)
            parents = ['-p', previous[0]]
        commit = git('-c','user.name=github-actions[bot]','-c','user.email=41898282+github-actions[bot]@users.noreply.github.com',
                     'commit-tree',tree,*parents,'-m','Runtime snapshot of '+sha).decode().strip()
        git('push','origin',commit+':'+branch)
        print('Published '+args.branch+':',commit,'source:',sha)

if __name__ == '__main__':
    main()
