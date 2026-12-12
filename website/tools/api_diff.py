"""Report public SDK changes before the site checks its pinned sources."""
import argparse
import hashlib
import json
from pathlib import Path
import reference

repo = reference.root.parent
manifest = reference.content / 'release.json'
baseline = reference.content / 'api-baseline.json'

def declarations():
    result = {}
    for row in reference.python_symbols().values():
        result['Python ' + row['name']] = [row['sig'] + ' -> ' + row['ret']]
    for rows in reference.cxx_symbols().values():
        result['C++ ' + rows[0]['name']] = sorted(item['sig'] for item in rows)
    return result

def compare(before, after):
    changes = []
    for name in sorted(set(before) | set(after)):
        old, new = before.get(name, []), after.get(name, [])
        if old == new:
            continue
        flag = 'Added' if not old else 'Removed' if not new else 'Changed'
        changes.append(flag+' '+name)
        changes.extend('  - '+decl for decl in old if decl not in new)
        changes.extend('  + '+decl for decl in new if decl not in old)
    return changes

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--accept',action='store_true',help='After review, refresh the SDK signature and source digests')
    options = parser.parse_args()
    old = json.loads(baseline.read_text()) if baseline.exists() else {}
    new = declarations()
    changes = compare(old, new)
    version = json.loads((repo/'version.json').read_text())['release_version']
    pins = json.loads(manifest.read_text())
    changed_sources = []
    for name,previous in pins['sha256'].items():
        digest = hashlib.sha256((repo/name).read_bytes()).hexdigest()
        if previous != digest:
            changed_sources.append(name)
            pins['sha256'][name] = digest
    if changes:
        print('\n'.join(changes))
    if changed_sources:
        print('Review source changes (including Vue, C++ types and example ranges):')
        print('\n'.join(changed_sources))
    if options.accept:
        if pins['version'] != version:
            parser.error('Review the release commit and version in content/release.json first')
        baseline.write_text(json.dumps(new,indent=2,ensure_ascii=False,sort_keys=True)+'\n')
        manifest.write_text(json.dumps(pins,indent=2,ensure_ascii=False)+'\n')
    elif changes or changed_sources or pins['version'] != version:
        print('SDK',version,'/ website',pins['version'],'· Review the diff before updating release inputs.')
        raise SystemExit(1)
    print('Checked',len(new),'public names and',len(pins['sha256']),'versioned inputs for',version)

if __name__=='__main__':
    main()
