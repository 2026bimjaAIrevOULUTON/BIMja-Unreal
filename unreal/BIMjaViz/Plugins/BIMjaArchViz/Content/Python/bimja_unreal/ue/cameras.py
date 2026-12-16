"""Cine cameras and Level Sequences from core.shots shots. One sequence per shot; a still is a
one-frame sequence, which is how Movie Render Queue renders stills."""
import unreal

from ..core import shots as core_shots
from . import util

CAM_TAG = "BIMja.Camera"
SEQ_FOLDER = "/Game/BIMja/Sequences"


def _camera(name, key, focal_mm):
    existing = [a for a in util.actors_sub().get_all_level_actors()
                if util.tagged(a, CAM_TAG) and a.get_actor_label() == name]
    for a in existing:
        util.actors_sub().destroy_actor(a)
    cam = util.spawn(unreal.CineCameraActor, key["location"], key["rotation"], name, CAM_TAG, "BIMja/Cameras")
    cc = cam.get_cine_camera_component()
    fb = cc.get_editor_property("filmback")
    util.setp(fb, "sensor_width", 36.0)
    util.setp(fb, "sensor_height", 20.25)       # 16:9
    cc.set_editor_property("filmback", fb)
    util.setp(cc, "current_focal_length", float(focal_mm))
    util.setp(cc, "current_aperture", 8.0)
    fs = cc.get_editor_property("focus_settings")
    util.setp(fs, "focus_method", unreal.CameraFocusMethod.DISABLE)   # everything sharp, as arch viz expects
    cc.set_editor_property("focus_settings", fs)
    return cam


def _sequence(name, folder):
    util.ensure_folder(folder)
    path = f"{folder}/{name}"
    if unreal.EditorAssetLibrary.does_asset_exist(path):
        unreal.EditorAssetLibrary.delete_asset(path)
    return util.asset_tools().create_asset(name, folder, unreal.LevelSequence, unreal.LevelSequenceFactoryNew())


def _add_track(seq, cls):
    for fn in ("add_track", "add_master_track"):   # add_master_track before 5.2
        if hasattr(seq, fn):
            return getattr(seq, fn)(cls)
    raise RuntimeError("cannot add a track to this sequence")


def _binding_id(seq, binding):
    try:
        return unreal.MovieSceneSequenceExtensions.get_portable_binding_id(seq, seq, binding)
    except Exception:
        return seq.get_binding_id(binding)


def build(shot, folder=SEQ_FOLDER):
    """Make the camera and the sequence for one shot. Returns the sequence asset path."""
    name = shot["name"].replace(" ", "_")
    keys = shot["keys"]
    cam = _camera(f"CAM {shot['name']}", keys[0], shot.get("focal_mm", 24))
    seq = _sequence(f"SEQ_{name}", folder)
    fps = int(shot.get("fps", 30))
    frames = max(1, int(shot["frames"]))
    seq.set_display_rate(unreal.FrameRate(fps, 1))
    seq.set_playback_start(0)
    seq.set_playback_end(frames)

    binding = seq.add_possessable(cam)
    track = binding.add_track(unreal.MovieScene3DTransformTrack)
    section = track.add_section()
    section.set_range(0, frames)
    ch = section.get_all_channels()  # loc x y z, rot x(roll) y(pitch) z(yaw), scale x y z
    for k in keys:
        f = unreal.FrameNumber(int(k["frame"]))
        loc, r = k["location"], k["rotation"]
        for i in range(3):
            ch[i].add_key(f, float(loc[i]))
        ch[3].add_key(f, float(r.get("roll", 0)))
        ch[4].add_key(f, float(r.get("pitch", 0)))
        ch[5].add_key(f, float(r.get("yaw", 0)))

    cut = _add_track(seq, unreal.MovieSceneCameraCutTrack)
    cs = cut.add_section()
    cs.set_range(0, frames)
    cs.set_camera_binding_id(_binding_id(seq, binding))
    unreal.EditorAssetLibrary.save_loaded_asset(seq)
    return {"shot": shot["name"], "sequence": seq.get_path_name(), "camera": cam.get_actor_label(),
            "frames": frames, "seconds": round(frames / fps, 2), "keys": len(keys)}


def build_from_spec(spec, folder=SEQ_FOLDER):
    return build(core_shots.build_shot(spec), folder)
