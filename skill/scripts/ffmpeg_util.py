"""Prefer the system encoder on servers; fall back to the bundled binary on desktop."""
import os
import shutil

def ffmpeg_exe():
    override=os.environ.get("VIDEO_FFMPEG") or os.environ.get("IMAGEIO_FFMPEG_EXE")
    if override:
        path=shutil.which(override)
        if not path: raise RuntimeError("Configured FFmpeg is unavailable")
        return path
    path=shutil.which("ffmpeg")
    if path: return path
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError as exc:
        raise RuntimeError("Install FFmpeg or imageio-ffmpeg") from exc
