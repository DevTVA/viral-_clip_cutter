from google import genai
import subprocess
import os
import time
from pathlib import Path
from backend.config import DOWNLOAD_DIR, get_api_key

def extract_audio(video_path: str) -> str:
    """Trích xuất file audio chất lượng thấp (16kHz, mono) từ video để gửi AI xử lý."""
    video_path_obj = Path(video_path)
    audio_path = video_path_obj.parent / f"{video_path_obj.stem}_temp_audio.mp3"
    
    # Xóa file audio cũ nếu có
    if audio_path.exists():
        os.remove(audio_path)
        
    # Lệnh ffmpeg trích xuất audio, thêm -loglevel error để tránh tràn bộ đệm pipe
    cmd = [
        'ffmpeg',
        '-y',
        '-loglevel', 'error',
        '-i', video_path,
        '-vn',             # Không lấy video
        '-acodec', 'libmp3lame',
        '-ar', '16000',    # Tần số lấy mẫu 16kHz tối ưu cho Speech-to-Text
        '-ac', '1',        # Mono channel
        str(audio_path)
    ]
    
    try:
        subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
        return str(audio_path)
    except subprocess.CalledProcessError as e:
        print(f"Error extracting audio: {e.stderr.decode('utf-8', errors='ignore')}")
        raise e

def clean_srt_content(raw_content: str) -> str:
    """Làm sạch nội dung SRT trả về từ Gemini (loại bỏ codeblocks markdown nếu có)."""
    text = raw_content.strip()
    
    # Loại bỏ codeblock ```srt hoặc ```
    if text.startswith("```"):
        # Tìm dòng thứ hai và cắt
        lines = text.split("\n")
        if lines[0].startswith("```"):
            lines = lines[1:]
        if lines[-1].startswith("```"):
            lines = lines[:-1]
        text = "\n".join(lines).strip()
        
    return text

def transcribe_audio_to_srt(audio_path: str, api_key: str) -> str:
    """Tải file audio lên Gemini API và nhận dạng giọng nói ra file SRT câu ngắn."""
    if not api_key:
        raise ValueError("Gemini API Key is missing.")
        
    client = genai.Client(api_key=api_key)
    
    print(f"[transcriber] Uploading audio to Gemini: {audio_path}...")
    audio_file = client.files.upload(file=audio_path)
    print(f"[transcriber] Uploaded file name: {audio_file.name}")
    
    # Chờ file xử lý xong trên cloud
    while True:
        state = audio_file.state
        state_str = state.name if hasattr(state, 'name') else str(state)
        if state_str != "PROCESSING":
            break
        print("[transcriber] Processing audio on Gemini cloud...")
        time.sleep(1)
        audio_file = client.files.get(name=audio_file.name)
        
    state_str = audio_file.state.name if hasattr(audio_file.state, 'name') else str(audio_file.state)
    if state_str == "FAILED":
        raise Exception("Audio file processing failed on Gemini cloud.")
        
    try:
        prompt = """
Hãy nghe file âm thanh này, tự động nhận diện ngôn ngữ được nói (Tiếng Việt, Tiếng Anh, v.v.) và tạo ra một file phụ đề SubRip (SRT) chính xác bằng chính ngôn ngữ đó.
Yêu cầu định dạng phụ đề:
1. Mỗi dòng phụ đề PHẢI cực kỳ ngắn (chỉ chứa từ 2 đến 4 từ). Điều này rất quan trọng để hiển thị chữ to, sinh động trên màn hình dọc của điện thoại (Reels/TikTok).
2. Thời gian của phụ đề phải khớp chính xác đến từng từ ngữ phát âm trong âm thanh.
3. Không dịch sang ngôn ngữ khác, hãy ghi lại chính xác những gì người nói phát âm bằng ngôn ngữ gốc của họ.
4. Chỉ trả về nội dung của file phụ đề SRT thuần túy. Không thêm lời mở đầu, kết luận hay bất kỳ giải thích nào. Không dùng codeblock markdown (như ```srt).
"""
        
        # Lấy danh sách các model khả dụng từ API key của người dùng để chọn model phù hợp
        available_models = []
        try:
            for m in client.models.list():
                name = m.name
                if name.startswith("models/"):
                    name = name[len("models/"):]
                available_models.append(name)
            print(f"[transcriber] Available models: {available_models}")
        except Exception as e_list:
            print(f"[transcriber] List models failed: {e_list}. Fallback to default list.")
            available_models = ["gemini-2.5-flash", "gemini-2.0-flash", "gemini-1.5-flash-latest", "gemini-1.5-flash", "gemini-1.5-pro"]

        # Danh sách model theo thứ tự ưu tiên (thêm gemini-1.5-pro và gemini-2.5-pro làm phương án dự phòng cao cấp)
        preferred_models = ["gemini-2.5-flash", "gemini-2.0-flash", "gemini-1.5-flash-latest", "gemini-1.5-flash", "gemini-1.5-pro", "gemini-2.5-pro"]
        chosen_model = None
        for pm in preferred_models:
            if pm in available_models:
                chosen_model = pm
                break
        
        if not chosen_model:
            # Chọn model flash có trong list, nếu không có thì mặc định gemini-2.5-flash
            flash_models = [model_name for model_name in available_models if "flash" in model_name]
            chosen_model = flash_models[0] if flash_models else (available_models[0] if available_models else "gemini-2.5-flash")

        print(f"[transcriber] Chosen model for speech-to-text: {chosen_model}")

        # Định nghĩa hàm gọi API có cơ chế retry tự động khi gặp lỗi 503 / 429 tạm thời
        def generate_content_with_retry(model_name, contents_list, max_retries=3):
            delay = 2
            for attempt in range(max_retries):
                try:
                    res = client.models.generate_content(
                        model=model_name,
                        contents=contents_list
                    )
                    return res
                except Exception as e:
                    err_msg = str(e).upper()
                    # Nhận diện các lỗi quá tải tạm thời (503 Unavailable) hoặc giới hạn băng thông (429 Rate Limit)
                    if "503" in err_msg or "UNAVAILABLE" in err_msg or "429" in err_msg or "RESOURCE_EXHAUSTED" in err_msg or "RATE_LIMIT" in err_msg:
                        print(f"[transcriber] Model {model_name} returned temporary error: {e}. Retrying in {delay} seconds (Attempt {attempt+1}/{max_retries})...")
                        time.sleep(delay)
                        delay *= 2
                    else:
                        # Lỗi cố định (như 404 Model Not Found, 400 Bad API Key), ném lỗi ngay để chuyển model khác
                        raise e
            # Lần thử cuối cùng ngoài vòng lặp
            return client.models.generate_content(
                model=model_name,
                contents=contents_list
            )

        try:
            response = generate_content_with_retry(chosen_model, [audio_file, prompt])
            return clean_srt_content(response.text)
        except Exception as e_main:
            print(f"[transcriber] Failed with {chosen_model}: {e_main}. Trying fallbacks...")
            # Thử gọi tuần tự các model dự phòng còn lại
            for fallback_model in preferred_models:
                if fallback_model == chosen_model:
                    continue
                try:
                    print(f"[transcriber] Trying fallback model: {fallback_model}...")
                    response = generate_content_with_retry(fallback_model, [audio_file, prompt])
                    return clean_srt_content(response.text)
                except Exception as e_fb:
                    print(f"[transcriber] Fallback {fallback_model} failed: {e_fb}")
            raise e_main
        
    finally:
        # Xóa file trên cloud để dọn dẹp tài nguyên
        try:
            print(f"[transcriber] Cleaning up cloud file {audio_file.name}...")
            client.files.delete(name=audio_file.name)
        except Exception as e:
            print(f"Error deleting cloud file: {e}")
            
        # Xóa file audio tạm thời ở local
        if os.path.exists(audio_path):
            os.remove(audio_path)
