#!/usr/bin/env python3
"""Check source selection, local paths, license ownership, and approved assets."""
from pathlib import Path
import hashlib,json,re,os
from update_source_manifest import ROOT,source_files
errors=[];files=list(source_files())
assets=json.loads((ROOT/'artwork/asset-manifest.json').read_text())
for rel,p in files:
 # Only the reproducible collision fixtures are binary STL. Check exact names,
 # the generated layout and the separately pinned bytes before accepting them.
 if re.fullmatch(r'data/models/sample_robot/meshes/collision/(base_link|link_[1-6])\.stl',rel.as_posix()):
  data=p.read_bytes()
  count=int.from_bytes(data[80:84],'little')
  if (not count or data[:80]!=bytes(80) or len(data)!=84+50*count or
      hashlib.sha256(data).hexdigest()!=assets['files'].get(rel.as_posix())):
   errors.append(f'Invalid generated STL: {rel}')
  continue
 if p.suffix.lower()=='.webp':
  data=p.read_bytes()
  if len(data)<12 or data[:4]!=b'RIFF' or data[8:12]!=b'WEBP' or int.from_bytes(data[4:8],'little')!=len(data)-8:errors.append(f'Invalid WebP asset: {rel}')
  continue
 if p.suffix.lower() in {'.png','.ico','.icns'}:continue
 try:text=p.read_text()
 except UnicodeError:errors.append(f'Unapproved binary {rel}');continue
 for pattern in [r'(?<![A-Za-z0-9])/(?:Users|home)/[a-zA-Z0-9_.-]+/',r'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----',r'AKIA[A-Z0-9]{16}']:
  if re.search(pattern,text):errors.append(f'Private path or credential pattern in {rel}')
 for marker in filter(None,os.environ.get('FRAMEVIZ_PRIVATE_MARKERS','').split(',')):
  if marker.lower() in text.lower():errors.append(f'Forbidden organization marker in {rel}')
 if p.name=='Cargo.toml' and 'license = "MIT"' not in text:errors.append(f'Cargo license missing: {rel}')
 if p.name=='package.json' and json.loads(text).get('license')!='MIT':errors.append(f'Package license missing: {rel}')
 if 'Copyright (c) 2026 qqfly' not in (ROOT/'LICENSE').read_text():errors.append('Project copyright missing')
for name,want in assets['files'].items():
 p=ROOT/name
 if not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest()!=want:errors.append(f'Generated asset mismatch: {name}')
print(json.dumps({'source_files':len(files),'errors':sorted(set(errors))},indent=2));raise SystemExit(bool(errors))
