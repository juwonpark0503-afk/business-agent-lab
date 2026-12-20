"""에이전트 실행 API(app/agent.py). 조합 추천 화면과 장바구니 화면이 쓴다. 단계 기록(관찰 -> 결정 -> 행동)을 함께 돌려준다."""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app import agent
from app.core import config
from app.routes.check import CheckInput

router = APIRouter(prefix="/api")


class AgentRequest(BaseModel):
    type: str                      # "routine" / "cart" / "product"
    text: str = ""                 # 사용자의 말(LLM이 순서를 고를 때 본다)
    concern: str | None = None     # routine: 피부 고민
    cart: list[CheckInput] = []    # cart: 담은 제품
    product: CheckInput | None = None


@router.post("/profiles/{profile_id}/agent")
def run_agent(profile_id: int, body: AgentRequest):
    if body.type == "routine" and body.concern not in config.CONCERNS:
        raise HTTPException(400, f"고민은 {', '.join(config.CONCERNS)} 중 하나예요.")
    if body.type == "cart" and not 0 < len(body.cart) <= 10:
        raise HTTPException(400, "장바구니에 제품을 1~10개 담아 주세요.")
    if body.type == "product" and not body.product:
        raise HTTPException(400, "확인할 제품을 넣어 주세요.")
    request = {"type": body.type, "text": body.text or body.type, "concern": body.concern,
               "cart": [c.model_dump() for c in body.cart], "product": body.product.model_dump() if body.product else None}
    r = agent.run(request, profile_id=profile_id)
    return {"path": r["path"], "steps": r["steps"], "used_llm": r["used_llm"], "log": r["log"], "model": agent.MODEL}
