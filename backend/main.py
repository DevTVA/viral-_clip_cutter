import os
import shutil
import uuid
from fastapi import FastAPI, HTTPException, Header, BackgroundTasks
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel
from pathlib import Path

from backend.config import DOWNLOAD_DIR, OUTPUT_DIR, FRONTEND_DIR, get_api_key
from backend.downloader import get_video_info, download_video_section, clean_filename
from backend.analyzer import analyze_transcript
from backend.transcriber import extract_audio, transcribe_audio_to_srt
from backend.video_processor import process_video_to_916

app = FastAPI(title="ViralClip Cutter API")

# Serve thư mục output để download video thành phẩm
app.mount("/video-output", StaticFiles(directory=str(OUTPUT_DIR)), name="output")

# Khai báo các Pydantic Models cho API
class AnalyzeRequest(BaseModel):
    url: str
    api_key: str = ""

class ProcessRequest(BaseModel):
    url: str
    start_time: float
    end_time: float
    mode: str = "blur"  # "blur" hoặc "crop"
    enable_subtitles: bool = True
    color_filter: str = "none"  # "none", "cinematic", "warm", "cool", "vintage", "grayscale"
    crop_black_bars: bool = False
    enable_outro: bool = False
    api_key: str = ""
    title: str = "viral_clip"

# Dọn dẹp thư mục downloads định kỳ hoặc sau khi xử lý xong
def cleanup_temp_files(video_path: str):
    """Xóa file video gốc tạm thời sau khi xử lý xong."""
    try:
        if video_path and os.path.exists(video_path):
            os.remove(video_path)
            print(f"[cleanup] Deleted temporary video: {video_path}")
    except Exception as e:
        print(f"[cleanup] Error deleting temporary file {video_path}: {e}")

@app.post("/api/analyze")
async def api_analyze(request: AnalyzeRequest):
    """Nhận URL YouTube, tải thông tin và đề xuất các phân cảnh viral."""
    url = request.url.strip()
    if not url:
        raise HTTPException(status_code=400, detail="Vui lòng nhập đường dẫn YouTube.")
    
    # Sử dụng API key truyền lên từ client hoặc từ biến môi trường
    api_key = get_api_key(request.api_key)
    
    print(f"[API] Analyzing video: {url}")
    
    # 1. Tải thông tin video & transcript
    video_info = get_video_info(url)
    if not video_info.get('success'):
        raise HTTPException(
            status_code=400, 
            detail=f"Không thể lấy thông tin video: {video_info.get('error')}"
        )
    
    # 2. Nếu có transcript và API Key, tiến hành phân tích bằng AI
    suggestions = []
    has_ai_suggestions = False
    
    if video_info.get('has_transcript') and api_key:
        print("[API] Subtitles found. Analyzing with Gemini AI...")
        analysis_result = analyze_transcript(
            video_info['transcript_text'], 
            video_info['title'], 
            api_key
        )
        if analysis_result.get('success'):
            suggestions = analysis_result.get('suggestions', [])
            has_ai_suggestions = True
        else:
            print(f"[API] AI Analysis failed: {analysis_result.get('error')}")
            
    # 3. Tạo các gợi ý mặc định nếu không có transcript hoặc phân tích AI thất bại
    if not suggestions:
        duration = video_info.get('duration', 0)
        # Gợi ý mặc định (35 giây đầu, 35 giây giữa nếu video đủ dài)
        if duration > 45:
            suggestions = [
                {
                    "title": "Sự thật bất ngờ ngay 35 giây đầu video này! 😲",
                    "start_time": 10.0,
                    "end_time": 45.0,
                    "start_time_str": "00:00:10",
                    "end_time_str": "00:00:45",
                    "duration": 35,
                    "hook": "Đoạn giới thiệu nội dung chính",
                    "viral_reason": "Đoạn giới thiệu ban đầu thu hút khán giả bằng nội dung tổng quan."
                }
            ]
            if duration > 90:
                suggestions.append({
                    "title": "Khoảnh khắc tranh cãi gay gắt nhất của video! 🔥",
                    "start_time": float(duration // 2 - 17),
                    "end_time": float(duration // 2 + 18),
                    "start_time_str": f"00:{int((duration // 2 - 17)//60):02d}:{int((duration // 2 - 17)%60):02d}",
                    "end_time_str": f"00:{int((duration // 2 + 18)//60):02d}:{int((duration // 2 + 18)%60):02d}",
                    "duration": 35,
                    "hook": "Đi thẳng vào vấn đề chính",
                    "viral_reason": "Phần giữa chứa thông tin giải thích chi tiết, lý luận cốt lõi."
                })
        else:
            # Video quá ngắn, chọn toàn bộ video
            suggestions = [
                {
                    "title": "Sự thật đằng sau toàn bộ video này là gì? 🤫",
                    "start_time": 0.0,
                    "end_time": float(duration),
                    "start_time_str": "00:00:00",
                    "end_time_str": f"00:{int(duration//60):02d}:{int(duration%60):02d}",
                    "duration": int(duration),
                    "hook": "Bắt đầu video",
                    "viral_reason": "Video gốc vốn đã ngắn, thích hợp làm Reel trực tiếp."
                }
            ]

    return {
        "title": video_info['title'],
        "duration": video_info['duration'],
        "duration_str": video_info['duration_str'],
        "thumbnail": video_info['thumbnail'],
        "uploader": video_info['uploader'],
        "has_transcript": video_info['has_transcript'],
        "has_ai_suggestions": has_ai_suggestions,
        "suggestions": suggestions
    }

def get_youtube_srt_subtitles(transcript_list: list, start_time: float, end_time: float) -> str:
    """
    Lấy các phân cảnh phụ đề từ YouTube transcript nằm trong khoảng [start_time, end_time],
    sau đó định dạng và chia nhỏ thành các dòng phụ đề ngắn (2-4 từ) để hiển thị đẹp mắt.
    """
    if not transcript_list:
        return ""
        
    segments_with_duration = []
    for i, seg in enumerate(transcript_list):
        seg_start = seg['start']
        # Tính toán thời gian kết thúc
        if i < len(transcript_list) - 1:
            seg_end = transcript_list[i+1]['start']
        else:
            seg_end = seg_start + 4.0
            
        # Giới hạn thời gian tối đa cho 1 segment
        if seg_end - seg_start > 5.0:
            seg_end = seg_start + 4.0
            
        # Lấy rộng ra 2 giây trước phân đoạn để tránh mất chữ ở đầu
        if seg_start >= start_time - 2.0 and seg_start <= end_time:
            segments_with_duration.append({
                'start': seg_start,
                'end': seg_end,
                'text': seg['text']
            })
            
    srt_lines = []
    index = 1
    
    for seg in segments_with_duration:
        words = seg['text'].split()
        if not words:
            continue
            
        seg_duration = seg['end'] - seg['start']
        # Chia nhỏ mỗi dòng phụ đề chỉ chứa khoảng 3 từ để khớp với định dạng Reels
        words_per_chunk = 3
        chunks = [words[i:i + words_per_chunk] for i in range(0, len(words), words_per_chunk)]
        
        num_chunks = len(chunks)
        chunk_duration = seg_duration / num_chunks
        
        for j, chunk in enumerate(chunks):
            chunk_text = " ".join(chunk)
            chunk_start = seg['start'] + j * chunk_duration
            chunk_end = chunk_start + chunk_duration
            
            # Đổi sang thời gian tương đối của clip
            rel_start = max(0.0, chunk_start - start_time)
            rel_end = max(0.0, chunk_end - start_time)
            
            clip_duration = end_time - start_time
            if rel_start >= clip_duration:
                continue
            if rel_end > clip_duration:
                rel_end = clip_duration
                
            if rel_end <= rel_start:
                continue
                
            def format_time(seconds: float) -> str:
                m, s = divmod(seconds, 60)
                h, m = divmod(m, 60)
                ms = int((s - int(s)) * 1000)
                return f"{int(h):02d}:{int(m):02d}:{int(s):02d},{ms:03d}"
                
            srt_lines.append(f"{index}")
            srt_lines.append(f"{format_time(rel_start)} --> {format_time(rel_end)}")
            srt_lines.append(chunk_text)
            srt_lines.append("")
            index += 1
            
    return "\n".join(srt_lines)

@app.post("/api/process")
async def api_process(request: ProcessRequest, background_tasks: BackgroundTasks):
    """Tải đoạn video, chuyển 9:16 dọc, tạo phụ đề và burn phụ đề vào video."""
    url = request.url.strip()
    if not url:
        raise HTTPException(status_code=400, detail="Vui lòng nhập đường dẫn YouTube.")
        
    api_key = get_api_key(request.api_key)
    
    # 1. Tạo tên file tạm thời và tên file đầu ra
    unique_id = uuid.uuid4().hex[:8]
    safe_title = clean_filename(request.title)
    
    temp_video_filename = f"temp_{unique_id}.mp4"
    output_video_filename = f"{safe_title}_{unique_id}.mp4"
    
    temp_video_path = None
    
    try:
        # 2. Tải đoạn video chỉ định
        print(f"[API] Downloading segment from {request.start_time}s to {request.end_time}s...")
        temp_video_path = download_video_section(
            url, 
            request.start_time, 
            request.end_time, 
            temp_video_filename
        )
        print(f"[API] Segment downloaded to: {temp_video_path}")
        
        # 3. Tạo phụ đề nếu được yêu cầu
        srt_content = None
        if request.enable_subtitles:
            # Lấy thông tin video bao gồm phụ đề YouTube
            video_info = get_video_info(url)
            
            # Ưu tiên nhận dạng bằng Gemini nếu có API key
            if api_key:
                try:
                    print("[API] Extracting audio for subtitle generation...")
                    temp_audio_path = extract_audio(temp_video_path)
                    
                    print("[API] Transcribing audio via Gemini API...")
                    srt_content = transcribe_audio_to_srt(temp_audio_path, api_key)
                    
                    # Kiểm tra nếu kết quả từ Gemini trống hoặc không chứa timeline hợp lệ
                    if not srt_content or len(srt_content.strip()) < 10 or '-->' not in srt_content:
                        print("[API] Gemini transcript is empty or invalid. Falling back to YouTube transcript...")
                        if video_info.get('success') and video_info.get('has_transcript'):
                            srt_content = get_youtube_srt_subtitles(video_info['transcript'], request.start_time, request.end_time)
                            print("[API] Fallback to YouTube transcript subtitles successful.")
                        else:
                            print("[API] No YouTube transcript available. Subtitles will be empty.")
                    else:
                        print("[API] Subtitles generated successfully via Gemini.")
                except Exception as e:
                    print(f"[API] Gemini transcribing failed: {e}. Falling back to YouTube transcript...")
                    if video_info.get('success') and video_info.get('has_transcript'):
                        srt_content = get_youtube_srt_subtitles(video_info['transcript'], request.start_time, request.end_time)
                        print("[API] Fallback to YouTube transcript subtitles successful.")
                    else:
                        err_msg = str(e)
                        if "429" in err_msg or "RESOURCE_EXHAUSTED" in err_msg or "RATE_LIMIT" in err_msg:
                            raise HTTPException(
                                status_code=429,
                                detail="Tài khoản Gemini Free Tier của bạn tạm thời hết lượt yêu cầu (Quota Limit). Vui lòng thử lại sau 1 phút, hoặc chuyển sang dùng API Key khác để tiếp tục."
                            )
                        elif "503" in err_msg or "UNAVAILABLE" in err_msg:
                            raise HTTPException(
                                status_code=503,
                                detail="Máy chủ Gemini của Google hiện đang bị quá tải (503 Service Unavailable). Vui lòng thử lại sau vài giây."
                            )
                        else:
                            raise HTTPException(
                                status_code=400,
                                detail=f"Lỗi nhận dạng giọng nói Gemini: {err_msg}"
                            )
            else:
                # Không có API key, tự động dùng transcript của YouTube nếu có
                if video_info.get('success') and video_info.get('has_transcript'):
                    srt_content = get_youtube_srt_subtitles(video_info['transcript'], request.start_time, request.end_time)
                    print("[API] Subtitles generated successfully via YouTube transcript.")
                else:
                    raise HTTPException(
                        status_code=400, 
                        detail="Cần có Gemini API Key để thực hiện nhận dạng giọng nói tạo phụ đề (video này không có sẵn phụ đề YouTube)."
                    )
            
        # 4. Xử lý video (crop/blur + add subtitles + color filter + outro)
        print(f"[API] Processing video format ({request.mode}), filter ({request.color_filter}), crop_black_bars ({request.crop_black_bars}), enable_outro ({request.enable_outro}) and embedding subtitles...")
        final_video_path = process_video_to_916(
            temp_video_path,
            output_video_filename,
            mode=request.mode,
            srt_content=srt_content,
            color_filter=request.color_filter,
            crop_black_bars=request.crop_black_bars,
            enable_outro=request.enable_outro
        )
        print(f"[API] Video processing completed: {final_video_path}")
        
        # 5. Đăng ký background task để dọn dẹp file tạm sau khi phản hồi API
        background_tasks.add_task(cleanup_temp_files, temp_video_path)
        
        # Trả về đường dẫn để client download
        video_url = f"/video-output/{output_video_filename}"
        return {
            "success": True,
            "video_url": video_url,
            "filename": output_video_filename,
            "title": request.title
        }
        
    except Exception as e:
        # Nếu lỗi xảy ra, đảm bảo dọn dẹp file tạm
        if temp_video_path and os.path.exists(temp_video_path):
            try:
                os.remove(temp_video_path)
            except:
                pass
        raise HTTPException(
            status_code=500, 
            detail=f"Quá trình xử lý video thất bại: {str(e)}"
        )

# Phục vụ file tĩnh của Frontend
# Lưu ý: Ta mount StaticFiles ở cuối để tránh ghi đè các API route
if os.path.exists(FRONTEND_DIR):
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
else:
    # Nếu chưa có thư mục frontend, tạo route mặc định
    @app.get("/")
    async def index():
        return {"message": "ViralClip Cutter API is running. Frontend directory is empty."}
