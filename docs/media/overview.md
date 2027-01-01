# FrameViz · Demo credits / 演示素材说明

The three panels use the FrameViz 0.7.0 web renderer and synthetic data. They are independent examples. The plots below the views were added for this animation. The two motion sequences play forwards and backwards. The point cloud shows a sequence of point picks along a single row of a synthetic surface.

三幅画面由 FrameViz 0.7.0 网页渲染器绘制，使用独立的合成数据。下方曲线为本动图制作。机械臂和人形机器人的动作正向、反向循环播放。点云按一行采样点依次拾取。

- **Franka FR3** · [Franka Robotics GmbH, franka_description](https://github.com/frankarobotics/franka_description/tree/7aeeddc449edf8d62b594f9e36a81da53e7796f9) · [License and third-party terms](LICENSE-fr3.txt) · [Notice](NOTICE-fr3.txt). The 11 visual link meshes were simplified in their link frames. Links 0, 6 and 7 each use two groups. The white hand and finger retain the original geometry. The plot shows TCP height in millimetres.
- **Unitree G1** · [Unitree Robotics, unitree_ros](https://github.com/unitreerobotics/unitree_ros/tree/be7cab11443e37044c0b548a1073b0012f411133/robots/g1_description) · [BSD 3-Clause](LICENSE-g1.txt). All 36 visual meshes of the 29-DoF model were simplified in their original frames. The orange marker tracks the origin of the right-hand link. The plot shows its vertical displacement from the starting pose in millimetres.
- **Point cloud** · A synthetic surface with 101 × 53 points. The plot shows the height of each point along the centre row in millimetres.

FR3 的 11 份连杆显示网格在各自的连杆坐标系内简化，保留原手爪与手指。曲线表示工具中心点高度。G1 使用 29 自由度模型，36 份显示网格分别简化。橙色标记和曲线对应右手连杆原点及其相对初始位置的抬升量。第三幅的曲线表示点云中间一行的高度。读数单位均为毫米。

No robot mesh files are included in the animation. Names identify the models and do not imply endorsement. 本动图不包含可下载的机器人网格，名称仅用于标明来源。
