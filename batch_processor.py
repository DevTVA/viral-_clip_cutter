import os
import sys
import uuid
import shutil
from pathlib import Path

# Đảm bảo import được backend từ thư mục dự án
project_root = Path(__file__).parent.absolute()
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

# Nạp cấu hình dotenv trước để đọc API Keys
from dotenv import load_dotenv
load_dotenv(project_root / ".env")

from backend.config import get_api_key, DOWNLOAD_DIR
from backend.downloader import get_local_folder_info, download_video_section, clean_filename
from backend.analyzer import analyze_transcript
from backend.transcriber import extract_audio, transcribe_audio_to_srt
from backend.video_processor import process_video_to_916

def process_batch(parent_folder_path: str, mode: str = "blur", enable_subtitles: bool = True, color_filter: str = "none"):
    parent_path = Path(parent_folder_path)
    if not parent_path.is_dir():
        print(f"\n[ERROR] Thư mục cha không tồn tại: {parent_folder_path}")
        return
        
    # Tạo thư mục đầu ra final_clips ngay trong thư mục cha của người dùng
    final_clips_dir = parent_path / "final_clips"
    final_clips_dir.mkdir(exist_ok=True)
    print(f"\n[INFO] Thư mục lưu video thành phẩm: {final_clips_dir}\n")
    
    # Lấy danh sách các thư mục con trực tiếp (loại bỏ thư mục final_clips vừa tạo)
    subfolders = [d for d in parent_path.iterdir() if d.is_dir() and d.name != "final_clips" and d.name != "images"]
    
    if not subfolders:
        print("[WARNING] Không tìm thấy thư mục con nào để xử lý.")
        return
        
    print(f"[INFO] Tìm thấy {len(subfolders)} thư mục video. Bắt đầu xử lý hàng loạt tự động...\n")
    
    # Lấy API Key khả dụng trên hệ thống
    api_key = get_api_key()
    
    success_count = 0
    fail_count = 0
    
    for idx, folder in enumerate(subfolders):
        print(f"\n" + "="*60)
        print(f"Xử lý thư mục ({idx + 1}/{len(subfolders)}): {folder.name}")
        print("="*60)
        
        # 1. Quét tệp video và văn bản trong thư mục con
        video_info = get_local_folder_info(str(folder))
        if not video_info.get('success'):
            print(f"[ERROR] Phân tích thư mục {folder.name} thất bại: {video_info.get('error')}")
            fail_count += 1
            continue
            
        print(f"[INFO] Tiêu đề video: {video_info['title']}")
        print(f"[INFO] Thời lượng: {video_info['duration_str']} ({video_info['duration']} giây)")
        
        # 2. Phân tích AI tìm phân đoạn viral nhất từ văn bản tóm tắt câu chuyện
        suggestions = []
        if video_info.get('has_transcript'):
            print("[INFO] Đang gửi nội dung bài viết cho AI phân tích phân cảnh viral...")
            analysis_result = analyze_transcript(
                video_info['transcript_text'],
                video_info['title'],
                api_key
            )
            if analysis_result.get('success'):
                suggestions = analysis_result.get('suggestions', [])
                print(f"[INFO] AI đề xuất {len(suggestions)} phân cảnh viral.")
            else:
                print(f"[WARNING] AI phân tích thất bại: {analysis_result.get('error')}")
                
        # 3. Tạo phân cảnh mặc định nếu AI không đề xuất được
        if not suggestions:
            duration = video_info['duration']
            print("[INFO] Tự động chọn phân cảnh mặc định (từ 10s đến 45s)...")
            suggestions = [{
                "title": video_info['title'],
                "start_time": 10.0 if duration > 45 else 0.0,
                "end_time": 45.0 if duration > 45 else duration,
            }]
            
        # Lấy gợi ý viral tốt nhất đầu tiên
        best_clip = suggestions[0]
        start_time = float(best_clip['start_time'])
        end_time = float(best_clip['end_time'])
        clip_title = best_clip.get('title', video_info['title'])
        
        print(f"[INFO] Lựa chọn phân đoạn cắt: {start_time}s -> {end_time}s (Độ dài: {end_time - start_time:.1f}s)")
        print(f"[INFO] Tiêu đề / Caption tiếng Anh Reels: {clip_title}")
        
        # 4. Cắt video cục bộ bằng FFmpeg
        unique_id = uuid.uuid4().hex[:8]
        safe_title = clean_filename(clip_title)
        temp_video_filename = f"temp_batch_{unique_id}.mp4"
        output_video_filename = f"{safe_title}_{unique_id}.mp4"
        
        temp_video_path = None
        try:
            temp_video_path = download_video_section(
                str(folder),
                start_time,
                end_time,
                temp_video_filename
            )
            
            # 5. Tạo phụ đề tự động cho đoạn đã cắt
            srt_content = None
            if enable_subtitles:
                print("[INFO] Đang trích xuất audio và chuyển giọng nói sang phụ đề...")
                temp_audio_path = extract_audio(temp_video_path)
                try:
                    # Chạy nhận dạng giọng nói, tự động xoay tua Groq/Gemini key
                    srt_content = transcribe_audio_to_srt(temp_audio_path, api_key)
                    print("[INFO] Nhận dạng phụ đề hoàn tất!")
                except Exception as srt_err:
                    print(f"[WARNING] Tạo phụ đề lỗi: {srt_err}. Video sẽ không có phụ đề.")
            
            # 6. Render sang dọc 9:16 có sub và filter
            print("[INFO] Đang render dọc 9:16 và chèn phụ đề...")
            final_video_path = process_video_to_916(
                temp_video_path,
                output_video_filename,
                mode=mode,
                srt_content=srt_content,
                color_filter=color_filter
            )
            
            # 7. Di chuyển file thành phẩm về thư mục final_clips của người dùng
            dest_clip_name = f"{safe_title}.mp4"
            dest_clip_path = final_clips_dir / dest_clip_name
            
            # Tránh đè file trùng tên
            counter = 1
            while dest_clip_path.exists():
                dest_clip_name = f"{safe_title}_{counter}.mp4"
                dest_clip_path = final_clips_dir / dest_clip_name
                counter += 1
                
            shutil.move(final_video_path, str(dest_clip_path))
            print(f"[SUCCESS] Video thành phẩm: {dest_clip_path.name}")
            
            # Lưu file txt chứa tiêu đề Reels bên cạnh video để tiện copy
            caption_path = dest_clip_path.with_suffix(".txt")
            with open(caption_path, "w", encoding="utf-8") as f_cap:
                f_cap.write(clip_title)
            print(f"[SUCCESS] File Caption Reels: {caption_path.name}")
            
            success_count += 1
            
        except Exception as proc_err:
            print(f"[ERROR] Thư mục {folder.name} gặp lỗi khi xử lý: {proc_err}")
            fail_count += 1
        finally:
            # Dọn dẹp file tạm cục bộ để tránh đầy ổ đĩa
            if temp_video_path and os.path.exists(temp_video_path):
                try:
                    os.remove(temp_video_path)
                except:
                    pass
                    
    print("\n" + "="*60)
    print("HOÀN THÀNH XỬ LÝ HÀNG LOẠT")
    print(f"Tổng số thư mục: {len(subfolders)}")
    print(f"Thành công: {success_count}")
    print(f"Thất bại: {fail_count}")
    print(f"Đường dẫn lưu trữ: {final_clips_dir}")
    print("="*60)

if __name__ == "__main__":
    # Thiết lập CLI
    import argparse
    parser = argparse.ArgumentParser(description="Script xử lý video hàng loạt tự động.")
    parser.add_argument("folder", type=str, nargs="?", help="Đường dẫn thư mục cha chứa các thư mục video con.")
    parser.add_argument("--mode", type=str, default="blur", choices=["blur", "crop"], help="Chế độ crop video (blur hoặc crop).")
    parser.add_argument("--no-sub", action="store_true", help="Vô hiệu hóa việc tạo phụ đề.")
    parser.add_argument("--filter", type=str, default="none", help="Bộ lọc màu (cinematic, warm, cool, vintage, grayscale, none).")
    
    args = parser.parse_args()
    
    target_folder = args.folder
    if not target_folder:
        # Nếu không truyền qua CLI, yêu cầu nhập trực tiếp
        target_folder = input("Nhập đường dẫn thư mục cha: ").strip()
        
    process_batch(
        target_folder,
        mode=args.mode,
        enable_subtitles=not args.no_sub,
        color_filter=args.filter
    )
