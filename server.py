from flask import Flask, request, jsonify, send_from_directory
import json
import os
from datetime import datetime
import threading
import webbrowser
import time
from google import genai
from google.genai import types

# ── Gemini API 키를 여기에 입력하세요 ──────────────────────
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
# ──────────────────────────────────────────────────────────

SYSTEM_PROMPT = (
    "당신은 K-water 수처리 설비 전문가입니다. "
    "입력된 이상 증상에 대해 현장에서 즉시 취해야 할 "
    "조치 권고안을 3가지로 알려주세요."
)

app = Flask(__name__)
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_FILE = os.path.join(BASE_DIR, 'data.json')
LOG_FILE = os.path.join(BASE_DIR, 'log.txt')


@app.route('/')
def index():
    return send_from_directory(BASE_DIR, 'index.html')


@app.route('/api/data', methods=['GET'])
def get_data():
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, 'r', encoding='utf-8') as f:
            data = json.load(f)
    else:
        data = []
    return jsonify(data)


@app.route('/api/submit', methods=['POST'])
def submit():
    record = request.get_json()
    if not record:
        return jsonify({'success': False, 'message': '데이터가 없습니다.'}), 400

    now_str = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    record['저장시간'] = now_str

    # data.json 읽기 → 추가 → 저장
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, 'r', encoding='utf-8') as f:
            data = json.load(f)
    else:
        data = []

    data.append(record)

    with open(DATA_FILE, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    # log.txt 한 줄 추가
    log_line = f"{now_str} | 데이터 제출 | {record.get('사업소', '')}\n"
    with open(LOG_FILE, 'a', encoding='utf-8') as f:
        f.write(log_line)

    return jsonify({
        'success': True,
        'message': f"{record.get('사업소', '')} 점검 결과가 저장되었습니다."
    })


@app.route('/ai_recommend', methods=['POST'])
def ai_recommend():
    data = request.get_json(force=True, silent=True)
    symptom = (data or {}).get('symptom', '').strip()
    if not symptom:
        return jsonify({'success': False, 'message': '증상을 입력해주세요.'}), 400

    if not GEMINI_API_KEY:
        return jsonify({
            'success': False,
            'message': 'API 키가 설정되지 않았습니다. 환경변수 GEMINI_API_KEY를 설정하거나 server.py의 GEMINI_API_KEY 변수에 키를 입력해주세요.'
        }), 400

    max_retries = 3
    retry_delay = 1.0  # 초기 대기 시간 (초)
    client = None

    for attempt in range(max_retries):
        try:
            if not client:
                client = genai.Client(api_key=GEMINI_API_KEY)
            response = client.models.generate_content(
                model='gemini-2.5-flash',
                contents=symptom,
                config=types.GenerateContentConfig(system_instruction=SYSTEM_PROMPT)
            )
            return jsonify({'success': True, 'recommendation': response.text})
        except Exception as e:
            error_str = str(e)
            # 503 UNAVAILABLE 이나 일시적인 부하 관련 에러인 경우 재시도 진행
            if "503" in error_str or "UNAVAILABLE" in error_str or "high demand" in error_str:
                if attempt < max_retries - 1:
                    time.sleep(retry_delay)
                    retry_delay *= 2  # 지수 백오프
                    continue
                else:
                    return jsonify({
                        'success': False,
                        'message': '현재 AI 서비스의 일시적인 과부하로 응답이 지연되고 있습니다. 잠시 후 다시 시도해 주세요.'
                    }), 503
            # 다른 일반 에러의 경우 바로 에러 반환
            return jsonify({'success': False, 'message': f'AI 호출 오류: {error_str}'}), 500


PORT = 8080


def open_browser():
    time.sleep(1.5)
    webbrowser.open(f'http://localhost:{PORT}')


if __name__ == '__main__':
    threading.Thread(target=open_browser, daemon=True).start()
    print("=" * 45)
    print("  시설 점검 관리 시스템이 시작되었습니다.")
    print(f"  브라우저: http://localhost:{PORT}")
    print("  종료하려면 이 창에서 Ctrl+C 를 누르세요.")
    print("=" * 45)
    app.run(debug=False, port=PORT)
