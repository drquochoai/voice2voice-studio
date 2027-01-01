"""MCP server (stdio): lets AI agents create Vietnamese speech with the local cloned voices and dub videos.
Thin client of may_chu.py, so the model is loaded once and shared with the app window."""
import json, os, subprocess, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path
from typing import Annotated, Optional
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError      # lỗi loại khác bị SDK giấu mất lời giải thích
from pydantic import BaseModel, Field

GOC = Path(__file__).resolve().parents[2]
URL = f"http://127.0.0.1:{os.environ.get('CONG', 17860)}"
CHO = 45        # giây chờ tối đa mỗi lần gọi; lâu hơn thì trả job_id (nhiều ứng dụng AI cắt ở 60 giây)

mcp = MCPServer("voice2voice", instructions=(
    "Vietnamese text-to-speech with the user's own cloned voices, running locally. All paths are Windows paths (D:\\...). "
    "Audio only: create_speech. Voice-over on a video with known timings: dub_video, which places every line at its start time, "
    "speeds a line up slightly when it would overlap the next, and writes a NEW video plus .srt. "
    "Subtitle files (.srt, .vtt, .ass...) to audio, one or hundreds: read_subtitles, then subtitle_status. "
    "Videos in another language (files or links) to one video dubbed in the user's voice: dub_project, then dub_project_status. "
    "Roughly 5 s of audio per second of processing. If a result has status 'running', call check_job with its job_id. "
    "Write text the way it should be read; spell out drug names or English abbreviations phonetically if they are misread, "
    "then fix single sentences with redo_sentence. Tell the user the audio is AI-generated."))


def goi(duong, d=None, cho=30):
    rq = urllib.request.Request(URL + duong, json.dumps(d).encode() if d is not None else None, {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(rq, timeout=cho) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        try:
            chu = json.load(e)["detail"]
        except Exception:
            chu = str(e)
        raise ToolError(str(chu)) from None


def bao_dam():
    """Máy chủ chưa chạy thì mở (qua Windows, để nó sống tiếp sau khi agent thoát), chờ tới khi sẵn sàng."""
    het, da_mo = time.time() + 55, False
    while time.time() < het:
        try:
            s = goi("/api/trang_thai", cho=5)
            if s["may"] == "loi":
                raise ToolError("Speech engine failed to start: " + s["loi"])
            if s["may"] == "san_sang":
                return s
        except OSError:
            if not da_mo:
                da_mo = True
                f = str(GOC / "he_thong/cua_so/khoi_dong.ps1")
                f = f"{f[5].upper()}:" + f[6:].replace("/", "\\")
                subprocess.Popen(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", f, "-ChiMayChu"],
                                 cwd="/mnt/c", stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(0.5)
    raise ToolError("The speech engine is still starting. Try again in 30 seconds; if it keeps failing, ask the user to open BAM_VAO_DAY.bat.")


def gon(v):
    tt = {"xong": "done", "loi": "error", "dung": "stopped"}.get(v["trang_thai"], "running")
    r = dict(job_id=v["ma"], status=tt, voice=v["giong"])
    if tt == "done":
        r.update(files=v["ra"], duration_seconds=round(v["dai"], 2),
                 sentences=[dict(index=i, start=round(a, 2), end=round(b, 2), text=c) for i, (c, (a, b)) in enumerate(zip(v["cau"], v["moc_gio"]))])
        if v.get("luu_y"):
            r["warnings"] = v["luu_y"]
    elif tt == "error":
        r["error"] = v["loi"]
    elif tt == "running":
        r["progress"] = f"{len(v.get('xong', []))}/{len(v.get('cau', [])) or '?'} sentences"
        r["next"] = "Call check_job with this job_id."
    return r


def doi(ma):
    return gon(goi(f"/api/viec/{urllib.parse.quote(ma, safe='')}?cho={CHO}", cho=CHO + 15))


Voice = Annotated[Optional[str], Field(description="Voice name from list_voices. Omit for the user's default voice.")]
Speed = Annotated[float, Field(ge=0.6, le=1.5, description="1.0 = natural speed of the voice.")]


Preset = Annotated[Optional[str], Field(description="Sound preset name from list_voices (tuned by the user in the studio). Omit for the voice's default preset. 'Bản gốc' = no tuning.")]


@mcp.tool()
def list_voices() -> dict:
    """List the available cloned voices, their sound presets, and the defaults."""
    s = bao_dam()
    return dict(default=s["mac_dinh"], busy_training=s["train"] or None,
                voices=[dict(name=g["ten"], ready=g["san_sang"], trained=g["da_train"], language=g.get("tieng") or "Tiếng Việt", presets=["Bản gốc", *g["cau_hinh"]], default_preset=g["ch_mac_dinh"]) for g in s["giong"]])


@mcp.tool()
def create_speech(text: Annotated[str, Field(description="Text in the language of the voice (Vietnamese unless list_voices says otherwise). A new line gives a longer pause. Numbers and dates are read out automatically.")],
                  voice: Voice = None, preset: Preset = None, speed: Speed = 1.0,
                  output_dir: Annotated[Optional[str], Field(description="Absolute Windows folder for the files, e.g. the video project folder. Omit to use the voice's results folder.")] = None,
                  file_name: Annotated[Optional[str], Field(description="File name without extension. Existing files are never overwritten.")] = None) -> dict:
    """Turn text into speech. Returns Windows paths of .wav, .mp3 and .srt plus start/end time of every sentence, for placing in a video."""
    bao_dam()
    return doi(goi("/api/doc", dict(chu=text, giong=voice, cau_hinh=preset, toc_do=speed, noi=output_dir, ten=file_name))["ma"])


class Line(BaseModel):
    start: float = Field(ge=0, description="Second in the video at which this line starts.")
    text: str = Field(description="Vietnamese text to read.")


@mcp.tool()
def dub_video(video_path: Annotated[str, Field(description="Absolute Windows path of the source video. It is not modified.")],
              lines: Annotated[list[Line], Field(min_length=1, description="Narration lines with start times. For one continuous narration pass a single line with start 0.")],
              voice: Voice = None, preset: Preset = None, speed: Speed = 1.0,
              original_volume: Annotated[float, Field(ge=0, le=1, description="Volume kept for the video's own sound: 0 removes it, 0.15 keeps it as background.")] = 0.0,
              max_speedup: Annotated[float, Field(ge=1, le=1.6, description="How much a line may be sped up to fit before the next line starts.")] = 1.25,
              output_path: Annotated[Optional[str], Field(description="Absolute Windows path of the new video. Omit to save next to the source.")] = None) -> dict:
    """Read the lines aloud and put them into a copy of the video at the given times. Picture is not re-encoded. Returns the new video, .srt, real timings, and warnings if lines did not fit."""
    bao_dam()
    return doi(goi("/api/video", dict(video=video_path, doan=[x.model_dump() for x in lines], giong=voice, cau_hinh=preset, toc_do=speed,
                                      am_goc=original_volume, nhanh=max_speedup, dich=output_path))["ma"])


@mcp.tool()
def read_subtitles(paths: Annotated[list[str], Field(min_length=1, description="Absolute Windows paths of subtitle files, or folders to search recursively (.srt .vtt .ass .ssa .sub .sbv .lrc .smi .ttml .dfxp).")],
                   voice: Voice = None, preset: Preset = None, speed: Speed = 1.0,
                   keep_timing: Annotated[bool, Field(description="True: every line starts at its subtitle time, so the audio lines up with the video. False: read straight through.")] = True,
                   max_speedup: Annotated[float, Field(ge=1, le=2, description="How much a line may be sped up to fit before the next one.")] = 1.3,
                   output_dir: Annotated[Optional[str], Field(description="Absolute Windows folder for the results. Omit to use KET_QUA/<voice>/PHU_DE.")] = None,
                   translate: Annotated[bool, Field(description="True: subtitles in another language are translated into the voice's language first, with the translator the user chose in the app. False: read the text as written.")] = True,
                   redo: Annotated[bool, Field(description="Read again even if the same file with the same settings is already done.")] = False) -> dict:
    """Queue subtitle files to be read into .mp3, .wav and re-timed .srt. Returns at once; follow with subtitle_status. Files already done with the same settings are skipped."""
    bao_dam()
    r = goi("/api/phu_de", dict(file=paths, giong=voice, cau_hinh=preset, toc_do=speed, kieu="khop" if keep_timing else "lien", nhanh=max_speedup, noi=output_dir, lam_lai=redo, dich="" if translate else "khong"), cho=300)
    return dict(jobs=[gon_pd(x) for x in r["bai"]], failed=[dict(file=x["file"], error=x["loi"]) for x in r["hong"]])


def gon_pd(x):
    r = dict(job_id=x["ma"], name=x["ten"], status={"xong": "done", "loi": "error", "dung": "stopped", "cho": "queued"}.get(x["trang_thai"], "running"))
    if r["status"] == "done":
        r.update(files=x["ra"], duration_seconds=round(x["dai"] or 0, 2), late_lines=x["luu_y"])
    elif r["status"] == "error":
        r["error"] = x["loi"]
    elif x.get("dich"):
        r.update(status="translating", translated_lines="{}/{}".format(*x["dich"]))
    return r


@mcp.tool()
def subtitle_status(job_ids: Annotated[Optional[list[str]], Field(description="Job ids from read_subtitles. Omit for the most recent 1000.")] = None) -> dict:
    """Progress of queued subtitle files."""
    bao_dam()
    ds = [gon_pd(x) for x in goi("/api/phu_de?ma=" + urllib.parse.quote(",".join(job_ids or [])))]
    return dict(remaining=sum(x["status"] in ("queued", "translating", "running") for x in ds), jobs=ds)


def gon_da(p):
    """tt của từng video là mã nội bộ, đổi ra chữ cho AI."""
    tt = dict(cho="waiting", tai="downloading", nghe="transcribing", dich="translating", duyet="waiting for the user's review", doc="speaking", xong="done", loi="error")
    r = dict(project_id=p["ma"], name=p["ten"], voice=p["giong"], status="waiting for the user's review" if p["cho_nguoi"] else "merging" if p["dang_ghep"] else "running" if p["chay"] else "error" if p["loi"] else "stopped" if p["can"] else "done", folder=p["thu_muc"],
             clips=[dict(name=c["ten"], status=tt[c["tt"]], late_lines=c["luu_y"], **({"error": c["chu"]} if c["tt"] == "loi" else {})) for c in p["ds"]])
    if p["loi"]:
        r["error"] = p["loi"]
    if r["status"] == "done" and p["ghep"]:
        r.update(files=p["ra"], duration_seconds=p["dai"])
    return r


@mcp.tool()
def dub_project(videos: Annotated[list[str], Field(min_length=1, description="Videos in playing order: absolute Windows paths of files or folders, or http(s) links of single videos the user is allowed to reuse. Sources are not modified.")],
                name: Annotated[Optional[str], Field(description="Project name, also the name of the merged video.")] = None, voice: Voice = None, preset: Preset = None,
                original_volume: Annotated[float, Field(ge=0, le=1, description="Volume kept for the original sound under the new voice.")] = 0.1,
                merge: Annotated[bool, Field(description="True: join all clips into one video. False: one dubbed video per clip.")] = True,
                review: Annotated[bool, Field(description="True: stop after translating so the user can check the lines in the app before they are spoken.")] = False) -> dict:
    """Transcribe, translate, dub and merge many videos into one. Runs in the background and returns at once; follow with dub_project_status."""
    bao_dam()
    d = dict(ten=name, cau_hinh=preset or "", am_goc=original_volume, ghep=merge, duyet=review)
    p = goi("/api/du_an", {**d, **({"giong": voice} if voice else {})}); hong = []
    for x in videos:        # từng cái một để giữ đúng thứ tự
        link = x.lower().startswith(("http://", "https://")); r = goi(f"/api/du_an/{p['ma']}/them", dict(link=[dict(url=x, ten=f"video {len(p['ds']) + 1}")]) if link else dict(file=[x]), cho=300); p = r; hong += r["hong"]
    if not p["ds"]:
        goi(f"/api/du_an/{p['ma']}/xoa", {}); raise ToolError("No usable video. " + " ".join(hong))
    return {**gon_da(goi(f"/api/du_an/{p['ma']}/chay", {})), "failed": hong}


@mcp.tool()
def dub_project_status(project_id: Annotated[Optional[str], Field(description="Id from dub_project. Omit to list all projects.")] = None) -> dict:
    """Progress of dubbing projects."""
    bao_dam()
    return dict(projects=[gon_da(p) for p in goi("/api/du_an") if project_id in (None, p["ma"])])


@mcp.tool()
def check_job(job_id: str) -> dict:
    """Wait (up to 45 s) for a running job and return its result."""
    bao_dam()
    return doi(job_id)


@mcp.tool()
def redo_sentence(job_id: str, index: Annotated[int, Field(ge=0, description="Sentence index from the result.")],
                  new_text: Annotated[Optional[str], Field(description="Replacement wording. Omit to read the same words again with a different take.")] = None) -> dict:
    """Re-read one sentence of a finished job and rebuild its files at the same paths. Other sentences stay identical; later timings may shift."""
    bao_dam()
    goi(f"/api/viec/{urllib.parse.quote(job_id, safe='')}/doc_lai", dict(cau=index, chu=new_text))
    return doi(job_id)


if __name__ == "__main__":
    mcp.run()
