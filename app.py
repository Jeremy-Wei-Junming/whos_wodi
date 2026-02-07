import os
import secrets
import string
import traceback
from datetime import datetime

from flask import Flask, request, redirect, url_for, render_template_string
from google import genai

from whos_wodi import generate_words, assign_roles

app = Flask(__name__)

# In-memory rooms. For a real app, use a database.
ROOMS = {}


def new_room_code(length: int = 5) -> str:
    alphabet = string.ascii_uppercase + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(length))


def get_room(code: str):
    return ROOMS.get(code.upper())


HTML_HOME = """
<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>谁是卧底 - 房间</title>
  <style>
    :root {
      --bg: #f5f2ea;
      --ink: #1b1b1b;
      --accent: #c0392b;
      --card: #fffdf7;
      --muted: #6a625a;
      --border: #e1d9cd;
    }
    body {
      margin: 0;
      font-family: "Noto Serif SC", "Source Han Serif SC", "Songti SC", serif;
      background: linear-gradient(135deg, #f5f2ea 0%, #efe7db 50%, #f8f4ee 100%);
      color: var(--ink);
    }
    .wrap {
      max-width: 960px;
      margin: 40px auto;
      padding: 24px;
    }
    h1 { margin: 0 0 8px 0; font-size: 34px; }
    p.lead { margin: 0 0 24px 0; color: var(--muted); }
    .grid { display: grid; gap: 16px; grid-template-columns: 1fr 1fr; }
    .card {
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 18px;
      box-shadow: 0 10px 20px rgba(0,0,0,0.06);
    }
    label { font-size: 14px; color: var(--muted); }
    input[type=text], input[type=number] {
      width: 100%;
      padding: 10px 12px;
      border: 1px solid var(--border);
      border-radius: 8px;
      font-size: 15px;
      background: #fff;
      margin-top: 6px;
    }
    button {
      background: var(--accent);
      color: white;
      border: 0;
      padding: 10px 14px;
      border-radius: 8px;
      font-size: 15px;
      cursor: pointer;
      margin-top: 10px;
    }
    .error {
      color: #8b1a1a;
      background: #fff0f0;
      border: 1px solid #e5b9b9;
      padding: 10px 12px;
      border-radius: 8px;
      margin-top: 12px;
      white-space: pre-wrap;
    }
    @media (max-width: 720px) {
      .grid { grid-template-columns: 1fr; }
    }
  </style>
</head>
<body>
  <div class="wrap">
    <h1>谁是卧底 - 房间</h1>
    <p class="lead">创建房间成为主持人，或加入已有房间。</p>

    {% if error %}
      <div class="error">{{ error }}</div>
    {% endif %}

    <div class="grid">
      <div class="card">
        <h3>创建房间（主持人）</h3>
        <form method="post" action="/create">
          <label>主持人名字</label>
          <input type="text" name="host_name" placeholder="主持人" required />
          <label>卧底人数</label>
          <input type="number" name="spies" min="1" value="1" required />
          <button type="submit">创建</button>
        </form>
      </div>

      <div class="card">
        <h3>加入房间（玩家）</h3>
        <form method="post" action="/join">
          <label>房间码</label>
          <input type="text" name="room_code" placeholder="如 ABC12" required />
          <label>玩家名字</label>
          <input type="text" name="player_name" placeholder="玩家" required />
          <button type="submit">加入</button>
        </form>
      </div>
    </div>
  </div>
</body>
</html>
"""

HTML_HOST = """
<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>房间 {{ room.code }} - 主持人</title>
  <style>
    body { font-family: "Noto Serif SC", "Source Han Serif SC", "Songti SC", serif; margin: 0; background: #f7f3ec; }
    .wrap { max-width: 900px; margin: 32px auto; padding: 20px; }
    .card { background: #fff; border: 1px solid #e1d9cd; border-radius: 12px; padding: 16px; margin-bottom: 14px; }
    .muted { color: #6a625a; }
    button { background: #c0392b; color: #fff; border: 0; padding: 8px 12px; border-radius: 8px; cursor: pointer; }
    input[type=number] { padding: 6px 8px; border: 1px solid #e1d9cd; border-radius: 6px; }
  </style>
</head>
<body>
  <div class="wrap">
    <div class="card">
      <h2>房间 {{ room.code }}</h2>
      <div class="muted">主持人：{{ room.host_name }} | 状态：{{ "已开始" if room.started else "未开始" }}</div>
      <div class="muted">创建时间：{{ room.created_at }}</div>
    </div>

    <div class="card">
      <h3>游戏设置</h3>
      <form method="post" action="/room/{{ room.code }}/set_spies">
        <label>卧底人数：</label>
        <input type="number" name="spies" min="1" value="{{ room.spies }}" />
        <button type="submit">更新</button>
      </form>
    </div>

    <div class="card">
      <h3>玩家列表（{{ room.player_count }} 人）</h3>
      <ul>
        {% for p in room.players %}
          <li>{{ p.id }} - {{ p.name }}</li>
        {% endfor %}
      </ul>
    </div>

    <div class="card">
      <h3>开始游戏</h3>
      <form method="post" action="/room/{{ room.code }}/start">
        <button type="submit">开始</button>
      </form>
      {% if room.started %}
        <div class="muted" style="margin-top:8px;">
          主题：{{ room.topic }} | 平民词：{{ room.civilian_word }} | 卧底词：{{ room.undercover_word }}
        </div>
      {% endif %}
    </div>
  </div>
</body>
</html>
"""

HTML_PLAYER = """
<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>房间 {{ room.code }} - 玩家</title>
  {% if not room.started %}
  <meta http-equiv="refresh" content="2" />
  {% endif %}
  <style>
    body { font-family: "Noto Serif SC", "Source Han Serif SC", "Songti SC", serif; margin: 0; background: #f7f3ec; }
    .wrap { max-width: 700px; margin: 32px auto; padding: 20px; }
    .card { background: #fff; border: 1px solid #e1d9cd; border-radius: 12px; padding: 16px; }
    a { color: #c0392b; }
  </style>
</head>
<body>
  <div class="wrap">
    <div class="card">
      <h2>玩家等待页</h2>
      <div>房间：{{ room.code }}</div>
      <div>玩家：{{ player.name }}</div>
      <div>你的玩家 ID：<strong>{{ player.id }}</strong></div>
      {% if room.started %}
        <p>游戏已开始，将自动跳转到词卡页面…</p>
        <script>
          window.location.href = "/room/{{ room.code }}/card/{{ player.id }}";
        </script>
      {% else %}
        <p>等待主持人开始游戏（页面会自动刷新）。</p>
      {% endif %}
    </div>
  </div>
</body>
</html>
"""

HTML_CARD = """
<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>房间 {{ room.code }} - 词卡</title>
  <style>
    body { font-family: "Noto Serif SC", "Source Han Serif SC", "Songti SC", serif; margin: 0; background: #f7f3ec; }
    .wrap { max-width: 700px; margin: 32px auto; padding: 20px; }
    .card { background: #fff; border: 1px solid #e1d9cd; border-radius: 12px; padding: 16px; }
  </style>
</head>
<body>
  <div class="wrap">
    <div class="card">
      <h2>你的词</h2>
      <div>房间：{{ room.code }}</div>
      <div>玩家：{{ player.name }} ({{ player.id }})</div>
      <div style="margin-top:8px; font-size:20px;"><strong>{{ word }}</strong></div>
    </div>
  </div>
</body>
</html>
"""

HTML_ERROR = """
<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>错误</title>
  <style>
    body { font-family: "Noto Serif SC", "Source Han Serif SC", "Songti SC", serif; margin: 0; background: #f7f3ec; }
    .wrap { max-width: 700px; margin: 32px auto; padding: 20px; }
    .card { background: #fff; border: 1px solid #e1d9cd; border-radius: 12px; padding: 16px; }
    pre { white-space: pre-wrap; }
  </style>
</head>
<body>
  <div class="wrap">
    <div class="card">
      <h2>出错了</h2>
      <pre>{{ error }}</pre>
    </div>
  </div>
</body>
</html>
"""


@app.route("/", methods=["GET"])
def home():
    return render_template_string(HTML_HOME, error=None)


@app.route("/create", methods=["POST"])
def create_room():
    host_name = request.form.get("host_name", "").strip()
    spies = int(request.form.get("spies", "1"))

    if not host_name:
        return render_template_string(HTML_HOME, error="主持人名字不能为空")
    if spies < 1:
        return render_template_string(HTML_HOME, error="卧底人数必须 >= 1")

    code = new_room_code()
    ROOMS[code] = {
        "code": code,
        "host_name": host_name,
        "spies": spies,
        "players": [],
        "started": False,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "topic": None,
        "civilian_word": None,
        "undercover_word": None,
        "assignments": {},
    }
    return redirect(url_for("host_room", code=code))


@app.route("/join", methods=["POST"])
def join_room():
    code = request.form.get("room_code", "").strip().upper()
    player_name = request.form.get("player_name", "").strip()
    room = get_room(code)

    if not room:
        return render_template_string(HTML_HOME, error="房间不存在")
    if room["started"]:
        return render_template_string(HTML_HOME, error="游戏已开始，无法加入")
    if not player_name:
        return render_template_string(HTML_HOME, error="玩家名字不能为空")

    player_id = len(room["players"]) + 1
    player = {"id": player_id, "name": player_name}
    room["players"].append(player)
    return redirect(url_for("player_page", code=code, player_id=player_id))


@app.route("/room/<code>/host", methods=["GET"])
def host_room(code):
    room = get_room(code)
    if not room:
        return render_template_string(HTML_ERROR, error="房间不存在")
    room_view = {
        **room,
        "player_count": len(room["players"]),
    }
    return render_template_string(HTML_HOST, room=room_view)


@app.route("/room/<code>/set_spies", methods=["POST"])
def set_spies(code):
    room = get_room(code)
    if not room:
        return render_template_string(HTML_ERROR, error="房间不存在")

    spies = int(request.form.get("spies", "1"))
    if spies < 1:
        return render_template_string(HTML_ERROR, error="卧底人数必须 >= 1")

    room["spies"] = spies
    return redirect(url_for("host_room", code=code))


@app.route("/room/<code>/start", methods=["POST"])
def start_room(code):
    room = get_room(code)
    if not room:
        return render_template_string(HTML_ERROR, error="房间不存在")
    if room["started"]:
        return redirect(url_for("host_room", code=code))

    player_count = len(room["players"])
    if room["spies"] < 1 or room["spies"] >= player_count:
        return render_template_string(HTML_ERROR, error="卧底人数必须 >= 1 且小于玩家人数")

    try:
        if not os.environ.get("GEMINI_API_KEY"):
            raise RuntimeError("GEMINI_API_KEY 未设置")
        client = genai.Client()
        topic, civilian_word, undercover_word = generate_words(client)
        roles = assign_roles([p["name"] for p in room["players"]], room["spies"])
        assignments = {}
        for p in room["players"]:
            role = roles[p["name"]]
            word = undercover_word if role == "undercover" else civilian_word
            assignments[p["id"]] = {"role": role, "word": word}

        room["started"] = True
        room["topic"] = topic
        room["civilian_word"] = civilian_word
        room["undercover_word"] = undercover_word
        room["assignments"] = assignments
    except Exception as exc:
        return render_template_string(
            HTML_ERROR,
            error=f"生成失败: {exc}\n\n{traceback.format_exc()}",
        )

    return redirect(url_for("host_room", code=code))


@app.route("/room/<code>/card/<int:player_id>", methods=["GET"])
def player_card(code, player_id):
    room = get_room(code)
    if not room:
        return render_template_string(HTML_ERROR, error="房间不存在")
    if not room["started"]:
        return render_template_string(HTML_ERROR, error="游戏尚未开始")

    player = next((p for p in room["players"] if p["id"] == player_id), None)
    if not player:
        return render_template_string(HTML_ERROR, error="玩家不存在")

    assignment = room["assignments"].get(player_id)
    if not assignment:
        return render_template_string(HTML_ERROR, error="未找到词卡")

    return render_template_string(HTML_CARD, room=room, player=player, word=assignment["word"])


@app.route("/room/<code>/player/<int:player_id>", methods=["GET"])
def player_page(code, player_id):
    room = get_room(code)
    if not room:
        return render_template_string(HTML_ERROR, error="房间不存在")

    player = next((p for p in room["players"] if p["id"] == player_id), None)
    if not player:
        return render_template_string(HTML_ERROR, error="玩家不存在")

    if room["started"]:
        return redirect(url_for("player_card", code=code, player_id=player_id))

    return render_template_string(HTML_PLAYER, room=room, player=player)


if __name__ == "__main__":
    debug = os.environ.get("FLASK_DEBUG", "").lower() in ("1", "true", "yes")
    port = int(os.environ.get("PORT", "5000"))
    app.run(host="0.0.0.0", port=port, debug=debug)
