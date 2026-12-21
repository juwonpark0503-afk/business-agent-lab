"""합격 기준 1~4를 순서대로 한 번에 실행하고, 마지막에 결과 표를 보여 준다(영상 시연용).

실행: .venv/bin/python scripts/eval_all.py           (기준 3은 Gemini가 순서를 고름, 20초쯤 걸림)
      .venv/bin/python scripts/eval_all.py --rule    (기준 3을 LLM 없이 규칙으로)
각 기준은 scripts/eval_criterion1~4.py를 그대로 부른다(계산은 그 스크립트와 같다).
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable

BOLD, GREEN, RED, DIM, END = "\033[1m", "\033[32m", "\033[31m", "\033[2m", "\033[0m"

CRITERIA = [
    ("기준 1", "판정 정확도", "처음 보는 10쌍에서 80% 이상 일치", ["eval_criterion1.py", "--round5"]),
    ("기준 2", "장바구니 심사", "장바구니 5개의 정답과 어긋나는 경우 0건", ["eval_criterion2.py", "--round5"]),
    ("기준 3", "행동 선택", "시험 상황 5개에서 미리 적은 경로 + 모든 단계 기록", ["eval_criterion3.py"]),
    ("기준 4", "조합 추천", "피부 고민 5개, 가진 기능을 또 사라는 경우 0건", ["eval_criterion4.py"]),
]


def colored(line: str) -> str:
    if "통과" in line:
        return GREEN + BOLD + line + END
    if "미달" in line:
        return RED + BOLD + line + END
    return line


def main():
    rule = "--rule" in sys.argv
    results = []
    for tag, name, goal, args in CRITERIA:
        cmd = [PY, str(ROOT / "scripts" / args[0]), *args[1:]]
        if tag == "기준 3" and rule:
            cmd.append("--rule")
        print(f"\n{BOLD}{'=' * 64}\n {tag}. {name}\n 목표: {goal}\n{'=' * 64}{END}")
        if tag == "기준 3" and not rule:
            print(f"{DIM}(Gemini를 부르는 중이에요. 20초쯤 걸려요){END}")
        out = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True).stdout.rstrip().splitlines()
        for line in out:
            print(colored(line))
        results.append((tag, name, out[-1] if out else "실행 결과 없음"))
    print(f"\n{BOLD}{'=' * 64}\n 결과 요약\n{'=' * 64}{END}")
    for tag, name, last in results:
        print(f" {tag} {name:8}  {colored(last)}")
    print()


if __name__ == "__main__":
    main()
