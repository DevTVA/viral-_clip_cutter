import yt_dlp
import os
import json
import re
import subprocess
from pathlib import Path
from backend.config import DOWNLOAD_DIR, OUTPUT_DIR

def get_local_folder_info(folder_path: str) -> dict:
    """Đọc thông tin tệp video và văn bản trong thư mục cục bộ (hỗ trợ tìm kiếm đệ quy)."""
    import shutil
    
    p = Path(folder_path)
    if not p.is_dir():
        return {'success': False, 'error': f"Đường dẫn không phải thư mục: {folder_path}"}
        
    # 1. Tìm tệp video đệ quy
    video_extensions = ['.mp4', '.webm', '.mkv', '.avi']
    video_file = None
    for ext in video_extensions:
        files = list(p.rglob(f"*{ext}"))
        files = [f for f in files if "final_clips" not in f.parts and "downloads" not in f.parts]
        if files:
            video_file = files[0]
            break
            
    if not video_file:
        return {'success': False, 'error': f"Không tìm thấy tệp video (.mp4, .webm) trong thư mục {folder_path} hoặc các thư mục con."}
        
    # Đo độ dài video cục bộ bằng ffprobe
    duration = get_video_duration(str(video_file))
    
    # 2. Tìm tệp văn bản câu chuyện (.txt) đệ quy trong cùng thư mục chứa file video đó
    video_dir = video_file.parent
    txt_files = list(video_dir.glob("*.txt"))
    if not txt_files:
        txt_files = list(p.rglob("*.txt"))
        
    story_text = ""
    title = video_file.stem
    
    if txt_files:
        txt_path = txt_files[0]
        try:
            with open(txt_path, 'r', encoding='utf-8', errors='ignore') as f:
                lines = f.readlines()
                
            # Đọc tiêu đề (dòng bắt đầu bằng Title: hoặc dòng đầu tiên)
            for line in lines:
                line_strip = line.strip()
                if line_strip.lower().startswith("title:"):
                    title = line_strip[6:].strip()
                    break
            else:
                # Lấy dòng đầu tiên không trống làm tiêu đề
                for line in lines:
                    if line.strip():
                        title = line.strip()
                        break
            
            # Đọc toàn bộ nội dung văn bản làm transcript
            story_text = "".join(lines)
        except Exception as txt_err:
            print(f"Error reading txt file: {txt_err}")
            
    # 3. Tìm tệp ảnh thumbnail
    thumbnail_url = ""
    images_dir = video_dir / "images"
    image_file = None
    if images_dir.is_dir():
        img_files = list(images_dir.glob("*.jpg")) + list(images_dir.glob("*.png"))
        if img_files:
            thumbnail_files = [f for f in img_files if "thumbnail" in f.name.lower()]
            image_file = thumbnail_files[0] if thumbnail_files else img_files[0]
    else:
        img_files = list(video_dir.glob("*.jpg")) + list(video_dir.glob("*.png"))
        if img_files:
            image_file = img_files[0]
        else:
            img_files = list(p.rglob("*.jpg")) + list(p.rglob("*.png"))
            if img_files:
                image_file = img_files[0]
            
    if image_file:
        # Copy file ảnh sang OUTPUT_DIR để main.py static server có thể serve được qua web URL
        try:
            temp_thumb_name = f"thumb_{video_file.stem}{image_file.suffix}"
            temp_thumb_path = OUTPUT_DIR / temp_thumb_name
            shutil.copy(str(image_file), str(temp_thumb_path))
            thumbnail_url = f"/video-output/{temp_thumb_name}"
        except Exception as copy_err:
            print(f"Error copying thumbnail: {copy_err}")
            
    if not thumbnail_url:
        thumbnail_url = "https://images.unsplash.com/photo-1611162617213-7d7a39e9b1d7?w=500"
        
    return {
        'success': True,
        'video_id': video_file.stem,
        'title': title,
        'duration': duration,
        'duration_str': f"{int(duration)//60:02d}:{int(duration)%60:02d}",
        'thumbnail': thumbnail_url,
        'uploader': 'Thư mục cục bộ',
        'has_transcript': len(story_text.strip()) > 0,
        'transcript': [],
        'transcript_text': story_text,
        'is_local': True,
        'local_video_path': str(video_file)
    }

def clean_filename(title: str) -> str:
    """Loại bỏ ký tự đặc biệt trong tiêu đề video để đặt tên file an toàn."""
    return re.sub(r'[\\/*?:"<>| ]', '_', title)[:50]

def get_video_duration(video_path: str) -> float:
    """Lấy độ dài thực tế của file video bằng ffprobe."""
    cmd = [
        'ffprobe',
        '-v', 'error',
        '-show_entries', 'format=duration',
        '-of', 'default=noprint_wrappers=1:nokey=1',
        video_path
    ]
    try:
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=True)
        return float(result.stdout.strip())
    except Exception as e:
        print(f"Error getting video duration with ffprobe: {e}")
        return 0.0

def parse_vtt(vtt_text: str) -> list:
    """Parse nội dung WebVTT thành danh sách các segment phụ đề."""
    transcript_data = []
    # Tách các block bằng dòng trống
    blocks = re.split(r'\n\s*\n', vtt_text.strip())
    for block in blocks:
        lines = [l.strip() for l in block.split('\n') if l.strip()]
        if len(lines) >= 2:
            # Dòng đầu chứa thời gian: e.g. 00:00:01.000 --> 00:00:04.000
            time_line = lines[0]
            # Nếu có ID (chỉ số dòng) ở dòng 0, thì dòng 1 mới là thời gian
            if '-->' not in time_line and len(lines) >= 3:
                time_line = lines[1]
                text_lines = lines[2:]
            else:
                text_lines = lines[1:]
                
            times = time_line.split('-->')
            if len(times) == 2:
                start_str = times[0].strip()
                # Định dạng thời gian: HH:MM:SS.mmm hoặc MM:SS.mmm
                match = re.match(r'(?:(\d+):)?(\d+):(\d+)\.(\d+)', start_str)
                if match:
                    h, m, s, ms = match.groups()
                    h_val = int(h) if h else 0
                    m_val = int(m)
                    s_val = int(s)
                    ms_val = int(ms)
                    t_start = h_val * 3600 + m_val * 60 + s_val + ms_val / 1000.0
                    
                    # Ghép các dòng text và làm sạch HTML tag
                    text = " ".join(text_lines).strip()
                    text = re.sub(r'<[^>]*>', '', text)
                    if text:
                        m_int, s_int = divmod(int(t_start), 60)
                        h_int, m_int = divmod(m_int, 60)
                        time_str = f"{h_int:02d}:{m_int:02d}:{s_int:02d}"
                        transcript_data.append({
                            'start': t_start,
                            'time_str': time_str,
                            'text': text
                        })
    return transcript_data

def get_video_info(url: str) -> dict:
    """Lấy thông tin cơ bản và transcript tự động của video từ YouTube hoặc Thư mục cục bộ."""
    url = url.strip()
    if os.path.isdir(url):
        return get_local_folder_info(url)
        
    ydl_opts = {
        'skip_download': True,
        'writesubtitles': True,
        'writeautomaticsub': True,
        'subtitleslangs': ['vi', 'en', 'ja', 'ko', 'zh-Hans'], # Tải các ngôn ngữ phổ biến
        'quiet': True,
        'no_warnings': True,
        'nocheckcertificate': True,
        'youtube_include_dash_manifest': False,
        'extractor_args': {
            'youtube': {
                'player_client': ['android', 'web']
            }
        },
        'js_runtimes': {'node': {}},
        'remote_components': 'ejs:github'
    }
    
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
            
            # Trích xuất thông tin cần thiết
            video_id = info.get('id', '')
            title = info.get('title', 'Unknown Video')
            duration = info.get('duration', 0) # giây
            thumbnail = info.get('thumbnail', '')
            uploader = info.get('uploader', 'Unknown Creator')
            
            # Thử lấy transcript (subtitles)
            transcript_data = []
            subtitles = info.get('subtitles', {})
            auto_subs = info.get('automatic_captions', {})
            
            # Ưu tiên subtitle do người dùng tải lên, sau đó mới tới auto subs
            chosen_sub_lang = None
            chosen_sub_dict = None
            
            # Chọn ngôn ngữ (ưu tiên vi, rồi en - hỗ trợ vi-VN, en-US, v.v.)
            for lang_prefix in ['vi', 'en']:
                # Duyệt phụ đề thủ công trước
                for key in subtitles.keys():
                    if key.lower().startswith(lang_prefix):
                        chosen_sub_lang = key
                        chosen_sub_dict = subtitles
                        break
                if chosen_sub_lang:
                    break
            
            if not chosen_sub_lang:
                for lang_prefix in ['vi', 'en']:
                    # Duyệt phụ đề tự động dịch/tạo của YouTube
                    for key in auto_subs.keys():
                        if key.lower().startswith(lang_prefix):
                            chosen_sub_lang = key
                            chosen_sub_dict = auto_subs
                            break
                    if chosen_sub_lang:
                        break
            
            # Nếu không có vi hoặc en, chọn ngôn ngữ đầu tiên có sẵn
            if not chosen_sub_lang:
                if subtitles:
                    chosen_sub_lang = list(subtitles.keys())[0]
                    chosen_sub_dict = subtitles
                elif auto_subs:
                    chosen_sub_lang = list(auto_subs.keys())[0]
                    chosen_sub_dict = auto_subs
            
            transcript_text = ""
            if chosen_sub_lang and chosen_sub_dict:
                # Tải file transcript dạng JSON hoặc VTT để parse
                formats = chosen_sub_dict[chosen_sub_lang]
                json3_format = next((f for f in formats if f.get('ext') == 'json3'), None)
                vtt_format = next((f for f in formats if f.get('ext') == 'vtt'), None)
                
                import requests
                if json3_format:
                    try:
                        r = requests.get(json3_format['url'], timeout=10)
                        if r.status_code == 200:
                            data = r.json()
                            events = data.get('events', [])
                            for ev in events:
                                t_start = ev.get('tStartMs', 0) / 1000.0
                                m, s = divmod(int(t_start), 60)
                                h, m = divmod(m, 60)
                                time_str = f"{h:02d}:{m:02d}:{s:02d}"
                                
                                segments = ev.get('segs', [])
                                text = "".join([s.get('utf8', '') for s in segments]).strip()
                                text = text.replace('\n', ' ')
                                if text and text != '\n':
                                    transcript_data.append({
                                        'start': t_start,
                                        'time_str': time_str,
                                        'text': text
                                    })
                    except Exception as e:
                        print(f"Error fetching json3 transcript: {e}")
                
                # Nếu không tải được JSON3, chuyển sang tải VTT
                if not transcript_data and vtt_format:
                    try:
                        r = requests.get(vtt_format['url'], timeout=10)
                        if r.status_code == 200:
                            transcript_data = parse_vtt(r.text)
                            print(f"[downloader] Parsed {len(transcript_data)} segments from YouTube WebVTT transcript.")
                    except Exception as e:
                        print(f"Error fetching vtt transcript: {e}")
            
            # Tạo chuỗi transcript tổng hợp để gửi AI
            if transcript_data:
                transcript_text = "\n".join([f"[{item['time_str']}] {item['text']}" for item in transcript_data])
            
            return {
                'success': True,
                'video_id': video_id,
                'title': title,
                'duration': duration,
                'duration_str': f"{int(duration)//60:02d}:{int(duration)%60:02d}",
                'thumbnail': thumbnail,
                'uploader': uploader,
                'has_transcript': len(transcript_data) > 0,
                'transcript': transcript_data,
                'transcript_text': transcript_text,
                'lang': chosen_sub_lang
            }
            
    except Exception as e:
        return {
            'success': False,
            'error': str(e)
        }

def download_video_section(url: str, start_time: float, end_time: float, output_filename: str) -> str:
    """Tải và cắt video từ YouTube hoặc cắt trực tiếp tệp video từ Thư mục cục bộ."""
    url = url.strip()
    if os.path.isdir(url):
        p = Path(url)
        video_extensions = ['.mp4', '.webm', '.mkv', '.avi']
        video_file = None
        for ext in video_extensions:
            files = list(p.rglob(f"*{ext}"))
            files = [f for f in files if "final_clips" not in f.parts and "downloads" not in f.parts]
            if files:
                video_file = files[0]
                break
                
        if not video_file:
            raise FileNotFoundError(f"Không tìm thấy tệp video cục bộ trong thư mục {url} hoặc thư mục con.")
            
        target_path = DOWNLOAD_DIR / output_filename
        expected_duration = end_time - start_time
        
        print(f"[downloader] Cắt trực tiếp video cục bộ từ {start_time}s đến {end_time}s...")
        cut_cmd = [
            'ffmpeg',
            '-y',
            '-loglevel', 'error',
            '-ss', str(start_time),
            '-i', str(video_file),
            '-t', str(expected_duration),
            '-c:v', 'libx264',
            '-preset', 'fast',
            '-crf', '22',
            '-c:a', 'aac',
            str(target_path)
        ]
        
        subprocess.run(cut_cmd, check=True)
        print(f"[downloader] Cắt video cục bộ hoàn tất: {target_path}")
        return str(target_path)

    # File đầu ra cuối cùng
    target_path = DOWNLOAD_DIR / output_filename
    
    # Tên file tạm thời cho video đầy đủ
    full_video_filename = f"full_{output_filename}"
    full_video_path = DOWNLOAD_DIR / full_video_filename
    
    # Thiết lập tùy chọn cho yt-dlp để tải toàn bộ video
    ydl_opts = {
        'format': 'bestvideo+bestaudio/best',
        'outtmpl': str(full_video_path).replace('.mp4', '.%(ext)s'),
        'quiet': False,
        'merge_output_format': 'mp4',
        'nocheckcertificate': True,
        'youtube_include_dash_manifest': False,
        'extractor_args': {
            'youtube': {
                'player_client': ['android', 'web']
            }
        },
        'retries': 20,
        'fragment_retries': 20,
        'retry_on_http_error': True,
        'js_runtimes': {'node': {}},
        'remote_components': 'ejs:github'
    }
    
    try:
        # Xóa file cũ nếu có
        if target_path.exists():
            os.remove(target_path)
            
        # Tìm và xóa các file full cũ
        actual_full_path = DOWNLOAD_DIR / f"{full_video_path.stem}.mp4"
        if actual_full_path.exists():
            os.remove(actual_full_path)
            
        print(f"[downloader] Downloading full video to bypass range-request throttling...")
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            ydl.download([url])
            
        # Xác định file đã tải xuống
        downloaded_full_file = None
        if actual_full_path.exists():
            downloaded_full_file = str(actual_full_path)
        else:
            files = list(DOWNLOAD_DIR.glob(f"{full_video_path.stem}*.mp4"))
            if files:
                downloaded_full_file = str(files[0])
                
        if not downloaded_full_file:
            raise FileNotFoundError("Full video downloaded but MP4 file was not found")
            
        print(f"[downloader] Full video downloaded successfully: {downloaded_full_file}")
        
        # Cắt phân đoạn bằng FFmpeg (chạy local nên 100% không bị lỗi mạng)
        expected_duration = end_time - start_time
        print(f"[downloader] Slicing video locally from {start_time}s to {end_time}s (duration: {expected_duration}s)...")
        
        cut_cmd = [
            'ffmpeg',
            '-y',
            '-loglevel', 'error',
            '-ss', str(start_time),
            '-i', downloaded_full_file,
            '-t', str(expected_duration),
            '-c', 'copy',  # Copy streams, cực kỳ nhanh và không giảm chất lượng
            str(target_path)
        ]
        
        subprocess.run(cut_cmd, check=True)
        print(f"[downloader] Local slice completed successfully: {target_path}")
        
        # Xóa file video đầy đủ tạm thời để giải phóng dung lượng đĩa
        try:
            os.remove(downloaded_full_file)
            print(f"[downloader] Cleaned up full temporary video file: {downloaded_full_file}")
        except Exception as cleanup_err:
            print(f"[downloader] Warning: Could not remove temporary file {downloaded_full_file}: {cleanup_err}")
            
        return str(target_path)
            
    except Exception as e:
        # Đảm bảo dọn dẹp file tạm nếu xảy ra lỗi
        actual_full_path = DOWNLOAD_DIR / f"{full_video_path.stem}.mp4"
        if actual_full_path.exists():
            try:
                os.remove(actual_full_path)
            except:
                pass
        print(f"Error in download_video_section: {e}")
        raise e
