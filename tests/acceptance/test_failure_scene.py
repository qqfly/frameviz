"""Exercise the application-owned failure scene on a private persistent Host."""
import os
from pathlib import Path
import selectors
import subprocess
import pytest

from test_inspect import lab, eventually, scenes
from test_debugging_examples import lesson


def test_failure_scene(lab):
    case = lesson('retain_failure')
    live = lab()
    recorder = case['LastFailure'](window_mode=0)
    try:
        packet = case['sample'](42)
        case['draw'](live, packet)
        recorder.retain(packet)
        first = recorder.view
        before = first.get_display_state()
        assert first.view_id != live.view_id and first.scene_id != live.scene_id
        inspect = lab(view=first.view_id)
        assert inspect.get_display_state() == before
        for n in (43, 44):
            case['draw'](live, case['sample'](n, healthy=True))
            assert inspect.get_display_state() == before
        assert '44' in live.describe_scene() and '42' in inspect.describe_scene()
        inspect.close()
        recorder.retain(case['sample'](45))
        assert '45' in recorder.view.describe_scene()
        eventually(lambda: first.scene_id not in scenes(lab))
        assert set(scenes(lab)) == {live.scene_id, recorder.view.scene_id}
        snapshot = live.get_display_state()
        recorder.view.clear()
        assert live.get_display_state() == snapshot
    finally:
        recorder.close()
    eventually(lambda: set(scenes(lab)) == {live.scene_id})


def test_failed_redraw_keeps_previous(lab, monkeypatch):
    case = lesson('retain_failure')
    recorder = case['LastFailure'](window_mode=0)
    try:
        recorder.retain(case['sample'](42))
        before = recorder.view.get_display_state()
        def reject(*args, **kw):
            raise RuntimeError('synthetic draw failure')
        monkeypatch.setattr(type(recorder.view), 'add_box', reject)
        with pytest.raises(RuntimeError, match='synthetic draw failure'):
            recorder.retain(case['sample'](99))
        assert recorder.view.get_display_state() == before
        eventually(lambda: set(scenes(lab)) == {recorder.view.scene_id})
    finally:
        recorder.close()


@pytest.mark.parametrize('name', ['coordinate_mismatch', 'collision_geometry', 'trajectory_error'])
def test_compiled_lessons(lab, name):
    folder = os.environ.get('FRAMEVIZ_DEBUG_LESSONS')
    if not folder:
        pytest.skip('Set FRAMEVIZ_DEBUG_LESSONS to the compiled 07_debugging directory')
    with subprocess.Popen([str(Path(folder) / name), '--no-window'], text=True,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as p:
        try:
            with selectors.DefaultSelector() as ready:
                ready.register(p.stdout, selectors.EVENT_READ)
                assert ready.select(timeout=10)
            line = p.stdout.readline()
            if name == "coordinate_mismatch":
                assert 'inspect_coordinates.py' in line
                advertised = line.split()[-1]
                line = p.stdout.readline()
                assert line.split()[1] == advertised
            assert line.startswith("View "), line
            observer = lab(view=line.split()[1])
            state = observer.get_display_state()
            assert state['objects'] and state['widgets']
            if name == "coordinate_mismatch":
                left, right = list(lesson('inspect_coordinates')['measure'](state))
                assert left[1:] == pytest.approx((0, 0), abs=.01)
                assert right[1:] == pytest.approx((1035.89, 35), abs=.01)
            observer.close()
            _, errors = p.communicate(input="\n", timeout=8)
            assert p.returncode == 0, errors
        finally:
            if p.poll() is None:
                p.kill()
    eventually(lambda: not scenes(lab))


@pytest.mark.parametrize('seed', [7, 17, 77, 81])
def test_trial_key_against_held_scene(lab, seed):
    import inspect_trial as trial
    from contextlib import closing
    with closing(trial.DEMO['LastFailure']()) as recorder:
        events = trial.DEMO['replay'](lab(), recorder, seed)
        assert [e['result'] for e in events] == ['ok', 'reject', 'ok']
        key = trial.key_for(seed)
        v = lab(view=recorder.view.view_id)
        state = v.get_display_state()
        deltas = []
        for station in v.filter_objects(tags={'role':'station'}, state=state):
            root = station['handle']
            for row in v.filter_objects(tags={'role':'reading'}, root=root, state=state):
                i = row['tags']['index']
                reference, = v.filter_objects(tags={'role':'reference','index':i}, root=root, state=state)
                a, b = [v.relative_pose(obj['handle'], root, state=state)['position'] for obj in (row, reference)]
                delta = [round(1000*(x-y)) for x, y in zip(a, b)]
                if any(delta):
                    deltas.append((station['name'], i, delta))
        assert sorted(deltas) == [(key['station'], i, key['offset_mm']) for i in key['indices']]
        assert events[1]['violations'] == len(deltas)


def test_separate_trial_packets(tmp_path):
    import inspect_trial
    import sys
    import json
    out = tmp_path / 'round'
    with inspect_trial.trial(out, 77) as (record, view):
        a, b = out / 'A', out / 'B'
        assert {p.name for p in a.iterdir()} == {'task.md', 'events.jsonl', 'failure.png'}
        assert {p.name for p in b.iterdir()} == {p.name for p in a.iterdir()} | {'read_scene.py'}
        for p in a.iterdir():
            assert p.read_bytes() == (b / p.name).read_bytes()
        assert (a / 'failure.png').read_bytes().startswith(b'\x89PNG')
        assert json.loads((out/'moderator/key.json').read_text()) == inspect_trial.key_for(77)
        run = subprocess.run([sys.executable, str(b / 'read_scene.py')], cwd=b, check=True,
                             env=dict(os.environ, TRIAL_VIEW=view, FRAMEVIZ_DISCOVERY_PATH=str(record)),
                             capture_output=True, text=True, timeout=12)
        state = json.loads(run.stdout)
        assert state['view_id'] == view and '42' in str(state['overlays'])
        assert 'token' not in run.stdout
    assert not record.exists()
    assert json.loads((out/'moderator/integrity.json').read_text())['status'] == 'unchanged'


def test_trial_detects_changed_scene(tmp_path):
    import inspect_trial
    import json
    import frameviz as fv
    from contextlib import closing
    out = tmp_path / 'round'
    with inspect_trial.trial(out, 77) as (_, view):
        with closing(fv.connect(view_id=view)) as observer:
            observer.add_box(name='unexpected')
    assert json.loads((out/'moderator/integrity.json').read_text())['status'] == 'changed'
    assert not (out/'B/integrity.json').exists()


def test_trial_records_lost_observation(tmp_path, monkeypatch):
    import inspect_trial
    import json
    from frameviz.exceptions import ConnectionError
    from frameviz.viz import Viz

    def disconnected(self):
        raise ConnectionError('lost test connection')

    out = tmp_path / 'round'
    with inspect_trial.trial(out, 77):
        monkeypatch.setattr(Viz, 'get_display_state', disconnected)
    assert json.loads((out/'moderator/integrity.json').read_text())['status'] == 'unavailable'
