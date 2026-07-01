import subprocess
import os
import re
from pathlib import Path
from backend.config import OUTPUT_DIR, BASE_DIR

def srt_time_to_ass_time(srt_time_str: str) -> str:
    """Chuyển đổi định dạng thời gian SRT (HH:MM:SS,mmm hoặc HH:MM:SS.mmm) sang ASS (H:MM:SS.cs)."""
    # Hỗ trợ cả trường hợp có hoặc không có phần mili-giây, đảm bảo luôn trả về định dạng H:MM:SS.cs hợp lệ
    match = re.match(r"(\d+):(\d+):(\d+)(?:[,.](\d+))?", srt_time_str.strip())
    if match:
        h, m, s, ms = match.groups()
        h_short = str(int(h))
        if ms:
            cs = ms.ljust(2, '0')[:2]
        else:
            cs = "00"
        return f"{h_short}:{m}:{s}.{cs}"
    return "0:00:00.00"

def escape_ffmpeg_path(path_str: str) -> str:
    """Escape đường dẫn tệp để truyền vào bộ lọc ass hoặc subtitles của FFmpeg trên Windows."""
    # Thay thế dấu gạch chéo ngược bằng gạch chéo xuôi
    p = path_str.replace('\\', '/')
    # Escape dấu hai chấm ':' thành '\:'
    p = p.replace(':', '\\:')
    # Escape dấu phẩy ',' thành '\,'
    p = p.replace(',', '\\,')
    # Escape dấu nháy đơn nếu có
    p = p.replace("'", "'\\\\''")
    return p

def parse_srt(srt_content: str) -> list:
    """Parse nội dung SRT thành danh sách các segment phụ đề dạng {start, end, text}."""
    content = srt_content.replace('\r', '')
    lines = content.split('\n')
    
    segments = []
    current_text = []
    start_time = None
    end_time = None
    
    # Mẫu regex hỗ trợ cả thời gian đầy đủ HH:MM:SS,mmm lẫn dạng rút gọn MM:SS,mmm
    time_pattern = re.compile(r'((?:(?:\d+):)?\d+:\d+[,.]\d+)\s*-->\s*((?:(?:\d+):)?\d+:\d+[,.]\d+)')
    
    for line in lines:
        line = line.strip()
        if not line:
            if start_time and end_time and current_text:
                segments.append({
                    'start': start_time,
                    'end': end_time,
                    'text': " ".join(current_text).strip()
                })
            current_text = []
            start_time = None
            end_time = None
            continue
            
        match = time_pattern.match(line)
        if match:
            start_time = match.group(1)
            end_time = match.group(2)
        elif line.isdigit():
            continue
        else:
            if start_time and end_time:
                current_text.append(line)
                
    if start_time and end_time and current_text:
        segments.append({
            'start': start_time,
            'end': end_time,
            'text': " ".join(current_text).strip()
        })
        
    return segments

def convert_srt_to_ass(srt_path: str, ass_path: str):
    """Chuyển đổi file SRT sang ASS với style thiết kế chuyên nghiệp cho Reels."""
    with open(srt_path, 'r', encoding='utf-8') as f:
        content = f.read()

    segments = parse_srt(content)
    
    dialogues = []
    for seg in segments:
        start_ass = srt_time_to_ass_time(seg['start'])
        end_ass = srt_time_to_ass_time(seg['end'])
        
        text = seg['text'].upper()
        # Loại bỏ các tag HTML nếu có
        text = re.sub(r'<[^>]*>', '', text)
        
        dialogues.append(f"Dialogue: 0,{start_ass},{end_ass},ViralStyle,,0,0,0,,{text}")

    # Header của ASS chứa Style định dạng chữ
    # Fontsize: 52 (nhỏ gọn hơn để vừa khung hình, không che mặt)
    # Outline: 3 (độ viền đen dày vừa phải)
    # MarginV: 600 (Độ cao so với đáy, vừa vặn nằm dưới mặt nhân vật trong video 4:3 phóng dọc)
    ass_header = """[Script Info]
Title: Viral Subtitles
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: ViralStyle,Arial Black,52,&H0000FFFF,&H000000FF,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,3,1,2,50,50,600,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

    with open(ass_path, 'w', encoding='utf-8') as f:
        f.write(ass_header)
        f.write("\n".join(dialogues))

def get_video_duration_local(video_path: str) -> float:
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
        print(f"Error getting video duration in local helper: {e}")
        return 0.0

def generate_outro_card(output_path: str):
    """Tạo ảnh card kêu gọi hành động (Call To Action) ở cuối video."""
    from PIL import Image, ImageDraw, ImageFont
    
    img = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    
    # Kích thước card: rộng hơn và thấp hơn để cân đối vừa khung hình dọc
    card_w, card_h = 920, 420
    x0 = (1080 - card_w) // 2
    y0 = 620 # Vị trí Y cân đối ở phần trên-giữa video
    x1 = x0 + card_w
    y1 = y0 + card_h
    
    # Vẽ card màu trắng bo góc (radius=60) với độ mờ đục cao
    draw.rounded_rectangle([x0, y0, x1, y1], radius=60, fill=(255, 255, 255, 245))
    
    # Load font Arial Black hoặc Arial Bold với kích cỡ 52
    try:
        font_large = ImageFont.truetype("C:/Windows/Fonts/ariblk.ttf", 52)
    except:
        try:
            font_large = ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", 52)
        except:
            font_large = ImageFont.load_default()
            
    # Dòng 1: WATCH FULL VIDEO
    text1 = "WATCH FULL VIDEO"
    # Dòng 2: IN THE COMMENT BELOW
    text2 = "IN THE COMMENT BELOW"
    
    # Đo kích thước chữ để căn chỉnh chính xác
    bbox1 = draw.textbbox((0, 0), text1, font=font_large)
    w1, h1 = bbox1[2] - bbox1[0], bbox1[3] - bbox1[1]
    
    bbox2 = draw.textbbox((0, 0), text2, font=font_large)
    w2, h2 = bbox2[2] - bbox2[0], bbox2[3] - bbox2[1]
    
    # Tính toán căn giữa dọc tuyệt đối trong khung hình thẻ
    line_spacing = 40
    total_text_h = h1 + line_spacing + h2
    start_ty = y0 + (card_h - total_text_h) // 2
    
    # Vẽ dòng 1
    tx1 = x0 + (card_w - w1) // 2
    ty1 = start_ty
    draw.text((tx1, ty1), text1, fill=(45, 0, 150, 255), font=font_large)
    
    # Vẽ dòng 2
    tx2 = x0 + (card_w - w2) // 2
    ty2 = ty1 + h1 + line_spacing
    draw.text((tx2, ty2), text2, fill=(45, 0, 150, 255), font=font_large)
    
    # Chữ và mũi tên bên dưới card chỉ xuống comment (được căn chỉnh cân đối)
    try:
        font_sub = ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", 52)
        font_arrow = ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", 60)
    except:
        font_sub = ImageFont.load_default()
        font_arrow = ImageFont.load_default()
        
    # Thay thế dòng lặp lại "WATCH FULL VIDEO" bằng "LINK IN COMMENT" để kêu gọi hành động tốt hơn
    text3 = "LINK IN COMMENT"
    bbox3 = draw.textbbox((0, 0), text3, font=font_sub)
    w3, h3 = bbox3[2] - bbox3[0], bbox3[3] - bbox3[1]
    tx3 = (1080 - w3) // 2
    ty3 = 1320 # Đẩy xuống gần đáy để cân đối khoảng trống dưới video
    
    # Vẽ chữ "LINK IN COMMENT" màu trắng viền đen
    for ox, oy in [(-3, -3), (3, -3), (-3, 3), (3, 3), (0, -3), (0, 3), (-3, 0), (3, 0)]:
        draw.text((tx3 + ox, ty3 + oy), text3, fill=(0, 0, 0, 255), font=font_sub)
    draw.text((tx3, ty3), text3, fill=(255, 255, 255, 255), font=font_sub)
    
    # Vẽ mũi tên chỉ xuống bên DƯỚI dòng chữ chỉ dẫn
    text4 = "▼   ▼   ▼"
    bbox4 = draw.textbbox((0, 0), text4, font=font_arrow)
    w4, h4 = bbox4[2] - bbox4[0], bbox4[3] - bbox4[1]
    tx4 = (1080 - w4) // 2
    ty4 = ty3 + h3 + 50 # Cách dòng chữ chỉ dẫn 50px xuống phía dưới
    
    # Vẽ mũi tên màu đỏ tươi viền đen
    for ox, oy in [(-3, -3), (3, -3), (-3, 3), (3, 3)]:
        draw.text((tx4 + ox, ty4 + oy), text4, fill=(0, 0, 0, 255), font=font_arrow)
    draw.text((tx4, ty4), text4, fill=(255, 0, 0, 255), font=font_arrow)
    
    img.save(output_path)

def process_video_to_916(
    input_video_path: str,
    output_filename: str,
    mode: str = "blur",  # "blur" hoặc "crop"
    srt_content: str = None,
    color_filter: str = "none",  # "none", "cinematic", "warm", "cool", "vintage", "grayscale"
    crop_black_bars: bool = False,
    enable_outro: bool = False
) -> str:
    """Xử lý video sang tỷ lệ 9:16 (dọc), áp dụng bộ lọc màu, burn phụ đề và thêm outro bằng ffmpeg."""
    input_path = Path(input_video_path)
    output_path = OUTPUT_DIR / output_filename
    
    # Tạo thư mục chứa file phụ đề tạm cùng thư mục với video đầu vào
    temp_dir = input_path.parent
    
    # Tạo tên file phụ đề động dựa trên tên video đầu vào để tránh xung đột khi chạy song song
    sub_base_name = input_path.stem
    srt_path = temp_dir / f"{sub_base_name}.srt"
    ass_path = temp_dir / f"{sub_base_name}.ass"
    
    # Tính đường dẫn tương đối so với thư mục gốc dự án BASE_DIR
    rel_input_path = os.path.relpath(input_path, BASE_DIR).replace('\\', '/')
    rel_srt_path = os.path.relpath(srt_path, BASE_DIR).replace('\\', '/')
    rel_ass_path = os.path.relpath(ass_path, BASE_DIR).replace('\\', '/')
    
    # Ghi file phụ đề tạm thời nếu có
    has_subtitles = False
    sub_format = "ass"
    if srt_content:
        with open(srt_path, 'w', encoding='utf-8') as f:
            f.write(srt_content)
        try:
            convert_srt_to_ass(str(srt_path), str(ass_path))
            has_subtitles = True
            sub_format = "ass"
        except Exception as e:
            print(f"Error converting SRT to ASS: {e}. Fallback to plain SRT.")
            has_subtitles = True
            sub_format = "srt"

    # Xóa file output cũ nếu có
    if output_path.exists():
        os.remove(output_path)

    # 1. Xây dựng bộ lọc video (Filtergraph) dùng cho -filter_complex
    # Mặc định video đầu ra là 1080x1920 (chuẩn Reels/TikTok Full HD)
    video_filter = ""
    if mode == "crop":
        if crop_black_bars:
            video_filter = "[0:v]crop=ih*4/3:ih,crop=ih*9/16:ih,scale=1080:1920"
        else:
            video_filter = "[0:v]crop=ih*9/16:ih,scale=1080:1920"
    else:
        # Chế độ "blur" (Blurred background)
        if crop_black_bars:
            video_filter = (
                "[0:v]crop=ih*4/3:ih,split=2[crop_bg][crop_fg];"
                "[crop_bg]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=30:5[bg];"
                "[crop_fg]scale=1080:-2[fg];"
                "[bg][fg]overlay=0:(H-h)/2"
            )
        else:
            video_filter = "[0:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=30:5[bg];[0:v]scale=1080:-2[fg];[bg][fg]overlay=0:(H-h)/2"

    # 2. Áp dụng bộ lọc màu (Color Filter)
    filter_effects = []
    if color_filter == "cinematic":
        filter_effects.append("eq=contrast=1.15:saturation=1.1:brightness=-0.02")
        filter_effects.append("vignette=PI/4")
    elif color_filter == "warm":
        filter_effects.append("colorbalance=rs=0.12:gs=0.06:bs=-0.06:rm=0.10:gm=0.05:bm=-0.05")
    elif color_filter == "cool":
        filter_effects.append("colorbalance=rs=-0.06:gs=-0.06:bs=0.12:rm=-0.05:gm=-0.05:bm=0.10")
    elif color_filter == "vintage":
        filter_effects.append("curves=vintage")
        filter_effects.append("eq=contrast=0.9:saturation=0.85")
    elif color_filter == "grayscale":
        filter_effects.append("hue=s=0")

    if filter_effects:
        video_filter += "," + ",".join(filter_effects)

    # 3. Thêm phụ đề vào bộ lọc nếu có
    if has_subtitles:
        if sub_format == "ass":
            # Sử dụng đường dẫn tương đối so với BASE_DIR để tránh lỗi ký tự đặc biệt/dấu hai chấm trên Windows
            video_filter += f",ass='{rel_ass_path}'"
        else:
            # Fallback sử dụng bộ lọc subtitles của FFmpeg với file SRT tương đối so với BASE_DIR
            video_filter += f",subtitles='{rel_srt_path}'"
        
    # Gán nhãn luồng đầu ra video trung gian là [v_proc]
    video_filter += "[v_proc]"

    # 4. Tích hợp phần Outro nếu bật
    if enable_outro:
        # Đường dẫn tệp Outro tạm thời ở local
        outro_card_path = temp_dir / "outro_card.png"
        outro_audio_path = temp_dir / "outro_voice.mp3"
        
        # Tạo card image
        generate_outro_card(str(outro_card_path))
        
        # Tạo giọng đọc TTS bằng gTTS
        if not outro_audio_path.exists():
            try:
                from gtts import gTTS
                tts = gTTS(text="Watch full video in the comment below", lang="en")
                tts.save(str(outro_audio_path))
                print("[video_processor] Outro voice generated.")
            except Exception as e:
                print(f"[video_processor] Outro voice generation failed: {e}")
        
        # Đo độ dài video thực tế để làm mốc bắt đầu outro
    if enable_outro:
        # Đường dẫn tệp Outro tạm thời ở local
        outro_card_path = temp_dir / "outro_card.png"
        outro_audio_path = temp_dir / "outro_voice.mp3"
        
        # Tạo card image
        generate_outro_card(str(outro_card_path))
        
        # Tạo giọng đọc TTS bằng gTTS
        if not outro_audio_path.exists():
            try:
                from gtts import gTTS
                tts = gTTS(text="Watch full video in the comment below", lang="en")
                tts.save(str(outro_audio_path))
                print("[video_processor] Outro voice generated.")
            except Exception as e:
                print(f"[video_processor] Outro voice generation failed: {e}")
        
        # Đo độ dài video thực tế để làm mốc bắt đầu outro
        duration = get_video_duration_local(str(input_path))
        delay_ms = int(duration * 1000)
        
        # Đường dẫn tương đối cho FFmpeg movie/amovie so với BASE_DIR
        rel_card_path = os.path.relpath(outro_card_path, BASE_DIR).replace('\\', '/')
        rel_audio_path = os.path.relpath(outro_audio_path, BASE_DIR).replace('\\', '/')
        
        # Xây dựng filter_complex gộp cả audio
        video_outro_filter = (
            f";[v_proc]tpad=stop_mode=clone:stop_duration=3[padded_v];"
            f"movie='{rel_card_path}'[card];"
            f"[padded_v][card]overlay=0:0:enable='gte(t,{duration})'[v]"
        )
        audio_outro_filter = (
            f"amovie='{rel_audio_path}'[outro_a];"
            f"[outro_a]adelay={delay_ms}|{delay_ms}[delayed_a];"
            f"[0:a][delayed_a]amix=inputs=2:dropout_transition=0:normalize=0[a]"
        )
        
        filter_complex = video_filter + video_outro_filter + ";" + audio_outro_filter
        
        cmd = [
            'ffmpeg',
            '-y',
            '-loglevel', 'error',
            '-i', rel_input_path,          # Sử dụng đường dẫn tương đối so với BASE_DIR
            '-filter_complex', filter_complex,
            '-map', '[v]',
            '-map', '[a]',
            '-c:v', 'libx264',
            '-preset', 'fast',
            '-crf', '22',
            '-c:a', 'aac',
            '-b:a', '192k',
            str(output_path)
        ]
    else:
        # Nếu không bật Outro, map thẳng video trung gian [v_proc] ra [v]
        video_filter = video_filter.replace("[v_proc]", "[v]")
        
        cmd = [
            'ffmpeg',
            '-y',
            '-loglevel', 'error',
            '-i', rel_input_path,          # Sử dụng đường dẫn tương đối so với BASE_DIR
            '-filter_complex', video_filter,
            '-map', '[v]',
            '-map', '0:a?',
            '-c:v', 'libx264',
            '-preset', 'fast',
            '-crf', '22',
            '-c:a', 'aac',
            '-b:a', '192k',
            str(output_path)
        ]
    
    print(f"[video_processor] Running ffmpeg in directory: {BASE_DIR}")
    try:
        result = subprocess.run(
            cmd,
            cwd=str(BASE_DIR),              # Đặt cwd là thư mục gốc của dự án
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=True
        )
        print("[video_processor] ffmpeg completed successfully.")
        
        # Dọn dẹp tệp outro tạm
        if enable_outro:
            for f_tmp in [outro_card_path]:
                if f_tmp.exists():
                    try:
                        os.remove(f_tmp)
                    except:
                        pass
        return str(output_path)
        
    except subprocess.CalledProcessError as e:
        error_msg = e.stderr.decode('utf-8', errors='ignore')
        print(f"[video_processor] ffmpeg failed with error:\n{error_msg}")
        raise Exception(f"FFmpeg error: {error_msg}")
        
    finally:
        # Dọn dẹp các tệp phụ đề tạm
        if srt_path.exists():
            try:
                os.remove(srt_path)
            except:
                pass
        if ass_path.exists():
            try:
                os.remove(ass_path)
            except:
                pass
