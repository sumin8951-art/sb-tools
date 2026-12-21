#!/usr/bin/env python3
"""sb-tools qc-consecutive — pixeldif 기반 '연속 프레임 차등 게이트'

정지 스틸만으로는 놓치는 1~4프레임 오배치·계단식 패닝 같은 연속 프레임 결함을
**직전 정본(reference)과의 차등**으로만 판정한다. 단독 절대 스캔으로 PASS 를 내지 않는다
(`scan` 은 원시 이벤트만 저장하고 판정하지 않는다).

구조 (벤치마크 qc_tools_benchmark_20261221.md §5)
  0) qc_frames.extract_frames: cv2 로 480폭 PNG 추출 (`--band y:h` 세로 밴드 크롭, `--fps`).
     윈도우 분할: 30fps → 5초(150f), 60fps → 2.5초(150f) + 4프레임 겹침.
  1) 윈도우마다 벤더링한 pixeldif(vendor/pixeldif, MIT) 를 호출한다:
       python -m pixeldif pops <folder> --fps N --width 480 --preset fast
     폴더 모드는 ffmpeg·ffprobe 를 전혀 쓰지 않는다(팔팀 호환).
  2) 윈도우별 report.json 의 events / capture_checks(duplicate_frames, camera_jumps) 를
     전역 프레임 번호로 합쳐 scan.json 에 저장한다.
  3) `gate` 는 후보 vs 직전 정본의 scan 을 비교한다.

프로파일(채널별 PASS 조건)
  cheose  : (처세의 정석) 전체 프레임, 컷±cut_margin 프레임을 제외한
            **신규 pops 이벤트 0건**이면 PASS.  (a6 vs a7 → f587 1건 FAIL)
  subong  : (수봉TV) `--band 20:860`(게임 밴드) 고정, pops 이벤트는 게이트에서 제외(픽셀아트
            스프라이트 노이즈). capture_checks 만 사용:
              · camera_jumps: 컷±cut_margin 제외 후, 정본에 없는 신규 0건이면 통과
              · duplicate_frames: 전체 클립 dup_ratio ≤ 10% 이고, '패닝 구간'(컷이 아닌
                camera_jump 반경 pan_radius 안)에 주기적 짝/홀수(2프레임 간격) 계단식 중복이
                없으면 통과.   (v10 FAIL · v11/v12 PASS)
  generic : 신규 pops 0 + 신규(cut 제외) camera_jumps 0 + dup 규칙.

종료코드: 0 PASS / 1 FAIL / 2 오류.

사용
  python3 sb_consecutive_qc.py scan  video.mp4 [--out out/scan] [--band y:h] [--fps N]
  python3 sb_consecutive_qc.py gate  candidate.mp4 --reference prev_canon.mp4 \
        --profile cheose|subong|generic [--cut-margin 2] [--match-frames 2] [--out OUT]
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
VENDOR = HERE / "vendor"
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import qc_frames  # noqa: E402

DEFAULT_WIDTH = qc_frames.DEFAULT_WIDTH
DEFAULT_PRESET = "fast"
DEFAULT_OVERLAP = qc_frames.DEFAULT_OVERLAP
DEFAULT_CUT_THRESHOLD = qc_frames.DEFAULT_CUT_THRESHOLD
DEFAULT_DUP_RATIO_MAX = 0.10   # 수봉TV 전체 클립 duplicate_frames 허용 비율 (2026-12-21 최종 확정)
DEFAULT_CADENCE_MIN = 6        # '계단식'으로 볼 2프레임 간격 중복 연속 개수 최소치
DEFAULT_PAN_RADIUS = 30        # 패닝 구간 판정: 비컷 camera_jump ±프레임

PROFILES = {
    "cheose": {"band": None, "verdict_on": ["pops"]},
    "subong": {"band": "20:860", "verdict_on": ["camera_jumps", "duplicate_frames"]},
    "generic": {"band": None, "verdict_on": ["pops", "camera_jumps", "duplicate_frames"]},
}


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #
def md5sum(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.md5()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(chunk), b""):
            h.update(block)
    return h.hexdigest()


# --------------------------------------------------------------------------- #
# scan: windows → pixeldif pops
# --------------------------------------------------------------------------- #
def _run_pixeldif_pops(win_dir: Path, out_dir: Path, fps: float, width: int, preset: str,
                       threshold: float, min_area: float) -> dict:
    """벤더링한 pixeldif CLI 호출: pixeldif pops <folder> --fps N --width 480 --preset fast"""
    out_dir.mkdir(parents=True, exist_ok=True)
    cmd = [sys.executable, "-m", "pixeldif", "pops", str(win_dir),
           "--fps", f"{fps:g}", "--width", str(width), "--preset", preset,
           "--threshold", f"{threshold:g}", "--min-area", f"{min_area:g}",
           "--out", str(out_dir)]
    env = dict(os.environ)
    env["PYTHONPATH"] = str(VENDOR) + os.pathsep + env.get("PYTHONPATH", "")
    r = subprocess.run(cmd, cwd=str(VENDOR), env=env, capture_output=True, text=True)
    if r.returncode != 0:
        detail = (r.stderr or r.stdout or "").strip()[-800:]
        hint = " (신호 종료 — 메모리 부족 가능: --jobs 를 1 로 낮춰 보세요)" if r.returncode < 0 else ""
        raise RuntimeError(f"pixeldif pops 실패 ({win_dir.name}, rc={r.returncode}){hint}: {detail}")
    report_path = out_dir / "report.json"
    if not report_path.exists():
        raise RuntimeError(f"pixeldif report.json 이 없습니다: {out_dir}")
    return json.loads(report_path.read_text())


def _merge_events(items: list[dict]) -> list[dict]:
    """겹침 윈도우에서 같은 프레임이 두 번 나올 수 있다 → 병합(가장자리 아닌 것 우선, 큰 score 우선)."""
    by_frame: dict[int, dict] = {}
    for ev in items:
        k = int(ev["frame"])
        cur = by_frame.get(k)
        if cur is None:
            by_frame[k] = ev
            continue
        better = (not ev.get("edge") and cur.get("edge")) or \
                 (bool(ev.get("edge")) == bool(cur.get("edge")) and
                  float(ev.get("score") or 0) > float(cur.get("score") or 0))
        if better:
            by_frame[k] = ev
    out: list[dict] = []
    for k in sorted(by_frame):
        ev = by_frame[k]
        if out and k - out[-1]["frame"] <= 1 and \
                abs(float(ev.get("score") or 0) - float(out[-1].get("score") or 0)) <= 0.4 * max(
                    float(ev.get("score") or 0), float(out[-1].get("score") or 0), 1e-9):
            if float(ev.get("score") or 0) > float(out[-1].get("score") or 0):
                out[-1] = ev
            continue
        out.append(ev)
    return out


def scan_video(video: Path, out_dir: Path, band: tuple[int, int] | None = None,
               fps: float | None = None, width: int = DEFAULT_WIDTH,
               window_s: float | None = None, overlap: int = DEFAULT_OVERLAP,
               preset: str = DEFAULT_PRESET, threshold: float = 0.08,
               min_area: float = 0.0004, cut_threshold: float = DEFAULT_CUT_THRESHOLD,
               jobs: int = 2, keep_frames: bool = False) -> dict:
    """비디오 1편을 스캔해 이벤트 목록을 돌려준다. 판정(verdict)은 하지 않는다."""
    t0 = time.time()
    video = Path(video).resolve()
    out_dir = Path(out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    frames_dir = out_dir / "frames_all"
    if frames_dir.exists():
        shutil.rmtree(frames_dir)

    ex = qc_frames.extract_frames(video, frames_dir, band=band, width=width, fps_override=fps)
    n, fps_v = ex["frames"], ex["fps"]
    diffs = ex["diffs"]
    cuts = qc_frames.detect_cuts(diffs, cut_threshold)
    lay = qc_frames.window_layout(n, fps_v, window_s, overlap)
    starts, ends = lay["starts"], lay["ends"]

    def job(wi: int) -> dict:
        s, e = starts[wi], ends[wi]
        win_dir = out_dir / "windows" / f"w{wi:02d}"
        if win_dir.exists():
            shutil.rmtree(win_dir)
        win_dir.mkdir(parents=True)
        for k in range(s, e):
            src = frames_dir / f"{k:06d}.png"
            dst = win_dir / f"{k - s:06d}.png"
            try:
                os.link(src, dst)
            except OSError:
                shutil.copyfile(src, dst)
        rep = _run_pixeldif_pops(win_dir, out_dir / "pops" / f"w{wi:02d}", fps_v, width,
                                 preset, threshold, min_area)
        if not keep_frames:
            shutil.rmtree(win_dir, ignore_errors=True)
        return {"wi": wi, "start": s, "end": e, "report": rep}

    results: list[dict] = []
    if jobs > 1 and len(starts) > 1:
        with cf.ThreadPoolExecutor(max_workers=min(jobs, len(starts))) as pool:
            for res in pool.map(job, range(len(starts))):
                results.append(res)
    else:
        for wi in range(len(starts)):
            results.append(job(wi))
    results.sort(key=lambda r: r["wi"])

    # --- global assembly -------------------------------------------------- #
    events: list[dict] = []
    dups: list[dict] = []
    jumps: list[dict] = []
    windows_meta = []
    for res in results:
        s, e, rep = res["start"], res["end"], res["report"]
        wlen = e - s
        windows_meta.append({"index": res["wi"], "start": s, "end": e, "frames": rep.get("frames"),
                             "event_count": rep.get("event_count")})
        for ev in rep.get("events", []):
            rel = int(ev["frame"])
            g = s + rel
            edge = rel <= 1 or rel >= wlen - 2
            events.append({
                "frame": g, "time_s": round(g / fps_v, 3),
                "box_xywh": ev.get("box_xywh"), "area_fraction": ev.get("area_fraction"),
                "peak": ev.get("peak"), "mean": ev.get("mean"), "score": ev.get("score"),
                "window": res["wi"], "edge": edge,
            })
        checks = rep.get("capture_checks", {}) or {}
        for f in checks.get("duplicate_frames", []):
            dups.append({"frame": s + int(f), "window": res["wi"]})
        for j in checks.get("camera_jumps", []):
            jumps.append({"frame": s + int(j["frame"]), "median_flow_px": j.get("median_flow_px"),
                          "typical_px": j.get("typical_px"), "window": res["wi"]})

    events = _merge_events(events)
    dup_map: dict[int, dict] = {}
    for d in dups:
        dup_map.setdefault(d["frame"], d)
    dups = [dup_map[k] for k in sorted(dup_map)]
    jmp_map: dict[int, dict] = {}
    for j in jumps:
        cur = jmp_map.get(j["frame"])
        if cur is None or (j.get("median_flow_px") or 0) > (cur.get("median_flow_px") or 0):
            jmp_map[j["frame"]] = j
    jumps = [jmp_map[k] for k in sorted(jmp_map)]

    # 원본 프레임 번호 매핑(step==1 이면 동일)
    for it in events + dups + jumps:
        it["src_frame"] = int(ex["src_indices"][min(it["frame"], n - 1)])

    if not keep_frames:
        shutil.rmtree(frames_dir, ignore_errors=True)

    scan = {
        "tool": "qc-consecutive", "kind": "scan", "created": time.strftime("%Y-%m-%d %H:%M:%S"),
        "video": str(video), "md5": md5sum(video), "bytes": video.stat().st_size,
        "fps": fps_v, "src_fps": ex["src_fps"], "step": ex["step"],
        "band": qc_frames.fmt_band(band), "width": ex["width"], "height": ex["height"],
        "frames": n, "duration_s": round(n / fps_v, 3),
        "window_s": lay["window_s"], "window_frames": lay["window_frames"], "overlap": overlap,
        "windows": windows_meta,
        "preset": preset, "threshold": threshold, "min_area": min_area,
        "cut_threshold": cut_threshold, "cuts": cuts,
        "frame_diffs": [round(x, 2) for x in diffs],
        "events": events, "duplicate_frames": dups, "camera_jumps": jumps,
        "dup_ratio": round(len(dups) / max(1, n - 1), 5),
        "times": {"seconds": round(time.time() - t0, 1)},
    }
    (out_dir / "scan.json").write_text(json.dumps(scan, ensure_ascii=False, indent=1) + "\n")
    return scan


def resolve_scan(video: Path, scan_json: str | None, out_dir: Path | None,
                 cache_dir: Path | None, band_key: str, **kw) -> dict:
    """scan.json 재사용 → cache_dir(md5 키) 재사용 → 새로 스캔."""
    if scan_json:
        return json.loads(Path(scan_json).read_text())
    key = md5sum(Path(video))
    if cache_dir is not None:
        cache_dir.mkdir(parents=True, exist_ok=True)
        p = cache_dir / f"{key}_{band_key}.json"
        if p.exists():
            try:
                d = json.loads(p.read_text())
                if d.get("md5") == key:
                    return d
            except Exception:
                pass
        od = out_dir or (cache_dir / f"work_{key[:8]}_{band_key.replace(':', '-')}")
    else:
        od = out_dir or Path.cwd() / f"qc_scan_{Path(video).stem}_tmp"
    s = scan_video(video, od, **kw)
    if cache_dir is not None:
        (cache_dir / f"{s['md5']}_{band_key}.json").write_text(
            json.dumps(s, ensure_ascii=False, indent=1) + "\n")
    return s


# --------------------------------------------------------------------------- #
# differential gate
# --------------------------------------------------------------------------- #
def _near_any(frame: int, frames, margin: int) -> bool:
    return any(abs(frame - f) <= margin for f in frames)


def _boxes_overlap(a, b) -> bool:
    """pops 이벤트 박스 [x,y,w,h] 가 조금이라도 겹치는가 (같은 이벤트 판정 보조)."""
    try:
        ax, ay, aw, ah = a
        bx, by, bw, bh = b
    except Exception:
        return True  # 박스 정보가 없으면 프레임 일치만으로 본다
    return min(ax + aw, bx + bw) > max(ax, bx) and min(ay + ah, by + bh) > max(ay, by)


def diff_events(cand_events: list[dict], ref_events: list[dict], cut_margin: int,
                match_frames: int, cand_cuts: list[int], ref_cuts: list[int]) -> dict:
    c_kept, c_near_cut = [], []
    for e in cand_events:
        (c_near_cut if _near_any(e["frame"], cand_cuts, cut_margin) else c_kept).append(e)
    r_kept = [e for e in ref_events if not _near_any(e["frame"], ref_cuts, cut_margin)]
    new, matched = [], []
    for e in c_kept:
        hit = next((r for r in r_kept if abs(e["frame"] - r["frame"]) <= match_frames
                    and _boxes_overlap(e.get("box_xywh"), r.get("box_xywh"))), None)
        if hit is None:
            new.append(e)
        else:
            matched.append({"candidate_frame": e["frame"], "reference_frame": hit["frame"],
                            "candidate_score": e.get("score"), "reference_score": hit.get("score")})
    return {"new": new, "matched": matched, "excluded_near_cut": c_near_cut,
            "reference_excluded_near_cut": len(ref_events) - len(r_kept)}


def diff_capture_checks(cand_items: list[dict], ref_items: list[dict], cand_cuts: list[int],
                        ref_cuts: list[int], cut_margin: int, match_frames: int) -> dict:
    """capture_checks(duplicate_frames·camera_jumps) 차등. 컷±cut_margin 프레임은 제외."""
    c_kept = [x for x in cand_items if not _near_any(int(x["frame"]), cand_cuts, cut_margin)]
    c_cut = [x for x in cand_items if _near_any(int(x["frame"]), cand_cuts, cut_margin)]
    r_kept = [x for x in ref_items if not _near_any(int(x["frame"]), ref_cuts, cut_margin)]
    r_frames = [int(x["frame"]) for x in r_kept]
    new, matched = [], []
    for x in c_kept:
        f = int(x["frame"])
        hit = next((rf for rf in r_frames if abs(f - rf) <= match_frames), None)
        if hit is None:
            new.append(x)
        else:
            matched.append({"candidate_frame": f, "reference_frame": hit})
    return {"new": new, "matched": matched, "excluded_near_cut": c_cut,
            "kept_candidate": c_kept, "kept_reference": r_kept}


def dup_cadence_runs(dup_frames: list[int], min_run: int = DEFAULT_CADENCE_MIN,
                     step: int = 2) -> list[dict]:
    """'주기적 짝/홀수 계단식 중복' = 중복 프레임이 정확히 2프레임 간격으로 step 연속.
    (짝수/홀수 한쪽 패리티에만 반복이 몰리는 30fps 계단식 모션의 지문)"""
    fs = sorted(int(f) for f in dup_frames)
    runs, cur = [], []
    for f in fs:
        if not cur:
            cur = [f]
        elif f - cur[-1] == step:
            cur.append(f)
        elif f - cur[-1] < step:
            continue  # 같은/인접 프레임 중복은 다른 결함 — 계단식 런은 끊는다
        else:
            if len(cur) >= min_run:
                runs.append(cur)
            cur = [f]
    if len(cur) >= min_run:
        runs.append(cur)
    return [{"start": r[0], "end": r[-1], "count": len(r), "step": step,
             "parity": r[0] % 2} for r in runs]


def panning_cadence(cand_scan: dict, cut_margin: int, cadence_min: int, pan_radius: int) -> dict:
    """비컷 camera_jump(패닝 구간) 반경 안에 들어오는 계단식 중복 런을 찾는다."""
    cuts = cand_scan.get("cuts", [])
    jumps_nc = [j for j in cand_scan.get("camera_jumps", [])
                if not _near_any(int(j["frame"]), cuts, cut_margin)]
    runs = dup_cadence_runs([d["frame"] for d in cand_scan.get("duplicate_frames", [])],
                            min_run=cadence_min)
    hits = []
    for r in runs:
        near = [int(j["frame"]) for j in jumps_nc
                if r["start"] - pan_radius <= int(j["frame"]) <= r["end"] + pan_radius]
        if near:
            hits.append({**r, "near_camera_jumps": near[:12]})
    return {"noncut_camera_jumps": len(jumps_nc), "cadence_runs": runs,
            "panning_cadence_runs": hits}


def gate(candidate: Path, reference: Path, profile: str = "cheose",
         band: str | None = None, fps: float | None = None, width: int = DEFAULT_WIDTH,
         window_s: float | None = None, overlap: int = DEFAULT_OVERLAP,
         preset: str = DEFAULT_PRESET, threshold: float = 0.08, min_area: float = 0.0004,
         cut_threshold: float = DEFAULT_CUT_THRESHOLD, cut_margin: int = 2,
         match_frames: int = 2, dup_ratio_max: float = DEFAULT_DUP_RATIO_MAX,
         cadence_min: int = DEFAULT_CADENCE_MIN, pan_radius: int = DEFAULT_PAN_RADIUS,
         out_dir: Path | None = None, cache_dir: Path | None = None, jobs: int = 2,
         keep_frames: bool = False, candidate_scan: str | None = None,
         reference_scan: str | None = None) -> dict:
    if profile not in PROFILES:
        raise ValueError(f"알 수 없는 프로필: {profile} (가능: {', '.join(PROFILES)})")
    prof = PROFILES[profile]
    band_use = qc_frames.parse_band(band if band is not None else prof["band"])
    band_key = qc_frames.fmt_band(band_use) or "full"

    common = dict(band=band_use, fps=fps, width=width, window_s=window_s, overlap=overlap,
                  preset=preset, threshold=threshold, min_area=min_area,
                  cut_threshold=cut_threshold, jobs=jobs, keep_frames=keep_frames)
    cs = resolve_scan(candidate, candidate_scan,
                      (out_dir / "scan_candidate") if out_dir else None,
                      cache_dir, band_key, **common)
    rs = resolve_scan(reference, reference_scan,
                      (out_dir / "scan_reference") if out_dir else None,
                      cache_dir, band_key, **common)

    cand_cuts, ref_cuts = cs.get("cuts", []), rs.get("cuts", [])
    ev = diff_events(cs["events"], rs["events"], cut_margin, match_frames, cand_cuts, ref_cuts)
    dup_diff = diff_capture_checks(cs.get("duplicate_frames", []), rs.get("duplicate_frames", []),
                                   cand_cuts, ref_cuts, cut_margin, match_frames)
    jmp_diff = diff_capture_checks(cs.get("camera_jumps", []), rs.get("camera_jumps", []),
                                   cand_cuts, ref_cuts, cut_margin, match_frames)

    # duplicate_frames 규칙 (수봉TV 최종 확정 2026-12-21): 절대 0 고정 아님.
    #   dup_ratio ≤ 10%  AND  패닝 구간 내 주기적 짝/홀수 계단식 중복 없음.
    dup_ratio = len(cs.get("duplicate_frames", [])) / max(1, int(cs.get("frames", 1)) - 1)
    pan = panning_cadence(cs, cut_margin, cadence_min, pan_radius)
    dup_ratio_ok = dup_ratio <= dup_ratio_max
    pan_cadence_ok = len(pan["panning_cadence_runs"]) == 0

    new_dups_all = dup_diff["new"]
    new_jumps = jmp_diff["new"]
    on = prof["verdict_on"]
    reasons = []

    if "pops" in on and ev["new"]:
        reasons.append(f"신규 pops 이벤트 {len(ev['new'])}건")
    if "camera_jumps" in on and new_jumps:
        reasons.append(f"신규 camera_jumps {len(new_jumps)}건 (컷±{cut_margin}f 제외 후)")
    if "duplicate_frames" in on:
        if profile == "subong":
            if not dup_ratio_ok:
                reasons.append(f"duplicate_frames 비율 {dup_ratio * 100:.1f}% > {dup_ratio_max * 100:.0f}%")
            if not pan_cadence_ok:
                reasons.append(f"패닝 구간 계단식 중복 {len(pan['panning_cadence_runs'])}구간")
        elif new_dups_all:
            reasons.append(f"신규 duplicate_frames {len(new_dups_all)}건")
    verdict = "PASS" if not reasons else "FAIL"

    out = {
        "tool": "qc-consecutive", "kind": "gate", "created": time.strftime("%Y-%m-%d %H:%M:%S"),
        "profile": profile, "verdict": verdict, "reasons": reasons,
        "candidate": {"path": str(Path(candidate).resolve()), "md5": cs.get("md5"),
                      "frames": cs.get("frames"), "fps": cs.get("fps"),
                      "duration_s": cs.get("duration_s"), "band": cs.get("band")},
        "reference": {"path": str(Path(reference).resolve()), "md5": rs.get("md5"),
                      "frames": rs.get("frames"), "fps": rs.get("fps"),
                      "duration_s": rs.get("duration_s"), "band": rs.get("band")},
        "params": {"band": band_key, "width": width, "window_s": cs.get("window_s"),
                   "window_frames": cs.get("window_frames"), "overlap": overlap,
                   "preset": preset, "threshold": threshold, "min_area": min_area,
                   "cut_threshold": cut_threshold, "cut_margin": cut_margin,
                   "match_frames": match_frames, "dup_ratio_max": dup_ratio_max,
                   "cadence_min": cadence_min, "pan_radius": pan_radius},
        "verdict_on": on,
        "new_pops_events": ev["new"], "matched_pops_events": len(ev["matched"]),
        "excluded_pops_near_cut": ev["excluded_near_cut"],
        "new_duplicate_frames": new_dups_all, "matched_duplicate_frames": len(dup_diff["matched"]),
        "new_camera_jumps": new_jumps, "matched_camera_jumps": len(jmp_diff["matched"]),
        "camera_jumps_excluded_near_cut": len(jmp_diff["excluded_near_cut"]),
        "candidate_counts": {"pops": len(cs["events"]),
                             "duplicate_frames": len(cs.get("duplicate_frames", [])),
                             "camera_jumps": len(cs.get("camera_jumps", []))},
        "reference_counts": {"pops": len(rs["events"]),
                             "duplicate_frames": len(rs.get("duplicate_frames", [])),
                             "camera_jumps": len(rs.get("camera_jumps", []))},
        "duplicate_check": {"dup_ratio": round(dup_ratio, 5), "dup_ratio_max": dup_ratio_max,
                            "dup_ratio_pass": bool(dup_ratio_ok),
                            "noncut_camera_jumps": pan["noncut_camera_jumps"],
                            "cadence_runs": pan["cadence_runs"],
                            "panning_cadence_runs": pan["panning_cadence_runs"],
                            "panning_cadence_pass": bool(pan_cadence_ok)},
        "candidate_cuts": cand_cuts, "reference_cuts": ref_cuts,
        "candidate_scan_summary": {"md5": cs.get("md5"), "fps": cs.get("fps"),
                                   "frames": cs.get("frames"), "events": len(cs["events"]),
                                   "dups": len(cs.get("duplicate_frames", [])),
                                   "jumps": len(cs.get("camera_jumps", []))},
        "reference_scan_summary": {"md5": rs.get("md5"), "fps": rs.get("fps"),
                                   "frames": rs.get("frames"), "events": len(rs["events"]),
                                   "dups": len(rs.get("duplicate_frames", [])),
                                   "jumps": len(rs.get("camera_jumps", []))},
    }
    if out_dir:
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "gate.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n")
    return out


# --------------------------------------------------------------------------- #
# reporting
# --------------------------------------------------------------------------- #
def print_scan(scan: dict) -> None:
    print(f"■ scan {scan['video']}")
    print(f"  {scan['fps']}fps · {scan['frames']}f ({scan['duration_s']}s) · {scan['width']}x{scan['height']} "
          f"· band {scan['band']} · 윈도우 {len(scan['windows'])}개({scan['window_s']}s/{scan['window_frames']}f, "
          f"겹침 {scan['overlap']})")
    print(f"  컷 {len(scan['cuts'])}개: {scan['cuts']}")
    print(f"  pops 이벤트 {len(scan['events'])}건 · duplicate_frames {len(scan['duplicate_frames'])}건 "
          f"(비율 {scan.get('dup_ratio', 0) * 100:.1f}%) · camera_jumps {len(scan['camera_jumps'])}건"
          f"   (판정 아님 — scan 단독은 PASS 근거가 아니다)")
    for e in scan["events"][:15]:
        print(f"   · f{e['frame']:>5} ({e['time_s']:7.2f}s) box {e['box_xywh']} "
              f"area {(e['area_fraction'] or 0)*100:5.2f}% peak {e['peak']} score {e['score']}")
    if scan["duplicate_frames"]:
        print("   · dup frames:", [d["frame"] for d in scan["duplicate_frames"][:40]],
              "..." if len(scan["duplicate_frames"]) > 40 else "")
    if scan["camera_jumps"]:
        print("   · camera_jumps:", [(j["frame"], j.get("median_flow_px"), j.get("typical_px"))
                                     for j in scan["camera_jumps"][:40]])


def print_gate(g: dict) -> None:
    print(f"\n■ gate [{g['profile']}] 후보 {Path(g['candidate']['path']).name} "
          f"vs 정본 {Path(g['reference']['path']).name}")
    print(f"  후보: {g['candidate']['fps']}fps {g['candidate']['frames']}f · md5 {g['candidate']['md5']} · "
          f"pops {g['candidate_counts']['pops']} / dup {g['candidate_counts']['duplicate_frames']} / "
          f"jump {g['candidate_counts']['camera_jumps']}")
    print(f"  정본: {g['reference']['fps']}fps {g['reference']['frames']}f · md5 {g['reference']['md5']} · "
          f"pops {g['reference_counts']['pops']} / dup {g['reference_counts']['duplicate_frames']} / "
          f"jump {g['reference_counts']['camera_jumps']}")
    print(f"  판정항목 {g['verdict_on']} · cut±{g['params']['cut_margin']}f 제외 · "
          f"프레임매칭 ±{g['params']['match_frames']}f · band {g['params']['band']}")
    if g["new_pops_events"] and "pops" in g["verdict_on"]:
        print(f"  [신규 pops 이벤트 {len(g['new_pops_events'])}건]")
        for e in g["new_pops_events"][:20]:
            print(f"   · f{e['frame']} ({e['time_s']:.2f}s) box {e['box_xywh']} "
                  f"area {(e['area_fraction'] or 0)*100:.2f}% peak {e['peak']} score {e['score']}")
    elif g["new_pops_events"]:
        print(f"  (참고: pops 신규 {len(g['new_pops_events'])}건 — {g['profile']} 프로필은 pops 게이트 제외)")
    if g["excluded_pops_near_cut"] and "pops" in g["verdict_on"]:
        print(f"  [cut±{g['params']['cut_margin']}f 제외 pops {len(g['excluded_pops_near_cut'])}건]",
              [e["frame"] for e in g["excluded_pops_near_cut"][:20]])
    if g["new_camera_jumps"]:
        print(f"  [신규 camera_jumps {len(g['new_camera_jumps'])}건]",
              [(j["frame"], j.get("median_flow_px"), j.get("typical_px"))
               for j in g["new_camera_jumps"][:40]])
    if g.get("camera_jumps_excluded_near_cut"):
        print(f"  [cut±{g['params']['cut_margin']}f 제외 camera_jumps {g['camera_jumps_excluded_near_cut']}건]")
    dc = g.get("duplicate_check", {})
    if "duplicate_frames" in g["verdict_on"]:
        print(f"  duplicate_frames 비율 {dc.get('dup_ratio', 0) * 100:.2f}% (≤{dc.get('dup_ratio_max', 0) * 100:.0f}% "
              f"{'OK' if dc.get('dup_ratio_pass') else 'FAIL'}) · 비컷 camera_jumps "
              f"{dc.get('noncut_camera_jumps')}건 · 계단식 런 {len(dc.get('cadence_runs', []))}개 "
              f"· 패닝구간 계단식 {len(dc.get('panning_cadence_runs', []))}개")
        if dc.get("panning_cadence_runs"):
            print("   패닝구간 계단식:", [(r['start'], r['end'], r['count']) for r in dc['panning_cadence_runs'][:10]])
    if g["new_duplicate_frames"] and g["profile"] != "subong":
        print(f"  [신규 duplicate_frames {len(g['new_duplicate_frames'])}건]",
              [d["frame"] for d in g["new_duplicate_frames"][:60]])
    print(f"  → {g['verdict']}" + (f" ({'; '.join(g['reasons'])})" if g["reasons"] else " (신규 이벤트 0건)"))


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="sb_consecutive_qc.py", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common_args(p, with_out=True):
        if with_out:
            p.add_argument("--out", default=None, help="출력 폴더")
        p.add_argument("--band", default=None,
                       help="크롭 밴드 'y:h' (원본 픽셀). 생략 시 프로필 기본값 (subong=20:860, 그 외 전체)")
        p.add_argument("--fps", type=float, default=None, help="분석 fps (원본보다 낮으면 그 간격으로 샘플링)")
        p.add_argument("--width", type=int, default=DEFAULT_WIDTH, help="추출 PNG 폭 (기본 480)")
        p.add_argument("--window-s", type=float, default=None,
                       help="윈도우 길이(초). 생략 시 30fps→5.0, 50fps+→2.5")
        p.add_argument("--overlap", type=int, default=DEFAULT_OVERLAP, help="윈도우 겹침 프레임 (기본 4)")
        p.add_argument("--preset", default=DEFAULT_PRESET, choices=["ultrafast", "fast", "medium"])
        p.add_argument("--threshold", type=float, default=0.08, help="pixeldif pops threshold (기본 0.08)")
        p.add_argument("--min-area", type=float, default=0.0004)
        p.add_argument("--cut-threshold", type=float, default=DEFAULT_CUT_THRESHOLD,
                       help="컷(장면전환) 검출용 48폭 그레이 MAD 임계 (기본 15)")
        p.add_argument("--jobs", type=int, default=2,
                       help="윈도우 병렬 수 (기본 2 — pixeldif 창당 메모리 큼)")
        p.add_argument("--keep-frames", action="store_true", help="추출 PNG·윈도우 폴더 보존")

    ps = sub.add_parser("scan", help="비디오 1편 원시 이벤트 스캔 (판정 없음)")
    ps.add_argument("video")
    common_args(ps)

    pg = sub.add_parser("gate", help="후보 vs 직전 정본 차등 판정")
    pg.add_argument("candidate")
    pg.add_argument("--reference", required=True, help="직전 정본(이전 승인본) 경로")
    pg.add_argument("--profile", default="cheose", choices=list(PROFILES))
    common_args(pg)
    pg.add_argument("--cut-margin", type=int, default=2, help="컷 ±프레임 제외 폭 (기본 2)")
    pg.add_argument("--match-frames", type=int, default=2,
                    help="정본 이벤트와 '같은 이벤트'로 볼 프레임 허용폭 (기본 2)")
    pg.add_argument("--dup-ratio-max", type=float, default=DEFAULT_DUP_RATIO_MAX,
                    help="수봉TV 전체 클립 duplicate_frames 허용 비율 (기본 0.10)")
    pg.add_argument("--cadence-min", type=int, default=DEFAULT_CADENCE_MIN,
                    help="계단식 중복으로 볼 2프레임 간격 연속 최소 개수 (기본 6)")
    pg.add_argument("--pan-radius", type=int, default=DEFAULT_PAN_RADIUS,
                    help="패닝 구간 반경: 비컷 camera_jump ±프레임 (기본 30)")
    pg.add_argument("--cache-dir", default=None, help="md5 기반 scan 캐시 폴더")
    pg.add_argument("--candidate-scan", default=None, help="미리 만든 후보 scan.json 재사용")
    pg.add_argument("--reference-scan", default=None, help="미리 만든 정본 scan.json 재사용")
    pg.add_argument("--json-out", default=None, help="gate 결과 JSON 추가 저장 경로")

    a = ap.parse_args(argv)
    if a.cmd == "scan":
        out = Path(a.out) if a.out else Path(a.video).with_suffix("").with_name(
            Path(a.video).stem + "_qc_scan")
        scan = scan_video(Path(a.video), out, band=qc_frames.parse_band(a.band), fps=a.fps,
                          width=a.width, window_s=a.window_s, overlap=a.overlap,
                          preset=a.preset, threshold=a.threshold, min_area=a.min_area,
                          cut_threshold=a.cut_threshold, jobs=a.jobs, keep_frames=a.keep_frames)
        print_scan(scan)
        print(f"  scan.json → {out / 'scan.json'}")
        return 0

    g = gate(Path(a.candidate), Path(a.reference), profile=a.profile, band=a.band, fps=a.fps,
             width=a.width, window_s=a.window_s, overlap=a.overlap, preset=a.preset,
             threshold=a.threshold, min_area=a.min_area, cut_threshold=a.cut_threshold,
             cut_margin=a.cut_margin, match_frames=a.match_frames, dup_ratio_max=a.dup_ratio_max,
             cadence_min=a.cadence_min, pan_radius=a.pan_radius,
             out_dir=Path(a.out) if a.out else None,
             cache_dir=Path(a.cache_dir) if a.cache_dir else None,
             jobs=a.jobs, keep_frames=a.keep_frames,
             candidate_scan=a.candidate_scan, reference_scan=a.reference_scan)
    print_gate(g)
    if a.json_out:
        Path(a.json_out).write_text(json.dumps(g, ensure_ascii=False, indent=1) + "\n")
    if a.out:
        print(f"  gate.json → {Path(a.out) / 'gate.json'}")
    return 0 if g["verdict"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
