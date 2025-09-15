import re
import os
from flask import Flask, request, jsonify, Response
from youtube_transcript_api import YouTubeTranscriptApi
import yt_dlp

app = Flask(__name__)

# Token di‑ambil dari environment variable (fallback ke nilai hard‑coded untuk dev)
API_TOKEN = os.getenv('API_TOKEN', 'my_secret_token')   # Ganti di .env / docker‑run

# ------------------------------------------------------------------ #
#  (semua fungsi yang Anda tulis tetap sama, tidak diubah)
# ------------------------------------------------------------------ #

def extract_video_id(url):
    pattern = r"(?:v=|\/)([0-9A-Za-z_-]{11}).*"
    match = re.search(pattern, url)
    if match:
        return match.group(1)
    return None

def clean_filename(filename):
    invalid_chars = r'[<>:"/\\|?*]'
    cleaned = re.sub(invalid_chars, '_', filename)
    if len(cleaned) > 100:
        cleaned = cleaned[:100]
    return cleaned.strip()

def seconds_to_time(seconds):
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    millis = int((seconds - int(seconds)) * 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"

def generate_transcript_content(title, source_url, fetched_transcript, output_format):
    content = ""
    if output_format == "txt":
        content += f"# Title: {title}\n"
        content += f"# Source URL: {source_url}\n\n"
        for snippet in fetched_transcript:
            start = snippet.start
            text = snippet.text
            content += f"[{start:.2f}] {text}\n"
    elif output_format == "srt":
        content += "NOTE\n"
        content += f"Title: {title}\n"
        content += f"Source URL: {source_url}\n\n"
        index = 1
        for snippet in fetched_transcript:
           _time = seconds_to_time(snippet.start)
            end_time = seconds_to_time(snippet.start + snippet.duration)
            content += f"{index}\n"
            content += f"{start_time} --> {end_time}\n"
            content += f"{snippet.text}\n\n"
            index += 1
    elif output_format == "vtt":
        content += "WEBVTT\n\n"
        content += "NOTE\n"
        content += f"Title: {title}\n"
        content += f"Source URL: {source_url}\n\n"
        for snippet in fetched_transcript:
            start_time = seconds_to_time(snippet.start).replace(",", ".")
            end_time = seconds_to_time(snippet.start + snippet.duration).replace(",", ".")
            content += f"{start_time} --> {end_time}\n"
            content += f"{snippet.text}\n\n"
    elif output_format == "md":
        content += f"# {title}\n\n"
        content += f"**Source URL:** [{source_url}]({source_url})\n\n"
        for snippet in fetched_transcript:
            time_str = seconds_to_time(snippet.start).replace(",", ":")
            text = snippet.text
            content += f"- **{time_str}:** {text}\n"
    return content

def get_transcript(url):
    video_id = extract_video_id(url)
    if not video_id:
        raise ValueError("Tidak bisa ekstrak ID video dari URL.")

    # Dapatkan title menggunakan yt‑dlp
    title = "Unknown_Title"
    try:
        ydl_opts = {'quiet': True}
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
            title = info['title']
    except Exception as e:
        print(f"Peringatan: Tidak bisa mendapatkan title. Menggunakan default. Detail: {e}")

    source_url = url

    ytt_api = YouTubeTranscriptApi()
    transcript_list = ytt_api.list(video_id)

    print("Transcript yang tersedia:")
    for transcript in transcript_list:
        print(f"- {transcript.language} ({transcript.language_code}), Generated: {transcript.is_generated}")

    if not transcript_list:
        raise Exception("Tidak ada transcript yang tersedia.")

    # Pilih transcript (en → id → generated pertama)
    try:
        transcript = transcript_list.find_transcript(['en'])
        language_code = transcript.language_code
        is_generated = transcript.is_generated
        print("Menggunakan transcript English.")
    except Exception:
        try:
            transcript = transcript_list.find_transcript(['id'])
            language_code = transcript.language_code
            is_generated = transcript.is_generated
            print("Menggunakan transcript Indonesia.")
        except Exception:
            transcript = transcript_list.find_generated_transcript([])
            language_code = transcript.language_code
            is_generated = True
            print(f"Menggunakan transcript otomatis/bawaan ({transcript.language}).")

    fetched_transcript = transcript.fetch()

    return {
        'title': title,
        'source_url': source_url,
        'language': fetched_transcript.language,
        'language_code': language_code,
        'is_generated': is_generated,
        'fetched_transcript': fetched_transcript
    }

# ------------------------------------------------------------------ #
#  API endpoint
# ------------------------------------------------------------------ #
@app.route('/api/transcript', methods=['POST'])
def get_transcript_api():
    # Auth
    auth_header = request.headers.get('Authorization')
    if not auth_header or not auth_header.startswith('Bearer '):
        return jsonify({'error': 'Unauthorized: Token diperlukan'}), 401
    token = auth_header.split(' ')[1]
    if token != API_TOKEN:
        return jsonify({'error': 'Unauthorized: Token salah'}), 401

    # Body
    try:
        data = request.get_json()
        url = data.get('url')
        output_format = data.get('format', 'txt')
        if not url:
            return jsonify({'error': 'URL YouTube diperlukan'}), 400
        valid_formats = ['txt', 'srt', 'vtt', 'md']
        if output_format not in valid_formats:
            return jsonify({'error': f'Format tidak valid: {output_format}. Opsi: {valid_formats}'}), 400
    except Exception:
        return jsonify({'error': 'Body JSON tidak valid'}), 400

    # Process
    try:
        transcript_info = get_transcript(url)
        content = generate_transcript_content(
            transcript_info['title'],
            transcript_info['source_url'],
            transcript_info['fetched_transcript'],
            output_format
        )
        content_types = {
            'txt': 'text/plain',
            'srt': 'application/x-subrip',
            'vtt': 'text/vtt',
            'md': 'text/markdown'
        }
        return Response(content, mimetype=content_types[output_format], status=200)
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/', methods=['GET'])
def home():
    return jsonify({'message': 'YouTube Transcript API siap. Gunakan POST /api/transcript dengan token.'})

if __name__ == '__main__':
    # debug=False di production
    app.run(host='0.0.0.0', port=5000, debug=False)