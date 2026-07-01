from google import genai
from google.genai import types
import json
import re

def analyze_transcript(transcript_text: str, video_title: str, api_key: str = "") -> dict:
    """Sử dụng Gemini API để phân tích transcript video và gợi ý top 3 đoạn viral (30-45s), có xoay tua key."""
    from backend.config import get_all_api_keys
    
    # Ưu tiên key truyền từ frontend nếu có, không thì lấy từ server config
    keys = []
    if api_key and api_key.strip():
        keys = [api_key.strip()]
    else:
        keys = get_all_api_keys()
        
    if not keys:
        return {
            'success': False,
            'error': 'Không tìm thấy Gemini API Key nào được cấu hình trên máy chủ.'
        }
        
    prompt = f"""
Bạn là một chuyên gia sáng tạo nội dung video ngắn (TikTok, Facebook Reels, YouTube Shorts) hàng đầu.
Nhiệm vụ của bạn là phân tích bản ghi hội thoại (transcript) của video YouTube dưới đây và tìm ra **top 3 phân đoạn có tiềm năng viral cao nhất** để làm video ngắn (độ dài từ 30 đến 45 giây).

Tiêu đề video gốc: "{video_title}"

Bản ghi hội thoại (Transcript) kèm timestamp:
---
{transcript_text}
---

Hãy tìm các phân đoạn có đặc điểm sau:
1. Có một "Viral Hook" (mở đầu cực kỳ thu hút trong 3-5 giây đầu tiên).
2. Chứa nội dung có giá trị cao: bài học sâu sắc, lời khuyên thực tế, câu chuyện kịch tính, yếu tố bất ngờ, hài hước, hoặc một đoạn lập luận sắc bén.
3. Có cấu trúc mạch lạc: Có mở đầu lôi cuốn, thân bài truyền tải thông điệp và kết thúc trọn vẹn (không bị cắt ngang câu nói dở dang ở cuối).
4. Độ dài lý tưởng: từ 30 đến 45 giây.

Bạn PHẢI trả về kết quả dưới định dạng JSON với cấu trúc chính xác sau (LƯU Ý: JSON KHÔNG được chứa bất kỳ chú thích hay comment nào):
{{
  "suggestions": [
    {{
      "title": "Tiêu đề video ngắn",
      "start_time": 90.0,
      "end_time": 125.0,
      "start_time_str": "00:01:30",
      "end_time_str": "00:02:05",
      "duration": 35,
      "hook": "Câu mở đầu thu hút người xem trong 3 giây đầu",
      "viral_reason": "Giải thích chi tiết tại sao đoạn này có tiềm năng viral"
    }}
  ]
}}

HƯỚNG DẪN CÁC TRƯỜNG DỮ LIỆU:
1. Trường "title": Tiêu đề và caption cho video ngắn. Bạn PHẢI viết bằng TIẾNG ANH và tuân thủ nghiêm ngặt các quy tắc sau:
   - Ngôn ngữ: Hoàn toàn bằng Tiếng Anh (English).
   - Độ dài: Từ 8 đến 12 từ (tối ưu khoảng 10 từ).
   - Phong cách: Tabloid (giật gân), giật tít đánh thẳng vào sự thật gây sốc, đặt câu hỏi gây tranh cãi kích thích sự tò mò và cảm xúc cực mạnh.
   - Cấu trúc: Bắt buộc kèm theo biểu tượng cảm xúc (emoji) phù hợp ở cuối tiêu đề để tăng tương tác tối đa.
   Ví dụ: "The shocking truth about what you drink every day! 🤮" hoặc "Are you secretly being exploited by your boss? 😰".
2. Trường "start_time" và "end_time": Thời gian bắt đầu và kết thúc phân đoạn (dạng số thực biểu diễn giây).
3. Trường "start_time_str" và "end_time_str": Thời gian bắt đầu và kết thúc dưới định dạng HH:MM:SS.
4. Trường "duration": Độ dài tính bằng giây (phải từ 30 đến 45).
5. Trường "hook": Câu hoặc ý tưởng mở đầu thu hút người xem trong 3 giây đầu.
6. Trường "viral_reason": Giải thích tại sao đoạn này có tiềm năng viral.

LƯU Ý QUAN TRỌNG:
- Chỉ trả về duy nhất định dạng JSON chuẩn. Không thêm bất kỳ văn bản giải thích nào ngoài JSON.
- Không đưa comment dạng // hoặc # vào trong khối JSON trả về.
- Đảm bảo thời gian start_time và end_time tương ứng chính xác với timestamps có trong transcript.
- Hãy viết tiêu đề (title) bằng TIẾNG ANH, còn các nội dung giải thích (viral_reason), hook bằng tiếng Việt tự nhiên và cuốn hút.
"""

    last_error_msg = ""
    for i, current_key in enumerate(keys):
        print(f"[analyzer] Đang thử phân tích bằng API Key thứ {i+1}/{len(keys)}")
        try:
            client = genai.Client(api_key=current_key)
            
            # Thử với gemini-2.5-flash trước
            try:
                response = client.models.generate_content(
                    model="gemini-2.5-flash",
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json"
                    )
                )
                result = json.loads(response.text.strip())
                return {
                    'success': True,
                    'suggestions': result.get('suggestions', [])
                }
            except Exception as e_25:
                print(f"[analyzer] Model gemini-2.5-flash với key thứ {i+1} lỗi: {e_25}. Thử fallback sang gemini-1.5-flash...")
                # Fallback sang gemini-1.5-flash
                response = client.models.generate_content(
                    model="gemini-1.5-flash",
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json"
                    )
                )
                result = json.loads(response.text.strip())
                return {
                    'success': True,
                    'suggestions': result.get('suggestions', [])
                }
                
        except Exception as api_err:
            print(f"[analyzer] API Key thứ {i+1} lỗi: {api_err}. Chuyển sang key tiếp theo...")
            last_error_msg = str(api_err)
            continue
            
    return {
        'success': False,
        'error': f"Tất cả các API Keys đều thất bại khi phân tích video. Lỗi cuối cùng: {last_error_msg}"
    }
