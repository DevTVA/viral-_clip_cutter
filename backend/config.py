import os
from pathlib import Path
from dotenv import load_dotenv

# Tải các biến môi trường từ file .env nếu có
load_dotenv()

# Thu mục gốc của dự án (viral-clip-cutter)
BASE_DIR = Path(__file__).resolve().parent.parent

# Các thư mục lưu trữ tạm thời
DOWNLOAD_DIR = BASE_DIR / "downloads"
OUTPUT_DIR = BASE_DIR / "output"
FRONTEND_DIR = BASE_DIR / "frontend"

# Đảm bảo các thư mục tồn tại
DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
FRONTEND_DIR.mkdir(parents=True, exist_ok=True)

# Cấu hình mặc định
DEFAULT_FONT_PATH = "C:/Windows/Fonts/arial.ttf"  # Arial mặc định trên Windows
# Nếu muốn font đẹp hơn, có thể dùng Montserrat hoặc Roboto, ta sẽ cấu hình fallback

def get_all_api_keys() -> list:
    """Lấy danh sách tất cả các API Keys được cấu hình trong hệ thống."""
    keys_str = os.getenv("GEMINI_API_KEYS", "")
    if keys_str:
        keys = [k.strip() for k in keys_str.split(",") if k.strip()]
        if keys:
            return keys
    
    # Fallback về key đơn lẻ nếu có
    single_key = os.getenv("GEMINI_API_KEY", "")
    if single_key:
        return [single_key]
    return []

def get_all_groq_api_keys() -> list:
    """Lấy danh sách tất cả các Groq API Keys được cấu hình trong hệ thống."""
    keys_str = os.getenv("GROQ_API_KEYS", "")
    if keys_str:
        keys = [k.strip() for k in keys_str.split(",") if k.strip()]
        if keys:
            return keys
    
    # Fallback về key đơn lẻ nếu có
    single_key = os.getenv("GROQ_API_KEY", "")
    if single_key:
        return [single_key]
    return []

def get_api_key(headers_api_key: str = None) -> str:
    """Lấy API Key đầu tiên khả dụng (tương thích ngược)."""
    if headers_api_key and headers_api_key.strip():
        return headers_api_key
    keys = get_all_api_keys()
    return keys[0] if keys else ""
