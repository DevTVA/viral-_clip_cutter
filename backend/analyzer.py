from google import genai
from google.genai import types
import json
import re

def analyze_transcript(transcript_text: str, video_title: str, api_key: str) -> dict:
    """Sử dụng Gemini API để phân tích transcript video và gợi ý top 3 đoạn viral (30-45s)."""
    if not api_key:
        return {
            'success': False,
            'error': 'Gemini API Key is missing. Please configure it.'
        }
        
    try:
        client = genai.Client(api_key=api_key)
        model_name = "gemini-2.5-flash"
        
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
1. Trường "title": Tiêu đề cho video ngắn. Bạn PHẢI tuân thủ nghiêm ngặt các quy tắc sau:
   - Độ dài: Ngắn gọn, súc tích, tối ưu khoảng 10 từ (hoặc xấp xỉ 10 từ).
   - Phong cách: Tabloid, đánh thẳng vào sự thật khó chịu, đặt câu hỏi gây tranh cãi, kích thích sự tò mò và cảm xúc mạnh.
   - Cấu trúc: Bắt buộc kèm theo biểu tượng cảm xúc (emoji) phù hợp ở cuối tiêu đề để tăng tính tương tác.
   Ví dụ: "Sự thật đáng sợ về thứ bạn uống hàng ngày! 🤮" hoặc "Có phải bạn đang bị sếp bóc lột sức lao động? 😰".
2. Trường "start_time" và "end_time": Thời gian bắt đầu và kết thúc phân đoạn (dạng số thực biểu diễn giây).
3. Trường "start_time_str" và "end_time_str": Thời gian bắt đầu và kết thúc dưới định dạng HH:MM:SS.
4. Trường "duration": Độ dài tính bằng giây (phải từ 30 đến 45).
5. Trường "hook": Câu hoặc ý tưởng mở đầu thu hút người xem trong 3 giây đầu.
6. Trường "viral_reason": Giải thích tại sao đoạn này có tiềm năng viral.

LƯU Ý QUAN TRỌNG:
- Chỉ trả về duy nhất định dạng JSON chuẩn. Không thêm bất kỳ văn bản giải thích nào ngoài JSON.
- Không đưa comment dạng // hoặc # vào trong khối JSON trả về.
- Đảm bảo thời gian start_time và end_time tương ứng chính xác với timestamps có trong transcript.
- Hãy viết tất cả các nội dung giải thích, tiêu đề bằng tiếng Việt tự nhiên và cuốn hút.
"""

        response = client.models.generate_content(
            model=model_name,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json"
            )
        )
        response_text = response.text.strip()
        
        # Parse JSON
        result = json.loads(response_text)
        return {
            'success': True,
            'suggestions': result.get('suggestions', [])
        }
        
    except Exception as e:
        print(f"Error analyzing transcript with Gemini: {e}")
        # Thử fallback sang gemini-1.5-flash nếu gemini-2.5-flash gặp lỗi
        try:
            client = genai.Client(api_key=api_key)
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
        except Exception as fallback_err:
            return {
                'success': False,
                'error': f"Failed after fallback. Error: {str(e)} | Fallback error: {str(fallback_err)}"
            }
