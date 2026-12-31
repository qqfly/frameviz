import { spawn } from 'node:child_process'
import { resolve } from 'node:path'

const cpp = process.argv[2] === 'cpp'
const windows = process.platform === 'win32'
const exe = cpp ? resolve('cpp/build/bin/urdf_robot_backend' + (windows ? '.exe' : ''))
  : process.env.FRAMEVIZ_PYTHON || (windows ? 'python' : 'python3')
const args = cpp ? [] : ['python/backend_urdf.py']
const root = process.env.URDF_MODEL_PATH || resolve('../../../data/models/sample_robot')
const child = spawn(exe, [...args, '--path', root], { stdio: 'inherit' })
child.on('exit', code => { process.exitCode = code ?? 1 })
