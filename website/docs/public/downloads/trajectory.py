"""生成首页的九个位姿示例。在新目录运行，输出文件保存在当前目录。
python -m pip install 'frameviz[capture]==0.5.2' numpy
python -m playwright install chromium
python trajectory.py
"""
import frameviz as fv
import numpy as np


def draw(viz):
    # 九个采样位置。沿途保持同一朝向，唯独中间一帧绕 X 轴转了 180°。
    x = np.linspace(-4, 4, 9)
    positions = np.column_stack((x, 0.65 * np.cos(x * 0.9), 0.8 * np.cos(x * 0.7) + x * 0.18))
    quats = np.tile([0., 0., 0., 1.], (len(x), 1))  # xyzw
    quats[4] = [1., 0., 0., 0.]

    viz.set_view_config(show_axes=False, show_grid=False, background="#f8fafc")
    viz.set_camera_view(eye=[4.8, -10, 5.5], target=[0.06, 0, 0.24],
                        projection=fv.Orthographic(ortho_height=3.35))
    viz.add_lines(positions, color="#253d57")
    viz.add_instances("sphere", positions, params={"radius": 0.06}, color="#253d57")
    viz.add_instances("axes", positions, quats=quats,
                             params={"length": 0.66, "radius": 0.022})



    return positions


def export(viz):
    positions = draw(viz)
    viz.screenshot('trajectory.png', width=1400, height=539)
    # 固定画幅，确保拖动浏览器边缘时仍能看全九个位姿。
    viz.set_camera_view(eye=[14.28, -30, 16.02], target=[0.06, 0, 0.24],
                        projection=fv.Pinhole(fx=5500, fy=5500, cx=699.5, cy=399.5,
                                              image_size=(1400, 800)))
    viz.export_html('trajectory.html')
    # 给同一幅图加一个沿折线移动的橙色标记，每秒经过一个采样点。
    dot = viz.add_sphere(radius=.105, color='#ff7600', position=positions[0].tolist())
    frames = [{'time': i, 'pose': [*pos.tolist(), 0, 0, 0, 1]}
              for i, pos in enumerate(positions)]
    viz.export_html('play.html', animation={dot: frames})


if __name__ == '__main__':
    viz = fv.open(window_mode=0)
    try:
        export(viz)
    finally:
        viz.close()
