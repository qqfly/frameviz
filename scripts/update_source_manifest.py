#!/usr/bin/env python3
"""Freeze distributable source files, excluding caches and local configuration."""
from pathlib import Path
import hashlib,json,os
ROOT=Path(__file__).resolve().parents[1]
DENIED={'.git','.cache','.local','.venv','.validation','node_modules','target','build','dist','dist-acceptance','__pycache__','.pytest_cache','release-local','release-final','test_reports','logs','.frameviz','WixTools','gen'}
EXT={'.py','.rs','.ts','.js','.mjs','.cjs','.vue','.cpp','.hpp','.h','.c','.m','.cmake','.in','.toml','.plist','.json','.yaml','.yml','.html','.css','.sh','.md','.txt','.lock','.command','.svg','.png','.webp','.ico','.icns','.stl','.dae','.pcd'}
EXAMPLE_OUTPUTS={Path('scene.png'),Path('lesson.html')}
TOOLS_DATA={'examples/tools/data/two_link.urdf','examples/tools/data/arm_motion.csv', 'examples/tools/data/fr3.csv', 'examples/tools/data/g1.csv'}
def allowed(path):
 return (path not in EXAMPLE_OUTPUTS
  and not any(p in DENIED or (p.startswith('.') and p not in {'.github','.gitignore','.clang-format','.style.yapf','.gitkeep'}) for p in path.parts)
  and not path.name.startswith('.env') and (path.suffix in EXT or path.as_posix() == 'patches/three-0.160.1.patch' or path.as_posix() in TOOLS_DATA or path.name in {'py.typed','LICENSE','NOTICE','CMakeLists.txt','.gitignore','.clang-format','.style.yapf','.gitkeep'}))
def source_files(root=ROOT):
 for directory,dirs,files in os.walk(root,followlinks=False):
  dirs[:]=sorted(d for d in dirs if d not in DENIED and not (Path(directory)/d).is_symlink() and (not d.startswith('.') or d=='.github') and not d.endswith('.egg-info'))
  for name in sorted(files):
   p=Path(directory)/name;rel=p.relative_to(root)
   if p.is_file() and not p.is_symlink() and name!='source-manifest.json' and allowed(rel):yield rel,p
if __name__=='__main__':
 m={rel.as_posix():hashlib.sha256(path.read_bytes()).hexdigest() for rel,path in source_files()}
 (ROOT/'source-manifest.json').write_text(json.dumps({'format':2,'project':'FrameViz','version':json.loads((ROOT/'version.json').read_text())['protocol_version'],'files':m},indent=2)+'\n');print('source files:',len(m))
