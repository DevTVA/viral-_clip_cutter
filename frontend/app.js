document.addEventListener('DOMContentLoaded', () => {
    // Khởi tạo Lucide Icons
    lucide.createIcons();

    // DOM Elements
    const youtubeUrlInput = document.getElementById('youtubeUrl');
    const analyzeBtn = document.getElementById('analyzeBtn');
    
    const resultSection = document.getElementById('resultSection');
    const videoThumbnail = document.getElementById('videoThumbnail');
    const videoDuration = document.getElementById('videoDuration');
    const videoTitle = document.getElementById('videoTitle');
    const videoUploader = document.getElementById('videoUploader');
    const transcriptTag = document.getElementById('transcriptTag');
    const suggestionsGrid = document.getElementById('suggestionsGrid');
    
    const clipTitleInput = document.getElementById('clipTitle');
    const startTimeInput = document.getElementById('startTime');
    const endTimeInput = document.getElementById('endTime');
    const clipDurationDisplay = document.getElementById('clipDurationDisplay');
    const enableSubtitlesCheckbox = document.getElementById('enableSubtitles');
    const processBtn = document.getElementById('processBtn');
    
    const processingSection = document.getElementById('processingSection');
    const processingStatus = document.getElementById('processingStatus');
    const progressBar = document.getElementById('progressBar');
    
    const stepDownload = document.getElementById('step-download');
    const stepTranscribe = document.getElementById('step-transcribe');
    const stepRender = document.getElementById('step-render');
    
    const finalResultSection = document.getElementById('finalResultSection');
    const resultVideoPlayer = document.getElementById('resultVideoPlayer');
    const resultFilename = document.getElementById('resultFilename');
    const resultDuration = document.getElementById('resultDuration');
    const downloadBtn = document.getElementById('downloadBtn');
    const startOverBtn = document.getElementById('startOverBtn');

    // Biến toàn cục lưu trữ trạng thái video hiện tại
    let currentVideoData = null;
    let selectedSuggestionIndex = null;
    let progressInterval = null;

    // API Key được quản lý tập trung tại Backend


    // 3. Theo dõi sự thay đổi thời gian để cập nhật độ dài clip
    function updateClipDuration() {
        const start = parseFloat(startTimeInput.value) || 0;
        const end = parseFloat(endTimeInput.value) || 0;
        const duration = Math.max(0, end - start);
        clipDurationDisplay.textContent = `${Math.round(duration)}s`;
        
        // Cảnh báo nếu clip quá dài hoặc quá ngắn so với khuyến nghị
        if (duration < 30 || duration > 45) {
            clipDurationDisplay.style.color = '#ec4899'; // Màu hồng cảnh báo
        } else {
            clipDurationDisplay.style.color = '#06b6d4'; // Màu neon xanh chuẩn
        }
    }

    startTimeInput.addEventListener('input', updateClipDuration);
    endTimeInput.addEventListener('input', updateClipDuration);

    // 4. Nhấn nút Phân Tích Video
    analyzeBtn.addEventListener('click', async () => {
        const url = youtubeUrlInput.value.trim();

        if (!url) {
            alert('Vui lòng nhập đường dẫn video YouTube hoặc đường dẫn thư mục cục bộ.');
            return;
        }

        // Đổi trạng thái Loading cho nút
        analyzeBtn.disabled = true;
        analyzeBtn.innerHTML = '<div class="btn-spinner"></div> Đang phân tích...';

        try {
            const response = await fetch('/api/analyze', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify({ url, api_key: "" }),
            });

            const data = await response.json();

            if (!response.ok) {
                throw new Error(data.detail || 'Có lỗi xảy ra khi phân tích video.');
            }

            currentVideoData = data;
            displayVideoData(data);

        } catch (error) {
            alert(error.message);
        } finally {
            analyzeBtn.disabled = false;
            analyzeBtn.innerHTML = '<i data-lucide="sparkles"></i> Phân tích AI';
            lucide.createIcons();
        }
    });

    // 5. Hiển thị thông tin video và danh sách gợi ý của AI
    function displayVideoData(data) {
        // Cập nhật thông tin video gốc
        videoThumbnail.src = data.thumbnail;
        videoDuration.textContent = data.duration_str;
        videoTitle.textContent = data.title;
        videoUploader.textContent = data.uploader;

        // Trạng thái phụ đề
        if (data.uploader === 'Thư mục cục bộ') {
            transcriptTag.className = "tag";
            transcriptTag.innerHTML = '<i data-lucide="folder"></i> Video Cục bộ';
        } else if (data.has_transcript) {
            transcriptTag.className = "tag";
            transcriptTag.innerHTML = '<i data-lucide="file-text"></i> Có Phụ đề YouTube';
        } else {
            transcriptTag.className = "tag warning-tag";
            transcriptTag.innerHTML = '<i data-lucide="alert-triangle"></i> Không có phụ đề gốc (Sẽ trích xuất chậm hơn)';
        }

        // Clear danh sách gợi ý cũ
        suggestionsGrid.innerHTML = '';

        // Hiển thị các gợi ý
        data.suggestions.forEach((suggestion, index) => {
            const card = document.createElement('div');
            card.className = `suggestion-card ${index === 0 ? 'selected' : ''}`;
            card.dataset.index = index;

            card.innerHTML = `
                <div class="suggestion-header">
                    <span class="suggestion-badge">Độ khớp cao</span>
                    <span class="time-badge">
                        <i data-lucide="clock" style="width:14px;height:14px;"></i>
                        ${suggestion.start_time_str} - ${suggestion.end_time_str}
                    </span>
                </div>
                <h4>${suggestion.title}</h4>
                <p class="suggestion-hook"><strong>Hook:</strong> "${suggestion.hook}"</p>
                <p class="suggestion-reason">${suggestion.viral_reason}</p>
                <button type="button" class="select-suggestion-btn">
                    <i data-lucide="check" style="width:16px;height:16px;"></i> Chọn đoạn này
                </button>
            `;

            card.addEventListener('click', () => {
                selectSuggestion(index);
            });

            suggestionsGrid.appendChild(card);
        });

        // Chọn mặc định gợi ý đầu tiên
        selectSuggestion(0);

        // Hiển thị phần kết quả cấu hình
        resultSection.classList.remove('hidden');
        // Cuộn màn hình mượt mà xuống phần cấu hình
        resultSection.scrollIntoView({ behavior: 'smooth' });
        lucide.createIcons();
    }

    // 6. Xử lý khi người dùng click chọn 1 trong các gợi ý AI
    function selectSuggestion(index) {
        selectedSuggestionIndex = index;
        
        // Remove class selected ở tất cả các thẻ gợi ý
        const cards = document.querySelectorAll('.suggestion-card');
        cards.forEach(card => card.classList.remove('selected'));

        // Thêm class selected vào thẻ được chọn
        const selectedKey = document.querySelector(`.suggestion-card[data-index="${index}"]`);
        if (selectedKey) {
            selectedKey.classList.add('selected');
        }

        // Điền dữ liệu vào form tùy chỉnh
        const suggestion = currentVideoData.suggestions[index];
        clipTitleInput.value = suggestion.title;
        startTimeInput.value = Math.round(suggestion.start_time);
        endTimeInput.value = Math.round(suggestion.end_time);
        
        updateClipDuration();
    }

    // 7. Click nút Tiến Hành Xử Lý & Cắt Video
    processBtn.addEventListener('click', async () => {
        const url = youtubeUrlInput.value.trim();
        const startTime = parseFloat(startTimeInput.value);
        const endTime = parseFloat(endTimeInput.value);
        const title = clipTitleInput.value.trim() || 'viral_clip';
        const mode = document.querySelector('input[name="videoMode"]:checked').value;
        const enableSubtitles = enableSubtitlesCheckbox.checked;
        const colorFilter = document.getElementById('colorFilter').value;
        const cropBlackBars = document.getElementById('cropBlackBars').checked;
        const enableOutro = document.getElementById('enableOutro').checked;

        if (isNaN(startTime) || isNaN(endTime) || startTime >= endTime) {
            alert('Thời gian bắt đầu phải nhỏ hơn thời gian kết thúc.');
            return;
        }

        // Ẩn các khu vực cấu hình, hiển thị màn hình Processing
        resultSection.classList.add('hidden');
        processingSection.classList.remove('hidden');
        processingSection.scrollIntoView({ behavior: 'smooth' });

        // Khởi chạy thanh tiến trình mô phỏng
        startProgressSimulation(enableSubtitles);

        try {
            const response = await fetch('/api/process', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify({
                    url,
                    start_time: startTime,
                    end_time: endTime,
                    mode,
                    enable_subtitles: enableSubtitles,
                    color_filter: colorFilter,
                    crop_black_bars: cropBlackBars,
                    enable_outro: enableOutro,
                    api_key: "",
                    title
                })
            });

            const data = await response.json();

            if (!response.ok) {
                throw new Error(data.detail || 'Có lỗi xảy ra trong quá trình xử lý video.');
            }

            // Hoàn thành 100% và hiển thị màn hình kết quả
            stopProgressSimulation(true, data);

        } catch (error) {
            stopProgressSimulation(false);
            alert(error.message);
            // Quay lại màn hình cấu hình
            processingSection.classList.add('hidden');
            resultSection.classList.remove('hidden');
        }
    });

    // 8. Mô phỏng thanh tiến trình sinh động
    function startProgressSimulation(enableSubtitles) {
        let percent = 5;
        progressBar.style.width = `${percent}%`;
        processingStatus.textContent = 'Đang gửi yêu cầu tải video phân đoạn từ YouTube...';
        
        // Reset steps UI
        stepDownload.className = "step-item active";
        stepTranscribe.className = "step-item";
        stepRender.className = "step-item";
        
        const totalEstimatedTime = enableSubtitles ? 50 : 25; // giây ước tính
        const intervalMs = 1000;
        const stepPercent = 90 / totalEstimatedTime;

        progressInterval = setInterval(() => {
            percent += stepPercent;
            if (percent > 92) {
                percent = 92; // Dừng lại ở 92% chờ API phản hồi thật
            }
            
            progressBar.style.width = `${Math.round(percent)}%`;

            // Thay đổi trạng thái Text & Steps tùy theo mức tiến độ
            if (percent < 35) {
                processingStatus.textContent = 'Đang tải video gốc phân đoạn (sử dụng yt-dlp)...';
                stepDownload.className = "step-item active";
            } else if (percent >= 35 && percent < 65) {
                if (enableSubtitles) {
                    processingStatus.textContent = 'Đang trích xuất audio và chuyển giọng nói thành phụ đề bằng Gemini API...';
                    stepDownload.className = "step-item completed";
                    stepTranscribe.className = "step-item active";
                } else {
                    processingStatus.textContent = 'Đang chuyển đổi định dạng video sang dọc 9:16...';
                    stepDownload.className = "step-item completed";
                    stepRender.className = "step-item active";
                }
            } else {
                processingStatus.textContent = 'Đang render video, lồng mờ background và ghi phụ đề động bằng ffmpeg...';
                stepDownload.className = "step-item completed";
                if (enableSubtitles) {
                    stepTranscribe.className = "step-item completed";
                }
                stepRender.className = "step-item active";
            }
        }, intervalMs);
    }

    function stopProgressSimulation(isSuccess, data = null) {
        clearInterval(progressInterval);
        
        if (isSuccess && data) {
            progressBar.style.width = '100%';
            processingStatus.textContent = 'Xử lý video hoàn tất!';
            
            stepDownload.className = "step-item completed";
            stepTranscribe.className = "step-item completed";
            stepRender.className = "step-item completed";

            setTimeout(() => {
                // Hiển thị kết quả thành phẩm
                processingSection.classList.add('hidden');
                finalResultSection.classList.remove('hidden');
                
                // Cập nhật player và thông tin
                resultVideoPlayer.src = data.video_url;
                resultVideoPlayer.load();
                
                resultFilename.textContent = data.filename;
                
                const start = parseFloat(startTimeInput.value) || 0;
                const end = parseFloat(endTimeInput.value) || 0;
                resultDuration.textContent = `${Math.round(end - start)}s`;
                
                downloadBtn.href = data.video_url;
                
                // Gán tiêu đề/caption tiếng Anh nhận từ API
                const resultCaptionInput = document.getElementById('resultCaption');
                if (resultCaptionInput && data.title) {
                    resultCaptionInput.value = data.title;
                }
                
                finalResultSection.scrollIntoView({ behavior: 'smooth' });
            }, 800);
        } else {
            progressBar.style.width = '0%';
            processingStatus.textContent = 'Đã có lỗi xảy ra.';
        }
    }

    // 9. Nút bắt đầu lại từ đầu
    startOverBtn.addEventListener('click', () => {
        finalResultSection.classList.add('hidden');
        resultSection.classList.add('hidden');
        youtubeUrlInput.value = '';
        currentVideoData = null;
        selectedSuggestionIndex = null;
        
        window.scrollTo({ top: 0, behavior: 'smooth' });
    });

    // 10. Sự kiện copy tiêu đề/caption
    const copyCaptionBtn = document.getElementById('copyCaptionBtn');
    if (copyCaptionBtn) {
        copyCaptionBtn.addEventListener('click', () => {
            const resultCaptionInput = document.getElementById('resultCaption');
            if (resultCaptionInput) {
                navigator.clipboard.writeText(resultCaptionInput.value)
                    .then(() => {
                        const btnTextSpan = copyCaptionBtn.querySelector('span');
                        const originalText = btnTextSpan ? btnTextSpan.textContent : "Copy";
                        if (btnTextSpan) {
                            btnTextSpan.textContent = "Đã Copy! ✓";
                            copyCaptionBtn.style.background = "linear-gradient(135deg, #10b981, #059669)";
                        }
                        setTimeout(() => {
                            if (btnTextSpan) {
                                btnTextSpan.textContent = originalText;
                                copyCaptionBtn.style.background = "";
                            }
                        }, 1500);
                    })
                    .catch(err => {
                        console.error('Lỗi khi copy: ', err);
                        alert('Không thể tự động copy. Vui lòng tự chọn text và nhấn Ctrl+C.');
                    });
            }
        });
    }
});
