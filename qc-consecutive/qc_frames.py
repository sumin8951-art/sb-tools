#!/usr/bin/env python3
"""qc_frames — cv2 기반 프레임 추출 래퍼 (팔팀 ffmpeg/ffprobe 없음 환경용)

비디오를 읽어 **480폭 PNG** 로 저장한다. `pixeldif pops <folder>` 는 폴더 모드에서
ffmpeg·ffprobe 를 전혀 쓰지 않으므로, 팔팀(ffmpeg 4.2.2 / ffprobe 없음)에서도
같은 검출을 돌릴 수 있다. (벤치마크 qc_tools_benchmark_20261221.md §5 0단계)

  · --band y:h  : 원본 픽셀 기준 세로 밴드 크롭 (예: 수봉TV 게임 밴드 20:860)
  · --fps N    : 분석 fps. 원본보다 낮으면 그 간격으로 샘플링
  · --width 480: 추출 PNG 폭 (기본 480)
  · 컷(장면전환) 검출용 48폭 그레이 썸네일 MAD 도 함께 기록 (diffs)
  · --windows  : sb_consecutive_qc 와 같은 규칙(30fps 5초 / 50fps+ 2.5초, 겹침 4f)의
                 윈도우 하위폴더(하드링크)까지 만든다. → `python -m pixeldif pops w00 ...` 직접 호출용

사용:
  python3 qc_frames.py video.mp4 --out frames_dir [--band 20:860] [--fps 30]
        [--width 480] [--cut-threshold 15] [--windows] [--json meta.json]
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from pathlib import Path

import numpy as np

try:
    import cv2
except ImportError:  # pragma: no cover
    print("qc_frames: opencv(cv2) 가 필요합니다.", file=sys.stderr)
    raise

DEFAULT_WIDTH = 480
DEFAULT_OVERLAP = 4
DEFAULT_CUT_THRESHOLD = 15.0


def parse_band(text: str | None) -> tuple[int, int] | None:
    """'y:h' → (y, h). None/'' → None(전체 프레임)."""
    if not text:
        return None
    parts = text.replace(":", ",").split(",")
    if len(parts) != 2:
        raise ValueError(f"--band 는 'y:h' 형식이어야 합니다: {text!r}")
    y, h = int(parts[0]), int(parts[1])
    if y < 0 or h <= 0:
        raise ValueError(f"--band 값이 잘못됐습니다: {text!r}")
    return y, h


def fmt_band(band: tuple[int, int] | None) -> str | None:
    return None if band is None else f"{band[0]}:{band[1]}"


def window_seconds_for(fps: float, override: float | None = None) -> float:
    """30fps → 5초, 50fps 이상(60fps) → 2.5초 (벤치마크: 60fps는 2~3초 윈도우)."""
    if override:
        return float(override)
    return 2.5 if fps >= 50 else 5.0


def extract_frames(video: Path, frames_dir: Path, band: tuple[int, int] | None = None,
                   width: int = DEFAULT_WIDTH, fps_override: float | None = None) -> dict:
    """cv2 로 480폭 PNG 추출. 반환: fps·프레임 수·원본 프레임 매핑·컷용 diffs."""
    video = Path(video)
    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        raise RuntimeError(f"비디오를 열 수 없습니다: {video}")
    src_fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0) or 30.0
    step = 1
    if fps_override and fps_override < src_fps - 0.01:
        step = max(1, int(round(src_fps / fps_override)))
    fps = float(fps_override) if fps_override else src_fps
    if fps_override and fps_override > src_fps + 0.01:
        print(f"[qc_frames] 경고: --fps {fps_override} 가 원본 {src_fps:.2f}fps 보다 큽니다. "
              f"프레임은 그대로 쓰고 선언 fps 만 {fps_override} 로 둡니다.", file=sys.stderr)

    frames_dir = Path(frames_dir)
    frames_dir.mkdir(parents=True, exist_ok=True)
    for old in frames_dir.glob("*.png"):
        old.unlink()

    diffs: list[float] = []
    src_indices: list[int] = []
    kept = 0
    prev_thumb = None
    out_w = out_h = None
    idx = -1
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        idx += 1
        if step > 1 and idx % step != 0:
            continue
        if band is not None:
            y, h = band
            h0 = frame.shape[0]
            y0 = min(y, h0 - 1)
            y1 = min(y0 + h, h0)
            if y1 - y0 < 2:
                raise RuntimeError(f"--band {y}:{h} 가 프레임 높이 {h0} 를 벗어납니다")
            frame = frame[y0:y1]
        h0, w0 = frame.shape[:2]
        if w0 != width:
            nh = max(2, int(round(h0 * width / w0 / 2)) * 2)
            frame = cv2.resize(frame, (width, nh), interpolation=cv2.INTER_AREA)
        out_h, out_w = frame.shape[:2]
        cv2.imwrite(str(frames_dir / f"{kept:06d}.png"), frame, [cv2.IMWRITE_PNG_COMPRESSION, 1])
        # 컷(장면전환) 검출용: 48폭 그레이 썸네일의 인접 MAD (0~255)
        th = cv2.cvtColor(cv2.resize(frame, (48, max(2, int(round(out_h * 48 / out_w / 2)) * 2)),
                                       interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY).astype(np.float32)
        diffs.append(0.0 if prev_thumb is None else float(np.abs(th - prev_thumb).mean()))
        prev_thumb = th
        src_indices.append(idx)
        kept += 1
    cap.release()
    if kept < 2:
        raise RuntimeError(f"프레임이 2장 미만입니다: {video}")

    return {
        "src_fps": round(src_fps, 4), "fps": round(fps, 4), "step": step,
        "width": out_w, "height": out_h, "frames": kept,
        "src_indices": src_indices, "diffs": diffs,
    }


def detect_cuts(diffs: list[float], cut_threshold: float = DEFAULT_CUT_THRESHOLD) -> list[int]:
    """diffs[i] = |thumb[i] - thumb[i-1]|. 임계 이상인 프레임 번호 i 목록."""
    return [i for i in range(1, len(diffs)) if diffs[i] >= cut_threshold]


def window_layout(n: int, fps: float, window_s: float | None = None,
                  overlap: int = DEFAULT_OVERLAP) -> dict:
    """윈도우 분할 규칙. 30fps→5초(150f) / 60fps→2.5초(150f), 겹침 4프레임."""
    ws = window_seconds_for(fps, window_s)
    wf = max(8, int(round(ws * fps)))
    step_frames = max(1, wf - max(0, overlap))
    starts = list(range(0, n, step_frames))
    while len(starts) > 1 and n - starts[-1] < max(8, wf // 5):
        starts.pop()
    ends = [min(n, s + wf) for s in starts]
    ends[-1] = n  # 마지막 창이 잘린 꼬리까지 덮도록
    return {"window_s": ws, "window_frames": wf, "overlap": overlap,
            "starts": starts, "ends": ends}


def link_windows(frames_dir: Path, starts: list[int], ends: list[int], out_root: Path) -> list[Path]:
    """윈도우별 하위폴더(w00…)에 하드링크로 프레임을 모은다."""
    dirs = []
    for wi, (s, e) in enumerate(zip(starts, ends)):
        wd = out_root / f"w{wi:02d}"
        if wd.exists():
            shutil.rmtree(wd)
        wd.mkdir(parents=True)
        for k in range(s, e):
            src = frames_dir / f"{k:06d}.png"
            dst = wd / f"{k - s:06d}.png"
            try:
                os.link(src, dst)
            except OSError:
                shutil.copyfile(src, dst)
        dirs.append(wd)
    return dirs


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="qc_frames.py", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("--out", required=True, help="PNG 프레임 출력 폴더")
    ap.add_argument("--band", default=None, help="세로 밴드 크롭 'y:h' (원본 픽셀, 예: 20:860)")
    ap.add_argument("--fps", type=float, default=None, help="분석 fps (원본보다 낮으면 샘플링)")
    ap.add_argument("--width", type=int, default=DEFAULT_WIDTH)
    ap.add_argument("--cut-threshold", type=float, default=DEFAULT_CUT_THRESHOLD)
    ap.add_argument("--window-s", type=float, default=None)
    ap.add_argument("--overlap", type=int, default=DEFAULT_OVERLAP)
    ap.add_argument("--windows", action="store_true", help="윈도우 하위폴더(w00…)도 만든다")
    ap.add_argument("--json", default=None, help="메타 JSON 저장 경로 (기본 <out>/qc_frames.json)")
    a = ap.parse_args(argv)

    out = Path(a.out)
    ex = extract_frames(Path(a.video), out, band=parse_band(a.band), width=a.width,
                        fps_override=a.fps)
    cuts = detect_cuts(ex["diffs"], a.cut_threshold)
    meta = {
        "video": str(Path(a.video).resolve()), "out": str(out.resolve()),
        "fps": ex["fps"], "src_fps": ex["src_fps"], "step": ex["step"],
        "width": ex["width"], "height": ex["height"], "frames": ex["frames"],
        "band": fmt_band(parse_band(a.band)), "cut_threshold": a.cut_threshold, "cuts": cuts,
        "diffs": [round(x, 2) for x in ex["diffs"]],
    }
    if a.windows:
        lay = window_layout(ex["frames"], ex["fps"], a.window_s, a.overlap)
        link_windows(out, lay["starts"], lay["ends"], out / "windows")
        meta.update({"window_s": lay["window_s"], "window_frames": lay["window_frames"],
                     "overlap": lay["overlap"], "starts": lay["starts"], "ends": lay["ends"]})
    jp = Path(a.json) if a.json else out / "qc_frames.json"
    jp.write_text(json.dumps(meta, ensure_ascii=False, indent=1) + "\n")
    print(f"qc_frames: {ex['frames']}f @ {ex['fps']}fps · {ex['width']}x{ex['height']} · "
          f"band {meta['band']} · 컷 {len(cuts)}개 · {out} (meta: {jp})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
