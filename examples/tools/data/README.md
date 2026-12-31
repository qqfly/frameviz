# 教学数据 / Lesson data

[从上游文件离线准备 FR3 和 G1 / Prepare robot models locally](../README.md#可选模型实验--optional-model-labs) · `import_model.py` 仅处理指定版本。`--model-dir` 使用其输出目录。Use the prepared directory, not the upstream repository.

**换数据前先保存原件 / Work in a copy.** [运行与还原 / Run and restore](../README.md) · 合成记录仅用于可视化。Synthetic records are for display only. Supply an authorized local model with --model-dir DIR. Rebuild C++ after CSV edits.

- [FR3](fr3.csv) · 腕部不动，#35 / #60 在 1.40 / 2.40 s。只改第 37、62 行的 fr3_finger_joint1 为 0.035、0.0075 m。另一指由 mimic 驱动。The two joint origins move from 60/20 to 70/15 mm separation. Twice the driver displacement gives the separation, not fingertip clearance or contact. Restore both rows.
- [G1](g1.csv) · 骨盆固定。橙球标记右手原点。#50 在 2 s 抬升 512.2695 mm。保留表头及 #0、#5 … #100 整行，最高点改为 #10。Use --check before --model-dir DIR. Keep all 29 joints and world hand_z_m together. In the 21-row copy add 0.000013 m at #1. Expect a mismatch at #1. Undo it, verify again and omit --check for playback. 面部开口来自模型，深色手部是示例配色。Restore the full file to recover #50.

两份数据均为项目自制，随项目采用 MIT 授权。无真实机器人记录。two_link.urdf 用右手系，长度 m，关节绕局部 z 轴，正角按右手规则。第一杆长 0.4 m，第二杆长 0.3 m，tool0 为固定末端。

arm_motion.csv 的列依次为秒、肩和肘角 rad、肩和肘速度 rad/s。取 i = 0 … 100，u = i / 100，t = 2u。肩角为 π(3u² − 2u³)/2，肩速为 1.5πu(1 − u)，肘角和肘速分别取相反数。

fr3.csv、g1.csv 同为自制合成数据。用 Python 和 NumPy 在新空目录执行 `python /path/to/data/samples.py /path/to/fr3/fr3.urdf /path/to/g1/g1_29dof.urdf` 复算。此离线配方只适配这两个固定模型，按文档顺序、基向量轴和等量手指运动计算，不是通用求解器。每 0.04 秒一行，time_s 为秒，转角 rad，手指和手部高度 m。清单只包含资源身份，模型许可随独立资源包提供。

## 两套模型教学记录 / Robot lab CSV

保留首列 time_s 和每个列名，按关节名换列，G1 的 hand_z_m 留在末列。仅数值两侧可有空格或制表。支持十进制正负号、小数、指数、明确的零和正常有限双精度结果。拒绝非正规数、非零下溢为零、溢出、分隔符、引号、空字段和注释。换行限 LF 或 CRLF，可省最后换行。按报错的文件和从 1 开始的行列修正。第 2 行对应样本 #0。

Use LF or CRLF with optional final newline. Preserve names, time_s first and hand_z_m last. Reorder joint columns by name. Signed decimals and exponents may be padded with spaces or tabs. Use explicit zero or a finite normal double. Bare CR, repeated CR, subnormals, underflow, overflow, separators, quotes, empty fields and comments are invalid. Row 2 is sample #0.
