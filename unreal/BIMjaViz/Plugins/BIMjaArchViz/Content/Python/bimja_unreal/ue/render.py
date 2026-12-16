"""Movie Render Queue: queue one job per sequence and render in the editor (PIE executor).

Rendering runs in the background of the editor; render() returns at once and render_status()
reports progress and the files written. Video: render an image sequence, then encode it with
scripts/encode-video.ps1 (FFmpeg), which keeps full control of quality.
"""
import os

import unreal

from ..core import presets
from . import util

_executor = None


def default_output(name):
    return os.path.join(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_saved_dir()),
                        "BIMjaRenders", name).replace("\\", "/")


def render(sequences, level, preset="preview", output_dir="", overrides=None):
    global _executor
    cfg = presets.render(preset, overrides)
    qs = unreal.get_editor_subsystem(unreal.MoviePipelineQueueSubsystem)
    if qs.is_rendering():
        raise RuntimeError("a render is already running; check render_status")
    queue = qs.get_queue()
    queue.delete_all_jobs()
    out_dir = output_dir or default_output(level.rsplit("/", 1)[-1])
    os.makedirs(out_dir, exist_ok=True)
    fmt_cls = {"png": unreal.MoviePipelineImageSequenceOutput_PNG,
               "jpg": unreal.MoviePipelineImageSequenceOutput_JPG,
               "exr": unreal.MoviePipelineImageSequenceOutput_EXR}[cfg["format"]]
    for seq_path in sequences:
        job = queue.allocate_new_job(unreal.MoviePipelineExecutorJob)
        name = seq_path.rsplit("/", 1)[-1].split(".")[0]
        job.set_editor_property("job_name", name)
        job.set_editor_property("sequence", unreal.SoftObjectPath(seq_path))
        job.set_editor_property("map", unreal.SoftObjectPath(level))
        c = job.get_configuration()
        out = c.find_or_add_setting_by_class(unreal.MoviePipelineOutputSetting)
        out.set_editor_property("output_directory", unreal.DirectoryPath(f"{out_dir}/{name}"))
        out.set_editor_property("output_resolution", unreal.IntPoint(*cfg["resolution"]))
        out.set_editor_property("file_name_format", "{sequence_name}.{frame_number}")
        out.set_editor_property("override_existing_output", True)
        if cfg["renderer"] == "path_tracer":
            c.find_or_add_setting_by_class(unreal.MoviePipelineDeferredPass_PathTracer)
        else:
            c.find_or_add_setting_by_class(unreal.MoviePipelineDeferredPassBase)
        c.find_or_add_setting_by_class(fmt_cls)
        aa = c.find_or_add_setting_by_class(unreal.MoviePipelineAntiAliasingSetting)
        util.setp(aa, "spatial_sample_count", int(cfg["spatial_samples"]))
        util.setp(aa, "temporal_sample_count", int(cfg["temporal_samples"]))
        util.setp(aa, "override_anti_aliasing", cfg["renderer"] == "path_tracer")
        util.setp(aa, "anti_aliasing_method", unreal.AntiAliasingMethod.AAM_NONE)
        util.setp(aa, "engine_warm_up_count", int(cfg["warm_up_frames"]))
        util.setp(aa, "render_warm_up_count", int(cfg["warm_up_frames"]))
        cv = c.find_or_add_setting_by_class(unreal.MoviePipelineConsoleVariableSetting)
        for k, v in (("r.MotionBlurQuality", 0), ("r.RayTracing.Nanite.Mode", 1)):
            try:
                cv.add_or_update_console_variable(k, float(v))
            except Exception as e:
                util.warn(f"console variable {k}: {e}")
    _executor = qs.render_queue_with_executor(unreal.MoviePipelinePIEExecutor)
    return {"queued": len(sequences), "preset": preset, "settings": cfg, "output_dir": out_dir,
            "note": "rendering in the editor; call render_status to follow it"}


def status(output_dir=""):
    qs = unreal.get_editor_subsystem(unreal.MoviePipelineQueueSubsystem)
    rendering = qs.is_rendering()
    files = []
    if output_dir and os.path.isdir(output_dir):
        for root, _, names in os.walk(output_dir):
            files += [os.path.join(root, n).replace("\\", "/") for n in names]
    jobs = []
    for j in qs.get_queue().get_jobs():
        try:
            jobs.append({"job": str(j.get_editor_property("job_name")),
                         "progress": round(float(j.get_status_progress()), 3)})
        except Exception:
            jobs.append({"job": str(j.get_editor_property("job_name"))})
    return {"rendering": rendering, "jobs": jobs, "files": len(files), "latest": sorted(files)[-5:]}
