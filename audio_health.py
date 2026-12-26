"""Read-only Windows Core Audio checks. No endpoint, volume or mute changes."""
from contextlib import contextmanager
import ctypes
import os
import sys
from pathlib import Path
import time
import psutil

base = Path(__file__).resolve().parent
lib = base / 'studio_lib'
if base.name == 'studio_src' and not lib.is_dir():
    lib = base.parent / 'studio_lib'
if lib.is_dir() and str(lib) not in sys.path:
    sys.path.append(str(lib))


class AudioProblem(RuntimeError):
    pass


@contextmanager
def com():
    # UI Automation threads may already use a different apartment.
    ole = ctypes.windll.ole32
    status = ole.CoInitializeEx(None, 2)
    try:
        yield
    finally:
        if status >= 0:
            ole.CoUninitialize()


def _active(device):
    from pycaw.pycaw import IAudioSessionControl2
    sessions = device.AudioSessionManager.GetSessionEnumerator()
    result = set()
    for index in range(sessions.GetCount()):
        item = sessions.GetSession(index)
        if item is not None and item.GetState() == 1:
            result.add(int(item.QueryInterface(IAudioSessionControl2).GetProcessId()))
    return result


def _is_phone(pid):
    try:
        return psutil.Process(pid).name().casefold() == 'phoneexperiencehost.exe'
    except (psutil.Error, ValueError):
        return False


def _inspect(check_readers):
    from pycaw.pycaw import AudioUtilities
    import cable_route
    devices = AudioUtilities.GetAllDevices(device_state=1)
    names = ('CABLE Input', 'CABLE Output')
    found = {}
    other = set()
    for device in devices:
        label = (device.FriendlyName or '').split(' (', 1)[0]
        if label in names and 'vb-audio virtual cable' in device.FriendlyName.lower():
            if label in found:
                raise AudioProblem('More than one VB-CABLE device • check Windows sound settings')
            found[label] = device
        elif device.id.startswith('{0.0.1.') and check_readers:
            other.update(_active(device))
    for label in names:
        if label not in found:
            raise AudioProblem(label+' is unavailable • reconnect VB-CABLE')
        volume = found[label].EndpointVolume
        if volume.GetMute() or volume.GetMasterVolumeLevelScalar() < .001:
            raise AudioProblem('Unmute '+label+' and raise its volume in Windows')
    if found['CABLE Output'].id.lower() != cable_route.cable:
        raise AudioProblem('VB-CABLE device ID changed • check Windows audio settings')
    result = {'route': 'unknown', 'occupied': False, 'default': False}
    if check_readers:
        active = _active(found['CABLE Output'])
        result['occupied'] = bool(active - {os.getpid()})
        result['default'] = any(cable_route.default(i).lower() == cable_route.cable for i in range(3))
        if any(_is_phone(pid) for pid in active):
            result['route'] = 'cable'
        elif any(_is_phone(pid) for pid in other):
            result['route'] = 'different'
    return result


def inspect(check_readers=True):
    with com():
        return _inspect(check_readers)


def writable():
    try:
        inspect(False)
    except AudioProblem:
        raise
    except Exception:
        # Core Audio session visibility varies. The application's WASAPI
        # checks are mandatory even when Windows hides the endpoint metadata.
        return False
    return True


def call_route(cancel, trace):
    """Do not misreport a changed default as a Phone Link capture session."""
    deadline = time.monotonic() + 1.15
    try:
        while not cancel.is_set():
            state = inspect()['route']
            if state != 'different' or time.monotonic() >= deadline:
                trace('Phone Link capture • ' + {'different': 'other input', 'unknown': 'not exposed by Windows',
                                                'cable': 'VB-CABLE active'}[state])
                return state
            if cancel.wait(.12):
                break
    except AudioProblem:
        raise
    except Exception as exc:
        trace('Windows capture inspection unavailable • '+type(exc).__name__)
        return 'unknown'
    raise InterruptedError()


def require_isolated():
    """Limit local signal checks to an unused non-default virtual cable."""
    state = inspect()
    if state['occupied'] or state['default'] or state['route'] != 'unknown':
        raise AudioProblem('Close active calls and stop other VB-CABLE users before testing')
    return state


def loopback(clip, cancel, trace):
    """Measure a synthetic greeting twice across the idle virtual cable.

    No physical microphone, dialer or Windows settings are used. The samples
    stay in memory. Correlation is a local test, not a remote delivery receipt.
    """
    import cable_voice
    import numpy as np
    import sounddevice as sd
    from scipy.signal import correlate, resample_poly
    require_isolated()
    device, rate = cable_voice.find('input')
    speech, sr = clip
    expected = resample_poly(np.asarray(speech, dtype='float32'), rate, sr)
    power = np.linalg.norm(expected)
    if not np.isfinite(power) or power < .01:
        raise AudioProblem('The Telugu greeting was silent • restart Qwen')
    packets = []
    def receive(data, *args):
        if cancel.is_set():
            raise sd.CallbackAbort
        packets.append(data[:, 0].copy())
    sender = cable_voice.TalkStream(sd, np, resample_poly, cancel, trace)
    with sd.InputStream(device=device, channels=2, dtype='float32', samplerate=rate, callback=receive):
        try:
            for _ in range(2):
                require_isolated()
                if cancel.is_set() or not sender.play(speech, sr) or cancel.wait(.34):
                    raise InterruptedError()
        finally:
            sender.close()
    if not packets:
        raise AudioProblem('VB-CABLE did not return the test audio')
    recorded = np.concatenate(packets)
    scores = []
    for _ in range(2):
        if len(recorded) < len(expected):
            raise AudioProblem('VB-CABLE dropped part of the greeting')
        corr = correlate(recorded, expected, mode='valid', method='fft')
        offset = int(np.argmax(corr))
        section = recorded[offset:offset+len(expected)]
        scores.append(float(corr[offset]/max(.000001, power*np.linalg.norm(section))))
        section.fill(0)
    trace('Isolated VB-CABLE • local correlation %.3f / %.3f' % tuple(scores))
    if min(scores) < .82:
        raise AudioProblem('VB-CABLE signal interrupted • close other audio apps and retry')
    return min(scores)
