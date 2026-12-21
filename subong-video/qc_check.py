#!/usr/bin/env python3
"""
쇼츠 QC 체크 — 수민 님 9대 규율 중 자동 검증 가능한 항목만 본다.

  · 해상도 720p 이상 & 9:16 인지
  · 상하/좌우 검은 바(재생바·부가문구 크롭 누락) 여부
  · 장면전환 간격 최대값 (규율: 5초당 1회 이상)
  · 음량 (YouTube/릴스 권장 -14 LUFS 근처)

ffmpeg 4.2.2 호환 (2026-12-21):
  · `scdet` 필터는 ffmpeg 4.4+ 에서만 있다. 4.2.2 에서는 컷이 0개로 나와
    '5초당 1회 장면전환' 이 거짓 FAIL 이 되었다.
    → `-filters` 로 scdet 가용 여부를 판별하고, 없으면
      select='gt(scene,T)' + showinfo 폴백, 그마저 안 되면 cv2 프레임 차분으로 떨어진다.
  · `ffprobe` 가 없는 환경(팔팀)에서는 `ffmpeg -i` 출력을 파싱해 규격을 읽는다.

사용:  python3 qc_check.py video.mp4 [--ffmpeg /path/to/ffmpeg] [--ffprobe ...] [--json]
"""
import argparse
import json
import re
import shutil
import subprocess
import sys


def sh(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


def _run_ffprobe(ffprobe, path):
    try:
        r = sh([ffprobe, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", path])
    except (FileNotFoundError, PermissionError):
        return None
    if r.returncode != 0 or not (r.stdout or "").strip():
        return None
    try:
        return json.loads(r.stdout)
    except ValueError:
        return None


def _probe_from_ffmpeg(ffmpeg, path):
    """ffprobe 없이 `ffmpeg -i` stderr 에서 규격 읽기 (ffmpeg 4.2.2 호환)."""
    try:
        r = sh([ffmpeg, "-hide_banner", "-i", path])
    except FileNotFoundError:
        r = None
    text = (r.stderr or "") if r is not None else ""
    info = {"width": None, "height": None, "fps": None, "vcodec": None,
            "duration": None, "audio": False, "acodec": None, "audio_ch": None}
    m = re.search(r"Duration:\s*(\d+):(\d+):([0-9.]+)", text)
    if m:
        info["duration"] = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    mv = re.search(r"Video:\s*([A-Za-z0-9_]+).*?(\d{2,5})x(\d{2,5})", text)
    if mv:
        info["vcodec"] = mv.group(1)
        info["width"], info["height"] = int(mv.group(2)), int(mv.group(3))
    mf = re.search(r"(\d+(?:\.\d+)?)\s*fps", text)
    if mf:
        info["fps"] = float(mf.group(1))
    ma = re.search(r"Audio:\s*([A-Za-z0-9_]+)", text)
    if ma:
        info["audio"] = True
        info["acodec"] = ma.group(1)
        mc = re.search(r"Audio:[^\n]*?,\s*(mono|stereo|\d+ channels)", text)
        if mc:
            ch = mc.group(1)
            info["audio_ch"] = 1 if ch == "mono" else (2 if ch == "stereo" else int(ch.split()[0]))
    # ffmpeg -i 가 아무것도 못 줬으면 cv2 로라도 해상도·길이·프레임 수를 읽는다
    if info["width"] is None or info["duration"] is None or info["fps"] is None:
        try:
            import cv2
            cap = cv2.VideoCapture(path)
            if cap.isOpened():
                if info["width"] is None:
                    info["width"] = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
                    info["height"] = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
                if info["fps"] is None:
                    info["fps"] = float(cap.get(cv2.CAP_PROP_FPS))
                if info["duration"] is None or info["fps"]:
                    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
                    if info["duration"] is None and n and info["fps"]:
                        info["duration"] = n / info["fps"]
            cap.release()
        except Exception:
            pass
    if info["width"] is None:
        raise SystemExit(f"규격을 읽지 못했습니다 (ffprobe·ffmpeg·cv2 모두 실패): {path}")
    info["duration"] = round(float(info["duration"] or 0.0), 2)
    info["fps"] = round(float(info["fps"] or 0.0), 2)
    info["vcodec"] = info["vcodec"] or "?"
    return info


def probe(ffprobe, ffmpeg, path):
    """ffprobe JSON → 실패/미설치 시 ffmpeg -i 폴백. 반환 dict + _method 키."""
    d = _run_ffprobe(ffprobe, path)
    if d and d.get("streams"):
        v = next((s for s in d["streams"] if s["codec_type"] == "video"), None)
        a = next((s for s in d["streams"] if s["codec_type"] == "audio"), None)
        if v is not None:
            num, den = (v["r_frame_rate"].split("/") + ["1"])[:2]
            fps = float(num) / float(den or 1)
            return {
                "width": v["width"], "height": v["height"], "fps": round(fps, 2),
                "vcodec": v["codec_name"], "duration": round(float(d["format"]["duration"]), 2),
                "audio": bool(a), "acodec": a["codec_name"] if a else None,
                "audio_ch": a.get("channels") if a else None, "_method": "ffprobe",
            }
    info = _probe_from_ffmpeg(ffmpeg, path)
    info["_method"] = "ffmpeg-i"
    return info


def crop_detect(ffmpeg, path, samples=40):
    r = sh([ffmpeg, "-hide_banner", "-i", path, "-vf",
            f"cropdetect=limit=24:round=2:reset=0", "-frames:v", str(samples), "-f", "null", "-"])
    found = re.findall(r"crop=(\d+):(\d+):(\d+):(\d+)", r.stderr)
    if not found:
        return None
    w, h, x, y = map(int, found[-1])
    return {"w": w, "h": h, "x": x, "y": y}


_FILTER_CACHE = {}


def has_filter(ffmpeg, name):
    """`ffmpeg -filters` 에 해당 필터가 있는지 (ffmpeg 4.2.2 scdet 판별용)."""
    key = (ffmpeg, name)
    if key not in _FILTER_CACHE:
        try:
            r = sh([ffmpeg, "-hide_banner", "-filters"])
            text = (r.stdout or "") + (r.stderr or "")
        except (FileNotFoundError, PermissionError):
            text = ""
        # 필터 목록 행: " .. scdet   V->V  Detect scene change" ("..." 3점 표기도 허용)
        _FILTER_CACHE[key] = re.search(
            r"(?m)^\s*\S{1,3}\s+" + re.escape(name) + r"\s", text) is not None
    return _FILTER_CACHE[key]


def _cuts_cv2(path, threshold=8.0, thumb_w=48):
    """최후 폴백: cv2 로 회색 썸네일을 만들어 인접 프레임 평균차(MAD)로 컷 시각을 찾는다."""
    try:
        import cv2
        import numpy as np
    except Exception:
        return []
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        return []
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0) or 30.0
    times, prev, i = [], None, 0
    # scdet threshold(0~100) → 48폭 그레이 MAD(0~255) 대략 환산
    mad_thr = max(6.0, threshold * 1.5)
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        h = max(2, int(round(frame.shape[0] * thumb_w / frame.shape[1] / 2)) * 2)
        th = cv2.cvtColor(cv2.resize(frame, (thumb_w, h), interpolation=cv2.INTER_AREA),
                          cv2.COLOR_BGR2GRAY).astype(np.float32)
        if prev is not None and float(np.abs(th - prev).mean()) >= mad_thr:
            times.append(round(i / fps, 3))
        prev = th
        i += 1
    cap.release()
    return sorted(set(times))


def cuts(ffmpeg, path, threshold=8):
    """장면전환 시각 목록과 사용한 방법. ffmpeg 4.2.2(scdet 없음)면 select scene → cv2 로 폴백."""
    if has_filter(ffmpeg, "scdet"):
        r = sh([ffmpeg, "-hide_banner", "-i", path, "-vf", f"scdet=threshold={threshold}",
                "-f", "null", "-"])
        if r.returncode == 0:
            times = sorted({float(t) for t in re.findall(r"lavfi\.scd\.time:\s*([0-9.]+)", r.stderr)})
            return times, "scdet"
    # ffmpeg 4.2.2: select 의 scene 점수(0~1)는 scdet threshold(0~100)/100 과 같은 눈금
    if has_filter(ffmpeg, "select") and has_filter(ffmpeg, "showinfo"):
        r = sh([ffmpeg, "-hide_banner", "-i", path, "-vf",
                f"select='gt(scene,{threshold / 100.0:.4f})',showinfo", "-an", "-f", "null", "-"])
        if r.returncode == 0 and "showinfo" in (r.stderr or ""):
            times = sorted({round(float(t), 3) for t in re.findall(r"pts_time:\s*([0-9.]+)", r.stderr)})
            return times, "select-scene"
    return _cuts_cv2(path, threshold), "cv2-diff"


def loudness(ffmpeg, path):
    r = sh([ffmpeg, "-hide_banner", "-nostats", "-i", path, "-filter_complex",
            "ebur128=peak=true", "-f", "null", "-"])
    m = re.findall(r"I:\s*(-?[0-9.]+)\s*LUFS", r.stderr)
    return float(m[-1]) if m else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("--ffmpeg", default="ffmpeg")
    ap.add_argument("--ffprobe", default="ffprobe")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    info = probe(a.ffprobe, a.ffmpeg, a.video)
    crop = crop_detect(a.ffmpeg, a.video)
    cuts_v, cuts_method = cuts(a.ffmpeg, a.video)
    lufs = loudness(a.ffmpeg, a.video) if info["audio"] else None

    bars = []
    if crop and (crop["w"] < info["width"] - 2 or crop["h"] < info["height"] - 2):
        bars = [crop["x"], crop["y"], info["width"] - crop["w"] - crop["x"], info["height"] - crop["h"] - crop["y"]]
    # 상하 좌우 여백 비율
    bar_ratio = 0.0
    if bars:
        bar_ratio = 1 - (crop["w"] * crop["h"]) / (info["width"] * info["height"])

    boundaries = [0.0] + cuts_v + [info["duration"]]
    gaps = [round(b - a2, 2) for a2, b in zip(boundaries, boundaries[1:])]
    max_gap = max(gaps) if gaps else info["duration"]
    aspect = round(info["width"] / info["height"], 3)

    checks = []
    checks.append(("해상도 720p+", info["height"] >= 1280 or min(info["width"], info["height"]) >= 720,
                   f'{info["width"]}x{info["height"]}'))
    checks.append(("9:16 세로", abs(aspect - 9 / 16) < 0.02, f"aspect {aspect}"))
    checks.append(("프레임레이트 30fps+", info["fps"] >= 29.5, f'{info["fps"]}fps'))
    # ok=None 은 "검사를 못 했다"(= 통과 아님). cropdetect 가 아무 결과도 못 내면
    # 검은 바 유무를 판정할 수 없으므로 PASS 로 흘리지 않고 FAIL + 수동 확인으로 보고한다.
    if crop is None:
        checks.append(("검은 바 없음", None, "검은 바 자동검출 실패 (수동 확인 필요)"))
    else:
        checks.append(("검은 바 없음", bar_ratio < 0.02,
                       f'{crop["w"]}x{crop["h"]}+{crop["x"]}+{crop["y"]} (여백 {bar_ratio*100:.1f}%)'))
    checks.append(("5초당 1회 장면전환", max_gap <= 5.0,
                   f"컷 {len(cuts_v)}개 / 최대 간격 {max_gap}s"))
    if lufs is not None:
        checks.append(("음량 -14 LUFS ±3", abs(lufs + 14) <= 3, f"{lufs} LUFS"))

    if a.json:
        print(json.dumps({"info": info, "probe_method": info.get("_method"),
                          "crop": crop, "crop_detected": crop is not None,
                          "cuts": cuts_v, "cuts_method": cuts_method, "gaps": gaps,
                          "lufs": lufs, "checks": checks},
                         ensure_ascii=False, indent=1))
        return

    print(f'\n■ {a.video}')
    print(f'  {info["width"]}x{info["height"]} · {info["fps"]}fps · {info["duration"]}s · '
          f'{info["vcodec"]} · 오디오 {"있음" if info["audio"] else "없음"}')
    print(f'  컷 타임({cuts_method}): {", ".join(str(c) for c in cuts_v) if cuts_v else "없음"}')
    unverified = 0
    for name, ok, detail in checks:
        if ok is None:
            unverified += 1
            print(f'  [FAIL] {detail}')
        else:
            print(f'  [{"PASS" if ok else "FAIL"}] {name:<16} {detail}')
    ng = sum(1 for _, ok, _ in checks if ok is not True)
    print(f'  → {"전항목 통과" if ng == 0 else str(ng) + "항목 확인 필요"}'
          + (" (자동검출 불가 항목 포함 — 눈으로 확인)" if unverified else "") + "\n")


if __name__ == "__main__":
    main()
