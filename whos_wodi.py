# whos_wo_di.py
import argparse
import json
import random
import re
from google import genai

MODEL = "gemini-2.0-flash-lite"

PROMPT = """你是“谁是卧底”主持人。请生成一对相近但可区分的中文词语。
要求：
- 两个词语都要常见、日常、可讨论
- 彼此相似但不相同
- 只输出 JSON，键为: civilian_word, undercover_word, topic
- 不要输出其他文字
示例:
{"civilian_word":"地铁","undercover_word":"公交","topic":"通勤方式"}
"""

def extract_json(text: str) -> dict:
    # Try to find the first JSON object in the text.
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        raise ValueError("Model output did not contain JSON.")
    return json.loads(match.group(0))

def generate_words(client):
    resp = client.models.generate_content(model=MODEL, contents=PROMPT)
    data = extract_json(resp.text)
    return data["topic"], data["civilian_word"], data["undercover_word"]

def assign_roles(players, spies):
    roles = ["undercover"] * spies + ["civilian"] * (len(players) - spies)
    random.shuffle(roles)
    return dict(zip(players, roles))

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--players", required=True,
                        help="Comma-separated player names, e.g. 张三,李四,王五")
    parser.add_argument("--spies", type=int, default=1)
    args = parser.parse_args()

    players = [p.strip() for p in args.players.split(",") if p.strip()]
    if args.spies < 1 or args.spies >= len(players):
        raise SystemExit("spies must be >=1 and < number of players")

    client = genai.Client()

    topic, civilian_word, undercover_word = generate_words(client)
    roles = assign_roles(players, args.spies)

    print("Topic:", topic)
    print("Civilian word:", civilian_word)
    print("Undercover word:", undercover_word)
    print("Assignments:")
    for name in players:
        word = undercover_word if roles[name] == "undercover" else civilian_word
        print(f"- {name}: {roles[name]} / {word}")

if __name__ == "__main__":
    main()
