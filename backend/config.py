import os
from pathlib import Path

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

def get_api_key(headers_api_key: str = None) -> str:
    """Lấy API Key từ headers hoặc biến môi trường."""
    if headers_api_key:
        return headers_api_key
    return os.getenv("GEMINI_API_KEY", "")
