// Run from either example via pnpm. No shell, global Tauri CLI or dev server.
import { spawnSync, spawn } from 'node:child_process'
import { mkdirSync, copyFileSync, cpSync, writeFileSync, existsSync } from 'node:fs'
import { basename, resolve, join } from 'node:path'

const robot = basename(process.cwd()) === 'urdf_robot'
const backend = robot ? 'urdf_robot_backend' : 'simple_slider_backend'
const id = robot ? 'urdf-robot-app' : 'simple-slider-app'
const title = robot ? 'FrameViz Robot' : 'FrameViz Slider'
const mac = process.platform === 'darwin'
const ext = mac ? '' : '.exe'
const output = resolve('desktop')
const app = join(output, title + '.app')
const bin = mac ? join(app, 'Contents/MacOS') : output
const resources = mac ? join(app, 'Contents/Resources') : output
const run = (cmd, args) => {
  const result = spawnSync(cmd, args, { stdio: 'inherit' })
  if (result.error) throw result.error
  if (result.status !== 0) process.exit(result.status ?? 1)
}
export function build () {
  if (!mac && process.platform !== 'win32') throw Error('Use the browser example on this platform')
  for (const target of ['@frameviz/protocol', '@frameviz/core', '@frameviz/vue', '@frameviz/web-viewer']) {
    run(process.execPath, [process.env.npm_execpath, '--filter', target, 'build'])
  }
  run(process.execPath, ['node_modules/vite/bin/vite.js', 'build'])
  run('cmake', ['-S', 'cpp', '-B', 'cpp/build', '-DCMAKE_BUILD_TYPE=Release', '-DFRAMEVIZ_BUILD_TESTS=OFF'])
  run('cmake', ['--build', 'cpp/build', '--config', 'Release', '--parallel', '4'])
  run('cargo', ['build', '--locked', '--release', '--manifest-path', 'src-tauri/Cargo.toml'])
  const rust = resolve(process.env.CARGO_TARGET_DIR || 'src-tauri/target', 'release')
  mkdirSync(bin, { recursive: true })
  mkdirSync(resources, { recursive: true })
  const exe = join(bin, (mac ? id : title) + ext)
  copyFileSync(join(rust, id + ext), exe)
  copyFileSync(join('cpp/build/bin', backend + ext), join(bin, backend + ext))
  if (robot) cpSync('../../../data/models/sample_robot', join(resources, 'data/models/sample_robot'), { recursive: true })
  if (mac) {
    copyFileSync('../../../packages/frameviz-host-tauri/src-tauri/icons/tauri/icon.icns', join(resources, 'icon.icns'))
    writeFileSync(join(app, 'Contents/Info.plist'), '<?xml version="1.0" encoding="UTF-8"?><plist version="1.0"><dict>' +
      Object.entries({ CFBundleExecutable: id, CFBundleName: title, CFBundleIdentifier: 'dev.qqfly.frameviz.' + id,
        CFBundleIconFile: 'icon.icns', CFBundlePackageType: 'APPL', CFBundleVersion: '0.7.0', CFBundleShortVersionString: '0.7.0' })
        .map(([key, value]) => '<key>' + key + '</key><string>' + value + '</string>').join('') +
      '<key>NSHighResolutionCapable</key><true/></dict></plist>')
    for (const target of [join(bin, backend), app]) run('/usr/bin/codesign', ['--force', '--sign', '-', '--timestamp=none', target])
  } else {
    const loader = join(rust, 'WebView2Loader.dll')
    if (!existsSync(loader)) throw Error('Missing WebView2Loader.dll in Cargo output')
    copyFileSync(loader, join(bin, 'WebView2Loader.dll'))
  }
  console.log('Built', mac ? app : output)
  return exe
}
export function launch () {
  const child = spawn(build(), [], { stdio: 'inherit' })
  process.on('SIGINT', () => { if (mac && child.exitCode === null) child.kill('SIGINT') })
  child.on('exit', code => { process.exitCode = code ?? 1 })
}
