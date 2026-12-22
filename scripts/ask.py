"""CLI chat. Run from project root:
    python -m scripts.ask "what services do you offer?"     # one question
    python -m scripts.ask                                    # conversation (empty line to quit)
"""
import sys

from app.models import ChatMessage
from app.rag.chain import RagChain


def show(answer) -> None:
    print(f"\n{answer.answer}")
    for s in answer.sources:
        print(f"  - {s.title}: {s.url}")
    print()


if __name__ == "__main__":
    chain = RagChain()
    if len(sys.argv) > 1:
        show(chain.answer(" ".join(sys.argv[1:])))
        sys.exit()

    history: list[ChatMessage] = []
    while question := input("You: ").strip():
        answer = chain.answer(question, history)
        show(answer)
        history += [ChatMessage(role="user", content=question),
                    ChatMessage(role="assistant", content=answer.answer)]
